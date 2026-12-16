"""Web API: serves the latest Outlook from the saved artifacts (no model is refitted per request).
Run locally:  uvicorn roadsafety.api:app --reload      then open http://127.0.0.1:8000/docs"""
import json
import os
from functools import lru_cache
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from roadsafety.config import load_config

app = FastAPI(
    title="Nigeria Road Safety Outlook",
    version="0.1.0",
    description="Quarterly forecasts of REPORTED road-crash deaths for Nigeria's 37 states, with surge warnings. "
                "Reported deaths are far below true deaths (WHO estimate); read forecasts as what will be recorded.",
)


# ---------- response shapes: FastAPI checks every response against these and documents them
class StateForecast(BaseModel):
    target_quarter: str
    state: str
    forecast: float
    range_low: float
    range_high: float
    usual_level: float | None
    surge_probability: float | None
    status: str
    small_numbers: bool


class NationalForecast(BaseModel):
    target_quarter: str
    forecast: float
    range_low: float
    range_high: float


class Outlook(BaseModel):
    issue_date: str
    latest_data_quarter: str
    model: str
    national: list[NationalForecast]
    states: list[StateForecast]


# ---------- loading the artifacts (once, then cached in memory)
def artifacts_dir() -> Path:
    """ROADSAFETY_ARTIFACTS lets a server or a test point the API at another folder."""
    return Path(os.environ.get("ROADSAFETY_ARTIFACTS", load_config()["paths"]["artifacts"]))


@lru_cache
def load() -> dict:
    art = artifacts_dir()
    try:
        return {
            "states": pd.read_csv(art / "outlook.csv"),
            "national": pd.read_csv(art / "outlook_national.csv"),
            "meta": json.loads((art / "outlook_meta.json").read_text()),
            "metrics": json.loads((art / "metrics.json").read_text()),
        }
    except FileNotFoundError as e:
        raise HTTPException(503, f"No forecasts yet - run `roadsafety run` first ({e.filename})")


def records(df: pd.DataFrame) -> list[dict]:
    """DataFrame -> list of dicts, with NaN turned into None (JSON has no NaN)."""
    return df.astype(object).where(df.notna(), None).to_dict(orient="records")


# ---------- endpoints
@app.get("/health")
def health():
    """Is the service up, and which model and data is it serving?"""
    meta = load()["meta"]
    return {"status": "ok", **{k: meta[k] for k in ("model", "issue_date", "latest_data_quarter", "data_sha256")}}


@app.get("/outlook", response_model=Outlook)
def outlook():
    """Full Outlook: national totals and every state, current and next quarter."""
    d = load()
    m = d["meta"]
    return {"issue_date": m["issue_date"], "latest_data_quarter": m["latest_data_quarter"], "model": m["model"],
            "national": records(d["national"]), "states": records(d["states"])}


@app.get("/outlook/{state}", response_model=list[StateForecast])
def outlook_for_state(state: str):
    """One state's forecasts (case-insensitive, e.g. /outlook/lagos)."""
    s = load()["states"]
    rows = s[s["state"].str.lower() == state.lower()]
    if rows.empty:
        raise HTTPException(404, f"Unknown state {state!r}. Valid: {', '.join(sorted(s['state'].unique()))}")
    return records(rows)


@app.get("/warnings", response_model=list[StateForecast])
def warnings():
    """States warned of a surge (>20% above their usual level)."""
    s = load()["states"]
    return records(s[s["status"] == "WARNING"])


@app.get("/metrics")
def metrics():
    """Backtest accuracy behind the forecasts, and the data it was computed on."""
    return load()["metrics"]


@app.get("/", include_in_schema=False)
def root():
    """Send visitors of the bare address to the interactive docs."""
    from fastapi.responses import RedirectResponse
    return RedirectResponse("/docs")
