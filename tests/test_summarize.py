import numpy as np
import pandas as pd

from quantlib.metrics import (
    simple_returns,
    drawdown_series,
    max_drawdown,
    turnover,
    summarize,
    TRADING_DAYS,
)


def prices(values):
    idx = pd.bdate_range("2020-01-01", periods=len(values))
    return pd.Series(values, index=idx, dtype=float)


def test_drawdown_series_known_values():
    r = simple_returns(prices([100, 120, 90, 110]))
    d = drawdown_series(r)
    # equity curve: 1.20, 0.90, 1.10 ; running max: 1.20, 1.20, 1.20
    assert np.allclose(d.values, [0.0, -0.25, -1.0 / 12])


def test_max_drawdown_is_the_worst_point():
    r = simple_returns(prices([100, 120, 90, 110]))
    assert np.isclose(max_drawdown(r), -0.25)


def test_max_drawdown_is_zero_for_monotonic_gains():
    r = pd.Series([0.01] * 10)
    assert np.isclose(max_drawdown(r), 0.0)


def test_max_drawdown_matches_drawdown_series_minimum():
    r = simple_returns(prices([100, 90, 95, 80, 130]))
    assert np.isclose(max_drawdown(r), drawdown_series(r).min())


def test_turnover_known_values():
    w = pd.Series([0.5, 0.5, 1.0, 0.0])
    # |diff|: skip first (NaN), then 0.0, 0.5, 1.0 -> mean = 0.5
    assert np.isclose(turnover(w), 0.5)


def test_turnover_zero_for_constant_weights():
    w = pd.Series([0.3] * 20)
    assert np.isclose(turnover(w), 0.0)


def test_turnover_sums_across_assets():
    w = pd.DataFrame({"A": [0.5, 0.6, 0.6], "B": [0.5, 0.4, 0.4]})
    # period 1: |0.1| + |0.1| = 0.2 ; period 2: 0 -> mean = 0.1
    assert np.isclose(turnover(w), 0.1)


def test_summarize_returns_all_core_metrics():
    r = simple_returns(prices([100, 110, 105, 115, 120]))
    s = summarize(r)
    for key in ["cumulative_return", "annualized_return", "annualized_volatility",
                "sharpe_ratio", "max_drawdown"]:
        assert key in s.index


def test_summarize_matches_individual_functions():
    r = simple_returns(prices([100, 110, 105, 115, 120]))
    s = summarize(r)
    assert np.isclose(s["max_drawdown"], max_drawdown(r))
    assert np.isclose(s["cumulative_return"], (1 + r).prod() - 1)


def test_summarize_includes_turnover_when_weights_given():
    r = simple_returns(prices([100, 110, 105, 115, 120]))
    w = pd.Series([0.5, 0.5, 1.0, 0.0])
    s = summarize(r, weights=w)
    assert "turnover" in s.index
    assert np.isclose(s["turnover"], turnover(w))
