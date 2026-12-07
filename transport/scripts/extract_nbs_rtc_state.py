"""
Extract the 'Road Traffic Crashes on State Basis' table from the NBS/FRSC
Road Transport Data spreadsheets and merge them into one tidy table with one
row per (period, state).

How tables are found
--------------------
Detection is based on content, not on file or sheet names, because the NBS
files name their sheets inconsistently ("RTC", "Sheet1", pivot sheets, ...).
Every sheet of every workbook is scanned for a header row where a cell reading
'STATE' is followed by 'FATAL' and then 'SERIOUS':

  * If the row holds several such headers, the sheet is a "master" layout with
    several quarters side by side in 9-column blocks. Each block's quarter is
    read from the nearest 'Q# YYYY' label above it.
  * If the row holds one header, the quarter is read from a title above the
    table (e.g. "... 1ST QUARTER 2018"), then from the file name.
  * The 2019 file reports the whole year in one table; it is labelled
    'Annual 2019'.

Which file wins when two files cover the same quarter
-----------------------------------------------------
Later releases sometimes repeat earlier quarters (and some are marked 'rev').
Files are ordered by the latest quarter they contain, with 'rev' files last,
and the later file's rows are kept. This makes the result independent of file
modification times, which are not preserved by git.

Only the state-basis crash table is extracted. The other NBS tables (sex,
vehicle category, causative factors) use similar layouts, but the meaning of
some causative-factor codes changed between releases, so they need a separate,
period-specific code map.

Usage
-----
    python scripts/extract_nbs_rtc_state.py data/raw/nbs_road_transport \
        --out data/processed/nbs_rtc_state.csv
"""

import argparse
import re
from pathlib import Path

import openpyxl
import pandas as pd

RTC_FIELDS = [
    "fatal", "serious", "minor", "total_cases",
    "number_injured", "number_killed", "total_casualty", "people_involved",
]
BLOCK_WIDTH = 1 + len(RTC_FIELDS)  # STATE column + the fields above

QUARTER_RE = re.compile(r"^Q\s*(\d)\s*[,\s]?\s*(\d{4})$", re.IGNORECASE)
TITLE_QUARTER_RE = re.compile(r"(\d)\s*(?:ST|ND|RD|TH)?\s*QUARTER[,\s]+(\d{4})", re.IGNORECASE)
FILENAME_QUARTER_RE = re.compile(
    r"Q\s*(\d)[_\s]*(\d{4})|(\d)(?:ST|ND|RD|TH)?[_\s]*QUARTER[_\s]*(\d{4})", re.IGNORECASE)

NON_STATE_LABELS = {"TOTAL", "GRAND TOTAL", "STATE", "SEX", "MALE", "FEMALE"}

# Spelling variants found in the NBS files -> one standard name per state
STATE_ALIASES = {
    "NASSARAWA": "Nasarawa",
    "ABUJA": "FCT",
    "FEDERAL CAPITAL TERRITORY": "FCT",
}


# ---------------------------------------------------------------------------
# Names and labels
# ---------------------------------------------------------------------------

def clean_state_name(raw):
    """Return the standard state name, or None if the cell is not a state."""
    if raw is None:
        return None
    s = re.sub(r"\s+", " ", str(raw)).strip().upper()
    if not s or s in NON_STATE_LABELS:
        return None
    if "AKWA" in s:
        return "Akwa Ibom"
    if "CROSS" in s:
        return "Cross River"
    if "FCT" in s:
        return "FCT"
    return STATE_ALIASES.get(s, s.title())


def quarter_label(q_num, year):
    return f"Q{int(q_num)} {year}"


def period_sort_key(label):
    """Sort key for 'Q# YYYY' and 'Annual YYYY' labels."""
    if not isinstance(label, str):
        return (9999, 9)
    m = re.match(r"Annual (\d{4})", label)
    if m:
        return (int(m.group(1)), 0)
    m = re.match(r"Q(\d) (\d{4})", label)
    if m:
        return (int(m.group(2)), int(m.group(1)))
    return (9999, 9)


def label_from_block(rows, header_idx, start_col, lookback=6):
    """Master layout: the 'Q# YYYY' label above this block (sometimes offset by one column)."""
    for r in range(header_idx - 1, max(header_idx - 1 - lookback, -1), -1):
        row = rows[r]
        for c in (start_col, start_col - 1, start_col + 1):
            if 0 <= c < len(row) and row[c]:
                m = QUARTER_RE.match(str(row[c]).strip())
                if m:
                    return quarter_label(*m.groups())
    return None


def label_from_title(rows, header_idx, lookback=6):
    """Single-table layout: a '... QUARTER YYYY' or annual title above the header."""
    for r in range(header_idx - 1, max(header_idx - 1 - lookback, -1), -1):
        for val in rows[r]:
            if not isinstance(val, str):
                continue
            m = TITLE_QUARTER_RE.search(val)
            if m:
                return quarter_label(*m.groups())
            if "ANNUAL" in val.upper() or re.search(r"\bIN 20\d{2}\b", val.upper()):
                y = re.search(r"\b(20\d{2})\b", val)
                if y:
                    return f"Annual {y.group(1)}"
    return None


