"""Scoring: point accuracy on a fixed test set, and early-warning performance."""
import numpy as np
import pandas as pd

from roadsafety.availability import available


def test_set(F: pd.DataFrame, models: list[str], start: str, end: str) -> pd.DataFrame:
    """Test state-quarters scored by EVERY model in EVERY scenario, so all models face the same questions."""
    E = F[(F["period"] >= start) & (F["period"] <= end)].dropna(subset=models)
    n = E.groupby(["state", "period"])["scenario"].nunique()
    keep = n[n == F["scenario"].nunique()].index
    E = E.set_index(["state", "period"])
    return E[E.index.isin(keep)].reset_index()


def score(g: pd.DataFrame, model: str) -> dict:
    err = g[model] - g["killed"]
    nat = g.groupby("period")[[model, "killed"]].sum()
    return {"MAE": err.abs().mean(), "WAPE %": 100 * err.abs().sum() / g["killed"].sum(),
            "bias": err.mean(), "national MAE": (nat[model] - nat["killed"]).abs().mean(), "n": len(g)}


def point_metrics(E: pd.DataFrame, models: list[str]) -> pd.DataFrame:
    return pd.DataFrame([{"scenario": s, "model": m, **score(g, m)}
                         for s, g in E.groupby("scenario") for m in models])


def surge_probability(past_errors, forecast, norm, threshold=0.2, min_past=74) -> float:
    """Share of past log-errors large enough to push this forecast above the surge level."""
    if len(past_errors) < min_past:
        return np.nan
    return float((past_errors > np.log(((1 + threshold) * norm + 1) / (forecast + 1))).mean())


def warning_metrics(F, E, published, rel, scenario="start", model="Tier 1",
                    cutoffs=(0.5, 0.65), threshold=0.2, min_past=74) -> pd.DataFrame:
    F = F.assign(log_error=np.log((F["killed"] + 1) / (F[model] + 1)))
    past_all = F[(F["scenario"] == scenario) & F["log_error"].notna()]
    G = E[E["scenario"] == scenario]
    norm = G["Seasonal average (3 yrs)"]                         # the state's usual level
    surge = (G["killed"] > (1 + threshold) * norm).to_numpy()
    p = np.array([surge_probability(past_all.loc[past_all["period"].isin(available(t, scenario, published, rel)),
                                                 "log_error"].to_numpy(), f, nm, threshold, min_past)
                  for t, f, nm in zip(G["period"], G[model], norm)])
    rows = []
    for c in cutoffs:
        warn = np.nan_to_num(p, nan=0) >= c
        rows.append({"cutoff": c, "surges": int(surge.sum()), "warnings": int(warn.sum()),
                     "correct": int((warn & surge).sum()),
                     "share correct": (warn & surge).sum() / max(warn.sum(), 1),
                     "share of surges caught": (warn & surge).sum() / max(surge.sum(), 1)})
    return pd.DataFrame(rows)