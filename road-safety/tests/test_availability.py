import pandas as pd
import pytest

from roadsafety.availability import available, issue_date, public_on
from roadsafety.ingest import load_release_dates


@pytest.fixture(scope="module")
def release():
    rel = load_release_dates()
    return dict(zip(rel["data_quarter"], pd.to_datetime(rel["release_date"])))


@pytest.fixture(scope="module")
def published(release):
    return sorted(release)


def test_start_of_2023q1_sees_only_up_to_2022q2(published, release):
    # 2022Q2 was released Nov 2022; 2022Q3 not until Oct 2023
    used = available("2023Q1", "start", published, release)
    assert used[-1] == "2022Q2"


def test_no_forecast_ever_uses_unreleased_data(published, release):
    for target in published:
        for scenario in ("start", "end"):
            when = issue_date(target, scenario)
            for q in available(target, scenario, published, release):
                assert release[q] <= when, f"{target} ({scenario}) used {q}, released {release[q].date()}"


def test_outlook_date_sees_2026q1(published, release):
    assert public_on(pd.Timestamp("2026-10-22"), published, release)[-1] == "2026Q1"

def test_end_of_2023q4_sees_2023q3(published, release):
    # 2023Q3 was released 2023-12-31, one day before this forecast is issued (2024-01-01),
    # so it just makes it in. Two days later and the latest usable quarter would be 2023Q2.
    used = available("2023Q4", "end", published, release)
    assert used[-1] == "2023Q3"