import pandas as pd

from roadsafety.validate import check_panel


def test_clean_data_passes(clean_data):
    panel, rel = clean_data
    report = check_panel(panel, rel)
    assert report.ok
    assert report.warnings == []


def test_duplicate_row_is_an_error(clean_data):
    panel, rel = clean_data
    broken = pd.concat([panel, panel.iloc[[0]]])          # repeat the first row
    report = check_panel(broken, rel)
    assert not report.ok
    assert any("duplicate" in e for e in report.errors)


def test_missing_state_is_an_error(clean_data):
    panel, rel = clean_data
    broken = panel[panel["state"] != "Lagos"]
    report = check_panel(broken, rel)
    assert any("Lagos" in e for e in report.errors)


def test_release_before_quarter_end_is_an_error(clean_data):
    panel, rel = clean_data
    rel.loc[0, "release_date"] = "2024-03-15"             # Q1 2024 ends 31 March
    report = check_panel(panel, rel)
    assert not report.ok


def test_big_spike_is_flagged(clean_data):
    panel, rel = clean_data
    panel.loc[(panel.state == "Jigawa") & (panel.period == "2024Q4"), "killed"] = 269
    report = check_panel(panel, rel)
    assert report.ok                                       # a warning, not an error
    assert any("Jigawa 2024Q4" in w for w in report.warnings)


def test_small_state_bump_is_not_flagged(clean_data):
    panel, rel = clean_data
    panel.loc[panel.state == "Bayelsa", "killed"] = 3
    panel.loc[(panel.state == "Bayelsa") & (panel.period == "2024Q4"), "killed"] = 12
    report = check_panel(panel, rel)
    assert not any("Bayelsa" in w for w in report.warnings)


def test_negative_deaths_is_an_error(clean_data):
    panel, rel = clean_data
    panel.loc[0, "killed"] = -5
    report = check_panel(panel, rel)
    assert not report.ok
    assert any("negative deaths" in e for e in report.errors)

def test_missing_column_is_an_error(clean_data):
    panel, rel = clean_data
    broken = panel.drop(columns=["killed"])
    report = check_panel(broken, rel)
    assert not report.ok
    assert any("missing" in e for e in report.errors)