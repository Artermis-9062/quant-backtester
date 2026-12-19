import numpy as np
import pandas as pd
import pytest

from quantlib.engine import ExecutionHandler, Portfolio
from quantlib.events import Bar, Fill, Order
from helpers import TS, bar


def test_fill_on_must_be_known():
    with pytest.raises(ValueError):
        ExecutionHandler(fill_on="whenever")


def test_next_close_fills_at_close_and_next_open_at_open():
    b = bar(110.0, open_=105.0)
    for mode, expect in [("next_close", 110.0), ("next_open", 105.0)]:
        fills = ExecutionHandler(fill_on=mode).execute([Order(TS, "A", 0.5)], b, Portfolio(1000.0))
        assert fills[0].price == pytest.approx(expect)


def test_sizing_is_target_weight_times_equity_over_price():
    fills = ExecutionHandler().execute([Order(TS, "A", 0.5)], bar(100.0), Portfolio(1000.0))
    assert fills[0].quantity == pytest.approx(5.0)  # 0.5 * 1000 / 100


def test_sizing_trades_only_the_difference_from_current_position():
    p = Portfolio(1000.0)
    p.apply_fill(Fill(TS, "A", 5.0, 100.0, 0.0))  # now 500 cash + 5 shares = 1000 equity
    fills = ExecutionHandler().execute([Order(TS, "A", 1.0)], bar(100.0), p)
    assert fills[0].quantity == pytest.approx(5.0)  # 10 shares wanted, 5 held


def test_no_fill_when_already_at_target():
    p = Portfolio(1000.0)
    p.apply_fill(Fill(TS, "A", 5.0, 100.0, 0.0))
    assert ExecutionHandler().execute([Order(TS, "A", 0.5)], bar(100.0), p) == []


def test_commission_is_bps_of_traded_notional():
    fills = ExecutionHandler(commission_bps=10).execute([Order(TS, "A", 0.5)], bar(100.0), Portfolio(1000.0))
    assert fills[0].commission == pytest.approx(0.5)  # 10 bps of $500


def test_spread_makes_buys_worse_and_sells_worse():
    ex = ExecutionHandler(spread_bps=20)  # half-spread of 10 bps paid each way
    buy = ex.execute([Order(TS, "A", 0.5)], bar(100.0), Portfolio(1000.0))[0]
    assert buy.price == pytest.approx(100.1)
    p = Portfolio(1000.0)
    p.apply_fill(Fill(TS, "A", 5.0, 100.0, 0.0))
    sell = ex.execute([Order(TS, "A", 0.0)], bar(100.0), p)[0]
    assert sell.price == pytest.approx(99.9)


def test_whole_shares_round_toward_zero():
    ex = ExecutionHandler(fractional=False)
    assert ex.execute([Order(TS, "A", 0.55)], bar(100.0), Portfolio(1000.0))[0].quantity == 5.0
    assert ex.execute([Order(TS, "A", -0.55)], bar(100.0), Portfolio(1000.0))[0].quantity == -5.0


def test_orders_in_one_bar_are_sized_against_the_same_equity():
    b = Bar(TS, {"A": {"Open": 100, "High": 101, "Low": 99, "Close": 100},
                 "B": {"Open": 50, "High": 51, "Low": 49, "Close": 50}})
    fills = ExecutionHandler().execute([Order(TS, "A", 0.5), Order(TS, "B", 0.5)], b, Portfolio(1000.0))
    assert {f.symbol: f.quantity for f in fills} == {"A": pytest.approx(5.0), "B": pytest.approx(10.0)}
