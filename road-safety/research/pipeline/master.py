"""Join every piece into the state x quarter master panel and write CSV + Excel."""
from __future__ import annotations

import pandas as pd
from openpyxl.styles import Font, PatternFill

from .nbs_road import STD18

CAUSE_NAMES = {"SPV": "Speed violation", "UPD": "Use of phone while driving", "TBT": "Tyre burst",
               "MDV": "Mechanically deficient vehicle", "BFL": "Brake failure", "OVL": "Overloading",
               "DOT": "Dangerous overtaking", "WOT": "Wrongful overtaking", "DGD": "Dangerous driving",
               "BRD": "Bad road", "RTV": "Route violation", "OBS": "Road obstruction violation",
               "SOS": "Sleeping on steering", "DAD": "Driving under alcohol/drug influence", "PWR": "Poor weather",
               "FTQ": "Fatigue", "SLV": "Sign light violation", "OTHERS": "Others",
               "LOC": "Loss of control (older 22-code FRSC list)",
               "WOV": "Older 22-code list only - 2017 legend lists 'Worn Out Tyre', likely this code",
               "DOV": "Older 22-code list only - meaning not given in NBS files",
               "ROV": "Older 22-code list only - 2017 legend lists 'Road Violation', likely this code"}


def _notes(periods, out):
    notes = {p: [] for p in periods}
    try:
        lg = pd.read_csv(out / "nbs_extraction_log.csv")
    except FileNotFoundError:
        return notes
    for _, r in lg.iterrows():
        p, f, t = r.get("period"), str(r.get("flag", "") or ""), r.get("table")
        if p not in notes or not f or f == "nan":
            continue
        if t == "crashes" and ("not match" in f or "PDF" in f):
            notes[p].append(f"crashes: {f}")
        if t == "causes" and ("not readable" in f or "PDF" in f):
            notes[p].append(f"causes: {f}")
    if (out / "nbs_crashes_state_annual_2019.csv").exists():
        for q in range(1, 5):
            if f"2019Q{q}" in notes:
                notes[f"2019Q{q}"].append("no quarterly state data: 2019 published as full-year only")
    return notes


def build(parts, out, log, first="2016Q1", last="2026Q4"):
    crash, cause, cov, cal, pop, acled, fuel = (parts.get(k) for k in
                                                ["crash", "cause", "cov", "cal", "pop", "acled", "fuel"])
    if crash is None:
        raise SystemExit("No crash data - cannot build the master panel.")
    states = sorted(crash.state.unique())
    periods = pd.period_range(first, last, freq="Q").astype(str)
    m = pd.MultiIndex.from_product([states, periods], names=["state", "period"]).to_frame(index=False)
    m["year"] = m.period.str[:4].astype(int)
    m["quarter"] = m.period.str[-1].astype(int)
    m = m.merge(crash, on=["state", "period"], how="left")
    for df in (cause, cov, acled, fuel):
        if df is not None:
            m = m.merge(df, on=["state", "period"], how="left")
    if cal is not None:
        m = m.merge(cal, on="period", how="left")
    if pop is not None:
        m = m.merge(pop, on=["state", "year"], how="left")
        m["killed_per_100k"] = m.killed / m.pop_nbs_anchored * 1e5
        if "pop_worldpop_r2025a" in m and m.pop_worldpop_r2025a.notna().any():
            m["killed_per_100k_worldpop"] = m.killed / m.pop_worldpop_r2025a * 1e5
        if "acled_conflict_fatalities" in m:
            m["acled_conflict_fatalities_per_100k"] = m.acled_conflict_fatalities / m.pop_nbs_anchored * 1e5
    m["has_crash_data"] = m.killed.notna()
    m["has_cause_data"] = m["cause_total"].notna() if "cause_total" in m else False

    notes = _notes(periods, out)
    if cause is not None:
        extra = [c[6:] for c in cause.columns if c.startswith("cause_") and c[6:] not in STD18
                 and c not in ("cause_total", "cause_source_file")]
        for p, g in cause.groupby("period"):
            if extra and g[[f"cause_{c}" for c in extra]].notna().any().any():
                notes.setdefault(p, []).append("causes use the older 22-code FRSC list")
    m["data_note"] = m.period.map(lambda p: "; ".join(notes.get(p, [])))
    m.to_csv(out / "master_panel.csv", index=False)

    lo = crash.period.min()[:4] + "Q1"
    status = m.groupby("period").agg(crash=("has_crash_data", "any"), causes=("has_cause_data", "any"),
                                     killed=("killed", "sum"), note=("data_note", "first")).reset_index()
    status.loc[~status.crash, "killed"] = None
    status = status[(status.period >= lo) & (status.period <= crash.period.max())]
    status.to_csv(out / "data_status_by_quarter.csv", index=False)
    log(f"  master panel: {m.shape[0]} rows x {m.shape[1]} columns; crash data in {int(status.crash.sum())} "
        f"of {len(status)} quarters ({lo}-{crash.period.max()})")
    miss = status.loc[~status.crash, "period"].tolist()
    if miss:
        log(f"  quarters with no crash data: {', '.join(miss)}")
    write_xlsx(m, status, out)
    return m


