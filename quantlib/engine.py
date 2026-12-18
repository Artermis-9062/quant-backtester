"""Event-driven engine: DataHandler, Strategy, Portfolio, ExecutionHandler, Backtester."""

import numpy as np
import pandas as pd

from quantlib.data import check_prices
from quantlib.events import Bar, Fill, Order, Signal

OHLC = ["Open", "High", "Low", "Close"]


class DataHandler:
    """Feeds bars one at a time and only ever exposes data up to the current bar.

    This is the structural defence against lookahead (design rule 1): a strategy gets its
    history from here, and `history()` cannot return a row later than the bar being processed.
    Symbols are aligned on their common dates (inner join).
    """

    def __init__(self, data):
        for symbol, df in data.items():
            problems = check_prices(df.assign(Volume=df.get("Volume", 1.0)))
            if problems:
                raise ValueError(f"{symbol}: {problems}")
        common = None
        for df in data.values():
            common = df.index if common is None else common.intersection(df.index)
        self.symbols = list(data)
        self._data = {s: df.loc[common, OHLC].copy() for s, df in data.items()}
        self.index = common
        self._times = list(common)  # boxed once, not once per bar
        self._arrays = {s: self._data[s].to_numpy(dtype=float) for s in self.symbols}
        self._i = -1

    def bars(self):
        """Generator yielding each Bar in date order; advances the visible history."""
        for self._i in range(len(self.index)):
            prices = {s: dict(zip(OHLC, self._arrays[s][self._i].tolist())) for s in self.symbols}
            yield Bar(self._times[self._i], prices)

    def history(self, symbol):
        """OHLC rows up to and including the current bar, as a copy."""
        if self._i < 0:
            raise RuntimeError("no bar has been delivered yet")
        return self._data[symbol].iloc[: self._i + 1].copy()


class Strategy:
    """Base class. on_bar() sees today's bar and the DataHandler (history up to today only) and
    returns a Signal of target weights decided from the close of today, or None to do nothing."""

    def on_bar(self, bar, data):
        raise NotImplementedError


class SignalReplay(Strategy):
    """Replays a precomputed weight series/frame, one row per bar. NaN means "no new signal".
    The caller is responsible for the row at t using only data up to the close of t. Used to run
    the same signal through the engine and through the vectorized code (the equivalence test)."""

    def __init__(self, weights):
        frame = weights.to_frame("_") if isinstance(weights, pd.Series) else weights
        self._single = isinstance(weights, pd.Series)
        values, cols = frame.to_numpy(dtype=float), list(frame.columns)
        self._rows = {}  # timestamp -> {symbol: weight}, NaN entries dropped; built once, not per bar
        for ts, row in zip(frame.index, values):
            live = {c: float(v) for c, v in zip(cols, row) if v == v}
            if live:
                self._rows[ts] = live

    def on_bar(self, bar, data):
        row = self._rows.get(bar.timestamp)
        if row is None:
            return None
        if self._single:
            return Signal(bar.timestamp, {data.symbols[0]: next(iter(row.values()))})
        return Signal(bar.timestamp, dict(row))


class TrendStrategy(Strategy):
    """Fully invested in the first symbol while its close is above its `window`-day mean, else flat.

    A deliberately simple strategy for test inputs: it reads data.history() (so it exercises the
    DataHandler's no-future guarantee) and trades often enough to exercise costs and fills.
    """

    def __init__(self, window=20):
        self.window = window

    def on_bar(self, bar, data):
        symbol = data.symbols[0]
        closes = data.history(symbol)["Close"]
        above = len(closes) >= self.window and closes.iloc[-1] > closes.iloc[-self.window :].mean()
        return Signal(bar.timestamp, {symbol: 1.0 if above else 0.0})


class Portfolio:
    """Cash and share counts. Marks to market, turns signals into orders, applies fills."""

    def __init__(self, initial_cash=1.0):
        self.cash = float(initial_cash)
        self.shares = {}
        self._equity, self._weights = {}, {}

    def equity(self, prices):
        return self.cash + sum(q * prices[s] for s, q in self.shares.items())

    def apply_fill(self, fill):
        self.shares[fill.symbol] = self.shares.get(fill.symbol, 0.0) + fill.quantity
        self.cash -= fill.quantity * fill.price + fill.commission

    def orders_from_signal(self, signal):
        return [Order(signal.timestamp, s, w) for s, w in signal.target_weights.items()]

    def record(self, timestamp, closes):
        eq = self.equity(closes)
        self._equity[timestamp] = eq
        self._weights[timestamp] = {s: q * closes[s] / eq for s, q in self.shares.items()}

    def equity_curve(self):
        return pd.Series(self._equity, dtype=float)

    def weights_history(self):
        return pd.DataFrame.from_dict(self._weights, orient="index").fillna(0.0)


class ExecutionHandler:
    """Turns orders into fills at the next bar, with a cost model.

    fill_on: 'next_close' fills at that bar's Close (correctness mode: matches the vectorized
    lag=2 rule), 'next_open' fills at its Open (realistic mode). Orders are sized when they fill:
    quantity = target_weight * equity / price - shares held, with equity marked at the fill
    prices of that bar. spread_bps is the full bid-ask spread (half paid per trade); commission_bps
    is charged on traded notional. fractional=False rounds quantities toward zero to whole shares.
    """

    def __init__(self, fill_on="next_close", commission_bps=0.0, spread_bps=0.0, fractional=True):
        if fill_on not in ("next_close", "next_open"):
            raise ValueError(f"unknown fill_on {fill_on!r}")
        self.field = "Close" if fill_on == "next_close" else "Open"
        self.commission_bps, self.spread_bps, self.fractional = commission_bps, spread_bps, fractional

    def execute(self, orders, bar, portfolio):
        marks = {s: bar.price(s, self.field) for s in bar.prices}
        equity = portfolio.equity(marks)  # one equity for every order in this bar
        fills = []
        for o in orders:
            price = marks[o.symbol]
            qty = o.target_weight * equity / price - portfolio.shares.get(o.symbol, 0.0)
            if not self.fractional:
                qty = float(np.trunc(qty))
            if qty == 0.0:
                continue
            fill_price = price * (1 + np.sign(qty) * self.spread_bps / 2e4)
            commission = abs(qty) * price * self.commission_bps / 1e4
            fills.append(Fill(bar.timestamp, o.symbol, qty, fill_price, commission))
        return fills


class Backtester:
    """The event loop. Per bar: (1) fill orders placed on the previous bar, (2) mark to the
    close, (3) let the strategy see history up to today and emit a signal, (4) queue its orders.
    A signal made at the close of day t can therefore never fill before day t+1."""

    def __init__(self, data, strategy, portfolio, execution):
        self.data, self.strategy, self.portfolio, self.execution = data, strategy, portfolio, execution
        self.fills = []

    def run(self):
        pending = []
        for bar in self.data.bars():
            for fill in self.execution.execute(pending, bar, self.portfolio):
                self.portfolio.apply_fill(fill)
                self.fills.append(fill)
            pending = []
            self.portfolio.record(bar.timestamp, {s: bar.price(s, "Close") for s in bar.prices})
            signal = self.strategy.on_bar(bar, self.data)
            if signal is not None:
                pending = self.portfolio.orders_from_signal(signal)
        return self.portfolio.equity_curve()
