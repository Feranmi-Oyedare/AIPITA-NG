#!/usr/bin/env python3
"""
Extract the key road-safety INDICATORS for Nigeria from the OECD/ITF IRTAD
"Road Safety Annual Report" PDFs (2015-2018 editions) and merge them into
one JSON + one CSV, one row/object per year.

Indicators extracted per year:
    fatalities_latest_year          (int, e.g. 2014)
    fatalities_latest_year_count    (int, road fatalities reported that year)
    fatalities_prior_year_count     (int, road fatalities reported the year before)
    bac_limit_general_g_l           (float, max legal blood alcohol content)
    speeding_pct_fatal_crashes      (int, % of fatal crashes attributed to speeding)
    drink_driving_pct_fatal_crashes (int, % of fatal crashes attributed to drink-driving)
    drugs_pct_fatal_crashes         (int, % of fatal crashes attributed to drugs)
    phone_pct_fatal_crashes         (float, % of fatal crashes attributed to phone use)
    fatigue_pct_fatal_crashes       (int, % of fatal crashes attributed to fatigue)
    seatbelt_front_pct              (int, % front-seat seatbelt compliance)
    helmet_wearing_pct              (int, % helmet compliance, motorised 2-wheelers)
    lead_agency                     (str, national road-safety lead agency)

WHY CHAPTER-LOCATION LOGIC IS NEEDED:
Each yearly PDF is the *full* multi-country IRTAD report (~40 countries,
~500 pages) - Nigeria is one chapter inside it, and its chapter number
shifts year to year as countries join/leave the report (it's Chapter 29 in
2015 - do not assume this holds in other years). So the script locates the
Nigeria chapter in each PDF by its running header ("NN.   NIGERIA", printed
on every page of the chapter) rather than a fixed page number.

USAGE:
    # A folder of PDFs (the report year is read from each file name):
    python scripts/extract_oecd_indicators.py data/raw/oecd_irtad --out-dir data/processed

    # Or explicit '<pdf> <year>' pairs:
    python scripts/extract_oecd_indicators.py a.pdf 2015 b.pdf 2016 --out-dir data/processed

OUTPUTS (in --out-dir, default data/processed):
    oecd_nigeria_indicators.json   - {"indicators": {"2015": {...}, ...}}
    oecd_nigeria_indicators.csv    - one row per indicator, one column per report year

DEPENDENCY: this script uses `pymupdf` (pure Python, no system tools needed,
    and much faster than pypdf on PDFs with complex embedded fonts).
    pip install pymupdf

CAVEAT: the regexes below were derived from the 2015 edition's exact
wording. If a later year phrases a sentence differently, that field will
come back as None/null for that year and a warning is printed - check the
warning, open that year's chapter text, and adjust the matching regex in
parse_indicators() rather than trusting a silent gap.
"""

import csv
import json
import re
import sys
from pathlib import Path

COUNTRY = "Nigeria"
COUNTRY_UPPER = COUNTRY.upper()

INDICATOR_KEYS = [
    "fatalities_latest_year",
    "fatalities_latest_year_count",
    "fatalities_prior_year_count",
    "bac_limit_general_g_l",
    "speeding_pct_fatal_crashes",
    "drink_driving_pct_fatal_crashes",
    "drugs_pct_fatal_crashes",
    "phone_pct_fatal_crashes",
    "fatigue_pct_fatal_crashes",
    "seatbelt_front_pct",
    "helmet_wearing_pct",
    "lead_agency",
]

# ---------------------------------------------------------------------------
# 1. Locate the Nigeria chapter inside the full multi-country PDF
# ---------------------------------------------------------------------------

def find_chapter_pages(pdf_path: str) -> tuple[int, int]:
    """Returns (first_page, last_page), 1-indexed, inclusive."""
    import pymupdf
    doc = pymupdf.open(pdf_path)

    title_page = None
    running_header_re = re.compile(rf"\d+\.\s*{COUNTRY_UPPER}\b")
    title_re_chapter = re.compile(r"Chapter\s+\d+")
    title_re_country = re.compile(rf"^\s*{COUNTRY}\s*$", re.MULTILINE)

    pages_with_header = []
    for i, page in enumerate(doc):
        p = i + 1  # 1-indexed
        text = page.get_text()
        if title_page is None and title_re_chapter.search(text) and title_re_country.search(text):
            title_page = p
        if running_header_re.search(text):
            pages_with_header.append(p)
    doc.close()

    if not pages_with_header:
        raise RuntimeError(
            f"Could not find any '{COUNTRY_UPPER}' running header in {pdf_path}. "
            "The chapter header format may differ in this edition - inspect manually."
        )

    first = title_page if title_page is not None else min(pages_with_header)
    last = max(pages_with_header)
    return first, last


