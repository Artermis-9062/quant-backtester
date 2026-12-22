# Engine review: every main idea, every method, with input, output and trace

Branch `practice`, file `quantlib/engine.py` (events in `quantlib/events.py`). Every output below was produced by running the code in this repo, and every code listing is the current source with its docstring removed. Use it to review: read the idea, cover the code, predict the output, then check.

## Contents

- 0. The big picture
- 1. Idea: data that never shows the future (`DataHandler`)
- 2. Idea: bookkeeping of cash and shares (`Portfolio`)
- 3. Idea: turning a wish into a trade with costs (`ExecutionHandler`)
- 4. Idea: the loop and the lag rule (`Backtester.run`)
- 5. Break it on purpose
- 6. Method index (input, output, one line each)

## 0. The big picture

A backtest replays history one day at a time and pretends to trade. Five parts, each with one job:

```text
DataHandler   hands out one day (a Bar) at a time; history() shows only the past
Strategy      looks at today's data, returns a Signal ("I want 50% in A")      [given]
Portfolio     owns cash and shares; turns Signals into Orders; records value
ExecutionHandler  turns an Order into a Fill (shares, price, costs)
Backtester    the loop that calls the four above in a fixed order
```

The values that travel between them (all in `quantlib/events.py`, given, not written by you):

| Name | Meaning | Example |
|---|---|---|
| `Bar` | one day, every symbol, four prices each | `Bar(2020-01-02, {'A': {'Open': 100.5, 'High': 102.0, 'Low': 99.0, 'Close': 101.0}})` |
| `Signal` | strategy's wish: target weight per symbol | `Signal(2020-01-02, {'A': 0.5, 'B': -0.25})` |
| `Order` | one symbol's wish, not yet sized | `Order(2020-01-02, 'A', target_weight=0.5)` |
| `Fill` | a completed trade (negative quantity = sell) | `Fill(2020-01-03, 'A', quantity=5.0, price=100.1, commission=0.5)` |

Flow of one wish: `Strategy -> Signal -> Portfolio.orders_from_signal -> Order -> ExecutionHandler.execute -> Fill -> Portfolio.apply_fill`.

**Vocabulary used below** (defined the first time the code needs it): *weight* = the fraction of the account in a symbol (0.5 = half, negative = short, i.e. you owe shares); *equity* = total account value; *bps* = basis point = 1/10000; *spread* = the gap between the price you can buy at and the price you can sell at.

---
## 1. Idea: data that never shows the future (`DataHandler`)

**Why it exists.** Lookahead bias means a strategy used a price it could not have known yet, which makes a backtest lie. If prices can only be read through this class, and the class never reveals a row later than the current day, cheating is impossible.

**Example data used in this section.** `A` trades on 4 days, `B` starts one day later (3 days):

```text
A
             Open   High    Low  Close
2020-01-01   99.5  101.0   98.0  100.0
2020-01-02  100.5  102.0   99.0  101.0
2020-01-03  101.5  103.0  100.0  102.0
2020-01-06  102.5  104.0  101.0  103.0

B
             Open  High   Low  Close
2020-01-02  50.25  51.0  49.5   50.5
2020-01-03  50.75  51.5  50.0   51.0
2020-01-06  51.25  52.0  50.5   51.5
```

### 1.1 `DataHandler.__init__(data)`  (task C1)

**Purpose.** Validate every symbol's prices, keep only the dates on which *all* symbols traded, and get ready to replay.

- **Input:** `data`, a dict `symbol -> DataFrame` with columns Open, High, Low, Close (Volume optional), indexed by date.
- **Output:** nothing returned; sets `self.symbols`, `self.index`, `self._data`, `self._i`.

```python
def __init__(self, data):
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
```

**Worked example** `DataHandler({'A': A, 'B': B})`:

| Attribute | Value |
|---|---|
| `dh.symbols` | `['A', 'B']` |
| `dh.index` | `['2020-01-02', '2020-01-03', '2020-01-06']` (2020-01-01 dropped: B has no price that day) |
| `dh._i` | `-1` (no bar delivered yet) |
| `dh._data['A']` | 3 rows, columns `['Open', 'High', 'Low', 'Close']` |
| `dh._data['B']` | 3 rows, columns `['Open', 'High', 'Low', 'Close']` |
| your own `A` | still 4 rows (the engine stores a copy) |

