"""
Parse EVERY PMS "Premium Motor Spirit (Petrol) Price Watch" report --
both .xlsx and .pdf -- found anywhere under a folder (including
subfolders), and merge them into a single long-format state-month CSV.

XLSX handling (unchanged from 03a_parse_pms_xlsx.py):
  STRATEGY 1 "wide"            -- sheet with "State" header + datetime columns
  STRATEGY 2 "fuel_sheet"      -- "FUEL <month> <year>" sheet, STATELABEL + 1 date col
  STRATEGY 3 "zone_interleaved"-- zone rows interleaved with states, text date labels

PDF handling (new):
  STRATEGY "pdf_appendix"      -- every report's Appendix page (page number
      varies, so we scan all pages) contains ONE table via
      pdfplumber.extract_tables() shaped like:
          ['', 'Mon-YY', 'Mon-YY', 'Mon-YY', 'MoM', 'YoY']
          ['NORTH CENTRAL', ...]   <- zone summary row, skipped
          ['Abuja', 662.73, 1180.42, 1029.80, -12.76, 55.39]
          ...
          ['Grand Total', ...]     <- skipped
      The three "Mon-YY" columns are (2-years-back-or-prior-year month,
      previous month, report's own month) -- we parse all of them and
      take the MOST RECENT as the target column, so we don't have to
      hardcode column order. Zone-summary rows and "Grand Total" are
      skipped by checking the row label against the known state set,
      exactly like the xlsx zone_interleaved strategy does.

  If a PDF has no text layer (scanned) or its table doesn't match this
  shape, pdfplumber will return nothing and the file is skipped with a
  reason -- it is NOT silently guessed at. See MANUAL_PDF_OVERRIDES at
  the bottom for a hand-transcription escape hatch for such cases.

Usage:
    python 03_parse_pms.py /path/to/pms_folder
    python 03_parse_pms.py /path/to/pms_folder --out out_pms_state_month.csv
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import argparse
import datetime
import re
from pathlib import Path

import openpyxl
import pandas as pd
import pdfplumber
from state_mapping import normalize_state, STATES_36_PLUS_FCT

STATE_SET = set(STATES_36_PLUS_FCT)

MONTH_ABBR = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


# =====================================================================
# XLSX strategies (identical logic to 03a_parse_pms_xlsx.py)
# =====================================================================
def _is_date(v):
    return isinstance(v, (datetime.datetime, datetime.date))


def try_wide_strategy(wb) -> pd.DataFrame:
    for sn in wb.sheetnames:
        ws = wb[sn]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue

        header_idx = None
        for i, r in enumerate(rows):
            if r and r[0] is not None and str(r[0]).strip().lower().startswith("state"):
                header_idx = i
                break
        if header_idx is None:
            continue

        header = rows[header_idx]
        date_cols = [(i, c) for i, c in enumerate(header) if _is_date(c)]
        if not date_cols:
            continue

        records = []
        for r in rows[header_idx + 1:]:
            raw_state = r[0] if r else None
            if raw_state is None:
                continue
            state = normalize_state(str(raw_state).strip())
            if state not in STATE_SET:
                break
            for col_idx, dt in date_cols:
                val = r[col_idx] if col_idx < len(r) else None
                if val is None or not isinstance(val, (int, float)):
                    continue
                records.append({
                    "state": state,
                    "year_month": f"{dt.year:04d}-{dt.month:02d}",
                    "pms_price_ngn_per_litre": val,
                })
        if records:
            return pd.DataFrame.from_records(records)

    return pd.DataFrame()


def try_fuel_sheet_strategy(wb) -> pd.DataFrame:
    candidate_sheets = [sn for sn in wb.sheetnames if "fuel" in sn.lower()] or wb.sheetnames

    for sn in candidate_sheets:
        ws = wb[sn]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue

        header = rows[0]
        if not header or header[0] is None:
            continue
        if str(header[0]).strip().upper() not in ("STATELABEL", "STATE"):
            continue
        if not _is_date(header[-1]):
            continue

        dt = header[-1]
        year_month = f"{dt.year:04d}-{dt.month:02d}"

        records = []
        for r in rows[1:]:
            if not r or r[0] is None:
                continue
            state = normalize_state(str(r[0]).strip())
            if state not in STATE_SET:
                continue
            val = r[-1]
            if not isinstance(val, (int, float)):
                continue
            records.append({
                "state": state,
                "year_month": year_month,
                "pms_price_ngn_per_litre": val,
            })
        if records:
            return pd.DataFrame.from_records(records)

    return pd.DataFrame()


AVG_OF_RE = re.compile(r"average\s+of\s+([a-z]{3})-(\d{2})", re.IGNORECASE)


def _parse_avg_of_date(cell):
    if not isinstance(cell, str):
        return None
    m = AVG_OF_RE.match(cell.strip())
    if not m:
        return None
    mon = MONTH_ABBR.get(m.group(1).lower())
    if mon is None:
        return None
    yy = int(m.group(2))
    year = 2000 + yy if yy < 70 else 1900 + yy
    return (year, mon)


def try_zone_interleaved_strategy(wb) -> pd.DataFrame:
    for sn in wb.sheetnames:
        ws = wb[sn]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue

        header_idx = None
        date_by_col = {}
        for i, r in enumerate(rows[:5]):
            found = {}
            for col_idx, cell in enumerate(r):
                parsed = _parse_avg_of_date(cell)
                if parsed:
                    found[col_idx] = parsed
            if found:
                header_idx = i
                date_by_col = found
                break
        if header_idx is None or not date_by_col:
            continue

        target_col, target_date = max(date_by_col.items(), key=lambda kv: kv[1])
        year, month = target_date
        year_month = f"{year:04d}-{month:02d}"

        records = []
        for r in rows[header_idx + 1:]:
            if not r or r[0] is None:
                continue
            state = normalize_state(str(r[0]).strip())
            if state not in STATE_SET:
                continue
            val = r[target_col] if target_col < len(r) else None
            if not isinstance(val, (int, float)):
                continue
            records.append({
                "state": state,
                "year_month": year_month,
                "pms_price_ngn_per_litre": val,
            })
        if records:
            return pd.DataFrame.from_records(records)

    return pd.DataFrame()


def parse_pms_xlsx(path: str) -> pd.DataFrame:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)

    df = try_wide_strategy(wb)
    strategy_used = "wide"
    if df.empty:
        df = try_fuel_sheet_strategy(wb)
        strategy_used = "fuel_sheet"
    if df.empty:
        df = try_zone_interleaved_strategy(wb)
        strategy_used = "zone_interleaved"

    if df.empty:
        raise ValueError("no known layout (wide / fuel_sheet / zone_interleaved) matched")

    df["source_file"] = Path(path).name
    df["parse_strategy"] = strategy_used
    return df


# =====================================================================
# PDF strategy: Appendix table via pdfplumber
# =====================================================================
MONTH_YEAR_RE = re.compile(r"^([A-Za-z]{3})-(\d{2})$")


def _parse_month_year_header(cell):
    """'May-25' -> (2025, 5). Returns None if it doesn't match."""
    if not isinstance(cell, str):
        return None
    m = MONTH_YEAR_RE.match(cell.strip())
    if not m:
        return None
    mon = MONTH_ABBR.get(m.group(1).lower())
    if mon is None:
        return None
    yy = int(m.group(2))
    year = 2000 + yy if yy < 70 else 1900 + yy
    return (year, mon)


