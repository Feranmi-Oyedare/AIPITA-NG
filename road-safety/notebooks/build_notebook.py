"""Builds 01_exploration_and_seasonal_baseline.ipynb (run: python build_notebook.py)."""
import nbformat as nbf
from pathlib import Path

nb = nbf.v4.new_notebook()
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s.strip()))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip()))

md(r"""
# Nigeria road-fatality forecasting — Exploration & Tier-1 seasonal baseline

**Data:** `output/master_panel.csv` produced by `run_pipeline.py` (37 states × quarters; NBS/FRSC reported deaths,
population, rainfall, night lights, ACLED, petrol prices, calendar).

**Part A — Exploration:** coverage, national trend, seasonality, differences between states, over-dispersion,
persistence, causative factors, and how covariates move with deaths *within* a state.

**Part B — Tier-1 seasonal baseline** (proposal §4): forecast each state's next-quarter reported deaths from
that state's own same-quarter history, using only data published before the forecast date. Evaluated on held-out
quarters with the proposal's four metrics (forecast error, false alarms, missed warnings, interval reliability).

### Key findings (run of 30 Sep 2026, data to Q1 2026)

**Exploration**
1. **Coverage:** 29 of 37 quarters since 2017 have state data; the longest unbroken run is **24 quarters (2020Q2–2026Q1)**.
   Missing: 2017Q1–Q2, 2018Q3, all of 2019 (full-year release only) and 2020Q1.
2. **Level:** reported deaths peaked in 2021–2022 (~6,200–6,500 a year), dropped sharply in 2023 (~5,100) and have
   stayed near 5,300 since. A drop of this size could be real or a change in reporting (proposal §7) — worth flagging.
3. **Seasonality is regular but modest:** Q3 (rainy season) is the lowest quarter every year (state deaths ≈ 15% below
   their own average); Q1 and Q4 are ≈ 10% above. Q3 2023 (908 deaths) is the lowest quarter in the series.
4. **States differ hugely:** from ~4 to ~146 deaths per quarter, and 0.1 to 2.2 per 100,000 people.
5. **Counts are over-dispersed:** variance is a median **6×** the mean (up to 38×), so a **negative binomial**, not
   Poisson, is the right count model for Tier 2. Zeros are rare (9 of 1,073 state-quarters).
6. **Most predictability is the state's own level.** Across states, this quarter correlates 0.76 with last quarter;
   *within* a state (own average removed) that drops to 0.16, and the same quarter last year adds almost nothing
   (0.05). Quarter-to-quarter swings are largely noise.
7. **Causes:** speed violation is ~56% of recorded causes. Cause counts exceed crash counts (several causes per
   crash), so use **shares**, not counts. Two quarters look odd (2022Q4 and 2024Q2: wrongful overtaking and dangerous
   driving collapse to near zero) and should be checked against the PDFs before cause shares are used as features.
8. **Covariates (within-state rank correlations):** wetter quarters have fewer deaths (rain −0.19, heavy-rain days −0.17),
   consistent with less travel. Petrol price (−0.13) mostly reflects the post-2023 trend. Conflict, night lights and
   holidays show little simple association at quarterly level — the Tier 2/3 feature-value test will decide.

**Tier-1 seasonal baseline (held-out 2023Q1–2026Q1, 481 state-quarters)**
- Best: **state average × pooled seasonal factor** — MAE **12.5 deaths** per state-quarter, WAPE **35%**, national-total
  MAE **145**. That is 8% better than the proposal's literal "average of last 3 same quarters" (MAE 13.6), and 21% better
  than using last year's same quarter alone (16.3). Persistence (last quarter) scores 15.9.
- Errors are largest in **small states** (WAPE ~57%) and smallest in large ones (~28%); Q2 is easiest, Q1/Q4 hardest.
- The baseline **over-forecasts** slightly (+2.9 deaths per state-quarter) because the high 2021–22 level is still in its
  history — a model that adapts to level shifts should do better.
- **80% interval reliability: 81.5%** (target 80%) — well calibrated overall, but misses fall mostly *below* the interval
  (14% vs 5% above), again the over-forecast; Q3 2023 coverage was only 59%.
- **Warnings:** 25% of held-out state-quarters were >20% above their seasonal norm. The baseline never warns (100% missed).
  A naive persistence warning misses 68% and 67% of its warnings are false alarms — **this is the bar Tier 2/3 must beat.**
""")

