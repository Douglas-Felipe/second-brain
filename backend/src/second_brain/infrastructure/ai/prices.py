import tomllib
from decimal import Decimal
from importlib.resources import files

from second_brain.domain.budget import Price, PriceTable


def load_prices() -> PriceTable:
    raw = files("second_brain.infrastructure.ai").joinpath("prices.toml").read_text("utf-8")
    return PriceTable(
        {
            model: Price(**{name: Decimal(value) for name, value in price.items()})
            for model, price in tomllib.loads(raw, parse_float=Decimal).items()
        }
    )
