import numpy as np
import pandas as pd
import pytest

from quantlib.engine import Backtester, DataHandler, ExecutionHandler, Portfolio
from helpers import make_data, bar, run


def test_no_signals_means_flat_equity():
    d = make_data([100, 110, 121, 133.1], [100, 110, 121, 133.1])
    _, eq = run(d, pd.Series(np.nan, index=d.index))
    assert np.allclose(eq.values, 1000.0)


def test_next_close_signal_on_day0_fills_at_close_of_day1_and_earns_from_day2():
    d = make_data([100, 110, 121, 133.1], [100, 110, 121, 133.1])
    _, eq = run(d, pd.Series([1.0, np.nan, np.nan, np.nan], index=d.index), fill_on="next_close")
    assert np.allclose(eq.values, [1000, 1000, 1100, 1210])


def test_next_open_signal_on_day0_fills_at_open_of_day1_so_it_earns_the_day1_intraday_move():
    d = make_data([100, 105, 120, 130], [100, 110, 121, 133.1])
    _, eq = run(d, pd.Series([1.0, np.nan, np.nan, np.nan], index=d.index), fill_on="next_open")
    assert np.allclose(eq.values, [1000, 1000 / 105 * 110, 1000 / 105 * 121, 1000 / 105 * 133.1])


def test_fills_are_recorded_with_their_dates():
    d = make_data([100, 110, 121, 133.1], [100, 110, 121, 133.1])
    bt, _ = run(d, pd.Series([1.0, np.nan, np.nan, np.nan], index=d.index))
    assert [f.timestamp for f in bt.fills] == [d.index[1]]


def test_costs_reduce_final_equity():
    d = make_data([100] * 6, [100, 101, 102, 103, 104, 105])
    w = pd.Series([1.0, 0.0, 1.0, 0.0, 1.0, 0.0], index=d.index)
    free = run(d, w)[1].iloc[-1]
    costly = run(d, w, commission_bps=10, spread_bps=10)[1].iloc[-1]
    assert costly < free


def test_a_strategy_sees_history_only_up_to_today():
    class Spy:
        lengths = []

        def on_bar(self, bar, data):
            self.lengths.append(len(data.history("A")))
            return None

    d = make_data([100] * 5, [100] * 5)
    Backtester(DataHandler({"A": d}), Spy(), Portfolio(1000.0), ExecutionHandler()).run()
    assert Spy.lengths == [1, 2, 3, 4, 5]
