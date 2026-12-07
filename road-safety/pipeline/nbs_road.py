"""NBS / FRSC Road Transport Data -> state x quarter crashes and causative factors.

Three kinds of file are handled automatically:
  * 'cumulative' Excel (Q3 2024 onward): one sheet, one block of columns per quarter back to Q4 2020.
    Its vintage (latest quarter) is read from the sheet itself.
  * single-quarter Excel (2017-2020): separate sheets for crashes and causes; quarter from file name.
  * PDF-only releases (e.g. Q4 2017, Q2 2018): Appendix summary tables; used only for quarters that
    no Excel file covers.
  * 2019 full-year Excel: state ANNUAL totals + national monthly + national 2013-2019 series.
Every table is checked: 37 states and state sum == the TOTAL row. Problems are flagged, never hidden.
"""
from __future__ import annotations

import re

import pandas as pd

from .common import fix_numbers, num, pdf_text, try_state

CRASH = ["crashes_fatal", "crashes_serious", "crashes_minor", "crashes_total",
         "injured", "killed", "casualties_total", "people_involved"]
CRASH_HDR = {"FATAL": "crashes_fatal", "SERIOUS": "crashes_serious", "MINOR": "crashes_minor",
             "TOTAL CASES": "crashes_total", "NUMBER INJURED": "injured", "NUMBER KILLED": "killed",
             "TOTAL CASUALTY": "casualties_total", "PEOPLE INVOLVED": "people_involved"}
STD18 = ["SPV", "UPD", "TBT", "MDV", "BFL", "OVL", "DOT", "WOT", "DGD", "BRD", "RTV", "OBS",
         "SOS", "DAD", "PWR", "FTQ", "SLV", "OTHERS"]
QRE = re.compile(r"Q\s*([1-4])\s*[-_ ]*\s*(20\d\d)", re.I)
QRE2 = re.compile(r"(20\d\d)\s*[-_ ]*\s*Q\s*([1-4])", re.I)


def quarter_of(text):
    s = str(text)
    m = QRE.search(s)
    if m:
        return f"{m.group(2)}Q{m.group(1)}"
    m = QRE2.search(s)
    return f"{m.group(1)}Q{m.group(2)}" if m else None


def period_from_name(name):
    q = quarter_of(name.replace("_", " "))
    if q:
        return q
    y = re.search(r"20\d\d", name)
    return f"{y.group()}FY" if y else None


# ------------------------------------------------------------------ cumulative Excel
def is_cumulative(path):
    try:
        d = pd.read_excel(path, header=None, nrows=3)
    except Exception:
        return False
    return sum(1 for v in d.iloc[0] if quarter_of(v)) >= 3


def _read_block(d, hdr_row, c):
    codes, cc = [], c + 1
    while cc < d.shape[1] and pd.notna(d.iat[hdr_row, cc]):
        h = str(d.iat[hdr_row, cc]).strip().upper()
        if h == "STATE":
            break
        codes.append((cc, h))
        cc += 1
    rows, total = [], None
    for r in range(hdr_row + 1, min(hdr_row + 45, d.shape[0])):
        name = d.iat[r, c]
        if pd.isna(name):
            continue
        name = str(name).strip()
        if name.upper() == "TOTAL":
            total = {h: num(d.iat[r, col]) for col, h in codes}
            break
        if name.lower().startswith("source"):
            break
        st = try_state(name)
        if st:
            rows.append((st, {h: num(d.iat[r, col]) for col, h in codes}))
    return codes, rows, total


