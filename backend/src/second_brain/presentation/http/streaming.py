import json
from collections.abc import Generator
from contextlib import closing

from anyio import CancelScope
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from second_brain.application.asking.events import Event


def _server_sent(events: Generator[Event]) -> Generator[str]:
    with closing(events):
        for event in events:
            data = json.dumps(event.data, ensure_ascii=False)
            yield f"event: {event.name}\ndata: {data}\n\n"


class EventStream(StreamingResponse):
    """Encerra a geração quando o navegador desconecta, para que o gasto seja registrado."""

    def __init__(self, events: Generator[Event]) -> None:
        self._events = _server_sent(events)
        super().__init__(
            self._events,
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            with CancelScope(shield=True):
                await run_in_threadpool(self._events.close)