def extract_raw_text(pdf_path: str, first: int, last: int) -> str:
    import pymupdf
    doc = pymupdf.open(pdf_path)
    text = "\n".join(doc[i].get_text() for i in range(first - 1, last))
    doc.close()
    return text


# ---------------------------------------------------------------------------
# 2. Split into just the two sub-sections the indicators are pulled from
#    (kept minimal on purpose - this script only cares about indicators)
# ---------------------------------------------------------------------------

SECTION_HEADERS = [
    ("recent_data",         [r"^\s*Most recent safety data\s*$"]),
    ("behaviour",           [r"^\s*Recent trends in road user behaviour\s*$"]),
    ("management_strategy", [r"^\s*National road safety strat"]),
    # trailing boundary marker so 'management_strategy' doesn't run to EOF
    ("_end",                [r"^\s*Recent safety measures"]),
]


def split_sections(raw_text: str) -> dict:
    combined_pattern = []
    for key, alts in SECTION_HEADERS:
        pat = "|".join(alts)
        combined_pattern.append(f"(?P<{key}>{pat})")
    combined_re = re.compile("|".join(combined_pattern), re.MULTILINE)

    matches = list(combined_re.finditer(raw_text))
    sections = {}
    for i, m in enumerate(matches):
        key = m.lastgroup
        if key == "_end":
            continue
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(raw_text)
        sections[key] = raw_text[start:end]

    expected = {k for k, _ in SECTION_HEADERS if k != "_end"}
    missing = expected - set(sections.keys())
    if missing:
        print(f"  WARNING: section header(s) not found, check wording for this year: {sorted(missing)}", file=sys.stderr)
    return sections


# ---------------------------------------------------------------------------
# 3. Indicator regexes (best-effort against 2015's prose - verify per year)
# ---------------------------------------------------------------------------

def normalize_ws(text: str) -> str:
    """Collapse newlines/whitespace and rejoin words split by a line-break
    hyphen (e.g. 'helmet-\\n  wearing' -> 'helmet-wearing') so multi-line
    PDF prose matches single-line regexes below."""
    text = re.sub(r"-\s*\n\s*", "-", text)
    text = re.sub(r"\s+", " ", text)
    return text


# Each indicator has a list of patterns, because the wording changes between
# editions (e.g. 'motorised two-wheelers' in 2015 vs 'PTWs' in 2016-17).
PATTERNS = {
    "bac_limit_general_g_l": ([r"authorised blood alcohol content \(BAC\) is\s*([\d.]+)\s*g/l"], float),
    "speeding_pct_fatal_crashes": ([r"speed was the main contributing factor in\s*([\d.]+)%"], float),
    "drink_driving_pct_fatal_crashes": ([r"around\s*([\d.]+)%\s*of fatal crashes are due to drink driving"], float),
    "drugs_pct_fatal_crashes": ([r"consumption of drugs was responsible\s*for\s*([\d.]+)%"], float),
    "phone_pct_fatal_crashes": ([r"mobile phones while driving was a contributing factor in\s*([\d.]+)%",
                                 r"([\d.]+)%\s*of fatal crashes were caused by the use of a phone"], float),
    "fatigue_pct_fatal_crashes": ([r"fatigue was the main contributing factor in\s*([\d.]+)%"], float),
    "seatbelt_front_pct": ([r"According to FRSC,?\s*(\d+)%\s*of front[- ]seat passengers",
                            r"(\d+)%\s*of (?:front[- ]seat passengers|drivers) wear"], float),
    "helmet_wearing_pct": ([r"helmet-wearing rate by riders of (?:motorised two-wheelers|PTWs|powered two-wheelers)"
                            r"\s*is\s*(?:estimated at\s*)?(\d+)%"], float),
}

# 'In 2013, on the network covered by FRSC, there were 6 450 reported road fatalities'
# 'In 2015, FRSC reported 5 440 road fatalities' / 'In 2014, 5 996 road fatalities were reported'
FATALITY_RE = re.compile(
    r"[Ii]n (\d{4}),?\s*(?:on the network covered by FRSC,\s*there were|(?:the\s*)?FRSC reported|Nigeria recorded)?"
    r"\s*(\d[\d  ]{2,6}?)\s*(?:reported\s*)?(?:road\s*)?fatalities")


def to_int(num_text):
    return int(re.sub(r"[\s ]", "", num_text))


