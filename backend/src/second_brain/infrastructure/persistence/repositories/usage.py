from dataclasses import asdict
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from second_brain.domain.budget import LlmCall
from second_brain.infrastructure.persistence.records import LlmUsageRecord


class SqlUsageRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def lock(self) -> None:
        self._session.execute(select(func.pg_advisory_xact_lock(func.hashtext("llm_usage"))))

    def totals_since(self, moment: datetime) -> tuple[Decimal, bool]:
        """O total que conta no limite e se há chamadas com custo desconhecido."""
        spent, unknown = self._session.execute(
            select(
                func.coalesce(func.sum(LlmUsageRecord.budget_usd), 0),
                func.count().filter(LlmUsageRecord.cost_usd.is_(None)),
            ).where(LlmUsageRecord.created_at >= moment)
        ).one()
        return Decimal(spent), unknown > 0

    def add(self, call: LlmCall) -> None:
        self._session.add(LlmUsageRecord(**asdict(call)))
