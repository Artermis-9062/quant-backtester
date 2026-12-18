"""Trial log (design rule 6): every variant ever tried is recorded, so N can be reported.

N matters because the best of many tries looks better than it really is (multiple testing).
"""

import json
from datetime import date
from pathlib import Path


def _read(path):
    p = Path(path)
    return json.loads(p.read_text()) if p.exists() else []


def log_trial(path, strategy, params, train_sharpe, note=""):
    rows = _read(path)
    rows.append(
        {
            "strategy": strategy,
            "params": params,
            "train_sharpe": None if train_sharpe is None else float(train_sharpe),
            "date": date.today().isoformat(),
            "note": note,
        }
    )
    Path(path).write_text(json.dumps(rows, indent=2, default=float))
    return len(rows)


def count_trials(path, strategy=None):
    return sum(1 for r in _read(path) if strategy is None or r["strategy"] == strategy)