def parse_cumulative(path):
    d = pd.read_excel(path, header=None)
    labels = [(c, quarter_of(d.iat[0, c])) for c in range(d.shape[1]) if quarter_of(d.iat[0, c])]
    vintage = max(q for _, q in labels)
    crash, cause, log = [], [], []
    hdr = next(r for r in range(6) if any(str(v).strip().upper() == "STATE" for v in d.iloc[r]))
    for c in [c for c in range(d.shape[1]) if str(d.iat[hdr, c]).strip().upper() == "STATE"]:
        q = max((lc for lc in labels if lc[0] <= c), key=lambda x: x[0])[1]
        codes, rows, total = _read_block(d, hdr, c)
        for st, vals in rows:
            crash.append({"state": st, "period": q, "source": f"cumulative {vintage}", "vintage": vintage,
                          **{CRASH_HDR[h]: v for h, v in vals.items() if h in CRASH_HDR}})
        s = sum(v.get("NUMBER KILLED", 0) for _, v in rows)
        ok = total is not None and len(rows) == 37 and abs(s - total.get("NUMBER KILLED", -1)) < 0.5
        log.append({"file": path.name, "vintage": vintage, "table": "crashes", "period": q, "n_states": len(rows),
                    "sum": s, "total_row": (total or {}).get("NUMBER KILLED"), "flag": "" if ok else "CHECK"})

    chdr = next((r for r in range(60, d.shape[0]) if any(str(v).strip().upper() == "STATE" for v in d.iloc[r])), None)
    if chdr is not None:
        ql = [(c, quarter_of(d.iat[chdr - 1, c])) for c in range(d.shape[1]) if quarter_of(d.iat[chdr - 1, c])]
        starts = [c for c in range(d.shape[1]) if str(d.iat[chdr, c]).strip().upper() == "STATE"]
        for c in starts:
            near = [lc for lc in ql if c <= lc[0] <= c + 3] or [lc for lc in ql if lc[0] <= c]
            q = min(near, key=lambda x: abs(x[0] - c))[1]
            codes, rows, total = _read_block(d, chdr, c)
            hs = [h for _, h in codes if h != "TOTAL"]
            nxt = min([s for s in starts if s > c] or [d.shape[1]])
            spans = [lq for lc, lq in ql if c + 3 < lc < nxt - 2 and lq != q]
            flag = []
            if len(hs) != len(set(hs)):
                flag.append("duplicated cause columns")
            if len(hs) < 18 or "TOTAL" not in [h for _, h in codes]:
                flag.append(f"incomplete ({len(hs)} codes, no TOTAL)")
            if spans:
                flag.append(f"block runs into {spans}")
            flag = "; ".join(flag)
            for st, vals in rows:
                for h, v in vals.items():
                    if h != "TOTAL":
                        cause.append({"state": st, "period": q, "source": f"cumulative {vintage}",
                                      "vintage": vintage, "cause_code": h, "count": v, "clean": flag == ""})
            log.append({"file": path.name, "vintage": vintage, "table": "causes", "period": q,
                        "n_states": len(rows), "codes": " ".join(hs), "flag": flag})
    return crash, cause, log


# ------------------------------------------------------------------ single-quarter Excel
def _find_table(xl, must):
    for sh in xl.sheet_names:
        d = xl.parse(sh, header=None)
        for r in range(min(8, len(d))):
            row = [str(v).strip().upper() for v in d.iloc[r]]
            if row and row[0] == "STATE" and must in row:
                return d, r
    return None, None


def _check(log, file, period, table, n, s, total, extra=""):
    ok = n == 37 and total is not None and abs(s - total) < 0.5
    flag = "" if ok else "CHECK: states != 37 or sum != TOTAL row"
    if not ok and n == 37 and table == "crashes":
        flag = "NBS TOTAL row does not match its own state rows; state rows kept"
    log.append({"file": file, "vintage": period, "table": table, "period": period, "n_states": n,
                "sum": s, "total_row": total, "flag": flag or extra})


def parse_single_excel(path, period):
    xl = pd.ExcelFile(path)
    crash, cause, log = [], [], []
    d, h = _find_table(xl, "FATAL")
    if d is None:
        log.append({"file": path.name, "period": period, "table": "crashes", "flag": "crash table not found"})
        return crash, cause, log
    total = None
    for r in range(h + 1, len(d)):
        name = str(d.iat[r, 0]).strip()
        if "TOTAL" in name.upper():
            total = num(d.iat[r, 6])
            break
        st = try_state(name)
        if st:
            crash.append({"state": st, "period": period, "source": path.name,
                          **{c: num(d.iat[r, i + 1]) for i, c in enumerate(CRASH)}})
    _check(log, path.name, period, "crashes", len(crash), sum(r["killed"] for r in crash), total)

    d, h = _find_table(xl, "SPV")
    if d is not None:
        codes = []
        for c in range(1, d.shape[1]):
            v = str(d.iat[h, c]).strip().upper()
            if v in ("", "NAN"):
                break
            codes.append(v)
        total, tots = None, []
        for r in range(h + 1, len(d)):
            name = str(d.iat[r, 0]).strip()
            if "TOTAL" in name.upper():
                total = num(d.iat[r, codes.index("TOTAL") + 1]) if "TOTAL" in codes else None
                break
            st = try_state(name)
            if st:
                vals = {c: num(d.iat[r, i + 1]) for i, c in enumerate(codes)}
                tots.append(vals.get("TOTAL", sum(vals.values())))
                cause += [{"state": st, "period": period, "source": path.name, "vintage": period,
                           "cause_code": c, "count": v, "clean": True} for c, v in vals.items() if c != "TOTAL"]
        _check(log, path.name, period, "causes", len(tots), sum(tots), total)
    return crash, cause, log


