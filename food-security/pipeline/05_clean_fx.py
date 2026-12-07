"""
CBN exchange rate data comes in two files with different grains:

1. Monthly_Average_Exchange_Rates_Data_in_Excel.xlsx
   - Already monthly, 2004-01 to 2021-04
   - Use `ifemDollar` (official interbank rate) as the primary series
     ('-' placeholder values before it existed are dropped)

2. NFEM_Rates_Data_in_Excel.xlsx
   - Daily NAFEM rate, Dec 2024 to Jul 2026 (the post-2023 unified FX window)
   - Aggregate to monthly average of `weightedAvgRate`

NOTE: there's a real gap between the two series -- May 2021 to Nov 2024 is
not covered by either file (this is exactly the period of Nigeria's FX
unification reforms in mid-2023, so it's a genuinely important window to
try to fill later, not just a formatting gap).

This is a national-level series (not state-level), consistent with how
we agreed to treat exchange rate/imports as a shared macro feature
applied identically across all states in the master panel.
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import pandas as pd

# --- Monthly average file (2004-2021) ---
monthly = pd.read_excel(
    str(RAW / "Monthly_Average_Exchange_Rates_Data_in_Excel.xlsx")
)
monthly = monthly[monthly["ifemDollar"] != "-"].copy()
monthly["ifemDollar"] = pd.to_numeric(monthly["ifemDollar"], errors="coerce")
monthly["year_month"] = monthly["tyear"].astype(str) + "-" + monthly["tmonth"].astype(str).str.zfill(2)
monthly_fx = monthly[["year_month", "ifemDollar"]].rename(
    columns={"ifemDollar": "fx_rate_ngn_per_usd"}
)
monthly_fx["source"] = "CBN_monthly_avg_ifem"

# --- Daily NAFEM file (2024-2026), aggregate to monthly ---
daily = pd.read_excel(str(RAW / "NFEM_Rates_Data_in_Excel.xlsx"))
daily["ratedate"] = pd.to_datetime(daily["ratedate"], format="%B-%d-%Y")
daily["year_month"] = daily["ratedate"].dt.to_period("M").astype(str)
daily["weightedAvgRate"] = pd.to_numeric(daily["weightedAvgRate"], errors="coerce")
nafem_monthly = (
    daily.groupby("year_month")["weightedAvgRate"]
    .mean()
    .reset_index()
    .rename(columns={"weightedAvgRate": "fx_rate_ngn_per_usd"})
)
nafem_monthly["source"] = "CBN_NAFEM_daily_avg"

combined = pd.concat([monthly_fx, nafem_monthly], ignore_index=True)
combined = combined.sort_values("year_month")

# check for a gap
all_months = sorted(combined["year_month"].unique())
print(f"FX series: {len(combined)} months, {combined['year_month'].min()} to {combined['year_month'].max()}")
print(f"Monthly-avg file: {monthly_fx['year_month'].min()} to {monthly_fx['year_month'].max()} ({len(monthly_fx)} months)")
print(f"NAFEM file:       {nafem_monthly['year_month'].min()} to {nafem_monthly['year_month'].max()} ({len(nafem_monthly)} months)")

combined.to_csv(str(OUT / "out_fx_national_month.csv"), index=False)
print(combined.head(3).to_string())
print(combined.tail(3).to_string())
