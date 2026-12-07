"""
Walk-forward (expanding-window) validation of the hierarchical Bayesian
model, requested before treating the single-split AUC advantage over
XGBoost/logistic as confirmed.

Design: 7 expanding-window folds covering the full test period
(2023-01 to 2024-10 -- 22 months). Each fold refits the SAME model
(identical structure to notebooks/03_bsts_single_split.ipynb / notebooks/03_bsts_single_split.ipynb) on all
data strictly before the fold's test window, then generates genuine
out-of-sample posterior-predictive forecasts for that window only.

  Fold  Train ends    Test window
  1     2022-12       2023-01 to 2023-03
  2     2023-03       2023-04 to 2023-06
  3     2023-06       2023-07 to 2023-09
  4     2023-09       2023-10 to 2023-12
  5     2023-12       2024-01 to 2024-03
  6     2024-03       2024-04 to 2024-06
  7     2024-06       2024-07 to 2024-10

Metrics are POOLED across all 7 folds' out-of-fold predictions before
computing ROC-AUC/PR-AUC (rather than averaging 7 separate per-fold AUCs),
since per-fold spike counts are small enough that per-fold AUC would be
noisy -- pooling is the standard practice for this reason.

Runtime: ~35-50s per fold x 7 folds (expanding window, so later folds
have more data and take a bit longer) -- budget ~6-7 minutes total.

NOTE: this validates the BAYESIAN model's AUC advantage specifically, per
the supervisor's comment. A fully symmetric comparison would also re-run
XGBoost/logistic with the same fold boundaries -- worth doing in
notebook 02 if the Bayesian walk-forward result holds up, but out of
scope for this script.
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import numpy as np
import pandas as pd
import pymc as pm
import arviz as az
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss

REGRESSORS = ["rainfall_pct_of_avg_lag2", "conflict_events_lag2",
              "pms_price_pct_change_mom_lag2", "fuel_x_distance_lag2"]

FOLDS = [
    ("2022-12", "2023-01", "2023-03"),
    ("2023-03", "2023-04", "2023-06"),
    ("2023-06", "2023-07", "2023-09"),
    ("2023-09", "2023-10", "2023-12"),
    ("2023-12", "2024-01", "2024-03"),
    ("2024-03", "2024-04", "2024-06"),
    ("2024-06", "2024-07", "2024-10"),
]

df = pd.read_csv(str(OUT / "bsts_model_data.csv"))
df = df.sort_values(["state", "year_month"]).reset_index(drop=True)

# Fixed state universe across all folds (same 37 states throughout the
# panel), so `alpha[state_idx]` indexes consistently fold to fold.
states = sorted(df.state.unique())
state_idx_map = {s: i for i, s in enumerate(states)}
df["state_idx"] = df["state"].map(state_idx_map)
n_states = len(states)


def fit_and_predict(train, test):
    """Refit the hierarchical model on `train`, return posterior-predictive
    samples for `test` -- (n_samples, n_test_rows)."""
    X_train_raw = train[REGRESSORS].values
    X_mean, X_std = X_train_raw.mean(axis=0), X_train_raw.std(axis=0)
    X_train = (X_train_raw - X_mean) / X_std
    X_test = (test[REGRESSORS].values - X_mean) / X_std

    y_train = train["cpi_food_mom_pct"].values
    regime_train = train["post_regime"].values.astype(int)
    state_idx_train = train["state_idx"].values

    with pm.Model():
        alpha_pop = pm.Normal("alpha_pop", mu=y_train.mean(), sigma=2.0)
        sigma_alpha = pm.HalfNormal("sigma_alpha", sigma=2.0)
        alpha_offset = pm.Normal("alpha_offset", mu=0, sigma=1.0, shape=n_states)
        alpha = pm.Deterministic("alpha", alpha_pop + sigma_alpha * alpha_offset)

        beta_pre = pm.Normal("beta_pre", mu=0, sigma=1.0, shape=len(REGRESSORS))
        beta_post = pm.Normal("beta_post", mu=0, sigma=1.0, shape=len(REGRESSORS))
        beta = pm.math.switch(regime_train[:, None] == 1, beta_post, beta_pre)
        regression = (X_train * beta).sum(axis=1)

        mu = alpha[state_idx_train] + regression
        sigma_obs = pm.HalfNormal("sigma_obs", sigma=2.0)
        pm.Normal("y_obs", mu=mu, sigma=sigma_obs, observed=y_train)

        trace = pm.sample(draws=1500, tune=1500, chains=4, cores=4, target_accept=0.9,
                           random_seed=42, progressbar=False)

    full_summary = az.summary(trace)
    bad_rhat = int((full_summary["r_hat"] > 1.01).sum())

    alpha_samples = trace.posterior["alpha"].values.reshape(-1, n_states)
    beta_pre_samples = trace.posterior["beta_pre"].values.reshape(-1, len(REGRESSORS))
    beta_post_samples = trace.posterior["beta_post"].values.reshape(-1, len(REGRESSORS))
    sigma_obs_samples = trace.posterior["sigma_obs"].values.reshape(-1)

    n_samples = alpha_samples.shape[0]
    state_idx_test = test["state_idx"].values
    regime_test = test["post_regime"].values.astype(int)

    pred_samples = np.zeros((n_samples, len(test)))
    for i in range(n_samples):
        beta_i = np.where(regime_test[:, None] == 1, beta_post_samples[i], beta_pre_samples[i])
        mu_i = alpha_samples[i, state_idx_test] + (X_test * beta_i).sum(axis=1)
        pred_samples[i] = np.random.normal(mu_i, sigma_obs_samples[i])

    return pred_samples, bad_rhat


fold_rows = []
pooled = []

for fold_i, (train_end, test_start, test_end) in enumerate(FOLDS, start=1):
    train = df[df.year_month <= train_end].copy()
    test = df[(df.year_month >= test_start) & (df.year_month <= test_end)].copy()
    print(f"\nFold {fold_i}: train <= {train_end} (n={len(train)}), "
          f"test {test_start}..{test_end} (n={len(test)})")

    pred_samples, bad_rhat = fit_and_predict(train, test)
    print(f"  r_hat > 1.01: {bad_rhat}/85")

    actual = test["cpi_food_mom_pct"].values
    threshold = test["rolling_p90"].values
    actual_spike = (actual >= threshold).astype(int)
    p_spike = (pred_samples >= threshold[None, :]).mean(axis=0)

    lo95 = np.percentile(pred_samples, 2.5, axis=0)
    hi95 = np.percentile(pred_samples, 97.5, axis=0)
    lo80 = np.percentile(pred_samples, 10, axis=0)
    hi80 = np.percentile(pred_samples, 90, axis=0)
    cov95 = np.mean((actual >= lo95) & (actual <= hi95))
    cov80 = np.mean((actual >= lo80) & (actual <= hi80))
    width95 = (hi95 - lo95).mean()
    width80 = (hi80 - lo80).mean()

    fold_rows.append({
        "fold": fold_i, "train_end": train_end, "test_start": test_start, "test_end": test_end,
        "n_train": len(train), "n_test": len(test), "bad_rhat": bad_rhat,
        "n_spikes": int(actual_spike.sum()), "spike_rate": actual_spike.mean(),
        "cov80": cov80, "width80": width80, "cov95": cov95, "width95": width95,
        "mean_pred": pred_samples.mean(), "mean_actual": actual.mean(),
    })

    pooled.append(pd.DataFrame({
        "fold": fold_i, "state": test.state.values, "year_month": test.year_month.values,
        "actual": actual, "threshold": threshold, "actual_spike": actual_spike, "p_spike": p_spike,
        "pred_mean": pred_samples.mean(axis=0), "lo95": lo95, "hi95": hi95, "lo80": lo80, "hi80": hi80,
    }))

fold_df = pd.DataFrame(fold_rows)
pooled_df = pd.concat(pooled, ignore_index=True)

print("\n" + "=" * 78)
print("PER-FOLD RESULTS")
print("=" * 78)
print(fold_df.to_string(index=False))

# ---- pooled metrics across all folds (the headline numbers) ----
pooled_roc_auc = roc_auc_score(pooled_df.actual_spike, pooled_df.p_spike)
pooled_pr_auc = average_precision_score(pooled_df.actual_spike, pooled_df.p_spike)
pooled_brier = brier_score_loss(pooled_df.actual_spike, pooled_df.p_spike)
pooled_cov95 = np.mean((pooled_df.actual >= pooled_df.lo95) & (pooled_df.actual <= pooled_df.hi95))
pooled_cov80 = np.mean((pooled_df.actual >= pooled_df.lo80) & (pooled_df.actual <= pooled_df.hi80))
pooled_width95 = (pooled_df.hi95 - pooled_df.lo95).mean()
pooled_width80 = (pooled_df.hi80 - pooled_df.lo80).mean()

print("\n" + "=" * 78)
print("POOLED, ALL 7 FOLDS (this is the number to report)")
print("=" * 78)
print(f"n = {len(pooled_df)}, spikes = {int(pooled_df.actual_spike.sum())} "
      f"({pooled_df.actual_spike.mean():.3f} rate)")
print(f"ROC-AUC:  {pooled_roc_auc:.3f}")
print(f"PR-AUC:   {pooled_pr_auc:.3f}  (baseline = spike rate = {pooled_df.actual_spike.mean():.3f})")
print(f"Brier:    {pooled_brier:.3f}")
print(f"80% CI -- coverage: {pooled_cov80:.3f}, mean width: {pooled_width80:.2f} pp")
print(f"95% CI -- coverage: {pooled_cov95:.3f}, mean width: {pooled_width95:.2f} pp")

fold_df.to_csv(str(OUT / "bsts_walkforward_fold_results.csv"), index=False)
pooled_df.to_csv(str(OUT / "bsts_walkforward_pooled_predictions.csv"), index=False)
print("\nWrote bsts_walkforward_fold_results.csv and bsts_walkforward_pooled_predictions.csv")
