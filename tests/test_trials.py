import json

import pytest

from quantlib.trials import count_trials, log_trial


def test_log_appends_and_counts(tmp_path):
    path = tmp_path / "trial_log.json"
    assert count_trials(path) == 0
    log_trial(path, "momentum", {"lookback": 252}, train_sharpe=0.5)
    log_trial(path, "momentum", {"lookback": 126}, train_sharpe=0.3)
    assert count_trials(path) == 2
    rows = json.loads(path.read_text())
    assert rows[0]["params"] == {"lookback": 252} and rows[1]["train_sharpe"] == 0.3
    assert rows[0]["date"]  # every trial is date-stamped


def test_count_can_be_filtered_by_strategy(tmp_path):
    path = tmp_path / "t.json"
    log_trial(path, "momentum", {}, 0.1)
    log_trial(path, "pairs", {}, 0.2)
    assert count_trials(path, "pairs") == 1


def test_numpy_floats_are_serialisable(tmp_path):
    import numpy as np

    log_trial(tmp_path / "t.json", "x", {"a": np.float64(1.5)}, np.float64(0.25))
    assert count_trials(tmp_path / "t.json") == 1


def test_selection_trials_can_have_no_sharpe(tmp_path):
    log_trial(tmp_path / "t.json", "pairs-selection", {"pair": "A/B", "coint_p": 0.4}, None)
    assert count_trials(tmp_path / "t.json", "pairs-selection") == 1
