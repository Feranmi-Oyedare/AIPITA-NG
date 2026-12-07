"""
Extends the single-split evaluation in notebooks/03_bsts_single_split.ipynb with what the supervisor asked for on the single
train/test split we already ran:
  - PR-AUC alongside ROC-AUC (spikes are the minority class -- ROC-AUC
    alone can look better than it "should" under class imbalance; PR-AUC
    is the more honest metric here).
  - Interval width ("sharpness") alongside coverage -- coverage alone
    can't distinguish a genuinely informative interval from one that's
    just wide enough to always be right. Reporting both lets the
    coverage numbers actually mean something.

Does NOT refit anything -- reuses test_pred_samples.npy / test_set.csv
from the already-run notebooks/03_bsts_single_split.ipynb, same as 11_bsts_single_split_metrics.py
did. Run this after that script (or instead of 11_bsts_single_split_metrics.py,
since it's a superset of it).
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score, brier_score_loss, average_precision_score

pred_samples = np.load(str(OUT / "test_pred_samples.npy"))  # (n_samples, n_test_obs)
test = pd.read_csv(str(OUT / "test_set.csv"))

actual = test["cpi_food_mom_pct"].values
threshold = test["rolling_p90"].values  # per-row rolling threshold (already known at prediction time)

# ---- coverage AND width/sharpness together, not coverage alone ----
print("Credible interval coverage AND width (sharpness)")
print("=" * 70)
for level, lo_q, hi_q in [(0.80, 10, 90), (0.95, 2.5, 97.5)]:
    lo = np.percentile(pred_samples, lo_q, axis=0)
    hi = np.percentile(pred_samples, hi_q, axis=0)
    coverage = np.mean((actual >= lo) & (actual <= hi))
    width = hi - lo
    print(f"{int(level*100)}% CI -- nominal: {level:.2f}, actual coverage: {coverage:.3f}, "
          f"mean width: {width.mean():.2f} pp, median width: {np.median(width):.2f} pp")

# scale context for the width numbers above: how big is a "wide" interval
# relative to how much this series actually moves?
actual_sd = actual.std()
print(f"\n(for scale: test-period actual cpi_food_mom_pct has SD = {actual_sd:.2f} pp -- "
      f"compare interval widths above against this)")

# split by regime, coverage AND width both, since a wide-post-regime-only
# interval would be a different (weaker) story than uniformly sharp+calibrated
print(f"\n{'='*70}")
print("By regime:")
for label, mask in [("Pre-regime (Jan-Apr 2023)", test.post_regime == 0),
                     ("Post-regime (May 2023 onward, unlearned)", test.post_regime == 1)]:
    sub_actual = actual[mask]
    sub_samples = pred_samples[:, mask.values]
    lo95 = np.percentile(sub_samples, 2.5, axis=0)
    hi95 = np.percentile(sub_samples, 97.5, axis=0)
    cov95 = np.mean((sub_actual >= lo95) & (sub_actual <= hi95))
    width95 = (hi95 - lo95).mean()
    print(f"\n{label}: n={mask.sum()}")
    print(f"  95% CI coverage={cov95:.3f}, mean width={width95:.2f} pp, "
          f"mean predicted={sub_samples.mean():.2f}, mean actual={sub_actual.mean():.2f}")

# ---- P(spike): ROC-AUC AND PR-AUC, since spikes are the minority class ----
p_spike_bayes = (pred_samples >= threshold[None, :]).mean(axis=0)
actual_spike = (actual >= threshold).astype(int)

brier_bayes = brier_score_loss(actual_spike, p_spike_bayes)
roc_auc_bayes = roc_auc_score(actual_spike, p_spike_bayes)
pr_auc_bayes = average_precision_score(actual_spike, p_spike_bayes)
spike_rate = actual_spike.mean()

print(f"\n{'='*70}")
print(f"Bayesian model P(spike) -- Brier score:  {brier_bayes:.3f}")
print(f"Bayesian model P(spike) -- ROC-AUC:      {roc_auc_bayes:.3f}")
print(f"Bayesian model P(spike) -- PR-AUC:       {pr_auc_bayes:.3f}  "
      f"(baseline/random PR-AUC = spike rate = {spike_rate:.3f})")
print(f"Actual spike rate in test: {spike_rate:.3f}")

pd.DataFrame({
    "state": test.state, "year_month": test.year_month,
    "actual_mom_pct": actual, "rolling_threshold": threshold,
    "actual_spike": actual_spike, "p_spike_bayes": p_spike_bayes,
    "pred_mean": pred_samples.mean(axis=0),
    "pred_lo80": np.percentile(pred_samples, 10, axis=0),
    "pred_hi80": np.percentile(pred_samples, 90, axis=0),
    "pred_lo95": np.percentile(pred_samples, 2.5, axis=0),
    "pred_hi95": np.percentile(pred_samples, 97.5, axis=0),
    "width80": np.percentile(pred_samples, 90, axis=0) - np.percentile(pred_samples, 10, axis=0),
    "width95": np.percentile(pred_samples, 97.5, axis=0) - np.percentile(pred_samples, 2.5, axis=0),
}).to_csv(str(OUT / "bsts_test_predictions_v2.csv"), index=False)
print("\nWrote bsts_test_predictions_v2.csv (adds width80/width95 vs. the original)")