code(r"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors

# ---- where the pipeline output is (edit if needed) ----
PANEL = Path("../output/master_panel.csv")
if not PANEL.exists():
    PANEL = Path("output/master_panel.csv")
OUT = PANEL.parent
m = pd.read_csv(PANEL)

# ---- chart style: validated reference palette, thin marks, recessive grid ----
BLUE, ORANGE, AQUA, GRAY = "#2a78d6", "#eb6834", "#1baf7a", "#8c8b86"
INK, INK2 = "#0b0b0b", "#52514e"
plt.rcParams.update({
    "figure.dpi": 110, "figure.facecolor": "#fcfcfb", "axes.facecolor": "#fcfcfb",
    "axes.edgecolor": "#d9d8d3", "axes.labelcolor": INK2, "axes.titlecolor": INK, "axes.titleweight": "bold",
    "axes.titlesize": 11, "axes.titlelocation": "left", "axes.grid": True, "grid.color": "#ecebe7",
    "grid.linewidth": 0.8, "axes.spines.top": False, "axes.spines.right": False,
    "xtick.color": INK2, "ytick.color": INK2, "font.size": 9, "lines.linewidth": 2, "legend.frameon": False,
})
SEQ = mcolors.LinearSegmentedColormap.from_list("seqblue", ["#e8f1fc", "#9cc2ef", BLUE, "#123f78"])

d = m[m.has_crash_data].copy()
d["qtr"] = d.period.str[-1].astype(int)
print(f"panel: {m.shape[0]} rows x {m.shape[1]} cols | with crash data: {len(d)} state-quarters, "
      f"{d.period.nunique()} quarters, {d.state.nunique()} states")
""")

md("## A1. Coverage — which quarters have state-level data")
code(r"""
cov = (m.assign(v=m.has_crash_data.astype(int))
         .pivot_table(index="state", columns="period", values="v", aggfunc="max"))
cov = cov.loc[:, (cov.columns >= "2017Q1") & (cov.columns <= d.period.max())]
fig, ax = plt.subplots(figsize=(11, 1.6))
avail = cov.max(axis=0)
ax.bar(range(len(avail)), avail.values, color=[BLUE if v else "#f3d3c6" for v in avail.values], width=0.92)
ax.set_xticks(range(len(avail))); ax.set_xticklabels(avail.index, rotation=90, fontsize=7)
ax.set_yticks([]); ax.grid(False)
ax.set_title("Quarters with NBS state-level crash data (blue = available, pale = missing)")
plt.show()
print("missing quarters:", ", ".join(avail.index[avail == 0]))
runs = (avail != avail.shift()).cumsum()
longest = avail.groupby(runs).agg(["first", "size"]).query("first == 1")["size"].max()
print("longest unbroken run of quarters:", longest)
""")

md("## A2. National picture — reported deaths per quarter")
code(r"""
nat = d.groupby("period").agg(killed=("killed", "sum"), crashes=("crashes_total", "sum")).reindex(cov.columns)
fig, ax = plt.subplots(figsize=(11, 3.2))
x = np.arange(len(nat))
ax.plot(x, nat.killed.values, color=BLUE, marker="o", markersize=4)
for i, (p, v) in enumerate(nat.killed.items()):
    if p.endswith("Q3") and pd.notna(v):
        ax.plot(i, v, "o", color=ORANGE, markersize=6, zorder=3)
ax.set_xticks(x); ax.set_xticklabels(nat.index, rotation=90, fontsize=7)
ax.set_ylabel("persons killed (all states)")
ax.set_title("National reported road deaths by quarter (gaps = no NBS release; orange = Q3)")
ax.set_ylim(0, None)
plt.show()

ann = OUT / "nbs_national_annual_2013_2019.csv"
if ann.exists():
    a = pd.read_csv(ann)
    later = d.assign(year=d.period.str[:4].astype(int)).groupby("year").agg(k=("killed", "sum"), n=("period", "nunique"))
    later = later[later.n == 4].k
    print("Annual reported deaths (NBS 2013-2019 series, then full years from the panel):")
    print(pd.concat([a.set_index("year").killed, later]).to_string())
""")

md("## A3. Seasonality — is there a regular quarterly pattern?")
code(r"""
# Each state's deaths relative to its own average, so big and small states are comparable
d["rel"] = d.killed / d.groupby("state").killed.transform("mean")
seas = d.groupby("qtr").rel.agg(["mean", "median", "count"])
nat_q = d.groupby(["period", "qtr"]).killed.sum().groupby("qtr").mean()

fig, axes = plt.subplots(1, 2, figsize=(11, 3.2))
ax = axes[0]
data = [d.loc[d.qtr == q, "rel"].clip(upper=4) for q in (1, 2, 3, 4)]
bp = ax.boxplot(data, tick_labels=["Q1", "Q2", "Q3", "Q4"], widths=0.5, patch_artist=True, showfliers=False,
                medianprops=dict(color=INK, linewidth=1.5))
for b in bp["boxes"]:
    b.set(facecolor="#d6e6f8", edgecolor=BLUE)
ax.axhline(1, color=GRAY, linewidth=1, linestyle="--")
ax.set_title("State deaths ÷ state average, by quarter of year")
ax.set_ylabel("ratio to own average")
ax = axes[1]
ax.bar(["Q1", "Q2", "Q3", "Q4"], nat_q.values, color=[BLUE, BLUE, ORANGE, BLUE], width=0.6)
for i, v in enumerate(nat_q.values):
    ax.text(i, v, f"{v:,.0f}", ha="center", va="bottom", color=INK2)
ax.set_title("Average national deaths per quarter-of-year")
ax.grid(axis="x", visible=False)
plt.tight_layout(); plt.show()
print(seas.round(3))
""")

code(r"""
# How consistent is the seasonal pattern from year to year? (quarter share of each complete-ish year)
yr = d.assign(year=d.period.str[:4]).groupby(["year", "qtr"]).killed.sum().unstack()
print("National deaths by year x quarter (NaN = no release):")
print(yr.to_string())
""")

md("## A4. Differences between states — levels and rates")
code(r"""
st = d.groupby("state").agg(killed_mean=("killed", "mean"), rate_mean=("killed_per_100k", "mean"),
                            n_quarters=("killed", "size")).sort_values("killed_mean")
fig, axes = plt.subplots(1, 2, figsize=(11, 7.2), sharey=False)
axes[0].barh(st.index, st.killed_mean, color=BLUE, height=0.7)
axes[0].set_title("Average reported deaths per quarter")
st2 = st.sort_values("rate_mean")
axes[1].barh(st2.index, st2.rate_mean, color=AQUA, height=0.7)
axes[1].set_title("Average deaths per 100,000 people per quarter")
for ax in axes:
    ax.grid(axis="y", visible=False); ax.tick_params(axis="y", labelsize=7.5)
plt.tight_layout(); plt.show()
print(f"range of state averages: {st.killed_mean.min():.1f} to {st.killed_mean.max():.1f} deaths/quarter; "
      f"rates {st.rate_mean.min():.2f} to {st.rate_mean.max():.2f} per 100k")
""")

md("## A5. Count behaviour — small numbers, zeros and over-dispersion")
code(r"""
mv = d.groupby("state").killed.agg(["mean", "var"])
fig, ax = plt.subplots(figsize=(5.2, 4.2))
ax.scatter(mv["mean"], mv["var"], s=36, color=BLUE, edgecolor="#fcfcfb", linewidth=1.5, zorder=3)
lim = [1, mv[["mean", "var"]].max().max() * 1.3]
ax.plot(lim, lim, color=GRAY, linestyle="--", linewidth=1, label="variance = mean (Poisson)")
ax.set_xscale("log"); ax.set_yscale("log"); ax.legend(loc="upper left")
ax.set_xlabel("state mean deaths per quarter"); ax.set_ylabel("variance")
ax.set_title("Variance vs mean by state")
plt.show()
disp = (mv["var"] / mv["mean"])
print(f"variance/mean ratio across states: median {disp.median():.1f}, range {disp.min():.1f}-{disp.max():.1f} "
      f"(Poisson would be ~1)")
print(f"state-quarters with 0 deaths: {(d.killed == 0).sum()} of {len(d)}; "
      f"with fewer than 10: {(d.killed < 10).sum()}")
""")

md("## A6. Persistence — does last quarter (or last year) predict this quarter?")
code(r"""
p = d.set_index(["state", "period"]).killed.unstack()
periods = pd.period_range(p.columns.min(), p.columns.max(), freq="Q").astype(str)
p = p.reindex(columns=periods)
def lag_corr(k):
    a, b = p.iloc[:, k:].values.ravel(), p.iloc[:, :-k].values.ravel()
    ok = ~np.isnan(a) & ~np.isnan(b)
    raw = np.corrcoef(a[ok], b[ok])[0, 1]
    dm = p.sub(p.mean(axis=1), axis=0)                  # remove each state's own level
    a2, b2 = dm.iloc[:, k:].values.ravel(), dm.iloc[:, :-k].values.ravel()
    ok2 = ~np.isnan(a2) & ~np.isnan(b2)
    return raw, np.corrcoef(a2[ok2], b2[ok2])[0, 1], ok.sum()
rows = [(k, *lag_corr(k)) for k in (1, 2, 4, 8)]
print(pd.DataFrame(rows, columns=["lag (quarters)", "corr (levels)", "corr (within state)", "pairs"]).round(3).to_string(index=False))
""")

md("## A7. Causative factors — what FRSC records, and how the list changed")
code(r"""
cc = [c for c in d.columns if c.startswith("cause_") and c not in ("cause_total", "cause_source_file")]
share = (d.groupby("period")[cc].sum().div(d.groupby("period").cause_total.sum(), axis=0))
top = share.mean().sort_values(ascending=False)
print("Average share of recorded causes (all quarters with cause data):")
print((top.head(8) * 100).round(1).rename(lambda c: c[6:]).to_string())
fig, ax = plt.subplots(figsize=(11, 3))
s = share.reindex(cov.columns)
x = np.arange(len(s))
ax.plot(x, s["cause_SPV"] * 100, color=BLUE, marker="o", markersize=4, label="Speed violation (SPV)")
other = [c for c in top.index[1:3]]
cols = [ORANGE, AQUA]
for c, col in zip(other, cols):
    ax.plot(x, s[c] * 100, color=col, marker="o", markersize=4, label=c[6:])
ax.set_xticks(x); ax.set_xticklabels(s.index, rotation=90, fontsize=7)
ax.set_ylabel("% of recorded causes"); ax.legend(ncol=3, loc="upper right")
ax.set_title("Share of the three most common recorded causes, national")
plt.show()
extra = [c[6:] for c in cc if c[6:] in ("LOC", "WOV", "DOV", "ROV")]
print("quarters using the older 22-code list:", sorted(d.loc[d[[f'cause_{c}' for c in extra]].notna().any(axis=1), 'period'].unique()))
""")

md("## A8. Covariates — do they move with deaths *within* a state?")
code(r"""
covs = ["rain_mm", "heavy_rain_days_gt20mm", "temp_mean_c", "ntl_mean", "acled_conflict_events",
        "acled_abductions", "pms_price", "long_break_days", "public_holidays_total", "ember_months_in_q"]
covs = [c for c in covs if c in d]
def within(col):
    z = d[["state", "killed_per_100k", col]].dropna()
    z = z.assign(y=z.killed_per_100k - z.groupby("state").killed_per_100k.transform("mean"),
                 x=z[col] - z.groupby("state")[col].transform("mean"))
    return z[["y", "x"]].corr(method="spearman").iloc[0, 1]
res = pd.DataFrame({
    "across all state-quarters": [d[["killed_per_100k", c]].corr(method="spearman").iloc[0, 1] for c in covs],
    "within states (own mean removed)": [within(c) for c in covs]}, index=covs)
fig, ax = plt.subplots(figsize=(7.5, 3.8))
y = np.arange(len(res))
ax.barh(y - 0.18, res.iloc[:, 0], height=0.34, color=GRAY, label=res.columns[0])
ax.barh(y + 0.18, res.iloc[:, 1], height=0.34, color=BLUE, label=res.columns[1])
ax.set_yticks(y); ax.set_yticklabels(res.index); ax.axvline(0, color=INK2, linewidth=0.8)
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2); ax.grid(axis="y", visible=False)
ax.set_title("Rank correlation with deaths per 100k")
plt.show()
print(res.round(3).to_string())
print("\nNote: petrol price is mostly inflation/trend; the model should use its change, not its level.")
""")

md(r"""
---
# Part B — Tier-1 seasonal baseline