def _to_float(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "")
    if s in ("", "-", "--", "N/A", "n/a"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def try_pdf_appendix_strategy(pdf: "pdfplumber.PDF") -> pd.DataFrame:
    """Scan every page for the Appendix-style table: a header row with
    'Mon-YY' labeled columns, and state rows below it (zone-summary
    rows like 'NORTH CENTRAL' and the 'Grand Total' row are skipped by
    checking against the known state set, not by position)."""
    for page in pdf.pages:
        for table in page.extract_tables():
            if not table or len(table) < 2:
                continue
            header = table[0]
            date_cols = {}
            for idx, cell in enumerate(header):
                parsed = _parse_month_year_header(cell)
                if parsed:
                    date_cols[idx] = parsed
            if not date_cols:
                continue  # not the appendix table -- try next table/page

            # the most recent Mon-YY column = the report's own month
            target_col, target_date = max(date_cols.items(), key=lambda kv: kv[1])
            year, month = target_date
            year_month = f"{year:04d}-{month:02d}"

            records = []
            for row in table[1:]:
                if not row or row[0] is None:
                    continue
                raw_state = str(row[0]).strip()
                if not raw_state or raw_state.lower() == "grand total":
                    continue
                try:
                    state = normalize_state(raw_state)
                except Exception:
                    continue
                if state not in STATE_SET:
                    continue  # zone-summary row (NORTH CENTRAL, etc.) -- skip, don't stop
                val = _to_float(row[target_col] if target_col < len(row) else None)
                if val is None:
                    continue
                records.append({
                    "state": state,
                    "year_month": year_month,
                    "pms_price_ngn_per_litre": val,
                })
            if records:
                return pd.DataFrame.from_records(records)

    return pd.DataFrame()


# Escape hatch: if a PDF has no text layer (scanned) or a table shape
# pdfplumber can't parse, add a hand-transcribed entry here instead of
# writing a one-off script. Same format as before:
#   "filename.pdf": {"year_month": "YYYY-MM", "data": {"State": price, ...}}
MANUAL_PDF_OVERRIDES = {
    # "PMS_Report_May_2024.pdf": {
    #     "year_month": "2024-05",
    #     "data": {"Abuja": 662.73, "Benue": 882.22, ...},
    # },
}


def parse_pms_pdf(path: str) -> pd.DataFrame:
    name = Path(path).name
    if name in MANUAL_PDF_OVERRIDES:
        override = MANUAL_PDF_OVERRIDES[name]
        records = [
            {"state": normalize_state(s), "year_month": override["year_month"],
             "pms_price_ngn_per_litre": p}
            for s, p in override["data"].items()
        ]
        df = pd.DataFrame.from_records(records)
        df["source_file"] = name
        df["parse_strategy"] = "pdf_manual_override"
        return df

    with pdfplumber.open(path) as pdf:
        df = try_pdf_appendix_strategy(pdf)

    if df.empty:
        raise ValueError(
            "no Appendix-style table found (scanned PDF, or unrecognized "
            "layout) -- add a MANUAL_PDF_OVERRIDES entry for this file"
        )

    df["source_file"] = name
    df["parse_strategy"] = "pdf_appendix"
    return df


# =====================================================================
# Folder walk + merge
# =====================================================================
def find_report_files(folder: str):
    folder_path = Path(folder)
    xlsx_files = [p for p in folder_path.rglob("*.xlsx") if not p.name.startswith("~$")]
    pdf_files = list(folder_path.rglob("*.pdf"))
    return sorted(xlsx_files), sorted(pdf_files)


def main(folder: str, out_path: str):
    xlsx_files, pdf_files = find_report_files(folder)
    print(f"Found {len(xlsx_files)} .xlsx and {len(pdf_files)} .pdf file(s) under {folder}\n")

    all_dfs = []
    skipped = []

    for f in xlsx_files:
        try:
            df = parse_pms_xlsx(str(f))
            print(f"OK   {f.relative_to(folder)}: {len(df)} rows "
                  f"[{df['parse_strategy'].iloc[0]}], months {sorted(df.year_month.unique())}")
            all_dfs.append(df)
        except Exception as e:
            skipped.append((f, str(e)))
            print(f"SKIP {f.relative_to(folder)}: {e}")

    for f in pdf_files:
        try:
            df = parse_pms_pdf(str(f))
            print(f"OK   {f.relative_to(folder)}: {len(df)} rows "
                  f"[{df['parse_strategy'].iloc[0]}], months {sorted(df.year_month.unique())}")
            all_dfs.append(df)
        except Exception as e:
            skipped.append((f, str(e)))
            print(f"SKIP {f.relative_to(folder)}: {e}")

    if not all_dfs:
        print("\nNo files parsed successfully -- nothing to write.")
        return

    combined = pd.concat(all_dfs, ignore_index=True)

    dupes = combined.groupby(["state", "year_month"])["pms_price_ngn_per_litre"].nunique()
    conflicts = dupes[dupes > 1]
    if len(conflicts):
        print(f"\nWARNING: {len(conflicts)} state-months have conflicting values across files:")
        detail = combined.set_index(["state", "year_month"]).loc[conflicts.index]
        print(detail[["pms_price_ngn_per_litre", "source_file"]].to_string())

    combined = combined.drop_duplicates(subset=["state", "year_month"], keep="first")
    combined = combined.sort_values(["state", "year_month"])
    combined.to_csv(out_path, index=False)

    print(f"\nWrote {len(combined)} rows to {out_path}")
    print(f"States: {combined.state.nunique()} / 37")
    print(f"Distinct months: {combined.year_month.nunique()}")
    print(f"Range: {combined.year_month.min()} to {combined.year_month.max()}")

    if skipped:
        print(f"\n{len(skipped)} file(s) still skipped:")
        for f, reason in skipped:
            print(f"  {f.name}: {reason}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", help="Folder to scan recursively for PMS .xlsx/.pdf reports")
    parser.add_argument(
        "--out", default=str(OUT / "out_pms_state_month.csv"),
        help="Output CSV path (default: out_pms_state_month.csv)"
    )
    args = parser.parse_args()
    main(args.folder, args.out)
