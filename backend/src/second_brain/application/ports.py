"""O que os casos de uso precisam do mundo externo. A infraestrutura implementa."""

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from second_brain.application.archive import ArchivedEntry
from second_brain.domain.budget import LlmCall
from second_brain.domain.conversation import Message
from second_brain.domain.entry import Entry, Period
from second_brain.domain.search import Passage


class EntryRepository(Protocol):
    def add(self, text: str, entry_date: date) -> Entry: ...

    def get(self, entry_id: int) -> Entry: ...

    def find_for_update(self, entry_id: int) -> Entry | None: ...

    def get_for_update(self, entry_id: int) -> Entry: ...

    def page(self, period: Period, limit: int, offset: int) -> tuple[list[Entry], int]: ...

    def dates(self, entry_ids: set[int]) -> dict[int, date]: ...

    def save(self, entry: Entry) -> None: ...

    def delete(self, entry_id: int) -> None: ...


class BacklogRepository(Protocol):
    """Operações em lote sobre as entradas que esperam processamento."""

    def fail_exhausted(self) -> list[int]: ...

    def release_stuck(self) -> None: ...

    def pending_ids(self) -> list[int]: ...

    def reopen(self, entry_ids: list[int]) -> None: ...


class ArchiveRepository(Protocol):
    def all_entries(self) -> list[Entry]: ...

    def lock_and_count(self) -> int: ...

    def clear(self) -> None: ...

    def restore(self, entries: Sequence[ArchivedEntry]) -> None: ...


class ChunkRepository(Protocol):
    def replace(
        self, entry_id: int, texts: list[str], vectors: list[list[float]], model: str
    ) -> None: ...

    def remove(self, entry_id: int) -> None: ...

    def closest(
        self,
        vector: list[float],
        model: str,
        min_similarity: float,
        period: Period,
        limit: int,
        per_entry: int,
    ) -> list[int]: ...

    def matching(self, query: str, period: Period, limit: int, per_entry: int) -> list[int]: ...

    def passages(self, chunk_ids: list[int]) -> list[Passage]: ...

    def has_gaps(self, period: Period, model: str | None) -> bool:
        """Há entradas do período sem trechos ou, se houver `model`, trechos de outro modelo."""
        ...

    def entry_ids_from_other_models(self, model: str) -> list[int]: ...


class ConversationRepository(Protocol):
    def latest(self, conversation_id: UUID, limit: int) -> list[Message]: ...

    def start(self) -> UUID: ...

    def add(self, conversation_id: UUID, messages: Sequence[Message]) -> None: ...

    def replace_answers_citing(self, entry_id: int, text: str) -> None: ...


class UsageRepository(Protocol):
    def lock(self) -> None: ...

    def totals_since(self, moment: datetime) -> tuple[Decimal, bool]: ...

    def add(self, call: LlmCall) -> None: ...


class LoginAttemptRepository(Protocol):
    def lock_and_count_recent(self, ip_hash: str, window: timedelta) -> int: ...

    def add(self, ip_hash: str) -> None: ...

    def clear(self, ip_hash: str) -> None: ...


class DemoQuestionRepository(Protocol):
    def lock_and_count(self, visitor_hash: str, since: datetime) -> tuple[int, int]: ...

    def add(self, visitor_hash: str) -> None: ...


class UnitOfWork(Protocol):
    """Uma transação: confirma ao sair do bloco e desfaz se houver exceção."""

    @property
    def entries(self) -> EntryRepository: ...

    @property
    def backlog(self) -> BacklogRepository: ...

    @property
    def archive(self) -> ArchiveRepository: ...

    @property
    def chunks(self) -> ChunkRepository: ...

    @property
    def conversations(self) -> ConversationRepository: ...

    @property
    def usage(self) -> UsageRepository: ...

    @property
    def login_attempts(self) -> LoginAttemptRepository: ...

    @property
    def demo_questions(self) -> DemoQuestionRepository: ...

    def now(self) -> datetime: ...


type UnitOfWorkFactory = Callable[[], AbstractContextManager[UnitOfWork]]


class EmbeddingError(Exception):
    """Falha do provedor. A mensagem nunca contém o texto enviado."""


@dataclass(frozen=True)
class EmbeddingResult:
    vectors: list[list[float]]
    input_tokens: int


class Embedder(Protocol):
    @property
    def model(self) -> str: ...

    def embed_documents(self, texts: list[str]) -> EmbeddingResult: ...

    def embed_query(self, text: str) -> EmbeddingResult: ...


class Queue(Protocol):
    def send(self, entry_id: int) -> None: ...

    def send_many(self, entry_ids: list[int]) -> None: ...


class BackupStorage(Protocol):
    def save(self, name: str, content: bytes) -> str:
        """Guarda o arquivo e devolve onde ele ficou."""
        ...
