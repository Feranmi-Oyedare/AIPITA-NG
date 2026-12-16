"""Regression tests: the package must reproduce the paper. Run quickly without them: pytest -m "not slow"."""
import pandas as pd
import pytest

from roadsafety import evaluate, forecast, ingest, train, validate
from roadsafety.config import load_config

pytestmark = pytest.mark.slow

PAPER_MAE = {"Tier 2": 12.92, "Tier 1": 12.65, "Tier 1 (last 8 quarters)": 13.35,
             "Seasonal average (3 yrs)": 13.45, "Persistence": 15.74, "Seasonal naive": 16.06}


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """Run every stage once, into a temporary folder so real artifacts and history are untouched."""
    cfg = load_config()
    tmp = tmp_path_factory.mktemp("pipeline")
    cfg["paths"]["processed"], cfg["paths"]["artifacts"] = tmp / "processed", tmp / "artifacts"
    cfg["paths"]["history"] = tmp / "history.csv"
    ingest.run(cfg)
    assert validate.run(cfg).ok
    pm = evaluate.run(cfg)
    train.run("2026-10-22", cfg)
    outlook, national = forecast.run(cfg)
    return cfg, pm, outlook, national


def test_backtest_reproduces_paper(run):
    _, pm, _, _ = run
    start = pm[pm.scenario == "start"].set_index("model")
    assert (start["n"] == 481).all()
    for model, mae in PAPER_MAE.items():
        assert start.loc[model, "MAE"] == pytest.approx(mae, abs=0.005), model


def test_warnings_reproduce_paper(run):
    cfg = run[0]
    wm = pd.read_csv(cfg["paths"]["artifacts"] / "warning_metrics.csv").set_index("cutoff")
    assert (wm.loc[0.5, "warnings"], wm.loc[0.5, "correct"]) == (135, 56)
    assert (wm.loc[0.65, "warnings"], wm.loc[0.65, "correct"]) == (65, 34)


def test_outlook_reproduces_paper(run):
    _, _, outlook, national = run
    warned = outlook[outlook.status == "WARNING"].groupby("target_quarter").size()
    assert warned["2026Q4"] == 7 and warned["2027Q1"] == 4
    assert national.set_index("target_quarter").loc["2026Q4", "forecast"] == pytest.approx(1529, abs=1)


def test_history_logs_only_new_data(run):
    path = run[0]["paths"]["history"]
    assert len(pd.read_csv(path)) == 1                                   # first run wrote one row
    assert evaluate.log_history(path, {"data_sha256": pd.read_csv(path)["data_sha256"].iloc[-1]}) is False
    assert evaluate.log_history(path, {"data_sha256": "new-data"}) is True
    assert len(pd.read_csv(path)) == 2
