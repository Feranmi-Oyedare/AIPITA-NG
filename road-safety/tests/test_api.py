import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from roadsafety import api


@pytest.fixture
def client(tmp_path, monkeypatch):
    pd.DataFrame([
        {"target_quarter": "2026Q4", "state": "Lagos", "forecast": 80.0, "range_low": 60.0, "range_high": 100.0,
         "usual_level": 70.0, "surge_probability": 0.7, "status": "WARNING", "small_numbers": False},
        {"target_quarter": "2026Q4", "state": "Bayelsa", "forecast": 4.0, "range_low": 1.0, "range_high": 8.0,
         "usual_level": None, "surge_probability": None, "status": "Insufficient data", "small_numbers": True},
    ]).to_csv(tmp_path / "outlook.csv", index=False)
    pd.DataFrame([{"target_quarter": "2026Q4", "forecast": 84.0, "range_low": 70.0, "range_high": 95.0}]
                 ).to_csv(tmp_path / "outlook_national.csv", index=False)
    (tmp_path / "outlook_meta.json").write_text(json.dumps({
        "model": "Tier 1", "issue_date": "2026-10-22", "latest_data_quarter": "2026Q1", "data_sha256": "abc123"}))
    (tmp_path / "metrics.json").write_text(json.dumps({"mae_start": {"Tier 1": 12.65}}))

    monkeypatch.setenv("ROADSAFETY_ARTIFACTS", str(tmp_path))   # point the API at the fake files
    api.load.cache_clear()                                       # forget anything loaded before
    yield TestClient(api.app)
    api.load.cache_clear()


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["latest_data_quarter"] == "2026Q1"


def test_state_lookup_is_case_insensitive(client):
    r = client.get("/outlook/lagos")
    assert r.status_code == 200
    assert r.json()[0]["state"] == "Lagos"


def test_unknown_state_is_404(client):
    assert client.get("/outlook/atlantis").status_code == 404


def test_warnings_only_lists_warned_states(client):
    states = [row["state"] for row in client.get("/warnings").json()]
    assert states == ["Lagos"]


def test_missing_values_become_null(client):
    bayelsa = client.get("/outlook/bayelsa").json()[0]
    assert bayelsa["usual_level"] is None
