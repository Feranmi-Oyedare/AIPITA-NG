"""Which data quarters were public on a given date. Every model and backtest goes through here,
so no forecast can use data that had not been released when it was issued."""
import pandas as pd

SCENARIOS = ("ideal", "start", "end")


def issue_date(target: str, scenario: str) -> pd.Timestamp:
    """Date a forecast for `target` (e.g. '2023Q1') is issued under each scenario."""
    p = pd.Period(target, freq="Q")
    if scenario == "start":
        return p.start_time
    if scenario == "end":
        return (p + 1).start_time
    raise ValueError(f"no issue date for scenario {scenario!r}")


def public_on(date: pd.Timestamp, published: list[str], release: dict[str, pd.Timestamp]) -> list[str]:
    """Quarters released on or before `date`, oldest first."""
    return sorted(q for q in published if release[q] <= date)


def available(target: str, scenario: str, published: list[str], release: dict[str, pd.Timestamp]) -> list[str]:
    """Quarters a forecast of `target` may use."""
    if scenario == "ideal":
        return sorted(q for q in published if q < target)
    return [q for q in public_on(issue_date(target, scenario), published, release) if q < target]