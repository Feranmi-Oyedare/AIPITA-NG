"""Project folders used by every notebook.

Notebooks are run from the notebooks/ folder, so `from paths import RAW, ...` works
without installing anything. All data folders are git-ignored.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"              # source reports and downloaded series (you supply these)
PROCESSED = DATA / "processed"  # datasets written by the extraction / merge notebooks
FIGURES = ROOT / "outputs" / "figures"
RESULTS = ROOT / "outputs" / "results"

for _d in (RAW, PROCESSED, FIGURES, RESULTS):
    _d.mkdir(parents=True, exist_ok=True)