**Trace** (what the loop does for each symbol):

| symbol | Volume column missing? | check_prices problems | common dates before | common dates after |
|---|---|---|---|---|
| A | yes -> added dummy Volume | `[]` | 4 | 4 |
| B | yes -> added dummy Volume | `[]` | 4 | 3 |

Then each symbol is cut to the common dates and the four OHLC columns: `data[symbol].loc[common, OHLC].copy()`. `.loc[common, ...]` selects rows by date label; `.copy()` makes the engine's data independent of yours.

**Bad input.** A frame with `Close = -1` on its second day:

```text
DataHandler({'A': A, 'C': bad})
ValueError: C: ['non-positive price', 'Low above Open/High/Close']
```

**Why validate before aligning:** a bad row on a day that alignment would drop must still be caught.

### 1.2 `DataHandler.bars()`  (task C2)

**Purpose.** A generator: hands out one `Bar` per common date, in order, and moves `self._i` to the current day. The Backtester loops over it.

- **Input:** none (uses `self.index`, `self._data`).
- **Output:** yields `Bar(timestamp, prices)` with `prices = {symbol: {'Open':..., 'High':..., 'Low':..., 'Close':...}}`, plain floats.

```python
def bars(self):
    for _i in range(len(self.index)):
        date = self.index[_i]
        self._i = _i
        prices = {s: self._data[s].loc[date].to_dict() for s in self.symbols}
        yield Bar(date, prices)
```

**Trace.** `g = dh.bars()` runs *none* of the body: `hasattr(g, '__next__')` is `True` and `dh._i` is still `-1`. Each pass of a `for` loop resumes the body up to the next `yield`:

| `dh._i` while this bar is current | date | A's prices | B's prices |
|---|---|---|---|
| 0 | 2020-01-02 | `{'Open': 100.5, 'High': 102.0, 'Low': 99.0, 'Close': 101.0}` | `{'Open': 50.25, 'High': 51.0, 'Low': 49.5, 'Close': 50.5}` |
| 1 | 2020-01-03 | `{'Open': 101.5, 'High': 103.0, 'Low': 100.0, 'Close': 102.0}` | `{'Open': 50.75, 'High': 51.5, 'Low': 50.0, 'Close': 51.0}` |
| 2 | 2020-01-06 | `{'Open': 102.5, 'High': 104.0, 'Low': 101.0, 'Close': 103.0}` | `{'Open': 51.25, 'High': 52.0, 'Low': 50.5, 'Close': 51.5}` |

After the loop `dh._i == 2`. A second `for ... in dh.bars()` starts again at `_i = 0`.

**`yield` vs `return`.** `return` ends the function with one value; `yield` hands back one value and *pauses*, so `_i` is 0 *while the caller handles day 0*. A version that built a list and returned it would leave `_i = 2` during every bar, and `history()` would show the whole future on day 0.

### 1.3 `DataHandler.history(symbol)`  (task C3)

**Purpose.** How a strategy looks at the past (for example, an average of the last 20 closes). It returns rows from the first date up to **and including** the current bar, never later.

- **Input:** `symbol`, a string such as `'A'`.
- **Output:** a **copy** of that symbol's OHLC rows, a DataFrame. Raises `RuntimeError` before the first bar.

```python
def history(self, symbol):
    if self._i < 0:
        raise RuntimeError("history() called before the first bar")

    return (self._data[symbol].iloc[: self._i + 1]).copy()
```

**Before any bar** (`_i = -1`): `dh.history('A')` -> `RuntimeError: history() called before the first bar`

| `_i` | current bar | rows returned | last row's date | last row = current bar? |
|---|---|---|---|---|
| 0 | 2020-01-02 | 1 | 2020-01-02 | True |
| 1 | 2020-01-03 | 2 | 2020-01-03 | True |
| 2 | 2020-01-06 | 3 | 2020-01-06 | True |

Slice trace on the second bar (`_i = 1`): `self._data['A'].iloc[: self._i + 1]` is `iloc[:2]`, positions 0 and 1:

```text
             Open   High    Low  Close
2020-01-02  100.5  102.0   99.0  101.0
2020-01-03  101.5  103.0  100.0  102.0
```

