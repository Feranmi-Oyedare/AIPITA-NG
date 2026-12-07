"""
Fixes the width-blowup bug found in 12_bsts_diagnose_interval_width.py: test
rows are standardized using TRAIN-only (pre-shock, 2018-2022) mean/std, so
post-shock fuel-linked regressor values land 28-42 standard deviations out
-- not "large", just outside anything the linear scaling can meaningfully
represent. That blows up predictive variance for those specific rows
(correlation between width95 and max|z| was 0.955), which is almost
certainly what inflated the original 94.8%/94.9% "coverage" numbers.

This does NOT refit the model -- reuses the already-sampled posterior
(bsts_train_trace.nc) and just clips the standardized test regressors to
+/-5 before generating predictions, so predictive variance can no longer
be driven by an out-of-support X value multiplying beta's uncertainty.

IMPORTANT: this fixes the ARTIFACTUAL width blow-up. It does NOT fix -- and
is not intended to fix -- the model's inability to extrapolate to a
genuinely novel regime; the point forecast for extreme post-shock rows
will likely still be off (honestly so). What this isolates is whether the
model's uncertainty, once no longer numerically distorted, is actually
informative or not.

Compare the printed "BEFORE" vs "AFTER" blocks directly.
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import numpy as np
import pandas as pd
import arviz as az
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss

REGRESSORS = ["rainfall_pct_of_avg_lag2", "conflict_events_lag2",
              "pms_price_pct_change_mom_lag2", "fuel_x_distance_lag2"]
CLIP_Z = 5.0

test = pd.read_csv(str(OUT / "test_set.csv"))
X_mean = np.load(str(OUT / "X_mean_train.npy"))
X_std = np.load(str(OUT / "X_std_train.npy"))
pred_samples_before = np.load(str(OUT / "test_pred_samples.npy"))

trace = az.from_netcdf(str(OUT / "bsts_train_trace.nc"))
with open(str(OUT / "states_list.txt")) as f:
    states = f.read().splitlines()
n_states = len(states)
state_idx_map = {s: i for i, s in enumerate(states)}

alpha_samples = trace.posterior["alpha"].values.reshape(-1, n_states)
beta_pre_samples = trace.posterior["beta_pre"].values.reshape(-1, len(REGRESSORS))
beta_post_samples = trace.posterior["beta_post"].values.reshape(-1, len(REGRESSORS))
sigma_obs_samples = trace.posterior["sigma_obs"].values.reshape(-1)
n_samples = alpha_samples.shape[0]

state_idx_test = test["state"].map(state_idx_map).values
regime_test = test["post_regime"].values.astype(int)

X_test_raw = test[REGRESSORS].values
X_test_z = (X_test_raw - X_mean) / X_std
n_clipped = int((np.abs(X_test_z) > CLIP_Z).any(axis=1).sum())
print(f"Rows with at least one |z| > {CLIP_Z} (getting clipped): {n_clipped} / {len(test)}")
X_test_z_clipped = np.clip(X_test_z, -CLIP_Z, CLIP_Z)

pred_samples_after = np.zeros((n_samples, len(test)))
for i in range(n_samples):
    beta_i = np.where(regime_test[:, None] == 1, beta_post_samples[i], beta_pre_samples[i])
    mu_i = alpha_samples[i, state_idx_test] + (X_test_z_clipped * beta_i).sum(axis=1)
    pred_samples_after[i] = np.random.normal(mu_i, sigma_obs_samples[i])


def report(label, pred_samples):
    actual = test["cpi_food_mom_pct"].values
    threshold = test["rolling_p90"].values
    actual_spike = (actual >= threshold).astype(int)
    p_spike = (pred_samples >= threshold[None, :]).mean(axis=0)

    lo95 = np.percentile(pred_samples, 2.5, axis=0)
    hi95 = np.percentile(pred_samples, 97.5, axis=0)
    cov95 = np.mean((actual >= lo95) & (actual <= hi95))
    width95 = (hi95 - lo95).mean()
    med_width95 = np.median(hi95 - lo95)

    roc_auc = roc_auc_score(actual_spike, p_spike)
    pr_auc = average_precision_score(actual_spike, p_spike)
    brier = brier_score_loss(actual_spike, p_spike)

    print(f"\n{label}")
    print(f"  95% CI coverage: {cov95:.3f}  |  mean width: {width95:.2f} pp  |  median width: {med_width95:.2f} pp")
    print(f"  ROC-AUC: {roc_auc:.3f}  |  PR-AUC: {pr_auc:.3f}  |  Brier: {brier:.3f}")

    # post-regime breakdown specifically, since that's where the artifact lived
    mask = test.post_regime.values == 1
    cov95_post = np.mean((actual[mask] >= lo95[mask]) & (actual[mask] <= hi95[mask]))
    width95_post = (hi95[mask] - lo95[mask]).mean()
    print(f"  Post-regime only: coverage={cov95_post:.3f}, mean width={width95_post:.2f} pp, "
          f"mean predicted={pred_samples[:, mask].mean():.2f}, mean actual={actual[mask].mean():.2f}")
    return pred_samples.mean(axis=0), lo95, hi95


print("=" * 78)
before = report("BEFORE (original, unclipped standardization)", pred_samples_before)
print()
after = report(f"AFTER (test regressors clipped to +/-{CLIP_Z} SD before prediction)", pred_samples_after)

pd.DataFrame({
    "state": test.state, "year_month": test.year_month, "post_regime": test.post_regime,
    "actual": test.cpi_food_mom_pct,
    "pred_mean_before": before[0], "lo95_before": before[1], "hi95_before": before[2],
    "pred_mean_after": after[0], "lo95_after": after[1], "hi95_after": after[2],
}).to_csv(str(OUT / "bsts_before_after_clipping.csv"), index=False)
print("\nWrote bsts_before_after_clipping.csv for row-by-row comparison")
