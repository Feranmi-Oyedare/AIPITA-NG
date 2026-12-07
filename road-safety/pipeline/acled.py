"""ACLED -> state x quarter security features.

Accepts either ACLED export type:
  * weekly aggregates by state (columns: week, admin1, event_type, sub_event_type, events, fatalities)
  * event-level data (columns: event_date, admin1, event_type, sub_event_type, fatalities) - each row = 1 event
A week is assigned to the quarter containing its midpoint. States with no rows get 0.
The final quarter is dropped if the data do not reach its end.
"""
from __future__ import annotations

import pandas as pd

from .common import try_state

VIOLENT = ["Battles", "Violence against civilians", "Explosions/Remote violence"]


def build(files, out, log):
    if not files:
        log.warn("no ACLED file found - security features will be empty")
        return None
    a = pd.concat([pd.read_csv(f, low_memory=False) for f in files], ignore_index=True).drop_duplicates()
    if "country" in a:
        a = a[a.country == "Nigeria"]
    if "week" in a:
        date = pd.to_datetime(a["week"]) + pd.Timedelta(days=3)
        last = pd.to_datetime(a["week"]).max() + pd.Timedelta(days=6)
    else:
        date = pd.to_datetime(a["event_date"], dayfirst=False, errors="coerce")
        last = date.max()
        a["events"] = 1
    a = a.assign(state=a.admin1.map(try_state), period=date.dt.to_period("Q").astype(str))
    bad = a[a.state.isna()].admin1.dropna().unique()
    if len(bad):
        log(f"  ACLED rows outside the 37 states ignored: {', '.join(map(str, bad))}")
    a = a[a.state.notna()]
    v = a.event_type.isin(VIOLENT)
    a["conflict_events"] = a.events.where(v, 0)
    a["conflict_fatalities"] = a.fatalities.where(v, 0)
    a["abductions"] = a.events.where(a.sub_event_type == "Abduction/forced disappearance", 0)
    a["protest_riot_events"] = a.events.where(a.event_type.isin(["Protests", "Riots"]), 0)
    a["all_events"] = a.events
    cols = ["conflict_events", "conflict_fatalities", "abductions", "protest_riot_events", "all_events"]
    q = a.groupby(["state", "period"])[cols].sum()

    periods = pd.period_range(pd.Period(date.min(), "Q"), pd.Period(last, "Q"), freq="Q")
    if last < periods[-1].end_time - pd.Timedelta(days=3):
        periods = periods[:-1]
    idx = pd.MultiIndex.from_product([sorted(a.state.unique()), periods.astype(str)], names=["state", "period"])
    q = q.reindex(idx, fill_value=0).reset_index().rename(columns={c: f"acled_{c}" for c in cols})
    q.to_csv(out / "acled_state_quarter.csv", index=False)
    log(f"  ACLED: {len(q)} rows, {q.state.nunique()} states, {q.period.min()}-{q.period.max()} "
        f"(data to {last.date()})")
    return q
