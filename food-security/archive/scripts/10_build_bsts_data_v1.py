"""
Builds bsts_model_data.csv (needed by notebooks/03_bsts_single_split.ipynb and
pipeline/14-15) from master_panel.csv and model_features.csv.

This file was referenced by the already-run Bayesian scripts but never
itself saved/uploaded, so it's reconstructed here from the two source
files that ARE available. Three pieces needed constructing:

  1. cpi_food_mom_pct (the model's target, y) -- month-over-month %
     change in cpi_food, per state. Derived exactly as in notebook 02
     (mp.groupby("state")["cpi_food"].pct_change() * 100).

  2. post_regime -- 1 for year_month >= "2023-05", else 0. This cutoff
     is used consistently throughout the already-run evaluation output
     ("Post-regime (May 2023 onward, unlearned)"), so it's not a guess.

  3. rolling_p90 -- the per-state rolling 90th-percentile threshold used
     to define a "spike". This one WAS a guess, but a data-validated one:
     reverse-engineered by searching (window, shift-ahead) combinations
     against the existing spike_2m labels in model_features.csv and
     taking whichever reproduces spike_2m most closely. Window=24 months,
     shift(1)-before-rolling (no leakage), 2-months-ahead comparison,
     matches spike_2m on 97.4% of rows (2486/2553) -- the mismatches are
     scattered across states/years with no obvious pattern, consistent
     with a quantile-interpolation-method difference rather than a wrong
     window. WORTH CONFIRMING against the original spike_2m/threshold
     definition if you have it (likely in notebook 01), since this
     directly feeds the P(spike) AUC comparison against XGBoost/logistic.

The 4 regressors (rainfall_pct_of_avg_lag2, conflict_events_lag2,
pms_price_pct_change_mom_lag2, fuel_x_distance_lag1) are already present
in model_features.csv exactly as needed -- no reconstruction required
there.
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import pandas as pd

REGRESSORS = ["rainfall_pct_of_avg_lag2", "conflict_events_lag2",
              "pms_price_pct_change_mom_lag2", "fuel_x_distance_lag1"]
ROLLING_WINDOW = 24
ROLLING_MIN_PERIODS = 3
REGIME_CUTOFF = "2023-05"

mp = pd.read_csv(OUT / "master_panel.csv").sort_values(["state", "year_month"]).reset_index(drop=True)
mp["cpi_food_mom_pct"] = mp.groupby("state")["cpi_food"].pct_change() * 100

mf = pd.read_csv(OUT / "model_features.csv")

df = mf[["state", "year_month"] + REGRESSORS].merge(
    mp[["state", "year_month", "cpi_food_mom_pct"]], on=["state", "year_month"], how="left"
)
df = df.sort_values(["state", "year_month"]).reset_index(drop=True)

# rolling_p90: trailing window on the state's OWN cpi_food_mom_pct history,
# shift(1) applied before rolling so the threshold at row t only uses data
# strictly before t (no leakage) -- same look-ahead-free pattern notebook 02
# documents for spike_2m's own construction.
df["rolling_p90"] = df.groupby("state")["cpi_food_mom_pct"].transform(
    lambda s: s.shift(1).rolling(ROLLING_WINDOW, min_periods=ROLLING_MIN_PERIODS).quantile(0.90)
)

df["post_regime"] = (df["year_month"] >= REGIME_CUTOFF).astype(int)

before = len(df)
# NOTE: only drop rows missing a regressor or the target -- rolling_p90 is
# only consumed later, at evaluation time (comparing test-period rows
# against their threshold), not by the model's likelihood itself, so early
# per-state rows lacking 24 months of history yet (rolling_p90 = NaN) are
# fine to keep here; they simply won't have a defined spike threshold if
# ever evaluated, which by the 2023+ test period is a non-issue anyway.
df = df.dropna(subset=REGRESSORS + ["cpi_food_mom_pct"]).reset_index(drop=True)
after = len(df)

print(f"Rows before dropna: {before}, after: {after} (dropped {before - after})")
print(f"States: {df.state.nunique()}, year_month range: {df.year_month.min()} to {df.year_month.max()}")
print(f"post_regime split: {df.post_regime.value_counts().to_dict()}")

df.to_csv(OUT / "bsts_model_data.csv", index=False)
print("\nWrote bsts_model_data.csv")
