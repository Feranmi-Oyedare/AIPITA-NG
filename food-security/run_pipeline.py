"""
Rebuild the state-month panel and model input files from the raw data.

    python run_pipeline.py            # data steps 01-10 and 16
    python run_pipeline.py --from 08  # start at a given step (uses existing outputs)

The model steps are run separately (see README): the notebooks for the
classifiers and the single-split Bayesian model, then pipeline/11-15, 17 and 18.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"

# (step id, script, extra arguments)
STEPS = [
    ("01", "01_clean_rainfall.py", []),
    ("02", "02_clean_conflict.py", []),
    ("03a", "03a_parse_pms_xlsx.py", [str(RAW / "pms")]),
    ("03", "03_parse_pms.py", [str(RAW / "pms")]),
    ("04", "04_parse_cpi.py", [str(RAW / "cpi")]),
    ("05", "05_clean_fx.py", []),
    ("06", "06_clean_rtfp.py", []),
    ("07", "07_parse_fmard.py", [str(RAW / "Agricultural_Performance_Survey")]),
    ("08", "08_merge_panel.py", []),
    ("09", "09_supply_features.py", []),
    ("nb01", "../notebooks/01_feature_engineering.ipynb", []),
    ("10", "10_build_bsts_data.py", []),
    ("16", "16_build_ablation_features.py", []),
]


def run(step_id, script, args):
    print(f"\n=== {step_id}: {script} ===", flush=True)
    if script.endswith(".ipynb"):
        cmd = ["jupyter", "nbconvert", "--to", "notebook", "--execute", "--inplace", script]
    else:
        cmd = [sys.executable, script, *args]
    subprocess.run(cmd, check=True, cwd=ROOT / "pipeline")


if __name__ == "__main__":
    start = sys.argv[sys.argv.index("--from") + 1] if "--from" in sys.argv else STEPS[0][0]
    ids = [s[0] for s in STEPS]
    if start not in ids:
        sys.exit(f"Unknown step '{start}'. Choose one of: {', '.join(ids)}")
    for step in STEPS[ids.index(start):]:
        run(*step)
    print("\nData pipeline finished.")
