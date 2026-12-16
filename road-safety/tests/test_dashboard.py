from pathlib import Path

import pytest

testing = pytest.importorskip("streamlit.testing.v1")
APP = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"


def test_dashboard_renders_without_errors():
    at = testing.AppTest.from_file(str(APP)).run(timeout=60)
    assert not at.exception
    assert at.title[0].value == "Nigeria Road Safety Outlook"
    assert len(at.radio[0].options) == 2          # current and next quarter
