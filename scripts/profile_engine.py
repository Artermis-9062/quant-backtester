"""D2 entry check: where does the Python engine spend its time? (cProfile, sorted by total time)"""
import cProfile
import io
import pstats
import time
import warnings

import pandas as pd

from quantlib.data import load_prices, read_universe
from quantlib.engine import Backtester, DataHandler, ExecutionHandler, Portfolio, SignalReplay
from quantlib.research import rebalanced_weights, strategy_returns

warnings.filterwarnings("ignore")
tick = [t for t in read_universe() if t != "SPY"]
data = {t: load_prices(t, "2010-01-01", "2024-12-31") for t in tick}
px = pd.DataFrame({t: d["Close"] for t, d in data.items()})
w = rebalanced_weights(px)


def engine():
    bt = Backtester(DataHandler(data), SignalReplay(w), Portfolio(1.0),
                    ExecutionHandler("next_open", commission_bps=5, spread_bps=4))
    return bt.run()


t0 = time.perf_counter(); strategy_returns(w, px.pct_change(), lag=2); vec = time.perf_counter() - t0
t0 = time.perf_counter(); engine(); eng = time.perf_counter() - t0
print(f"{len(px)} bars x {len(tick)} symbols | vectorized {vec*1e3:.1f} ms | engine {eng:.2f} s | ratio {eng/vec:.0f}x")

pr = cProfile.Profile(); pr.enable(); engine(); pr.disable()
buf = io.StringIO(); pstats.Stats(pr, stream=buf).sort_stats("tottime").print_stats(12)
print("\n".join(buf.getvalue().splitlines()[:30]))
