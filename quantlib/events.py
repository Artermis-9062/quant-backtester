"""Events passed between engine components, one bar at a time."""

from dataclasses import dataclass, field

import pandas as pd


@dataclass(frozen=True)
class Bar:
    """One trading day for every symbol: prices[symbol] = {"Open","High","Low","Close"}."""

    timestamp: pd.Timestamp
    prices: dict = field(default_factory=dict)

    def price(self, symbol, name="Close"):
        return self.prices[symbol][name]


@dataclass(frozen=True)
class Signal:
    """Strategy output at the close of `timestamp`: desired portfolio weight per symbol."""

    timestamp: pd.Timestamp
    target_weights: dict


@dataclass(frozen=True)
class Order:
    """Request to move `symbol` to `target_weight` of portfolio equity. Sized when it fills."""

    timestamp: pd.Timestamp
    symbol: str
    target_weight: float


@dataclass(frozen=True)
class Fill:
    """A completed trade. quantity > 0 buys, < 0 sells; commission is in cash, always >= 0."""

    timestamp: pd.Timestamp
    symbol: str
    quantity: float
    price: float
    commission: float
