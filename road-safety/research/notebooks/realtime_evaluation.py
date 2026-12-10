"""Real-time (publication-aware) evaluation of all forecasting tiers.

Run from the repository root:   python notebooks/realtime_evaluation.py
Needs output/master_panel.csv. Writes output/realtime_*.csv and output/model_comparison_realtime.xlsx.

Three timing scenarios for a forecast of quarter t:
  ideal  - every quarter before t is already published (the assumption of the earlier results)
  start  - forecast issued on the first day of quarter t, using only NBS releases public by then
  end    - forecast issued on the last day of quarter t (before NBS publishes it), same rule
NBS release dates come from pipeline/release_dates.py. Other inputs are lagged by their own delays.
Road, hospital and WorldPop R2025A data did not exist in real time and are not used.
"""
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
import xgboost as xgb
from scipy import stats

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline.release_dates import nbs_release_table, other_inputs_table  # noqa: E402

OUT = ROOT / "output"
EVAL = [str(p) for p in pd.period_range("2023Q1", "2026Q1", freq="Q")]
VALID = [str(p) for p in pd.period_range("2021Q3", "2022Q4", freq="Q")]
SCEN = ["ideal", "start", "end"]

m = pd.read_csv(OUT / "master_panel.csv").sort_values(["state", "period"]).reset_index(drop=True)
m["qtr"] = m.period.str[-1].astype(int)
d = m[m.has_crash_data].copy()
PUB = sorted(d.period.unique())
STATES = sorted(d.state.unique())
rel = nbs_release_table()
REL = dict(zip(rel.data_quarter, rel.release_date))
killed = d.set_index(["state", "period"]).killed


def available(t, scen):
    """Published quarters usable for a forecast of quarter t."""
    if scen == "ideal":
        return [q for q in PUB if q < t]
    p = pd.Period(t, "Q")
    issue = p.start_time if scen == "start" else (p + 1).start_time
    return [q for q in PUB if q < t and REL[q] <= issue]


TARGETS = [q for q in PUB if q >= "2018Q4"]
AV = {(t, s): available(t, s) for t in TARGETS for s in SCEN}

# ------------------------------------------------------------------ simple baselines and Tier 1
def seasonal_index(P):
    pr = d[d.period.isin(P)]
    r = pr.killed / pr.state.map(pr.groupby("state").killed.mean())
    idx = r.groupby(pr.qtr).mean()
    return idx / idx.mean()


rows = []
for s in SCEN:
    for t in TARGETS:
        P = AV[(t, s)]
        if not P:
            continue
        q = int(t[-1])
        idx = seasonal_index(P)
        pr = d[d.period.isin(P)]
        for st in STATES:
            h = pr[pr.state == st].sort_values("period")
            if h.empty or (st, t) not in killed.index:
                continue
            same = h[h.qtr == q].killed
            rows.append({"scenario": s, "state": st, "period": t, "killed": killed[(st, t)],
                         "latest_published": P[-1],
                         "Seasonal naive": same.iloc[-1] if len(same) else np.nan,
                         "Seasonal average (3 yrs)": same.tail(3).mean() if len(same) else np.nan,
                         "Persistence": h.killed.iloc[-1],
                         "Tier 1": (h.killed / h.qtr.map(idx)).mean() * idx.get(q, 1.0),
                         "Tier 1 (last 8 quarters)": (h.killed / h.qtr.map(idx)).tail(8).mean() * idx.get(q, 1.0)})
F = pd.DataFrame(rows)

# Tier 1 80% interval: quantiles of earlier log-errors whose actual was public at the issue date
F["lr"] = np.log((F.killed + 1) / (F["Tier 1"] + 1))
lo, hi = [], []
for r in F.itertuples():
    P = set(AV[(r.period, r.scenario)])
    past = F[(F.scenario == r.scenario) & F.period.isin(P) & F.lr.notna()].lr
    ok = len(past) >= 74
    lo.append(np.quantile(past, .1) if ok else np.nan)
    hi.append(np.quantile(past, .9) if ok else np.nan)
F["t1_lo"] = (F["Tier 1"] + 1) * np.exp(lo) - 1
F["t1_hi"] = (F["Tier 1"] + 1) * np.exp(hi) - 1

# ------------------------------------------------------------------ Tier 2 (negative binomial, fixed spec)
d["tq"] = pd.PeriodIndex(d.period, freq="Q").asi8


def X_t2(df):
    X = pd.concat([pd.get_dummies(df.state.astype(pd.CategoricalDtype(STATES)), prefix="s", drop_first=True, dtype=float),
                   pd.get_dummies(df.qtr.astype(pd.CategoricalDtype([1, 2, 3, 4])), prefix="q", drop_first=True, dtype=float)], axis=1)
    X["covid"] = (df.period == "2020Q2").astype(float).values
    return sm.add_constant(X, has_constant="add")