The 2020-01-06 row is not there: that day has not happened yet. `iloc[:n]` stops *before* position `n`, so the `+ 1` is what includes today.

**Copy test.** After `h = dh.history('A'); h.iloc[0, 0] = 999.0`, a new `dh.history('A').iloc[0, 0]` is `100.5`, the engine's data is untouched.

---
## 2. Idea: bookkeeping of cash and shares (`Portfolio`)

**Why it exists.** Somebody has to know how much cash and how many shares you hold, and what the account is worth. Everything else (sizing a trade, the equity curve) reads this state. It only changes through `apply_fill`.

State: `cash` (float), `shares` (dict `symbol -> number`, negative = short), `_equity` (dict `timestamp -> value`), `_weights` (dict `timestamp -> {symbol: weight}`).

### 2.1 `Portfolio.equity(prices)`  (task A1)

**Purpose.** The account's total value at the given prices. It is the number the equity curve is made of, and every order is sized against it.

$$\text{equity} = \text{cash} + \sum_i \text{shares}_i \cdot \text{price}_i$$

where:
- $\text{cash}$ = money not invested, in dollars (`self.cash`)
- $\text{shares}_i$ = number of shares of symbol $i$ you hold (`self.shares[i]`, negative if short)
- $\text{price}_i$ = price of **one** share of symbol $i$ (`prices[i]`)

- **Input:** `prices`, dict `symbol -> price of one share`, e.g. `{'A': 120.0, 'B': 50.0}`.
- **Output:** one float.

```python
def equity(self, prices):
    total = self.cash
    for symbol, number in self.shares.items():
        total += prices[symbol] * number
    return total
```

**Worked example.** After buying 5 A at 100 with commission 2: `cash = 498.0`, `shares = {'A': 5.0}`.
`p.equity({'A': 120.0, 'B': 50.0})` = 498.0 + 5 x 120.0 = **1098.0**. B is in `prices` but not held, so it adds nothing. *What it tells you:* the account is worth 1098 even though 600 of it is shares that could change tomorrow.

**Trace:** `total = self.cash` (498.0) -> loop over **held** symbols only: `A`: `total += 120.0 * 5.0` (1098.0) -> return 1098.0. Looping over `self.shares`, not `prices`, is why unheld symbols and short positions (negative shares subtract) both work.

### 2.2 `Portfolio.apply_fill(fill)`  (task A1)

**Purpose.** The only place cash and shares change. A completed trade moves money out and shares in (or the reverse).

$$\text{cash}' = \text{cash} - (q \cdot p + c), \qquad \text{shares}_s' = \text{shares}_s + q$$

where:
- $q$ = `fill.quantity`, shares traded (positive buy, negative sell)
- $p$ = `fill.price`, price per share actually paid or received
- $c$ = `fill.commission`, fee in dollars, always $\ge 0$
- $s$ = `fill.symbol`

- **Input:** a `Fill`.  **Output:** none (changes `self.cash` and `self.shares`).

```python
def apply_fill(self, fill):
    self.cash -= fill.quantity * fill.price + fill.commission
    self.shares[fill.symbol] = self.shares.get(fill.symbol, 0) + fill.quantity
```

**Worked example** (cash starts at 1000.0):

| fill applied | cash after | shares after | check |
|---|---|---|---|
| (start) | 1000.0 | {} |  |
| Fill(2020-01-02, A, quantity=5, price=100, commission=2) | 498.0 | {'A': 5.0} | 1000 - (5 x 100 + 2) |
| Fill(2020-01-02, A, quantity=-2, price=110, commission=1) | 717.0 | {'A': 3.0} | 498 - (-2 x 110 + 1) = 498 + 220 - 1 |
| Fill(2020-01-02, B, quantity=-4, price=50, commission=0) | 917.0 | {'A': 3.0, 'B': -4.0} | 717 - (-4 x 50 + 0): selling shares you do not own = a short, cash goes up |

*What it tells you:* a sell raises cash, a short sell also creates negative shares. `self.shares.get(symbol, 0)` handles a symbol never held before.

### 2.3 `Portfolio.orders_from_signal(signal)`  (task A2)

**Purpose.** The strategy says *what* it wants; this copies each wish into an `Order`. It does **not** compute share counts (that needs a price, which only exists on the fill day).

