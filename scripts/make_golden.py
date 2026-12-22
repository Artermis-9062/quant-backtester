"""Generate the golden scenarios: fixed inputs plus the outputs the Python engine produces.

Run from the repo root:  .venv/bin/python scripts/make_golden.py

Each scenario is a folder tests/golden/<name>/ with
  prices.csv           date,symbol,Open,High,Low,Close          (long format, one row per symbol-day)
  weights.csv          date,<symbol>...                          target weights; an empty cell = no signal
  config.json          fill_on, commission_bps, spread_bps, fractional, initial_cash
  expected_equity.csv  date,equity
  expected_fills.csv   date,symbol,quantity,price,commission

The C++ port must reproduce expected_equity.csv and expected_fills.csv to 1e-9 relative.
Inputs are seeded random walks, so running this script again must change nothing.
"""

import csv
import json
import pathlib

import numpy as np
import pandas as pd

from quantlib.engine import Backtester, DataHandler, ExecutionHandler, Portfolio, SignalReplay

OUT = pathlib.Path(__file__).resolve().parents[1] / "tests" / "golden"

# name -> (symbols, days, seed, rebalance every k days, weight range per symbol, engine settings)
SCENARIOS = {
    "g1_buy_and_hold_close": dict(
        symbols=["A"], days=250, seed=1, every=0, lo=1.0, hi=1.0,
        fill_on="next_close", commission_bps=0.0, spread_bps=0.0, fractional=True),
    "g2_rebalance_open_with_costs": dict(
        symbols=["A"], days=250, seed=2, every=5, lo=0.0, hi=1.0,
        fill_on="next_open", commission_bps=5.0, spread_bps=10.0, fractional=True),
    "g3_whole_shares": dict(
        symbols=["A"], days=250, seed=3, every=3, lo=0.0, hi=1.0,
        fill_on="next_close", commission_bps=10.0, spread_bps=0.0, fractional=False),
    "g4_long_short_three_assets": dict(
        symbols=["A", "B", "C"], days=250, seed=4, every=5, lo=-0.3, hi=0.5,
        fill_on="next_close", commission_bps=2.0, spread_bps=5.0, fractional=True),
    "g5_four_assets_open_whole_shares": dict(
        symbols=["A", "B", "C", "D"], days=300, seed=5, every=10, lo=-0.2, hi=0.4,
        fill_on="next_open", commission_bps=5.0, spread_bps=8.0, fractional=False),
}
INITIAL_CASH = 100000.0


def make_prices(symbols, days, rng):
    """Seeded random-walk OHLC per symbol, rounded to 4 decimals so the CSV is exact and readable."""
    idx = pd.bdate_range("2020-01-01", periods=days)
    frames = {}
    for k, s in enumerate(symbols):
        start = 50.0 + 25.0 * k
        close = start * np.exp(np.cumsum(rng.normal(0.0003, 0.012, days)))
        open_ = np.empty(days)
        open_[0] = start
        open_[1:] = close[:-1] * np.exp(rng.normal(0.0, 0.004, days - 1))
        high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0.0, 0.003, days)))
        low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0.0, 0.003, days)))
        frames[s] = pd.DataFrame(
            {"Open": open_, "High": high, "Low": low, "Close": close}, index=idx
        ).round(4)
    return frames


def make_weights(symbols, days, every, lo, hi, rng, index):
    """Target weights on every k-th day (day 0 always); NaN elsewhere means 'no new signal'."""
    w = pd.DataFrame(np.nan, index=index, columns=symbols)
    if every == 0:
        w.iloc[0] = 1.0  # buy and hold: one signal on day 0
        return w
    for i in range(0, days, every):
        w.iloc[i] = np.round(rng.uniform(lo, hi, len(symbols)), 4)
    return w


def write_scenario(name, cfg):
    rng = np.random.default_rng(cfg["seed"])
    frames = make_prices(cfg["symbols"], cfg["days"], rng)
    index = next(iter(frames.values())).index
    weights = make_weights(cfg["symbols"], cfg["days"], cfg["every"], cfg["lo"], cfg["hi"], rng, index)

    bt = Backtester(
        DataHandler(frames), SignalReplay(weights), Portfolio(INITIAL_CASH),
        ExecutionHandler(cfg["fill_on"], cfg["commission_bps"], cfg["spread_bps"], cfg["fractional"]),
    )
    equity = bt.run()

    d = OUT / name
    d.mkdir(parents=True, exist_ok=True)
    long = pd.concat(
        [f.assign(symbol=s).reset_index(names="date") for s, f in frames.items()]
    ).sort_values(["date", "symbol"])[["date", "symbol", "Open", "High", "Low", "Close"]]
    long.to_csv(d / "prices.csv", index=False, date_format="%Y-%m-%d")
    weights.to_csv(d / "weights.csv", index_label="date", date_format="%Y-%m-%d")
    (d / "config.json").write_text(json.dumps(
        {"fill_on": cfg["fill_on"], "commission_bps": cfg["commission_bps"],
         "spread_bps": cfg["spread_bps"], "fractional": cfg["fractional"],
         "initial_cash": INITIAL_CASH}, indent=2) + "\n")
    with open(d / "expected_equity.csv", "w", newline="") as fh:
        wr = csv.writer(fh)
        wr.writerow(["date", "equity"])
        for ts, v in equity.items():
            wr.writerow([ts.strftime("%Y-%m-%d"), repr(float(v))])
    with open(d / "expected_fills.csv", "w", newline="") as fh:
        wr = csv.writer(fh)
        wr.writerow(["date", "symbol", "quantity", "price", "commission"])
        for f in bt.fills:
            wr.writerow([f.timestamp.strftime("%Y-%m-%d"), f.symbol,
                         repr(f.quantity), repr(f.price), repr(f.commission)])
    return len(equity), len(bt.fills), float(equity.iloc[-1])


if __name__ == "__main__":
    for name, cfg in SCENARIOS.items():
        n, nf, last = write_scenario(name, cfg)
        print(f"{name:36s} days={n:4d} fills={nf:4d} final_equity={last:,.4f}")
