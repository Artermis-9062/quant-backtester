"""Research helpers: turning signals into strategy returns, without lookahead."""

import pandas as pd


def strategy_returns(signal, returns, lag=1):
    """Daily strategy returns from a signal, with the lag rule enforced.

    A signal computed from the close of day t earns the return of day t+lag, never day t.
    Every P&L in the project goes through here (design rule 2). Works for a single asset
    (Series) or many (DataFrame of weights x DataFrame of returns, summed across columns).
    The first `lag` days have no position yet and are dropped, not counted as zero.
    """
    if lag < 1:
        raise ValueError(f"lag must be >= 1 to avoid lookahead, got {lag}")
    position = signal.shift(lag)
    pnl = position * returns
    if isinstance(pnl, pd.DataFrame):
        pnl = pnl.sum(axis=1, min_count=1)
    return pnl.iloc[lag:].dropna()