# ------------------------------------------------------------------ PDF appendix
NUMTOK = re.compile(r"-|\d{1,3}(?:,\d{3})+|\d+")


def _pdf_rows(lines, n_expected):
    out = []
    for ln in lines:
        m = re.match(r"^\s*([A-Za-z][A-Za-z ,]*?)\s+(-|\d.*)$", fix_numbers(ln))
        if not m:
            continue
        toks = NUMTOK.findall(m.group(2))
        while len(toks) > n_expected:            # a number printed split in two, e.g. '16 1'
            toks = toks[:-2] + [toks[-2] + toks[-1]]
        if len(toks) == n_expected:
            out.append((m.group(1).strip(), [num(t) for t in toks]))
    return out


def parse_pdf(path, period):
    lines = pdf_text(path).splitlines()
    crash, cause, log = [], [], []
    title = [i for i, l in enumerate(lines)
             if re.search(r"C\s*R\s*A\s*S\s*H\s*E\s*S.*S\s*T\s*A\s*T\s*E\s*B\s*A\s*S", l)]
    starts = title or [i for i, l in enumerate(lines) if re.match(r"^\s*Abia\s", l)]
    for s0 in starts:
        rows, total = [], None
        for name, v in _pdf_rows(lines[s0:s0 + 70], 8):
            if name.upper() == "TOTAL":
                total = v[5]
                break
            st = try_state(name)
            if st and st not in {r["state"] for r in rows}:
                rows.append({"state": st, "period": period, "source": path.name, **dict(zip(CRASH, v))})
        if len(rows) == 37:
            crash = rows
            _check(log, path.name, period, "crashes", 37, sum(r["killed"] for r in rows), total,
                   "from PDF appendix")
            break
    if not crash:
        log.append({"file": path.name, "period": period, "table": "crashes", "flag": "crash table not readable"})

    found = False
    for i in [i for i, l in enumerate(lines) if re.match(r"^\s*Abia\s", l)]:
        parsed = _pdf_rows(lines[i:i + 42], 19)
        if len([p for p in parsed if try_state(p[0])]) >= 37:
            tots, total = [], None
            for name, v in parsed:
                if name.upper() == "TOTAL":
                    total = v[-1]
                    break
                st = try_state(name)
                if st:
                    tots.append(v[-1])
                    cause += [{"state": st, "period": period, "source": path.name, "vintage": period,
                               "cause_code": c, "count": x, "clean": True} for c, x in zip(STD18, v[:-1])]
            _check(log, path.name, period, "causes", len(tots), sum(tots), total,
                   "from PDF appendix (standard 18-code order)")
            found = True
            break
    if not found:
        log.append({"file": path.name, "period": period, "table": "causes",
                    "flag": "cause table not readable in PDF (scanned image / unknown code order) - skipped"})
    return crash, cause, log


# ------------------------------------------------------------------ 2019 full year
def parse_fy2019(path, out):
    crash, cause, log = parse_single_excel(path, "2019FY")
    pd.DataFrame(crash).to_csv(out / "nbs_crashes_state_annual_2019.csv", index=False)
    pd.DataFrame(cause).to_csv(out / "nbs_causes_state_annual_2019.csv", index=False)
    xl = pd.ExcelFile(path)
    for sh in xl.sheet_names:
        if "2013" in sh:
            a = xl.parse(sh, header=1).iloc[:, :3]
            a.columns = ["year", "crashes_total", "killed"]
            a.dropna().astype(int).to_csv(out / "nbs_national_annual_2013_2019.csv", index=False)
        if "month" in sh.lower():
            m = xl.parse(sh, header=1).iloc[:12, :9]
            m.columns = ["month"] + CRASH
            m.to_csv(out / "nbs_national_monthly_2019.csv", index=False)
    return log


