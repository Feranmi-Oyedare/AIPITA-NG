"""
Clean & aggregate World Bank RTFP (NGA_RTFP_mkt_...csv), market x commodity
x month grain, to a state x month panel.

Unlike the other WB catalog file we considered earlier, this one already
has `adm1_name` (state) directly -- no market->state mapping needed.

We take `c_food_price_index` (closing/period-end composite food price
index per market) as the primary series, averaged across all markets
within a state for each month. We also keep the market count so low-
coverage state-months (few reporting markets) can be flagged later.
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import pandas as pd
from state_mapping import normalize_state, STATES_36_PLUS_FCT

IN_PATH = str(RAW / "NGA_RTFP_mkt_2007_2026-07-06.csv")
OUT_PATH = str(OUT / "out_rtfp_state_month.csv")

USECOLS = ["adm1_name", "mkt_name", "year", "month", "c_food_price_index",
           "inflation_food_price_index", "data_coverage"]

df = pd.read_csv(IN_PATH, usecols=USECOLS)
print(f"Raw rows: {len(df):,}")

# drop aggregate/non-state rows -- this WB export is NOT a full 36+FCT panel
NON_STATE_ROWS = {"Geopolitical Zone", "Market Average", "National Average", "Kano State (1)"}
df = df[~df["adm1_name"].isin(NON_STATE_ROWS)].copy()

df["state"] = df["adm1_name"].apply(normalize_state)
unmatched = set(df["state"].unique()) - set(STATES_36_PLUS_FCT)
if unmatched:
    print(f"WARNING: unmatched state names: {unmatched}")

df["year_month"] = df["year"].astype(str) + "-" + df["month"].astype(str).str.zfill(2)

monthly = (
    df.groupby(["state", "year_month"])
    .agg(
        rtfp_food_price_index=("c_food_price_index", "mean"),
        rtfp_food_inflation_pct=("inflation_food_price_index", "mean"),
        n_markets=("mkt_name", "nunique"),
    )
    .reset_index()
)

monthly = monthly.sort_values(["state", "year_month"])
monthly.to_csv(OUT_PATH, index=False)

print(f"\nWrote {len(monthly):,} state-month rows to {OUT_PATH}")
print(f"States covered: {monthly['state'].nunique()} (expect 37)")
print(f"Date range: {monthly['year_month'].min()} to {monthly['year_month'].max()}")
print(f"\nMarkets per state-month -- distribution:")
print(monthly["n_markets"].describe())
print(f"\nSample:")
print(monthly[monthly.state == "Lagos"].tail(6).to_string())