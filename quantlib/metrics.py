"""Return mathematics: simple vs log returns, compounding, annualizing."""

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def simple_returns(prices):
    """Daily simple returns P_t / P_{t-1} - 1."""
    return prices.pct_change().dropna()


def log_returns(prices):
    """Daily log returns ln(P_t / P_{t-1}). These add across time."""
    return np.log(prices / prices.shift(1)).dropna()


def cumulative_return(returns):
    """Total compounded return over the whole period, from simple returns."""
    return (1.0 + returns).prod() - 1.0


def equity_curve(returns, start=1.0):
    """Compounded growth of `start` units of capital, from simple returns."""
    return start * (1.0 + returns).cumprod()


def annualized_return(returns, periods_per_year=TRADING_DAYS):
    """Geometric (CAGR) annualized return from simple returns. The honest number."""
    total = (1.0 + returns).prod()
    years = len(returns) / periods_per_year
    return total ** (1.0 / years) - 1.0


def annualized_volatility(returns, periods_per_year=TRADING_DAYS):
    """Annualized volatility: how much the strategy's returns bounce around, scaled to a year.
    Used as the risk denominator in the Sharpe ratio — the thing that turns a raw return into a
    risk-adjusted one. See Theory 1.1 for the sqrt(time) derivation.
    """
    return returns.std() * (periods_per_year**0.5)


def sharpe_ratio(returns, risk_free_rate=0.0, periods_per_year=TRADING_DAYS):
    """Risk-adjusted return: how much return you earned per unit of volatility taken on.
    Used to compare two strategies with different risk levels on equal footing — a strategy
    with a higher Sharpe delivered more return for the risk it carried, not necessarily more
    raw return. See Theory 1.2 for the formula.
    """
    return (
        annualized_return(returns, periods_per_year) - risk_free_rate
    ) / annualized_volatility(returns, periods_per_year)


def drawdown_series(returns):
    """Drawdown at every point in time: how far below the running peak the equity curve is.
    Used to see *when* and *how deep* losses happened, not just how big they were on average.
    See Theory 1.1 for the formula.
    """
    equity = equity_curve(returns)
    running_peak = equity.cummax()
    return equity / running_peak - 1.0


def max_drawdown(returns):
    """The single worst (most negative) drawdown over the whole period.
    Used to answer "what's the worst loss I'd have had to sit through" -- a question Sharpe
    cannot answer because Sharpe only describes average bumpiness, not the worst single episode.
    See Theory 1.2.
    """
    return min(drawdown_series(returns))


def turnover(weights):
    """Average per-period trading activity: mean of the absolute weight change each period.
    Used as an early proxy for trading costs, before a full cost model exists -- a strategy
    with high turnover will pay more in costs for the same gross return. See Theory 1.3.
    """
    changes = weights.diff().abs().iloc[1:]  # drop the first row: nothing to compare it to
    if isinstance(changes, pd.DataFrame):
        changes = changes.sum(axis=1)  # total weight traded across all assets each period
    return changes.mean()


def summarize(returns, weights=None, risk_free_rate=0.0, periods_per_year=TRADING_DAYS):
    """One results table: every headline metric, computed the same honest way every time.
    Used so that reporting a strategy's performance always shows the full picture -- gross
    return, risk-adjusted return, and worst-case loss together -- never just the flattering
    number in isolation. See Theory 1.4.
    """
    table = {
        "cumulative_return": cumulative_return(returns),
        "annualized_return": annualized_return(returns, periods_per_year),
        "annualized_volatility": annualized_volatility(returns, periods_per_year),
        "sharpe_ratio": sharpe_ratio(returns, risk_free_rate, periods_per_year),
        "max_drawdown": max_drawdown(returns),
    }
    if weights is not None:
        table["turnover"] = turnover(weights)
    return pd.Series(table)
