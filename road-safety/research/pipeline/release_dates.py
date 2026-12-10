"""Publication dates of every input, so backtests only use what was public at each forecast date.

NBS/FRSC Road Transport Data: one row per data quarter with the date it became public.
Where the exact day is unknown, the LATEST plausible date is used (conservative: it can only make
the backtest harder, never easier). Sources: report covers ("Report Date"), same-day news, and the
production dates stored inside the downloaded files. Researched 14 Oct 2026.
"""
import pandas as pd

# quarter, release date used, confidence, evidence
NBS_ROAD = [
    ("2017Q3", "2017-11-30", "low", "file metadata: xlsx modified 25 Nov 2017"),
    ("2017Q4", "2018-03-15", "low", "file metadata: PDF created 26 Feb 2018"),
    ("2018Q1", "2018-05-31", "low", "file metadata: xlsx modified 14 May 2018"),
    ("2018Q2", "2018-09-15", "low", "file metadata: PDF created 27 Aug 2018"),
    ("2018Q4", "2019-03-31", "low", "file metadata: xlsx modified 5 Mar 2019"),
    ("2019FY", "2020-06-04", "medium", "Proshare article, 4 Jun 2020"),
    ("2020Q2", "2020-09-30", "high", "Proshare and Nairametrics, 30 Sep 2020"),
    ("2020Q3", "2020-12-30", "medium", "Proshare, 30 Dec 2020 (file dated 4 Dec 2020)"),
    ("2020Q4", "2022-03-07", "none", "combined Q4 2020-Q2 2021 report, date not found; latest bound (before 7 Mar 2022) used"),
    ("2021Q1", "2022-03-07", "none", "combined Q4 2020-Q2 2021 report, date not found; latest bound used"),
    ("2021Q2", "2022-03-07", "none", "combined Q4 2020-Q2 2021 report, date not found; latest bound used"),
    ("2021Q3", "2022-03-07", "medium", "combined Q3-Q4 2021 report; Within Nigeria, 7 Mar 2022"),
    ("2021Q4", "2022-03-07", "medium", "combined Q3-Q4 2021 report; Within Nigeria, 7 Mar 2022"),
    ("2022Q1", "2022-06-08", "high", "Gazette, 8 Jun 2022: released on Wednesday"),
    ("2022Q2", "2022-11-09", "high", "Gazette, 9 Nov 2022: released on Wednesday"),
    ("2022Q3", "2023-10-04", "high", "cover: Report Date October 2023; ICIR 4 Oct 2023"),
    ("2022Q4", "2023-10-04", "high", "cover: Report Date October 2023; ICIR 4 Oct 2023"),
    ("2023Q1", "2023-10-04", "high", "cover: Report Date October 2023; ICIR 4 Oct 2023"),
    ("2023Q2", "2023-10-31", "medium", "cover: Report Date October 2023 (day unknown; end of month used)"),
    ("2023Q3", "2023-12-31", "medium", "cover: Report Date December 2023; ICIR 31 Dec 2023"),
    ("2023Q4", "2024-02-23", "high", "cover: Report Date February 2024; TheCable, Nairametrics 23 Feb 2024"),
    ("2024Q1", "2024-07-09", "high", "cover: Report Date July 2024; news 9 Jul 2024"),
    ("2024Q2", "2024-11-13", "high", "cover: Report Date November 2024; The Sun 13 Nov 2024"),
    ("2024Q3", "2024-12-31", "low", "no cover/news found; file modified 14 Dec 2024, end of month used"),
    ("2024Q4", "2025-10-10", "medium", "released in one bundle with Q1-Q2 2025; Nairametrics 10 Oct 2025"),
    ("2025Q1", "2025-10-10", "medium", "same bundle; Nairametrics 10 Oct 2025"),
    ("2025Q2", "2025-10-10", "medium", "same bundle; Nairametrics 10 Oct 2025"),
    ("2025Q3", "2026-01-04", "medium", "PDF created 11 Dec 2025; earliest news BusinessDay 4 Jan 2026 (used)"),
    ("2025Q4", "2026-03-11", "high", "Vanguard 11 Mar 2026: released today"),
    ("2026Q1", "2026-05-12", "high", "Premium Times 12 May 2026: released on Tuesday"),
]

# Other inputs: typical delay after the END of the period they describe, and how the backtest treats them.
OTHER_INPUTS = [
    ("Calendar (holidays, festive season, elections, subsidy removal)", "known in advance", 0,
     "used for the target quarter itself"),
    ("Rainfall, CHIRPS final (UCSB)", "about 3 weeks after month end", 1,
     "at a start-of-quarter forecast the last full quarter is not yet final: quarter t-2 used"),
    ("Temperature, ERA5-Land monthly (ECMWF via GEE)", "about 2-3 months", 1,
     "quarter t-2 used"),
    ("Night lights, VIIRS monthly (NOAA via GEE)", "about 1-2 months", 1, "quarter t-2 used"),
    ("Petrol price, NBS PMS Price Watch", "about 1-2 months after the month", 1, "quarter t-2 used"),
    ("Conflict, ACLED", "about 1 week, but records are revised later", 0,
     "quarter t-1 used; values come from a Sept 2026 download, so later revisions are included (cannot be undone)"),
    ("Population, NBS projections + WorldPop R2025A growth", "WorldPop R2025A released 2025", 0,
     "not used by Tier 1-3 forecasts; only for per-person rates"),
    ("Roads, HeiGIT Planet road surface (2020 and 2024 imagery)", "dataset released 2025", 0,
     "NOT available for any test-quarter forecast: excluded from real-time models, exploratory use only"),
    ("Hospitals, GRID3 NGA Health Facilities v2.0", "released Dec 2024", 0,
     "not used in forecasts; data-quality analysis only"),
    ("Travel time to care, Malaria Atlas Project 2019", "released 2020", 0,
     "not used in forecasts; data-quality analysis only"),
]


def nbs_release_table() -> pd.DataFrame:
    t = pd.DataFrame(NBS_ROAD, columns=["data_quarter", "release_date", "confidence", "evidence"])
    t["release_date"] = pd.to_datetime(t.release_date)
    q = t.data_quarter.str.match(r"^\d{4}Q\d$")
    end = pd.PeriodIndex(t.loc[q, "data_quarter"], freq="Q").end_time.normalize()
    t.loc[q, "days_after_quarter_end"] = (t.loc[q, "release_date"].values - end.values).astype("timedelta64[D]").astype(int)
    return t


def other_inputs_table() -> pd.DataFrame:
    return pd.DataFrame(OTHER_INPUTS, columns=["input", "publication delay", "extra_lag_quarters", "treatment in backtest"])
