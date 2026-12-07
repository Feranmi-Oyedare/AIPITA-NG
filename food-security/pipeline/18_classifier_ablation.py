"""
Independent checks against the REAL pipeline outputs.

Run order first:   python3 16_build_ablation_features.py     (creates model_features_corrected.csv,
                                               feature_sets.txt, bsts_model_data.csv)
Then:              python3 18_classifier_ablation.py

Needs in the same folder: master_panel_supply.csv, model_features_corrected.csv, feature_sets.txt
Checks:
  1. fuel_x_distance lag1/2/3 rebuilt independently from the raw panel
  2. Ablation reproduced (seed 42 as original) + multi-seed + bootstrap CI on the difference
  3. Persistence baseline computed explicitly (02_ablation.py never scores it)
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import numpy as np
import pandas as pd
from xgboost import XGBClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import roc_auc_score

TRAIN_END, TEST_START = "2022-12", "2023-01"

allf = pd.read_csv(str(OUT / "model_features_corrected.csv"))
lines = dict(l.strip().split("=", 1) for l in open(str(OUT / "feature_sets.txt")))
WITHOUT, WITH = lines["WITHOUT_SUPPLY"].split(","), lines["WITH_SUPPLY"].split(",")
df = allf[allf.spike_2m.notna()].copy()
train, test = df[df.year_month <= TRAIN_END], df[df.year_month >= TEST_START]

# ================= 1. LAG CHECK =================
print("=== 1. fuel_x_distance lag check ===")
raw = pd.read_csv(str(OUT / "master_panel_supply.csv")).sort_values(["state", "year_month"]).reset_index(drop=True)
for k in (1, 2, 3):
    raw[f"my_lag{k}"] = raw.groupby("state")["fuel_x_distance"].shift(k)
m = allf.merge(raw[["state", "year_month", "my_lag1", "my_lag2", "my_lag3"]],
               on=["state", "year_month"], how="left")
for k in (1, 2, 3):
    a, b = m[f"fuel_x_distance_lag{k}"], m[f"my_lag{k}"]
    both = a.notna() & b.notna()
    print(f"lag{k}: rows compared={both.sum()}, all match={np.allclose(a[both], b[both])}")
print("corr(lag1,lag2) =", round(m.fuel_x_distance_lag1.corr(m.fuel_x_distance_lag2), 3),
      "| corr(lag2,lag3) =", round(m.fuel_x_distance_lag2.corr(m.fuel_x_distance_lag3), 3),
      " (the old bug showed ~ -0.045 between lag1 and lag2)")
gaps = raw.groupby("state")["year_month"].apply(
    lambda s: int((np.diff(pd.PeriodIndex(s, freq="M").asi8) != 1).sum()))
print("states with non-consecutive months:", gaps[gaps > 0].to_dict() or "none")
print("fuel_x_distance features in WITHOUT set:", [c for c in WITHOUT if "fuel_x" in c] or "none (correct)")
print("fuel_x_distance features in WITH set:", [c for c in WITH if "fuel_x" in c])

# ================= 2. ABLATION =================
print(f"\n=== 2. Ablation === train={len(train)} test={len(test)} test spike rate={test.spike_2m.mean():.3f}")
ytr, yte = train.spike_2m, test.spike_2m

def logit_p(feats):
    p = Pipeline([("i", SimpleImputer(strategy="median")), ("s", StandardScaler()),
                  ("c", LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000, random_state=42))])
    p.fit(train[feats], ytr)
    return p, p.predict_proba(test[feats])[:, 1]

def xgb_p(feats, seed):
    x = XGBClassifier(n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.8,
                      colsample_bytree=0.8, scale_pos_weight=(1 - ytr.mean()) / ytr.mean(),
                      eval_metric="aucpr", random_state=seed)
    x.fit(train[feats], ytr)
    return x.predict_proba(test[feats])[:, 1]

pl_wo, pl_w = logit_p(WITHOUT)[1], None
model_w, pl_w = logit_p(WITH)
print(f"logit  without={roc_auc_score(yte, pl_wo):.3f}  with={roc_auc_score(yte, pl_w):.3f}  "
      f"corr(pred_with, pred_without)={np.corrcoef(pl_w, pl_wo)[0,1]:.3f}")
extra = [f for f in WITH if f not in WITHOUT]
coefs = dict(zip(WITH, model_w.named_steps["c"].coef_[0]))
print("logit coefs on the 10 added supply features:", {k: round(coefs[k], 3) for k in extra})

xs_wo, xs_w = {}, {}
for s in (42, 0, 1, 2, 3, 4):
    xs_wo[s], xs_w[s] = xgb_p(WITHOUT, s), xgb_p(WITH, s)
aw = [roc_auc_score(yte, xs_w[s]) for s in xs_w]
ao = [roc_auc_score(yte, xs_wo[s]) for s in xs_wo]
print(f"xgb without: seed42={ao[0]:.3f}, across seeds mean={np.mean(ao):.3f} (range {min(ao):.3f}-{max(ao):.3f})")
print(f"xgb with:    seed42={aw[0]:.3f}, across seeds mean={np.mean(aw):.3f} (range {min(aw):.3f}-{max(aw):.3f})")

# bootstrap the (with - without) AUC difference, resampling calendar months
rng = np.random.default_rng(0)
t = test.assign(l_w=pl_w, l_o=pl_wo,
                x_w=np.mean(list(xs_w.values()), axis=0), x_o=np.mean(list(xs_wo.values()), axis=0))
months = t.year_month.unique()
groups = {mth: t[t.year_month == mth] for mth in months}
d_l, d_x = [], []
for _ in range(500):
    s = pd.concat([groups[mth] for mth in rng.choice(months, len(months))])
    if s.spike_2m.nunique() < 2:
        continue
    d_l.append(roc_auc_score(s.spike_2m, s.l_w) - roc_auc_score(s.spike_2m, s.l_o))
    d_x.append(roc_auc_score(s.spike_2m, s.x_w) - roc_auc_score(s.spike_2m, s.x_o))
for name, d in (("logit", d_l), ("xgb (seed-avg)", d_x)):
    lo, md, hi = np.percentile(d, [2.5, 50, 97.5])
    print(f"{name}: AUC(with)-AUC(without) median {md:+.3f}, 95% CI [{lo:+.3f}, {hi:+.3f}]")

# ================= 3. PERSISTENCE =================
print("\n=== 3. Persistence baseline (same test rows) ===")
# NOTE: the label spike_2m is about month t+2; the most recent observed value in these
# features is cpi_food_mom_pct_lag1 (month t-1), i.e. a 3-month gap.
tr = train.dropna(subset=["cpi_food_mom_pct_lag1"])
te = test.dropna(subset=["cpi_food_mom_pct_lag1"])
thr = tr["cpi_food_mom_pct_lag1"].quantile(0.90)
flag = (te["cpi_food_mom_pct_lag1"] >= thr).astype(int)
print(f"n test rows={len(te)} | train p90 of lag1 = {thr:.3f}")
print(f"(a) binary flag (lag1 >= train p90): AUC = {roc_auc_score(te.spike_2m, flag):.3f}   <- likely the 0.428")
print(f"(b) continuous score (raw lag1):     AUC = {roc_auc_score(te.spike_2m, te.cpi_food_mom_pct_lag1):.3f}")
print(f"P(spike | flag=1) = {te.spike_2m[flag == 1].mean():.3f}  (n={int((flag == 1).sum())}) | "
      f"P(spike | flag=0) = {te.spike_2m[flag == 0].mean():.3f}  (n={int((flag == 0).sum())})")
print(f"share of test rows flagged = {flag.mean():.3f} (train p90 implies ~0.10 if stationary)")
