import logging
import time
from collections.abc import Iterator
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import AfterValidator, BaseModel, ConfigDict
from pydantic_core import PydanticCustomError
from sqlalchemy.orm import Session

from second_brain import entries
from second_brain.config import Settings, get_settings
from second_brain.db import SessionFactory
from second_brain.llm.embeddings import Embedder
from second_brain.llm.usage import Meter, load_prices
from second_brain.models import Entry
from second_brain.processing import Deps, sweep
from second_brain.queue import Queue
from second_brain.runtime import build_deps, build_queue
from second_brain.worker import create_worker_router

logger = logging.getLogger(__name__)

MAX_ENTRY_CHARS = 100_000
SWEEP_INTERVAL_SECONDS = 600


def _storable(text: str) -> str:
    """Recusa o que o Postgres não consegue guardar."""
    try:
        text.encode()
    except UnicodeEncodeError:
        text = "\0"
    if "\0" in text:
        raise PydanticCustomError("text", "O texto tem um caractere que não pode ser guardado.")
    return text


def _entry_text(text: str) -> str:
    if not text.strip():
        raise PydanticCustomError("text", "Escreva algo antes de guardar.")
    if len(text) > MAX_ENTRY_CHARS:
        raise PydanticCustomError("text", "A anotação passa do limite de 100.000 caracteres.")
    return text


StorableText = Annotated[str, AfterValidator(_storable)]


class EntryInput(BaseModel):
    text: Annotated[StorableText, AfterValidator(_entry_text)]
    entry_date: date


class EntryOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str
    entry_date: date
    status: str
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
router = APIRouter(prefix="/api")


def _enqueue(request: Request, entry: Entry) -> None:
    """A entrada já está salva; se a fila falhar, a varredura a reenvia."""
    queue: Queue = request.app.state.queue
    try:
        queue.send(entry.id)
    except Exception as error:
        logger.warning("queue_send_failed %s", type(error).__name__)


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
        logger.warning("sweep_failed %s", type(error).__name__)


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
def update_entry(entry_id: int, body: EntryInput, request: Request, session: SessionDep) -> Entry:
    entry = entries.update_entry(session, entry_id, body.text, body.entry_date)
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


def create_app(
    settings: Settings, *, session_factory: SessionFactory, queue: Queue, embedder: Embedder
) -> FastAPI:
    meter = Meter(
        session_factory, load_prices(), settings.monthly_ai_limit_usd, settings.app_timezone
    )
    return _create_app(settings, Deps(session_factory, embedder, meter), queue)


def _create_app(settings: Settings, deps: Deps, queue: Queue) -> FastAPI:
    app = FastAPI(title="Segundo cérebro", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.deps = deps
    app.state.queue = queue
    app.state.next_sweep = 0.0
    if settings.app_role == "worker":
        app.include_router(create_worker_router(deps, queue))
    else:
        app.include_router(router)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(
        entries.EntryNotFound, lambda request, error: _message(404, "Anotação não encontrada.")
    )

    @app.get("/healthz")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


def production_app() -> FastAPI:
    settings = get_settings()
    deps = build_deps(settings)
    return _create_app(settings, deps, build_queue(settings, deps))
