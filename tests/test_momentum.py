import numpy as np
import pandas as pd
import pytest

from quantlib.research import (
    momentum_scores,
    momentum_weights,
    month_end_dates,
    rebalanced_weights,
)


def prices():
    idx = pd.bdate_range("2020-01-01", periods=6)
    return pd.DataFrame(
        {
            "A": [100, 100, 110, 120, 140, 999],
            "B": [100, 100, 105, 110, 120, 1],
            "C": [100, 100, 100, 100, 100, 100],
            "D": [100, 100, 95, 90, 80, 50],
        },
        index=idx,
        dtype=float,
    )


# Hand check, day 5, lookback=4, skip=1:  score = P[4] / P[1] - 1
#   A: 140/100-1 = +0.40   B: 120/100-1 = +0.20   C: 0.00   D: 80/100-1 = -0.20
# Day-5 prices (999, 1, 100, 50) must NOT matter: that is the skipped day.


def test_scores_hand_checked_and_skip_day_is_ignored():
    s = momentum_scores(prices(), lookback=4, skip=1)
    assert s.iloc[5].to_dict() == pytest.approx({"A": 0.40, "B": 0.20, "C": 0.0, "D": -0.20})


def test_scores_are_nan_until_enough_history():
    s = momentum_scores(prices(), lookback=4, skip=1)
    assert s.iloc[:4].isna().all().all()  # day 3 would need P[-1]: not available
    assert s.iloc[4].notna().all()


def test_weights_top_and_bottom_quantile_hand_checked():
    s = momentum_scores(prices(), lookback=4, skip=1)
    w = momentum_weights(s.iloc[5], quantile=0.25)  # 4 stocks -> k=1
    assert w.to_dict() == pytest.approx({"A": 0.5, "B": 0.0, "C": 0.0, "D": -0.5})
    w2 = momentum_weights(s.iloc[5], quantile=0.5)  # k=2
    assert w2.to_dict() == pytest.approx({"A": 0.25, "B": 0.25, "C": -0.25, "D": -0.25})


def test_weights_are_dollar_neutral_with_gross_one():
    rng = np.random.default_rng(0)
    scores = pd.Series(rng.normal(size=37), index=[f"S{i}" for i in range(37)])
    w = momentum_weights(scores, quantile=0.2)
    assert w.sum() == pytest.approx(0.0)
    assert w.abs().sum() == pytest.approx(1.0)


def test_weights_ignore_nan_scores_and_use_at_least_one_name_per_side():
    scores = pd.Series({"A": 0.3, "B": np.nan, "C": -0.1})
    w = momentum_weights(scores, quantile=0.1)
    assert w.to_dict() == pytest.approx({"A": 0.5, "B": 0.0, "C": -0.5})


def test_all_nan_scores_give_zero_weights():
    w = momentum_weights(pd.Series({"A": np.nan, "B": np.nan}), quantile=0.5)
    assert (w == 0).all()


def test_month_end_dates_are_last_trading_day_of_each_month():
    idx = pd.bdate_range("2020-01-01", "2020-03-31")
    me = month_end_dates(idx)
    assert list(me) == [pd.Timestamp("2020-01-31"), pd.Timestamp("2020-02-28"), pd.Timestamp("2020-03-31")]


def test_rebalanced_weights_hold_between_month_ends_and_are_flat_before_the_first():
    idx = pd.bdate_range("2020-01-01", "2020-03-31")
    px = pd.DataFrame({"A": np.linspace(100, 200, len(idx)), "B": np.linspace(100, 50, len(idx))}, index=idx)
    w = rebalanced_weights(px, lookback=5, skip=1, quantile=0.5)
    jan31, feb28 = pd.Timestamp("2020-01-31"), pd.Timestamp("2020-02-28")
    assert (w.loc[: jan31 - pd.Timedelta(days=1)] == 0).all().all()  # nothing until the first rebalance
    held = w.loc[jan31 : feb28 - pd.Timedelta(days=1)]
    assert (held == held.iloc[0]).all().all()  # constant between rebalances
    assert w.loc[jan31].to_dict() == pytest.approx({"A": 0.5, "B": -0.5})  # A trending up, B down


def test_no_lookahead_future_prices_cannot_change_past_weights():
    rng = np.random.default_rng(1)
    idx = pd.bdate_range("2019-01-01", periods=400)
    px = pd.DataFrame(100 * np.cumprod(1 + rng.normal(0, 0.01, (400, 8)), axis=0), index=idx, columns=list("ABCDEFGH"))
    base = rebalanced_weights(px, lookback=100, skip=10, quantile=0.25)
    cut = 300
    poked = px.copy()
    poked.iloc[cut:] *= rng.uniform(0.2, 5.0, (400 - cut, 8))  # scramble the future
    after = rebalanced_weights(poked, lookback=100, skip=10, quantile=0.25)
    assert np.allclose(base.iloc[:cut].values, after.iloc[:cut].values)
