import json
import os
import time
from collections.abc import Generator, Iterator
from contextlib import closing
from datetime import date, datetime
from typing import Annotated, Any
from uuid import UUID

from anyio import CancelScope
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.language_models import BaseChatModel
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from pydantic_core import PydanticCustomError
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware
from starlette.types import Receive, Scope, Send

from second_brain import entries
from second_brain.agent import ConversationNotFound, Event, answer
from second_brain.auth import SESSION_SECONDS, log_in, require_access, session_key
from second_brain.config import Settings, get_settings
from second_brain.db import SessionFactory
from second_brain.demo import allow_question
from second_brain.entries import EntryText, StorableText
from second_brain.llm.embeddings import Embedder
from second_brain.llm.providers import build_chat_model
from second_brain.llm.usage import Meter, load_prices
from second_brain.models import Entry
from second_brain.processing import Deps, sweep
from second_brain.queue import Queue
from second_brain.runtime import build_agent_deps, build_deps, build_queue
from second_brain.telemetry import ErrorMiddleware, FlushMiddleware, log_event, step
from second_brain.worker import create_worker_router

MAX_QUESTION_CHARS = 2_000
SWEEP_INTERVAL_SECONDS = 600


class EntryInput(BaseModel):
    text: EntryText
    entry_date: date


class EntryUpdate(EntryInput):
    version: int


class EntryOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str
    entry_date: date
    status: str
    version: int
    created_at: datetime
    updated_at: datetime


class EntryPage(BaseModel):
    items: list[EntryOutput]
    total: int


def _session(request: Request) -> Iterator[Session]:
    deps: Deps = request.app.state.deps
    with deps.session_factory() as session:
        yield session


SessionDep = Annotated[Session, Depends(_session)]
router = APIRouter(prefix="/api", dependencies=[Depends(require_access)])
public_router = APIRouter(prefix="/api")


class LoginInput(BaseModel):
    password: str = Field(max_length=1000)


@public_router.post("/login", status_code=204)
def login(request: Request, session: SessionDep, body: LoginInput) -> None:
    log_in(request, session, body.password, request.app.state.settings)


@public_router.post("/logout", status_code=204)
def logout(request: Request) -> None:
    request.session.clear()


@public_router.get("/session")
def session_status(request: Request) -> dict[str, bool]:
    return {
        "authenticated": bool(request.session.get("authenticated")),
        "demo": request.app.state.settings.demo_mode,
    }


def _enqueue(request: Request, entry: Entry) -> None:
    """A entrada já está salva; se a fila falhar, a varredura a reenvia."""
    queue: Queue = request.app.state.queue
    try:
        with step("enqueue_entry", entry_id=entry.id):
            queue.send(entry.id)
    except Exception as error:
        log_event("request_failed", error, operation="queue_send", entry_id=entry.id)


@router.post("/entries", status_code=201, response_model=EntryOutput)
def create_entry(body: EntryInput, request: Request, session: SessionDep) -> Entry:
    entry = entries.create_entry(session, body.text, body.entry_date)
    _enqueue(request, entry)
    return entry


def _sweep_when_opened(request: Request) -> None:
    """Roda antes da resposta porque o Lambda congela depois dela."""
    state = request.app.state
    if time.monotonic() < state.next_sweep:
        return
    state.next_sweep = time.monotonic() + SWEEP_INTERVAL_SECONDS
    try:
        sweep(state.deps, state.queue)
    except Exception as error:
        log_event("request_failed", error, operation="sweep")


@router.get("/entries", response_model=EntryPage, dependencies=[Depends(_sweep_when_opened)])
def list_entries(
    session: SessionDep,
    start: date | None = None,
    end: date | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, object]:
    items, total = entries.list_entries(session, start, end, limit, offset)
    return {"items": items, "total": total}


@router.get("/entries/{entry_id}", response_model=EntryOutput)
def get_entry(entry_id: int, session: SessionDep) -> Entry:
    return entries.get_entry(session, entry_id)


@router.put("/entries/{entry_id}", response_model=EntryOutput)
def update_entry(entry_id: int, body: EntryUpdate, request: Request, session: SessionDep) -> Entry:
    entry = entries.update_entry(session, entry_id, body.text, body.entry_date, body.version)
    if entry.status == "pendente":
        _enqueue(request, entry)
    return entry


@router.post("/entries/{entry_id}/retry", response_model=EntryOutput)
def retry_entry(entry_id: int, request: Request, session: SessionDep) -> Entry:
    entry = entries.retry_entry(session, entry_id)
    if entry.status == "pendente":
        _enqueue(request, entry)
    return entry


@router.delete("/entries/{entry_id}", status_code=204)
def delete_entry(entry_id: int, session: SessionDep) -> None:
    entries.delete_entry(session, entry_id)


