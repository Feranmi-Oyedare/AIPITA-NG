"""NBS petrol (PMS) Price Watch -> state x month and state x quarter.

Handles long monthly series sheets, 3-month tables, zone-grouped tables ('Average of Aug-21'),
and the PDF appendix table. When a state-month appears in several files the NEWEST publication wins;
disagreements >1% between files are written to fuel_pms_source_conflicts.csv.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import pandas as pd

from .common import pdf_text, try_state

MON = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct",
                                   "nov", "dec"], 1)}
END_OF_TABLE = ("AVERAGE", "STATES WITH", "YEAR ON YEAR", "TOTAL")


def to_month(v):
    if isinstance(v, (datetime, pd.Timestamp)):
        return f"{v.year}-{v.month:02d}"
    s = str(v).strip()
    m = re.fullmatch(r"(20\d\d)-(\d\d)(-\d\d)?( 00:00:00)?", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    m = re.search(r"\b([A-Za-z]{3})[a-z]*[-\s]?(\d{2}|\d{4})\b", s)
    if m and m.group(1).lower() in MON and ("average" in s.lower() or len(s) <= 9):
        y = int(m.group(2))
        y = y + 2000 if y < 100 else y
        return f"{y}-{MON[m.group(1).lower()]:02d}"
    return None


def pub_date(path: Path):
    s = path.stem.upper().replace("_", " ").replace("-", " ")
    y = re.search(r"20\d\d", s)
    y = y.group() if y else "2000"
    for k, i in MON.items():
        if re.search(rf"\b{k.upper()}", s):
            return f"{y}-{i:02d}"
    return f"{y}-12"


def from_excel(path):
    rows = []
    for sh, d in pd.read_excel(path, sheet_name=None, header=None).items():
        for r in range(min(20, len(d))):
            months = {c: to_month(d.iat[r, c]) for c in range(d.shape[1])}
            months = {c: m for c, m in months.items() if m}
            if len(months) < 2:
                continue
            cols = sorted(months)
            groups, g = [], [cols[0]]
            for c in cols[1:]:
                if c == g[-1] + 1:
                    g.append(c)
                else:
                    groups.append(g)
                    g = [c]
            groups.append(g)
            for g in groups:
                nc = g[0] - 1
                if nc < 0:
                    continue
                for rr in range(r + 1, len(d)):
                    if str(d.iat[rr, nc]).strip().upper().startswith(END_OF_TABLE):
                        break
                    st = try_state(str(d.iat[rr, nc]).strip())
                    if not st:
                        continue
                    for c in g:
                        v = pd.to_numeric(d.iat[rr, c], errors="coerce")
                        if pd.notna(v) and v > 0:
                            rows.append({"state": st, "month": months[c], "price": float(v), "file": path.name})
    return rows


def from_pdf(path):
    rows, hdr = [], None
    for line in pdf_text(path).splitlines():
        ms = re.findall(r"Average\s+([A-Za-z]{3}-\d{2})", line)
        if len(ms) >= 2:
            hdr = [to_month("Average " + m) for m in ms]
            continue
        if hdr:
            m = re.match(r"^\s*([A-Za-z][A-Za-z ]+?)\s+(\d.*)$", line)
            st = try_state(m.group(1)) if m else None
            if st:
                nums = re.findall(r"-?\d+(?:\.\d+)?", m.group(2))[:len(hdr)]
                rows += [{"state": st, "month": mo, "price": float(v), "file": path.name} for mo, v in zip(hdr, nums)]
    return rows


def build(files, out, log):
    files = [Path(f) for f in files]
    if not files:
        log.warn("no petrol price files found")
        return None
    xl_dates = {pub_date(f) for f in files if f.suffix.lower() in (".xlsx", ".xls")}
    rows = []
    for f in files:
        if f.suffix.lower() == ".pdf" and pub_date(f) in xl_dates:
            continue                                  # Excel version of the same month exists
        got = from_excel(f) if f.suffix.lower() in (".xlsx", ".xls") else from_pdf(f)
        for r in got:
            r["published"] = pub_date(f)
        rows += got
        if got:
            log(f"  {f.name}: {len(got)} values, {min(r['month'] for r in got)} to {max(r['month'] for r in got)}")
    if not rows:
        log.warn("petrol files found but no prices could be read")
        return None
    a = pd.DataFrame(rows).drop_duplicates(["state", "month", "file", "price"])
    spread = a.groupby(["state", "month"]).price.agg(["min", "max", "count"])
    conf = spread[(spread["count"] > 1) & ((spread["max"] - spread["min"]) / spread["min"] > 0.01)].reset_index()
    conf.to_csv(out / "fuel_pms_source_conflicts.csv", index=False)
    log(f"  petrol: state-months in >1 file: {(spread['count'] > 1).sum()}, disagreeing by >1%: {len(conf)}")

    m = a.sort_values(["published", "file"]).groupby(["state", "month"]).tail(1)
    m = m[["state", "month", "price", "file"]].sort_values(["state", "month"])
    m.to_csv(out / "fuel_pms_state_month.csv", index=False)
    m["period"] = pd.PeriodIndex(m.month, freq="M").asfreq("Q").astype(str)
    q = m.groupby(["state", "period"]).agg(pms_price=("price", "mean"), pms_months=("price", "size")).reset_index()
    q.to_csv(out / "fuel_pms_state_quarter.csv", index=False)
    log(f"  petrol quarterly: {len(q)} rows, {q.period.min()}-{q.period.max()}")
    return q
