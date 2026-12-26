import logging
import time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from sqlalchemy import delete, func, select, update

from second_brain.chunking import split_text
from second_brain.db import SessionFactory
from second_brain.llm.embeddings import Embedder, EmbeddingResult
from second_brain.llm.usage import BudgetExceeded, Meter, Usage
from second_brain.models import Chunk, Entry
from second_brain.queue import Queue

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
# Menor que a espera da fila (360 s): um processamento interrompido é retomado por ela.
STUCK_AFTER = timedelta(minutes=5)


class Outcome(Enum):
    DONE = "done"
    RETRY = "retry"
    FAILED = "failed"
    WAITING_BUDGET = "waiting_budget"
    STALE = "stale"


@dataclass(frozen=True)
class Deps:
    session_factory: SessionFactory
    embedder: Embedder
    meter: Meter


@dataclass(frozen=True)
class Claim:
    """Identifica uma execução. Só ela pode gravar o resultado."""

    entry_id: int
    version: int
    started_at: datetime
    text: str


def _claim(entry_id: int, deps: Deps) -> Claim | None:
    with deps.session_factory.begin() as session:
        entry = session.get(Entry, entry_id, with_for_update=True)
        if entry is None or entry.status in ("pronta", "falhou"):
            return None
        now = session.scalars(select(func.now())).one()
        started = entry.processing_started_at
        if entry.status == "processando" and started and now - started < STUCK_AFTER:
            return None
        entry.status = "processando"
        entry.attempts += 1
        entry.processing_started_at = now
        return Claim(entry_id, entry.version, now, entry.text)


def _still_current(entry: Entry | None, claim: Claim) -> bool:
    return (
        entry is not None
        and entry.version == claim.version
        and entry.status == "processando"
        and entry.processing_started_at == claim.started_at
    )


def _embed(texts: list[str], deps: Deps) -> EmbeddingResult:
    started = time.monotonic()
    result = None
    try:
        result = deps.embedder.embed_documents(texts)
        return result
    finally:
        deps.meter.record(
            "embed_documents",
            deps.embedder.model,
            Usage(result.input_tokens, 0) if result else None,
            round((time.monotonic() - started) * 1000),
            "ok" if result else "error",
            sum(map(len, texts)),
        )


def _save(claim: Claim, texts: list[str], vectors: list[list[float]], deps: Deps) -> Outcome:
    with deps.session_factory.begin() as session:
        entry = session.get(Entry, claim.entry_id, with_for_update=True)
        if entry is None or not _still_current(entry, claim):
            return Outcome.STALE
        session.execute(delete(Chunk).where(Chunk.entry_id == claim.entry_id))
        session.add_all(
            Chunk(
                entry_id=claim.entry_id,
                ordinal=ordinal,
                text=text,
                embedding=vector,
                embedding_model=deps.embedder.model,
            )
            for ordinal, (text, vector) in enumerate(zip(texts, vectors, strict=True))
        )
        entry.status = "pronta"
        entry.attempts = 0
        return Outcome.DONE


def _fail(claim: Claim, deps: Deps) -> Outcome:
    with deps.session_factory.begin() as session:
        entry = session.get(Entry, claim.entry_id, with_for_update=True)
        if entry is None or not _still_current(entry, claim):
            return Outcome.STALE
        failed = entry.attempts >= MAX_ATTEMPTS
        entry.status = "falhou" if failed else "pendente"
        return Outcome.FAILED if failed else Outcome.RETRY


def process_entry(entry_id: int, deps: Deps) -> Outcome:
    try:
        deps.meter.ensure_budget()
    except BudgetExceeded:
        return Outcome.WAITING_BUDGET
    claim = _claim(entry_id, deps)
    if claim is None:
        return Outcome.STALE
    try:
        texts = split_text(claim.text)
        return _save(claim, texts, _embed(texts, deps).vectors, deps)
    except Exception as error:
        logger.warning("entry_attempt_failed %s", type(error).__name__)
        return _fail(claim, deps)


def sweep(deps: Deps, queue: Queue) -> int:
    """Reenvia o que ficou para trás: entradas pendentes ou interrompidas no meio."""
    try:
        deps.meter.ensure_budget()
    except BudgetExceeded:
        return 0
    with deps.session_factory.begin() as session:
        stuck = (
            Entry.status == "processando",
            Entry.processing_started_at < func.now() - STUCK_AFTER,
        )
        session.execute(
            update(Entry).where(*stuck, Entry.attempts >= MAX_ATTEMPTS).values(status="falhou")
        )
        session.execute(update(Entry).where(*stuck).values(status="pendente"))
        pending = select(Entry.id).where(Entry.status == "pendente").order_by(Entry.id)
        entry_ids = list(session.scalars(pending))
    for entry_id in entry_ids:
        queue.send(entry_id)
    return len(entry_ids)


def reindex(deps: Deps) -> Counter[Outcome]:
    """Refaz os vetores gerados por outro modelo."""
    with deps.session_factory.begin() as session:
        outdated = select(Chunk.entry_id).where(Chunk.embedding_model != deps.embedder.model)
        entry_ids = sorted(session.scalars(outdated.distinct()))
        session.execute(
            update(Entry).where(Entry.id.in_(entry_ids)).values(status="pendente", attempts=0)
        )
    return Counter(process_entry(entry_id, deps) for entry_id in entry_ids)