t2 = []
for s in SCEN:
    for t in TARGETS:
        P = AV[(t, s)]
        if len(P) < 3:
            continue
        tr, te = d[d.period.isin(P)], d[d.period == t]
        Xtr, Xte = X_t2(tr), X_t2(te)
        try:
            a = sm.NegativeBinomial(tr.killed.values, Xtr.values).fit(disp=0, maxiter=300, method="bfgs").params[-1]
            a = float(np.clip(a, 0.01, 2)) if np.isfinite(a) else 0.2
        except Exception:
            a = 0.2
        w = 0.5 ** ((pd.Period(t, "Q").ordinal - tr.tq.values) / 4.0 / 2)      # half-life 2 years
        f = sm.GLM(tr.killed.values, Xtr.values, family=sm.families.NegativeBinomial(alpha=a), var_weights=w).fit()
        mu = np.exp(Xte.values @ f.params)
        n = 1 / a
        t2.append(pd.DataFrame({"scenario": s, "state": te.state.values, "period": t, "Tier 2": mu, "alpha": a,
                                "t2_lo": stats.nbinom.ppf(.1, n, n / (n + mu)), "t2_hi": stats.nbinom.ppf(.9, n, n / (n + mu))}))
F = F.merge(pd.concat(t2), on=["scenario", "state", "period"], how="left")

# ------------------------------------------------------------------ Tier 3 (XGBoost correction of Tier 2)
LAG = {"ideal": 1, "start": 2, "end": 1}        # quarters of delay for weather, fuel, night lights
g = m.groupby("state")
for k in (1, 2):
    for c in ["rain_mm", "heavy_rain_days_gt20mm", "temp_mean_c", "pms_price", "ntl_mean"]:
        m[f"{c}_l{k}"] = g[c].shift(k)
    m[f"pms_yoy_l{k}"] = np.log(m[f"pms_price_l{k}"] / g[f"pms_price_l{k}"].shift(4))
    m[f"ntl_yoy_l{k}"] = np.log((m[f"ntl_mean_l{k}"] + .01) / (g[f"ntl_mean_l{k}"].shift(4) + .01))
for c in ["acled_conflict_events", "acled_conflict_fatalities", "acled_abductions", "acled_protest_riot_events"]:
    m[c + "_prevq_pc"] = g[c].shift(1) / m.pop_nbs_anchored * 1e5
CAL = ["qtr", "festive_quarter", "ember_months_in_q", "eid_fitr_in_q", "eid_kabir_in_q", "easter_in_q", "christmas_in_q",
       "long_break_days", "working_days", "general_election_in_q", "post_fuel_subsidy_removal", "covid_lockdown_q"]
CONF = ["acled_conflict_events_prevq_pc", "acled_conflict_fatalities_prevq_pc", "acled_abductions_prevq_pc", "acled_protest_riot_events_prevq_pc"]


def tier3_frame(s):
    D = F[F.scenario == s][["state", "period", "killed", "Tier 2", "alpha"]].dropna(subset=["Tier 2"]).copy()
    D = D.merge(m[["state", "period", "pop_nbs_anchored"] + CAL + CONF +
                  [c for c in m.columns if c.endswith(f"_l{LAG[s]}") and not c.startswith("acled")]], on=["state", "period"])
    D.columns = [c.replace(f"_l{LAG[s]}", "_lag") for c in D.columns]
    D["base"] = D["Tier 2"]
    sur = np.log((D.killed + 1) / (D.base + 1))
    S = dict(zip(zip(D.state, D.period), sur))
    nat = D.groupby("period").apply(lambda x: np.log(x.killed.sum() / x.base.sum()))
    last, last4, natl = [], [], []
    for st, t in zip(D.state, D.period):
        P = [q for q in AV[(t, s)] if (st, q) in S]
        last.append(S[(st, P[-1])] if P else np.nan)
        last4.append(np.mean([S[(st, q)] for q in P[-4:]]) if P else np.nan)
        Pn = [q for q in AV[(t, s)] if q in nat.index]
        natl.append(nat[Pn[-1]] if Pn else np.nan)
    D["surp_last"], D["surp_last4"], D["nat_surp_last"] = last, last4, natl
    D["log_pop"], D["log_base"] = np.log(D.pop_nbs_anchored), np.log(D.base)
    return D


CORE = CAL + ["surp_last", "surp_last4", "nat_surp_last", "log_pop", "log_base"]
EXTRA = ["rain_mm_lag", "heavy_rain_days_gt20mm_lag", "temp_mean_c_lag", "pms_price_lag", "pms_yoy_lag",
         "ntl_mean_lag", "ntl_yoy_lag"] + CONF
PARAMS = dict(objective="count:poisson", eta=0.03, max_depth=2, subsample=0.8, colsample_bytree=0.8,
              min_child_weight=20, reg_lambda=5, max_delta_step=0.7, seed=0, nthread=4)


def t3_run(D, s, targets, feats, rounds):
    out = []
    for t in targets:
        tr = D[D.period.isin(AV[(t, s)])]
        te = D[D.period == t]
        if len(tr) < 74 or te.empty:
            out.append(te.assign(fc=te.base))
            continue
        bst = xgb.train(PARAMS, xgb.DMatrix(tr[feats], label=tr.killed, base_margin=np.log(tr.base)), rounds)
        out.append(te.assign(fc=bst.predict(xgb.DMatrix(te[feats], base_margin=np.log(te.base)))))
    return pd.concat(out)


