"""Project folders, resolved relative to the repository root so the scripts
run from any machine. Put the raw source files in data/raw/ (see
data/raw/README.md); every script writes to outputs/."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "outputs"
IMG = ROOT / "images"
OUT.mkdir(exist_ok=True)
