import numpy as np
import pandas as pd
import pytest

from quantlib.data import load_prices
from quantlib.engine import Backtester, DataHandler, ExecutionHandler, Portfolio, SignalReplay, TrendStrategy
from quantlib.research import strategy_returns
from helpers import make_data, bar, run, equivalence, random_walk_frame


def test_equivalence_on_random_walk_with_random_weights():
    rng = np.random.default_rng(7)
    closes = 100 * np.cumprod(1 + rng.normal(0.0003, 0.01, 500))
    d = make_data(closes, closes)
    w = pd.Series(rng.choice([-1.0, -0.5, 0.0, 0.5, 1.0], 500), index=d.index)
    equivalence(d, w)


def test_equivalence_on_real_spy_buy_and_hold_and_a_moving_average_rule():
    spy = load_prices("SPY", "2010-01-01", "2024-12-31")
    equivalence(spy, pd.Series(1.0, index=spy.index))
    ma = spy["Close"].rolling(50).mean()
    trend = (spy["Close"] > ma).astype(float)  # uses data up to the close of day t only
    equivalence(spy, trend)


def test_equivalence_multi_asset_momentum_on_real_universe_train_period():
    from quantlib.data import read_universe
    from quantlib.research import rebalanced_weights

    tick = [t for t in read_universe() if t != "SPY"]
    data = {t: load_prices(t, "2010-01-01", "2024-12-31").loc[:"2018-12-31"] for t in tick}
    px = pd.DataFrame({t: d["Close"] for t, d in data.items()})
    w = rebalanced_weights(px)
    vec = (1 + strategy_returns(w, px.pct_change(), lag=2)).cumprod()
    eq = Backtester(DataHandler(data), SignalReplay(w), Portfolio(1.0), ExecutionHandler("next_close")).run()
    eng = eq.loc[vec.index] / eq.iloc[1]
    assert np.abs(eng.values / vec.values - 1).max() < 1e-9


def test_trend_strategy_matches_vectorized_rule_through_the_history_path():
    d = random_walk_frame()
    n = 20
    w = (d["Close"] > d["Close"].rolling(n).mean()).astype(float)  # long when above its n-day mean
    r = d["Close"].pct_change()
    vec = (1 + strategy_returns(w, r, lag=2)).cumprod()
    eq = Backtester(DataHandler({"A": d}), TrendStrategy(n), Portfolio(1.0), ExecutionHandler("next_close")).run()
    assert np.abs((eq.loc[vec.index] / eq.iloc[1]).values / vec.values - 1).max() < 1e-9


def test_two_identical_runs_are_bit_identical_including_costs_and_open_fills():
    d = random_walk_frame()
    def once():
        return Backtester(
            DataHandler({"A": d}), TrendStrategy(20), Portfolio(1.0),
            ExecutionHandler("next_open", commission_bps=5, spread_bps=4),
        ).run()
    a, b = once(), once()
    assert a.index.equals(b.index)
    assert a.values.tobytes() == b.values.tobytes()  # exact bytes, not "close"


def test_end_to_end_causality_mutating_future_bars_never_changes_past_equity():
    d = random_walk_frame()
    cut = 200
    future = d.copy()
    rng = np.random.default_rng(5)
    factor = rng.uniform(0.85, 1.15, len(d) - cut)[:, None]  # one multiplier per day keeps each bar valid
    future.iloc[cut:] = future.iloc[cut:].values * factor
    for mode in ("next_close", "next_open"):
        def run(frame):
            return Backtester(DataHandler({"A": frame}), TrendStrategy(20), Portfolio(1.0),
                              ExecutionHandler(mode, commission_bps=5)).run()
        base, after = run(d), run(future)
        assert base.iloc[:cut].values.tobytes() == after.iloc[:cut].values.tobytes()
        assert base.iloc[cut:].values.tobytes() != after.iloc[cut:].values.tobytes()  # test has teeth
