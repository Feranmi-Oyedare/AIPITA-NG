"""
FMARD "Agricultural Performance Survey" reports do NOT use a consistent
table layout/numbering across years (confirmed against 2009-2013 --
table numbers, page positions, and even section titles differ release
to release). Rather than one brittle parser per year, this script finds
the CANDIDATE pages in EVERY report PDF under a folder (recursing into
subfolders) that contain state-level crop area/production tables, so
you can quickly locate them before writing (or adapting) an extraction
script for each specific year.

Usage:
    python 07a_find_fmard_tables.py /path/to/report.pdf        # single file
    python 07a_find_fmard_tables.py /path/to/folder             # whole folder, recursive
"""
import sys
from pathlib import Path

import pdfplumber

MARKERS = [
    "Land Area Cultivated",
    "Production Estimate",
    "Crop Area Cultivated",
    "Estimated Crop Area",
]


def find_candidate_pages(pdf_path: str) -> list:
    hits = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            if any(m in text for m in MARKERS):
                first_line = text.strip().split("\n")[0][:90]
                hits.append((i, first_line))
    return hits


def find_pdf_files(folder: str):
    """Recursively find every .pdf file under `folder`, including subfolders."""
    return sorted(Path(folder).rglob("*.pdf"))


def run_on_folder(folder: str):
    files = find_pdf_files(folder)
    print(f"Found {len(files)} .pdf file(s) under {folder}\n")

    no_hits = []
    errored = []
    for f in files:
        try:
            hits = find_candidate_pages(str(f))
        except Exception as e:
            errored.append((f, str(e)))
            print(f"ERROR {f.relative_to(folder)}: {e}")
            continue

        if not hits:
            no_hits.append(f)
            print(f"--   {f.relative_to(folder)}: 0 candidate pages")
            continue

        print(f"OK   {f.relative_to(folder)}: {len(hits)} candidate page(s)")
        for page_idx, first_line in hits:
            print(f"       page {page_idx:>4} (0-indexed, PDF viewer page {page_idx + 1}): {first_line}")

    print(f"\n{len(files) - len(no_hits) - len(errored)}/{len(files)} file(s) had at least one candidate page.")
    if no_hits:
        print(f"\n{len(no_hits)} file(s) with NO candidate pages found (markers may differ for these years):")
        for f in no_hits:
            print(f"  {f.name}")
    if errored:
        print(f"\n{len(errored)} file(s) errored while opening/reading:")
        for f, reason in errored:
            print(f"  {f.name}: {reason}")


def run_on_file(path: str):
    hits = find_candidate_pages(path)
    print(f"{len(hits)} candidate pages found in {path}\n")
    for page_idx, first_line in hits:
        print(f"  page {page_idx:>4} (0-indexed, so PDF viewer page {page_idx + 1}): {first_line}")


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    if not arg:
        print("Usage:")
        print("  python 07a_find_fmard_tables.py /path/to/report.pdf   (single file)")
        print("  python 07a_find_fmard_tables.py /path/to/folder        (whole folder, recursive)")
        sys.exit(1)

    p = Path(arg)
    if p.is_dir():
        run_on_folder(arg)
    elif p.is_file():
        run_on_file(arg)
    else:
        print(f"Path not found: {arg}")
        sys.exit(1)