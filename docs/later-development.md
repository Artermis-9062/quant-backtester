# Later changes and development

Ideas deliberately **not** in the current build. Each says what it is, why it is deferred, and what would
trigger doing it. Add new items at the bottom of the relevant section. Current build: see
`docs/superpowers/specs/2026-12-23-usable-backtester-design.md`.

## 1. Final-run guard (the "test period once" rule)

**Decision for now: strict.** One final run (2019-2024) per strategy **name**, any parameters, any ticker.
A second final run of the same name is refused. Reason: trying several settings on the test period is
data snooping. In a simulation of strategies with zero real edge, the best Sharpe after k tries was
about 0.48 (k=5), 0.76 (k=20), 1.03 (k=100). Strict is also the simplest rule to explain to a beginner.

Possible loosening later, in rough order of effort:

| # | Change | What it allows | Cost / risk | Do it when |
| --- | --- | --- | --- | --- |
| 1 | Key the guard on **name + params** (not name alone) | Final runs of different parameter sets, each recorded | Nothing stops many tries on the test set; each extra final run must count in N and feed the Deflated Sharpe Ratio | The Deflated Sharpe Ratio exists (stage D) |
| 2 | Same params re-run = **reprint the saved result**, not a refusal | Looking at a past final result again | Tiny. The engine is deterministic, so a rerun adds no information | Anytime; low risk |
| 3 | `qb undo-final <strategy>` for a mistaken run (typo in a parameter) | Recover from an honest slip | Must log the undo visibly in `qb history`, or it becomes a loophole | A real slip happens |
| 4 | Make the "NOT YET FROZEN" block a **hard** refusal (now: block, then ask to confirm) | Enforces writing the hypothesis first | Removes the escape hatch for honest cases | If overrides turn up often in `qb history` |
| 5 | Key the guard on name + **ticker/universe** | `trend` on SPY and `trend` on AAPL as separate tests | Trying more tickers is also a variant, so it needs the same N accounting as #1 | Same as #1 |

Open question to settle with #1: what counts as "the same idea"? The guard cannot judge it; it relies on
the strategy name the user gives.

- Momentum universe chosen per run (now fixed to `universe.txt`); each different basket would count as a new variant.

## 2. Friendly UI (after guided mode v1)

- Optional `rich` library for coloured tables, with a plain-text fallback.
- Plots: equity curve vs SPY, drawdown. Terminal (ASCII) first; image files later.
- A `qb compare` command: two runs side by side.
- A web or desktop UI. Out of scope until the CLI is solid.

## 3. Strategies and research

- Pairs trading in `qb run` (needs a pair-selection step and its own trial logging).
- Walk-forward and a sensitivity heatmap command (`qb sweep`), which needs the vectorized path (B3).
- Rank IC, bootstrap CI, Deflated Sharpe in the report (stage D).

## 4. Project plumbing

- B2: GitHub Actions CI (pytest; later C++ with ASan/UBSan).
- B3: vectorized fast path that agrees with the engine on multi-asset data.
- Rename `quantlib` (clashes with QuantLib), e.g. `honestbt`.
- `OWNERSHIP.md`.
