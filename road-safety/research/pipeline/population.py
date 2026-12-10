"""NBS-anchored state population, 2016-2027.

  2016-2019  NBS Demographic Statistics Bulletin 2020 (PDF), Annex 1
  2023       NBS Demographic Bulletin 2023 datasheet (Excel), Annex 3
  2020-2022  bridge 2019 -> 2023 along each state's WorldPop R2025A growth path, with the NBS-WorldPop
             gap spread geometrically so the series hits the NBS values exactly in 2019 and 2023
  2024-2027  NBS 2023 x WorldPop R2025A growth since 2023
  If the WorldPop file is missing: plain geometric interpolation 2019->2023 and 2019-23 growth rate forward.
"""
from __future__ import annotations

import re

import pandas as pd

from .common import fix_numbers, pdf_text, try_state

BIG = re.compile(r"\d{1,3}(?:,\d{3}){2}")      # numbers in the millions, e.g. 3,553,752


def nbs_2016_2019(pdf):
    lines = pdf_text(pdf).splitlines()
    i0 = next((i for i, l in enumerate(lines) if "PROJECTED POPULATION BY STATE" in l.upper()), None)
    if i0 is None:
        return pd.DataFrame()
    rows = []
    for l in lines[i0:i0 + 160]:
        l = fix_numbers(l)
        m = re.match(r"^\s*([A-Za-z][A-Za-z .,-]*?)\s+\d", l)
        if not m or m.group(1).strip().upper().startswith(("NIGERIA", "TOTAL")):
            if l.strip().upper().startswith("TOTAL"):
                break
            continue
        st = try_state(m.group(1))
        vals = [int(v.replace(",", "")) for v in BIG.findall(l)]
        if st and len(vals) == 4:
            rows += [{"state": st, "year": y, "pop_nbs": v} for y, v in zip(range(2016, 2020), vals)]
    return pd.DataFrame(rows)


def nbs_2023(xlsx):
    xl = pd.ExcelFile(xlsx)
    sh = next((s for s in xl.sheet_names if s.strip().lower() == "annex 3"), None)
    d = xl.parse(sh, header=None)
    hdr = next(r for r in range(8) if "total" in [str(v).strip().lower() for v in d.iloc[r]])
    tcol = [str(v).strip().lower() for v in d.iloc[hdr]].index("total")
    rows = []
    for r in range(hdr + 1, len(d)):
        st = try_state(str(d.iat[r, 0]).replace("state", "").strip())
        if st:
            rows.append({"state": st, "year": 2023, "pop_nbs": int(d.iat[r, tcol])})
    nat = None
    a1 = next((s for s in xl.sheet_names if s.strip().lower() == "annex 1"), None)
    if a1:
        n = xl.parse(a1, header=None)
        nat = [(int(n.iat[r, 0]), int(n.iat[r, 1])) for r in range(len(n))
               if str(n.iat[r, 0]).strip().isdigit() and pd.notna(n.iat[r, 1])]
        nat = pd.DataFrame(nat, columns=["year", "nbs_national_total"])
    return pd.DataFrame(rows), nat


def build(pdfs, xlsxs, worldpop, out, log):
    a = pd.concat([nbs_2016_2019(p) for p in pdfs], ignore_index=True) if pdfs else pd.DataFrame()
    b, nat = (nbs_2023(xlsxs[0]) if xlsxs else (pd.DataFrame(), None))
    if a.empty or b.empty:
        log.warn("NBS population files missing or unreadable - using WorldPop only")
        if worldpop is None:
            return None
        wp = worldpop[worldpop.source == "WorldPop R2025A"]
        pop = wp.rename(columns={"population": "pop_nbs_anchored"})[["state", "year", "pop_nbs_anchored"]]
        pop["pop_source"] = "WorldPop R2025A (NBS files missing)"
        pop["pop_worldpop_r2025a"] = pop.pop_nbs_anchored
        pop.to_csv(out / "population_state_year.csv", index=False)
        return pop
    if a.state.nunique() != 37 or b.state.nunique() != 37:
        log.warn(f"population: found {a.state.nunique()} states (2016-19) and {b.state.nunique()} (2023)")
    wp = None
    if worldpop is not None and (worldpop.source == "WorldPop R2025A").any():
        wp = worldpop[worldpop.source == "WorldPop R2025A"].pivot(index="state", columns="year", values="population")
    else:
        log.warn("WorldPop R2025A missing - 2020-22 interpolated and 2024+ projected with NBS 2019-23 growth")

    out_rows = []
    for st in sorted(set(a.state) & set(b.state)):
        p = a[a.state == st].set_index("year").pop_nbs.to_dict()
        p2019, p2023 = p[2019], int(b.loc[b.state == st, "pop_nbs"].iloc[0])
        g = (p2023 / p2019) ** 0.25
        for y in (2020, 2021, 2022):
            if wp is not None:
                gap = (p2023 / p2019) / (wp.at[st, 2023] / wp.at[st, 2019])
                p[y] = p2019 * (wp.at[st, y] / wp.at[st, 2019]) * gap ** ((y - 2019) / 4)
            else:
                p[y] = p2019 * g ** (y - 2019)
        p[2023] = p2023
        for y in range(2024, 2028):
            p[y] = p2023 * (wp.at[st, y] / wp.at[st, 2023] if wp is not None else g ** (y - 2023))
        for y, v in sorted(p.items()):
            src = ("NBS 2020 bulletin" if y <= 2019 else "NBS 2023 bulletin" if y == 2023
                   else "bridged (WorldPop growth)" if y < 2023 else "projected (WorldPop growth)")
            out_rows.append({"state": st, "year": y, "pop_nbs_anchored": round(v), "pop_source": src,
                             "pop_worldpop_r2025a": round(wp.at[st, y]) if wp is not None and y in wp.columns else None})
    pop = pd.DataFrame(out_rows)
    pop.to_csv(out / "population_state_year.csv", index=False)
    tot = pop.groupby("year").pop_nbs_anchored.sum()
    msg = f"  population: {pop.state.nunique()} states, {pop.year.min()}-{pop.year.max()}"
    if nat is not None and 2023 in tot.index:
        n23 = nat.set_index("year").nbs_national_total.get(2023)
        if n23:
            msg += f"; 2023 sum of states {tot[2023]:,} vs NBS national {n23:,}"
    log(msg)
    return pop
