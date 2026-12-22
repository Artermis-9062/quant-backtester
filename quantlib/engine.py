"""Event-driven engine: DataHandler, Strategy, Portfolio, ExecutionHandler, Backtester.

What the variables look like (the event classes live in quantlib/events.py):

  prices, closes   {"A": 120.0, "B": 50.0}              one price per symbol
  Bar              Bar(timestamp=Timestamp('2020-01-02'),
                       prices={'A': {'Open': 100.5, 'High': 102.0, 'Low': 99.0, 'Close': 101.0}, ...})
                   bar.price("A", "Close") -> 101.0       (second argument defaults to "Close")
  Signal           Signal(timestamp=..., target_weights={"A": 0.5, "B": -0.25})
                   the strategy's wish: 50% of the account in A, minus 25% in B (short)
  Order            Order(timestamp=..., symbol="A", target_weight=0.5)     "hold 50% of equity in A"
  Fill             Fill(timestamp=..., symbol="A", quantity=5.0, price=100.1, commission=0.5)
                   a completed trade; quantity > 0 buys, < 0 sells
  portfolio.shares {"A": 5.0, "B": -4.0}                 shares held per symbol; negative = short
  equity           one float: cash + the value of every position at the given prices
"""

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

        Example. Input (A has 4 days; B starts one day later, so it has 3):
            data["A"]   Open   High   Low    Close       data["B"]   Open   High  Low    Close
            2020-01-01   99.5  101.0   98.0  100.0       2020-01-02  50.25  51.0  49.5   50.5
            2020-01-02  100.5  102.0   99.0  101.0       2020-01-03  50.75  51.5  50.0   51.0
            2020-01-03  101.5  103.0  100.0  102.0       2020-01-06  51.25  52.0  50.5   51.5
            2020-01-06  102.5  104.0  101.0  103.0
        After DataHandler({"A": A, "B": B}):
            self.symbols == ["A", "B"]
            self.index   == the 3 common dates 2020-01-02, 2020-01-03, 2020-01-06
                            (2020-01-01 is dropped: B has no price that day)
            self._i      == -1
        A frame with a negative Close, or a High below the Low, makes check_prices report a problem,
        so DataHandler raises ValueError.
        """
        self.symbols = list(data.keys())
        common = data[self.symbols[0]].index
        for symbol, df in data.items():
            checked = df if "Volume" in df.columns else df.assign(Volume=1.0)
            problems = check_prices(checked)
            if len(problems) != 0:
                raise ValueError(f"{symbol}: {problems}")
            common = common.intersection(df.index)

        self._data = {}
        self.index = common
        for symbol in self.symbols:
            self._data[symbol] = data[symbol].loc[common, OHLC].copy()
        self._i = -1

    def bars(self):
        """A generator: yield one `Bar` per common date, in date order.

        Purpose: this is what the Backtester loops over. Each time it moves to the next day it must
        also advance self._i, because history() uses self._i to know how much of the past to show.

        A Bar is Bar(timestamp, prices) where prices is {symbol: {"Open": o, "High": h, "Low": l,
        "Close": c}} for that day, for every symbol, with plain Python floats.
        Hint: a `for self._i in range(...)` loop does the advancing for you.

        Example (same A and B as in __init__). list(dh.bars()) has 3 bars; the first is
            Bar(timestamp=Timestamp('2020-01-02'),
                prices={'A': {'Open': 100.5, 'High': 102.0, 'Low': 99.0, 'Close': 101.0},
                        'B': {'Open': 50.25, 'High': 51.0, 'Low': 49.5, 'Close': 50.5}})
        and self._i is 0 while the first bar is current, 1 during the second, 2 during the third.
        """

        for _i in range(len(self.index)):
            date = self.index[_i]
            self._i = _i
            prices = {s: self._data[s].loc[date].to_dict() for s in self.symbols}
            yield Bar(date, prices)

    def history(self, symbol):
        """The symbol's OHLC rows from the first date up to and INCLUDING the current bar.

        Purpose: how a strategy looks at the past (e.g. a moving average of the last 20 closes).
        It must never contain a row after the current bar.

        - Raise RuntimeError if no bar has been delivered yet (self._i < 0).
        - Return a COPY (.copy()), so a strategy that edits what it receives cannot corrupt the
          engine's data. Test: edit the result, then ask again; the data must be unchanged.

        Example (same A as in __init__), when the second bar is current (self._i == 1):
            dh.history("A")      Open   High    Low    Close
            2020-01-02           100.5  102.0   99.0   101.0
            2020-01-03           101.5  103.0   100.0  102.0
        The 2020-01-06 row is NOT in it: that day has not happened yet. dh.history("B") has the same
        two dates. Before the first bar (self._i == -1) it raises RuntimeError.
        """
        if self._i < 0:
            raise RuntimeError("history() called before the first bar")

        return (self._data[symbol].iloc[: self._i + 1]).copy()


class Strategy:
    """Base class. on_bar() sees today's bar and the DataHandler (history up to today only) and
    returns a Signal of target weights decided from the close of today, or None to do nothing.
    """

    def on_bar(self, bar, data):
        raise NotImplementedError


class SignalReplay(Strategy):
    """Replays a precomputed weight series/frame, one row per bar. NaN means "no new signal".
    The caller is responsible for the row at t using only data up to the close of t. Used to run
    the same signal through the engine and through the vectorized code (the equivalence test).
    """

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
        above = (
            len(closes) >= self.window
            and closes.iloc[-1] > closes.iloc[-self.window :].mean()
        )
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

        Example. After buying 5 shares of A at 100 with a commission of 2, the portfolio has
            p.cash == 498.0 and p.shares == {"A": 5.0}
        p.equity({"A": 120.0, "B": 50.0})  ->  498.0 + 5 * 120.0 = 1098.0
        (B is in `prices` but not held, so it adds nothing.)
        """
        total = self.cash
        for symbol, number in self.shares.items():
            total += prices[symbol] * number
        return total
        # raise NotImplementedError("Task A1: Portfolio.equity")

    def apply_fill(self, fill):
        """Update cash and share count after a trade (`fill` is a quantlib.events.Fill).

        Purpose: the only place where a trade changes the account. Buying turns cash into shares,
        selling turns shares into cash, and commission (the broker's fee) is always paid in cash.

            shares_i += quantity
            cash     -= quantity * price + commission

        quantity > 0 is a buy, < 0 is a sell; commission is >= 0.
        Watch out: a symbol you have never held is not in self.shares yet. Selling more than you hold
        is allowed (that is a short position: negative shares, and the cash goes up).

        Example. Start from Portfolio(1000.0): p.cash == 1000.0, p.shares == {}
            Fill(ts, "A", quantity=5.0,  price=100.0, commission=2.0)
                -> cash 498.0  (= 1000 - 5*100 - 2),   shares {"A": 5.0}
            Fill(ts, "A", quantity=-2.0, price=110.0, commission=1.0)
                -> cash 717.0  (= 498 + 2*110 - 1),    shares {"A": 3.0}
            Fill(ts, "B", quantity=-4.0, price=50.0,  commission=0.0)
                -> cash 917.0,                         shares {"A": 3.0, "B": -4.0}   (B is a short)
        """

        self.cash -= fill.quantity * fill.price + fill.commission
        self.shares[fill.symbol] = self.shares.get(fill.symbol, 0) + fill.quantity
        return
        raise NotImplementedError("Task A1: Portfolio.apply_fill")

    def orders_from_signal(self, signal):
        """Turn a Signal (desired weights per symbol) into a list of Orders, one per symbol.

        Purpose: the strategy says WHAT it wants ("30% A, -30% B"); the portfolio turns that into
        requests; the ExecutionHandler later works out how many shares that means at the fill price.
        So here you do NOT compute share counts, just copy each weight into an Order.

        Each Order takes the signal's timestamp, the symbol, and that symbol's target weight.
        Returns a list (empty if the signal has no symbols).

        Example.
            signal = Signal(timestamp=Timestamp('2020-01-02'), target_weights={"A": 0.5, "B": -0.25})
            p.orders_from_signal(signal)  ->
                [Order(timestamp=Timestamp('2020-01-02'), symbol='A', target_weight=0.5),
                 Order(timestamp=Timestamp('2020-01-02'), symbol='B', target_weight=-0.25)]
        """
        res = []
        for symbol, weight in signal.target_weights.items():
            res.append(Order(signal.timestamp, symbol, weight))
        return res
        raise NotImplementedError("Task A2: Portfolio.orders_from_signal")

    def record(self, timestamp, closes):
        """End-of-day bookkeeping: store today's equity and weights, valued at today's closes.

        Purpose: builds the history that equity_curve() and weights_history() return. Weights are
        what fraction of the account each position is worth; they feed turnover and cost analysis.

            weight_i = shares_i * close_i / equity        (equity = self.equity(closes))

        closes: dict symbol -> closing price. Store equity in self._equity[timestamp] and a dict
        {symbol: weight_i} for each symbol you hold in self._weights[timestamp].

        Example. Portfolio(1000.0), nothing held yet:
            record(2020-01-02, {"A": 100.0})
                _equity  == {2020-01-02: 1000.0}
                _weights == {2020-01-02: {}}                    (nothing held, so an empty dict)
            then 5 shares of A are bought at 100 (cash is now 500), and
            record(2020-01-03, {"A": 120.0}) adds
                _equity[2020-01-03]  == 1100.0                  (500 cash + 5 * 120)
                _weights[2020-01-03] == {"A": 0.5454...}        (600 / 1100: 54.5% of the account is in A)

        Example (continuing the record example):
            2020-01-02    1000.0
            2020-01-03    1100.0
            dtype: float64
        """
        weights = {}
        eq = self.equity(closes)
        for symbol, number in self.shares.items():
            weights[symbol] = number * closes[symbol] / eq

        self._equity[timestamp] = eq
        self._weights[timestamp] = weights
        return
        raise NotImplementedError("Task A3: Portfolio.record")

    def equity_curve(self):
        """The recorded equity as a float pandas Series indexed by timestamp (a plain list of values
        over time; the metrics library turns it into returns, Sharpe, drawdown)."""
        return pd.Series(self._equity, dtype=float)

    def weights_history(self):
        """Recorded weights as a DataFrame: one row per timestamp, one column per symbol.

        A symbol not held on a given day has no entry in that day's dict: those cells must be 0.0, not
        NaN. (pd.DataFrame.from_dict(..., orient="index") builds the table; .fillna fixes the gaps.)

        Example (continuing the record example):
                               A
            2020-01-02  0.000000        <- A was not held that day: 0.0, not NaN
            2020-01-03  0.545455
        """
        return pd.DataFrame.from_dict(
            self._weights, orient="index", dtype=float
        ).fillna(0.0)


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

    def __init__(
        self, fill_on="next_close", commission_bps=0.0, spread_bps=0.0, fractional=True
    ):
        """Validate `fill_on` (raise ValueError for anything but the two modes above) and store the
        settings. Also set self.field to the price column used for filling: "Close" or "Open".
        """
        if fill_on == "next_close":
            self.field = "Close"
        elif fill_on == "next_open":
            self.field = "Open"
        else:
            raise ValueError(
                f"fill_on must be 'next_close' or 'next_open', got {fill_on!r}"
            )

        self.commission_bps = commission_bps
        self.spread_bps = spread_bps
        self.fractional = fractional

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

        Example. Today's bar for A has Open 98.0 and Close 100.0; the portfolio is 1000.0 in cash with
        no shares; orders = [Order(ts, "A", target_weight=0.5)]:
            ExecutionHandler("next_close").execute(orders, bar, portfolio)
                equity 1000, wanted 0.5 * 1000 / 100 = 5.0 shares
                -> [Fill(ts, "A", quantity=5.0, price=100.0, commission=0.0)]
            ExecutionHandler("next_close", commission_bps=10, spread_bps=20).execute(...)
                -> [Fill(ts, "A", quantity=5.0, price=100.1, commission=0.5)]
                   price 100.1 = 100 * (1 + 20/20000),   commission 0.5 = 5 * 100 * 10/10000
            ExecutionHandler("next_open").execute(...)        fills at the Open instead
                -> [Fill(ts, "A", quantity=5.102..., price=98.0, commission=0.0)]   (0.5 * 1000 / 98)
        Already holding 5 shares of A with 500 cash (equity at close 100 is 1000):
            target_weight=1.0 -> wanted 10 shares - 5 held -> [Fill(ts, "A", quantity=5.0, ...)]
            target_weight=0.5 -> wanted 5 shares - 5 held = 0 -> []   (already there: no Fill at all)
            target_weight=0.0, spread_bps=20 -> a SELL: quantity=-5.0, price=99.9   (below 100: you sell at the bid)
        fractional=False with target_weight=0.55 on 1000 cash at 100: 5.5 shares -> quantity=5.0
        """
        final_trade = []
        prices_dict = {symbol: bar.price(symbol, self.field) for symbol in bar.prices}
        timestamp = bar.timestamp
        eq = portfolio.equity(prices_dict)
        for order in orders:
            symbol = order.symbol
            target_weight = order.target_weight
            price = bar.price(symbol, self.field)
            wanted_shares = target_weight * eq / price
            quantity = wanted_shares - portfolio.shares.get(symbol, 0)
            if not self.fractional:
                quantity = np.trunc(quantity)
            fill_price = price * (1 + np.sign(quantity) * self.spread_bps / 20000)
            commission = np.abs(quantity) * price * self.commission_bps / 10000
            if quantity != 0:
                final_trade.append(
                    Fill(
                        timestamp,
                        symbol,
                        float(quantity),
                        float(fill_price),
                        float(commission),
                    )
                )
        return final_trade


class Backtester:
    """The event loop: replays history one bar at a time and wires the components together."""

    def __init__(self, data, strategy, portfolio, execution):  # given: do not change
        self.data, self.strategy, self.portfolio, self.execution = (
            data,
            strategy,
            portfolio,
            execution,
        )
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

        Example. 4 days with closes 100, 110, 121, 133.1; fill_on="next_close"; starting cash 1000;
        the strategy only speaks on day 0 ("be 100% in A"):
            day 0: pending is empty. record equity 1000.0.
                   strategy returns a Signal -> pending = [Order(A, 1.0)]
            day 1: execute pending at the close 110: one Fill, 1000/110 = 9.0909 shares.
                   record equity 1000.0.  strategy returns None.
            day 2: nothing pending. record equity 9.0909 * 121   = 1100.0
            day 3: nothing pending. record equity 9.0909 * 133.1 = 1210.0
            run() returns   2020-01-01    1000.0
                            2020-01-02    1000.0
                            2020-01-03    1100.0
                            2020-01-06    1210.0
        The position only starts earning on day 2: that is the lag rule, built into the order of the loop.
        """
        pending = []  # orders created yesterday, waiting to be carried out today
        for bar in self.data.bars():
            # Step 1: carry out yesterday's orders at today's prices.
            fills = self.execution.execute(pending, bar, self.portfolio)
            for fill in fills:
                self.portfolio.apply_fill(fill)  # cash and shares change here
                self.fills.append(fill)
            pending = []  # they are done; never carry them out twice

            # Step 2: write down today's account value (after today's trades).
            closes = {symbol: bar.price(symbol, "Close") for symbol in bar.prices}
            self.portfolio.record(bar.timestamp, closes)

            # Step 3: ask the strategy. Its decision is only saved for tomorrow.
            signal = self.strategy.on_bar(bar, self.data)
            if signal is not None:
                pending = self.portfolio.orders_from_signal(signal)

        return self.portfolio.equity_curve()
