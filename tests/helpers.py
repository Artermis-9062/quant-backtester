import numpy as np
import pandas as pd
import pytest

from quantlib.engine import Backtester, DataHandler, ExecutionHandler, Portfolio, SignalReplay
from quantlib.events import Bar
from quantlib.research import strategy_returns

TS = pd.Timestamp("2020-01-02")


def make_data(opens, closes, start="2020-01-01"):
    idx = pd.bdate_range(start, periods=len(closes))
    o, c = pd.Series(opens, index=idx, dtype=float), pd.Series(closes, index=idx, dtype=float)
    hi, lo = pd.concat([o, c], axis=1).max(axis=1) + 1, pd.concat([o, c], axis=1).min(axis=1) - 1
    return pd.DataFrame({"Open": o, "High": hi, "Low": lo, "Close": c})


def bar(price, open_=None, symbol="A"):
    p = {"Open": open_ if open_ is not None else price, "High": price + 1, "Low": price - 1, "Close": price}
    return Bar(TS, {symbol: p})


def run(data, weights, **exec_kwargs):
    bt = Backtester(DataHandler({"A": data}), SignalReplay(weights), Portfolio(1000.0), ExecutionHandler(**exec_kwargs))
    return bt, bt.run()


def equivalence(prices_df, weights, tol=1e-9):
    r = prices_df["Close"].pct_change()  # day 0 is NaN; that row is dropped by the lag anyway
    vec = (1 + strategy_returns(weights, r, lag=2)).cumprod()
    bt = Backtester(DataHandler({"A": prices_df}), SignalReplay(weights), Portfolio(1.0), ExecutionHandler("next_close"))
    eq = bt.run()
    eng = eq.loc[vec.index] / eq.iloc[1]  # equity relative to just after the first fill
    rel = np.abs(eng.values / vec.values - 1).max()
    assert rel < tol, rel


def random_walk_frame(n=300, seed=11):
    rng = np.random.default_rng(seed)
    closes = 100 * np.cumprod(1 + rng.normal(0.0003, 0.012, n))
    opens = closes * (1 + rng.normal(0, 0.003, n))
    return make_data(opens, closes)
