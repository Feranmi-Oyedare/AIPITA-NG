"""Load settings from config/default.yaml and turn relative paths into absolute ones."""
from pathlib import Path

import yaml

# src/roadsafety/config.py -> parents[2] is the road-safety folder
ROOT = Path(__file__).resolve().parents[2]


def load_config(path: str | Path | None = None) -> dict:
    path = Path(path) if path else ROOT / "config" / "default.yaml"
    cfg = yaml.safe_load(path.read_text())
    cfg["paths"] = {name: ROOT / p for name, p in cfg["paths"].items()}
    return cfg