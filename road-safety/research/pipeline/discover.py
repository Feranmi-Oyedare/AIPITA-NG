"""Find every downloaded file under the data folder, unzip ZIPs, and sort files by type.

Folder names do not matter: files are recognised from their names (and, for NBS road
transport Excel files, their contents). Identical copies of a file are used once.
"""
from __future__ import annotations

import hashlib
import re
import zipfile
from pathlib import Path

import pandas as pd

GEE = {"chirps_state_month": "gee_chirps", "viirs_state_month": "gee_viirs", "era5_state_month": "gee_era5",
       "worldpop_gp_state_year": "gee_worldpop_gp", "worldpop_state_year": "gee_worldpop"}
UNZIP_DIR = "_unzipped"


RELEVANT_ZIP = re.compile(r"road|transport|pms|fuel|petrol|demographic|acled|chirps|viirs|era5|worldpop", re.I)


def unzip_all(root: Path, log):
    for z in sorted(root.rglob("*.zip")):
        if UNZIP_DIR in z.parts or not z.is_file():      # a folder named *.zip is not a ZIP
            continue
        if not RELEVANT_ZIP.search(z.name):
            log(f"  skipped unrelated ZIP: {z.name}")
            continue
        dest = z.parent / UNZIP_DIR / z.stem
        if dest.exists() and any(dest.iterdir()):
            continue
        dest.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(z) as f:
                f.extractall(dest)
            log(f"  unzipped {z.name}")
        except zipfile.BadZipFile:
            log.warn(f"{z.name} is not a valid ZIP - re-download it")


def classify(p: Path) -> str:
    n = p.name.lower()
    stem = p.stem.lower()
    if p.suffix.lower() == ".csv":
        for key in sorted(GEE, key=len, reverse=True):         # longest first: worldpop_gp before worldpop
            if key in stem:
                return GEE[key]
        if "acled" in n:
            return "acled"
        return "unknown"
    if p.suffix.lower() not in (".xlsx", ".xls", ".pdf"):
        return "ignore"
    if "demographic" in n:
        return "population_pdf" if p.suffix.lower() == ".pdf" else "population_xlsx"
    if "road" in n and "transport" in n:
        return "road_transport"
    if re.search(r"(pms|fuel|petrol)", n) and "road" not in n:
        return "fuel_pms"
    return "unknown"


def md5(p: Path) -> str:
    h = hashlib.md5()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def discover(root: Path, out: Path, log) -> pd.DataFrame:
    log(f"Scanning {root}")
    unzip_all(root, log)
    rows, seen = [], {}
    for p in sorted(root.rglob("*")):
        if not p.is_file() or out in p.parents or p.name.startswith(("~$", ".")):
            continue
        kind = classify(p)
        if kind == "ignore":
            continue
        h = md5(p)
        dup = seen.get(h)
        seen.setdefault(h, p)
        rows.append({"kind": kind, "file": p.name, "path": str(p), "duplicate_of": str(dup) if dup else ""})
    inv = pd.DataFrame(rows, columns=["kind", "file", "path", "duplicate_of"])
    inv.to_csv(out / "inventory.csv", index=False)
    use = inv[inv.duplicate_of == ""]
    log("Files found (duplicates ignored):")
    for k, g in use.groupby("kind"):
        log(f"  {k:18s} {len(g):3d}")
    unk = use[use.kind == "unknown"]
    if len(unk):
        log.warn("files not recognised (skipped): " + ", ".join(unk.file))
    return use
