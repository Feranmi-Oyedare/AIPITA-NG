"""Replay history: for each target quarter and scenario, fit every model on the data public
at the issue date, forecast the target, and keep the actual value for scoring."""
import numpy as np
import pandas as pd

from roadsafety.availability import available
from roadsafety.models import Persistence, SeasonalAverage, SeasonalNaive, Tier1, Tier2


def default_models():
    return [SeasonalNaive(), SeasonalAverage(), Persistence(), Tier1(window=None), Tier1(window=8), Tier2()]


def release_lookup(release: pd.DataFrame) -> dict:
    return dict(zip(release["data_quarter"], pd.to_datetime(release["release_date"])))


def run_backtest(panel, release, models, scenarios=("ideal", "start", "end"), first_target="2018Q4"):
    d = panel[panel["has_crash_data"]]
    published = sorted(d["period"].unique())
    rel = release_lookup(release)
    frames = []
    for scenario in scenarios:
        for target in [q for q in published if q >= first_target]:
            used = available(target, scenario, published, rel)
            if not used:
                continue
            history = d[d["period"].isin(used)]
            actual = d[d["period"] == target].set_index("state")["killed"]
            states = sorted(set(actual.index) & set(history["state"]))
            out = pd.DataFrame({"scenario": scenario, "state": states, "period": target,
                                "killed": actual[states].to_numpy(), "latest_published": used[-1]})
            for m in models:
                if len(used) < m.min_quarters:
                    out[m.name] = np.nan
                else:
                    out[m.name] = m.fit(history).predict(states, target).to_numpy()
            frames.append(out)
    return pd.concat(frames, ignore_index=True)