import numpy as np
import pandas as pd
import pytest

from quantlib.data import load_prices
from quantlib.engine import (
    Backtester,
    DataHandler,
    ExecutionHandler,
    Portfolio,
    SignalReplay,
)
from quantlib.events import Bar, Fill, Order, Signal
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


# ---------- Portfolio ----------


def test_portfolio_equity_is_cash_plus_marked_positions():
    p = Portfolio(1000.0)
    p.apply_fill(Fill(TS, "A", 5.0, 100.0, 0.0))
    assert p.cash == pytest.approx(500.0)
    assert p.equity({"A": 120.0}) == pytest.approx(500.0 + 5 * 120.0)


def test_portfolio_fill_charges_commission_to_cash():
    p = Portfolio(1000.0)
    p.apply_fill(Fill(TS, "A", 5.0, 100.0, 2.0))
    assert p.cash == pytest.approx(1000.0 - 500.0 - 2.0)


def test_portfolio_turns_signal_into_one_order_per_symbol():
    orders = Portfolio(1000.0).orders_from_signal(Signal(TS, {"A": 0.5, "B": -0.25}))
    assert {(o.symbol, o.target_weight) for o in orders} == {("A", 0.5), ("B", -0.25)}


def test_portfolio_weights_after_a_fill():
    p = Portfolio(1000.0)
    p.apply_fill(Fill(TS, "A", 5.0, 100.0, 0.0))
    p.record(TS, {"A": 100.0})
    assert p.weights_history().loc[TS, "A"] == pytest.approx(0.5)


# ---------- ExecutionHandler ----------


def test_fill_on_must_be_known():
    with pytest.raises(ValueError):
        ExecutionHandler(fill_on="whenever")


def test_next_close_fills_at_close_and_next_open_at_open():
    b = bar(110.0, open_=105.0)
    for mode, expect in [("next_close", 110.0), ("next_open", 105.0)]:
        fills = ExecutionHandler(fill_on=mode).execute([Order(TS, "A", 0.5)], b, Portfolio(1000.0))
        assert fills[0].price == pytest.approx(expect)


def test_sizing_is_target_weight_times_equity_over_price():
    fills = ExecutionHandler().execute([Order(TS, "A", 0.5)], bar(100.0), Portfolio(1000.0))
    assert fills[0].quantity == pytest.approx(5.0)  # 0.5 * 1000 / 100


def test_sizing_trades_only_the_difference_from_current_position():
    p = Portfolio(1000.0)
    p.apply_fill(Fill(TS, "A", 5.0, 100.0, 0.0))  # now 500 cash + 5 shares = 1000 equity
    fills = ExecutionHandler().execute([Order(TS, "A", 1.0)], bar(100.0), p)
    assert fills[0].quantity == pytest.approx(5.0)  # 10 shares wanted, 5 held


def test_no_fill_when_already_at_target():
    p = Portfolio(1000.0)
    p.apply_fill(Fill(TS, "A", 5.0, 100.0, 0.0))
    assert ExecutionHandler().execute([Order(TS, "A", 0.5)], bar(100.0), p) == []


def test_commission_is_bps_of_traded_notional():
    fills = ExecutionHandler(commission_bps=10).execute([Order(TS, "A", 0.5)], bar(100.0), Portfolio(1000.0))
    assert fills[0].commission == pytest.approx(0.5)  # 10 bps of $500


def test_spread_makes_buys_worse_and_sells_worse():
    ex = ExecutionHandler(spread_bps=20)  # half-spread of 10 bps paid each way
    buy = ex.execute([Order(TS, "A", 0.5)], bar(100.0), Portfolio(1000.0))[0]
    assert buy.price == pytest.approx(100.1)
    p = Portfolio(1000.0)
    p.apply_fill(Fill(TS, "A", 5.0, 100.0, 0.0))
    sell = ex.execute([Order(TS, "A", 0.0)], bar(100.0), p)[0]
    assert sell.price == pytest.approx(99.9)


def test_whole_shares_round_toward_zero():
    ex = ExecutionHandler(fractional=False)
    assert ex.execute([Order(TS, "A", 0.55)], bar(100.0), Portfolio(1000.0))[0].quantity == 5.0
    assert ex.execute([Order(TS, "A", -0.55)], bar(100.0), Portfolio(1000.0))[0].quantity == -5.0


def test_orders_in_one_bar_are_sized_against_the_same_equity():
    b = Bar(TS, {"A": {"Open": 100, "High": 101, "Low": 99, "Close": 100},
                 "B": {"Open": 50, "High": 51, "Low": 49, "Close": 50}})
    fills = ExecutionHandler().execute([Order(TS, "A", 0.5), Order(TS, "B", 0.5)], b, Portfolio(1000.0))
    assert {f.symbol: f.quantity for f in fills} == {"A": pytest.approx(5.0), "B": pytest.approx(10.0)}


# ---------- Backtester: timing with known numbers ----------


def run(data, weights, **exec_kwargs):
    bt = Backtester(DataHandler({"A": data}), SignalReplay(weights), Portfolio(1000.0), ExecutionHandler(**exec_kwargs))
    return bt, bt.run()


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


# ---------- Week 2 acceptance: engine == vectorized, zero costs, fractional shares ----------


def equivalence(prices_df, weights, tol=1e-9):
    r = prices_df["Close"].pct_change()  # day 0 is NaN; that row is dropped by the lag anyway
    vec = (1 + strategy_returns(weights, r, lag=2)).cumprod()
    bt = Backtester(DataHandler({"A": prices_df}), SignalReplay(weights), Portfolio(1.0), ExecutionHandler("next_close"))
    eq = bt.run()
    eng = eq.loc[vec.index] / eq.iloc[1]  # equity relative to just after the first fill
    rel = np.abs(eng.values / vec.values - 1).max()
    assert rel < tol, rel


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


# ---------- D1 leftovers: a history-based strategy, determinism, end-to-end causality ----------

from quantlib.engine import TrendStrategy  # noqa: E402


def random_walk_frame(n=300, seed=11):
    rng = np.random.default_rng(seed)
    closes = 100 * np.cumprod(1 + rng.normal(0.0003, 0.012, n))
    opens = closes * (1 + rng.normal(0, 0.003, n))
    return make_data(opens, closes)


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
