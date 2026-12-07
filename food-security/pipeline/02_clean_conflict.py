"""
Clean & aggregate ACLED political violence events/fatalities
(nigeria_hrp_political_violence_events_and_fatalities_by_month-year...xlsx)
to a state x month panel.

Input grain : Admin2 (LGA) x Month x Year
Output grain: state x year-month
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import pandas as pd
from state_mapping import normalize_state

IN_PATH = str(RAW / "nigeria_hrp_political_violence_events_and_fatalities_by_month-year_as-of-23jul2026.xlsx")
OUT_PATH = str(OUT / "out_conflict_state_month.csv")

df = pd.read_excel(IN_PATH, sheet_name="Data")
print(f"Raw rows: {len(df):,}")
print(df.columns.tolist())

df["state"] = df["Admin1"].apply(normalize_state)

# Build year_month as YYYY-MM to match the rainfall panel's format
month_num = pd.to_datetime(df["Month"], format="%B").dt.month
df["year_month"] = df["Year"].astype(str) + "-" + month_num.astype(str).str.zfill(2)

monthly = (
    df.groupby(["state", "year_month"])
    .agg(
        conflict_events=("Events", "sum"),
        conflict_fatalities=("Fatalities", "sum"),
    )
    .reset_index()
)

monthly = monthly.sort_values(["state", "year_month"])
monthly.to_csv(OUT_PATH, index=False)

print(f"\nWrote {len(monthly):,} state-month rows to {OUT_PATH}")
print(f"States covered: {monthly['state'].nunique()} (expect 37)")
print(sorted(monthly['state'].unique()))
print(f"Date range: {monthly['year_month'].min()} to {monthly['year_month'].max()}")
print(monthly.head(10).to_string())
