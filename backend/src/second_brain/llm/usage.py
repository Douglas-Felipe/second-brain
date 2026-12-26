import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from importlib.resources import files
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from second_brain.db import SessionFactory
from second_brain.models import LlmUsage
from second_brain.telemetry import annotate, current_trace_id, log_event

MILLION = Decimal(1_000_000)
CHARS_PER_TOKEN = 4
ALERT_PERCENTAGES = (80, 100)


class BudgetExceeded(Exception):
    pass


@dataclass(frozen=True)
class Price:
    input: Decimal
    output: Decimal
    cached: Decimal


@dataclass(frozen=True)
class Usage:
    """`input_tokens` inclui os tokens em cache."""

    input_tokens: int
    output_tokens: int
    cached_tokens: int = 0

    def cost(self, price: Price) -> Decimal:
        fresh = self.input_tokens - self.cached_tokens
        return (
            fresh * price.input
            + self.cached_tokens * price.cached
            + self.output_tokens * price.output
        ) / MILLION


@dataclass(frozen=True)
class BudgetStatus:
    spent_usd: Decimal
    limit_usd: Decimal
    has_unknown_costs: bool

    @property
    def ratio(self) -> Decimal:
        return self.spent_usd / self.limit_usd


def load_prices() -> dict[str, Price]:
    raw = files("second_brain").joinpath("prices.toml").read_text(encoding="utf-8")
    return {
        model: Price(**{name: Decimal(value) for name, value in price.items()})
        for model, price in tomllib.loads(raw, parse_float=Decimal).items()
    }


class Meter:
    def __init__(
        self,
        session_factory: SessionFactory,
        prices: dict[str, Price],
        monthly_limit_usd: Decimal,
        tz: ZoneInfo,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._session_factory = session_factory
        self._prices = prices
        self._limit = monthly_limit_usd
        self._tz = tz
        self._now = now
        # Sem preço cadastrado, o limite supõe o pior caso conhecido.
        self._worst_price = Price(
            input=max(price.input for price in prices.values()),
            output=max(price.output for price in prices.values()),
            cached=max(price.input for price in prices.values()),
        )

    def month_status(self) -> BudgetStatus:
        with self._session_factory() as session:
            return self._status(session)

    def _status(self, session: Session) -> BudgetStatus:
        month_start = (
            self._now()
            .astimezone(self._tz)
            .replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        )
        spent, unknown = session.execute(
            select(
                func.coalesce(func.sum(LlmUsage.budget_usd), 0),
                func.count().filter(LlmUsage.cost_usd.is_(None)),
            ).where(LlmUsage.created_at >= month_start)
        ).one()
        return BudgetStatus(Decimal(spent), self._limit, unknown > 0)

    def ensure_budget(self) -> None:
        if self.month_status().ratio >= 1:
            raise BudgetExceeded

    def record(
        self,
        operation: str,
        model: str,
        usage: Usage | None,
        duration_ms: int,
        outcome: str,
        input_chars: int,
        output_chars: int = 0,
    ) -> None:
        price = self._prices.get(model)
        complete = usage is not None and outcome == "ok"
        cost = usage.cost(price) if usage and price and complete else None
        budget = usage.cost(price or self._worst_price) if usage else Decimal(0)
        if not complete:
            # Uma chamada interrompida é cobrada, mas informa os tokens só em parte ou não informa.
            estimate = Usage(input_chars // CHARS_PER_TOKEN, output_chars // CHARS_PER_TOKEN)
            budget = max(budget, estimate.cost(price or self._worst_price))
        with self._session_factory.begin() as session:
            # Um registro por vez, para que exatamente um perceba cada limite cruzado.
            session.execute(select(func.pg_advisory_xact_lock(func.hashtext("llm_usage"))))
            before = self._status(session).spent_usd
            session.add(
                LlmUsage(
                    created_at=self._now(),
                    operation=operation,
                    model=model,
                    input_tokens=usage.input_tokens if usage else None,
                    output_tokens=usage.output_tokens if usage else None,
                    cached_tokens=usage.cached_tokens if usage else None,
                    cost_usd=cost,
                    budget_usd=budget,
                    duration_ms=duration_ms,
                    outcome=outcome,
                    trace_id=current_trace_id(),
                )
            )
        measured: dict[str, int | float | None] = {
            "input_tokens": usage.input_tokens if usage else None,
            "output_tokens": usage.output_tokens if usage else None,
            "cached_tokens": usage.cached_tokens if usage else None,
            "cost_usd": float(cost) if cost is not None else None,
        }
        annotate(outcome=outcome, **measured)
        log_event(
            "llm_call",
            None,
            operation=operation,
            model=model,
            outcome=outcome,
            duration_ms=duration_ms,
            **measured,
        )
        for percentage in ALERT_PERCENTAGES:
            if before < self._limit * percentage / 100 <= before + budget:
                log_event("budget_threshold", threshold=percentage)
