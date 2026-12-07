"""
Parse NBS "Premium Motor Spirit (Petrol) Price Watch" xlsx reports.

NBS has used at least THREE different internal spreadsheet templates
across the years:

STRATEGY 1 -- "wide" template (e.g. 2020, early 2022, mid/late 2024,
    and it turns out some 2022-2023 "FUEL <month>" companion sheets too):
    A sheet with a header row starting with "State" (or "STATELABEL",
    which also matches), followed by one or more DATETIME columns.
    Clean state list, no zone rows mixed in.

STRATEGY 2 -- "FUEL sheet" fallback (rarely needed once Strategy 1
    already checks every sheet, but kept as a safety net):
    A sheet named "FUEL <month> <year>" with STATELABEL (+ optional
    ITEMLABELS) header and a single trailing datetime column.

STRATEGY 3 -- "zone-interleaved" template (2022-2023 files with NO
    clean companion sheet at all):
    Zone-summary rows (NORTH CENTRAL, NORTH EAST, ...) are interleaved
    directly with state rows in the same column -- not just at the
    end, but repeating throughout the list (zone header, its member
    states, next zone header, ...). Dates are TEXT labels like
    "Average of Jul-23", not real datetime cells, spread across
    several columns (13-months-ago, previous month, current month).
    We parse those text labels into real dates, take the MOST RECENT
    one as the target column (always the report's own month), and
    walk every row keeping only ones where col0 is a real state name
    -- zone rows and blanks are just skipped, not treated as a stop
    marker, since valid states continue appearing after them.

The script tries Strategy 1 first (across every sheet in the file),
then Strategy 2, then Strategy 3.

Instead of a hardcoded file list, this recursively scans a folder (and
all its subfolders) for .xlsx files and attempts to parse every one it
finds. Files that don't match any known layout are skipped with a
reason rather than crashing the whole run.

Usage:
    python 03a_parse_pms_xlsx.py /path/to/pms_folder
    python 03a_parse_pms_xlsx.py /path/to/pms_folder --out my_output.csv
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import argparse
import datetime
import re
from pathlib import Path

import openpyxl
import pandas as pd
from state_mapping import normalize_state, STATES_36_PLUS_FCT

STATE_SET = set(STATES_36_PLUS_FCT)


def _is_date(v):
    return isinstance(v, (datetime.datetime, datetime.date))


def try_wide_strategy(wb) -> pd.DataFrame:
    """Strategy 1: sheet with a 'State' header row followed by datetime
    columns (rolling multi-month window)."""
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
            continue  # this sheet's "State" header has no real date columns -- try next sheet

        records = []
        for r in rows[header_idx + 1:]:
            raw_state = r[0] if r else None
            if raw_state is None:
                continue
            state = normalize_state(str(raw_state).strip())
            if state not in STATE_SET:
                break  # stop marker (AVERAGE, STATES WITH..., etc.)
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
    """Strategy 2: a 'FUEL <month> <year>'-style sheet with a STATELABEL
    header and a single trailing datetime column. Data rows are state
    name + (optional label column) + price as the LAST column."""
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


MONTH_ABBR = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
AVG_OF_RE = re.compile(r"average\s+of\s+([a-z]{3})-(\d{2})", re.IGNORECASE)


def _parse_avg_of_date(cell):
    """'Average of Jul-23' -> (2023, 7). Returns None if it doesn't match."""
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
    """Strategy 3: no clean sheet exists at all -- zone-summary rows
    (NORTH CENTRAL, SOUTH WEST, ...) are interleaved directly with state
    rows in the same column, and the only date info is text headers like
    'Average of Jul-23'. We parse those text headers to find the most
    RECENT month (that's always the report's own month), then walk every
    row, keeping only ones where col0 is a real state name (zone rows
    and blanks are simply skipped, not treated as a stop marker, since
    they appear throughout the list rather than only at the end)."""
    for sn in wb.sheetnames:
        ws = wb[sn]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue

        # find a header row containing >=1 "Average of Mon-YY" text cells
        header_idx = None
        date_by_col = {}
        for i, r in enumerate(rows[:5]):  # header is always near the top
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

        # the most recent parsed date = the report's own month
        target_col, target_date = max(date_by_col.items(), key=lambda kv: kv[1])
        year, month = target_date
        year_month = f"{year:04d}-{month:02d}"

        records = []
        for r in rows[header_idx + 1:]:
            if not r or r[0] is None:
                continue
            state = normalize_state(str(r[0]).strip())
            if state not in STATE_SET:
                continue  # zone header row or junk -- skip, don't stop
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


def find_xlsx_files(folder: str):
    """Recursively find every .xlsx file under `folder`, including subfolders.
    Skips Excel's own temp/lock files (start with '~$')."""
    folder_path = Path(folder)
    return sorted(
        p for p in folder_path.rglob("*.xlsx")
        if not p.name.startswith("~$")
    )


def main(folder: str, out_path: str):
    files = find_xlsx_files(folder)
    print(f"Found {len(files)} .xlsx file(s) under {folder}\n")

    all_dfs = []
    skipped = []
    for f in files:
        try:
            df = parse_pms_xlsx(str(f))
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
    parser.add_argument("folder", help="Folder to scan recursively for PMS .xlsx files")
    parser.add_argument(
        "--out", default=str(OUT / "out_pms_state_month_first.csv"),
        help="Output CSV path (default: out_pms_state_month.csv in the pipeline folder)"
    )
    args = parser.parse_args()
    main(args.folder, args.out)