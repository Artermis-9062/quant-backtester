"""Event-driven engine: DataHandler, Strategy, Portfolio, ExecutionHandler, Backtester."""

import pandas as pd

from quantlib.data import check_prices
from quantlib.events import Bar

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
        self._i = -1

    def bars(self):
        """Generator yielding each Bar in date order; advances the visible history."""
        for self._i in range(len(self.index)):
            ts = self.index[self._i]
            yield Bar(ts, {s: self._data[s].iloc[self._i].to_dict() for s in self.symbols})

    def history(self, symbol):
        """OHLC rows up to and including the current bar, as a copy."""
        if self._i < 0:
            raise RuntimeError("no bar has been delivered yet")
        return self._data[symbol].iloc[: self._i + 1].copy()
