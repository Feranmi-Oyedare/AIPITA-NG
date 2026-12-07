"""Earth Engine CSVs (monthly by state) -> state x quarter covariates; WorldPop -> state x year."""
from __future__ import annotations

import pandas as pd

from .common import std_state


def _load(files):
    if not files:
        return None
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    df["state"] = df["ADM1_NAME"].map(std_state)
    df["year"] = df["year"].astype(int)
    drop = [c for c in ["ADM1_NAME", "ADM1_CODE", "system:index", ".geo"] if c in df]
    return df.drop(columns=drop).drop_duplicates()


def _to_quarter(df, sums=(), means=(), maxes=()):
    df = df.copy()
    df["month"] = df["month"].astype(int)
    df["quarter"] = (df["month"] - 1) // 3 + 1
    agg = {**{c: "sum" for c in sums}, **{c: "mean" for c in means}, **{c: "max" for c in maxes}, "month": "nunique"}
    q = df.groupby(["state", "year", "quarter"]).agg(agg).reset_index()
    q = q[q.pop("month") == 3]                      # complete quarters only
    q["period"] = q.year.astype(str) + "Q" + q.quarter.astype(str)
    return q.drop(columns=["year", "quarter"])


def build(files_by_kind, out, log):
    parts = []
    ch = _load(files_by_kind.get("gee_chirps"))
    if ch is not None:
        parts.append(_to_quarter(ch, sums=["rain_mm", "rain_days_gt1mm", "heavy_rain_days_gt20mm"],
                                 maxes=["max_daily_rain_mm"]))
    vi = _load(files_by_kind.get("gee_viirs"))
    if vi is not None:
        parts.append(_to_quarter(vi, means=["ntl_mean", "ntl_sum", "cloudfree_obs_mean"]))
    er = _load(files_by_kind.get("gee_era5"))
    if er is not None:
        parts.append(_to_quarter(er.rename(columns={"era5_precip_mm": "era5_rain_mm"}),
                                 sums=["era5_rain_mm"], means=["temp_mean_c"]))
    cov = None
    if parts:
        cov = parts[0]
        for p in parts[1:]:
            cov = cov.merge(p, on=["state", "period"], how="outer")
        cov = cov.sort_values(["state", "period"])
        cov.to_csv(out / "covariates_state_quarter.csv", index=False)
        log(f"  satellite covariates: {len(cov)} rows, {cov.state.nunique()} states, "
            f"{cov.period.min()}-{cov.period.max()}")
    else:
        log.warn("no Earth Engine CSVs found (chirps/viirs/era5) - rainfall, lights, temperature will be empty")

    pops = []
    for kind, src in [("gee_worldpop", "WorldPop R2025A"), ("gee_worldpop_gp", "WorldPop GP (GEE official)")]:
        p = _load(files_by_kind.get(kind))
        if p is not None:
            pops.append(p.rename(columns={"sum": "population"}).assign(source=src))
    wp = None
    if pops:
        wp = pd.concat(pops)[["state", "year", "population", "source"]].sort_values(["source", "state", "year"])
        wp.to_csv(out / "population_worldpop_state_year.csv", index=False)
        log(f"  WorldPop: {len(wp)} rows")
    return cov, wp
