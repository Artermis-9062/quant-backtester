# Your tasks (Python first, C++ later)

You are on branch `practice` (cut from `main`). The whole engine is blank (`quantlib/engine.py`:
DataHandler, Portfolio, ExecutionHandler, Backtester.run); the tests already written are your spec.
Every red test fails with `NotImplementedError`. Data loading, metrics, momentum and pairs are given.
Your job: turn them green, in the order below. Each blank has a docstring with the purpose, the math,
the steps and the traps. Read the docstring, then the test, then write the code.

Run from the repo root (`quant-backtester/`):  `.venv/bin/python -m pytest -q <file> -k "<filter>"`

| Task | Status | Blank in `quantlib/engine.py` | Command | Tests |
| --- | --- | --- | --- | --- |
| A1 | done | `Portfolio.equity`, `apply_fill` | `pytest tests/test_portfolio.py -k "equity_is_cash or fill_charges"` | 2 |
| A2 | done | `Portfolio.orders_from_signal` | `pytest tests/test_portfolio.py -k "turns_signal"` | 1 |
| A3 | done | `Portfolio.record`, `equity_curve`, `weights_history` | `pytest tests/test_portfolio.py -k "weights_after"` | 1 |
| B1 | done | `ExecutionHandler.__init__`, `execute` (fill price + sizing, no costs yet) | `pytest tests/test_execution.py -k "fill_on or next_close_fills or sizing or no_fill or orders_in_one_bar"` | 6 |
| B2 | done | `execute` again: commission, half-spread, whole shares | `pytest tests/test_execution.py -k "commission or spread or whole_shares"` | 3 |
| C1 | done | `DataHandler.__init__` (validate + align) | `pytest tests/test_datahandler.py -k "rejects_bad"` | 1 |
| C2 | done | `DataHandler.bars` | `pytest tests/test_datahandler.py -k "yields or multiple"` | 2 |
| C3 | done | `DataHandler.history` | `pytest tests/test_datahandler.py -k "history"` | 3 |
| D1 | done | `Backtester.run` (the event loop; do this last) | `pytest tests/test_backtester.py` | 6 |
| Gate | done | nothing new: the full suite, incl. `tests/test_equivalence.py` | `pytest` | 101 total |

**Progress: 31 of 31 red tests are green (A1-D1 and the Gate done): 101/101.** Update the Status column as you go.

The C3 tests use `bars()` to move the current day forward, so do C2 before C3.

## What the gate proves
`tests/test_equivalence.py` runs your engine and the vectorized `strategy_returns(lag=2)` on the
same signals (random walk, real SPY, 39-stock momentum) and demands the same equity curve to 1e-9.
It also checks that two runs are bit-identical and that changing future prices never changes past
equity (no lookahead). Passing it is the go/no-go gate from the plan: no strategy is trusted before it.

## Rules of the game
- Don't edit the tests to make them pass. If a test looks wrong, tell me; it is a spec bug, not a hint.
- Stuck for more than ~20 minutes on one task? Ask me for a hint first.
- A working reference solution exists on branch `track-d` (`git show track-d:quantlib/engine.py`).
  Look at it only AFTER your version passes, and compare: where did we differ, and why?
- Commit after each task (`git commit -am "A1: Portfolio.equity and apply_fill"`).

## After the gate: the C++ product (Track D)
| Task | Status | What | Done when |
| --- | --- | --- | --- |
| G1 | done | Golden scenarios: `scripts/make_golden.py` writes 5 fixed scenarios to `tests/golden/` | `pytest tests/test_golden.py` (16 tests) |
| E1 | in progress | C++ readiness drill: `qb::Series` (constructor, copy, move, `std::vector`), GoogleTest, CMake | `ctest` green |
| E2 | todo | `qb::Portfolio` in C++ (you write it) | its unit tests green |
| E3 | todo | `qb::ExecutionHandler` in C++ | golden scenarios g1-g5 reproduced to 1e-9 relative |
| E4 | todo | pybind11 bindings, benchmark, ASan/UBSan in CI | benchmark protocol in the plan; sanitizers pass |
| E5 | todo | Order book: slow reference first, then the fast one, property tests | order-book tests in the plan |
