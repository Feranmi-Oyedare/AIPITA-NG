"""Data-gap (under-reporting) tests: do recording patterns follow access to emergency care?
Run from the repository root after run_roads.py:   python notebooks/reporting_gap_tests.py

Idea: if crashes are recorded less where help is far away, then states whose roads are far from hospitals
should record fewer crashes per person and fewer MINOR crashes, and their recorded crashes should look
more severe (more deaths and injuries per crash). Deaths per crash alone cannot separate under-recording
from genuinely worse survival, so the minor-crash share and crash rate are the cleaner signals.

All indicators use 2020Q2-2026Q1 (the unbroken run). 37 states.
"""
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

OUT = Path(__file__).resolve().parents[1] / "output"
m = pd.read_csv(OUT / "master_panel.csv")
em = pd.read_csv(OUT / "emergency_features_state.csv", index_col="state")
rd = pd.read_csv(OUT / "road_features_state.csv", index_col="state")
WHO_EST_2021, REPORTED_2021 = 36722, 6205          # WHO Global status report on road safety 2023, Nigeria profile

d = m[m.has_crash_data & (m.period >= "2020Q2")]
g = d.groupby("state")
s = pd.DataFrame({"quarters": g.size(), "pop": g.pop_nbs_anchored.mean(), "ntl": g.ntl_mean.mean(),
                  "killed": g.killed.sum(), "injured": g.injured.sum(), "crashes": g.crashes_total.sum(),
                  "minor": g.crashes_minor.sum()})
yrs = s.quarters / 4
s["crash_rate"] = s.crashes / yrs / s["pop"] * 1e5            # recorded crashes per 100k per year
s["death_rate"] = s.killed / yrs / s["pop"] * 1e5
s["minor_share"] = s.minor / s.crashes
s["deaths_per_crash"] = s.killed / s.crashes
s["injured_per_crash"] = s.injured / s.crashes
s = s.join(em).join(rd[["road_art_km"]])
s["road_km_per100k"] = s.road_art_km / s["pop"] * 1e5

ACCESS = {"road_hosp_dist_km": "Main roads: avg distance to nearest hospital (km)",
          "road_share_gt10km": "Main roads: share >10 km from a hospital",
          "hosp_per100k": "Hospitals per 100,000 people",
          "tt_motor_mean": "People: avg travel time to any clinic (min)"}
REC = {"crash_rate": "Recorded crashes per 100k", "minor_share": "Share of crashes recorded as minor",
       "deaths_per_crash": "Deaths per recorded crash", "injured_per_crash": "Injured per recorded crash",
       "death_rate": "Recorded deaths per 100k"}

# 1. simple rank correlations
r = pd.DataFrame({REC[y]: {ACCESS[x]: stats.spearmanr(s[x], s[y])[0] for x in ACCESS} for y in REC})
p = pd.DataFrame({REC[y]: {ACCESS[x]: stats.spearmanr(s[x], s[y])[1] for x in ACCESS} for y in REC})

# 2. same, holding urbanisation (night lights) and road exposure (main road per person) fixed
rk = s.rank()
def partial(x, y, ctrl=("ntl", "road_km_per100k")):
    C = sm.add_constant(rk[list(ctrl)])
    return stats.pearsonr(sm.OLS(rk[x], C).fit().resid, sm.OLS(rk[y], C).fit().resid)
pr = pd.DataFrame([{"indicator": REC[y], "partial rho": partial("road_hosp_dist_km", y)[0],
                    "p": partial("road_hosp_dist_km", y)[1]} for y in REC])

# 3. regression: how much does hospital distance shift recording, other things equal
Xr = sm.add_constant(pd.DataFrame({"log main road per person": np.log(s.road_km_per100k),
                                   "log hospital distance": np.log(s.road_hosp_dist_km),
                                   "log night lights": np.log(s.ntl + .01)}))
reg = {}
for y, lab in [("crash_rate", "log crashes per 100k"), ("death_rate", "log deaths per 100k"),
               ("minor_share", "minor-crash share"), ("deaths_per_crash", "deaths per crash")]:
    yy = np.log(s[y]) if y.endswith("rate") else s[y]
    f = sm.OLS(yy, Xr).fit(cov_type="HC1")
    reg[lab] = {"hospital-distance coef": f.params["log hospital distance"],
                "p": f.pvalues["log hospital distance"], "road-per-person coef": f.params["log main road per person"],
                "p (road)": f.pvalues["log main road per person"], "R2": f.rsquared}
