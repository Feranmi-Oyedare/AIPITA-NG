"""Road-infrastructure checks on Tier 1 and Tier 2 (run from the pipeline folder after run_roads.py).

A. Do road features explain why states differ in deaths?            (cross-state, 37 states)
B. Do Tier 1 / Tier 2 errors line up with road features?              (validation of the models)
C. Does adding road information to Tier 2 improve forecasts?          (same 13 test quarters, real-time)
"""
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

warnings.filterwarnings("ignore")
OUT = Path(__file__).resolve().parents[1] / "output"
m = pd.read_csv(OUT / "master_panel.csv")
roads = pd.read_csv(OUT / "road_features_state.csv", index_col="state")
pq = pd.read_csv(OUT / "road_paved_share_state_quarter.csv")
t1 = pd.read_csv(OUT / "tier1_seasonal_baseline_forecasts.csv")
t2 = pd.read_csv(OUT / "tier2_nb_forecasts.csv")
B = "state mean x seasonal index"
EVAL = [str(p) for p in pd.period_range("2023Q1", "2026Q1", freq="Q")]
res = {}

d = m[m.has_crash_data].copy()
d["qtr"] = d.period.str[-1].astype(int)
d["tq"] = pd.PeriodIndex(d.period, freq="Q").asi8
d = d.sort_values(["state", "period"]).reset_index(drop=True)

FEATS = {  # label used in outputs
    "road_art_density": "Main-road density (km per 1,000 km2)",
    "road_art_km": "Main-road length (km)",
    "road_major_share": "Share that is motorway/trunk",
    "road_paved_share_2020": "Paved share 2020",
    "road_paved_share_2024": "Paved share 2024",
    "road_paved_change_pp": "Paving change 2020-24 (pp)",
    "road_newly_paved_km": "Newly paved km 2020-24",
    "road_hpi_mean": "Mean passability score (1 good - 6 poor)",
    "road_poor_passability_share": "Share with poor passability (score 3+)",
    "wb_poor_share": "WB 2009: share in poor condition",
    "wb_aadt": "WB 2009: traffic (AADT)",
}

# ---------------- A. cross-state ----------------
pre = d[(d.period >= "2020Q2") & (d.period < "2023Q1")]
lvl = pre.groupby("state").agg(deaths_q=("killed", "mean"), pop=("pop_nbs_anchored", "mean"))
lvl["rate"] = lvl.deaths_q / lvl["pop"] * 1e5          # deaths per 100k per quarter
lvl = lvl.join(roads)
rowsA = []
for c, lab in FEATS.items():
    ok = lvl[c].notna()
    r1, p1 = stats.spearmanr(lvl.loc[ok, c], lvl.loc[ok, "deaths_q"])
    r2, p2 = stats.spearmanr(lvl.loc[ok, c], lvl.loc[ok, "rate"])
    rowsA.append(dict(feature=lab, n_states=int(ok.sum()), rho_deaths=r1, p_deaths=p1, rho_rate=r2, p_rate=p2))
A = pd.DataFrame(rowsA)
res["A"] = A


def loo_mae(cols):
    """Leave-one-state-out: predict each state's mean quarterly deaths from population (+ road features)."""
    X = np.column_stack([np.log(lvl["pop"])] + [lvl[c] for c in cols])
    y = lvl.deaths_q.values
    pred = []
    for i in range(len(y)):
        k = np.arange(len(y)) != i
        f = sm.GLM(y[k], sm.add_constant(X[k]), family=sm.families.NegativeBinomial(alpha=0.2)).fit()
        pred.append(np.exp(sm.add_constant(X, has_constant="add")[i] @ f.params))
    return np.mean(np.abs(np.array(pred) - y))


lvl["log_art_km"] = np.log(lvl.road_art_km)
lvl["log_density"] = np.log(lvl.road_art_density)
A2 = pd.Series({
    "population only": loo_mae([]),
    "population + road length": loo_mae(["log_art_km"]),
    "population + road density": loo_mae(["log_density"]),
    "population + road length + paved share 2020": loo_mae(["log_art_km", "road_paved_share_2020"]),
    "population + road length + motorway/trunk share": loo_mae(["log_art_km", "road_major_share"]),
    "population + road length + passability": loo_mae(["log_art_km", "road_hpi_mean"]),
}, name="LOO MAE (mean deaths per quarter)")
res["A2"] = A2

# ---------------- B. Tier 1 / Tier 2 errors vs roads ----------------
E = t2[t2.period.isin(EVAL)].merge(t1[["state", "period", B]], on=["state", "period"])
by = E.groupby("state").apply(lambda g: pd.Series({
    "actual": g.killed.sum(),
    "tier1_rel_bias": (g[B] - g.killed).sum() / g.killed.sum(),
    "tier2_rel_bias": (g.tier2_fc - g.killed).sum() / g.killed.sum(),
    "tier1_mape_state": (g[B] - g.killed).abs().sum() / g.killed.sum(),
    "tier2_mape_state": (g.tier2_fc - g.killed).abs().sum() / g.killed.sum()}))
by = by.join(roads)
rowsB = []
for c, lab in FEATS.items():
    ok = by[c].notna()
    for tgt in ["tier1_rel_bias", "tier2_rel_bias", "tier1_mape_state", "tier2_mape_state"]:
        r, p = stats.spearmanr(by.loc[ok, c], by.loc[ok, tgt])
        rowsB.append(dict(feature=lab, target=tgt, rho=r, p=p))
Bt = pd.DataFrame(rowsB).pivot(index="feature", columns="target", values="rho")
Bp = pd.DataFrame(rowsB).pivot(index="feature", columns="target", values="p")
res["B_rho"], res["B_p"], res["B_states"] = Bt, Bp, by

