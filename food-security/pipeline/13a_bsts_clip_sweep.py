"""
Sensitivity of the single-split Bayesian results to the clipping threshold.

Re-uses the posterior from notebooks/03_bsts_single_split.ipynb
(bsts_train_trace.nc) without refitting. Standardized test regressors are
clipped at each threshold in CLIPS (None = unclipped) before generating
posterior-predictive draws, and coverage, interval width and spike
discrimination are recomputed. Also reports how many training and test rows
exceed 5 SD, and the largest standardized value per regressor in the test
period.

Output: outputs/bsts_clip_sweep.csv
"""
from paths import OUT
import numpy as np
import pandas as pd
import arviz as az
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss

REGRESSORS = ["rainfall_pct_of_avg_lag2", "conflict_events_lag2",
              "pms_price_pct_change_mom_lag2", "fuel_x_distance_lag2"]
CLIPS = [None, 3.0, 4.0, 5.0, 7.0]
SEED = 42

test = pd.read_csv(OUT / "test_set.csv")
X_mean = np.load(OUT / "X_mean_train.npy")
X_std = np.load(OUT / "X_std_train.npy")
trace = az.from_netcdf(OUT / "bsts_train_trace.nc")
states = (OUT / "states_list.txt").read_text().splitlines()
state_idx = test["state"].map({s: i for i, s in enumerate(states)}).values
regime = test["post_regime"].values.astype(int)

post = trace.posterior
alpha = post["alpha"].values.reshape(-1, len(states))
beta_pre = post["beta_pre"].values.reshape(-1, len(REGRESSORS))
beta_post = post["beta_post"].values.reshape(-1, len(REGRESSORS))
sigma = post["sigma_obs"].values.reshape(-1)

# how extreme are the standardized values?
data = pd.read_csv(OUT / "bsts_model_data.csv")
train = data[data.year_month <= "2022-12"]
z_train = (train[REGRESSORS].values - X_mean) / X_std
z_test = (test[REGRESSORS].values - X_mean) / X_std
print(f"Rows with any |z| > 5: train {int((np.abs(z_train) > 5).any(axis=1).sum())} / {len(train)}, "
      f"test {int((np.abs(z_test) > 5).any(axis=1).sum())} / {len(test)}")
for j, r in enumerate(REGRESSORS):
    print(f"  max |z| in test, {r}: {np.abs(z_test[:, j]).max():.1f}")

actual = test["cpi_food_mom_pct"].values
threshold = test["rolling_p90"].values
spike = (actual >= threshold).astype(int)
is_post = regime == 1

rows = []
for clip in CLIPS:
    z = z_test if clip is None else np.clip(z_test, -clip, clip)
    rng = np.random.default_rng(SEED)
    beta = np.where(is_post[None, :, None], beta_post[:, None, :], beta_pre[:, None, :])
    mu = alpha[:, state_idx] + (z[None, :, :] * beta).sum(axis=2)
    draws = rng.normal(mu, sigma[:, None])
    lo, hi = np.percentile(draws, [2.5, 97.5], axis=0)
    inside = (actual >= lo) & (actual <= hi)
    p_spike = (draws >= threshold[None, :]).mean(axis=0)
    rows.append({
        "clip_sd": "unclipped" if clip is None else clip,
        "rows_clipped": 0 if clip is None else int((np.abs(z_test) > clip).any(axis=1).sum()),
        "cov95": inside.mean(), "cov95_post": inside[is_post].mean(),
        "mean_width95": (hi - lo).mean(), "median_width95": np.median(hi - lo),
        "mean_width95_post": (hi - lo)[is_post].mean(),
        "roc_auc": roc_auc_score(spike, p_spike), "pr_auc": average_precision_score(spike, p_spike),
        "brier": brier_score_loss(spike, p_spike),
    })

res = pd.DataFrame(rows)
res.to_csv(OUT / "bsts_clip_sweep.csv", index=False)
print(res.round(3).to_string(index=False))
