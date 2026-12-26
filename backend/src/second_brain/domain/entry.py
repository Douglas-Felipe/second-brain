from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum

MAX_ENTRY_CHARS = 100_000
MAX_ATTEMPTS = 3
# Menor que a espera da fila (360 s): um processamento interrompido é retomado por ela.
STUCK_AFTER = timedelta(minutes=5)


class EntryNotFound(Exception):
    pass


class EntryChanged(Exception):
    """A pessoa editou a partir de uma versão que já não é a atual."""


class InvalidText(ValueError):
    """A mensagem é mostrada à pessoa e nunca contém o texto recusado."""


class EntryStatus(StrEnum):
    PENDING = "pendente"
    PROCESSING = "processando"
    READY = "pronta"
    FAILED = "falhou"


def validate_storable(text: str) -> str:
    """Recusa o que o Postgres não consegue guardar."""
    try:
        text.encode()
    except UnicodeEncodeError:
        text = "\0"
    if "\0" in text:
        raise InvalidText("O texto tem um caractere que não pode ser guardado.")
    return text


def validate_entry_text(text: str) -> str:
    validate_storable(text)
    if not text.strip():
        raise InvalidText("Escreva algo antes de guardar.")
    if len(text) > MAX_ENTRY_CHARS:
        raise InvalidText("A anotação passa do limite de 100.000 caracteres.")
    return text


@dataclass(frozen=True)
class Period:
    """As duas pontas entram no período. Uma ponta vazia não limita."""

    start: date | None = None
    end: date | None = None


@dataclass
class Entry:
    id: int
    text: str
    entry_date: date
    status: EntryStatus
    attempts: int
    version: int
    created_at: datetime
    updated_at: datetime
    processing_started_at: datetime | None

    def edit(self, text: str, entry_date: date, version: int, now: datetime) -> bool:
        """`version` é a que a pessoa estava vendo. Devolve se o texto mudou."""
        if version != self.version:
            raise EntryChanged
        text_changed = text != self.text
        self.entry_date = entry_date
        self.updated_at = now
        if text_changed:
            self.text = text
            self.version += 1
            self._reopen()
        return text_changed

    def retry(self) -> None:
        if self.status == EntryStatus.FAILED:
            self._reopen()

    def start_processing(self, now: datetime) -> bool:
        """Reserva a entrada para uma execução, se nenhuma outra estiver com ela."""
        if self.status in (EntryStatus.READY, EntryStatus.FAILED):
            return False
        started = self.processing_started_at
        if self.status == EntryStatus.PROCESSING and started and now - started < STUCK_AFTER:
            return False
        self.status = EntryStatus.PROCESSING
        self.attempts += 1
        self.processing_started_at = now
        return True

    def is_same_run(self, claimed: "Entry") -> bool:
        """Só a execução que reservou esta versão pode gravar o resultado."""
        return (
            self.status == EntryStatus.PROCESSING
            and self.version == claimed.version
            and self.processing_started_at == claimed.processing_started_at
        )

    def finish_processing(self) -> None:
        self.status = EntryStatus.READY
        self.attempts = 0

    def fail_processing(self) -> None:
        exhausted = self.attempts >= MAX_ATTEMPTS
        self.status = EntryStatus.FAILED if exhausted else EntryStatus.PENDING

    def _reopen(self) -> None:
        self.status = EntryStatus.PENDING
        self.attempts = 0
