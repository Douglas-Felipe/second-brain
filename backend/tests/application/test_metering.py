from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from second_brain.application.metering import Meter
from second_brain.domain.budget import BudgetExceeded, Usage
from second_brain.infrastructure.ai.prices import load_prices
from second_brain.infrastructure.persistence.records import LlmUsageRecord

MUSE = "vertex_meta:muse-ember-1.1"
SAO_PAULO = ZoneInfo("America/Sao_Paulo")


class Clock:
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def meter(unit_of_work, clock):
    return Meter(unit_of_work, load_prices(), Decimal("0.10"), SAO_PAULO, now=clock)


@pytest.fixture
def last_usage(session_factory):
    def last():
        with session_factory() as session:
            return session.scalars(
                select(LlmUsageRecord).order_by(LlmUsageRecord.id.desc())
            ).first()

    return last


def test_cost_separates_cached_tokens(meter, last_usage):
    # 1M de entrada, sendo 400 mil em cache, e 100 mil de saída
    meter.record("answer", MUSE, Usage(1_000_000, 100_000, 400_000), 10, "ok", 0)
    assert last_usage().cost_usd == Decimal("0.0778")
    assert last_usage().budget_usd == Decimal("0.0778")


def test_unknown_model_has_unknown_cost_but_consumes_budget(meter, last_usage):
    meter.record("answer", "novo:modelo", Usage(1000, 1000, 0), 10, "ok", 0)
    assert last_usage().cost_usd is None
    assert last_usage().budget_usd > 0
    assert meter.month_status().has_unknown_costs


def test_failed_call_without_usage_is_estimated_from_input_chars(meter, last_usage):
    meter.record("answer", MUSE, None, 10, "error", 4_000_000)
    usage = last_usage()
    assert (usage.outcome, usage.input_tokens, usage.cost_usd) == ("error", None, None)
    assert usage.budget_usd == Decimal("0.07")


def test_budget_blocks_at_100_percent(meter):
    meter.ensure_budget()
    meter.record("answer", MUSE, Usage(1_000_000, 0, 0), 10, "ok", 0)
    meter.ensure_budget()
    assert meter.month_status().ratio == Decimal("0.7")
    meter.record("answer", MUSE, Usage(1_000_000, 0, 0), 10, "ok", 0)
    with pytest.raises(BudgetExceeded):
        meter.ensure_budget()


def test_month_boundary_uses_configured_timezone(meter, clock):
    clock.now = datetime(2027, 1, 1, 2, 30, tzinfo=UTC)  # 31/12 às 23h30 em São Paulo
    meter.record("answer", MUSE, Usage(1_000_000, 0, 0), 10, "ok", 0)
    assert meter.month_status().spent_usd == Decimal("0.07")
    clock.now = datetime(2027, 1, 1, 3, 30, tzinfo=UTC)
    assert meter.month_status().spent_usd == 0


def test_budget_route(client):
    assert client.get("/api/budget").json() == {
        "spent_usd": 0,
        "limit_usd": 10,
        "ratio": 0,
        "exceeded": False,
        "has_unknown_costs": False,
    }
