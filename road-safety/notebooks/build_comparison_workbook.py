"""Builds output/Model_Comparison_RealTime.xlsx from realtime_evaluation.py outputs.
Run: python notebooks/build_comparison_workbook.py  (after realtime_evaluation.py)"""
import sys
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "output"
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("rt", ROOT / "notebooks" / "realtime_evaluation.py")
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)          # recomputes everything (about 20 s)
spec2 = importlib.util.spec_from_file_location("rtw", ROOT / "notebooks" / "realtime_warnings.py")
rtw = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(rtw)

F = "Arial"
H = Font(name=F, bold=True, color="FFFFFF")
HF = PatternFill("solid", fgColor="2E3A44")
B = Font(name=F, bold=True)
N = Font(name=F)
NOTE = Font(name=F, italic=True, color="52514E")
HL = PatternFill("solid", fgColor="FDF1CF")
thin = Side(style="thin", color="D0D4D8")
BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
WRAP = Alignment(wrap_text=True, vertical="top")

wb = Workbook()


def sheet(title):
    ws = wb.create_sheet(title)
    ws.sheet_view.showGridLines = False
    return ws


def table(ws, r0, df, fmts=None, widths=None, highlight=None):
    for j, c in enumerate(df.columns, 1):
        x = ws.cell(r0, j, c); x.font, x.fill, x.alignment, x.border = H, HF, Alignment(wrap_text=True, vertical="center"), BOX
    for i, row in enumerate(df.itertuples(index=False), r0 + 1):
        for j, v in enumerate(row, 1):
            x = ws.cell(i, j, None if (isinstance(v, float) and pd.isna(v)) else v)
            x.font, x.border, x.alignment = N, BOX, Alignment(vertical="top", wrap_text=isinstance(v, str))
            col = df.columns[j - 1]
            if fmts and col in fmts and not isinstance(v, str):
                x.number_format = fmts[col]
            if highlight and highlight(row):
                x.fill = HL
    if widths:
        for j, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(j)].width = w
    return r0 + len(df) + 1


def para(ws, r, text, font=N, height=None, cols=8):
    ws.cell(r, 1, text).font = font
    ws.cell(r, 1).alignment = WRAP
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=cols)
    if height:
        ws.row_dimensions[r].height = height
    return r + 1


# ---------------- Read me ----------------
ws = wb.active
ws.title = "Read me"
ws.sheet_view.showGridLines = False
ws.column_dimensions["A"].width = 26
for c in "BCDEFGH":
    ws.column_dimensions[c].width = 16
