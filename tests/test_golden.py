"""Golden scenarios: the saved inputs and expected outputs the C++ port must reproduce.

This test re-runs the Python engine on each saved scenario and demands the saved equity curve and
fills, to 1e-9 relative. It guards the files against an accidental engine change; the C++ tests will
load the very same files.
"""

import json
import pathlib

import numpy as np
import pandas as pd
import pytest

from quantlib.engine import Backtester, DataHandler, ExecutionHandler, Portfolio, SignalReplay

GOLDEN = pathlib.Path(__file__).parent / "golden"
SCENARIOS = sorted(p.name for p in GOLDEN.iterdir() if p.is_dir())


def run_scenario(name):
    d = GOLDEN / name
    cfg = json.loads((d / "config.json").read_text())
    prices = pd.read_csv(d / "prices.csv", parse_dates=["date"])
    frames = {
        s: g.set_index("date")[["Open", "High", "Low", "Close"]] for s, g in prices.groupby("symbol", sort=False)
    }
    weights = pd.read_csv(d / "weights.csv", index_col="date", parse_dates=True)
    bt = Backtester(
        DataHandler(frames),
        SignalReplay(weights),
        Portfolio(cfg["initial_cash"]),
        ExecutionHandler(cfg["fill_on"], cfg["commission_bps"], cfg["spread_bps"], cfg["fractional"]),
    )
    return bt, bt.run()


def test_there_are_at_least_five_scenarios():
    assert len(SCENARIOS) >= 5


@pytest.mark.parametrize("name", SCENARIOS)
def test_python_engine_reproduces_the_saved_equity_curve(name):
    _, eq = run_scenario(name)
    expected = pd.read_csv(GOLDEN / name / "expected_equity.csv", index_col="date", parse_dates=True)["equity"]
    assert len(eq) == len(expected)
    assert (eq.index == expected.index).all()
    assert np.abs(eq.values / expected.values - 1).max() < 1e-9


@pytest.mark.parametrize("name", SCENARIOS)
def test_python_engine_reproduces_the_saved_fills(name):
    bt, _ = run_scenario(name)
    expected = pd.read_csv(GOLDEN / name / "expected_fills.csv", parse_dates=["date"])
    assert len(bt.fills) == len(expected)
    for f, (_, row) in zip(bt.fills, expected.iterrows()):
        assert f.timestamp == row["date"] and f.symbol == row["symbol"]
        assert f.quantity == pytest.approx(row["quantity"], rel=1e-9)
        assert f.price == pytest.approx(row["price"], rel=1e-9)
        assert f.commission == pytest.approx(row["commission"], rel=1e-9, abs=1e-12)


@pytest.mark.parametrize("name", SCENARIOS)
def test_scenarios_cover_what_the_port_must_handle(name):
    """Each scenario really exercises something: trades happen, and the equity stays positive."""
    bt, eq = run_scenario(name)
    assert len(bt.fills) > 0
    assert (eq > 0).all()
