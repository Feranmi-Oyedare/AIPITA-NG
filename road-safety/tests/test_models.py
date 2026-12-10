import numpy as np
import pytest

from roadsafety.models import Persistence, SeasonalAverage, SeasonalNaive, Tier1, seasonal_index, Tier2


def test_seasonal_index_averages_to_one(toy_history):
    idx = seasonal_index(toy_history)
    assert idx.mean() == pytest.approx(1.0)
    assert idx[1] == pytest.approx(0.4)          # Q1 is 10, a state's mean is 25


def test_tier1_forecasts_a_perfectly_seasonal_series_exactly(toy_history):
    fc = Tier1().fit(toy_history).predict(["A", "B"], "2025Q1")
    assert fc["A"] == pytest.approx(10)
    assert fc["B"] == pytest.approx(20)


def test_seasonal_naive_uses_same_quarter_last_year(toy_history):
    fc = SeasonalNaive().fit(toy_history).predict(["A"], "2025Q3")
    assert fc["A"] == 30


def test_unknown_state_gets_nan(toy_history):
    fc = Tier1().fit(toy_history).predict(["Lagos"], "2025Q1")
    assert np.isnan(fc["Lagos"])


def test_persistence_uses_latest_value(toy_history):
    fc = Persistence().fit(toy_history).predict(["A"], "2025Q1")
    assert fc["A"] == 40            # latest published quarter is 2024Q4


def test_seasonal_average_uses_last_three(toy_history):
    fc = SeasonalAverage().fit(toy_history).predict(["A"], "2025Q1")
    assert fc["A"] == 10            # only two Q1 values (10, 10) exist, and tail(3) uses both


def test_tier2_recovers_a_perfectly_seasonal_series(toy_history):
    fc = Tier2().fit(toy_history).predict(["A", "B"], "2025Q3")
    assert fc["A"] == pytest.approx(30, rel=0.01)
    assert fc["B"] == pytest.approx(60, rel=0.01)