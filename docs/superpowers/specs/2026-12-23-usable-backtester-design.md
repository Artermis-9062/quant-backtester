# Usable backtester (Stage B1): design

Status: **approved by the user (2026-12-23).** Next step: the build plan.
Context: `docs/PROJECT-CORE.md` in the notes repo (stage B, "usable" target).

## 1. Intent

Turn the finished Python engine into something a **new trader who knows little programming** can run:
pick a strategy and a date range, get an honest result in plain English, and be unable to cheat the
project's research rules by accident. The same tool is the "usable" deliverable of the project brief
(a stranger runs it from one command, results come through `summarize()` with costs included).

The user (engine author) writes the logic; the AI writes presentation and plumbing (see section 7).

## 2. Goals, non-goals, anti-goals

**Goals**
- One command runs a strategy over a date range on cached data and prints a results table.
- Every run is logged, so the number of variants tried (N) stays honest.
- The test period (2019-2024) can be run **once per strategy**, deliberately, and never by accident.
- A friendly layer: guided prompts, plain-English explanations, no tracebacks for normal mistakes.

**Non-goals (this stage)**
- Live or paper trading, a web or desktop UI, plots, new strategies beyond `trend` and `momentum`
  (pairs comes later), the vectorized sweep path (B3), CI (B2), the C++ core.

**Anti-goals (a failure even if it "works")**
- A tool that lets anyone re-run the test period until it looks good.
- Output that reads as investment advice or a prediction.
- A result that silently ignores costs, or a number that did not come through `summarize()`.
- Jargon with no explanation shown to a beginner.

## 3. Approaches considered

| | What | Trade-off |
| --- | --- | --- |
| **A (chosen by the user)** | A thin command over one Python function `run_backtest(...)`. Flags for scripting, a guided mode on top. | Least work; the function is what the C++ core later replaces under the same command. No config files at first. |
| B | Run described in a JSON config file. | Repeatable, but adds a schema to design and test before a second user exists. |
| C | Function plus notebook only. | Fastest, but not a command a stranger can run. |

The user picked **A**, then asked for a friendly CLI UI for new traders. That became the two phases below.

## 4. The design

### Layers (bottom to top)

1. `quantlib/runner.py`: `run_backtest(strategy, params, symbols, start, end, costs, mode) -> RunResult`.
   Loads data, builds the strategy, runs the engine, returns a plain object: `equity` (Series),
   `fills` (list), `summary` (from `metrics.summarize`), `benchmark_summary` (buy-and-hold SPY over the
   same dates), `config` (everything needed to reproduce). No printing, no file writing.
2. `quantlib/guard.py`: the research-rule logic (section 5).
3. `quantlib/cli.py` + `quantlib/__main__.py` + a `qb` console script (in `pyproject.toml`):
   - `qb run <strategy> [options]`: scripted mode, all flags.
   - `qb` with no arguments, or `qb guide`: **guided mode** (phase 2).
   - `qb explain <term>`: plain-English glossary (Sharpe, drawdown, turnover, spread, bps, ...).
   - `qb history`: prints the trial count per strategy and which strategies have had their final run.
4. `quantlib/report.py`: formats a `RunResult` as terminal text and writes `reports/<run-id>/`
   (`report.md`, `summary.json`, `equity.csv`, `fills.csv`).

### Strategies exposed

| Name | Engine route | Notes |
| --- | --- | --- |
| `trend` | `TrendStrategy(window)` as a real `Strategy` | One ticker (default SPY). `--window`, default 20. |
| `momentum` | `research.rebalanced_weights(...)` fed to `SignalReplay` | Universe `universe.txt` (the 40 tickers, not SPY). `--lookback` 252, `--skip` 21, `--quantile` 0.2. |

### Defaults (my calls, changeable)

- Fill mode `next_open` (the realistic mode). Commission 1 bp, spread 2 bps. Start cash 100,000.
  Fractional shares on. Cost presets in guided mode: none / typical (the above) / high (5 and 10 bps).
- Dates: train period only, 2010-01-01 to 2018-12-31.
- Benchmark: buy-and-hold SPY over the same dates, shown beside the strategy.
- Results are always **net of costs**, and gross is shown too (same run with zero costs).

### Output (scripted mode, sketch)

```
Strategy: trend (window 20) on SPY   2010-01-04 .. 2018-12-31   costs: 1 bp + 2 bps, fills at next open
                    Strategy    Buy-and-hold SPY
Total return          +64.2%        +201.3%
Annual return           5.7%           13.0%
Annual volatility      9.1%          14.4%
Sharpe                  0.63           0.90
Max drawdown          -14.8%         -19.4%
Trades                  212
Cost paid (net-gross)  -3.1%
Variants tried so far for 'trend': 7      Test period: not used
```

Numbers are illustrative; the real ones come from the engine.

### Guided mode (phase 2), sketch

