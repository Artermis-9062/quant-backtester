"""Event-driven engine: DataHandler, Strategy, Portfolio, ExecutionHandler, Backtester."""

import numpy as np
import pandas as pd

from quantlib.data import check_prices
from quantlib.events import Bar, Fill, Order, Signal

OHLC = ["Open", "High", "Low", "Close"]


class DataHandler:
    """Feeds the simulation one trading day at a time, and ONLY lets anyone see the past.

    Why it exists: lookahead bias (using tomorrow's data to decide today's trade) is the classic way
    a backtest lies. If the only way to read prices is through this class, and this class never shows
    a row later than the current bar, a strategy physically cannot cheat.

    data: dict symbol -> DataFrame with columns Open, High, Low, Close (and optionally Volume),
    indexed by date, like what quantlib.data.load_prices returns.
    """

    def __init__(self, data):
        """Validate and align the input, and get ready to replay it.

        Steps:
          1. For every symbol run quantlib.data.check_prices on its DataFrame (it expects a Volume
             column: add a dummy one of 1.0 if the frame has none, as in df.assign(Volume=...)).
             If it reports any problems, raise ValueError that names the symbol and the problems.
          2. Find the dates common to ALL symbols (intersection of the indexes). A bar only exists on
             a day when every symbol traded; this is the "inner join".
          3. Store, as attributes:
               self.symbols = list of symbols, in the order of `data`
               self._data   = {symbol: copy of its OHLC columns (see the module constant OHLC),
                               restricted to the common dates}
               self.index   = the common dates
               self._i      = -1   (position of the current bar; -1 means "no bar delivered yet")
        """
        raise NotImplementedError("Task C1: DataHandler.__init__")

    def bars(self):
        """A generator: yield one `Bar` per common date, in date order.

        Purpose: this is what the Backtester loops over. Each time it moves to the next day it must
        also advance self._i, because history() uses self._i to know how much of the past to show.

        A Bar is Bar(timestamp, prices) where prices is {symbol: {"Open": o, "High": h, "Low": l,
        "Close": c}} for that day, for every symbol, with plain Python floats.
        Hint: a `for self._i in range(...)` loop does the advancing for you.
        """
        raise NotImplementedError("Task C2: DataHandler.bars")

    def history(self, symbol):
        """The symbol's OHLC rows from the first date up to and INCLUDING the current bar.

        Purpose: how a strategy looks at the past (e.g. a moving average of the last 20 closes).
        It must never contain a row after the current bar.

        - Raise RuntimeError if no bar has been delivered yet (self._i < 0).
        - Return a COPY (.copy()), so a strategy that edits what it receives cannot corrupt the
          engine's data. Test: edit the result, then ask again; the data must be unchanged.
        """
        raise NotImplementedError("Task C3: DataHandler.history")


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
    """The account: cash plus how many shares of each symbol you hold.

    Everything the engine reports comes from here: the equity curve (account value per day) and the
    weights (what fraction of the account sits in each stock) which turnover and costs are built on.
    """

    def __init__(self, initial_cash=1.0):  # given: do not change
        self.cash = float(initial_cash)
        self.shares = {}  # symbol -> number of shares held (negative = short)
        self._equity = {}  # timestamp -> account value at that day's close
        self._weights = {}  # timestamp -> {symbol: fraction of account in it}

    def equity(self, prices):
        """Total account value ("equity") if every position is valued at `prices`.

        Purpose: this is the number the equity curve is made of, and the number every order is sized
        against ("put 50% of the account into A" needs to know what the account is worth).

            equity = cash + sum_i shares_i * price_i

        prices: dict symbol -> price. Returns a float.
        Steps: start from self.cash, then add shares * price for each symbol you hold.
        Watch out: loop over the symbols you HOLD (self.shares), not over `prices`, which may contain
        symbols you never traded. A short position has negative shares, so it subtracts on its own.
        """
        raise NotImplementedError("Task A1: Portfolio.equity")

    def apply_fill(self, fill):
        """Update cash and share count after a trade (`fill` is a quantlib.events.Fill).

        Purpose: the only place where a trade changes the account. Buying turns cash into shares,
        selling turns shares into cash, and commission (the broker's fee) is always paid in cash.

            shares_i += quantity
            cash     -= quantity * price + commission

        quantity > 0 is a buy, < 0 is a sell; commission is >= 0.
        Watch out: a symbol you have never held is not in self.shares yet. Selling more than you hold
        is allowed (that is a short position: negative shares, and the cash goes up).
        """
        raise NotImplementedError("Task A1: Portfolio.apply_fill")

    def orders_from_signal(self, signal):
        """Turn a Signal (desired weights per symbol) into a list of Orders, one per symbol.

        Purpose: the strategy says WHAT it wants ("30% A, -30% B"); the portfolio turns that into
        requests; the ExecutionHandler later works out how many shares that means at the fill price.
        So here you do NOT compute share counts, just copy each weight into an Order.

        Each Order takes the signal's timestamp, the symbol, and that symbol's target weight.
        Returns a list (empty if the signal has no symbols).
        """
        raise NotImplementedError("Task A2: Portfolio.orders_from_signal")

    def record(self, timestamp, closes):
        """End-of-day bookkeeping: store today's equity and weights, valued at today's closes.

        Purpose: builds the history that equity_curve() and weights_history() return. Weights are
        what fraction of the account each position is worth; they feed turnover and cost analysis.

            weight_i = shares_i * close_i / equity        (equity = self.equity(closes))

        closes: dict symbol -> closing price. Store equity in self._equity[timestamp] and a dict
        {symbol: weight_i} for each symbol you hold in self._weights[timestamp].
        """
        raise NotImplementedError("Task A3: Portfolio.record")

    def equity_curve(self):
        """The recorded equity as a float pandas Series indexed by timestamp (a plain list of values
        over time; the metrics library turns it into returns, Sharpe, drawdown)."""
        raise NotImplementedError("Task A3: Portfolio.equity_curve")

    def weights_history(self):
        """Recorded weights as a DataFrame: one row per timestamp, one column per symbol.

        A symbol not held on a given day has no entry in that day's dict: those cells must be 0.0, not
        NaN. (pd.DataFrame.from_dict(..., orient="index") builds the table; .fillna fixes the gaps.)
        """
        raise NotImplementedError("Task A3: Portfolio.weights_history")


