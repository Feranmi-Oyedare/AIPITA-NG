"""
Single dispatcher for FMARD Agricultural Performance Survey PDFs, 2009-2024
(and presumably beyond). Two known table formats exist, and NEITHER needs a
hardcoded per-file page-number config -- both are detected automatically by
table-title wording:

STRATEGY A -- "combined" format (confirmed 2009-2013):
    Multi-crop tables, e.g. "Table 3.12.9: Estimated Crop Area Cultivated,
    Crop Production and Yield for Sorghum, Maize and Rice Crops...". Each
    table lists 2-3 crops together, split across 1-2 PDF pages. Crop names
    and count are parsed directly out of the title text, so this adapts to
    however many crops a given title lists rather than assuming 3.

STRATEGY B -- "per-crop" format (confirmed 2020, 2024):
    One table per crop, e.g. "Table 12.1: Land Area and Production
    Estimates for Rice". Auto-detects unit scale (values in thousands vs.
    raw, via the "'000)" marker -- FMARD uses a Unicode curly quote here,
    not a straight apostrophe) and column count (6 vs. 8, i.e. whether
    %change columns are present) per table.

For each PDF, the dispatcher tries Strategy B first (cheap to check), then
Strategy A if B finds nothing, then gives up and reports the file as
UNRECOGNIZED rather than guessing -- unrecognized files need a human to
look at them and possibly add a new strategy, not silent mis-parsing.

Usage:
    python 07_parse_fmard.py /path/to/fmard_folder
    python 07_parse_fmard.py /path/to/fmard_folder --out fmard_all_years.csv
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import argparse
import re
from pathlib import Path

import pdfplumber
import pandas as pd
from state_mapping import normalize_state, STATES_36_PLUS_FCT

STATE_SET = set(STATES_36_PLUS_FCT)

# Only files whose filename year falls in this inclusive range are processed;
# others are skipped with a warning rather than guessed at. Adjust if you find
# reports outside this window.
YEAR_RANGE = (2009, 2024)

# FMARD spells some crops differently across report years (confirmed
# 2020 vs 2024) -- without this, the same crop fragments into separate
# categories and silently understates its true concentration/coverage.
CROP_ALIASES = {
    "beniseed": "sesame",
    "benniseed": "sesame",
    "okro": "okra",
    "okra": "okra",
}


def normalize_crop(crop: str) -> str:
    crop = crop.strip().lower()
    # FMARD splits a crop across multiple tables when its state list is too
    # long for one page (confirmed 2023: "Rice (cont.)" is a continuation of
    # "Rice" with more states, NOT a different crop). Strip that annotation
    # before dedup/normalization, or these silently fragment into a separate
    # crop and understate totals for the base crop.
    crop = CONT_SUFFIX_RE.sub("", crop).strip()
    return CROP_ALIASES.get(crop, crop)


# Matches "(cont.)", "(cont'd)", "(Cont'd.)", "(continued)" etc. at the end
# of a crop name pulled from a table title.
CONT_SUFFIX_RE = re.compile(r"\(\s*cont(?:inued|'?d)?\.?\s*\)\s*$", re.IGNORECASE)


def survey_year_from_filename(filename: str) -> int:
    m = re.search(r"(19|20)\d{2}", filename)
    if not m:
        raise ValueError(f"Can't infer survey year from filename: {filename}")
    return int(m.group(0))


# =====================================================================
# STRATEGY B -- per-crop tables (2020, 2024, ...)
# =====================================================================
TABLE_TITLE_RE_B = re.compile(
    r"Table\s+[\d.]+:\s*Land Area and Production (?:Output|Estimates)\s+for\s+(.+)",
    re.IGNORECASE
)
NUM = r"(-?[\d,]+\.?\d*|NA)"
ROW_RE_8 = re.compile(rf"^\s*([A-Za-z/\.\s]+?)\s+{NUM}\s+{NUM}\s+{NUM}\s+{NUM}\s+{NUM}\s+{NUM}\s+{NUM}\s+{NUM}\s*$")
ROW_RE_6 = re.compile(rf"^\s*([A-Za-z/\.\s]+?)\s+{NUM}\s+{NUM}\s+{NUM}\s+{NUM}\s+{NUM}\s+{NUM}\s*$")
STOP_WORDS_B = {"national", "total", "average", "source"}


def parse_num(s):
    if s is None or s.strip().upper() == "NA":
        return None
    return float(s.replace(",", ""))


def find_crop_tables(lines):
    hits = []
    for i, line in enumerate(lines):
        m = TABLE_TITLE_RE_B.search(line)
        if m:
            crop = m.group(1).strip().rstrip(".").lower().split("/")[0].strip()
            crop = normalize_crop(crop)
            hits.append((i, crop))
    return hits


def detect_unit_scale(lines, start_idx, lookahead=3):
    for line in lines[start_idx:start_idx + lookahead]:
        if "000)" in line:
            return 1000.0
    return 1.0


def parse_crop_table_B(lines, start_idx, end_idx, crop, scale, prev_year, curr_year, source_file):
    records = []
    for line in lines[start_idx:end_idx]:
        stripped = line.strip()
        if not stripped:
            continue
        first_word = stripped.split()[0].lower().strip(":")
        if first_word in STOP_WORDS_B:
            continue
        m8 = ROW_RE_8.match(line)
        m = m8 or ROW_RE_6.match(line)
        if not m:
            continue
        state = normalize_state(m.group(1).strip())
        if state not in STATE_SET:
            continue
        vals = [parse_num(g) for g in m.groups()[1:]]
        if m8:
            area_prev, area_curr, _, prod_prev, prod_curr, _, _, _ = vals
        else:
            area_prev, area_curr, prod_prev, prod_curr, _, _ = vals
        for year, area_val, prod_val in [(prev_year, area_prev, prod_prev),
                                          (curr_year, area_curr, prod_curr)]:
            if area_val is not None:
                records.append({"state": state, "crop": crop, "year": year,
                                 "metric": "area_ha", "value": area_val * scale,
                                 "source_file": source_file, "strategy": "B_per_crop"})
            if prod_val is not None:
                records.append({"state": state, "crop": crop, "year": year,
                                 "metric": "production_mt", "value": prod_val * scale,
                                 "source_file": source_file, "strategy": "B_per_crop"})
    return records


def try_strategy_B(all_lines, survey_year, source_file):
    tables = find_crop_tables(all_lines)
    if not tables:
        return []
    prev_year, curr_year = survey_year - 1, survey_year
    records = []
    for idx, (start_idx, crop) in enumerate(tables):
        end_idx = tables[idx + 1][0] if idx + 1 < len(tables) else len(all_lines)
        scale = detect_unit_scale(all_lines, start_idx)
        recs = parse_crop_table_B(all_lines, start_idx, end_idx, crop, scale,
                                   prev_year, curr_year, source_file)
        n_states = len(set(r["state"] for r in recs))
        flag = "  <-- LOW, check this table" if n_states < 5 else ""
        print(f"    [B] {crop:20s}: {len(recs)} values, {n_states} states, scale={scale:.0f}x{flag}")
        records.extend(recs)
    return records


# =====================================================================
# STRATEGY A -- combined multi-crop tables (2009-2013)
# =====================================================================
TABLE_TITLE_RE_A = re.compile(
    r"Table\s+[\d.]+:?\s*(?:Estimated\s+)?(?:Land Area Cultivated|Crop Area Cultivated)"
    r"(?:,\s*Crop Production and Yield)?\s+for\s+(.+?)(?:\s+Crops?)?[.:]?\s*$",
    re.IGNORECASE
)
PRODUCTION_TITLE_RE_A = re.compile(
    r"Table\s+[\d.]+:?\s*Production\s+Estimates?\s+for\s+(.+?)(?:\s+Crops?)?[.:]?\s*$",
    re.IGNORECASE
)
KNOWN_CROPS = [
    "sorghum", "maize", "rice", "millet", "cowpea", "groundnut",
    "cassava", "cocoyam", "yam", "melon", "soybean", "cotton",
    "sesame", "sugarcane", "ginger", "beniseed", "benniseed", "wheat", "beans",
]
STOP_WORDS_A = {"national", "total", "average", "source"}


def classify_title_A(line):
    m = TABLE_TITLE_RE_A.search(line)
    metric = None
    crop_text = None
    if m:
        metric = "area_000ha"
        crop_text = m.group(1)
    else:
        m2 = PRODUCTION_TITLE_RE_A.search(line)
        if m2:
            metric = "production_000mt"
            crop_text = m2.group(1)
    if not crop_text:
        return None, []
    lower = crop_text.lower()
    found = [(lower.find(c), c) for c in KNOWN_CROPS if lower.find(c) != -1]
    found.sort()
    crops = [normalize_crop(c) for _, c in found]
    return metric, crops


def build_row_regex_A(n_crops):
    crop_group = rf"\s+{NUM}\s+{NUM}\s+{NUM}"  # value, value, %change
    return re.compile(r"^\s*(\d{1,2})\s+([A-Za-z/\.\s]+?)" + (crop_group * n_crops) + r"\s*$")


def find_tables_A(lines):
    hits = []
    for i, line in enumerate(lines):
        metric, crops = classify_title_A(line)
        if metric and crops:
            hits.append((i, metric, crops))
    return hits


def group_continuation_A(hits):
    groups = []
    current = None
    for idx, metric, crops in hits:
        key = (metric, tuple(crops))
        if current and current["key"] == key and idx <= current["last_idx"] + 60:
            current["idxs"].append(idx)
            current["last_idx"] = idx
        else:
            current = {"key": key, "idxs": [idx], "last_idx": idx, "metric": metric, "crops": crops}
            groups.append(current)
    return groups


def parse_rows_A(lines, start, end, n_crops):
    row_re = build_row_regex_A(n_crops)
    rows, i = [], start
    while i < end:
        line = lines[i]
        m = row_re.match(line)
        if m:
            state_raw = m.group(2).strip()
            vals = [parse_num(v) for v in m.groups()[2:]]
            rows.append((state_raw, vals))
        elif rows and re.match(r"^\s*[A-Za-z]+\s*$", line) and len(line.strip()) < 15:
            prev_state, prev_vals = rows[-1]
            rows[-1] = (prev_state + " " + line.strip(), prev_vals)
        i += 1
    return rows


# Old parser (07_parse_fmard.py) metric names -> this dispatcher's schema.
# The old-style metrics are expressed in thousands (area_000ha/production_000mt);
# Strategy B's are raw units (area_ha/production_mt). Harmonizing here so a
# merged CSV is consistently in raw ha/mt regardless of which strategy produced
# a given row.
METRIC_RENAME_A = {"area_000ha": "area_ha", "production_000mt": "production_mt"}
UNIT_SCALE_A = 1000.0


def try_strategy_A(all_lines, survey_year, source_file):
    hits = find_tables_A(all_lines)
    if not hits:
        return []
    groups = group_continuation_A(hits)
    prev_year, curr_year = survey_year - 1, survey_year

    # Bound each table's row-window at the START OF THE NEXT TABLE TITLE
    # ANYWHERE IN THE DOCUMENT -- not a flat start_idx+60 window. FMARD
    # always follows an area table immediately with its matching production
    # table for the same crops; a flat window pulls the next table's rows
    # into the current one (and mislabels them), since parse_rows_A doesn't
    # know which table a row-shaped line actually belongs to. A generous
    # absolute cap is kept as a fallback only in case a title is missed.
    all_title_idxs = sorted(idx for idx, _, _ in hits)
    ABSOLUTE_CAP = 200

    def next_boundary(start_idx):
        for t in all_title_idxs:
            if t > start_idx:
                return min(t, start_idx + ABSOLUTE_CAP)
        return min(len(all_lines), start_idx + ABSOLUTE_CAP)

    records = []
    for g in groups:
        crops, metric = g["crops"], g["metric"]
        n_crops = len(crops)
        for start_idx in g["idxs"]:
            end_idx = next_boundary(start_idx)
            rows = parse_rows_A(all_lines, start_idx + 1, end_idx, n_crops)
            new_metric = METRIC_RENAME_A.get(metric, metric)
            n_states_matched = 0
            block_records = []
            for state_raw, vals in rows:
                if len(vals) != n_crops * 3:
                    continue
                state = normalize_state(state_raw)
                if state not in STATE_SET:
                    continue
                n_states_matched += 1
                for i, crop in enumerate(crops):
                    v_prev, v_curr = vals[i * 3], vals[i * 3 + 1]  # skip %change
                    for year, val in [(prev_year, v_prev), (curr_year, v_curr)]:
                        if val is not None:
                            if metric in METRIC_RENAME_A:
                                val = val * UNIT_SCALE_A
                            block_records.append({"state": state, "crop": crop, "year": year,
                                                   "metric": new_metric,
                                                   "value": val, "source_file": source_file,
                                                   "strategy": "A_combined"})
            flag = "  <-- LOW, check row formatting for this table" if n_states_matched < 5 else ""
            print(f"    [A] {'+'.join(crops):30s} ({new_metric}): "
                  f"{len(rows)} row(s) seen, {n_states_matched} state(s) matched, "
                  f"{len(block_records)} values{flag}")
            records.extend(block_records)
    return records


# =====================================================================
# DISPATCHER
# =====================================================================
def process_pdf(path: Path):
    survey_year = survey_year_from_filename(path.name)
    if not (YEAR_RANGE[0] <= survey_year <= YEAR_RANGE[1]):
        print(f"  skipping -- inferred year {survey_year} outside {YEAR_RANGE[0]}-{YEAR_RANGE[1]}")
        return [], "skipped_year"

    all_lines = []
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            all_lines.extend(text.split("\n"))

    records = try_strategy_B(all_lines, survey_year, path.name)
    if records:
        print(f"  Strategy B (per-crop) matched: {len(records)} values, "
              f"crops={sorted(set(r['crop'] for r in records))}")
        return records, "B_per_crop"

    records = try_strategy_A(all_lines, survey_year, path.name)
    if records:
        print(f"  Strategy A (combined) matched: {len(records)} values, "
              f"crops={sorted(set(r['crop'] for r in records))}")
        return records, "A_combined"

    print(f"  UNRECOGNIZED -- neither strategy matched a table in this file")
    diagnose_unrecognized(all_lines)
    return [], None


# Loose marker phrases known to appear on FMARD table pages across different
# years/wordings (from 07a_find_fmard_tables.py). If a file is UNRECOGNIZED,
# checking for these tells you whether the file has table-like pages at all
# (title wording just differs from what TABLE_TITLE_RE_A/B expect -- update
# those regexes) versus genuinely lacking them (different document, scanned
# image-only PDF, or a real structural change worth a Strategy C).
DIAGNOSTIC_MARKERS = [
    "Land Area Cultivated",
    "Production Estimate",
    "Crop Area Cultivated",
    "Estimated Crop Area",
    "Land Area and Production",
]


def diagnose_unrecognized(all_lines, max_hits=6):
    hits = []
    for line in all_lines:
        stripped = line.strip()
        if not stripped:
            continue
        if any(marker.lower() in stripped.lower() for marker in DIAGNOSTIC_MARKERS):
            hits.append(stripped)

    if not hits:
        print(f"    no table-like marker text found at all -- may be a scanned/"
              f"image-only PDF (extract_text() returning little/nothing), or a "
              f"genuinely different report structure")
        return

    print(f"    found {len(hits)} line(s) with table-like marker text, but they "
          f"didn't match TABLE_TITLE_RE_A/B -- likely a wording variant. "
          f"Sample (up to {max_hits}):")
    seen = set()
    shown = 0
    for h in hits:
        if h in seen:
            continue
        seen.add(h)
        print(f"      {h[:110]}")
        shown += 1
        if shown >= max_hits:
            break


def find_pdf_files(folder: str):
    return sorted(Path(folder).rglob("*.pdf"))


def main(folder: str, out_path: str, manifest_out: str):
    files = find_pdf_files(folder)
    print(f"Found {len(files)} PDF(s) under {folder}\n")

    all_records = []
    manifest = []
    for f in files:
        print(f"{f.name}:")
        try:
            records, strategy = process_pdf(f)
            all_records.extend(records)
            status = strategy if strategy else "unrecognized"
            manifest.append({"file": f.name, "status": status, "n_records": len(records)})
        except Exception as e:
            print(f"  ERROR: {e}")
            manifest.append({"file": f.name, "status": "error", "n_records": 0})
        print()

    manifest_df = pd.DataFrame(manifest)
    if manifest_out:
        manifest_df.to_csv(manifest_out, index=False)
        print(f"Wrote manifest ({len(manifest_df)} files) to {manifest_out}")
    print(manifest_df["status"].value_counts().to_string())
    print()

    if not all_records:
        print("No records extracted from any file.")
        return

    df = pd.DataFrame(all_records)
    df = df.drop_duplicates(subset=["state", "crop", "year", "metric"])
    df = df.sort_values(["year", "state", "crop", "metric"])
    df.to_csv(out_path, index=False)

    print("=" * 60)
    print(f"Wrote {len(df)} rows to {out_path}")
    print(f"Years covered: {sorted(df.year.unique())}")
    print(f"States: {df.state.nunique()}, Crops: {sorted(df.crop.unique())}")
    print(f"\nRows per (year, strategy) -- sanity check coverage per file:")
    print(df.groupby(["year", "strategy"]).size().to_string())

    unrecognized = manifest_df.loc[manifest_df["status"] == "unrecognized", "file"].tolist()
    if unrecognized:
        print(f"\n{len(unrecognized)} file(s) UNRECOGNIZED (neither strategy matched):")
        for name in unrecognized:
            print(f"  {name}")
        print("These need manual inspection -- may be a third table format,")
        print("a scanned/image-only PDF, or a non-APS document in the folder.")

    errored = manifest_df.loc[manifest_df["status"] == "error", "file"].tolist()
    if errored:
        print(f"\n{len(errored)} file(s) ERRORED while processing:")
        for name in errored:
            print(f"  {name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", help="Folder to scan recursively for FMARD PDFs")
    parser.add_argument("--out", default=str(OUT / "fmard_all_years.csv"))
    parser.add_argument("--manifest-out", default=str(OUT / "fmard_dispatcher_manifest.csv"),
                         help="Per-file status manifest (B_per_crop/A_combined/"
                              "unrecognized/skipped_year/error)")
    args = parser.parse_args()
    main(args.folder, args.out, args.manifest_out)
