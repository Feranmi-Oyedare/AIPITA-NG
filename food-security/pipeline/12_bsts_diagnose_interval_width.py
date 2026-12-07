"""
Two things to pin down before we can write up the walk-forward result
honestly:

  A) Is the single-split's huge post-regime interval width (mean 18pp vs
     median 7pp) driven by a small number of rows with extreme
     standardized regressor values (train-only standardization applied to
     post-regime rows that may be out-of-distribution)? If so, which
     rows/states/months, and which regressor is the culprit?

  B) What's actually going wrong in walk-forward folds 3 and 5 (the two
     that catastrophically miscalibrated -- fold 3: mean predicted -0.92
     vs actual 3.18)? Concentrated in a few states, or broad-based?

Run this after notebooks/03_bsts_single_split.ipynb (part A) and 14_bsts_walk_forward.py
(part B) -- needs their saved outputs.
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import numpy as np
import pandas as pd

REGRESSORS = ["rainfall_pct_of_avg_lag2", "conflict_events_lag2",
              "pms_price_pct_change_mom_lag2", "fuel_x_distance_lag2"]

print("=" * 78)
print("PART A -- single-split: what's driving the huge interval widths?")
print("=" * 78)

test = pd.read_csv(str(OUT / "test_set.csv"))
X_mean = np.load(str(OUT / "X_mean_train.npy"))
X_std = np.load(str(OUT / "X_std_train.npy"))
pred_samples = np.load(str(OUT / "test_pred_samples.npy"))

X_test_raw = test[REGRESSORS].values
X_test_z = (X_test_raw - X_mean) / X_std  # standardized against TRAIN stats

width95 = np.percentile(pred_samples, 97.5, axis=0) - np.percentile(pred_samples, 2.5, axis=0)
test = test.copy()
test["width95"] = width95
for i, col in enumerate(REGRESSORS):
    test[f"z_{col}"] = X_test_z[:, i]
test["max_abs_z"] = np.abs(X_test_z).max(axis=1)

print(f"\nCorrelation between width95 and max |standardized regressor value| per row: "
      f"{test['width95'].corr(test['max_abs_z']):.3f}")

print("\nTop 15 widest-interval rows -- state, month, width, and which regressor is most extreme:")
top = test.nlargest(15, "width95").copy()
top["worst_regressor"] = top[[f"z_{c}" for c in REGRESSORS]].abs().idxmax(axis=1).str.replace("z_", "")
top["worst_z"] = top[[f"z_{c}" for c in REGRESSORS]].abs().max(axis=1)
print(top[["state", "year_month", "width95", "worst_regressor", "worst_z"]].to_string(index=False))

print(f"\nHow many post-regime rows have max |z| > 4 (far outside train distribution)? "
      f"{(test[test.post_regime==1]['max_abs_z'] > 4).sum()} / {(test.post_regime==1).sum()}")
print(f"How many pre-regime rows have max |z| > 4?                                    "
      f"{(test[test.post_regime==0]['max_abs_z'] > 4).sum()} / {(test.post_regime==0).sum()}")

print("\n" + "=" * 78)
print("PART B -- walk-forward: what's driving folds 3 and 5's miscalibration?")
print("=" * 78)

pooled = pd.read_csv(str(OUT / "bsts_walkforward_pooled_predictions.csv"))
for fold_i in [3, 5]:
    sub = pooled[pooled.fold == fold_i].copy()
    sub["miss"] = sub.actual - sub.pred_mean
    print(f"\nFold {fold_i}: worst 10 rows by |actual - predicted|")
    print(sub.reindex(sub["miss"].abs().sort_values(ascending=False).index)
          [["state", "year_month", "actual", "pred_mean", "miss", "actual_spike"]]
          .head(10).to_string(index=False))
    print(f"  -> states involved in worst 10: {sorted(sub.reindex(sub['miss'].abs().sort_values(ascending=False).index)['state'].head(10).unique())}")
    print(f"  -> fold {fold_i} overall: mean actual={sub.actual.mean():.2f}, mean predicted={sub.pred_mean.mean():.2f}, "
          f"n states represented={sub.state.nunique()}")
