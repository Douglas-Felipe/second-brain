import time
from collections import Counter

from second_brain.application.metering import Meter
from second_brain.application.ports import Embedder, Queue, UnitOfWorkFactory
from second_brain.domain.chunking import split_text
from second_brain.domain.entry import MAX_ATTEMPTS, Entry, EntryStatus
from second_brain.domain.processing import Outcome
from second_brain.shared.telemetry import annotate, log_event, step

SWEEP_INTERVAL_SECONDS = 600


class EntryProcessor:
    """Divide a anotação em trechos e gera os vetores que a busca usa."""

    def __init__(self, unit_of_work: UnitOfWorkFactory, embedder: Embedder, meter: Meter) -> None:
        self._unit_of_work = unit_of_work
        self._embedder = embedder
        self._meter = meter

    def process(self, entry_id: int) -> Outcome:
        with step("process_entry", entry_id=entry_id):
            outcome = self._process(entry_id)
            annotate(outcome=outcome.value)
            return outcome

    def reindex(self) -> Counter[Outcome]:
        """Refaz os vetores gerados por outro modelo."""
        with self._unit_of_work() as work:
            entry_ids = work.chunks.entry_ids_from_other_models(self._embedder.model)
            work.backlog.reopen(entry_ids)
        return Counter(self.process(entry_id) for entry_id in entry_ids)

    def _process(self, entry_id: int) -> Outcome:
        if self._meter.month_status().exceeded:
            return Outcome.WAITING_BUDGET
        claimed = self._claim(entry_id)
        if claimed is None:
            return Outcome.STALE
        try:
            texts = split_text(claimed.text)
            vectors = self._embedder.embed_documents(texts).vectors
            with step("save_chunks", chunk_count=len(texts)):
                return self._save(claimed, texts, vectors)
        except Exception as error:
            log_event("request_failed", error, operation="process_entry", entry_id=entry_id)
            return self._fail(claimed)

    def _claim(self, entry_id: int) -> Entry | None:
        with self._unit_of_work() as work:
            entry = work.entries.find_for_update(entry_id)
            if entry is None or not entry.start_processing(work.now()):
                return None
            work.entries.save(entry)
            return entry

    def _save(self, claimed: Entry, texts: list[str], vectors: list[list[float]]) -> Outcome:
        with self._unit_of_work() as work:
            entry = work.entries.find_for_update(claimed.id)
            if entry is None or not entry.is_same_run(claimed):
                return Outcome.STALE
            work.chunks.replace(entry.id, texts, vectors, self._embedder.model)
            entry.finish_processing()
            work.entries.save(entry)
            return Outcome.DONE

    def _fail(self, claimed: Entry) -> Outcome:
        with self._unit_of_work() as work:
            entry = work.entries.find_for_update(claimed.id)
            if entry is None or not entry.is_same_run(claimed):
                return Outcome.STALE
            entry.fail_processing()
            work.entries.save(entry)
        if entry.status != EntryStatus.FAILED:
            return Outcome.RETRY
        log_event("entry_failed", entry_id=entry.id, attempts=entry.attempts)
        return Outcome.FAILED


class PendingSweeper:
    """Reenvia o que ficou para trás: entradas pendentes ou interrompidas no meio."""

    def __init__(self, unit_of_work: UnitOfWorkFactory, meter: Meter, queue: Queue) -> None:
        self._unit_of_work = unit_of_work
        self._meter = meter
        self._queue = queue
        self._next_sweep = 0.0

    def sweep(self) -> int:
        if self._meter.month_status().exceeded:
            return 0
        with self._unit_of_work() as work:
            failed = work.backlog.fail_exhausted()
            work.backlog.release_stuck()
            entry_ids = work.backlog.pending_ids()
        for entry_id in failed:
            log_event("entry_failed", entry_id=entry_id, attempts=MAX_ATTEMPTS)
        self._queue.send_many(entry_ids)
        return len(entry_ids)

    def sweep_if_due(self) -> None:
        """Uma falha aqui não pode impedir a pessoa de abrir o diário."""
        if time.monotonic() < self._next_sweep:
            return
        self._next_sweep = time.monotonic() + SWEEP_INTERVAL_SECONDS
        try:
            self.sweep()
        except Exception as error:
            log_event("request_failed", error, operation="sweep")
