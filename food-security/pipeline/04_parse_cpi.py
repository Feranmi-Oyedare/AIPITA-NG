"""
Parse NBS "CPI and Inflation Report" Table-5 (Combined Urban and Rural
State Consumer Price Index) across report vintages 2020-2024.

Layout is consistent across all vintages we've seen:
- Row with "Table 5 Combined Urban And Rural..." title
- Next content row: 3 date columns (13-months-ago, prev month, current month),
  each followed by a "Food" and "All Items" column (some vintages add
  MoM/YoY % columns after, which we ignore -- we only want the 3 raw pairs)
- State rows follow until the list of 36 states + FCT ends

KNOWN SOURCE DATA ISSUE (confirmed across every vintage 2020-2024):
NBS's own spreadsheet has Bauchi's "Food" value duplicated from the
previous state's "All Items" value (a broken cell reference in their
template, not a parsing artifact). We flag every Bauchi food-CPI row
with `flag_suspect=True` rather than silently trusting it.

Instead of a hardcoded file list, this recursively scans a folder (and
all its subfolders) for .xlsx files and attempts to parse every one it
finds. Files that don't match the expected Table-5 layout are skipped
with a reason rather than crashing the whole run.

Sheet lookup: tries the known sheet names ("Table5" / "Table-5") first
-- exactly as before -- and if neither exists, falls back to scanning
every sheet in the workbook for one containing the 3-date-column
pattern, in case a vintage uses a different sheet name.

Usage:
    python 04_parse_cpi.py /path/to/cpi_folder
    python 04_parse_cpi.py /path/to/cpi_folder --out out_cpi_state_month.csv
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import argparse
import datetime
from pathlib import Path

import openpyxl
import pandas as pd
from state_mapping import normalize_state, STATES_36_PLUS_FCT

STATE_SET = set(STATES_36_PLUS_FCT)


def _find_date_row(rows):
    """Return the index of the row containing the 3 date columns, or None."""
    for i, r in enumerate(rows):
        if any(isinstance(c, (datetime.datetime, datetime.date)) for c in r):
            return i
    return None


def _parse_table5_sheet(rows, path_name: str) -> pd.DataFrame:
    """Shared row-walking logic, given a sheet's rows already loaded."""
    date_row_idx = _find_date_row(rows)
    if date_row_idx is None:
        return pd.DataFrame()

    date_row = rows[date_row_idx]
    date_cols = [
        (i, c) for i, c in enumerate(date_row)
        if isinstance(c, (datetime.datetime, datetime.date))
    ]  # each is (col_idx, date) where col_idx = Food column, col_idx+1 = All Items

    # The state-name label sits in different columns across vintages
    # (col 1 in most, col 0 in the Aug/Nov/Dec-2022 and Jan/Mar-2023
    # templates). Detect it dynamically: scan the rows just after the
    # date row for the first one where a plausible label column value
    # is a recognized state name. Column 1 is tried first since it's
    # the more common layout, then column 0, then column 2 as a
    # last resort.
    header_search_start = date_row_idx + 1
    label_col = None
    state_start_idx = None
    for i in range(header_search_start, min(header_search_start + 5, len(rows))):
        row = rows[i]
        for candidate_col in (1, 0, 2):
            if candidate_col >= len(row):
                continue
            val = row[candidate_col]
            if val is None:
                continue
            try:
                if normalize_state(str(val).strip()) in STATE_SET:
                    label_col = candidate_col
                    state_start_idx = i
                    break
            except Exception:
                continue
        if label_col is not None:
            break
    if state_start_idx is None:
        return pd.DataFrame()

    records = []
    for r in rows[state_start_idx:]:
        raw_state = r[label_col] if len(r) > label_col else None
        if raw_state is None:
            continue
        state = normalize_state(str(raw_state).strip())
        if state not in STATE_SET:
            break  # hit end of state list
        for col_idx, dt in date_cols:
            food_val = r[col_idx] if col_idx < len(r) else None
            all_val = r[col_idx + 1] if col_idx + 1 < len(r) else None
            if not isinstance(food_val, (int, float)):
                continue
            records.append({
                "state": state,
                "year_month": f"{dt.year:04d}-{dt.month:02d}",
                "cpi_food": food_val,
                "cpi_all_items": all_val if isinstance(all_val, (int, float)) else None,
                "flag_suspect": (state == "Bauchi"),
                "source_file": path_name,
            })

    return pd.DataFrame.from_records(records)


def parse_cpi_table5(path: str) -> pd.DataFrame:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    path_name = Path(path).name

    # Primary: known sheet names, exactly as originally verified
    sheet_name = None
    if "Table5" in wb.sheetnames:
        sheet_name = "Table5"
    elif "Table-5" in wb.sheetnames:
        sheet_name = "Table-5"

    if sheet_name is not None:
        rows = list(wb[sheet_name].iter_rows(values_only=True))
        df = _parse_table5_sheet(rows, path_name)
        if not df.empty:
            return df

    # Fallback: scan every sheet for the 3-date-column pattern, in case
    # this vintage uses a differently named sheet.
    for sn in wb.sheetnames:
        rows = list(wb[sn].iter_rows(values_only=True))
        df = _parse_table5_sheet(rows, path_name)
        if not df.empty:
            return df

    raise ValueError("Could not find a Table-5-shaped sheet (no date header row / no state rows matched)")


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
            df = parse_cpi_table5(str(f))
            print(f"OK   {f.relative_to(folder)}: {len(df)} rows, "
                  f"months {sorted(df.year_month.unique())}")
            all_dfs.append(df)
        except Exception as e:
            skipped.append((f, str(e)))
            print(f"SKIP {f.relative_to(folder)}: {e}")

    if not all_dfs:
        print("\nNo files parsed successfully -- nothing to write.")
        return

    combined = pd.concat(all_dfs, ignore_index=True)

    dupes = combined.groupby(["state", "year_month"])["cpi_food"].nunique()
    conflicts = dupes[dupes > 1]
    if len(conflicts):
        print(f"\nWARNING: {len(conflicts)} state-months have conflicting cpi_food values across files:")
        detail = combined.set_index(["state", "year_month"]).loc[conflicts.index]
        print(detail[["cpi_food", "source_file"]].to_string())

    combined = combined.drop_duplicates(subset=["state", "year_month"], keep="first")
    combined = combined.sort_values(["state", "year_month"])
    combined.to_csv(out_path, index=False)

    n_suspect = combined["flag_suspect"].sum()
    print(f"\nWrote {len(combined)} rows to {out_path}")
    print(f"States: {combined.state.nunique()} / 37")
    print(f"Distinct months: {combined.year_month.nunique()}")
    print(f"Range: {combined.year_month.min()} to {combined.year_month.max()}")
    print(f"Rows flagged suspect (Bauchi food-CPI known issue): {n_suspect}")

    if skipped:
        print(f"\n{len(skipped)} file(s) still skipped:")
        for f, reason in skipped:
            print(f"  {f.name}: {reason}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", help="Folder to scan recursively for CPI .xlsx reports")
    parser.add_argument(
        "--out", default=str(OUT / "out_cpi_state_month.csv"),
        help="Output CSV path (default: out_cpi_state_month.csv)"
    )
    args = parser.parse_args()
    main(args.folder, args.out)
