"""
Build bsts_model_data.csv, the input of the hierarchical Bayesian model
(notebooks/03_bsts_single_split.ipynb and steps 11-15, 17).

Target: cpi_food_mom_pct, the month-over-month % change in a state's food CPI.
Regressors, all lagged two months so that every prediction uses only
information available two months in advance (the classifiers' horizon):
    rainfall_pct_of_avg_lag2, conflict_events_lag2,
    pms_price_pct_change_mom_lag2, fuel_x_distance_lag2
rolling_p90 is the spike threshold used to score P(spike): the 90th percentile
of the state's own trailing 24 months (at least 12), using only earlier months,
the same definition as the classifier target in notebook 01.
post_regime = 1 from May 2023 (fuel-subsidy removal) onward.

Input:  outputs/master_panel_supply.csv
Output: outputs/bsts_model_data.csv
"""
from paths import OUT
import pandas as pd

REGRESSORS = ["rainfall_pct_of_avg_lag2", "conflict_events_lag2",
              "pms_price_pct_change_mom_lag2", "fuel_x_distance_lag2"]
ROLL_WINDOW, ROLL_MIN = 24, 12
REGIME_CUTOFF = "2023-05"
WINDOW = ("2018-01", "2024-10")   # months with state food CPI

df = pd.read_csv(OUT / "master_panel_supply.csv").sort_values(["state", "year_month"]).reset_index(drop=True)
df["cpi_food_mom_pct"] = df.groupby("state")["cpi_food"].pct_change() * 100
df["rolling_p90"] = df.groupby("state")["cpi_food_mom_pct"].transform(
    lambda s: s.shift(1).rolling(ROLL_WINDOW, min_periods=ROLL_MIN).quantile(0.90))

df = df[(df.year_month >= WINDOW[0]) & (df.year_month <= WINDOW[1])].copy()
for col in ["rainfall_pct_of_avg", "conflict_events", "pms_price_pct_change_mom", "fuel_x_distance"]:
    df[f"{col}_lag2"] = df.groupby("state")[col].shift(2)
df["post_regime"] = (df["year_month"] >= REGIME_CUTOFF).astype(int)

out = df[["state", "year_month", "cpi_food_mom_pct", "rolling_p90", "post_regime"] + REGRESSORS]
out = out.dropna(subset=["cpi_food_mom_pct"] + REGRESSORS).reset_index(drop=True)
out.to_csv(OUT / "bsts_model_data.csv", index=False)
print(f"Wrote bsts_model_data.csv: {len(out)} rows, {out.state.nunique()} states, "
      f"{out.year_month.min()} to {out.year_month.max()}, post-regime rows: {out.post_regime.sum()}")