# ---------------- C. Tier 2 + road information ----------------
d = d.merge(pq, on=["state", "period"], how="left")
d = d.join(roads[["road_art_km", "road_paved_share_2020", "road_major_share", "road_hpi_mean"]], on="state")
d["logpop"] = np.log(d.pop_nbs_anchored)
d["log_art_km"] = np.log(d.road_art_km)
# bad-road share of reported causes, last published value before the quarter (real-time)
d["brd_share"] = d.cause_BRD / d.cause_total.replace(0, np.nan)
d["brd_share_last"] = d.groupby("state").brd_share.transform(lambda s: s.shift(1).ffill())
STATES = sorted(d.state.unique())


def X_of(df, state_fx=True, extra=()):
    parts = []
    if state_fx:
        parts.append(pd.get_dummies(df.state.astype(pd.CategoricalDtype(STATES)), prefix="s", drop_first=True, dtype=float))
    parts.append(pd.get_dummies(df.qtr.astype(pd.CategoricalDtype([1, 2, 3, 4])), prefix="q", drop_first=True, dtype=float))
    X = pd.concat(parts, axis=1)
    X["covid"] = (df.period == "2020Q2").astype(float).values
    for c in extra:
        X[c] = df[c].values
    return sm.add_constant(X, has_constant="add")


def backtest(state_fx=True, extra=(), halflife=2, fill=None):
    out = []
    for t in EVAL:
        tr, te = d[d.period < t].copy(), d[d.period == t].copy()
        for c in extra:                      # fill gaps with the training mean (known at time t)
            mu_c = tr[c].mean()
            tr[c], te[c] = tr[c].fillna(mu_c), te[c].fillna(mu_c)
        Xtr, Xte = X_of(tr, state_fx, extra), X_of(te, state_fx, extra)
        alpha = sm.NegativeBinomial(tr.killed.values, Xtr.values).fit(disp=0, maxiter=300, method="bfgs").params[-1]
        w = 0.5 ** ((pd.Period(t, "Q").ordinal - tr.tq.values) / 4.0 / halflife)
        f = sm.GLM(tr.killed.values, Xtr.values, family=sm.families.NegativeBinomial(alpha=alpha), var_weights=w).fit()
        mu = np.exp(Xte.values @ f.params)
        n = 1 / alpha
        coef = dict(zip(Xtr.columns, f.params)).get(extra[0], np.nan) if extra else np.nan
        out.append(pd.DataFrame({"state": te.state.values, "period": t, "killed": te.killed.values, "fc": mu,
                                 "lo": stats.nbinom.ppf(.1, n, n / (n + mu)), "hi": stats.nbinom.ppf(.9, n, n / (n + mu)),
                                 "coef1": coef}))
    return pd.concat(out, ignore_index=True)


VARIANTS = {
    "Tier 2 (as reported)": dict(),
    "Tier 2 + bad-road cause share (last published)": dict(extra=("brd_share_last",)),
    "Tier 2 + paved share (2020->2024 path)*": dict(extra=("road_paved_share_q",)),
    "Roads instead of state identity: pop + road length + paved 2020 + motorway share + passability":
        dict(state_fx=False, extra=("logpop", "log_art_km", "road_paved_share_2020", "road_major_share", "road_hpi_mean")),
    "Population only instead of state identity": dict(state_fx=False, extra=("logpop",)),
}
runs = {k: backtest(**v) for k, v in VARIANTS.items()}
base = runs["Tier 2 (as reported)"]
t1e = E[["state", "period", "killed", B]]
rowsC = []
for k, g in list(runs.items()) + [("Tier 1: " + B, t1e.rename(columns={B: "fc"}).assign(lo=np.nan, hi=np.nan))]:
    e = g.fc - g.killed
    j = g.merge(base, on=["state", "period", "killed"], suffixes=("", "_b"))
    diff = (j.fc - j.killed).abs() - (j.fc_b - j.killed).abs()
    bq = diff.groupby(j.period).mean()
    se = bq.std(ddof=1) / np.sqrt(len(bq))
    rowsC.append({"model": k, "MAE": e.abs().mean(), "bias": e.mean(),
                  "80% coverage": ((g.killed >= g.lo) & (g.killed <= g.hi)).mean() if g.lo.notna().any() else np.nan,
                  "vs Tier 2: diff": diff.mean(), "CI lo": diff.mean() - 1.96 * se, "CI hi": diff.mean() + 1.96 * se,
                  "quarters better than Tier 2": int((bq < 0).sum()),
                  "coef (first road term, last fit)": g.coef1.iloc[-1] if "coef1" in g else np.nan})
C = pd.DataFrame(rowsC)
res["C"] = C

if __name__ == "__main__":
    pd.set_option("display.width", 220, "display.max_colwidth", 70)
    print("A. Spearman rank correlation across 37 states (deaths 2020Q2-2022Q4)\n", A.round(3).to_string(index=False))
    print("\nA2. Predicting a state's typical deaths from population + roads (leave-one-state-out)\n", A2.round(2).to_string())
    print("\nB. Rank correlation of road features with each state's forecast error on test quarters (rho)\n", Bt.round(2).to_string())
    print("\n   p-values\n", Bp.round(3).to_string())
    print("\nC. Forecast test, 13 quarters x 37 states (diff < 0 = better than Tier 2)\n", C.round(3).to_string(index=False))
    print("\n* paved-share path uses the 2024 image, which a forecaster would not have had before 2024 - optimistic test.")
    for k, v in res.items():
        if isinstance(v, (pd.DataFrame, pd.Series)):
            v.to_csv(OUT / f"road_test_{k}.csv")
