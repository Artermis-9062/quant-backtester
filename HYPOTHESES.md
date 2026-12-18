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

## Strategy: pairs trading (cointegration, OLS hedge ratio, OU half-life, z-score)
- **Hypothesis:** the log-price spread between two economically similar stocks,
  $s_t = \ln Y_t - \beta \ln X_t - \alpha$, is mean-reverting. When the z-score of the spread is
  stretched (|z| > entry) the gap closes more often than it widens, so trading against it earns a
  positive net Sharpe. Costs (two legs, round trips) and regime breaks (a pair stops being
  related) are the main threats; I expect most candidate pairs to fail the cointegration test
  out of sample and the net result to be small or negative.
- **Candidate pairs (fixed before looking):** KO/PEP, XOM/CVX, V/MA, HD/LOW, JPM/BAC, CAT/DE,
  PG/CL, WFC/C (8 pairs, all same sector). N for multiple testing counts all 8, not just winners.
- **Windows:** formation 2010-01-01..2014-12-31 (fit alpha, beta, cointegration p-value, half-life);
  validation 2015-01-01..2018-12-31 (compare parameters, hedge ratio frozen from formation);
  test 2019-01-01..2024-12-31 (touched once).
- **Parameter ranges tried:** z-score window in {20, 40, 60}; entry in {1.5, 2.0, 2.5}; exit in
  {0.0, 0.5}; stop fixed at 4.0. Primary spec (chosen before looking): window 60, entry 2.0,
  exit 0.5, stop 4.0.
- **Pair selection rule:** trade a pair only if the formation-window Engle-Granger p-value < 0.05
  AND half-life in [2, 60] days. (With 8 candidate pairs, ~0.4 are expected to pass by luck alone.)
- **Selection outcome (formation window 2010-2014):** all 8 pairs REJECTED (coint p-values 0.15-0.92,
  half-lives 55-404 days). No pair is traded under this rule. Logged as 8 `pairs-selection` trials.
  The rule was not loosened after seeing this.
- **Date this was frozen:** NOT YET FROZEN

## Template for each further strategy
### Strategy: <name>
- **Hypothesis:**
- **Parameter ranges tried:**
- **Train period:**
- **Test period (touched once, at the end):**
- **Date this was frozen:**
