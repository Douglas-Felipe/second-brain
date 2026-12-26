from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from second_brain.chunking import split_text
from second_brain.db import SessionFactory
from second_brain.llm.embeddings import Embedder, metered_embed
from second_brain.llm.usage import Meter
from second_brain.models import Chunk, Entry
from second_brain.queue import Outcome, Queue
from second_brain.telemetry import annotate, log_event, step

MAX_ATTEMPTS = 3
# Menor que a espera da fila (360 s): um processamento interrompido é retomado por ela.
STUCK_AFTER = timedelta(minutes=5)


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


def _claimed_entry(session: Session, claim: Claim) -> Entry | None:
    """A entrada, travada, se ela ainda for desta execução."""
    current = (
        select(Entry)
        .where(
            Entry.id == claim.entry_id,
            Entry.version == claim.version,
            Entry.status == "processando",
            Entry.processing_started_at == claim.started_at,
        )
        .with_for_update()
    )
    return session.scalars(current).one_or_none()


def _save(claim: Claim, texts: list[str], vectors: list[list[float]], deps: Deps) -> Outcome:
    with deps.session_factory.begin() as session:
        entry = _claimed_entry(session, claim)
        if entry is None:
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
        entry = _claimed_entry(session, claim)
        if entry is None:
            return Outcome.STALE
        failed = entry.attempts >= MAX_ATTEMPTS
        entry.status = "falhou" if failed else "pendente"
        attempts = entry.attempts
    if not failed:
        return Outcome.RETRY
    log_event("entry_failed", entry_id=claim.entry_id, attempts=attempts)
    return Outcome.FAILED


def process_entry(entry_id: int, deps: Deps) -> Outcome:
    with step("process_entry", entry_id=entry_id):
        outcome = _process(entry_id, deps)
        annotate(outcome=outcome.value)
        return outcome


def _process(entry_id: int, deps: Deps) -> Outcome:
    if deps.meter.month_status().exceeded:
        return Outcome.WAITING_BUDGET
    claim = _claim(entry_id, deps)
    if claim is None:
        return Outcome.STALE
    try:
        texts = split_text(claim.text)
        vectors = metered_embed("embed_documents", deps.embedder, deps.meter, texts).vectors
        with step("save_chunks", chunk_count=len(texts)):
            return _save(claim, texts, vectors, deps)
    except Exception as error:
        log_event("request_failed", error, operation="process_entry", entry_id=entry_id)
        return _fail(claim, deps)


def sweep(deps: Deps, queue: Queue) -> int:
    """Reenvia o que ficou para trás: entradas pendentes ou interrompidas no meio."""
    if deps.meter.month_status().exceeded:
        return 0
    with deps.session_factory.begin() as session:
        stuck = (
            Entry.status == "processando",
            Entry.processing_started_at < func.now() - STUCK_AFTER,
        )
        exhausted = update(Entry).where(*stuck, Entry.attempts >= MAX_ATTEMPTS)
        failed = session.scalars(exhausted.values(status="falhou").returning(Entry.id)).all()
        session.execute(update(Entry).where(*stuck).values(status="pendente"))
        pending = select(Entry.id).where(Entry.status == "pendente").order_by(Entry.id)
        entry_ids = list(session.scalars(pending))
    for entry_id in failed:
        log_event("entry_failed", entry_id=entry_id, attempts=MAX_ATTEMPTS)
    queue.send_many(entry_ids)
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
