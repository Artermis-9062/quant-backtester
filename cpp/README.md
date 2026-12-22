# C++ core (`cpp/`)

Track D of the plan: a C++20 port of the engine, checked against the Python reference with the
golden scenarios in `tests/golden/`, then an order book. Task list: see `TASKS.md` (E1-E5).

## Build and test
```
cmake -S cpp -B cpp/build -DCMAKE_BUILD_TYPE=Debug
cmake --build cpp/build -j
ctest --test-dir cpp/build --output-on-failure
```
With sanitizers (AddressSanitizer + UndefinedBehaviorSanitizer):
```
cmake -S cpp -B cpp/build-san -DQB_SANITIZE=ON -DCMAKE_BUILD_TYPE=Debug
cmake --build cpp/build-san -j && ctest --test-dir cpp/build-san --output-on-failure
```
Run one test: `cpp/build/qb_tests --gtest_filter='Series.Move*'`.
