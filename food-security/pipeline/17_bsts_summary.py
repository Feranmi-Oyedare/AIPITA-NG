"""
Hierarchical Bayesian model: single split and seven-fold walk-forward
validation in one pass, with standardised test regressors both unclipped and
clipped to +/-5 SD, reported side by side.

Expects bsts_model_data.csv (from 10_build_bsts_data.py).

Outputs:
  - bsts_single_split_results.csv   (coverage, AUC, clipped vs unclipped)
  - bsts_walkforward_results.csv    (per-fold + pooled)
  - bsts_summary.txt                (printed summary, copy back to report)
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import numpy as np
import pandas as pd
import pymc as pm
import arviz as az
from sklearn.metrics import roc_auc_score, brier_score_loss

df = pd.read_csv(str(OUT / "bsts_model_data.csv")).sort_values(["state","year_month"]).reset_index(drop=True)
states = sorted(df.state.unique())
state_idx_map = {s: i for i, s in enumerate(states)}
df["state_idx"] = df["state"].map(state_idx_map)
n_states = len(states)

REGRESSORS = ["rainfall_pct_of_avg_lag2", "conflict_events_lag2",
              "pms_price_pct_change_mom_lag2", "fuel_x_distance_lag2"]

def fit_model(train_df, draws=1500, tune=1500, chains=4):
    X_raw = train_df[REGRESSORS].values
    X_mean, X_std = X_raw.mean(axis=0), X_raw.std(axis=0)
    X = (X_raw - X_mean) / X_std
    y = train_df["cpi_food_mom_pct"].values
    regime = train_df["post_regime"].values.astype(int)
    sidx = train_df["state_idx"].values

    with pm.Model() as m:
        alpha_pop = pm.Normal("alpha_pop", mu=y.mean(), sigma=2.0)
        sigma_alpha = pm.HalfNormal("sigma_alpha", sigma=2.0)
        alpha_offset = pm.Normal("alpha_offset", mu=0, sigma=1.0, shape=n_states)
        alpha = pm.Deterministic("alpha", alpha_pop + sigma_alpha * alpha_offset)
        beta_pre = pm.Normal("beta_pre", mu=0, sigma=1.0, shape=len(REGRESSORS))
        beta_post = pm.Normal("beta_post", mu=0, sigma=1.0, shape=len(REGRESSORS))
        beta = pm.math.switch(regime[:, None] == 1, beta_post, beta_pre)
        mu = alpha[sidx] + (X * beta).sum(axis=1)
        sigma_obs = pm.HalfNormal("sigma_obs", sigma=2.0)
        pm.Normal("y_obs", mu=mu, sigma=sigma_obs, observed=y)
        trace = pm.sample(draws=draws, tune=tune, chains=chains, cores=chains,
                           target_accept=0.9, random_seed=42, progressbar=False)
    return trace, X_mean, X_std

def predict(trace, test_df, X_mean, X_std, clip_sd=None):
    X_raw = test_df[REGRESSORS].values
    X = (X_raw - X_mean) / X_std
    if clip_sd is not None:
        X = np.clip(X, -clip_sd, clip_sd)
    alpha_s = trace.posterior["alpha"].values.reshape(-1, n_states)
    bpre = trace.posterior["beta_pre"].values.reshape(-1, len(REGRESSORS))
    bpost = trace.posterior["beta_post"].values.reshape(-1, len(REGRESSORS))
    sobs = trace.posterior["sigma_obs"].values.reshape(-1)
    sidx = test_df["state_idx"].values
    regime = test_df["post_regime"].values.astype(int)
    n = alpha_s.shape[0]
    preds = np.zeros((n, len(test_df)))
    for i in range(n):
        b = np.where(regime[:, None] == 1, bpost[i], bpre[i])
        mu = alpha_s[i, sidx] + (X * b).sum(axis=1)
        preds[i] = np.random.normal(mu, sobs[i])
    return preds

def evaluate(preds, test_df, label):
    actual = test_df["cpi_food_mom_pct"].values
    thr = test_df["rolling_p90"].values
    actual_spike = (actual >= thr).astype(int)
    p_spike = (preds >= thr[None,:]).mean(axis=0)
    row = {"label": label, "n": len(test_df)}
    for lvl, lo_q, hi_q in [(80,10,90),(95,2.5,97.5)]:
        lo = np.percentile(preds, lo_q, axis=0); hi = np.percentile(preds, hi_q, axis=0)
        row[f"cov{lvl}"] = float(np.mean((actual>=lo)&(actual<=hi)))
        row[f"width{lvl}"] = float(np.mean(hi-lo))
    try:
        row["auc"] = roc_auc_score(actual_spike, p_spike)
    except ValueError:
        row["auc"] = np.nan
    row["pr_auc"] = None  # fill via average_precision_score if needed
    row["brier"] = brier_score_loss(actual_spike, p_spike)
    row["spike_rate"] = actual_spike.mean()
    return row

# ============ SINGLE SPLIT ============
train = df[df.year_month <= "2022-12"].copy()
test = df[df.year_month >= "2023-01"].copy()
print(f"Single split -- train n={len(train)} (post-regime rows: {train.post_regime.sum()}), test n={len(test)}")

trace, X_mean, X_std = fit_model(train)
bad_rhat = (az.summary(trace)["r_hat"] > 1.01).sum()
print(f"r_hat > 1.01: {bad_rhat} / {len(az.summary(trace))}")

preds_unclipped = predict(trace, test, X_mean, X_std, clip_sd=None)
preds_clipped = predict(trace, test, X_mean, X_std, clip_sd=5.0)

results = []
results.append(evaluate(preds_unclipped, test, "single_split_unclipped"))
results.append(evaluate(preds_clipped, test, "single_split_clipped_5sd"))
pd.DataFrame(results).to_csv(str(OUT / "bsts_single_split_results.csv"), index=False)
print(pd.DataFrame(results).to_string())

# ============ WALK-FORWARD (7 folds, expanding window, refit each) ============
fold_bounds = [
    ("2022-12","2023-01","2023-03"), ("2023-03","2023-04","2023-06"),
    ("2023-06","2023-07","2023-09"), ("2023-09","2023-10","2023-12"),
    ("2023-12","2024-01","2024-03"), ("2024-03","2024-04","2024-06"),
    ("2024-06","2024-07","2024-10"),
]
wf_results = []
all_preds_pooled = []
all_test_pooled = []
for i,(train_end, test_start, test_end) in enumerate(fold_bounds, 1):
    tr = df[df.year_month <= train_end].copy()
    te = df[(df.year_month >= test_start) & (df.year_month <= test_end)].copy()
    print(f"\nFold {i}: train<= {train_end} (n={len(tr)}, post-regime={tr.post_regime.sum()}), test {test_start}..{test_end} (n={len(te)})")
    tr_trace, tr_mean, tr_std = fit_model(tr, draws=1500, tune=1500, chains=4)
    bad = (az.summary(tr_trace)["r_hat"] > 1.01).sum()
    preds = predict(tr_trace, te, tr_mean, tr_std, clip_sd=5.0)  # use documented clipped version
    row = evaluate(preds, te, f"fold{i}")
    row["bad_rhat"] = int(bad)
    wf_results.append(row)
    all_preds_pooled.append(preds)
    all_test_pooled.append(te)
    print(row)

wf_df = pd.DataFrame(wf_results)
wf_df.to_csv(str(OUT / "bsts_walkforward_results.csv"), index=False)

# pooled across all folds
pooled_test = pd.concat(all_test_pooled, ignore_index=True)
pooled_preds = np.concatenate(all_preds_pooled, axis=1)
pooled_row = evaluate(pooled_preds, pooled_test, "pooled_all_folds")
print("\nPOOLED:", pooled_row)
pd.DataFrame([pooled_row]).to_csv(str(OUT / "bsts_walkforward_pooled_new.csv"), index=False)

with open(str(OUT / "bsts_summary.txt"),"w") as f:
    f.write("SINGLE SPLIT:\n" + pd.DataFrame(results).to_string() + "\n\n")
    f.write("WALK-FORWARD PER FOLD:\n" + wf_df.to_string() + "\n\n")
    f.write("WALK-FORWARD POOLED:\n" + pd.DataFrame([pooled_row]).to_string() + "\n")

print("\nDone. Copy bsts_summary.txt content back to report results.")