def parse_indicators(sections: dict, full_text: str) -> dict:
    recent = normalize_ws(sections.get("recent_data", ""))
    behaviour = normalize_ws(sections.get("behaviour", ""))

    ind = {}
    # Fatalities: collect every 'In YYYY ... N fatalities' statement; keep the
    # latest year and the year before it.
    by_year = {}
    for m in FATALITY_RE.finditer(recent):
        by_year.setdefault(int(m.group(1)), to_int(m.group(2)))
    latest = max(by_year) if by_year else None
    ind["fatalities_latest_year"] = latest
    ind["fatalities_latest_year_count"] = by_year.get(latest)
    ind["fatalities_prior_year_count"] = by_year.get(latest - 1) if latest else None

    for key, (patterns, cast) in PATTERNS.items():
        ind[key] = None
        for pat in patterns:
            m = re.search(pat, behaviour)
            if m:
                ind[key] = cast(m.group(1))
                break

    ind["lead_agency"] = ("Federal Road Safety Corps (FRSC)"
                          if "Federal Road Safety Corps" in normalize_ws(full_text) else None)

    missing = [k for k in INDICATOR_KEYS if ind.get(k) is None]
    if missing:
        print(f"  WARNING: not found in this edition, check the chapter text: {missing}", file=sys.stderr)
    return ind


# ---------------------------------------------------------------------------
# 4. Per-year pipeline + merge
# ---------------------------------------------------------------------------

def process_year(pdf_path: str, year: int) -> dict:
    print(f"Processing {year}: {pdf_path}")
    first, last = find_chapter_pages(pdf_path)
    print(f"  Nigeria chapter located at PDF pages {first}-{last}")
    raw = extract_raw_text(pdf_path, first, last)
    sections = split_sections(raw)
    return parse_indicators(sections, raw)


def discover_pdfs_in_folder(folder: str) -> list[tuple[str, int]]:
    """Find every .pdf in folder, infer its year from a 4-digit number
    (19xx/20xx) in the filename, and return (path, year) pairs sorted by
    year. Raises if a PDF's year can't be inferred - rename it or fall back
    to the explicit pdf/year pairs usage instead."""
    folder_path = Path(folder)
    pdfs = sorted(folder_path.glob("*.pdf")) + sorted(folder_path.glob("*.PDF"))
    pdfs = sorted(set(pdfs))
    if not pdfs:
        raise RuntimeError(f"No .pdf files found in {folder}")

    year_re = re.compile(r"(19|20)\d{2}")
    pairs = []
    for pdf in pdfs:
        m = year_re.search(pdf.stem)
        if not m:
            raise RuntimeError(
                f"Could not infer a year from filename '{pdf.name}' (no 4-digit "
                f"19xx/20xx found). Rename it to include the year, or run with "
                f"explicit '<pdf_path> <year>' pairs instead."
            )
        pairs.append((str(pdf), int(m.group(0))))

    pairs.sort(key=lambda pair: pair[1])
    return pairs


def main():
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        print("Missing dependency 'pymupdf'. Install it with:\n    pip install pymupdf", file=sys.stderr)
        sys.exit(1)

    args = sys.argv[1:]
    out_dir = Path("data/processed")
    if "--out-dir" in args:
        i = args.index("--out-dir")
        out_dir = Path(args[i + 1])
        args = args[:i] + args[i + 2:]
    if not args:
        print(__doc__)
        sys.exit(1)

    # Mode 1: a single argument that is a folder -> auto-discover PDFs + years
    if len(args) == 1 and Path(args[0]).is_dir():
        pairs = discover_pdfs_in_folder(args[0])
        print(f"Found {len(pairs)} PDF(s) in {args[0]}:")
        for pdf_path, year in pairs:
            print(f"  {year}: {Path(pdf_path).name}")
    # Mode 2: explicit '<pdf_path> <year>' pairs
    elif len(args) % 2 == 0:
        pairs = [(args[i], int(args[i + 1])) for i in range(0, len(args), 2)]
    else:
        print(__doc__)
        sys.exit(1)

    results = {}
    for pdf_path, year in pairs:
        if not Path(pdf_path).exists():
            print(f"SKIP: {pdf_path} not found on disk.", file=sys.stderr)
            continue
        try:
            results[str(year)] = process_year(pdf_path, year)
        except RuntimeError as e:
            # e.g. the 2018 file is the 74-page summary edition with no country chapters
            print(f"SKIP {year}: {e}", file=sys.stderr)

    if not results:
        print("No PDFs were processed - nothing to write.", file=sys.stderr)
        sys.exit(1)

    out_dir.mkdir(parents=True, exist_ok=True)

    json_path = out_dir / "oecd_nigeria_indicators.json"
    with open(json_path, "w") as f:
        json.dump({"indicators": results}, f, indent=2, ensure_ascii=False)
    print(f"Wrote {json_path}")

    csv_path = out_dir / "oecd_nigeria_indicators.csv"
    with open(csv_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["indicator"] + list(results.keys()))
        for key in INDICATOR_KEYS:
            writer.writerow([key] + [results[y].get(key, "") for y in results])
    print(f"Wrote {csv_path}")


if __name__ == "__main__":
    main()