**Forecast rule.** For state *s* and target quarter *t*: the average of the state's last *k* reported values for the
**same quarter of the year**, using only quarters before *t* (these are always published by the forecast date, so the
release-lag cut-off is satisfied automatically). Missing quarters are skipped, not filled.

Variants compared: *k* = 1, 2, 3 (mean), median of last 3, and *k* = 3 excluding the COVID-lockdown quarter 2020Q2.
Because each state has only a handful of past same-quarter values, we also test **seasonally adjusted levels**: the
state's average (all history, last 8 or last 4 quarters) after removing the season, multiplied by a pooled
quarter-of-year factor — both estimated only from data before the forecast quarter. These still use nothing but the
deaths history, so they are legitimate Tier-1 baselines.
Two simple references: **last available quarter** (persistence) and **state's historical average**.

**Held-out evaluation quarters:** 2023Q1–2026Q1 (13 ordinary and festive quarters, 37 states). Every model is scored
on exactly the same state-quarters.

**Prediction interval (80%).** Empirical, from the forecast errors of *earlier* quarters only (expanding window):
the 10th and 90th percentiles of log((actual+1)/(forecast+1)), applied to each new forecast.

**Exceedance warning.** "Usual seasonal level" = the *k*=3 same-quarter mean (the proposal's definition). A quarter
*exceeds* when actual deaths are more than 20% above it. (The norm is kept at the proposal's definition even if a
different variant wins on accuracy, so the warning target does not move with the model.) The seasonal baseline itself can never warn (its forecast *is*
the norm), so as a reference warning rule we test **persistence**: warn for *t* if the latest published quarter was
itself >20% above its own seasonal norm.
""")

code(r"""
EVAL = [str(p) for p in pd.period_range("2023Q1", "2026Q1", freq="Q")]
panel = d[["state", "period", "killed", "qtr"]].copy()
hist = panel.set_index(["state", "period"]).killed

def same_q(state, t, k, agg="mean", exclude=()):
    q = int(t[-1])
    prior = panel[(panel.state == state) & (panel.qtr == q) & (panel.period < t) & (~panel.period.isin(exclude))]
    v = prior.sort_values("period").killed.tail(k)
    if v.empty:
        return np.nan
    return v.median() if agg == "median" else v.mean()

def last_avail(state, t):
    v = panel[(panel.state == state) & (panel.period < t)].sort_values("period").killed
    return v.iloc[-1] if len(v) else np.nan

def state_mean(state, t):
    v = panel[(panel.state == state) & (panel.period < t)].killed
    return v.mean() if len(v) else np.nan

def seasonal_index(t):
    # pooled quarter-of-year factors from data before t (each state's deaths / its own mean)
    prior = panel[panel.period < t]
    rel = prior.killed / prior.state.map(prior.groupby("state").killed.mean())
    idx = rel.groupby(prior.qtr).mean()
    return idx / idx.mean()

_idx_cache = {}
def adj_level(state, t, n_recent=None):
    if t not in _idx_cache:
        _idx_cache[t] = seasonal_index(t)
    idx = _idx_cache[t]
    prior = panel[(panel.state == state) & (panel.period < t)].sort_values("period")
    if n_recent:
        prior = prior.tail(n_recent)
    if prior.empty:
        return np.nan
    deseason = (prior.killed / prior.qtr.map(idx)).mean()      # remove season before averaging
    return deseason * idx.get(int(t[-1]), 1.0)

MODELS = {
    "state mean x seasonal index": lambda s, t: adj_level(s, t),
    "last 4 quarters x seasonal index": lambda s, t: adj_level(s, t, 4),
    "last 8 quarters x seasonal index": lambda s, t: adj_level(s, t, 8),
    "seasonal k=1": lambda s, t: same_q(s, t, 1),
    "seasonal k=2": lambda s, t: same_q(s, t, 2),
    "seasonal k=3": lambda s, t: same_q(s, t, 3),
    "seasonal median k=3": lambda s, t: same_q(s, t, 3, "median"),
    "seasonal k=3 excl. 2020Q2": lambda s, t: same_q(s, t, 3, exclude=("2020Q2",)),
    "ref: last available quarter": last_avail,
    "ref: state historical mean": state_mean,
}
targets = panel[panel.period >= "2018Q1"][["state", "period", "killed"]].reset_index(drop=True)
for name, f in MODELS.items():
    targets[name] = [f(s, t) for s, t in zip(targets.state, targets.period)]
targets["norm"] = targets["seasonal k=3"]
fc = targets.copy()
print(f"forecasts made for {len(fc)} state-quarters; evaluation set = {len(fc[fc.period.isin(EVAL)])} "
      f"({fc[fc.period.isin(EVAL)].period.nunique()} quarters x {fc.state.nunique()} states)")
""")

code(r"""
ev = fc[fc.period.isin(EVAL)].dropna(subset=list(MODELS)).copy()
def scores(y, f):
    e = f - y
    return pd.Series({"MAE": e.abs().mean(), "RMSE": np.sqrt((e ** 2).mean()),
                      "WAPE %": 100 * e.abs().sum() / y.sum(), "bias": e.mean(),
                      "MAE national total": (pd.Series(f.values, index=ev.period).groupby(level=0).sum()
                                             - pd.Series(y.values, index=ev.period).groupby(level=0).sum()).abs().mean()})
tab = pd.DataFrame({n: scores(ev.killed, ev[n]) for n in MODELS}).T.sort_values("MAE")
tab["MAE vs seasonal k=3"] = (1 - tab.MAE / tab.loc["seasonal k=3", "MAE"]).map(lambda v: f"{v:+.0%}")
print(f"Evaluation: {len(ev)} state-quarters, {ev.period.nunique()} quarters ({EVAL[0]}-{EVAL[-1]})\n")
print(tab.round(2).to_string())
""")

code(r"""
# The Tier-1 baseline carried forward = the best seasonal variant on MAE (references excluded)
B = tab[~tab.index.str.startswith("ref:")].index[0]
print("Selected Tier-1 baseline:", B)
ev["abs_err_B"] = (ev[B] - ev.killed).abs()
ev["abs_err_P"] = (ev["ref: last available quarter"] - ev.killed).abs()
print("MAE by quarter of year:")
print(ev.assign(q=ev.period.str[-2:]).groupby("q")[["abs_err_B", "abs_err_P"]].mean()
        .rename(columns={"abs_err_B": B, "abs_err_P": "persistence"}).round(2).to_string())
size = pd.qcut(ev.groupby("state").killed.transform("mean"), 3, labels=["small states", "medium", "large states"])
print("\nWAPE % by state size tercile:")
print(ev.groupby(size, observed=True).apply(lambda g: pd.Series({
    B: 100 * g.abs_err_B.sum() / g.killed.sum(), "persistence": 100 * g.abs_err_P.sum() / g.killed.sum()})).round(1).to_string())
""")

code(r"""
# National check: sum of state forecasts vs actual national deaths
natf = ev.groupby("period")[["killed", B, "ref: last available quarter"]].sum()
fig, ax = plt.subplots(figsize=(11, 3.2))
x = np.arange(len(natf))
ax.plot(x, natf.killed, color=BLUE, marker="o", markersize=5, label="actual")
ax.plot(x, natf[B], color=ORANGE, marker="o", markersize=5, label=f"baseline: {B}")
ax.plot(x, natf["ref: last available quarter"], color=GRAY, linestyle="--", linewidth=1.5, label="persistence")
ax.set_xticks(x); ax.set_xticklabels(natf.index, rotation=0, fontsize=8)
ax.set_ylim(0, None); ax.legend(ncol=3, loc="lower left")
ax.set_title("National deaths: actual vs sum of state forecasts (held-out quarters)")
plt.show()
""")

code(r"""
# 80% prediction interval from earlier errors only (expanding window), then its reliability
fc["lr"] = np.log((fc.killed + 1) / (fc[B] + 1))
lo, hi = [], []
for t in fc.period:
    past = fc.loc[(fc.period < t) & fc.lr.notna(), "lr"]
    if len(past) >= 37 * 2:
        lo.append(np.quantile(past, 0.10)); hi.append(np.quantile(past, 0.90))
    else:
        lo.append(np.nan); hi.append(np.nan)
fc["pi_lo"] = (fc[B] + 1) * np.exp(lo) - 1
fc["pi_hi"] = (fc[B] + 1) * np.exp(hi) - 1
e2 = fc[fc.period.isin(EVAL)].dropna(subset=[B, "pi_lo"])
inside = (e2.killed >= e2.pi_lo) & (e2.killed <= e2.pi_hi)
print(f"80% interval: actual inside the interval in {inside.mean():.1%} of {len(e2)} state-quarters "
      f"(target 80%); below {(e2.killed < e2.pi_lo).mean():.1%}, above {(e2.killed > e2.pi_hi).mean():.1%}")
print("coverage by quarter:", e2.assign(i=inside).groupby("period").i.mean().round(2).to_dict())
print(f"median interval width: {(e2.pi_hi - e2.pi_lo).median():.1f} deaths "
      f"(median forecast {e2[B].median():.1f})")
""")

code(r"""
# Exceedance warnings (secondary outcome)
TH = 0.20
fc["exceed"] = fc.killed > fc.norm * (1 + TH)
fc = fc.sort_values(["state", "period"])
prev_ex = []
for s, g in fc.groupby("state", sort=False):
    ex = g.set_index("period").exceed.where(g.set_index("period").norm.notna())
    prev_ex += [ex[ex.index < t].dropna().iloc[-1] if len(ex[ex.index < t].dropna()) else np.nan for t in g.period]
fc["warn_persist"] = prev_ex
w = fc[fc.period.isin(EVAL)].dropna(subset=["norm", "warn_persist"])
w = w.assign(warn=w.warn_persist.astype(bool))
base = w.exceed.mean()
fa = (~w.exceed & w.warn).sum() / max(w.warn.sum(), 1)
miss = (w.exceed & ~w.warn).sum() / max(w.exceed.sum(), 1)
print(f"Share of held-out state-quarters that exceeded their seasonal norm by >{TH:.0%}: {base:.1%} "
      f"({w.exceed.sum()} of {len(w)})")
print("Seasonal baseline: issues no warnings by construction -> missed-warning rate 100%, false-alarm rate n/a")
print(f"Persistence warning rule: warnings issued {w.warn.sum()}, false-alarm rate {fa:.1%}, missed-warning rate {miss:.1%}")
for th in (0.10, 0.30, 0.50):
    print(f"  base rate at >{th:.0%}: {(w.killed > w.norm * (1 + th)).mean():.1%}")
""")

code(r"""
# Save forecasts and scores for later comparison with Tier 2/3
keep = ["state", "period", "killed"] + list(MODELS) + ["pi_lo", "pi_hi", "exceed", "warn_persist"]
fc[keep].to_csv(OUT / "tier1_seasonal_baseline_forecasts.csv", index=False)
tab.to_csv(OUT / "tier1_seasonal_baseline_scores.csv")
print("saved:", OUT / "tier1_seasonal_baseline_forecasts.csv", "and", OUT / "tier1_seasonal_baseline_scores.csv")
""")

md(r"""## Summary & next step

**Numbers to beat (saved in `output/tier1_seasonal_baseline_scores.csv`):** MAE 12.5 deaths per state-quarter,
WAPE 35%, national-total MAE 145, 80% interval coverage 81.5%, and for warnings: miss rate 68% / false-alarm rate 67%
(persistence rule) at the >20% threshold.

**What the exploration implies for Tier 2 (pooled count model):**
- negative binomial, with a state effect (level) and quarter-of-year effects — the structure that won here;
- a way to follow level shifts (recent-level term or trend), since the 2023 drop is what the baseline gets wrong;
- candidate features for the feature-value test: rainfall (strongest simple signal), petrol price **change**
  (not level), holidays/long breaks, conflict; cause **shares** only after the 2022Q4/2024Q2 check;
- model the rate with population as exposure (offset) so large and small states are comparable.

Forecasts for every state-quarter (all variants, the 80% interval and the warning flags) are in
`output/tier1_seasonal_baseline_forecasts.csv`.""")

nb["cells"] = C
nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
Path(__file__).with_name("01_exploration_and_seasonal_baseline.ipynb").write_text(nbf.writes(nb))
print("notebook written")
