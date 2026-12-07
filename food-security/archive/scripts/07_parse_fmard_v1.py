"""
Batch runner for FMARD Agricultural Performance Survey PDFs.

IMPORTANT: FMARD does not keep table layout/page numbering consistent
year to year (confirmed 2009 vs 2010-2013 differ). Because of that, this
script is CONFIG-DRIVEN rather than "just loop the same page numbers over
every PDF": each PDF gets its own TABLE_BLOCKS entry, keyed by filename,
built by running `07a_find_fmard_tables.py` against that year's PDF first.

Any PDF found in PDF_FOLDER that has no matching entry in FMARD_CONFIGS is
skipped with a warning -- NOT silently parsed with the wrong page map.

Output grain: state x crop x year x metric (area_000ha / production_000mt),
with source_file kept for provenance/debugging.
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import re
import pdfplumber
import pandas as pd
from pathlib import Path
from state_mapping import normalize_state, STATES_36_PLUS_FCT

PDF_FOLDER = Path(str(RAW / "Agricultural_Performance_Survey"))  # <-- folder containing all FMARD PDFs
OUT_PATH = Path(str(OUT / "out_fmard_all_years_state_crop.csv"))

ROW_RE = re.compile(
    r"^\s*(\d{1,2})\s+([A-Za-z/\.\s]+?)\s+"
    r"([\d.]+|NA)\s+([\d.]+|NA)\s+(-?[\d.]+|NA)\s+"
    r"([\d.]+|NA)\s+([\d.]+|NA)\s+(-?[\d.]+|NA)\s+"
    r"([\d.]+|NA)\s+([\d.]+|NA)\s+(-?[\d.]+|NA)\s*$"
)

# ---------------------------------------------------------------------------
# CONFIG REGISTRY -- one entry per PDF filename.
# Each value is the same (start_page, end_page, metric, crops) block list
# your 2009 script used. Confirm page numbers with 07a_find_fmard_tables.py
# before adding a new year here -- do not assume they match 2009.
# ---------------------------------------------------------------------------
FMARD_CONFIGS = {
    "Agricultural-Performance-Survey-of-2009-Wet-Season-in-Nigeria.pdf": [
        (76, 78, "area_000ha", ["sorghum", "maize", "rice"]),
        (77, 79, "production_000mt", ["sorghum", "maize", "rice"]),
        (80, 82, "area_000ha", ["millet", "cowpea", "groundnut"]),
        (81, None, "production_000mt", ["millet", "cowpea", "groundnut"]),
        (86, 88, "area_000ha", ["melon", "soybean", "cotton"]),
        (87, 89, "production_000mt", ["melon", "soybean", "cotton"]),
    ],
    # "Agricultural-Performance-Survey-of-2010-Wet-Season-in-Nigeria.pdf": [
    #     ... fill in after running 07a_find_fmard_tables.py on the 2010 PDF ...
    # ],
}


def parse_val(s):
    return None if s == "NA" else float(s)


def extract_page_rows(page_text: str):
    """Yield (state_raw, [crop1_yr0, crop1_yr1, crop2_yr0, crop2_yr1, crop3_yr0, crop3_yr1])
    from a table page. Handles line-wrapped state names (e.g. 'Akwa\\nIbom')
    by joining a bare continuation line onto the previous row's state name."""
    lines = page_text.split("\n")
    rows = []
    for line in lines:
        m = ROW_RE.match(line)
        if m:
            state_raw = m.group(2).strip()
            vals = [parse_val(m.group(i)) for i in (3, 4, 6, 7, 9, 10)]
            rows.append([state_raw, vals])
        elif rows and re.match(r"^\s*[A-Za-z]+\s*$", line) and len(line.strip()) < 15:
            rows[-1][0] += " " + line.strip()
    return rows


def get_page_text(pdf, idx):
    return pdf.pages[idx].extract_text() or ""


def process_block(pdf, start_page, end_page, metric, crops, survey_year):
    """survey_year is the LATER of the two years shown in the table
    (e.g. the 2009 report's tables show 2008 and 2009 columns)."""
    records = []
    pages = [start_page] if end_page is None else [start_page, end_page]
    for p in pages:
        text = get_page_text(pdf, p)
        for state_raw, vals in extract_page_rows(text):
            state = normalize_state(state_raw.replace("C/River", "Cross River"))
            if state not in STATES_36_PLUS_FCT:
                continue  # skip Total row / junk
            for i, crop in enumerate(crops):
                v_prev, v_curr = vals[i * 2], vals[i * 2 + 1]
                for year, val in [(survey_year - 1, v_prev), (survey_year, v_curr)]:
                    if val is not None:
                        records.append({
                            "state": state, "crop": crop, "year": year,
                            "metric": metric, "value": val,
                        })
    return records


def survey_year_from_filename(filename: str) -> int:
    m = re.search(r"(19|20)\d{2}", filename)
    if not m:
        raise ValueError(f"Can't infer survey year from filename: {filename}")
    return int(m.group(0))


def parse_one_pdf(pdf_path: Path, table_blocks: list) -> pd.DataFrame:
    survey_year = survey_year_from_filename(pdf_path.name)
    all_records = []
    with pdfplumber.open(pdf_path) as pdf:
        for start, end, metric, crops in table_blocks:
            recs = process_block(pdf, start, end, metric, crops, survey_year)
            print(f"  pages {start}-{end} ({metric}, {crops}): {len(recs)} records")
            all_records.extend(recs)

    df = pd.DataFrame(all_records)
    if df.empty:
        return df
    df["source_file"] = pdf_path.name
    df = df.drop_duplicates(subset=["state", "crop", "year", "metric"])
    return df


def main():
    pdf_files = sorted(PDF_FOLDER.glob("*.pdf"))
    if not pdf_files:
        raise FileNotFoundError(f"No PDFs found in {PDF_FOLDER}")

    all_dfs = []
    skipped = []
    for pdf_path in pdf_files:
        if pdf_path.name not in FMARD_CONFIGS:
            skipped.append(pdf_path.name)
            continue
        print(f"\nParsing {pdf_path.name} ...")
        df = parse_one_pdf(pdf_path, FMARD_CONFIGS[pdf_path.name])
        if df.empty:
            print(f"  ⚠️  0 rows extracted -- config for this file is likely wrong, "
                  f"re-check page numbers with 07a_find_fmard_tables.py")
        else:
            print(f"  -> {len(df)} rows, states={df.state.nunique()}, "
                  f"crops={sorted(df.crop.unique())}")
        all_dfs.append(df)

    if skipped:
        print(f"\n⚠️  Skipped {len(skipped)} PDF(s) with no FMARD_CONFIGS entry "
              f"(layout not yet confirmed):")
        for name in skipped:
            print(f"   - {name}")
        print("   Run 07a_find_fmard_tables.py on each, then add a TABLE_BLOCKS "
              "entry to FMARD_CONFIGS above and re-run this script.")

    if not all_dfs:
        print("\nNo PDFs were parsed (no matching configs). Nothing to write.")
        return

    combined = pd.concat(all_dfs, ignore_index=True)
    combined = combined.sort_values(["year", "state", "crop", "metric"])
    combined.to_csv(OUT_PATH, index=False)

    print(f"\nWrote {len(combined)} total rows to {OUT_PATH}")
    print(f"Years covered: {sorted(combined.year.unique())}")
    print(f"States: {combined.state.nunique()}, Crops: {sorted(combined.crop.unique())}")


if __name__ == "__main__":
    main()