import pandas as pd
import pytest

from roadsafety.validate import STATES

PERIODS = ["2024Q1", "2024Q2", "2024Q3", "2024Q4"]


@pytest.fixture
def clean_data():
    """A small valid panel: 37 states x 4 quarters, 20 deaths each, plus release dates."""
    panel = pd.DataFrame([
        {"state": s, "period": p, "qtr": int(p[-1]), "killed": 20.0, "has_crash_data": True}
        for s in STATES for p in PERIODS
    ])
    rel = pd.DataFrame({
        "data_quarter": PERIODS,
        "release_date": ["2024-06-01", "2024-09-01", "2024-12-01", "2025-03-01"],
        "confidence": ["high"] * 4,
    })
    return panel, rel