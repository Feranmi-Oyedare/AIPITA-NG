"""Stage 1 - ingest: load the state x quarter panel and the NBS release dates,
keep only what the models need, and save them with a manifest."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from roadsafety.config import load_config
from roadsafety.release_dates import nbs_release_table

PANEL_COLUMNS = ["state", "period", "year", "quarter", "killed", "has_crash_data", "pop_nbs_anchored"]

def load_panel(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, usecols=PANEL_COLUMNS)
    df["qtr"] = df["period"].str[-1].astype(int)
    return df.sort_values(["state", "period"]).reset_index(drop=True)

def load_release_dates() -> pd.DataFrame:
    """Date each NBS data quarter became public (quarterly rows only)."""
    rel = nbs_release_table()
    quarterly = rel["data_quarter"].str.match(r"^\d{4}Q\d$")
    return rel.loc[quarterly, ["data_quarter", "release_date", "confidence"]].reset_index(drop=True)

def file_hash(path: Path) -> str:
    """Short fingerprint of a file: changes if even one value changes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]

def run(cfg: dict | None = None) -> dict:
    cfg = cfg or load_config()
    src, out = cfg["paths"]["panel"], cfg["paths"]["processed"]
    out.mkdir(parents=True, exist_ok=True)

    panel = load_panel(src)
    rel = load_release_dates()
    panel.to_csv(out / "panel.csv", index=False)
    rel.to_csv(out / "release_dates.csv", index=False)

    manifest = {
        "ingested_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_file": str(src.relative_to(cfg["paths"]["processed"].parents[1])),
        "source_sha256": file_hash(src),
        "rows": len(panel),
        "states": panel["state"].nunique(),
        "published_quarters": int(panel.loc[panel["has_crash_data"], "period"].nunique()),
        "release_dates": len(rel),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))