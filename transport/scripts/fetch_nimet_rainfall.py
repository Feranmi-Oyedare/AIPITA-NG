"""
Download NiMet Seasonal Rainfall Prediction (SRP) data for every state and the
FCT from the NiMet API, and save the responses as one JSON file keyed by state.
Each state's entry is a list of LGA records (rainfall onset, season end,
season length and predicted annual rainfall).

The API key is read from the environment variable NIMET_API_KEY. It is never
stored in this repository. Set it in your shell, or put it in a local '.env'
file (which is git-ignored) and load it before running:

    export NIMET_API_KEY="your-key"
    python scripts/fetch_nimet_rainfall.py --out data/processed/nimet_srp_2026.json
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import requests

BASE_URL = "https://api.nimet.gov.ng/api/srp"

STATES = [
    "Abia", "Adamawa", "Akwa Ibom", "Anambra", "Bauchi", "Bayelsa", "Benue",
    "Borno", "Cross River", "Delta", "Ebonyi", "Edo", "Ekiti", "Enugu",
    "FCT", "Gombe", "Imo", "Jigawa", "Kaduna", "Kano", "Katsina", "Kebbi",
    "Kogi", "Kwara", "Lagos", "Nasarawa", "Niger", "Ogun", "Ondo", "Osun",
    "Oyo", "Plateau", "Rivers", "Sokoto", "Taraba", "Yobe", "Zamfara",
]


def main():
    ap = argparse.ArgumentParser(description="Download NiMet seasonal rainfall predictions by state.")
    ap.add_argument("--out", type=Path, default=Path("data/processed/nimet_srp.json"))
    ap.add_argument("--pause", type=float, default=0.5, help="Seconds between requests (rate limit)")
    args = ap.parse_args()

    api_key = os.environ.get("NIMET_API_KEY")
    if not api_key:
        sys.exit("Set the NIMET_API_KEY environment variable first (see the README).")

    headers = {"x-api-key": api_key, "Content-Type": "application/json"}
    results, failed = {}, []
    for state in STATES:
        try:
            r = requests.get(BASE_URL, headers=headers, params={"state": state}, timeout=30)
            r.raise_for_status()
            results[state] = r.json()
            print(f"[ok]   {state}")
        except Exception as e:
            print(f"[fail] {state}: {e}")
            results[state] = None
            failed.append(state)
        time.sleep(args.pause)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nSaved {len(STATES) - len(failed)} of {len(STATES)} states to {args.out}")
    if failed:
        print("Failed:", ", ".join(failed))


if __name__ == "__main__":
    main()