def write_xlsx(m, status, out):
    dic = [("state", "State (NBS spelling; FCT = Abuja)"), ("period", "Quarter, e.g. 2024Q3"),
           ("crashes_fatal / _serious / _minor / _total", "Road traffic crashes by severity (NBS/FRSC)"),
           ("injured", "Persons injured"), ("killed", "Persons killed - PRIMARY OUTCOME"),
           ("casualties_total", "Injured + killed"), ("people_involved", "Persons involved"),
           ("crash_source_file", "NBS release the crash figures came from")]
    dic += [(f"cause_{k}", f"Crashes attributed to: {v}") for k, v in CAUSE_NAMES.items() if f"cause_{k}" in m]
    dic += [("cause_total", "Sum of cause columns"), ("cause_source_file", "NBS release the cause table came from"),
            ("rain_mm / rain_days_gt1mm / heavy_rain_days_gt20mm / max_daily_rain_mm", "CHIRPS rainfall, state average"),
            ("ntl_mean / ntl_sum / cloudfree_obs_mean", "VIIRS night-time lights (quarter average) + quality"),
            ("era5_rain_mm / temp_mean_c", "ERA5-Land rainfall (cross-check) and mean temperature (C)"),
            ("acled_*", "ACLED: conflict events & deaths (battles, violence against civilians, explosions), "
                        "abductions, protests/riots, all events"),
            ("pms_price", "Average petrol pump price (naira/litre) over the months available in the quarter"),
            ("pms_months", "Number of months behind pms_price (1-3)"),
            ("calendar columns", "Holidays, long weekends, Eid/Easter/Christmas, ember months, elections, "
                                 "fuel subsidy removal (29 May 2023), COVID lockdown quarter"),
            ("pop_nbs_anchored", "Population - primary denominator (NBS, bridged/projected with WorldPop growth)"),
            ("pop_source", "How that year's population was obtained"),
            ("pop_worldpop_r2025a", "WorldPop R2025A population (sensitivity check)"),
            ("killed_per_100k", "killed / pop_nbs_anchored x 100,000"),
            ("killed_per_100k_worldpop", "Same with WorldPop denominator"),
            ("has_crash_data / has_cause_data", "True where NBS data exist"),
            ("data_note", "Quality notes for that quarter")]
    dic = [d for d in dic]
    with pd.ExcelWriter(out / "master_panel.xlsx", engine="openpyxl") as w:
        status.to_excel(w, sheet_name="Coverage", index=False)
        m.to_excel(w, sheet_name="Panel", index=False)
        pd.DataFrame(dic, columns=["Column", "Meaning"]).to_excel(w, sheet_name="Dictionary", index=False)
        try:
            pd.read_csv(out / "nbs_extraction_log.csv").to_excel(w, sheet_name="Extraction checks", index=False)
        except FileNotFoundError:
            pass
        for ws in w.book.worksheets:
            for c in ws[1]:
                c.font = Font(name="Arial", bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="1F3864")
            ws.freeze_panes = "C2" if ws.title == "Panel" else "A2"
        cov = w.book["Coverage"]
        cov.column_dimensions["E"].width = 80
        red = PatternFill("solid", fgColor="F8CBAD")
        for r in range(2, cov.max_row + 1):
            if cov.cell(r, 2).value in (False, "False", 0):
                for c in range(1, 6):
                    cov.cell(r, c).fill = red
        d = w.book["Dictionary"]
        d.column_dimensions["A"].width = 60
        d.column_dimensions["B"].width = 100