r = para(ws, 1, "State-level road-fatality forecasting: real-time model comparison", Font(name=F, bold=True, size=14))
r = para(ws, r, "Prepared 14 Oct 2026; updated 22 Oct 2026 (warning cut-off options, final Outlook, validation-data search). Data: NBS/FRSC Road Transport Data to Q1 2026. All numbers are reproduced by notebooks/realtime_evaluation.py.", NOTE, 30)
r += 1
defs = [
    ("What is forecast", "Reported road deaths (NBS/FRSC) for one state in one quarter. Not total deaths: WHO estimates only about 1 in 6 deaths is officially reported."),
    ("Test set", "13 quarters, Q1 2023 - Q1 2026, x 37 states = 481 state-quarters. Identical for every model and every timing scenario."),
    ("Error measure", "MAE = mean absolute error = average of |forecast - actual| over the 481 state-quarters, in deaths. The earlier 12.5 (Tier 1) and 12.7 (Tier 2) figures are MAE under the 'ideal' timing."),
    ("Seasonal naive", "Simple seasonal baseline: the same quarter of the most recent published year (e.g. Q3 2024 forecast = Q3 2023 if published, else the latest published Q3)."),
    ("Seasonal average (3 yrs)", "Average of the last three published values for the same quarter of the year. This is the baseline written in the revised proposal (v3)."),
    ("Persistence", "Latest published quarter for that state, repeated."),
    ("Tier 1", "State's average deaths per quarter over all published quarters (season removed) x seasonal factor for the target quarter. Seasonal factors: one per quarter of the year, shared by all states, from published data only."),
    ("Tier 1 (last 8 quarters)", "Same as Tier 1 but using the state's last 8 published quarters. Included because it, not Tier 1, scored best on the validation window (Q3 2021 - Q4 2022); Tier 1 itself was originally picked on the test quarters."),
    ("Tier 2", "Negative binomial count model fitted to all states at once: log(expected deaths) = constant + state effect + quarter-of-year effect + COVID Q2 2020 adjustment; recent quarters weighted more (half-life 2 years). Specification chosen on the validation window."),
    ("Tier 3", "XGBoost correction of the Tier 2 forecast, using only information available at the issue date (calendar; recent forecast errors; rainfall, temperature, petrol price and night lights lagged by their publication delay; conflict). Road and hospital data excluded: they did not exist in real time. Settings chosen on the validation window in each scenario."),
    ("Timing: ideal", "Assumes every quarter before the target is already published (the assumption behind the earlier results)."),
    ("Timing: start", "Forecast issued on the first day of the target quarter, using only NBS releases public on that date (see 'NBS release dates'). Main scenario for the Outlook."),
    ("Timing: end", "Forecast issued on the last day of the target quarter, before NBS publishes it."),
    ("80% interval coverage", "Share of actual values inside the forecast's 80% range (target 0.80). Tier 1: from earlier forecast errors whose actuals were already published; Tiers 2-3: from the negative binomial distribution."),
    ("MAE minus Tier 1", "Paired difference in absolute error against Tier 1 on the same state-quarters (negative = better than Tier 1), with a 95% interval treating the 13 quarters as independent units. If the interval includes 0 the difference is within chance."),
]
for k, v in defs:
    ws.cell(r, 1, k).font = B
    ws.cell(r, 1).alignment = WRAP
    ws.cell(r, 2, v).font = N
    ws.cell(r, 2).alignment = WRAP
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=8)
    ws.row_dimensions[r].height = 15 * max(1, len(v) // 95 + 1)
    r += 1
r += 1
r = para(ws, r, "Key results", Font(name=F, bold=True, size=12))
wt = rtw.warn_tab.loc["start"]
c = rt.comp
st = c.loc["start"]
for txt in [
    f"1. Publication delays are long and irregular: NBS releases came 42-431 days after the quarter ended, sometimes in bundles. When a forecast is issued at the start of a quarter, the latest published quarter is 2-6 quarters old.",
    f"2. Accounting for this changes little. Issued at the start of the quarter: Tier 1 MAE {st.loc['Tier 1','MAE (deaths per state-quarter)']:.2f} (ideal {c.loc[('ideal','Tier 1'),'MAE (deaths per state-quarter)']:.2f}), Tier 2 {st.loc['Tier 2','MAE (deaths per state-quarter)']:.2f} ({c.loc[('ideal','Tier 2'),'MAE (deaths per state-quarter)']:.2f}), Tier 3 {st.loc['Tier 3','MAE (deaths per state-quarter)']:.2f} ({c.loc[('ideal','Tier 3'),'MAE (deaths per state-quarter)']:.2f}). Each state's usual level changes slowly, so older data still forecasts almost as well.",
    f"3. Tier 1, Tier 2 and Tier 3 remain statistically tied; Tier 2 and 3 are not better than Tier 1 in any scenario. Against the simple baselines (start-of-quarter timing): all tiers clearly beat seasonal naive ({st.loc['Seasonal naive','MAE (deaths per state-quarter)']:.2f}) and persistence ({st.loc['Persistence','MAE (deaths per state-quarter)']:.2f}); Tier 1 and Tier 2 also beat the proposal's 3-year seasonal average ({st.loc['Seasonal average (3 yrs)','MAE (deaths per state-quarter)']:.2f}) by 0.8 and 0.5 deaths (95% intervals exclude zero), while Tier 3's gain over it is within chance.",
    f"4. Caution on Tier 1: it was originally selected on the test quarters. The variant chosen on the validation window (last 8 quarters) scores {st.loc['Tier 1 (last 8 quarters)','MAE (deaths per state-quarter)']:.2f} at start-of-quarter timing, i.e. no better than Tier 2. The fair statement is a tie between the simple level-and-season models.",
    f"5. 80% interval coverage at start-of-quarter timing: Tier 1 {st.loc['Tier 1','80% interval coverage']:.0%}, Tier 2 {st.loc['Tier 2','80% interval coverage']:.0%}, Tier 3 {st.loc['Tier 3','80% interval coverage']:.0%}.",
    "6. The earlier '30% improvement' is NOT a forecasting result. It is a cross-sectional exercise: each state's average deaths per quarter in Q2 2020 - Q4 2022 was estimated from the other 36 states using population only (MAE 24.1 deaths) or population + main-road length + highway share (16.9), i.e. 30% lower. It describes why typical levels differ between states. It says nothing about forecasting quarter-to-quarter changes, and road data were not available in real time.",
    f"7. Warnings (start-of-quarter timing; surge = reported deaths more than 20% above the 3-year same-quarter average; warning when the model's probability is at least 50%): 119 surges in 481 state-quarters. Tier 1 caught {wt.loc['Tier 1, warn if probability >= 50%','correct warnings']:.0f} with {wt.loc['Tier 1, warn if probability >= 50%','false alarms']:.0f} false alarms; Tier 2 {wt.loc['Tier 2, warn if probability >= 50%','correct warnings']:.0f} with {wt.loc['Tier 2, warn if probability >= 50%','false alarms']:.0f}; the persistence rule {wt.loc['Persistence rule','correct warnings']:.0f} with {wt.loc['Persistence rule','false alarms']:.0f}. More than half of all model warnings are false alarms, so warnings are screening flags, not predictions.",
    "8. The two anomalous cause-of-crash quarters (Q4 2022, Q2 2024) were checked against the original NBS quarterly reports: our figures match every printed national total exactly, and all later releases repeat them. The anomalies are in the published source, not in our extraction. Cause shares for these quarters are flagged and excluded from any cause-share analysis; death and crash counts for those quarters are unaffected and consistent with NBS totals.",
    "9. The state 'recording ratings' are a provisional, unvalidated indicator of recording patterns: a relative grouping of states by recorded crash rate and minor-crash share, not an estimate of how complete any state's records are, and not a ranking of reporting quality.",
    "10. The Outlook (sheet 'Outlook') shows forecasts of reported deaths for all 37 states with 80% ranges, data dates, the provisional indicator of recording patterns, and warnings under each cut-off option, with a separate 'insufficient data' status.",
    "11. Warning cut-off options (sheet 'Warning cut-off options'): of the pre-specified cut-offs, lowering 50% to 40% catches more surges (Tier 1: 79 of 119 instead of 56) but nearly doubles warnings (231 instead of 135) and false alarms (152 instead of 79). The stricter 65% cut-off used in the Outlook, examined after these results were seen, gives 65 warnings of which 52% are correct, catching 29% of surges. Requiring a rise of at least 3 deaths removes some small-state warnings but also lowers the share of surges caught.",
    "12. No free, independent dataset of road deaths covers all 37 states (sheet 'Validation data search'), so the reporting-quality indicators stay provisional. The most promising route is health-facility injury data (NHMIS/DHIS2) on request from the Federal Ministry of Health.",
]:
    r = para(ws, r, txt, N, 45)

# ---------------- Comparison ----------------
ws = sheet("Comparison")
order = ["Seasonal naive", "Seasonal average (3 yrs)", "Persistence", "Tier 1", "Tier 1 (last 8 quarters)", "Tier 2", "Tier 3"]
cols = ["MAE (deaths per state-quarter)", "WAPE %", "Bias (mean forecast - actual)", "National total MAE",
        "80% interval coverage", "MAE minus Tier 1", "95% CI low", "95% CI high"]
r = para(ws, 1, "One model comparison: 481 state-quarters (Q1 2023 - Q1 2026, 37 states), identical for every row", Font(name=F, bold=True, size=13), cols=10)
r = para(ws, r, "Main scenario = issued at the start of the target quarter with real NBS publication dates. Error measure = MAE (deaths per state per quarter). Lower is better. Definitions: 'Read me' sheet.", NOTE, 30, cols=10)
lab = {"start": "Issued at START of quarter (real publication dates) - main", "end": "Issued at END of quarter (real publication dates)",
       "ideal": "Ideal: all earlier quarters assumed published (earlier results)"}
fm = {"MAE (deaths per state-quarter)": "0.00", "WAPE %": "0.0", "Bias (mean forecast - actual)": "+0.00;-0.00;0.00",
      "National total MAE": "0", "80% interval coverage": "0%", "MAE minus Tier 1": "+0.00;-0.00;0.00", "95% CI low": "+0.00;-0.00;0.00",
      "95% CI high": "+0.00;-0.00;0.00"}
for s in ["start", "end", "ideal"]:
    r += 1
    ws.cell(r, 1, lab[s]).font = Font(name=F, bold=True, size=11)
    r += 1
    t = rt.comp.loc[s].loc[order, cols].reset_index().rename(columns={"model": "Model"})
    r = table(ws, r, t, fm, [28, 14, 9, 13, 12, 12, 12, 10, 10], highlight=lambda row: row[0] == "Tier 1")
r += 1
r = para(ws, r, "Not shown: road and hospital variables. They were not published until 2024-2025, so no real-time forecast for 2023-2026 could have used them.", NOTE, 30, cols=10)
ws.freeze_panes = "B4"

# ---------------- By state ----------------
ws = sheet("By state")
r = para(ws, 1, "MAE by state, deaths per quarter (issued at start of quarter, 13 test quarters each)", Font(name=F, bold=True, size=13), cols=9)
r = para(ws, r, "States sorted by their average actual deaths per quarter in the test period. Bigger states have bigger errors in deaths but smaller errors in percent.", NOTE, 30, cols=9)
bs = rt.by_state.reset_index().rename(columns={"state": "State", "mean actual deaths": "Avg actual deaths"})
bs = bs[["State", "Avg actual deaths"] + order]
r = table(ws, r + 1, bs, {c: "0.0" for c in bs.columns[1:]}, [14, 11] + [12] * len(order))
ws.freeze_panes = "B4"

# ---------------- Data timing ----------------
ws = sheet("Data timing")
r = para(ws, 1, "Latest NBS quarter available when each forecast is issued", Font(name=F, bold=True, size=13), cols=6)
r = para(ws, r, "'Quarters old' = how far the latest published quarter is behind the target quarter. Under the 'ideal' assumption it is always 1.", NOTE, 30, cols=6)
stl = rt.staleness
dt = pd.DataFrame({"Target quarter": stl.index, "Start: latest published": stl[("latest_published", "start")].values,
                   "Start: quarters old": stl[("quarters_old", "start")].values,
                   "End: latest published": stl[("latest_published", "end")].values,
                   "End: quarters old": stl[("quarters_old", "end")].values})
table(ws, r + 1, dt, None, [14, 18, 14, 18, 14])

# ---------------- NBS release dates ----------------
ws = sheet("NBS release dates")
r = para(ws, 1, "Release dates of NBS/FRSC Road Transport Data used in the backtest", Font(name=F, bold=True, size=13), cols=5)
r = para(ws, r, "Where only the month or an upper bound was found, the LATEST plausible date is used, which can only make the backtest harder. Published figures were never revised: 777 state-quarters appearing in more than one release were identical in all 7 vintages compared.", NOTE, 42, cols=5)
rl = rt.rel.copy()
rl["release_date"] = rl.release_date.dt.date
rl = rl.rename(columns={"data_quarter": "Data quarter", "release_date": "Release date used", "confidence": "Confidence",
                        "evidence": "Evidence", "days_after_quarter_end": "Days after quarter end"})
table(ws, r + 1, rl[["Data quarter", "Release date used", "Days after quarter end", "Confidence", "Evidence"]],
      {"Days after quarter end": "0", "Release date used": "dd mmm yyyy"}, [12, 16, 12, 11, 80])

# ---------------- Other inputs ----------------
ws = sheet("Other inputs timing")
r = para(ws, 1, "Publication delay of every other input and how the backtest treats it", Font(name=F, bold=True, size=13), cols=4)
oi = rt.other_inputs_table().rename(columns={"input": "Input", "publication delay": "Publication delay",
                                             "extra_lag_quarters": "Extra lag (quarters)", "treatment in backtest": "Treatment in backtest"})
table(ws, r + 1, oi, None, [48, 30, 12, 80])

# ---------------- Road data (exploratory) ----------------
ws = sheet("Road data (exploratory)")
r = para(ws, 1, "Road dataset documentation - exploratory use only", Font(name=F, bold=True, size=13), cols=4)
doc = pd.DataFrame([
    ("Dataset", "HeiGIT (Heidelberg Institute for Geoinformation Technology): Nigeria - Planet Road Surface, Width and Passability Data (HDX)."),
    ("Method", "Deep-learning classification of PlanetScope satellite mosaics (3-4 m) for road segments taken from OpenStreetMap. Paper: Randhawa et al., 'The changing surface of the world's roads', arXiv 2512.04092."),
    ("Observation dates", "Two classifications: 2020 and 2024 PlanetScope mosaics. The exact months and the OpenStreetMap extract date are not stated in the paper's main text."),
    ("Release date", "2025. Not available for any forecast in the 2023-2026 test period."),
    ("Coverage", "Arterial roads only (OSM motorway, trunk, primary, secondary and their links): 26,164 segments, 61,907 km. Minor and rural roads excluded. 61,748 km fall inside the 37 state boundaries (FAO GAUL 2015)."),
    ("Accuracy", "89.2% overall surface accuracy against human-labelled samples (global); no Nigeria-specific accuracy published."),
    ("Change 2020-2024", "Not validated by the producers. In Nigeria, 8,899 km switch unpaved->paved but 1,179 km switch paved->unpaved (implausible, mostly classification noise), and 'unknown' rises from 245 to 3,263 km. 'Newly paved' therefore means 'classified differently in two images', not confirmed construction."),
    ("Highway share", "Share of a state's arterial-road km that is OSM motorway or trunk road (with links)."),
    ("Other road sources", "GRIP4 (Meijer et al. 2018; global road inventory, uneven Nigerian coverage, 88,086 km) and World Bank AICD federal roads (about 2009, Gombe missing): cross-checks only."),
], columns=["Item", "Detail"])
r = table(ws, r + 1, doc, None, [20, 120])
r += 1
ws.cell(r, 1, "Surface class 2020 vs 2024 (km)").font = B
r += 1
xt = pd.DataFrame({"2020 \\ 2024": ["paved", "unknown", "unpaved"], "paved": [44181, 123, 8899],
                   "unknown": [1909, 115, 1239], "unpaved": [1179, 7, 4255]})
r = table(ws, r, xt, {"paved": "#,##0", "unknown": "#,##0", "unpaved": "#,##0"}, None)
r += 1
for txt in [
    "How the road findings should be read:",
    "- Road length and highway share are associated with higher typical deaths across states (cross-sectional). This is a description of differences between states, not a forecasting gain and not a causal effect.",
    "- States classified as having more 2020-2024 paving had smaller Tier 1/2 over-forecasts in 2023-2026. This is an association only. It can reflect classification noise, regional differences (the 'most paving' group is mostly northern and north-central states), reporting changes or chance. It does not show that paving changed fatalities in either direction.",
    "- Adding road variables to Tier 2 did not improve forecasts, and the road data did not exist in real time.",
]:
    r = para(ws, r, txt, B if txt.endswith(":") else N, 32, cols=4)


# ---------------- Warnings ----------------
ws = sheet("Warnings")
r = para(ws, 1, "Early warnings and 80% ranges - issued at the start of each quarter (real publication dates)", Font(name=F, bold=True, size=13), cols=8)
for txt in [
    "Surge (what a warning tries to catch): reported deaths in a state-quarter more than 20% above that state's usual level, where usual level = average of the last 3 published values for the same quarter of the year, as known on the issue date.",
    "Warning: issued when the model's probability of a surge is at least 50%. Tier 1 probability = share of its earlier published forecast errors that would have produced a surge; Tier 2/3 = negative binomial distribution. Persistence rule = warn if the latest published quarter was itself a surge.",
    "Base rate: 119 of 481 state-quarters (25%) were surges, so a warning issued at random would be right about 1 time in 4.",
]:
    r = para(ws, r, txt, N, 32, cols=8)
wtab = rtw.warn_tab.loc["start"].reset_index().rename(columns={"rule": "Rule"})
r = table(ws, r + 1, wtab, {"false-alarm rate (share of warnings)": "0%", "missed-surge rate (share of surges)": "0%"},
          [40, 10, 10, 10, 10, 10, 14, 14], highlight=lambda row: row[0].startswith("Tier 1, warn if probability >= 50"))
r += 1
cov = rt.comp.loc["start"].loc[["Tier 1", "Tier 2", "Tier 3"], ["80% interval coverage"]].reset_index().rename(columns={"model": "Model"})
ws.cell(r, 1, "80% range coverage (target 80%)").font = B
r = table(ws, r + 1, cov, {"80% interval coverage": "0%"}, None)
r = para(ws, r + 1, "Lowering the probability cut-off to 30% catches more surges but most warnings become false alarms; the cut-off is a policy choice for users, so both are shown. The other timing scenarios are in output/realtime_warnings.csv.", NOTE, 30, cols=8)

# ---------------- Warning cut-off options ----------------
_s4 = importlib.util.spec_from_file_location("wc", ROOT / "notebooks" / "warning_cutoffs.py")
wc = importlib.util.module_from_spec(_s4)
_s4.loader.exec_module(wc)
ws = sheet("Warning cut-off options")
r = para(ws, 1, "Warning cut-off options for decision (start-of-quarter timing, 481 state-quarters, 13 quarters x 37 states)", Font(name=F, bold=True, size=13), cols=11)
for txt in [
    "Two choices: (1) the probability cut-off - warn when the chance of a surge is at least 50%, 40% or 30%; (2) a small-state rule - a surge must also be a rise of at least 3 or 5 deaths (where a state usually reports 6 deaths, a 20% rise is just 1-2 deaths). The minimum rise changes the definition of a surge, so the number of surges falls (119, 108, 99).",
    "Read: 'share of surges caught' = correct / surges; 'share of warnings correct' = correct / warnings. A warning issued at random would be correct about 1 time in 4 (base rate 25%). 'Warnings per quarter' = average number of states warned each quarter (out of 37).",
]:
    r = para(ws, r, txt, N, 45, cols=11)
K = wc.T[wc.T.method == "Tier 1"].copy()
K["option"] = ""
K.loc[(K["minimum rise (deaths)"] == 0) & (K["cut-off"] == "50%"), "option"] = "A (current)"
K.loc[(K["minimum rise (deaths)"] == 0) & (K["cut-off"] == "40%"), "option"] = "B"
K.loc[(K["minimum rise (deaths)"] == 3) & (K["cut-off"] == "50%"), "option"] = "C"
K["warnings per quarter"] = K.warnings / 13
ws.cell(r + 1, 1, "Tier 1 (the Outlook model): all combinations").font = B
cols = ["option", "minimum rise (deaths)", "cut-off", "surges", "warnings", "warnings per quarter", "correct", "false alarms", "missed",
        "share of surges caught", "share of warnings correct"]
r = table(ws, r + 2, K[cols], {"warnings per quarter": "0.0", "share of surges caught": "0%", "share of warnings correct": "0%"},
          [12, 11, 9, 9, 10, 11, 9, 10, 9, 12, 12], highlight=lambda row: row[0] != "")
r = para(ws, r + 1, "Options for discussion: A = keep 50% (about 10 states warned a quarter, 47% of surges caught, 41% of warnings correct). B = 40% (about 18 states a quarter, 66% caught, 34% correct). C = 50% plus a rise of at least 3 deaths (fewer small-state warnings, 39% caught, 34% correct). 30% warns about 25 of 37 states every quarter, which is too many to act on.", N, 45, cols=11)
ws.cell(r + 1, 1, "All methods and combinations").font = B
r = table(ws, r + 2, wc.T, {"share of surges caught": "0%", "share of warnings correct": "0%"}, None)

# ---------------- Cause-data check ----------------
ws = sheet("Cause-data check")
r = para(ws, 1, "Anomalous cause-of-crash quarters: checked against the original NBS reports", Font(name=F, bold=True, size=13), cols=5)
chk = pd.DataFrame([
    ("Q4 2022", "Road Transport Data Q4 2022 (Report Date: October 2023)", "SPV 1,803; OTHERS 1,247; WOT 42; total 4,835",
     "Exact match on all 18 codes", "OTHERS jumps to 26% of causes (usually ~3%), speed violation falls to 37% (usually ~57%), wrongful overtaking 1% (usually ~6%)"),
    ("Q2 2024", "Road Transport Data Q2 2024 (Report Date: November 2024)", "SPV 1,396; MDV 639; SOS 151; DGD 5; total 2,947",
     "Exact match on all 18 codes", "Mechanically deficient vehicle 22% (usually ~2.5%), sleeping on steering 5% (usually <0.5%), dangerous driving 0.2% (usually ~5%)"),
], columns=["Quarter", "Original source checked", "Printed national totals (examples)", "Our extracted data vs original", "What is unusual"])
r = table(ws, r + 1, chk, None, [10, 34, 34, 18, 60])
for txt in ["Conclusion: the anomalies are in NBS's published tables (the original quarterly report and every later cumulative release agree), not in our extraction.",
            "Treatment: cause shares for Q4 2022 and Q2 2024 are flagged and excluded from any cause-share analysis. Deaths and crash counts in those quarters match NBS totals and are kept. No forecasting model uses cause data.",
            "Related: the older 22-code cause list reappears in Q3 2024 (loss of control 23%), so cause categories are not consistent over time."]:
    r = para(ws, r + 1, txt, N, 32, cols=5)

# ---------------- Reporting quality (provisional) ----------------
ws = sheet("Reporting quality (provisional)")
r = para(ws, 1, "Provisional reporting-quality indicator by state - not validated", Font(name=F, bold=True, size=13), cols=9)
for txt in [
    "What it is: a RELATIVE ranking of states on two features of their own records (Q2 2020 - Q1 2026): (a) recorded crashes per 100,000 people per year and (b) the share of recorded crashes that are minor. Score = average of the two standardised values (log scale for a); states are split into thirds: lower / middle / higher.",
    "What it is not: an estimate of the share of crashes or deaths that go unrecorded in a state. The WHO national gap (about 36,700 estimated vs 6,205 reported deaths in 2021) cannot be divided across states. A low minor-crash share shows a different mix of recorded crashes; it is consistent with minor crashes going unrecorded but does not measure them, and real differences in crash risk and severity also affect both features.",
    "Deaths: recorded deaths per person did not vary significantly with distance to hospitals. This does NOT show that deaths are well recorded: an undercount that is similar everywhere, or driven by factors not measured here, would give the same result.",
    "Validation needed before any stronger use. Sources searched are listed in the sheet 'Validation data search': none is free, independent and covers all states, so the indicator stays provisional.",
]:
    r = para(ws, r, txt, N, 45, cols=9)
rq = pd.read_csv(OUT / "reporting_quality_provisional.csv").rename(columns={"state": "State", "indicator": "Indicator (provisional)"})
r = table(ws, r + 1, rq, {c: "0.00" for c in rq.columns[1:-1]} | {"minor share of recorded crashes": "0.0%"},
          [14, 14, 14, 12, 14, 11, 11, 9, 14])

# ---------------- Validation data search ----------------
ws = sheet("Validation data search")
r = para(ws, 1, "Search for independent state-level data to check the reporting-quality indicators (22 Oct 2026)", Font(name=F, bold=True, size=13), cols=5)
V = pd.DataFrame([
    ("WHO Global status report on road safety 2023", "National estimate only (about 36,700 deaths in 2021 vs 6,205 reported)", "Yes", "No - national only", "Already used for the national gap"),
    ("GBD (IHME) road-injury estimates", "Modelled national estimates; no published Nigeria state-level estimates found", "Yes (registration)", "No", "Not usable by state at present"),
    ("Civil registration of deaths (National Population Commission)", "Only about 2% of deaths in Lagos were reported and registered in 2021 (Vital Strategies)", "-", "No - far too incomplete", "Not usable"),
    ("Household injury survey (Labinjo et al. 2009, Injury Prevention)", "553 households in 7 states; road-injury death rate 1.6 per 1,000 (95% CI 0.5-3.8)", "Yes", "No - few states, small sample, published 2009", "Context only"),
    ("FRSC Statistics Digest", "Same source as the NBS tables", "Yes", "No - not independent", "Not usable"),
    ("Health-facility data (NHMIS / DHIS2, Federal Ministry of Health)", "Facility-reported injury cases by state", "Not public; request to FMoH", "Yes, if obtained", "Most promising: request state-level injury data"),
    ("Single-state hospital or mortuary studies (e.g. Ibadan mortuary study)", "One city or hospital, one period", "Papers", "Spot checks only", "Use for 2-3 states as a sample check"),
], columns=["Source", "What it contains", "Free?", "Can it check states?", "Verdict"])
r = table(ws, r + 1, V, None, [38, 52, 16, 22, 34])
r = para(ws, r + 1, "Conclusion: no free, independent dataset covers all 37 states, so the reporting-quality indicators stay provisional. Next: request NHMIS/DHIS2 injury data by state, and use published hospital/mortuary studies as spot checks for a few states.", N, 32, cols=5)

# ---------------- Outlook prototype ----------------
import importlib.util as _iu
spec3 = _iu.spec_from_file_location("ol", ROOT / "notebooks" / "outlook.py")
ol = _iu.module_from_spec(spec3)
spec3.loader.exec_module(ol)
ws = sheet("Outlook")
r = para(ws, 1, "Road Safety Outlook: forecasts of REPORTED road deaths by state (final draft; warning cut-off to be agreed)", Font(name=F, bold=True, size=13), cols=12)
M = ol.META
for txt in [
    f"Issued {M['issue date']}. Latest NBS data: {M['latest NBS data quarter']} (published {M['published on']}). Quarters that have ended but are not yet published: {M['quarters not yet published']}. Forecasts for: {M['target quarters']}.",
    "These are forecasts of deaths that will appear in NBS/FRSC figures, not of all road deaths (WHO estimates about 1 in 6 is reported). Model: Tier 1. Range: 80% - the reported figure is expected to fall inside it about 8 times in 10.",
    "Surge = reported deaths more than 20% above the usual level (average of the last 3 published values for that quarter). Status is shown under three options until the cut-off is agreed: A = warn if the chance of a surge is at least 50% (current); B = at least 40%; C = at least 50% and the rise must be at least 3 deaths. In testing, more than half of warnings were false alarms. 'No warning' is NOT a statement that risk is low. 'Insufficient data' = too little history to assess (none at this issue date).",
    "Note: several warnings are in states whose recent reported figures fell well below their own long-run level (e.g. Rivers, Bayelsa). The model expects a return towards the long-run level; whether that is a real risk or a change in recording is not known.",
]:
    r = para(ws, r, txt, N, 32, cols=12)
summ = pd.DataFrame({f"option {o}: states warned": ol.O.groupby("target quarter")[f"status option {o}"].apply(lambda v: int((v == "WARNING").sum()))
                     for o in ol.OPTIONS}).reset_index()
r = table(ws, r + 1, summ, None, None)
nt = ol.national.copy()
r = table(ws, r + 1, nt, {c: "#,##0" for c in nt.columns[1:]}, None)
r = para(ws, r + 1, "National range based on 13 test quarters only; treat as approximate.", NOTE, 18, cols=12)
O = ol.O.drop(columns=["status"]).copy()
r = table(ws, r + 1, O, {"forecast reported deaths": "0", "80% range low": "0", "80% range high": "0",
                         "usual level (3-yr same-quarter avg)": "0.0", "surge level (deaths)": "0.0",
                         "chance of >20% above usual": "0%", "chance of >20% and at least 3 deaths above usual": "0%"},
          [10, 13, 11, 9, 9, 12, 10, 11, 13, 12, 12, 12, 9, 9, 13, 40], highlight=lambda row: row[9] == "WARNING")

out = OUT / "Model_Comparison_RealTime.xlsx"
wb.save(out)
print("wrote", out)
