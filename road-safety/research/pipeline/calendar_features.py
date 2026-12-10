"""Quarterly calendar features for Nigeria (known in advance, safe at any forecast date)."""
from __future__ import annotations

import pandas as pd


def build(out, log, first_year=2016, last_year=2027):
    import holidays  # pip install holidays
    years = list(range(first_year, last_year + 1))
    ng = holidays.Nigeria(years=years)
    hol = pd.DataFrame(sorted(ng.items()), columns=["date", "name"])
    hol["date"] = pd.to_datetime(hol["date"])
    hol.to_csv(out / "nigeria_public_holidays.csv", index=False)

    days = pd.DataFrame({"date": pd.date_range(f"{first_year}-01-01", f"{last_year}-12-31", freq="D")})
    days["year"], days["quarter"], days["month"] = days.date.dt.year, days.date.dt.quarter, days.date.dt.month
    days["is_weekend"] = days.date.dt.weekday >= 5
    days["is_holiday"] = days.date.isin(set(hol.date))
    days["is_day_off"] = days.is_weekend | days.is_holiday
    run = (days.is_day_off != days.is_day_off.shift()).cumsum()
    days["run_len"] = days.groupby(run).is_day_off.transform("size").where(days.is_day_off, 0)
    days["run_has_hol"] = days.groupby(run).is_holiday.transform("any") & days.is_day_off
    days["in_long_break"] = (days.run_len >= 3) & days.run_has_hol     # >=3 days off incl. a holiday
    days["long_break_start"] = days.in_long_break & ~days.in_long_break.shift(fill_value=False)

    rows = []
    for (y, q), g in days.groupby(["year", "quarter"]):
        per = pd.Period(year=y, quarter=q, freq="Q")
        nm = hol[(hol.date.dt.year == y) & (hol.date.dt.quarter == q)].name
        has = lambda s: int(nm.str.contains(s, case=False).any())
        rows.append({
            "period": f"{y}Q{q}", "days_in_quarter": len(g), "weekend_days": int(g.is_weekend.sum()),
            "public_holidays_total": int(g.is_holiday.sum()),
            "public_holidays_on_weekdays": int((g.is_holiday & ~g.is_weekend).sum()),
            "working_days": int((~g.is_day_off).sum()),
            "long_breaks_count": int(g.long_break_start.sum()), "long_break_days": int(g.in_long_break.sum()),
            "eid_fitr_in_q": has("Fitr"), "eid_kabir_in_q": has("Kabir"), "maulud_in_q": has("Maulud"),
            "easter_in_q": has("Easter"), "christmas_in_q": has("Christmas"), "new_year_in_q": has("New Year"),
            "ember_months_in_q": int(g.month.isin([9, 10, 11, 12]).groupby(g.month).first().sum()),
            "festive_quarter": int(q == 4),
            "post_fuel_subsidy_removal": int(per.end_time >= pd.Timestamp("2023-05-29")),
            "days_after_subsidy_removal": int((g.date >= "2023-05-29").sum()),
            # General elections: 2019 (23 Feb, 9 Mar), 2023 (25 Feb, 18 Mar). Add 2027 once INEC dates are final.
            "general_election_in_q": int(f"{y}Q{q}" in {"2019Q1", "2023Q1"}),
            # COVID-19 lockdown / interstate travel ban period
            "covid_lockdown_q": int(f"{y}Q{q}" == "2020Q2"),
        })
    cal = pd.DataFrame(rows)
    cal.to_csv(out / "calendar_features_quarterly.csv", index=False)
    log(f"  calendar: {len(cal)} quarters {cal.period.min()}-{cal.period.max()}")
    return cal
