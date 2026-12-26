import asyncio
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from second_brain.shared.telemetry import flush, log_event

FLUSH_SECONDS = 0.5


class ErrorMiddleware:
    """Responde às falhas inesperadas sem deixar a mensagem da exceção chegar aos logs."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        started = False

        async def track(message: Message) -> None:
            nonlocal started
            started = True
            await send(message)

        try:
            await self._app(scope, receive, track)
        except Exception as error:
            if scope["type"] != "http":
                raise
            log_event("request_failed", error, operation="http")
            if not started:
                message = "O servidor não conseguiu concluir. Tente de novo em instantes."
                await JSONResponse({"message": message}, 500)(scope, receive, send)


class FlushMiddleware:
    """Envia os rastros antes do último pedaço, porque o Lambda congela depois dele."""

    def __init__(self, app: ASGIApp, flush: Callable[[], object] = flush) -> None:
        self._app = app
        self._flush = flush
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="flush")
        self._running: Future[object] | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def flush_first(message: Message) -> None:
            if message["type"] == "http.response.body" and not message.get("more_body"):
                await self._wait_for_flush()
            await send(message)

        await self._app(scope, receive, flush_first)

    async def _wait_for_flush(self) -> None:
        # Se o destino não responde, um envio preso não pode acumular outros.
        if self._running and not self._running.done():
            return
        self._running = self._executor.submit(self._flush)
        await asyncio.wait([asyncio.wrap_future(self._running)], timeout=FLUSH_SECONDS)
