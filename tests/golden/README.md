# Golden scenarios

Fixed inputs and the outputs the Python engine produced for them. The C++ port must reproduce
`expected_equity.csv` and `expected_fills.csv` to 1e-9 relative. Regenerate with
`.venv/bin/python scripts/make_golden.py` (seeded: running it again changes nothing).

| Scenario | Assets | Fill | Costs (commission / spread bps) | Shares | What it checks |
| --- | --- | --- | --- | --- | --- |
| g1_buy_and_hold_close | 1 | next_close | 0 / 0 | fractional | the lag rule alone, one fill |
| g2_rebalance_open_with_costs | 1 | next_open | 5 / 10 | fractional | open fills, commission and half-spread, buys and sells |
| g3_whole_shares | 1 | next_close | 10 / 0 | whole | rounding toward zero, commission on the rounded quantity |
| g4_long_short_three_assets | 3 | next_close | 2 / 5 | fractional | negative weights (shorts), several orders sized against one equity |
| g5_four_assets_open_whole_shares | 4 | next_open | 5 / 8 | whole | everything at once |

## Files in each folder

| File | Columns / keys | Notes |
| --- | --- | --- |
| `prices.csv` | `date,symbol,Open,High,Low,Close` | long format, one row per symbol and day, sorted by date then symbol |
| `weights.csv` | `date,<symbol>...` | target weights decided at that day's close; an **empty cell means no signal** (not zero) |
| `config.json` | `fill_on, commission_bps, spread_bps, fractional, initial_cash` | engine settings |
| `expected_equity.csv` | `date,equity` | one row per day, written by `portfolio.record` after that day's fills |
| `expected_fills.csv` | `date,symbol,quantity,price,commission` | every fill in the order the engine produced them; quantity < 0 is a sell |

Floats are written with Python `repr`, so they parse back to the exact same double.