def _question(text: str) -> str:
    if not text.strip():
        raise PydanticCustomError("text", "Escreva a pergunta.")
    if len(text) > MAX_QUESTION_CHARS:
        raise PydanticCustomError("text", "A pergunta passa do limite de 2.000 caracteres.")
    return text


class AskInput(BaseModel):
    question: Annotated[StorableText, AfterValidator(_question)]
    conversation_id: UUID | None = None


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


def _demo_limit_reached() -> Generator[Event]:
    message = "O limite diário de perguntas da demonstração acabou. O diário continua aberto."
    yield Event("error", {"code": "demo_limit", "message": message})


@router.post("/ask")
def ask(body: AskInput, request: Request, session: SessionDep) -> EventStream:
    settings: Settings = request.app.state.settings
    if settings.demo_mode and not allow_question(request, session, settings):
        return EventStream(_demo_limit_reached())
    return EventStream(answer(body.question, body.conversation_id, request.app.state.agent))


@router.get("/budget")
def budget(request: Request) -> dict[str, float | bool]:
    deps: Deps = request.app.state.deps
    status = deps.meter.month_status()
    return {
        "spent_usd": float(status.spent_usd),
        "limit_usd": float(status.limit_usd),
        "ratio": float(status.ratio),
        "has_unknown_costs": status.has_unknown_costs,
    }


def _message(status: int, message: str) -> JSONResponse:
    return JSONResponse({"message": message}, status_code=status)


def _validation_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, RequestValidationError)  # noqa: S101
    first = error.errors()[0]
    if first["type"] == "text":
        return _message(422, first["msg"])
    field = first["loc"][-1] if first["loc"] else "dados"
    return _message(422, f"Valor inválido em {field}." if isinstance(field, str) else "Inválido.")


def _http_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, HTTPException)  # noqa: S101
    return _message(error.status_code, str(error.detail))


class Interface(StaticFiles):
    def file_response(
        self, full_path: Any, stat_result: Any, scope: Scope, status_code: int = 200
    ) -> Response:
        response = super().file_response(full_path, stat_result, scope, status_code)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; font-src 'self' data:;"
            " frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Content-Type-Options"] = "nosniff"
        # Os arquivos em assets/ têm o conteúdo no nome; o restante é sempre conferido.
        is_asset = scope["path"].startswith("/assets/")
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if is_asset else "no-cache"
        )
        return response


def create_app(
    settings: Settings,
    *,
    session_factory: SessionFactory,
    queue: Queue,
    embedder: Embedder,
    chat_model: BaseChatModel | None,
) -> FastAPI:
    meter = Meter(
        session_factory, load_prices(), settings.monthly_ai_limit_usd, settings.app_timezone
    )
    return _create_app(settings, Deps(session_factory, embedder, meter), queue, chat_model)


def _create_app(
    settings: Settings, deps: Deps, queue: Queue, chat_model: BaseChatModel | None
) -> FastAPI:
    app = FastAPI(
        title="Segundo cérebro",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        # A telemetria do FastAPI registra mensagens de exceção, que podem conter o diário.
        telemetry={"tracing": False, "metrics": False, "logs": False, "auto_configure": False},
    )
    app.state.settings = settings
    app.state.deps = deps
    app.state.queue = queue
    app.state.next_sweep = 0.0
    # O worker não tem modelo de resposta nem rotas do diário.
    if chat_model is None:
        app.include_router(create_worker_router(deps, queue, settings.backup_destination))
    else:
        app.state.agent = build_agent_deps(settings, deps, chat_model)
        app.include_router(public_router)
        app.include_router(router)
        app.add_middleware(
            SessionMiddleware,
            secret_key=session_key(settings),
            max_age=SESSION_SECONDS,
            same_site="strict",
            https_only=True,
        )
    app.add_middleware(ErrorMiddleware)
    if "AWS_LAMBDA_FUNCTION_NAME" in os.environ:
        app.add_middleware(FlushMiddleware)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(
        entries.EntryNotFound, lambda request, error: _message(404, "Anotação não encontrada.")
    )
    changed = (
        "Esta anotação mudou em outro lugar. Copie o que escreveu, cancele e edite a versão nova."
    )
    app.add_exception_handler(entries.EntryChanged, lambda request, error: _message(409, changed))
    app.add_exception_handler(
        ConversationNotFound, lambda request, error: _message(404, "Conversa não encontrada.")
    )

    @app.get("/healthz")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    if settings.static_dir and chat_model is not None:
        app.mount("/", Interface(directory=settings.static_dir, html=True))
    return app


def production_app() -> FastAPI:
    settings = get_settings()
    deps = build_deps(settings)
    is_api = settings.app_role == "api"
    chat_model = build_chat_model(settings.llm_model, settings) if is_api else None
    return _create_app(settings, deps, build_queue(settings, deps), chat_model)
