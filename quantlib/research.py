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


# ---------------------------------------------------------------------------
# Pairs trading. Two stocks X, Y whose log prices drift together ("cointegrated"): the gap
#   s_t = ln Y_t - beta * ln X_t - alpha
# is mean-reverting even though each price alone is a random-walk-like. Trade the gap.
# ---------------------------------------------------------------------------


def hedge_ratio(log_y, log_x):
    """OLS fit ln Y = alpha + beta ln X + eps. Returns (alpha, beta).

    beta is the hedge ratio: dollars of X to short per dollar of Y held long so the pair's
    exposure to their common movement cancels. Fit on the formation window only.
    """
    beta, alpha = np.polyfit(np.asarray(log_x, float), np.asarray(log_y, float), 1)
    return alpha, beta


def half_life(spread):
    """Ornstein-Uhlenbeck half-life in bars, from the AR(1) fit  s_t = c + phi s_{t-1} + e.

    Mean reversion: ds = -theta (s - mu) dt + sigma dW  ->  discretely phi = e^{-theta}, and the
    gap shrinks by half every  ln 2 / theta = -ln 2 / ln(phi)  bars. phi >= 1 means no reversion
    (returns inf); phi <= 0 means it reverts within a bar (returns 0).
    """
    s = np.asarray(spread, float)
    phi = np.polyfit(s[:-1], s[1:], 1)[0]
    if phi >= 1.0:
        return np.inf
    if phi <= 0.0:
        return 0.0
    return -np.log(2.0) / np.log(phi)


def coint_pvalue(log_y, log_x):
    """Engle-Granger cointegration test p-value. Small (<0.05) = evidence the spread is stationary.

    Beware multiple testing: test 8 pairs and ~0.4 pass by luck at the 5% level.
    """
    from statsmodels.tsa.stattools import coint

    return float(coint(np.asarray(log_y, float), np.asarray(log_x, float))[1])


def rolling_zscore(spread, window):
    """z_t = (s_t - mean of last `window` values) / sample std of them, including s_t itself.

    "How many standard deviations is the gap from its recent normal?" Causal: uses data <= t.
    """
    roll = spread.rolling(window)
    return (spread - roll.mean()) / roll.std()


def pair_positions(z, entry=2.0, exit=0.5, stop=4.0):
    """Z-score state machine -> position in the spread: +1 long (long Y, short X), -1 short, 0 flat.

    Flat -> +1 when -stop < z < -entry (gap unusually negative: Y cheap vs X); flat -> -1 when
    entry < z < stop. Long exits when z > -exit (gap closed) or z < -stop (relationship broke:
    cut the loss); short mirrors. |z| beyond stop never opens a trade. NaN z forces flat.
    """
    pos, state = [], 0
    for v in np.asarray(z, float):
        if np.isnan(v):
            state = 0
        elif state == 0:
            if -stop < v < -entry:
                state = 1
            elif entry < v < stop:
                state = -1
        elif state == 1:
            if v > -exit or v < -stop:
                state = 0
        else:
            if v < exit or v > stop:
                state = 0
        pos.append(state)
    return pd.Series(pos, index=getattr(z, "index", None))


def pair_weights(position, beta, y, x):
    """Turn a spread position into portfolio weights with gross exposure 1 while in a trade.

    Long spread = +1/(1+|beta|) in Y and -beta/(1+|beta|) in X: the dollar legs are in ratio
    1 : beta, so the common market move cancels.
    """
    scale = 1.0 + abs(beta)
    return pd.DataFrame({y: position / scale, x: -position * beta / scale})
