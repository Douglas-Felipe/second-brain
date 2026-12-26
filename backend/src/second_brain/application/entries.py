from datetime import date

from second_brain.application.ports import Queue, UnitOfWorkFactory
from second_brain.domain.entry import Entry, EntryStatus, Period
from second_brain.shared.telemetry import log_event, step

FORGOTTEN_ANSWER = "(Resposta apagada: uma anotação citada mudou ou foi excluída.)"


class EntryService:
    """Guardar, ler, editar e excluir anotações."""

    def __init__(self, unit_of_work: UnitOfWorkFactory, queue: Queue) -> None:
        self._unit_of_work = unit_of_work
        self._queue = queue

    def create(self, text: str, entry_date: date) -> Entry:
        with self._unit_of_work() as work:
            entry = work.entries.add(text, entry_date)
        self._enqueue(entry)
        return entry

    def get(self, entry_id: int) -> Entry:
        with self._unit_of_work() as work:
            return work.entries.get(entry_id)

    def page(self, period: Period, limit: int, offset: int) -> tuple[list[Entry], int]:
        with self._unit_of_work() as work:
            return work.entries.page(period, limit, offset)

    def edit(self, entry_id: int, text: str, entry_date: date, version: int) -> Entry:
        with self._unit_of_work() as work:
            entry = work.entries.get_for_update(entry_id)
            if entry.edit(text, entry_date, version, work.now()):
                # O texto antigo some da busca e das respostas já, sem esperar a nova indexação.
                work.chunks.remove(entry_id)
                work.conversations.replace_answers_citing(entry_id, FORGOTTEN_ANSWER)
            work.entries.save(entry)
        self._enqueue(entry)
        return entry

    def retry(self, entry_id: int) -> Entry:
        with self._unit_of_work() as work:
            entry = work.entries.get_for_update(entry_id)
            entry.retry()
            work.entries.save(entry)
        self._enqueue(entry)
        return entry

    def delete(self, entry_id: int) -> None:
        with self._unit_of_work() as work:
            work.conversations.replace_answers_citing(entry_id, FORGOTTEN_ANSWER)
            work.entries.delete(entry_id)

    def _enqueue(self, entry: Entry) -> None:
        """A entrada já está salva; se a fila falhar, a varredura a reenvia."""
        if entry.status != EntryStatus.PENDING:
            return
        try:
            with step("enqueue_entry", entry_id=entry.id):
                self._queue.send(entry.id)
        except Exception as error:
            log_event("request_failed", error, operation="queue_send", entry_id=entry.id)
