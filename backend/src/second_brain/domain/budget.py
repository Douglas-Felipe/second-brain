from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

MILLION = Decimal(1_000_000)
CHARS_PER_TOKEN = 4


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

    @classmethod
    def estimated(cls, input_chars: int, output_chars: int) -> "Usage":
        return cls(input_chars // CHARS_PER_TOKEN, output_chars // CHARS_PER_TOKEN)

    def cost(self, price: Price) -> Decimal:
        fresh = self.input_tokens - self.cached_tokens
        return (
            fresh * price.input
            + self.cached_tokens * price.cached
            + self.output_tokens * price.output
        ) / MILLION


class PriceTable:
    def __init__(self, prices: Mapping[str, Price]) -> None:
        self._prices = prices
        self._worst = Price(
            input=max(price.input for price in prices.values()),
            output=max(price.output for price in prices.values()),
            cached=max(price.input for price in prices.values()),
        )

    def known(self, model: str) -> Price | None:
        return self._prices.get(model)

    def known_or_worst(self, model: str) -> Price:
        """Sem preço cadastrado, o limite supõe o pior caso conhecido."""
        return self._prices.get(model, self._worst)


@dataclass(frozen=True)
class BudgetStatus:
    spent_usd: Decimal
    limit_usd: Decimal
    has_unknown_costs: bool

    @property
    def ratio(self) -> Decimal:
        return self.spent_usd / self.limit_usd

    @property
    def exceeded(self) -> bool:
        return self.ratio >= 1


@dataclass(frozen=True)
class LlmCall:
    """Uma chamada paga. `cost_usd` é o custo certo; `budget_usd` é o que conta no limite."""

    created_at: datetime
    operation: str
    model: str
    input_tokens: int | None
    output_tokens: int | None
    cached_tokens: int | None
    cost_usd: Decimal | None
    budget_usd: Decimal
    duration_ms: int
    outcome: str
    trace_id: str | None