- **Input:** `Signal(timestamp, target_weights)`.  **Output:** a list with one `Order` per symbol (empty list for an empty signal).

```python
def orders_from_signal(self, signal):
    res = []
    for symbol, weight in signal.target_weights.items():
        res.append(Order(signal.timestamp, symbol, weight))
    return res
```

**Worked example.** `Signal(2020-01-02, {'A': 0.5, 'B': -0.25})` (50% in A, minus 25% in B) ->

```text
Order(2020-01-02, A, target_weight=0.5)
Order(2020-01-02, B, target_weight=-0.25)
```

Empty signal: `orders_from_signal(Signal(2020-01-02, {}))` -> `[]`.

### 2.4 `Portfolio.record(timestamp, closes)`, `equity_curve()`, `weights_history()`  (task A3)

**Purpose.** At the end of each day, write down the account value and how it is split. These two tables are what the metrics (returns, Sharpe, drawdown) are computed from.

$$w_i = \frac{\text{shares}_i \cdot \text{price}_i}{\text{equity}}$$

where:
- $w_i$ = weight of symbol $i$: the fraction of the account sitting in it (negative for a short)
- $\text{shares}_i$, $\text{price}_i$, $\text{equity}$ as in 2.1; `closes` supplies the prices

- **`record` input:** `timestamp`, `closes` (dict `symbol -> close`).  **Output:** none; fills `_equity[timestamp]` (a float) and `_weights[timestamp]` (a dict).
- **`equity_curve` output:** a float `pd.Series` indexed by date.  **`weights_history` output:** a DataFrame, one row per date, one column per symbol, 0.0 where not held.

```python
def record(self, timestamp, closes):
    weights = {}
    eq = self.equity(closes)
    for symbol, number in self.shares.items():
        weights[symbol] = number * closes[symbol] / eq

    self._equity[timestamp] = eq
    self._weights[timestamp] = weights
```
```python
def equity_curve(self):
    return pd.Series(self._equity, dtype=float)
```
```python
def weights_history(self):
    return pd.DataFrame.from_dict(
        self._weights, orient="index", dtype=float
    ).fillna(0.0)
```

**Worked example.** Start with cash 1000, nothing held:

| step | cash | shares | `_equity` so far | `_weights` so far |
|---|---|---|---|---|
| `record(2020-01-02, {'A': 100.0})` | 1000.0 | {} | {'2020-01-02': 1000.0} | {'2020-01-02': {}} |
| buy 5 A at 100 | 500.0 | {'A': 5.0} |  |  |
| `record(2020-01-03, {'A': 120.0})` | 500.0 | {'A': 5.0} | {'2020-01-02': 1000.0, '2020-01-03': 1100.0} | {'2020-01-02': {}, '2020-01-03': {'A': 0.5455}} |

Second record, by hand: `eq = 500 + 5 x 120 = 1100.0`; weight of A = `5 x 120 / 1100 = 0.5454...` (54.5% of the account is in A).

`p.equity_curve()`:

```text
2020-01-02    1000.0
2020-01-03    1100.0
dtype: float64
```

`p.weights_history()`:

```text
                   A
2020-01-02  0.000000
2020-01-03  0.545455
```

The 2020-01-02 cell is `0.0`, not `NaN`: `from_dict(..., orient='index')` leaves a gap for a missing key and `.fillna(0.0)` fills it. The weights do not have to add to 1: the rest of the account is cash (here `1 - 0.5454 = 0.4545`), and shorts make the sum differ again.

**Trace of `record(2020-01-03, {'A': 120.0})`:** `weights = {}` -> `eq = self.equity(closes) = 1100.0` (computed once, before the loop) -> loop `A`: `weights['A'] = 5.0 * 120.0 / 1100.0 = 0.5454` -> after the loop store `_equity[ts] = 1100.0`, `_weights[ts] = {'A': 0.5454}`. The stores sit **after** the loop: they happen once per day, not once per symbol (which is also why an empty portfolio still records its cash).

---
## 3. Idea: turning a wish into a trade with costs (`ExecutionHandler`)

**Why it exists.** A backtest that trades at perfect prices for free is fantasy. This class decides *how many shares* an order means, *at what price*, and *what it costs*, so a strategy's gross and net results differ.

