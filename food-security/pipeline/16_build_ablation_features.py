"""
Build the classifier feature sets for the ablation study in step 18
(with vs. without the supply-concentration features). Unlike notebook 01,
fuel_x_distance gets lags 1-3 like every other driver.

Input:  outputs/master_panel_supply.csv
Output: outputs/model_features_corrected.csv, outputs/feature_sets.txt
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import pandas as pd
import numpy as np

supply = pd.read_csv(str(OUT / "master_panel_supply.csv")).sort_values(["state", "year_month"]).reset_index(drop=True)

# HHI carry-forward across full panel before windowing (unchanged from before)
for hhi_col in ["hhi_maize", "hhi_rice", "hhi_sorghum"]:
    if hhi_col in supply.columns:
        supply[hhi_col] = supply.groupby("state")[hhi_col].transform(lambda s: s.ffill().bfill())

supply["cpi_food_mom_pct"] = supply.groupby("state")["cpi_food"].pct_change() * 100
ROLL_WINDOW = 24
supply["rolling_p90"] = (
    supply.groupby("state")["cpi_food_mom_pct"]
    .transform(lambda s: s.shift(1).rolling(ROLL_WINDOW, min_periods=12).quantile(0.90))
)
FIXED_THRESH = supply[(supply.year_month>="2018-01")&(supply.year_month<="2024-10")]["cpi_food_mom_pct"].quantile(0.90)
supply["future_mom_pct"] = supply.groupby("state")["cpi_food_mom_pct"].shift(-2)
supply["future_rolling_p90"] = supply.groupby("state")["rolling_p90"].shift(-2)
supply["spike_2m"] = (supply["future_mom_pct"] >= supply["future_rolling_p90"]).astype(float)
supply.loc[supply["future_mom_pct"].isna() | supply["future_rolling_p90"].isna(), "spike_2m"] = np.nan
supply["spike_2m_fixed"] = (supply["future_mom_pct"] >= FIXED_THRESH).astype(float)
supply.loc[supply["future_mom_pct"].isna(), "spike_2m_fixed"] = np.nan

df = supply[(supply.year_month >= "2018-01") & (supply.year_month <= "2024-10")].copy()
df["post_regime"] = (df["year_month"] >= "2023-05").astype(int)

# ---- lag features: 1-3 month lags for classifier; note fuel_x_distance
# now gets lag1/2/3 like everything else (bug fix -- was lag1-only before) ----
LAG_COLS = ["cpi_food_mom_pct", "rainfall_pct_of_avg", "conflict_events",
            "conflict_fatalities", "fx_rate_ngn_per_usd", "pms_price_ngn_per_litre",
            "pms_price_pct_change_mom", "fuel_x_distance"]
for col in LAG_COLS:
    for lag in [1, 2, 3]:
        df[f"{col}_lag{lag}"] = df.groupby("state")[col].shift(lag)

for col in ["conflict_events", "rainfall_pct_of_avg", "pms_price_ngn_per_litre"]:
    df[f"{col}_roll3"] = df.groupby("state")[col].transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean())

DIST_COLS = ["dist_km_maize", "dist_km_rice", "dist_km_sorghum", "dist_km_nearest_breadbasket_any_staple"]

# --- feature sets for the ABLATION study ---
LAGGED = [f"{c}_lag{l}" for c in LAG_COLS if c != "fx_rate_ngn_per_usd" for l in [1,2,3]]
LAGGED += [f"fx_rate_ngn_per_usd_lag{l}" for l in [1,2,3]]
ROLLS = ["conflict_events_roll3", "rainfall_pct_of_avg_roll3", "pms_price_ngn_per_litre_roll3"]

FEATURES_WITHOUT_SUPPLY = [c for c in LAGGED if "fuel_x_distance" not in c] + ROLLS
FEATURES_WITH_SUPPLY = LAGGED + ROLLS + ["hhi_maize","hhi_rice","hhi_sorghum"] + DIST_COLS

keep_cols = ["state","year_month","spike_2m","spike_2m_fixed"] + sorted(set(FEATURES_WITH_SUPPLY))
model_df = df[keep_cols].copy()
model_df.to_csv(str(OUT / "model_features_corrected.csv"), index=False)

with open(str(OUT / "feature_sets.txt"),"w") as f:
    f.write("WITHOUT_SUPPLY=" + ",".join(FEATURES_WITHOUT_SUPPLY) + "\n")
    f.write("WITH_SUPPLY=" + ",".join(FEATURES_WITH_SUPPLY) + "\n")

print(f"Rows: {len(model_df)}, valid spike_2m labels: {model_df.spike_2m.notna().sum()}")
print(f"Features without supply: {len(FEATURES_WITHOUT_SUPPLY)}, with supply: {len(FEATURES_WITH_SUPPLY)}")
