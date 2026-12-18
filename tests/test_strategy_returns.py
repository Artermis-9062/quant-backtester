import numpy as np
import pandas as pd
import pytest

from quantlib.data import load_prices
from quantlib.metrics import (
    max_drawdown,
    sharpe_ratio,
    simple_returns,
    summarize,
)
from quantlib.research import strategy_returns


def series(values):
    idx = pd.bdate_range("2020-01-01", periods=len(values))
    return pd.Series(values, index=idx, dtype=float)


# ---------- the lag rule: known values ----------


def test_lag_zero_is_rejected():
    s, r = series([1, 1, 1]), series([0.01, 0.02, 0.03])
    with pytest.raises(ValueError):
        strategy_returns(s, r, lag=0)


def test_negative_lag_is_rejected():
    s, r = series([1, 1, 1]), series([0.01, 0.02, 0.03])
    with pytest.raises(ValueError):
        strategy_returns(s, r, lag=-1)


def test_lag_one_known_values():
    signal = series([1, 0, 1, 1])
    returns = series([0.10, 0.20, -0.30, 0.40])
    # position = signal.shift(1) = [NaN, 1, 0, 1] -> pnl = [NaN, 0.20, 0.0, 0.40]
    out = strategy_returns(signal, returns, lag=1)
    assert np.allclose(out.values, [0.20, 0.0, 0.40])
    assert list(out.index) == list(returns.index[1:])


def test_first_lag_days_are_dropped():
    signal, returns = series([1] * 10), series([0.01] * 10)
    assert len(strategy_returns(signal, returns, lag=1)) == 9
    assert len(strategy_returns(signal, returns, lag=2)) == 8


def test_signal_on_day_t_earns_return_of_day_t_plus_lag():
    returns = series([0.01, 0.02, 0.03, 0.04, 0.05, 0.06])
    signal = series([0, 0, 1, 0, 0, 0])  # a single "buy" signal at the close of day 2
    one = strategy_returns(signal, returns, lag=1)
    two = strategy_returns(signal, returns, lag=2)
    assert np.isclose(
        one.loc[returns.index[3]], 0.04
    )  # earns day 3's return, one day later
    assert np.isclose(one.sum(), 0.04)  # ...and nothing on any other day
    assert np.isclose(two.sum(), 0.05)  # next_close fill: earns day 4's return instead


def test_buy_and_hold_equals_returns_after_the_lag_window():
    returns = series(np.linspace(-0.02, 0.03, 12))
    out = strategy_returns(series([1] * 12), returns, lag=1)
    assert np.allclose(out.values, returns.values[1:])


def test_lag_two_is_lag_one_with_a_signal_delayed_one_more_day():
    rng = np.random.default_rng(0)
    returns = series(rng.normal(0, 0.01, 50))
    signal = series(rng.choice([0.0, 1.0], 50))
    a = strategy_returns(signal, returns, lag=2)
    b = strategy_returns(signal.shift(1), returns, lag=1)
    assert np.allclose(a.values, b.values)


# ---------- the leak tests ----------


def test_leak_pnl_on_day_t_ignores_signal_from_day_t_or_later():
    rng = np.random.default_rng(1)
    returns = series(rng.normal(0, 0.01, 60))
    signal = series(rng.choice([-1.0, 0.0, 1.0], 60))
    base = strategy_returns(signal, returns, lag=1)
    k = 30
    poked = signal.copy()
    poked.iloc[k] = 5.0  # wildly change the signal at day k
    after = strategy_returns(poked, returns, lag=1)
    # every P&L day up to and including day k must be untouched; only day k+1 onward may change
    assert np.allclose(base.loc[: returns.index[k]], after.loc[: returns.index[k]])
    assert not np.isclose(
        base.loc[returns.index[k + 1]], after.loc[returns.index[k + 1]]
    )


def test_leak_same_day_signal_earns_nothing_special_through_strategy_returns():
    rng = np.random.default_rng(2)
    returns = series(rng.normal(0.0, 0.01, 2000))  # pure noise: nothing is predictable
    cheat = np.sign(
        returns
    )  # "signal" that uses the very day's return it will be paid on
    naive = (
        cheat * returns
    )  # the forbidden same-day multiply: equals |return| every day
    honest = strategy_returns(cheat, returns, lag=1)
    assert sharpe_ratio(naive) > 10.0  # absurdly good: the tell-tale sign of a leak
    assert abs(sharpe_ratio(honest)) < 1.5  # through the lag rule it is just noise


def test_leak_random_signal_has_no_edge():
    rng = np.random.default_rng(3)
    returns = series(rng.normal(0.0004, 0.01, 3000))
    sharpes = []
    for _ in range(20):
        signal = series(rng.choice([0.0, 1.0], 3000))
        sharpes.append(sharpe_ratio(strategy_returns(signal, returns, lag=1)))
    assert (
        abs(np.mean(sharpes) - sharpe_ratio(returns) / 2) < 0.5
    )  # about half as invested


# ---------- multi-asset ----------


def test_multi_asset_sums_weight_times_return():
    idx = pd.bdate_range("2020-01-01", periods=4)
    w = pd.DataFrame({"A": [0.5, 0.5, 0.0, 0.0], "B": [0.5, 0.5, 1.0, 1.0]}, index=idx)
    r = pd.DataFrame({"A": [0.1, 0.2, 0.3, 0.4], "B": [0.0, 0.1, 0.2, 0.3]}, index=idx)
    out = strategy_returns(w, r, lag=1)
    # each day uses YESTERDAY's weights times TODAY's returns:
    # day1: (.5,.5)·(.2,.1) = .15 ; day2: (.5,.5)·(.3,.2) = .25 ; day3: (0,1)·(.4,.3) = .30
    assert np.allclose(out.values, [0.15, 0.25, 0.30])


def test_multi_asset_first_row_is_dropped_not_counted_as_zero():
    idx = pd.bdate_range("2020-01-01", periods=3)
    w = pd.DataFrame({"A": [1.0] * 3, "B": [0.0] * 3}, index=idx)
    r = pd.DataFrame({"A": [0.01] * 3, "B": [0.02] * 3}, index=idx)
    assert len(strategy_returns(w, r, lag=1)) == 2


# ---------- Week 1 acceptance, on real SPY ----------


def test_week1_acceptance_spy_buy_and_hold_through_the_lag_path():
    prices = load_prices("SPY", "2010-01-01", "2024-12-31")["Close"]
    r = simple_returns(prices)
    signal = pd.Series(1.0, index=r.index)  # always fully invested
    out = strategy_returns(signal, r, lag=1)
    assert 0.7 <= sharpe_ratio(out) <= 1.0
    assert -0.36 <= max_drawdown(out) <= -0.32
    table = summarize(out, weights=signal.shift(1).dropna())
    assert table["turnover"] == 0.0