# ------------------------------------------------------------------ driver
def build(files, out, log):
    from pathlib import Path
    files = [Path(f) for f in files]
    xlsx = [f for f in files if f.suffix.lower() in (".xlsx", ".xls")]
    pdfs = [f for f in files if f.suffix.lower() == ".pdf"]
    C, K, L = [], [], []

    for f in xlsx:
        if is_cumulative(f):
            a, b, c = parse_cumulative(f)
            log(f"  {f.name}: cumulative file, {len({r['period'] for r in a})} quarters (to {c[0]['vintage']})")
        else:
            p = period_from_name(f.name)
            if p is None:
                log.warn(f"{f.name}: cannot tell which quarter it is - rename it to include e.g. Q3_2017")
                continue
            if p.endswith("FY"):
                c = parse_fy2019(f, out)
                log(f"  {f.name}: full-year {p[:4]} (state ANNUAL totals, kept separately)")
                L += c
                continue
            a, b, c = parse_single_excel(f, p)
            log(f"  {f.name}: {p}")
        C += a; K += b; L += c

    covered = {r["period"] for r in C}
    for f in pdfs:
        p = period_from_name(f.name)
        if p is None or p.endswith("FY") or p in covered:
            continue                                   # PDF twin of an Excel file we already have
        a, b, c = parse_pdf(f, p)
        log(f"  {f.name}: {p} (from PDF)")
        C += a; K += b; L += c
        covered |= {r["period"] for r in a}

    if not C:
        log.warn("no NBS road transport data extracted")
        return None, None
    crash = pd.DataFrame(C)
    lg = pd.DataFrame(L)
    lg.to_csv(out / "nbs_extraction_log.csv", index=False)

    # revisions between releases
    crash["vintage"] = crash.get("vintage", pd.Series(dtype=str)).fillna(crash["period"])
    multi = crash.groupby(["state", "period"]).filter(lambda g: len(g) > 1)
    if len(multi):
        diff = multi.groupby(["state", "period"])[["killed", "crashes_total"]].nunique().gt(1).any(axis=1).sum()
        log(f"  state-quarters in more than one release: {multi.groupby(['state', 'period']).ngroups}, "
            f"revised between releases: {diff}")
    crash = crash.sort_values("vintage").groupby(["state", "period"]).tail(1)
    crash = crash.rename(columns={"source": "crash_source_file"}).drop(columns=["vintage"])
    crash.to_csv(out / "nbs_crashes_state_quarter.csv", index=False)

    cause = pd.DataFrame(K)
    if len(cause):
        clean_blocks = cause.groupby(["period", "vintage"]).clean.all().reset_index()
        best = clean_blocks[clean_blocks.clean].sort_values("vintage").groupby("period").tail(1)
        cause = cause.merge(best[["period", "vintage"]], on=["period", "vintage"])
        src = cause[["period", "source"]].drop_duplicates("period").rename(columns={"source": "cause_source_file"})
        cw = cause.pivot_table(index=["state", "period"], columns="cause_code", values="count").reset_index()
        codes = [c for c in cw.columns if c not in ("state", "period")]
        cw["cause_total"] = cw[codes].sum(axis=1)
        cw = cw.rename(columns={c: f"cause_{c}" for c in codes}).merge(src, on="period")
        cw.to_csv(out / "nbs_causes_state_quarter.csv", index=False)
    else:
        cw = None
    flagged = lg[lg.flag.fillna("").str.contains("CHECK|not match|not readable|incomplete|duplicated|runs into")]
    for _, r in flagged.iterrows():
        log(f"  note: {r.get('file')} {r.get('table')} {r.get('period')}: {r.get('flag')}")
    log(f"  crash data: {crash.period.nunique()} quarters ({crash.period.min()}-{crash.period.max()}); "
        f"cause data: {0 if cw is None else cw.period.nunique()} quarters")
    return crash, cw
