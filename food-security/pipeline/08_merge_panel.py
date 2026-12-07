"""
Final merge: combine every cleaned source into one state x month master
panel. Run this AFTER all the 0X_/1X_ scripts have produced their
out_*.csv files.

Fixes vs. the previous version of this script:
  - FMARD ag-survey data was listed in the docstring as an expected input
    but never actually merged in. It now is (see fold_fmard_to_monthly).
  - PMS is taken from both outputs of 03_parse_pms.py (see load_pms).
  - master_panel_v0.csv was listed as an expected input but never read.
    Role unclear (previous version to diff against? separate source?) --
    left OUT of the merge for now. Flagged at the bottom -- add it back in
    deliberately once we know what it's for.

Expects these files to already exist (adjust paths if you've moved them):
    out_rainfall_state_month.csv
    out_conflict_state_month.csv
    out_pms_state_month_first.csv + out_pms_state_month.csv  <- outputs of 03_parse_pms.py
    out_cpi_state_month.csv
    out_rtfp_state_month.csv
    out_fx_national_month.csv
    fmard_all_years.csv                 <- output of 07_parse_fmard.py
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import pandas as pd


def load_pms() -> pd.DataFrame:
    """Combine the two PMS outputs of 03_parse_pms.py runs:
    out_pms_state_month_first.csv (Jan 2016 - Oct 2024) and
    out_pms_state_month.csv (Jun 2024 onward). They agree exactly where they
    overlap (Jun - Oct 2024).

    An earlier version read only out_pms_state_month.csv whenever it existed,
    which silently dropped all fuel prices before June 2024. The panel used
    for the models (master_panel_supply.csv) was built from both files, as here.
    """
    parts = []
    for name in ["out_pms_state_month_first.csv", "out_pms_state_month.csv"]:
        try:
            parts.append(pd.read_csv(OUT / name)[["state", "year_month", "pms_price_ngn_per_litre"]])
        except FileNotFoundError:
            print(f"⚠️  {name} not found -- run 03_parse_pms.py first.")
    if not parts:
        return pd.DataFrame(columns=["state", "year_month", "pms_price_ngn_per_litre"])
    return pd.concat(parts, ignore_index=True).drop_duplicates(
        subset=["state", "year_month"], keep="first")


def fold_fmard_to_monthly(fmard: pd.DataFrame) -> pd.DataFrame:
    """FMARD is state x crop x year x metric (one value per crop-metric-year).
    Pivot crop+metric into columns, then broadcast each year's value across
    all 12 of that year's year_month rows so it can join on ["state", "year_month"]
    like everything else. This means FMARD columns repeat the same value for
    every month within a year -- that's expected, not a bug, since the survey
    itself is only annual."""
    wide = fmard.pivot_table(
        index=["state", "year"], columns=["crop", "metric"], values="value", aggfunc="first"
    )
    wide.columns = [f"fmard_{crop}_{metric}" for crop, metric in wide.columns]
    wide = wide.reset_index()

    months = pd.DataFrame({"month": [f"{m:02d}" for m in range(1, 13)]})
    wide["_key"] = 1
    months["_key"] = 1
    expanded = wide.merge(months, on="_key").drop(columns="_key")
    expanded["year_month"] = expanded["year"].astype(str) + "-" + expanded["month"]
    return expanded.drop(columns=["year", "month"])


rain = pd.read_csv(str(OUT / "out_rainfall_state_month.csv"))
conflict = pd.read_csv(str(OUT / "out_conflict_state_month.csv"))
pms = load_pms()
cpi = pd.read_csv(str(OUT / "out_cpi_state_month.csv"))[
    ["state", "year_month", "cpi_food", "cpi_all_items", "flag_suspect"]
]
rtfp = pd.read_csv(str(OUT / "out_rtfp_state_month.csv"))
fx = pd.read_csv(str(OUT / "out_fx_national_month.csv"))[["year_month", "fx_rate_ngn_per_usd"]]

# FMARD: state x crop x year from 07_parse_fmard.py. Only the 2008-2009 wet
# season (2009 survey) is used, as in the paper; set FMARD_YEARS = None to use
# every year the parser extracted.
FMARD_YEARS = [2008, 2009]
try:
    fmard_raw = pd.read_csv(OUT / "fmard_all_years.csv")
    if FMARD_YEARS is not None:
        fmard_raw = fmard_raw[fmard_raw.year.isin(FMARD_YEARS)]
    # hectares / tonnes -> thousands, matching the survey tables
    fmard_raw = fmard_raw.assign(
        value=fmard_raw["value"] / 1000,
        metric=fmard_raw["metric"].map({"area_ha": "area_000ha", "production_mt": "production_000mt"}),
    )
    fmard = fold_fmard_to_monthly(fmard_raw)
    print(f"FMARD: {fmard_raw.state.nunique()} states, years {sorted(fmard_raw.year.unique())}, "
          f"folded to {len(fmard)} monthly rows, {fmard.shape[1] - 2} crop-metric columns")
except FileNotFoundError:
    print("⚠️  fmard_all_years.csv not found -- run 07_parse_fmard.py first. "
          "Continuing without FMARD columns.")
    fmard = pd.DataFrame(columns=["state", "year_month"])

m = pd.merge(rain, conflict, on=["state", "year_month"], how="outer")
m = pd.merge(m, pms, on=["state", "year_month"], how="outer")
m = pd.merge(m, cpi, on=["state", "year_month"], how="outer")
m = pd.merge(m, rtfp, on=["state", "year_month"], how="outer")
m = pd.merge(m, fx, on="year_month", how="left")  # national -> broadcast to every state
m = pd.merge(m, fmard, on=["state", "year_month"], how="left")  # annual -> broadcast to every month in year

m = m.sort_values(["state", "year_month"]).reset_index(drop=True)
m.to_csv(str(OUT / "master_panel.csv"), index=False)

print(f"\n{len(m):,} rows, {m['state'].nunique()} states")
print(f"Range: {m['year_month'].min()} to {m['year_month'].max()}")
print("\nNon-null counts per column:")
print(m.notna().sum())
