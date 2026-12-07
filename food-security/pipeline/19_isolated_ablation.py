"""
Isolated ablation of the supply-concentration features (paper Table 2).

Both classifiers are refit with each feature group removed in turn -- HHI,
distance to the nearest breadbasket state, and the fuel-price-by-distance
interaction -- and with all three removed, holding everything else fixed.
For each reduced XGBoost model, a 95% interval for its ROC-AUC difference from
the full model is computed by resampling test months with replacement
(500 iterations).

Input:  outputs/model_features_corrected.csv, outputs/feature_sets.txt (step 16)
Output: outputs/isolated_ablation.csv
"""
from paths import OUT
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

SEED, N_BOOT = 42, 500

df = pd.read_csv(OUT / "model_features_corrected.csv")
sets = dict(line.strip().split("=", 1) for line in (OUT / "feature_sets.txt").read_text().splitlines() if line)
FULL = sets["WITH_SUPPLY"].split(",")

df = df[df.spike_2m.notna()]
train = df[df.year_month <= "2022-12"]
test = df[df.year_month >= "2023-01"]
ytr, yte = train.spike_2m, test.spike_2m

GROUPS = {
    "Full model": [],
    "- HHI": [c for c in FULL if c.startswith("hhi_")],
    "- Distance": [c for c in FULL if c.startswith("dist_km_")],
    "- Fuel-by-distance": [c for c in FULL if c.startswith("fuel_x_distance")],
}
GROUPS["- All three"] = GROUPS["- HHI"] + GROUPS["- Distance"] + GROUPS["- Fuel-by-distance"]


def fit_predict(feats):
    xgb = XGBClassifier(n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.8,
                        colsample_bytree=0.8, scale_pos_weight=(1 - ytr.mean()) / ytr.mean(),
                        eval_metric="aucpr", random_state=SEED)
    xgb.fit(train[feats], ytr)
    logit = Pipeline([("i", SimpleImputer(strategy="median")), ("s", StandardScaler()),
                      ("c", LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000,
                                               random_state=SEED))])
    logit.fit(train[feats], ytr)
    return xgb.predict_proba(test[feats])[:, 1], logit.predict_proba(test[feats])[:, 1]


preds = {name: fit_predict([c for c in FULL if c not in drop]) for name, drop in GROUPS.items()}

months = test.year_month.unique()
idx_by_month = {m: np.where(test.year_month.values == m)[0] for m in months}
rng = np.random.default_rng(SEED)
boot = []
for _ in range(N_BOOT):
    idx = np.concatenate([idx_by_month[m] for m in rng.choice(months, len(months))])
    y = yte.values[idx]
    if len(np.unique(y)) < 2:
        continue
    full = roc_auc_score(y, preds["Full model"][0][idx])
    boot.append({name: roc_auc_score(y, p[0][idx]) - full for name, p in preds.items()})
boot = pd.DataFrame(boot)

rows = []
for name, (px, pl) in preds.items():
    lo, hi = (np.percentile(boot[name], [2.5, 97.5]) if name != "Full model" else (np.nan, np.nan))
    rows.append({"variant": name, "n_features": len(FULL) - len(GROUPS[name]),
                 "xgb_auc": roc_auc_score(yte, px), "logit_auc": roc_auc_score(yte, pl),
                 "xgb_delta_ci_lo": lo, "xgb_delta_ci_hi": hi})
res = pd.DataFrame(rows)
res.to_csv(OUT / "isolated_ablation.csv", index=False)
print(f"train={len(train)} test={len(test)} bootstrap iterations={len(boot)}")
print(res.round(3).to_string(index=False))
