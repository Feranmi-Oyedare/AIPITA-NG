"""
Clean & aggregate CHIRPS/WFP dekadal rainfall (nga-rainfall-subnat-full.csv)
to a state x month panel.

Input grain : dekad (10-day period), adm_level 1 (state) and 2 (LGA)
Output grain: state x year-month, one row per state-month

We keep it simple and robust:
- Filter to adm_level == 1 (state), drop LGA-level rows entirely
- Map PCODE -> state name via state_mapping.py
- Monthly rainfall = sum of the 3 dekadal `rfh` values in that month
- Monthly anomaly  = mean of the 3 dekadal `rfq` values in that month
  (rfq is already "% of long-term average" per dekad, so averaging the
   3 dekads in a month is a reasonable monthly anomaly proxy)
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import pandas as pd
from state_mapping import PCODE_TO_STATE

IN_PATH = str(RAW / "nga-rainfall-subnat-full.csv")
OUT_PATH = str(OUT / "out_rainfall_state_month.csv")

USECOLS = ["date", "adm_level", "PCODE", "rfh", "rfq"]

chunks = []
for chunk in pd.read_csv(IN_PATH, usecols=USECOLS, chunksize=250_000):
    chunk = chunk[chunk["adm_level"] == 1].copy()
    if len(chunk):
        chunks.append(chunk)

df = pd.concat(chunks, ignore_index=True)
print(f"Rows after filtering to adm_level==1: {len(df):,}")

df["state"] = df["PCODE"].map(PCODE_TO_STATE)
unmapped = df[df["state"].isna()]["PCODE"].unique()
if len(unmapped):
    print(f"WARNING: unmapped PCODEs found: {unmapped}")

df["date"] = pd.to_datetime(df["date"])
df["year_month"] = df["date"].dt.to_period("M").astype(str)

monthly = (
    df.groupby(["state", "year_month"])
    .agg(
        rainfall_mm=("rfh", "sum"),          # total monthly rainfall
        rainfall_pct_of_avg=("rfq", "mean"), # monthly anomaly (% of long-term avg)
        n_dekads=("rfh", "count"),           # sanity check: should be ~3
    )
    .reset_index()
)

monthly = monthly.sort_values(["state", "year_month"])
monthly.to_csv(OUT_PATH, index=False)

print(f"\nWrote {len(monthly):,} state-month rows to {OUT_PATH}")
print(f"States covered: {monthly['state'].nunique()} (expect 37)")
print(f"Date range: {monthly['year_month'].min()} to {monthly['year_month'].max()}")
print(f"\nRows where n_dekads != 3 (partial months, check start/end of series):")
print(monthly[monthly["n_dekads"] != 3][["state", "year_month", "n_dekads"]].head(10))
print(monthly.head(10).to_string())
