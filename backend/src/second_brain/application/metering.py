import time
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from second_brain.application.ports import (
    Embedder,
    EmbeddingResult,
    UnitOfWork,
    UnitOfWorkFactory,
)
from second_brain.domain.budget import (
    BudgetExceeded,
    BudgetStatus,
    LlmCall,
    PriceTable,
    Usage,
)
from second_brain.shared.telemetry import annotate, current_trace_id, log_event, step

ALERT_PERCENTAGES = (80, 100)


class Meter:
    """Registra cada chamada paga e compara o gasto do mês com o limite."""

    def __init__(
        self,
        unit_of_work: UnitOfWorkFactory,
        prices: PriceTable,
        monthly_limit_usd: Decimal,
        tz: ZoneInfo,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._unit_of_work = unit_of_work
        self._prices = prices
        self._limit = monthly_limit_usd
        self._tz = tz
        self._now = now

    def month_status(self) -> BudgetStatus:
        with self._unit_of_work() as work:
            return self._status(work)

    def ensure_budget(self) -> None:
        if self.month_status().exceeded:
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
        cost, budget = self._price(
            model, usage, outcome, Usage.estimated(input_chars, output_chars)
        )
        call = LlmCall(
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
        with self._unit_of_work() as work:
            # Um registro por vez, para que exatamente um perceba cada limite cruzado.
            work.usage.lock()
            spent_before = self._status(work).spent_usd
            work.usage.add(call)
        _report(call)
        self._report_crossed_thresholds(spent_before, budget)

    def _status(self, work: UnitOfWork) -> BudgetStatus:
        local_now = self._now().astimezone(self._tz)
        month_start = local_now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        spent, has_unknown_costs = work.usage.totals_since(month_start)
        return BudgetStatus(spent, self._limit, has_unknown_costs)

    def _price(
        self, model: str, usage: Usage | None, outcome: str, estimate: Usage
    ) -> tuple[Decimal | None, Decimal]:
        """O custo certo, se houver, e o valor que conta no limite."""
        limit_price = self._prices.known_or_worst(model)
        if usage and outcome == "ok":
            known = self._prices.known(model)
            return usage.cost(known) if known else None, usage.cost(limit_price)
        # Uma chamada interrompida é cobrada, mas informa os tokens só em parte ou não informa.
        reported = usage.cost(limit_price) if usage else Decimal(0)
        return None, max(reported, estimate.cost(limit_price))

    def _report_crossed_thresholds(self, spent_before: Decimal, added: Decimal) -> None:
        for percentage in ALERT_PERCENTAGES:
            if spent_before < self._limit * percentage / 100 <= spent_before + added:
                log_event("budget_threshold", threshold=percentage)


def _report(call: LlmCall) -> None:
    measured = {
        "input_tokens": call.input_tokens,
        "output_tokens": call.output_tokens,
        "cached_tokens": call.cached_tokens,
        "cost_usd": float(call.cost_usd) if call.cost_usd is not None else None,
    }
    annotate(outcome=call.outcome, **measured)
    log_event(
        "llm_call",
        operation=call.operation,
        model=call.model,
        outcome=call.outcome,
        duration_ms=call.duration_ms,
        **measured,
    )


class MeteredEmbedder:
    """Acrescenta medição a qualquer `Embedder`, inclusive quando ele falha."""

    def __init__(self, embedder: Embedder, meter: Meter) -> None:
        self._embedder = embedder
        self._meter = meter

    @property
    def model(self) -> str:
        return self._embedder.model

    def embed_documents(self, texts: list[str]) -> EmbeddingResult:
        chars = sum(map(len, texts))
        return self._measure(
            "embed_documents", chars, lambda: self._embedder.embed_documents(texts)
        )

    def embed_query(self, text: str) -> EmbeddingResult:
        return self._measure("embed_query", len(text), lambda: self._embedder.embed_query(text))

    def _measure(
        self, operation: str, input_chars: int, call: Callable[[], EmbeddingResult]
    ) -> EmbeddingResult:
        with step(operation, model=self.model):
            started = time.monotonic()
            result = None
            try:
                result = call()
                return result
            finally:
                self._meter.record(
                    operation,
                    self.model,
                    Usage(result.input_tokens, 0) if result else None,
                    round((time.monotonic() - started) * 1000),
                    "ok" if result else "error",
                    input_chars,
                )
