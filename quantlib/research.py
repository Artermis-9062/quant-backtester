"""Research helpers: turning signals into strategy returns, without lookahead."""

import numpy as np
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


# ---------------------------------------------------------------------------
# Cross-sectional momentum (Jegadeesh & Titman): winners keep winning for months.
# "Cross-sectional" = rank stocks against EACH OTHER on the same day, rather than
# asking whether one stock is going up in absolute terms.
# ---------------------------------------------------------------------------


def momentum_scores(prices, lookback=252, skip=21):
    """s_{i,t} = P_{i,t-skip} / P_{i,t-lookback} - 1  (the "12-1" score for 252/21).

    Past-year return, skipping the latest month: one-month returns tend to reverse, so including
    them pollutes the signal. Uses only prices up to day t.
    """
    return prices.shift(skip) / prices.shift(lookback) - 1.0


def momentum_weights(scores, quantile=0.2):
    """Long the top-k, short the bottom-k scores on one day; k = max(1, floor(quantile * n)).

    Each long gets +0.5/k, each short -0.5/k, so weights sum to 0 (dollar-neutral: market
    direction cancels) and absolute weights sum to 1 (gross exposure 1). NaN scores are skipped.
    """
    valid = scores.dropna()
    w = pd.Series(0.0, index=scores.index)
    if len(valid) < 2:
        return w
    k = max(1, int(np.floor(quantile * len(valid))))
    ranked = valid.sort_values(kind="stable")
    w[ranked.index[-k:]] = 0.5 / k
    w[ranked.index[:k]] = -0.5 / k
    return w


def month_end_dates(index):
    """Last trading day of each calendar month present in `index`."""
    s = pd.Series(index, index=index)
    return pd.DatetimeIndex(s.groupby([index.year, index.month]).max().values)


def rebalanced_weights(prices, lookback=252, skip=21, quantile=0.2):
    """Daily target-weight table: re-ranked at each month-end close, held until the next.

    Rows before the first month-end with a full score cross-section are 0 (no position). The
    weight in row t depends only on prices up to the last month-end <= t.
    """
    scores = momentum_scores(prices, lookback, skip)
    rebal = month_end_dates(prices.index)
    on_rebal = pd.DataFrame(
        [momentum_weights(scores.loc[d], quantile) for d in rebal], index=rebal, columns=prices.columns
    )
    return on_rebal.reindex(prices.index).ffill().fillna(0.0)
