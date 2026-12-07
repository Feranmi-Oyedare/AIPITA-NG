"""
Attempts a principled remedy for the beta_post instability diagnosed from
14_bsts_walk_forward.py's fold 3 (Jul-Sep 2023): with only ~2 months of
post-regime training data, beta_post -- estimated as a fully independent
Normal(0,1) coefficient -- had just enough data to move away from its
prior, but nowhere near enough to be estimated reliably, producing a
sign-flipped, wildly wrong extrapolation (predicted mean -0.92 vs actual
3.18).

THE REMEDY -- adaptive shrinkage via a non-centered hierarchical
reparametrization:

    beta_post = beta_pre + delta_post
    delta_post = sigma_delta * delta_offset      (non-centered)
    delta_offset ~ Normal(0, 1)
    sigma_delta ~ HalfNormal(0.5)                 <- LEARNED, not fixed

Instead of beta_post being independently free to take any value its own
vague prior allows, it's now anchored to beta_pre by default, and only
permitted to diverge by an amount (sigma_delta) that the data itself
supports. With very little post-regime data (fold 3's problem case),
sigma_delta has little to inform it and stays small -> beta_post shrinks
back toward beta_pre, a far safer fallback than an untethered estimate.
With ample post-regime data (later folds), sigma_delta can grow and
delta_post can genuinely reflect regime-specific dynamics. This is
standard partial-pooling logic applied to the pre/post coefficients
themselves, not a new feature or new data -- squarely a modeling/
regularization change, not the feature engineering the supervisor asked to hold
off on.

ALSO FIXED HERE: the standardized-regressor clipping (+/-5 SD) from
12_bsts_diagnose_interval_width.py / 09_fix_and_compare_clipping.py is
folded in for both train and test, so this run isn't confounded by the
earlier width-blowup artifact -- any remaining fold 3/5 problems here are
attributable to the shrinkage question specifically, not the standard-
ization bug.

Same 7 folds, same metrics, same pooling logic as 14_bsts_walk_forward.py.
Run that script first: the comparison table below reads its pooled
predictions. Writes to different filenames so both runs are kept.

Runtime: similar to 14_bsts_walk_forward.py, ~35-50s/fold x 7 folds.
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

CLIP_Z = 5.0
SIGMA_DELTA_PRIOR = 0.5  # tune tighter (e.g. 0.3) for more conservative shrinkage

df = pd.read_csv(str(OUT / "bsts_model_data.csv"))
df = df.sort_values(["state", "year_month"]).reset_index(drop=True)

states = sorted(df.state.unique())
state_idx_map = {s: i for i, s in enumerate(states)}
df["state_idx"] = df["state"].map(state_idx_map)
n_states = len(states)


def fit_and_predict(train, test):
    """Refit the SHRINKAGE model on `train`, return posterior-predictive
    samples for `test` -- (n_samples, n_test_rows). Also returns the
    posterior mean/sd of sigma_delta so we can see, per fold, how much
    shrinkage the data actually supported."""
    X_train_raw = train[REGRESSORS].values
    X_mean, X_std = X_train_raw.mean(axis=0), X_train_raw.std(axis=0)
    X_train = np.clip((X_train_raw - X_mean) / X_std, -CLIP_Z, CLIP_Z)
    X_test = np.clip((test[REGRESSORS].values - X_mean) / X_std, -CLIP_Z, CLIP_Z)

    y_train = train["cpi_food_mom_pct"].values
    regime_train = train["post_regime"].values.astype(int)
    state_idx_train = train["state_idx"].values

    with pm.Model():
        alpha_pop = pm.Normal("alpha_pop", mu=y_train.mean(), sigma=2.0)
        sigma_alpha = pm.HalfNormal("sigma_alpha", sigma=2.0)
        alpha_offset = pm.Normal("alpha_offset", mu=0, sigma=1.0, shape=n_states)
        alpha = pm.Deterministic("alpha", alpha_pop + sigma_alpha * alpha_offset)

        beta_pre = pm.Normal("beta_pre", mu=0, sigma=1.0, shape=len(REGRESSORS))

        # --- adaptive shrinkage: beta_post anchored to beta_pre, allowed
        # to diverge only by an amount the post-regime data itself supports ---
        sigma_delta = pm.HalfNormal("sigma_delta", sigma=SIGMA_DELTA_PRIOR)
        delta_offset = pm.Normal("delta_offset", mu=0, sigma=1.0, shape=len(REGRESSORS))
        delta_post = pm.Deterministic("delta_post", sigma_delta * delta_offset)
        beta_post = pm.Deterministic("beta_post", beta_pre + delta_post)

        beta = pm.math.switch(regime_train[:, None] == 1, beta_post, beta_pre)
        regression = (X_train * beta).sum(axis=1)

        mu = alpha[state_idx_train] + regression
        sigma_obs = pm.HalfNormal("sigma_obs", sigma=2.0)
        pm.Normal("y_obs", mu=mu, sigma=sigma_obs, observed=y_train)

        trace = pm.sample(draws=1500, tune=1500, chains=4, cores=4, target_accept=0.9,
                           random_seed=42, progressbar=False)

    full_summary = az.summary(trace)
    bad_rhat = int((full_summary["r_hat"] > 1.01).sum())
    sigma_delta_mean = float(trace.posterior["sigma_delta"].values.mean())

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

    return pred_samples, bad_rhat, sigma_delta_mean


fold_rows = []
pooled = []

for fold_i, (train_end, test_start, test_end) in enumerate(FOLDS, start=1):
    train = df[df.year_month <= train_end].copy()
    test = df[(df.year_month >= test_start) & (df.year_month <= test_end)].copy()
    n_post_train = int(train.post_regime.sum())
    print(f"\nFold {fold_i}: train <= {train_end} (n={len(train)}, {n_post_train} post-regime rows), "
          f"test {test_start}..{test_end} (n={len(test)})")

    pred_samples, bad_rhat, sigma_delta_mean = fit_and_predict(train, test)
    print(f"  r_hat > 1.01: {bad_rhat}/85  |  posterior mean sigma_delta: {sigma_delta_mean:.3f} "
          f"(near 0 = shrunk to beta_pre, larger = data supported real divergence)")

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
        "n_train": len(train), "n_post_train": n_post_train, "n_test": len(test), "bad_rhat": bad_rhat,
        "sigma_delta_mean": sigma_delta_mean,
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

print("\n" + "=" * 90)
print("PER-FOLD RESULTS (shrinkage model)")
print("=" * 90)
print(fold_df.to_string(index=False))

pooled_roc_auc = roc_auc_score(pooled_df.actual_spike, pooled_df.p_spike)
pooled_pr_auc = average_precision_score(pooled_df.actual_spike, pooled_df.p_spike)
pooled_brier = brier_score_loss(pooled_df.actual_spike, pooled_df.p_spike)
pooled_cov95 = np.mean((pooled_df.actual >= pooled_df.lo95) & (pooled_df.actual <= pooled_df.hi95))
pooled_cov80 = np.mean((pooled_df.actual >= pooled_df.lo80) & (pooled_df.actual <= pooled_df.hi80))
pooled_width95 = (pooled_df.hi95 - pooled_df.lo95).mean()
pooled_width80 = (pooled_df.hi80 - pooled_df.lo80).mean()

def pooled_metrics(d):
    return {
        "ROC-AUC": roc_auc_score(d.actual_spike, d.p_spike),
        "PR-AUC": average_precision_score(d.actual_spike, d.p_spike),
        "Brier": brier_score_loss(d.actual_spike, d.p_spike),
        "cov80": np.mean((d.actual >= d.lo80) & (d.actual <= d.hi80)),
        "width80": (d.hi80 - d.lo80).mean(),
        "cov95": np.mean((d.actual >= d.lo95) & (d.actual <= d.hi95)),
        "width95": (d.hi95 - d.lo95).mean(),
    }

shrink = pooled_metrics(pooled_df)
try:
    orig = pooled_metrics(pd.read_csv(OUT / "bsts_walkforward_pooled_predictions.csv"))
except FileNotFoundError:
    orig = {k: float("nan") for k in shrink}
    print("bsts_walkforward_pooled_predictions.csv not found -- run 14_bsts_walk_forward.py first")

print("\n" + "=" * 90)
print("POOLED, ALL 7 FOLDS -- SHRINKAGE MODEL vs. ORIGINAL (independent beta_post, step 14)")
print("=" * 90)
print(f"{'metric':<14}{'original':>12}{'shrinkage':>12}")
for k in shrink:
    print(f"{k:<14}{orig[k]:>12.3f}{shrink[k]:>12.3f}")

fold_df.to_csv(str(OUT / "bsts_walkforward_shrinkage_fold_results.csv"), index=False)
pooled_df.to_csv(str(OUT / "bsts_walkforward_shrinkage_pooled_predictions.csv"), index=False)
print("\nWrote bsts_walkforward_shrinkage_fold_results.csv and "
      "bsts_walkforward_shrinkage_pooled_predictions.csv")
