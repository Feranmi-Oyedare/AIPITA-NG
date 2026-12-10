"""Stage - forecast: the Outlook. Reported deaths for the current and next quarter in every state,
with an 80% range and a surge warning, from the saved model."""
import json
import pickle

import numpy as np
import pandas as pd

from roadsafety.config import load_config
from roadsafety.metrics import surge_probability


def run(cfg: dict | None = None):
    cfg = cfg or load_config()
    art, wc = cfg["paths"]["artifacts"], cfg["warnings"]
    with open(art / "model.pkl", "rb") as f:
        saved = pickle.load(f)
    model, meta = saved["model"], saved["meta"]

    # past real-time errors of this model, but only for quarters public on the issue date
    F = pd.read_csv(art / "backtest_forecasts.csv")
    F = F[(F["scenario"] == "start") & F["period"].isin(meta["quarters"])]
    past = np.log((F["killed"] + 1) / (F["Tier 1"] + 1)).dropna().to_numpy()
    lo, hi = np.quantile(past, [0.1, 0.9])

    cur = pd.Period(meta["issue_date"], freq="Q")
    states = sorted(model.by_state)
    rows = []
    for t in [str(cur), str(cur + 1)]:
        fc = model.predict(states, t)
        for st in states:
            same = model._same_quarter(st, t)
            norm = same.tail(3).mean() if len(same) else np.nan
            enough = len(model.by_state[st]) >= 8 and len(same) >= 2
            p = surge_probability(past, fc[st], norm, wc["surge_threshold"], wc["min_past_errors"]) if enough else np.nan
            rows.append({
                "target_quarter": t, "state": st, "forecast": fc[st],
                "range_low": max(0.0, (fc[st] + 1) * np.exp(lo) - 1), "range_high": (fc[st] + 1) * np.exp(hi) - 1,
                "usual_level": norm, "surge_probability": p,
                "status": ("Insufficient data" if not enough
                           else "WARNING" if p >= wc["outlook_cutoff"] else "No warning"),
                "small_numbers": bool(norm < 10),
            })
    outlook = pd.DataFrame(rows)

    # national total: range from the backtest's national errors
    E = pd.read_csv(art / "backtest_test_set.csv")
    nat = E[E["scenario"] == "start"].groupby("period")[["killed", "Tier 1"]].sum()
    nat_err = np.log(nat["killed"] / nat["Tier 1"])
    total = outlook.groupby("target_quarter")["forecast"].sum()
    national = pd.DataFrame({"target_quarter": total.index, "forecast": total.values,
                             "range_low": total.values * np.exp(np.quantile(nat_err, 0.1)),
                             "range_high": total.values * np.exp(np.quantile(nat_err, 0.9))})

    outlook.to_csv(art / "outlook.csv", index=False)
    national.to_csv(art / "outlook_national.csv", index=False)
    (art / "outlook_meta.json").write_text(json.dumps({k: v for k, v in meta.items() if k != "quarters"}, indent=2))
    return outlook, national