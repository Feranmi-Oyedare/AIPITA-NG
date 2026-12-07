"""Early-warning evaluation under real publication dates.
Run from the repository root:  python notebooks/realtime_warnings.py   (re-runs realtime_evaluation.py first)

Warning definition (fixed before looking at results, same as the proposal):
  usual level ("norm")  = average of the last 3 PUBLISHED values for the same quarter of the year, at the issue date
  surge                 = actual reported deaths more than 20% above that norm
  warning               = the model's probability of a surge is at least 50%
Tier 1 probability: share of its earlier, already-published log errors that would have produced a surge.
Tier 2/3 probability: from the negative binomial forecast distribution.
Persistence rule: warn if the latest published quarter was itself a surge (judged against the norm before it).
"""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("rt", ROOT / "notebooks" / "realtime_evaluation.py")
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)
F, E, AV, d = rt.F, rt.E, rt.AV, rt.d
TH = 0.2


def norm_before(st, q, P):
    """3-year same-quarter average for quarter q, from quarters in P that precede q."""
    h = d[(d.state == st) & d.period.isin(P) & (d.period < q) & (d.qtr == int(q[-1]))].sort_values("period").killed
    return h.tail(3).mean() if len(h) else np.nan


W = E[["scenario", "state", "period", "killed", "Seasonal average (3 yrs)", "Tier 1", "Tier 2", "Tier 3", "alpha"]].rename(
    columns={"Seasonal average (3 yrs)": "norm"}).copy()
W["surge"] = W.killed > (1 + TH) * W.norm

# Tier 1 probability from published past log-errors
p1 = []
for sc, t, norm, f1 in zip(W.scenario, W.period, W.norm, W["Tier 1"]):
    P = set(AV[(t, sc)])
    past = F[(F.scenario == sc) & F.period.isin(P) & F.lr.notna()].lr.values
    thr = np.log(((1 + TH) * norm + 1) / (f1 + 1))
    p1.append((past > thr).mean() if len(past) >= 74 else np.nan)
W["p_tier1"] = p1
n = 1 / W.alpha
for mcol in ["Tier 2", "Tier 3"]:
    W[f"p_{mcol.lower().replace(' ', '')}"] = stats.nbinom.sf(np.floor((1 + TH) * W.norm), n, n / (n + W[mcol]))

# persistence rule
pers = []
for sc, st, t in zip(W.scenario, W.state, W.period):
    P = AV[(t, sc)]
    last = d[(d.state == st) & d.period.isin(P)].sort_values("period").iloc[-1]
    nb = norm_before(st, last.period, P)
    pers.append(bool(last.killed > (1 + TH) * nb) if pd.notna(nb) else False)
W["warn_persistence"] = pers


def scores(warn, surge):
    warn, surge = warn.astype(bool), surge.astype(bool)
    return pd.Series({"surges (actual)": int(surge.sum()), "warnings issued": int(warn.sum()),
                      "correct warnings": int((warn & surge).sum()), "false alarms": int((warn & ~surge).sum()),
                      "missed surges": int((~warn & surge).sum()),
                      "false-alarm rate (share of warnings)": (warn & ~surge).sum() / max(warn.sum(), 1),
                      "missed-surge rate (share of surges)": (~warn & surge).sum() / max(surge.sum(), 1)})


res = {}
for s in rt.SCEN:
    g = W[W.scenario == s]
    res[(s, "Persistence rule")] = scores(g.warn_persistence, g.surge)
    for mcol, pc in [("Tier 1", "p_tier1"), ("Tier 2", "p_tier2"), ("Tier 3", "p_tier3")]:
        for th in (0.5, 0.3):
            res[(s, f"{mcol}, warn if probability >= {th:.0%}")] = scores(g[pc] >= th, g.surge)
warn_tab = pd.DataFrame(res).T
warn_tab.index.names = ["scenario", "rule"]

if __name__ == "__main__":
    pd.set_option("display.width", 220)
    print(warn_tab.round(3).to_string())
    W.to_csv(rt.OUT / "realtime_warnings_detail.csv", index=False)
    warn_tab.to_csv(rt.OUT / "realtime_warnings.csv")
    print("saved realtime_warnings.csv, realtime_warnings_detail.csv")
