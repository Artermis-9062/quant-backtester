# Hypotheses and parameter ranges

Written before the test period (2019-today) is ever touched. Design rule 7.

## Split (applies to every strategy)
- **Train / development:** 2010-01-01 to 2018-12-31. All exploration happens here.
- **Test:** 2019-01-01 to 2024-12-31. Touched once per strategy, at the very end, after this file,
  the parameters and the code are frozen. The run is logged in `trial_log.json`.
- Universe: `universe.txt` (40 tickers, today's large caps -> survivorship bias, stated in README).

## Strategy: cross-sectional momentum
- **Hypothesis:** stocks that did best over the past ~12 months (skipping the latest month)
  keep outperforming stocks that did worst over the next month (Jegadeesh & Titman 1993). A
  dollar-neutral long-top / short-bottom portfolio earns a positive net Sharpe. I expect it to
  be modest on 40 mega-caps (small cross-section, survivorship bias) and not to survive large
  costs; a Sharpe near 0 on the test period would not surprise me.
- **Parameter ranges tried:** lookback in {126, 189, 252}; skip in {0, 21}; quantile in
  {0.1, 0.2, 0.3}; monthly rebalance. Primary spec (chosen before looking): 252 / 21 / 0.2.
- **Train period:** 2010-01-01 to 2018-12-31
- **Test period (touched once, at the end):** 2019-01-01 to 2024-12-31
- **Date this was frozen:** NOT YET FROZEN

## Template for each further strategy
### Strategy: <name>
- **Hypothesis:**
- **Parameter ranges tried:**
- **Train period:**
- **Test period (touched once, at the end):**
- **Date this was frozen:**
