"""Load settings from config/default.yaml and turn relative paths into absolute ones."""
import os
from pathlib import Path

import yaml

# Project folder. Servers set ROADSAFETY_HOME (the Docker image uses /app);
# locally it is worked out from this file's location.
ROOT = Path(os.environ.get("ROADSAFETY_HOME", Path(__file__).resolve().parents[2]))


def load_config(path: str | Path | None = None) -> dict:
    path = Path(path) if path else ROOT / "config" / "default.yaml"
    cfg = yaml.safe_load(path.read_text())
    cfg["paths"] = {name: ROOT / p for name, p in cfg["paths"].items()}
    return cfg
