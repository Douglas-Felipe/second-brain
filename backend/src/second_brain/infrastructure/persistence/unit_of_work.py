from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from second_brain.infrastructure.persistence.engine import SessionFactory
from second_brain.infrastructure.persistence.repositories.access import (
    SqlDemoQuestionRepository,
    SqlLoginAttemptRepository,
)
from second_brain.infrastructure.persistence.repositories.chunks import SqlChunkRepository
from second_brain.infrastructure.persistence.repositories.conversations import (
    SqlConversationRepository,
)
from second_brain.infrastructure.persistence.repositories.entries import (
    SqlArchiveRepository,
    SqlBacklogRepository,
    SqlEntryRepository,
)
from second_brain.infrastructure.persistence.repositories.usage import SqlUsageRepository


class SqlUnitOfWork:
    def __init__(self, session: Session) -> None:
        self._session = session
        self.entries = SqlEntryRepository(session)
        self.backlog = SqlBacklogRepository(session)
        self.archive = SqlArchiveRepository(session)
        self.chunks = SqlChunkRepository(session)
        self.conversations = SqlConversationRepository(session)
        self.usage = SqlUsageRepository(session)
        self.login_attempts = SqlLoginAttemptRepository(session)
        self.demo_questions = SqlDemoQuestionRepository(session)

    def now(self) -> datetime:
        """O relógio do banco, o mesmo para todas as instâncias."""
        return self._session.scalars(select(func.now())).one()


class SqlUnitOfWorkFactory:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    @contextmanager
    def __call__(self) -> Generator[SqlUnitOfWork]:
        with self._session_factory.begin() as session:
            yield SqlUnitOfWork(session)
