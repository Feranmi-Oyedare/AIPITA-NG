"""
Rebuild every processed file in data/processed from the raw files in data/raw.

    python run_all.py                # NBS, FRSC digest and OECD extractions
    python run_all.py --with-nimet   # also re-download NiMet data (needs NIMET_API_KEY)
"""
import subprocess
import sys

STEPS = [
    ["scripts/extract_nbs_rtc_state.py", "data/raw/nbs_road_transport",
     "--out", "data/processed/nbs_rtc_state.csv"],
    ["scripts/extract_frsc_digest.py", "data/raw/frsc_statistical_digest",
     "--out", "data/processed/frsc_digest_rtc_state.csv"],
    ["scripts/extract_oecd_indicators.py", "data/raw/oecd_irtad",
     "--out-dir", "data/processed"],
]

if "--with-nimet" in sys.argv:
    STEPS.append(["scripts/fetch_nimet_rainfall.py", "--out", "data/processed/nimet_srp.json"])

for step in STEPS:
    print(f"\n=== {step[0]} ===")
    subprocess.run([sys.executable, *step], check=True)
print("\nAll steps finished.")
