"""
Extract the 'RTC Cases on State Basis' table from FRSC quarterly Statistical
Digest PDFs and save one row per (period, state), with the same columns as
the NBS table produced by extract_nbs_rtc_state.py.

The quarter and year are read from each file name. The digests use many
naming styles, all of which are handled, e.g.:
    1st_Q_2025_STATISTICAL_DIGEST.pdf     2_ND_Q_2024_STATISTICAL_DIGEST.pdf
    THIRD_Q_2025_STATISTICAL_DIGEST.pdf   Forth_Q_2025_statistical_digest.pdf

Usage
-----
    python scripts/extract_frsc_digest.py data/raw/frsc_statistical_digest \
        --out data/processed/frsc_digest_rtc_state.csv
"""

import argparse
import re
from pathlib import Path

import pandas as pd
import pdfplumber

STATES = [
    "Abia", "Adamawa", "Akwa Ibom", "Anambra", "Bauchi", "Bayelsa", "Benue", "Borno",
    "Cross River", "Delta", "Ebonyi", "Edo", "Ekiti", "Enugu", "FCT", "Gombe", "Imo",
    "Jigawa", "Kaduna", "Kano", "Katsina", "Kebbi", "Kogi", "Kwara", "Lagos", "Nasarawa",
    "Niger", "Ogun", "Ondo", "Osun", "Oyo", "Plateau", "Rivers", "Sokoto", "Taraba",
    "Yobe", "Zamfara",
]
STATE_LOOKUP = {s.lower(): s for s in STATES} | {"nassarawa": "Nasarawa", "abuja": "FCT"}

# Digest column headers -> standard column names (same as the NBS table)
COLUMN_MAP = {
    "FATAL": "fatal", "SERIOUS": "serious", "MINOR": "minor",
    "TOTAL CASES": "total_cases", "NUMBER INJURED": "number_injured",
    "NUMBER KILLED": "number_killed", "TOTAL CASUALTY": "total_casualty",
    "PEOPLE INVOLVED": "people_involved",
}
TABLE_MARKERS = ["RTC CASES ON STATE BASIS", "RTC CASES ON STATE"]

ORDINAL_WORDS = {
    "first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3,
    "fourth": 4, "forth": 4, "4th": 4,  # 'forth' is a misspelling used in one file
}
QUARTER_NUMERIC_RE = re.compile(r"\b([1-4])\s*(?:st|nd|rd|th)?\s*q(?:uarter)?\b")


def period_from_filename(name):
    """Return 'Q# YYYY' from a digest file name, or None."""
    s = re.sub(r"[_\-]+", " ", name.lower())
    s = re.sub(r"\s+", " ", s).strip()
    year = re.search(r"(20\d{2})", s)
    quarter = None
    m = QUARTER_NUMERIC_RE.search(s)
    if m:
        quarter = int(m.group(1))
    else:
        for word, q in ORDINAL_WORDS.items():
            if re.search(rf"\b{re.escape(word)}\b", s):
                quarter = q
                break
    if year and quarter:
        return f"Q{quarter} {year.group(1)}"
    return None


def find_state_table(pdf):
    """Return the raw state-basis table (list of rows) from the first page that has it."""
    for page in pdf.pages:
        text = (page.extract_text() or "").upper()
        if not any(marker in text for marker in TABLE_MARKERS):
            continue
        for table in page.extract_tables():
            first_col = " ".join(str(r[0]) for r in table if r and r[0]).lower()
            if any(s in first_col for s in STATE_LOOKUP):
                return table
    return None


def to_number(x):
    if x is None:
        return None
    x = str(x).replace(",", "").strip()
    if x in ("", "-"):
        return None
    try:
        return float(x)
    except ValueError:
        return None


def table_to_frame(table, period, source_file):
    header = [str(h or "").replace("\n", " ").strip().upper() for h in table[0]]
    df = pd.DataFrame(table[1:], columns=header)
    df["state"] = df["STATE"].map(lambda v: STATE_LOOKUP.get(re.sub(r"\s+", " ", str(v)).strip().lower()))
    df = df[df["state"].notna()]  # drops the TOTAL row and any stray lines
    out = pd.DataFrame({"period": period, "source_file": source_file, "state": df["state"]})
    for raw, std in COLUMN_MAP.items():
        out[std] = df[raw].map(to_number) if raw in df.columns else None
    return out


def main():
    ap = argparse.ArgumentParser(description="Extract state crash tables from FRSC Statistical Digest PDFs.")
    ap.add_argument("folder", type=Path, help="Folder with the digest PDFs")
    ap.add_argument("--out", type=Path, default=Path("data/processed/frsc_digest_rtc_state.csv"))
    args = ap.parse_args()

    pdfs = sorted(args.folder.glob("*.pdf"))
    if not pdfs:
        raise SystemExit(f"No PDF files found in {args.folder}")

    frames = []
    for path in pdfs:
        period = period_from_filename(path.name)
        if period is None:
            print(f"[skip] {path.name}: could not read the quarter from the file name")
            continue
        with pdfplumber.open(path) as pdf:
            table = find_state_table(pdf)
        if table is None:
            print(f"[skip] {path.name}: state-basis table not found")
            continue
        df = table_to_frame(table, period, path.name)
        note = "" if df["state"].nunique() == 37 else f"  [check] {df['state'].nunique()} states, expected 37"
        print(f"[ok]   {path.name}: {period}{note}")
        frames.append(df)

    if not frames:
        raise SystemExit("No tables extracted.")

    result = pd.concat(frames, ignore_index=True)
    key = result["period"].str.extract(r"Q(\d) (\d{4})").astype(int)
    result = result.assign(_y=key[1], _q=key[0]).sort_values(["_y", "_q", "state"]) \
                   .drop(columns=["_y", "_q"]).reset_index(drop=True)
    for col in COLUMN_MAP.values():
        result[col] = result[col].astype("Int64")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.out, index=False)
    print(f"\nSaved {len(result)} rows ({result['period'].nunique()} quarters) to {args.out}")


if __name__ == "__main__":
    main()
