"""Stage - train: fit the production model on all data public on the issue date and save it."""
import json
import pickle
from datetime import datetime, timezone

import pandas as pd

from roadsafety.availability import public_on
from roadsafety.backtest import release_lookup
from roadsafety.config import load_config
from roadsafety.models import Tier1


def run(issue_date: str | None = None, cfg: dict | None = None) -> dict:
    cfg = cfg or load_config()
    proc, art = cfg["paths"]["processed"], cfg["paths"]["artifacts"]
    art.mkdir(parents=True, exist_ok=True)
    issue = pd.Timestamp(issue_date) if issue_date else pd.Timestamp.today().normalize()

    panel = pd.read_csv(proc / "panel.csv")
    release = pd.read_csv(proc / "release_dates.csv")
    d = panel[panel["has_crash_data"]]
    used = public_on(issue, sorted(d["period"].unique()), release_lookup(release))
    if not used:
        raise SystemExit(f"No NBS data was public on {issue.date()}")

    model = Tier1(window=None).fit(d[d["period"].isin(used)])
    meta = {
        "model": model.name,
        "issue_date": str(issue.date()),
        "latest_data_quarter": used[-1],
        "quarters": used,
        "data_sha256": json.loads((proc / "manifest.json").read_text())["source_sha256"],
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    with open(art / "model.pkl", "wb") as f:
        pickle.dump({"model": model, "meta": meta}, f)
    (art / "model_meta.json").write_text(json.dumps(meta, indent=2))
    return meta