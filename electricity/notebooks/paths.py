"""Project folders used by the notebooks (run them from inside notebooks/)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"          # inputs you supply (git-ignored)
OUTPUTS = ROOT / "outputs"           # generated tables (git-ignored)
FIGURES = OUTPUTS / "figures"        # generated figures (git-ignored)

for _d in (RAW, OUTPUTS, FIGURES):
    _d.mkdir(parents=True, exist_ok=True)