```
Welcome. This tool tests a trading idea on past prices. It does not predict anything.
1) trend     Hold the stock when it is above its recent average, else hold cash.
2) momentum  Hold the recent winners in a basket of stocks, short the losers.
Pick one [1-2]: 1
Which stock? [SPY]:
...
Result: ... "Sharpe 0.63: return per unit of risk. Below about 0.5 is weak, above 1 is strong."
Save a report? [y/N]
```

Rules for the friendly layer: every number gets a one-line meaning; errors are plain sentences with a
fix ("I don't have data for XYZ. Known tickers: ..."); jargon is defined on first use. Stdlib `input()`
and printing in the first version; the `rich` library for tables and colour is an optional nicety added
later, with a plain-text fallback (my call; keeps install light).

## 5. The research-rule guard (`quantlib/guard.py`, the user writes the logic)

- **Train/test boundary.** Dates are validated: `start >= 2010-01-01`; a run whose end date is after
  2018-12-31 touches the test period and is rejected unless it is a final run.
- **Final run.** `qb run <strategy> --final` runs exactly 2019-01-01 to 2024-12-31 with the frozen
  parameters given on the command line. It asks the user to type the strategy name to confirm.
  It is **refused if that strategy already has a final run** recorded in `final_log.json`
  (strategy name, params, dates, test Sharpe, date). Refusal message explains why (plain English).
- **Warm-up for final runs.** Momentum needs history before 2019. Weights are computed on the full
  price panel (they only use data up to each day), then the engine and the metrics cover the test dates
  only. For `trend` the first `window` test days have no signal (documented, not hidden).
- **Trial logging.** Every non-final run is appended to `trial_log.json` via `trials.log_trial` with its
  train Sharpe. Re-running the exact same strategy and params is not a new variant and is not logged
  again.
- **Decision (user): strict.** One final run per strategy **name**, whatever the parameters or ticker.
  Looser variants are recorded in `docs/later-development.md`, section 1.
- **HYPOTHESES.md check (user decision).** Before a final run executes, the guard reads
  `HYPOTHESES.md`: under the heading `## Strategy: <name>` it looks at the line
  `- **Date this was frozen:** ...`. If the strategy has no section, or the line says `NOT YET FROZEN`
  or is empty, the run is **blocked and the user is asked to confirm** before anything executes.
  Confirming means typing the strategy name again; anything else cancels. A confirmed override is
  written into `final_log.json` (`"hypotheses_frozen": false`) and shown in `qb history`, so it
  stays visible. (My reading of "always ask for confirmation if it's blocked"; a soft block with a
  confirmation, not a hard refusal. The "already ran once" refusal above stays a hard refusal.)

## 6. Constraints

- Python 3.9+, existing deps (numpy, pandas); no new required dependency.
- Data comes from the cache in `data/` (`load_prices`, `check_prices`); network only if a ticker is missing.
- Deterministic: same inputs give identical output (the engine already guarantees this).
- Must keep the existing 117 tests green; do not edit existing tests to make them pass.
- Runs on the train period for a single ticker finish in a few seconds on the cached data.

## 7. Who writes what

| The user writes (logic) | The AI writes (presentation and plumbing) |
| --- | --- |
| `runner.run_backtest` (data to engine to result) | argument parsing, `--help` text, console-script entry |
| `guard.py` rules (date check, final-once, dedup logging) | table/report formatting, `report.md` and CSV writing |
| mapping strategy name + params to a strategy object | guided-mode prompts and flow, glossary text, plain-English error text |
| gross-vs-net computation | dtype and display conversions |

## 8. Tests (acceptance)

- Runner: result equals driving the engine by hand for the same inputs; two runs are bit-identical.
- Guard: a run ending after 2018-12-31 without `--final` is rejected; a second `--final` for the same
  strategy is refused; a first `--final` succeeds and is recorded; identical re-run is not re-logged;
  trial count increases for a new variant.
- Costs: net total return is below gross for a run that trades.
- CLI: `main(argv)` smoke tests for `run`, `explain`, `history`; bad ticker and bad dates give plain
  messages and a non-zero exit code, never a traceback.
- Guided mode: scripted input (monkeypatched `input`) walks through a full run.
- **Done when** a fresh clone can run `pip install -e .` then `qb run trend` and `qb` (guided), the
  second final run is refused, and `qb history` shows the trial count.

## 9. Phasing

- **B1a:** runner, guard, `qb run`, report, `qb history`. (Usable by a programmer.)
- **B1b:** guided mode, `qb explain`, plain-English errors. (Usable by a beginner.)
- Then B2 (CI) and B3 (vectorized sweeps), separate designs.

## 10. Left to the builder

Exact report layout and wording; exact glossary entries; `run-id` format; how `RunResult` is named
internally; whether cost presets live in code or a small table; Windows terminal quirks.

## 11. Decisions made

1. Final run with an unfrozen `HYPOTHESES.md`: blocked, then ask for confirmation (section 5).
2. `momentum` universe: fixed to `universe.txt` (40 tickers) for now; choosing per run is later work.
