import numpy as np
import pandas as pd
import pytest

from quantlib.engine import Portfolio
from quantlib.events import Fill, Signal
from helpers import TS


def test_portfolio_equity_is_cash_plus_marked_positions():
    p = Portfolio(1000.0)
    p.apply_fill(Fill(TS, "A", 5.0, 100.0, 0.0))
    assert p.cash == pytest.approx(500.0)
    assert p.equity({"A": 120.0}) == pytest.approx(500.0 + 5 * 120.0)


def test_portfolio_fill_charges_commission_to_cash():
    p = Portfolio(1000.0)
    p.apply_fill(Fill(TS, "A", 5.0, 100.0, 2.0))
    assert p.cash == pytest.approx(1000.0 - 500.0 - 2.0)


def test_portfolio_turns_signal_into_one_order_per_symbol():
    orders = Portfolio(1000.0).orders_from_signal(Signal(TS, {"A": 0.5, "B": -0.25}))
    assert {(o.symbol, o.target_weight) for o in orders} == {("A", 0.5), ("B", -0.25)}


def test_portfolio_weights_after_a_fill():
    p = Portfolio(1000.0)
    p.apply_fill(Fill(TS, "A", 5.0, 100.0, 0.0))
    p.record(TS, {"A": 100.0})
    assert p.weights_history().loc[TS, "A"] == pytest.approx(0.5)
