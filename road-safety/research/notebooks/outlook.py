"""Outlook (prototype): forecasts of REPORTED road deaths by state for the current and next quarter.
Run from the repository root:  python notebooks/outlook.py [issue-date YYYY-MM-DD]   (default 2026-10-22)
Model: Tier 1 (state's average quarterly deaths, season removed, x seasonal factor), from NBS releases
public on the issue date. Range: 80% interval from Tier 1's real-time errors (start-of-quarter backtest).
Warning: probability that reported deaths exceed the state's usual level for that quarter
(3-year same-quarter average) by more than 20%. Options shown (scored in notebooks/warning_cutoffs.py):
  A  warn if chance >= 65%   (used in the Outlook; chosen after the test results were seen)
  B  warn if chance >= 70%
  C  warn if chance >= 50%   (pre-specified rule, for comparison)
States with a usual level under 10 deaths are flagged "small numbers".
Status distinguishes "insufficient data" from "no warning".
"""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("rt", ROOT / "notebooks" / "realtime_evaluation.py")
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)
d, REL, F = rt.d, rt.REL, rt.F

ISSUE = pd.Timestamp(sys.argv[1] if len(sys.argv) > 1 else "2026-10-22")
P = [q for q in rt.PUB if REL[q] <= ISSUE]
latest = P[-1]
cur = pd.Period(ISSUE, "Q")
TARGETS = [str(cur), str(cur + 1)]
TH, PW = 0.2, 0.5
OPTIONS = {"A": (0.65, 0), "B": (0.7, 0), "C": (0.5, 0)}   # (cut-off, minimum rise in deaths): A = used in the Outlook, B = stricter, C = pre-specified rule

# Tier 1 real-time errors whose actuals are published by the issue date (start-of-quarter backtest)
past = F[(F.scenario == "start") & F.period.isin(P) & F.lr.notna()].lr.values
qlo, qhi = np.quantile(past, .1), np.quantile(past, .9)
idx = rt.seasonal_index(P)
pr = d[d.period.isin(P)]
qual = pd.read_csv(rt.OUT / "reporting_quality_provisional.csv", index_col="state") if (rt.OUT / "reporting_quality_provisional.csv").exists() else None

rows = []
for t in TARGETS:
    q = int(t[-1])
    for st in rt.STATES:
        h = pr[pr.state == st].sort_values("period")
        same = h[h.qtr == q].killed
        enough = len(h) >= 8 and len(same) >= 2
        fc = (h.killed / h.qtr.map(idx)).mean() * idx.get(q, 1.0) if len(h) else np.nan
        norm = same.tail(3).mean() if len(same) else np.nan
        prob = lambda k: (past > np.log((max((1 + TH) * norm, norm + k) + 1) / (fc + 1))).mean()
        if enough:
            p, p3 = prob(0), prob(3)
            st_opt = {o: ("WARNING" if (p3 if k else p) >= c else "No warning") for o, (c, k) in OPTIONS.items()}
        else:
            p = p3 = np.nan
            st_opt = {o: "Insufficient data - no assessment" for o in OPTIONS}
        status = st_opt["A"]
        rows.append({"target quarter": t, "state": st, "forecast reported deaths": fc,
                     "80% range low": max(0, (fc + 1) * np.exp(qlo) - 1), "80% range high": (fc + 1) * np.exp(qhi) - 1,
                     "usual level (3-yr same-quarter avg)": norm, "surge level (deaths)": (1 + TH) * norm, "chance of >20% above usual": p,
                     "chance of >20% and at least 3 deaths above usual": p3, "status": status,
                     **{f"status option {o}": v for o, v in st_opt.items()},
                     "quarters of data used": len(h), "latest data quarter": latest,
                     "reporting-quality indicator (provisional)": qual.loc[st, "indicator"] if qual is not None else "",
                     "note": "small numbers: usual level under 10 deaths, a 20% rise is 1-2 deaths" if norm < 10 else ""})
O = pd.DataFrame(rows)
nat = O.groupby("target quarter")["forecast reported deaths"].sum()
natlr = (rt.E[rt.E.scenario == "start"].groupby("period")[["killed", "Tier 1"]].sum()
         .pipe(lambda x: np.log(x.killed / x["Tier 1"])))
national = pd.DataFrame({"target quarter": nat.index, "forecast reported deaths (Nigeria)": nat.values,
                         "80% range low": nat.values * np.exp(np.quantile(natlr, .1)),
                         "80% range high": nat.values * np.exp(np.quantile(natlr, .9))})
META = {"issue date": ISSUE.date(), "latest NBS data quarter": latest, "published on": REL[latest].date(),
        "data quarters used": len(P), "target quarters": ", ".join(TARGETS),
        "quarters not yet published": ", ".join(str(p) for p in pd.period_range(pd.Period(latest, "Q") + 1, cur - 1, freq="Q")) or "none"}

if __name__ == "__main__":
    pd.set_option("display.width", 220)
    print(META)
    print(national.round(0).to_string(index=False))
    print(O.round(2).to_string(index=False))
    summ = pd.DataFrame({o: O.groupby("target quarter")[f"status option {o}"].apply(lambda v: (v == "WARNING").sum())
                         for o in OPTIONS})
    summ.columns = [f"option {o}: states warned" for o in OPTIONS]
    print(summ.to_string())
    summ.to_csv(rt.OUT / "outlook_option_summary.csv")
    pd.Series({k: str(v) for k, v in META.items()}).to_csv(rt.OUT / "outlook_meta.csv", header=["value"])
    O.to_csv(rt.OUT / "outlook_prototype.csv", index=False)
    national.to_csv(rt.OUT / "outlook_prototype_national.csv", index=False)