t3, t3_choice = [], {}
for s in SCEN:
    D = tier3_frame(s)
    best = None
    for name, feats in [("core", CORE), ("core + weather, fuel, lights, conflict", CORE + EXTRA)]:
        for R in (15, 30, 60):
            v = t3_run(D, s, VALID, feats, R)
            mae = (v.fc - v.killed).abs().mean()
            if best is None or mae < best[0]:
                best = (mae, name, feats, R)
    t3_choice[s] = f"{best[1]}, {best[3]} rounds (validation MAE {best[0]:.2f})"
    r = t3_run(D, s, EVAL, best[2], best[3])
    n = 1 / r.alpha
    t3.append(pd.DataFrame({"scenario": s, "state": r.state, "period": r.period, "Tier 3": r.fc,
                            "t3_lo": stats.nbinom.ppf(.1, n, n / (n + r.fc)), "t3_hi": stats.nbinom.ppf(.9, n, n / (n + r.fc))}))
F = F.merge(pd.concat(t3), on=["scenario", "state", "period"], how="left")

# ------------------------------------------------------------------ evaluation on one identical test set
MODELS = ["Seasonal naive", "Seasonal average (3 yrs)", "Persistence", "Tier 1", "Tier 1 (last 8 quarters)", "Tier 2", "Tier 3"]
E = F[F.period.isin(EVAL)].copy()
keys = E.dropna(subset=MODELS).groupby(["state", "period"]).scenario.nunique()
keys = keys[keys == len(SCEN)].index                     # state-quarters scored in every scenario by every model
E = E.set_index(["state", "period"]).loc[lambda x: x.index.isin(keys)].reset_index()
INT = {"Tier 1": ("t1_lo", "t1_hi"), "Tier 2": ("t2_lo", "t2_hi"), "Tier 3": ("t3_lo", "t3_hi")}


def score(g, mcol, base="Tier 1"):
    e = g[mcol] - g.killed
    nat = g.groupby("period")[[mcol, "killed"]].sum()
    diff = (g[mcol] - g.killed).abs() - (g[base] - g.killed).abs()
    bq = diff.groupby(g.period).mean()
    se = bq.std(ddof=1) / np.sqrt(len(bq))
    out = {"MAE (deaths per state-quarter)": e.abs().mean(), "WAPE %": 100 * e.abs().sum() / g.killed.sum(),
           "Bias (mean forecast - actual)": e.mean(), "National total MAE": (nat[mcol] - nat.killed).abs().mean(),
           "80% interval coverage": np.nan,
           "MAE minus Tier 1": diff.mean(), "95% CI low": diff.mean() - 1.96 * se, "95% CI high": diff.mean() + 1.96 * se}
    if mcol in INT:
        lo, hi = INT[mcol]
        out["80% interval coverage"] = ((g.killed >= g[lo]) & (g.killed <= g[hi])).mean()
    return pd.Series(out)


comp = pd.concat({s: pd.DataFrame({mm: score(E[E.scenario == s], mm) for mm in MODELS}).T for s in SCEN}, names=["scenario", "model"])
by_state = (E[E.scenario == "start"].groupby("state")
            .apply(lambda g: pd.Series({"mean actual deaths": g.killed.mean(),
                                        **{mm: (g[mm] - g.killed).abs().mean() for mm in MODELS}}))
            .sort_values("mean actual deaths", ascending=False))
staleness = (E[E.scenario != "ideal"].drop_duplicates(["scenario", "period"])
             .assign(quarters_old=lambda x: [pd.Period(t, "Q").ordinal - pd.Period(l, "Q").ordinal
                                              for t, l in zip(x.period, x.latest_published)])
             .pivot(index="period", columns="scenario", values=["latest_published", "quarters_old"]))

if __name__ == "__main__":
    pd.set_option("display.width", 230, "display.max_columns", 20)
    print(f"Test set: {E[E.scenario == 'start'].shape[0]} state-quarters ({E.period.nunique()} quarters), identical in all scenarios\n")
    print("Latest NBS quarter available when each forecast is issued:\n", staleness.to_string(), "\n")
    print("Tier 3 settings chosen on 2021Q3-2022Q4:", t3_choice, "\n")
    print(comp.round(3).to_string())
    print("\nMAE by state (issued at start of quarter):\n", by_state.round(1).to_string())
    rel.to_csv(OUT / "release_dates_nbs.csv", index=False)
    other_inputs_table().to_csv(OUT / "release_dates_other_inputs.csv", index=False)
    comp.to_csv(OUT / "realtime_model_comparison.csv")
    by_state.to_csv(OUT / "realtime_mae_by_state.csv")
    E.to_csv(OUT / "realtime_forecasts.csv", index=False)
    print("\nsaved: release_dates_nbs.csv, release_dates_other_inputs.csv, realtime_model_comparison.csv, "
          "realtime_mae_by_state.csv, realtime_forecasts.csv")