### 3.1 `ExecutionHandler.__init__(fill_on, commission_bps, spread_bps, fractional)`  (task B1)

**Purpose.** Validate the mode and store the settings.

| Setting | Meaning | Example |
|---|---|---|
| `fill_on` | `'next_close'` fills at that day's Close (correctness mode, matches the vectorized math); `'next_open'` fills at the Open (realistic: yesterday's decision cannot trade before today's open) | `'next_open'` |
| `commission_bps` | broker fee in basis points of the money traded (1 bp = 1/10000) | 10 bps = 0.10% |
| `spread_bps` | gap between buy price and sell price in bps; each trade pays **half** of it | 20 bps -> 10 bps each way |
| `fractional` | `True` any share count; `False` whole shares, rounded toward zero | 5.5 -> 5.0 |

```python
def __init__(
    self, fill_on="next_close", commission_bps=0.0, spread_bps=0.0, fractional=True
):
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
```

| Input | Output |
|---|---|
| `ExecutionHandler('next_close')` | `field = 'Close'` |
| `ExecutionHandler('next_open')` | `field = 'Open'` |
| `ExecutionHandler('whenever')` | `ValueError: fill_on must be 'next_close' or 'next_open', got 'whenever'` |
| `ExecutionHandler('NEXT_CLOSE')` | `ValueError: fill_on must be 'next_close' or 'next_open', got 'NEXT_CLOSE'` |
| `ExecutionHandler('next_open', 5, 20, False)` | `{'field': 'Open', 'commission_bps': 5, 'spread_bps': 20, 'fractional': False}` |

`self.field` is the translation from the mode name to the bar's column name, so `execute` can call `bar.price(symbol, self.field)` without comparing strings again.

### 3.2 `ExecutionHandler.execute(orders, bar, portfolio)`  (tasks B1 and B2)

**Purpose.** The heart of the simulation. For each order: size it, price it, charge costs, return a `Fill`. It does **not** change the portfolio (the Backtester applies the fills).

$$\text{wanted} = \frac{w^{*} \cdot \text{equity}}{p}, \qquad q = \text{wanted} - \text{held}$$

$$p_{\text{fill}} = p \left(1 + \operatorname{sign}(q)\,\frac{s}{20000}\right), \qquad c = |q| \cdot p \cdot \frac{b}{10000}$$

where:
- $w^{*}$ = the order's `target_weight` (fraction of the account you want in this symbol)
- $\text{equity}$ = account value at today's prices, computed **once** before looking at any order
- $p$ = today's plain price of one share (`bar.price(symbol, self.field)`)
- $\text{wanted}$ = shares you should hold to reach the target; $\text{held}$ = shares you hold now (`portfolio.shares`, default 0)
- $q$ = shares to trade: positive buys, negative sells; no `Fill` if $q = 0$; rounded toward zero first if `fractional=False`
- $s$ = `spread_bps`; the 20000 is 10000 (bps to fraction) times 2 (you pay half the spread)
- $\operatorname{sign}(q)$ = $+1$ for a buy, $-1$ for a sell: buys fill above $p$, sells below
- $b$ = `commission_bps`; the fee is charged on the plain price, not the spread-adjusted one

