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

@pytest.fixture
def toy_history():
    """Two states, 2 years, perfectly seasonal: Q1=10, Q2=20, Q3=30, Q4=40 (B is exactly double A)."""
    rows = []
    for year in (2023, 2024):
        for q, k in zip((1, 2, 3, 4), (10, 20, 30, 40)):
            rows.append({"state": "A", "period": f"{year}Q{q}", "qtr": q, "killed": k})
            rows.append({"state": "B", "period": f"{year}Q{q}", "qtr": q, "killed": 2 * k})
    return pd.DataFrame(rows)