reg = pd.DataFrame(reg).T

# 4. did the 2023 fall in recorded deaths differ by access? (a recording collapse would hit remote states harder)
def per(a, b):
    x = m[m.has_crash_data & (m.period >= a) & (m.period <= b)].groupby("state")
    return x[["killed", "crashes_total", "injured"]].sum().div(x.size(), axis=0)
chg = np.log(per("2023Q3", "2025Q4") / per("2021Q1", "2022Q4")).add_prefix("change_")
s = s.join(chg)
s["access group"] = pd.qcut(s.road_hosp_dist_km, 3, labels=["near hospitals", "middle", "far from hospitals"])
grp = s.groupby("access group", observed=True).agg(
    states=("pop", "size"), road_hosp_dist_km=("road_hosp_dist_km", "mean"),
    minor_share=("minor_share", "mean"), deaths_per_crash=("deaths_per_crash", "mean"),
    crash_rate=("crash_rate", "mean"), death_rate=("death_rate", "mean"),
    change_deaths_pct=("change_killed", lambda v: 100 * (np.exp(v.mean()) - 1)),
    change_crashes_pct=("change_crashes_total", lambda v: 100 * (np.exp(v.mean()) - 1)))
rho_drop = stats.spearmanr(s.road_hosp_dist_km, s.change_killed)

# 5. PROVISIONAL reporting-quality indicator (relative ranking of states; NOT a completeness estimate, not validated)
#    score = average of the standardised log(recorded crashes per 100k per year) and the standardised minor-crash share
z = lambda v: (v - v.mean()) / v.std()
s["recording_index"] = (z(np.log(s.crash_rate)) + z(s.minor_share)) / 2
s["recording_rating"] = pd.qcut(s.recording_index, 3, labels=["lower", "middle", "higher"])

if __name__ == "__main__":
    pd.set_option("display.width", 220, "display.max_colwidth", 60)
    print(f"National gap (2021): WHO estimate {WHO_EST_2021:,} deaths vs {REPORTED_2021:,} reported "
          f"-> reported = {REPORTED_2021 / WHO_EST_2021:.0%} (about 1 in {WHO_EST_2021 / REPORTED_2021:.0f})\n")
    print("1. Rank correlation, access to care vs recording (37 states)\n", r.round(2).to_string())
    print("\n   p-values\n", p.round(3).to_string())
    print("\n2. Hospital distance vs recording, holding urbanisation and road exposure fixed\n", pr.round(3).to_string(index=False))
    print("\n3. Regressions across states (robust SE)\n", reg.round(3).to_string())
    print("\n4. By access group (thirds of states)\n", grp.round(3).to_string())
    print(f"   rank correlation hospital distance vs change in deaths 2021-22 -> 2023Q3-2025: rho {rho_drop[0]:.2f} (p {rho_drop[1]:.2f})")
    print("\n   states:", s.groupby("access group", observed=True).apply(lambda x: ", ".join(x.index)).to_dict())
    print("\n5. Provisional reporting-quality indicator (crash rate + minor share; relative, not validated)\n",
          s.sort_values("recording_index")[["crash_rate", "minor_share", "road_hosp_dist_km", "recording_rating"]].round(3).to_string())
    s.round(4).to_csv(OUT / "reporting_gap_state.csv")
    q = pd.DataFrame({"recorded crashes per 100k per year": s.crash_rate, "minor share of recorded crashes": s.minor_share,
                      "deaths per recorded crash": s.deaths_per_crash, "main-road distance to hospital (km)": s.road_hosp_dist_km,
                      "z: log crash rate": z(np.log(s.crash_rate)), "z: minor share": z(s.minor_share),
                      "score": s.recording_index, "indicator": s.recording_rating.astype(str)})
    q.sort_values("score").round(4).to_csv(OUT / "reporting_quality_provisional.csv")
    for k, v in {"corr": r, "corr_p": p, "partial": pr, "regression": reg, "groups": grp}.items():
        v.to_csv(OUT / f"reporting_gap_{k}.csv")
    print("\nsaved: reporting_gap_state.csv and reporting_gap_*.csv")
