import pandas as pd
import pytest

from quantlib.engine import DataHandler
from quantlib.events import Bar, Fill, Order, Signal


def ohlc(closes, start="2020-01-01"):
    idx = pd.bdate_range(start, periods=len(closes))
    c = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"Open": c - 0.5, "High": c + 1, "Low": c - 1, "Close": c})


def test_events_are_plain_value_objects():
    ts = pd.Timestamp("2020-01-02")
    assert Signal(ts, {"A": 1.0}).target_weights == {"A": 1.0}
    assert Order(ts, "A", 0.5).target_weight == 0.5
    f = Fill(ts, "A", 10.0, 100.0, 0.1)
    assert (f.quantity, f.price, f.commission) == (10.0, 100.0, 0.1)
    bar = Bar(ts, {"A": {"Open": 1.0, "High": 2.0, "Low": 0.5, "Close": 1.5}})
    assert bar.price("A", "Close") == 1.5


def test_yields_one_bar_per_row_in_order():
    dh = DataHandler({"A": ohlc([10, 11, 12])})
    bars = list(dh.bars())
    assert [b.price("A", "Close") for b in bars] == [10, 11, 12]
    assert [b.timestamp for b in bars] == list(ohlc([10, 11, 12]).index)


def test_history_contains_only_the_past_and_present():
    dh = DataHandler({"A": ohlc([10, 11, 12, 13])})
    seen = []
    for bar in dh.bars():
        h = dh.history("A")
        seen.append(len(h))
        assert h.index[-1] == bar.timestamp  # never ahead of the current bar
    assert seen == [1, 2, 3, 4]


def test_history_before_first_bar_is_an_error():
    dh = DataHandler({"A": ohlc([10, 11])})
    with pytest.raises(RuntimeError):
        dh.history("A")


def test_history_is_a_copy_so_strategies_cannot_corrupt_data():
    dh = DataHandler({"A": ohlc([10, 11, 12])})
    next(dh.bars())
    h = dh.history("A")
    h.iloc[0, 0] = 999.0
    assert dh.history("A").iloc[0, 0] != 999.0


def test_multiple_symbols_are_aligned_on_common_dates():
    a = ohlc([10, 11, 12, 13])
    b = ohlc([20, 21, 22, 23]).iloc[1:]  # B starts a day later
    dh = DataHandler({"A": a, "B": b})
    bars = list(dh.bars())
    assert len(bars) == 3
    assert bars[0].timestamp == b.index[0]
    assert set(bars[0].prices) == {"A", "B"}


def test_rejects_bad_prices():
    bad = ohlc([10, 11, 12])
    bad.iloc[1, bad.columns.get_loc("Close")] = -1.0
    with pytest.raises(ValueError):
        DataHandler({"A": bad})
