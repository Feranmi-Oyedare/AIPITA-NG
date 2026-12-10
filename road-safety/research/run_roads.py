"""Build road-infrastructure and emergency-access features by state (needs geopandas).

Usage (from this folder):
    python run_roads.py --data road_safety_data
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pipeline import emergency, roads
from pipeline.common import Log


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "output"))
    a = ap.parse_args()
    data, out = Path(a.data).expanduser().resolve(), Path(a.out).expanduser().resolve()
    if not data.is_dir():
        sys.exit(f"Data folder not found: {data}")
    out.mkdir(parents=True, exist_ok=True)
    log = Log()
    roads.build(data, out, log)
    emergency.build(data, out, log)
    log.save(out / "roads_log.txt")


if __name__ == "__main__":
    main()
