"""Shared helpers: state names, PDF text, number clean-up, logging."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

STATES = ["Abia", "Adamawa", "Akwa Ibom", "Anambra", "Bauchi", "Bayelsa", "Benue", "Borno",
          "Cross River", "Delta", "Ebonyi", "Edo", "Ekiti", "Enugu", "FCT", "Gombe", "Imo",
          "Jigawa", "Kaduna", "Kano", "Katsina", "Kebbi", "Kogi", "Kwara", "Lagos", "Nasarawa",
          "Niger", "Ogun", "Ondo", "Osun", "Oyo", "Plateau", "Rivers", "Sokoto", "Taraba",
          "Yobe", "Zamfara"]
_ALIASES = {"federal capital territory": "FCT", "abuja": "FCT", "fct abuja": "FCT", "fct, abuja": "FCT",
            "fct": "FCT", "nassarawa": "Nasarawa", "akwa-ibom": "Akwa Ibom", "akwaibom": "Akwa Ibom",
            "cross-river": "Cross River", "crossriver": "Cross River"}
_LOOKUP = {s.lower(): s for s in STATES}


def std_state(name) -> str:
    """Standard (NBS-style) state name, or raise ValueError."""
    k = " ".join(str(name).replace("State", "").replace("STATE", "").split()).strip().lower()
    k = k.rstrip(".")
    if k in _ALIASES:
        return _ALIASES[k]
    if k in _LOOKUP:
        return _LOOKUP[k]
    if "fct" in k or "abuja" in k:
        return "FCT"
    raise ValueError(f"Unmapped state name: {name!r}")


def try_state(name):
    try:
        return std_state(name)
    except ValueError:
        return None


def pdf_text(path: Path) -> str:
    """Text of a PDF with the page layout kept. Uses pdftotext if installed, else pdfplumber."""
    if shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout
    import pdfplumber  # pip install pdfplumber
    with pdfplumber.open(str(path)) as pdf:
        return "\n".join((pg.extract_text(layout=True) or "") for pg in pdf.pages)


def fix_numbers(s: str) -> str:
    """Repair numbers that PDF text extraction split with stray spaces: '1 ,253' -> '1,253',
    '4,4 17,584' -> '4,417,584'."""
    s = re.sub(r"(\d) ,(\d{3})", r"\1,\2", s)
    for _ in range(3):
        s = re.sub(r",(\d{1,2}) (\d{1,2})(?=,|\s|$)",
                   lambda m: "," + m.group(1) + m.group(2) if len(m.group(1) + m.group(2)) == 3 else m.group(0), s)
    return s


def num(v) -> float:
    s = str(v).strip().replace(",", "").replace(" ", "")
    if s in ("", "-", "nan", "None", "NaN"):
        return 0.0
    return float(s)


class Log:
    """Collects messages for the console and for output/pipeline_log.txt."""
    def __init__(self):
        self.lines = []

    def __call__(self, msg=""):
        print(msg)
        self.lines.append(str(msg))

    def warn(self, msg):
        self(f"  WARNING: {msg}")

    def save(self, path: Path):
        path.write_text("\n".join(self.lines), encoding="utf-8")