class ExecutionHandler:
    """Turns orders into fills ("executes" them) at the next bar, and charges trading costs.

    Why it exists: a backtest that trades at perfect prices for free is fantasy. This is where the two
    honest fill modes live, and where costs are charged, so a strategy's gross and net results differ.

    fill_on:
      'next_close'  fill at that bar's Close. Correctness mode: must reproduce the vectorized
                    strategy_returns(lag=2) exactly when costs are zero.
      'next_open'   fill at that bar's Open. The realistic mode: a signal made at yesterday's close
                    can't trade before today's open. The gap between the two modes is the "overnight gap".
    commission_bps: broker fee, in basis points (1 bp = 0.01% = 1e-4) of the money traded.
    spread_bps:     bid-ask spread in bps. You buy at the ask (a bit above the mid price) and sell at the
                    bid (a bit below), so each trade loses HALF the spread. Total spread = full spread.
    fractional:     True = any share count is allowed; False = whole shares only.
    """

    def __init__(self, fill_on="next_close", commission_bps=0.0, spread_bps=0.0, fractional=True):
        """Validate `fill_on` (raise ValueError for anything but the two modes above) and store the
        settings. Also set self.field to the price column used for filling: "Close" or "Open"."""
        raise NotImplementedError("Task B1: ExecutionHandler.__init__")

    def execute(self, orders, bar, portfolio):
        """Turn `orders` (list of Order) into fills (list of Fill) using today's `bar`.

        Purpose: the heart of the simulation: decides HOW MANY shares each order means, at WHAT price,
        and at what cost. It does not change the portfolio: the Backtester applies the fills.

        For every symbol, with price = bar.price(symbol, self.field):
          1. equity = portfolio.equity({symbol: price, ...}) -- computed ONCE, before looking at any
             order, so every order in this bar is sized against the same account value.
          2. wanted shares  = order.target_weight * equity / price
             quantity       = wanted shares - shares currently held (portfolio.shares, default 0)
             If not fractional: round quantity toward zero (numpy.trunc).
             If quantity == 0: no trade, produce no Fill.
          3. fill price = price * (1 + sign(quantity) * spread_bps / 20000)   # half the spread, each way
          4. commission = abs(quantity) * price * commission_bps / 10000      # on the plain price

        Each Fill is Fill(bar.timestamp, symbol, quantity, fill_price, commission).
        Watch out: size with the plain `price`, not the spread-adjusted fill price; only the fill price
        carries the spread. Returns [] when there is nothing to trade.
        """
        raise NotImplementedError("Task B1/B2: ExecutionHandler.execute")


class Backtester:
    """The event loop: replays history one bar at a time and wires the components together."""

    def __init__(self, data, strategy, portfolio, execution):  # given: do not change
        self.data, self.strategy, self.portfolio, self.execution = data, strategy, portfolio, execution
        self.fills = []

    def run(self):
        """Run the whole simulation and return the equity curve (portfolio.equity_curve()).

        Purpose: the loop that makes lookahead structurally impossible. A signal made at the close of
        day t can only be traded on day t+1, because of the ORDER of the steps below.

        Keep a list `pending` of orders, empty at the start. For each bar in self.data.bars():
          1. Execute `pending` on this bar (self.execution.execute(pending, bar, self.portfolio)),
             apply each fill to the portfolio, and append it to self.fills. Then clear `pending`.
          2. Record the day: self.portfolio.record(bar.timestamp, closes) where closes is
             {symbol: bar.price(symbol, "Close")} for every symbol in the bar.
          3. Ask the strategy: signal = self.strategy.on_bar(bar, self.data). If it is not None, turn it
             into orders with self.portfolio.orders_from_signal(signal) and make those the new `pending`.
        Return self.portfolio.equity_curve().

        Why this order: step 1 uses yesterday's orders with today's prices; step 2 values the account
        AFTER today's trades; step 3 comes last, so a signal can never fill on the bar that created it.
        Swap steps 1 and 3 and you have built lookahead bias.
        """
        raise NotImplementedError("Task D1: Backtester.run")
