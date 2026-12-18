"""Download and validate the committed universe, then write data/manifest.json."""
from pathlib import Path

from quantlib.data import check_prices, load_prices, write_manifest

START, END = "2010-01-01", "2024-12-31"


def read_universe(path="universe.txt"):
    return [l.strip() for l in Path(path).read_text().splitlines() if l.strip() and not l.startswith("#")]


if __name__ == "__main__":
    tickers = read_universe()
    for t in tickers:
        problems = check_prices(load_prices(t, START, END))
        print(f"{t:6s}", "ok" if not problems else problems)
    write_manifest(tickers)
