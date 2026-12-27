from datetime import datetime, timedelta

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from second_brain.infrastructure.persistence.records import DemoQuestionRecord, LoginAttemptRecord


class SqlLoginAttemptRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def lock_and_count_recent(self, ip_hash: str, window: timedelta) -> int:
        # Uma contagem por vez, para que tentativas simultâneas não passem do limite.
        self._session.execute(text("LOCK TABLE login_attempts IN EXCLUSIVE MODE"))
        recent = select(func.count()).where(
            LoginAttemptRecord.ip_hash == ip_hash,
            LoginAttemptRecord.created_at > func.now() - window,
        )
        return self._session.scalar(recent) or 0

    def add(self, ip_hash: str) -> None:
        self._session.add(LoginAttemptRecord(ip_hash=ip_hash))

    def clear(self, ip_hash: str) -> None:
        self._session.execute(
            delete(LoginAttemptRecord).where(LoginAttemptRecord.ip_hash == ip_hash)
        )


class SqlDemoQuestionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def lock_and_count(self, visitor_hash: str, since: datetime) -> tuple[int, int]:
        """Total do período e quantas são deste visitante."""
        # Uma contagem por vez, para que perguntas simultâneas não passem do limite.
        self._session.execute(text("LOCK TABLE demo_questions IN EXCLUSIVE MODE"))
        from_visitor = DemoQuestionRecord.visitor_hash == visitor_hash
        total, own = self._session.execute(
            select(func.count(), func.count().filter(from_visitor)).where(
                DemoQuestionRecord.created_at >= since
            )
        ).one()
        return total, own

    def add(self, visitor_hash: str) -> None:
        self._session.add(DemoQuestionRecord(visitor_hash=visitor_hash))
