"""Download and validate the committed universe, then write data/manifest.json."""
from quantlib.data import check_prices, load_prices, read_universe, write_manifest

START, END = "2010-01-01", "2024-12-31"


if __name__ == "__main__":
    tickers = read_universe()
    for t in tickers:
        problems = check_prices(load_prices(t, START, END))
        print(f"{t:6s}", "ok" if not problems else problems)
    write_manifest(tickers)
