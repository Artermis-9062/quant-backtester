import numpy as np
import pandas as pd
import pytest

from quantlib.research import (
    coint_pvalue,
    half_life,
    hedge_ratio,
    pair_positions,
    pair_weights,
    rolling_zscore,
)


def test_hedge_ratio_recovers_exact_line():
    rng = np.random.default_rng(0)
    x = pd.Series(np.cumsum(rng.normal(size=500)))
    y = 1.0 + 2.0 * x  # exact: alpha=1, beta=2
    alpha, beta = hedge_ratio(y, x)
    assert (alpha, beta) == pytest.approx((1.0, 2.0))


def test_hedge_ratio_with_noise_is_close():
    rng = np.random.default_rng(1)
    x = pd.Series(np.cumsum(rng.normal(size=5000)))
    y = 0.5 + 1.5 * x + rng.normal(0, 0.5, 5000)
    assert hedge_ratio(y, x)[1] == pytest.approx(1.5, abs=0.01)


def test_half_life_matches_ar1_closed_form():
    # s_t = 0.9 s_{t-1}  =>  phi = 0.9, half-life = ln 2 / -ln 0.9 = 6.5788...
    s = pd.Series(10.0 * 0.9 ** np.arange(60))
    assert half_life(s) == pytest.approx(np.log(2) / -np.log(0.9))


def test_half_life_is_infinite_when_not_mean_reverting():
    s = pd.Series(1.01 ** np.arange(100))  # explodes: phi > 1
    assert half_life(s) == np.inf


def test_rolling_zscore_hand_checked():
    z = rolling_zscore(pd.Series([1.0, 2.0, 3.0, 4.0, 5.0]), window=3)
    assert z.iloc[:2].isna().all()
    # window [1,2,3]: mean 2, sample std 1 -> (3-2)/1 = 1; every later window is the same shape
    assert z.iloc[2:].values == pytest.approx([1.0, 1.0, 1.0])


def test_rolling_zscore_uses_only_the_past():
    rng = np.random.default_rng(2)
    s = pd.Series(rng.normal(size=100))
    poked = s.copy()
    poked.iloc[60:] += 50
    assert np.allclose(rolling_zscore(s, 20).iloc[:60].dropna(), rolling_zscore(poked, 20).iloc[:60].dropna())


def test_position_state_machine_hand_checked():
    z = pd.Series([0, -2.5, -1.5, -0.4, 0.1, 2.5, 1.0, 0.3, 4.5, -2.5, -4.5, -3.0])
    #                flat  long   hold   exit   flat  short  hold  exit  too far  long   STOP   re-enter
    pos = pair_positions(z, entry=2.0, exit=0.5, stop=4.0)
    assert list(pos) == [0, 1, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1]


def test_position_nan_zscore_forces_flat_and_resets():
    z = pd.Series([-3.0, np.nan, -1.0])
    assert list(pair_positions(z, 2.0, 0.5, 4.0)) == [1, 0, 0]  # -1.0 alone is not an entry


def test_pair_weights_are_gross_one_and_hedged():
    pos = pd.Series([1, 0, -1])
    w = pair_weights(pos, beta=0.5, y="Y", x="X")
    assert w.loc[0].to_dict() == pytest.approx({"Y": 1 / 1.5, "X": -0.5 / 1.5})
    assert w.loc[1].to_dict() == {"Y": 0.0, "X": 0.0}
    assert w.loc[2].to_dict() == pytest.approx({"Y": -1 / 1.5, "X": 0.5 / 1.5})
    assert np.allclose(w.abs().sum(axis=1).iloc[[0, 2]], 1.0)


def test_coint_pvalue_separates_cointegrated_from_independent_walks():
    rng = np.random.default_rng(3)
    x = pd.Series(np.cumsum(rng.normal(size=1000)))
    noise = pd.Series(0.0, index=x.index)
    for t in range(1, 1000):  # stationary AR(1) noise
        noise.iloc[t] = 0.7 * noise.iloc[t - 1] + rng.normal()
    y = 2 * x + noise
    other = pd.Series(np.cumsum(rng.normal(size=1000)))
    assert coint_pvalue(y, x) < 0.01
    assert coint_pvalue(other, x) > 0.05