def label_from_filename(path):
    name = path.name.upper()
    m = FILENAME_QUARTER_RE.search(name)
    if m:
        g = m.groups()
        if g[0] and g[1]:
            return quarter_label(g[0], g[1])
        if g[2] and g[3]:
            return quarter_label(g[2], g[3])
    y = re.search(r"\b(20\d{2})\b", name)
    if y:
        return f"Annual {y.group(1)}"
    return None


# ---------------------------------------------------------------------------
# Table extraction
# ---------------------------------------------------------------------------

def find_header_rows(rows):
    """Return [(row_index, [start_col, ...])] for rows containing STATE | FATAL | SERIOUS."""
    hits = []
    for i, row in enumerate(rows):
        starts = [
            c for c, val in enumerate(row)
            if val == "STATE"
            and c + 2 < len(row)
            and str(row[c + 1]).upper().startswith("FATAL")
            and "SERIOUS" in str(row[c + 2]).upper()
        ]
        if starts:
            hits.append((i, starts))
    return hits


def is_end_of_table(cell):
    if not isinstance(cell, str):
        return False
    s = cell.upper()
    # 'OTAL' also catches typos such as 'ZOTAL' seen in some files
    return "OTAL" in s or s in {"SEX DISTRIBUTION", "CATEGORY OF VEHICLES"}


def extract_block(rows, header_idx, start_col):
    records = []
    for row in rows[header_idx + 1:]:
        raw_state = row[start_col] if start_col < len(row) else None
        if is_end_of_table(raw_state):
            break
        state = clean_state_name(raw_state)
        if state is None:
            continue
        values = [row[start_col + i] if start_col + i < len(row) else None
                  for i in range(1, BLOCK_WIDTH)]
        records.append([state] + values)
    return records


def extract_file(path):
    """Return a list of DataFrames, one per state-basis table found in the workbook.

    A table whose period can only be taken from the file name is used only when
    the workbook has no labelled table. Otherwise it is skipped: in
    'Road Transport FRSC Q3 2022.xlsx', for example, an untitled table on
    Sheet2 holds the Q4 2022 figures and would be mislabelled Q3 2022.
    """
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    labelled, from_filename = [], []
    for sheet in wb.sheetnames:
        rows = list(wb[sheet].iter_rows(values_only=True))
        for header_idx, starts in find_header_rows(rows):
            master = len(starts) > 1
            for start_col in starts:
                period = (label_from_block(rows, header_idx, start_col) if master else None) \
                    or label_from_title(rows, header_idx)
                target = labelled
                if period is None:
                    period, target = label_from_filename(path), from_filename
                if period is None:
                    print(f"  [warn] {path.name} / {sheet}: no period label; table skipped")
                    continue
                records = extract_block(rows, header_idx, start_col)
                if records:
                    df = pd.DataFrame(records, columns=["state"] + RTC_FIELDS)
                    df.insert(0, "period", period)
                    df.insert(1, "source_file", path.name)
                    df.attrs["sheet"] = sheet
                    target.append(df)
    wb.close()
    if labelled and from_filename:
        for df in from_filename:
            print(f"  [note] {path.name} / {df.attrs['sheet']}: untitled extra table skipped")
        return labelled
    return labelled or from_filename


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("folder", type=Path, help="Folder with the NBS .xlsx files")
    ap.add_argument("--out", type=Path, default=Path("data/processed/nbs_rtc_state.csv"))
    args = ap.parse_args()

    files = sorted(p for p in args.folder.glob("*.xls*") if not p.name.startswith("~$"))
    if not files:
        raise SystemExit(f"No .xlsx files found in {args.folder}")

    per_file = []
    for path in files:
        try:
            frames = extract_file(path)
        except Exception as e:  # keep going if one workbook is unreadable
            print(f"[skip] {path.name}: could not read ({e})")
            continue
        if not frames:
            print(f"[skip] {path.name}: no state-basis crash table found")
            continue
        df = pd.concat(frames, ignore_index=True)
        latest = max(df["period"].map(period_sort_key))
        per_file.append((latest, "REV" in path.name.upper(), path.name, df))
        print(f"[ok]   {path.name}: {', '.join(sorted(df['period'].unique(), key=period_sort_key))}")

    if not per_file:
        raise SystemExit("No tables could be extracted.")

    # Later releases (and 'rev' files) come last, so their rows are kept
    per_file.sort(key=lambda t: (t[0], t[1], t[2]))
    merged = pd.concat([t[3] for t in per_file], ignore_index=True)
    merged = merged.drop_duplicates(subset=["period", "state"], keep="last")

    for col in RTC_FIELDS:
        merged[col] = pd.to_numeric(merged[col], errors="coerce")

    merged["_k"] = merged["period"].map(period_sort_key)
    merged = merged.sort_values(["_k", "state"]).drop(columns="_k").reset_index(drop=True)

    # Each period should have exactly 37 states (36 + FCT)
    counts = merged.groupby("period")["state"].nunique()
    for period, n in counts.items():
        if n != 37:
            print(f"  [check] {period}: {n} states (expected 37)")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    merged.to_csv(args.out, index=False)
    print(f"\nSaved {len(merged)} rows ({merged['period'].nunique()} periods, "
          f"{merged['state'].nunique()} states) to {args.out}")


if __name__ == "__main__":
    main()
