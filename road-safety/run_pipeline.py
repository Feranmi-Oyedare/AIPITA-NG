"""Build the Nigeria road-fatality master panel from your downloaded files.

Usage (from this folder):
    python run_pipeline.py --data data        (or the full path of your downloads folder)
Optional:
    --out  folder for results (default: ./output)

The script searches --data and all its sub-folders, unzips ZIP files, recognises each file
and builds everything. Folder names and layout do not matter.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import pandas as pd

from pipeline import acled, calendar_features, discover, fuel, gee, master, nbs_road, population
from pipeline.common import Log


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, help="folder that contains all your downloads")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "output"), help="output folder")
    args = ap.parse_args()
    data, out = Path(args.data).expanduser().resolve(), Path(args.out).expanduser().resolve()
    if not data.is_dir():
        sys.exit(f"Data folder not found: {data}")
    out.mkdir(parents=True, exist_ok=True)
    log = Log()
    t0 = time.time()

    log("\n[1/8] Finding files")
    inv = discover.discover(data, out, log)
    files = {k: [Path(p) for p in g.path] for k, g in inv.groupby("kind")}

    log("\n[2/8] Calendar features")
    cal = calendar_features.build(out, log)

    log("\n[3/8] Earth Engine satellite data")
    cov, wp = gee.build(files, out, log)

    log("\n[4/8] NBS road transport (crashes & causes)")
    crash, cause = nbs_road.build(files.get("road_transport", []), out, log)

    log("\n[5/8] Population")
    pop = population.build(files.get("population_pdf", []), files.get("population_xlsx", []), wp, out, log)

    log("\n[6/8] ACLED conflict data")
    ac = acled.build(files.get("acled", []), out, log)

    log("\n[7/8] Petrol prices")
    fu = fuel.build(files.get("fuel_pms", []), out, log)

    log("\n[8/8] Master panel")
    master.build({"crash": crash, "cause": cause, "cov": cov, "cal": cal, "pop": pop, "acled": ac, "fuel": fu},
                 out, log)
    log(f"\nDone in {time.time() - t0:.0f}s. Results in: {out}")
    log("Open master_panel.xlsx (start with the Coverage tab). Full log: pipeline_log.txt")
    log.save(out / "pipeline_log.txt")


if __name__ == "__main__":
    main()
