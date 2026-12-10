"""Stage 2 - validate: check the ingested data before any model sees it.
Errors stop the pipeline; warnings are recorded but do not."""
import json
import sys
from dataclasses import dataclass, field

import pandas as pd

from roadsafety.config import load_config

STATES = ["Abia", "Adamawa", "Akwa Ibom", "Anambra", "Bauchi", "Bayelsa", "Benue", "Borno",
          "Cross River", "Delta", "Ebonyi", "Edo", "Ekiti", "Enugu", "FCT", "Gombe", "Imo",
          "Jigawa", "Kaduna", "Kano", "Katsina", "Kebbi", "Kogi", "Kwara", "Lagos", "Nasarawa",
          "Niger", "Ogun", "Ondo", "Osun", "Oyo", "Plateau", "Rivers", "Sokoto", "Taraba",
          "Yobe", "Zamfara"]
REQUIRED = ["state", "period", "qtr", "killed", "has_crash_data"]


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def check_panel(panel: pd.DataFrame, rel: pd.DataFrame) -> Report:
    r = Report()

    missing = [c for c in REQUIRED if c not in panel.columns]
    if missing:
        r.errors.append(f"missing columns: {missing}")
        return r                                   # nothing else can be checked

    if panel.duplicated(["state", "period"]).any():
        r.errors.append("duplicate (state, period) rows")

    unknown = sorted(set(panel["state"]) - set(STATES))
    absent = sorted(set(STATES) - set(panel["state"]))
    if unknown:
        r.errors.append(f"unknown state names: {unknown}")
    if absent:
        r.errors.append(f"states missing from panel: {absent}")

    if not panel["period"].str.fullmatch(r"\d{4}Q[1-4]").all():
        r.errors.append("badly formatted periods (expected e.g. 2024Q3)")

    pub = panel[panel["has_crash_data"]]
    if pub["killed"].isna().any():
        r.errors.append("missing deaths in a published quarter")
    if (pub["killed"] < 0).any():
        r.errors.append("negative deaths")
    if (pub["killed"] % 1 != 0).any():
        r.errors.append("non-whole death counts")

    per_q = pub.groupby("period")["state"].nunique()
    short = per_q[per_q != len(STATES)]
    if len(short):
        r.errors.append(f"published quarters without all 37 states: {list(short.index)}")

    no_date = sorted(set(pub["period"]) - set(rel["data_quarter"]))
    if no_date:
        r.errors.append(f"published quarters with no release date: {no_date}")

    q_end = pd.PeriodIndex(rel["data_quarter"], freq="Q").end_time
    if (pd.to_datetime(rel["release_date"]).values <= q_end.values).any():
        r.errors.append("a release date falls before its quarter ended")

    # ---- warnings: usable, but worth a look
    weak = rel[rel["confidence"].isin(["none", "low"])]
    if len(weak):
        r.warnings.append(f"{len(weak)} release dates have low or no confidence: {list(weak['data_quarter'])}")

    med = pub.groupby("state")["killed"].transform("median")
    spikes = pub[(pub["killed"] > 3 * med) & (pub["killed"] > med + 20)]
    for row in spikes.itertuples():
        r.warnings.append(f"{row.state} {row.period}: {row.killed:.0f} deaths, over 3x the state median")

    return r


def run(cfg: dict | None = None) -> Report:
    cfg = cfg or load_config()
    out = cfg["paths"]["processed"]
    panel = pd.read_csv(out / "panel.csv")
    rel = pd.read_csv(out / "release_dates.csv")
    report = check_panel(panel, rel)
    (out / "validation_report.json").write_text(json.dumps(
        {"ok": report.ok, "errors": report.errors, "warnings": report.warnings}, indent=2))
    return report


if __name__ == "__main__":
    rep = run()
    for e in rep.errors:
        print("ERROR:  ", e)
    for w in rep.warnings:
        print("warning:", w)
    print("validation passed" if rep.ok else "validation FAILED")
    sys.exit(0 if rep.ok else 1)