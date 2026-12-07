"""Warning cut-offs (real-time, start-of-quarter scenario).
Run from the repository root:  python notebooks/warning_cutoffs.py   (re-runs realtime_warnings.py first)
Two choices are scored:
  1. probability cut-off: warn when the chance of a surge is at least c. The cut-offs 30%, 40% and 50%
     were pre-specified; 65% and 70% were examined after those results were seen (reported as
     exploratory in the paper). The Outlook uses 65%.
  2. small-state rule: a surge must ALSO be a rise of at least K deaths above the usual level
     (K = 0 is the main rule; with K = 5, a state that usually reports 6 deaths needs 11 or more,
     not 8). The same K is used for the surge definition and the warning probability.
Usual level = average of the last 3 published same-quarter values.
Persistence: warn if the latest published quarter was itself a surge under the same rule.
"""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("rw", ROOT / "notebooks" / "realtime_warnings.py")
rw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rw)
rt, d, F, AV = rw.rt, rw.d, rw.F, rw.AV
TH = rw.TH
SC = "start"
CUTS = [0.3, 0.4, 0.5, 0.65, 0.7]
MINRISE = [0, 3, 5]


def level(norm, k):
    """Deaths above which a quarter counts as a surge."""
    return np.maximum((1 + TH) * norm, norm + k)


W = rw.W[rw.W.scenario == SC].copy()
n = 1 / W.alpha
past_by_t = {t: F[(F.scenario == SC) & F.period.isin(set(AV[(t, SC)])) & F.lr.notna()].lr.values for t in W.period.unique()}

rows, detail = [], {}
for k in MINRISE:
    lev = level(W.norm, k)
    surge = W.killed > lev
    p = {"Tier 1": np.array([(past_by_t[t] > np.log((L + 1) / (f + 1))).mean() if len(past_by_t[t]) >= 74 else np.nan
                             for t, L, f in zip(W.period, lev, W["Tier 1"])])}
    for mcol in ["Tier 2", "Tier 3"]:
        p[mcol] = np.asarray(stats.nbinom.sf(np.floor(lev), n, n / (n + W[mcol])))
    pers = []
    for st, t in zip(W.state, W.period):
        P = AV[(t, SC)]
        last = d[(d.state == st) & d.period.isin(P)].sort_values("period").iloc[-1]
        nb = rw.norm_before(st, last.period, P)
        pers.append(bool(last.killed > level(nb, k)) if pd.notna(nb) else False)
    detail[k] = pd.DataFrame({"state": W.state.values, "period": W.period.values, "killed": W.killed.values,
                              "norm": W.norm.values, "surge level": lev.values, "surge": surge.values,
                              **{f"p {m}": v for m, v in p.items()}})

    def add(method, cut, warn):
        warn = np.asarray(warn, bool)
        s = surge.values
        hit, fa, miss = int((warn & s).sum()), int((warn & ~s).sum()), int((~warn & s).sum())
        rows.append({"minimum rise (deaths)": k, "method": method, "cut-off": cut, "surges": int(s.sum()),
                     "warnings": int(warn.sum()), "correct": hit, "false alarms": fa, "missed": miss,
                     "share of surges caught": hit / max(s.sum(), 1),
                     "share of warnings correct": hit / max(warn.sum(), 1),
                     "warnings in small states (usual < 10)": int((warn & (W.norm.values < 10)).sum())})
    add("Persistence", "-", pers)
    for mcol in ["Tier 1", "Tier 2", "Tier 3"]:
        for c in CUTS:
            add(mcol, f"{c:.0%}", p[mcol] >= c)

T = pd.DataFrame(rows)

if __name__ == "__main__":
    pd.set_option("display.width", 220)
    print(T.round(2).to_string(index=False))
    T.to_csv(rt.OUT / "warning_cutoff_options.csv", index=False)
    pd.concat(detail, names=["minimum rise"]).to_csv(rt.OUT / "warning_cutoff_detail.csv")
    print("saved warning_cutoff_options.csv, warning_cutoff_detail.csv")
