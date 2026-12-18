# Track D: C++20 core (`cpp/`)

Goal (plan v3, Track D): a C++20 port of the backtest hot path, **verified against the Python
reference engine** (`quantlib/engine.py`) with golden tests, exposed to Python through pybind11, then
a limit-order-book matching engine with deterministic replay. Proof = correctness, determinism and
*measured* performance. Every number below was measured on this machine unless marked "not yet".

## Status

- [x] **D1 Python reference engine** (`quantlib/engine.py`): events, DataHandler, Strategy, Portfolio,
      ExecutionHandler (`next_close` / `next_open`, commission + spread), Backtester.
      Tests: `next_close` equals vectorized `strategy_returns(lag=2)` to 1e-9 (single and 39-asset),
      two runs are bit-identical, end-to-end causality (mutating future bars never changes past equity).
- [x] **Profile (D2 entry check)**, below.
- [~] **D2 port**: `qb::Portfolio` done (6 GoogleTest tests, clean under ASan + UBSan).
      Next: `qb::ExecutionHandler`, then golden tests (>= 5 fixed scenarios, 1e-9 relative).
- [ ] D3 pybind11 zero-copy bindings, benchmark, sanitizers in CI
- [ ] D4 limit order book (price-time priority, cancel/modify, seeded replay, p50/p99 latency)
- [ ] D5 stretch

## Profile of the Python engine (D2 entry check)

Workload: 39 stocks x 3,773 daily bars (2010-2024), momentum weights replayed, `next_open`, 5 bps
commission + 4 bps spread. Machine: Intel Core Ultra 9 275HX, Python 3.14, pandas.

| | time |
| --- | --- |
| vectorized `strategy_returns` | 1.6 ms |
| engine, first version | 1.69 s |
| engine after replacing per-bar pandas row access with numpy arrays | 0.24 s |

The first profile showed **84 % of the time in `DataHandler.bars()`** (pandas `iloc`/`to_dict` per bar),
not in accounting. Porting Portfolio/Execution first would have sped up about a tenth of the run, so
that was fixed in Python first (7x, results unchanged, all tests still pass).

Remaining split, as a share of `Backtester.run` under cProfile (the profiler inflates call-heavy
code, so treat these as estimates): Execution 39 %, Portfolio (orders, record, fill) 28 %, data feed
19 %. If accounting and execution became free, Amdahl's law caps the speedup near 3x, before paying
for the Python/C++ boundary. **The honest framing:** one daily run already takes a quarter of a second,
so the C++ port is justified by sweeps (many parameter sets, walk-forward) and by being the base of the
order-book work, not by a single run being slow. The benchmark in D3 will report whatever it measures.

## Build and test

```bash
cmake -S cpp -B cpp/build && cmake --build cpp/build -j && ctest --test-dir cpp/build --output-on-failure
cmake -S cpp -B cpp/build-san -DQB_SANITIZE=ON && cmake --build cpp/build-san -j \
  && ctest --test-dir cpp/build-san --output-on-failure      # AddressSanitizer + UBSan
```

Toolchain used: g++ 15.3, CMake 4.3, GoogleTest 1.17.0 (fetched by CMake). Warnings are errors
(`-Wall -Wextra -Wpedantic -Wconversion -Werror`).

## Layout

```
cpp/
  CMakeLists.txt
  include/qb/   public headers   (portfolio.hpp)
  src/          implementations  (portfolio.cpp)
  tests/        GoogleTest       (portfolio_test.cpp)
  bench/        Google Benchmark (D3)
```

## Design decisions

- Symbols are integer indices fixed at construction: no string lookups or allocation per bar.
- Mirrors the Python semantics exactly (`cash -= q*p + c`, `equity = cash + sum shares*price`), so
  golden tests compare like with like. Floating-point summation order is the main risk to 1e-9.
- No Python callbacks in the hot loop (D3): signals are computed as arrays first, then passed in.