- **Input:** `orders` (list of `Order`), `bar` (today's `Bar`), `portfolio`.  **Output:** list of `Fill` (empty list if nothing to trade).

```python
def execute(self, orders, bar, portfolio):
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
```

**Worked examples.** Bar for A: Open 98.0, Close 100.0. Portfolio: 1000.0 in cash, no shares unless stated. Order: `target_weight = 0.5` unless stated.

| Case | Output (`list[Fill]`) | How it comes out |
|---|---|---|
| `next_close`, no costs | `Fill(2020-01-02, A, quantity=5, price=100, commission=0)` | equity 1000; wanted 0.5 x 1000 / 100 = 5.0; held 0 -> q = 5.0 |
| `next_close`, commission 10 bps, spread 20 bps | `Fill(2020-01-02, A, quantity=5, price=100.1, commission=0.5)` | price = 100 x (1 + 20/20000) = 100.1; commission = 5 x 100 x 10/10000 = 0.5 |
| `next_open`, no costs | `Fill(2020-01-02, A, quantity=5.10204, price=98, commission=0)` | price is the Open 98.0; wanted 0.5 x 1000 / 98 = 5.102... |
| already hold 5 A (cash 500), `target_weight=1.0` | `Fill(2020-01-02, A, quantity=5, price=100, commission=0)` | equity 500 + 5 x 100 = 1000; wanted 10; held 5 -> q = 5.0 (only the difference) |
| already hold 5 A, `target_weight=0.5` | `[]` | wanted 5; held 5 -> q = 0 -> no Fill at all |
| already hold 5 A, `target_weight=0.0`, spread 20 bps | `Fill(2020-01-02, A, quantity=-5, price=99.9, commission=0)` | wanted 0; held 5 -> q = -5.0 (a sell); price = 100 x (1 - 20/20000) = 99.9 |
| `fractional=False`, `target_weight=0.55` | `Fill(2020-01-02, A, quantity=5, price=100, commission=0)` | wanted 5.5 -> trunc -> 5.0 |
| `fractional=False`, `target_weight=-0.55` (short) | `Fill(2020-01-02, A, quantity=-5, price=100, commission=0)` | wanted -5.5 -> trunc toward zero -> -5.0 (never trades more than asked) |
| `fractional=False`, commission 10 bps, 0.55 | `Fill(2020-01-02, A, quantity=5, price=100, commission=0.5)` | q is 5.0 *after* rounding, so commission = 5 x 100 x 10/10000 = 0.5, not 0.55 |
| `fractional=False`, `target_weight=0.004` | `[]` | wanted 0.04 -> trunc -> 0.0 -> no Fill |
| no orders | `[]` | empty list in, empty list out |

**Several orders in one bar** (A at 100, B at 50, both `target_weight=0.5`, cash 1000): `Fill(2020-01-02, A, quantity=5, price=100, commission=0) ; Fill(2020-01-02, B, quantity=10, price=50, commission=0)`. Both are sized against the **same** equity of 1000 (A: 0.5 x 1000/100 = 5; B: 0.5 x 1000/50 = 10). If equity were recomputed after the first fill it would be sized against a changed account.

**Trace of the first case** (`next_close`, 10 bps commission, 20 bps spread):

| line | value |
|---|---|
| `prices_dict = {symbol: bar.price(symbol, self.field) ...}` | `{'A': 100.0}` |
| `timestamp = bar.timestamp` | 2020-01-02 |
| `eq = portfolio.equity(prices_dict)` | 1000.0 (cash only) |
| `price = bar.price('A', 'Close')` | 100.0 |
| `wanted_shares = 0.5 * 1000.0 / 100.0` | 5.0 |
| `quantity = 5.0 - portfolio.shares.get('A', 0)` | 5.0 |
| `if not self.fractional` | skipped (fractional=True) |
| `fill_price = 100.0 * (1 + 1 * 20/20000)` | 100.1 |
| `commission = 5.0 * 100.0 * 10/10000` | 0.5 |
| `quantity != 0` -> append `Fill(..., float(5.0), float(100.1), float(0.5))` | Fill(2020-01-02, A, quantity=5, price=100.1, commission=0.5) |

`float(...)` converts numpy numbers to plain Python floats.

---
## 4. Idea: the loop and the lag rule (`Backtester.run`)

**Why it exists.** It wires the parts together, and the **order of its three steps** is what makes lookahead structurally impossible: a decision made with day *t*'s close can only be traded on day *t+1*. (You cannot see a closing price and still buy at it.)

### 4.1 `Backtester.run()`  (task D1)

- **Input:** none (uses `self.data`, `self.strategy`, `self.portfolio`, `self.execution`).
- **Output:** the equity curve, a float `pd.Series` indexed by date. Side effect: `self.fills` holds every trade.

```python
def run(self):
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
```

**The three steps, every day, in this order:**

1. Carry out **yesterday's** pending orders at **today's** prices (`execute`, then `apply_fill`). Then clear `pending`.
2. Record today's account value, **after** today's trades.
3. Ask the strategy. Its answer is only **saved** as `pending`; it is carried out tomorrow, in step 1.

**Full trace.** Closes `100, 110, 121, 133.1`, `fill_on='next_close'`, starting cash 1000, the strategy says 'be 100% in A' on day 0 only. Every line below is logged from a real run, in the order it happened:

| date (day number) | step | what happened |
|---|---|---|
| 2020-01-01 (day 0) | 1 execute | pending in: []  ->  fills: [] |
| 2020-01-01 (day 0) | 2 record | cash 1000.0000, shares {}, equity 1000.0000 |
| 2020-01-01 (day 0) | 3 strategy | signal: {'A': 1.0} |
| 2020-01-02 (day 1) | 1 execute | pending in: ['Order(2020-01-01, A, target_weight=1.0)']  ->  fills: ['Fill(2020-01-02, A, quantity=9.09091, price=110, commission=0)'] |
| 2020-01-02 (day 1) | 1 apply_fill | cash 0.0000, shares {'A': 9.090909090909092} |
| 2020-01-02 (day 1) | 2 record | cash 0.0000, shares {'A': 9.090909090909092}, equity 1000.0000 |
| 2020-01-02 (day 1) | 3 strategy | signal: None |
| 2020-01-03 (day 2) | 1 execute | pending in: []  ->  fills: [] |
| 2020-01-03 (day 2) | 2 record | cash 0.0000, shares {'A': 9.090909090909092}, equity 1100.0000 |
| 2020-01-03 (day 2) | 3 strategy | signal: None |
| 2020-01-06 (day 3) | 1 execute | pending in: []  ->  fills: [] |
| 2020-01-06 (day 3) | 2 record | cash 0.0000, shares {'A': 9.090909090909092}, equity 1210.0000 |
| 2020-01-06 (day 3) | 3 strategy | signal: None |

Cash shows `0.0000`: after the buy it is really about -1e-13, floating-point noise from 1000 - 9.0909... x 110.

`run()` returned:

```text
2020-01-01    1000.0
2020-01-02    1000.0
2020-01-03    1100.0
2020-01-06    1210.0
dtype: float64
```

`bt.fills`: `Fill(2020-01-02, A, quantity=9.09091, price=110, commission=0)`

**Reading the trace**

- **Day 0:** `pending` is empty, so step 1 trades nothing. Equity 1000 (all cash). The strategy decides; that decision is saved.
- **Day 1:** step 1 carries out the day-0 order at day 1's close (110): 1000 / 110 = 9.0909 shares. Cash goes to 0 and equity is still 1000: buying changes the *form* of the money, not its amount.
- **Day 2:** price 121, so equity is 9.0909 x 121 = 1100. **Day 3:** 9.0909 x 133.1 = 1210.
- The 10% rise from day 0 to day 1 is **not** in the curve: you owned nothing then. Your position only earns from day 2. That one-day delay is the lag rule, and it comes purely from the order of the three steps.

**Same strategy with `fill_on='next_open'`** (opens `100, 105, 120, 130`, closes as before): the day-0 order is filled at day 1's **Open** (105), so the position also earns day 1's intraday move from 105 to 110.

```text
2020-01-01    1000.000000
2020-01-02    1047.619048
2020-01-03    1152.380952
2020-01-06    1267.619048
```

Fill: `Fill(2020-01-02, A, quantity=9.52381, price=105, commission=0)`. Day-1 equity is 1000/105 x 110 = 1047.6190, which is more than the `next_close` run's 1000.0 on the same day. That gap between the two modes is the overnight gap.

**No signals at all:** `run()` -> `[1000.0, 1000.0, 1000.0, 1000.0]` (flat at the starting cash, no fills: `[]`).

---
## 5. Break it on purpose

Review rule from `docs/quant-self-code-plan.md`: change one thing and confirm the result changes. Below, steps 1 and 3 of `run` are swapped (the decision is carried out on the same bar that made it). Same data and strategy as the first trace:

| day | correct order | steps 1 and 3 swapped |
|---|---|---|
| 2020-01-01 | 1000.0 | 1000.0 |
| 2020-01-02 | 1000.0 | 1100.0 |
| 2020-01-03 | 1100.0 | 1210.0 |
| 2020-01-06 | 1210.0 | 1331.0 |

The swapped version fills on day 0 at day 0's close (Fill(2020-01-01, A, quantity=10, price=100, commission=0)), so it books the day-0-to-day-1 rise and ends at 1331.0 instead of 1210.0. It looks better only because it cheated. Run in the full suite, this swap turns 7 tests red, including `test_next_close_signal_on_day0_fills_at_close_of_day1_and_earns_from_day2` and the equivalence tests (table below).

**Four breaks, each run against the full suite in a throwaway copy of the repo** (the control copy, unchanged, passes everything):

| Change | Tests that turn red | Which |
|---|---|---|
| history: iloc[: self._i + 1] -> iloc[: self._i + 2] | 3 | `test_a_strategy_sees_history_only_up_to_today`, `test_history_contains_only_the_past_and_present`, `test_trend_strategy_matches_vectorized_rule_through_the_history_path` |
| execute: size with cash instead of equity | 6 | `test_equivalence_on_random_walk_with_random_weights`, `test_equivalence_on_real_spy_buy_and_hold_and_a_moving_average_rule`, `test_equivalence_multi_asset_momentum_on_real_universe_train_period`, `test_trend_strategy_matches_vectorized_rule_through_the_history_path`, `test_sizing_trades_only_the_difference_from_current_position`, `test_no_fill_when_already_at_target` |
| record: stores moved inside the loop | 7 | `test_next_close_signal_on_day0_fills_at_close_of_day1_and_earns_from_day2`, `test_next_open_signal_on_day0_fills_at_open_of_day1_so_it_earns_the_day1_intraday_move`, `test_equivalence_on_random_walk_with_random_weights`, `test_equivalence_on_real_spy_buy_and_hold_and_a_moving_average_rule`, `test_equivalence_multi_asset_momentum_on_real_universe_train_period`, `test_trend_strategy_matches_vectorized_rule_through_the_history_path`, `test_end_to_end_causality_mutating_future_bars_never_changes_past_equity` |
| run: steps 1 and 3 swapped | 7 | `test_next_close_signal_on_day0_fills_at_close_of_day1_and_earns_from_day2`, `test_next_open_signal_on_day0_fills_at_open_of_day1_so_it_earns_the_day1_intraday_move`, `test_fills_are_recorded_with_their_dates`, `test_equivalence_on_random_walk_with_random_weights`, `test_equivalence_on_real_spy_buy_and_hold_and_a_moving_average_rule`, `test_equivalence_multi_asset_momentum_on_real_universe_train_period`, `test_trend_strategy_matches_vectorized_rule_through_the_history_path` |

Try one yourself: make the change, run `pytest -q`, read which test names fail, then undo it. Each failing name tells you which promise of the engine you just broke (no lookahead, sized against equity, one record per day, a one-day lag).

---
## 6. Method index

| Task | Method | Input | Output |
|---|---|---|---|
| C1 | `DataHandler.__init__` | `dict symbol -> OHLC DataFrame` | sets `symbols`, `index` (common dates), `_data`, `_i = -1`; `ValueError` on bad prices |
| C2 | `DataHandler.bars` | none | generator of `Bar`; moves `_i` to 0, 1, 2, ... |
| C3 | `DataHandler.history` | `symbol` | OHLC rows up to and including today, a copy; `RuntimeError` before the first bar |
| A1 | `Portfolio.equity` | `{symbol: price}` | one float: cash + sum of shares x price |
| A1 | `Portfolio.apply_fill` | `Fill` | none; cash -= q x p + c, shares[symbol] += q |
| A2 | `Portfolio.orders_from_signal` | `Signal` | `list[Order]`, one per symbol |
| A3 | `Portfolio.record` | `timestamp`, `{symbol: close}` | none; stores equity and weights for that day |
| A3 | `Portfolio.equity_curve` | none | float `Series` of equity by date |
| A3 | `Portfolio.weights_history` | none | DataFrame of weights, 0.0 where not held |
| B1 | `ExecutionHandler.__init__` | `fill_on`, `commission_bps`, `spread_bps`, `fractional` | sets `field` ('Close'/'Open') and the settings; `ValueError` on unknown mode |
| B1/B2 | `ExecutionHandler.execute` | `list[Order]`, `Bar`, `Portfolio` | `list[Fill]` (sized, spread-adjusted, commission, whole shares if asked) |
| D1 | `Backtester.run` | none | equity curve (`Series`); `self.fills` filled |

The gate: `pytest` runs 101 tests, including `tests/test_equivalence.py`, which runs this engine and the vectorized `strategy_returns(lag=2)` on the same signals and demands the same equity curve to 1e-9.

