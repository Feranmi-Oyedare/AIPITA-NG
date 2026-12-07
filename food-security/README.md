# A state-level early warning system for food price spikes in Nigeria

Code and processed data for *A State-Level Early Warning System for Food Price
Spikes in Nigeria: Integrating Supply-Concentration Risk with Machine Learning
and Bayesian Uncertainty Quantification* (Feranmi Oyedare, Hamoye Foundation).

The project builds a state × month panel for Nigeria's 36 states and the FCT
(2018–2024) from seven public sources and uses it to:

1. predict whether a state's food CPI will spike two months ahead, comparing
   XGBoost with logistic regression and a persistence baseline;
2. compare the drivers each model relies on with SHAP, including
   supply-concentration features (production HHI, distance to the nearest
   staple-producing state, and a fuel-price × distance interaction); and
3. quantify forecast uncertainty with a hierarchical Bayesian model with
   regime-varying coefficients (before and after the May 2023 fuel-subsidy
   removal), tested on a single split and with seven-fold walk-forward
   validation.

## Repository layout

```
├── run_pipeline.py          rebuild the panel and model inputs from data/raw
├── pipeline/                numbered scripts, run in order
├── notebooks/               exploration, feature engineering, classifiers, Bayesian single split
├── outputs/                 cleaned sources, panels, model inputs and results
├── images/                  figures
├── data/raw/                source files (not committed; see data/raw/README.md)
└── archive/                 superseded versions, kept for the record
```

## Pipeline

| Step | File | Input → output |
|---|---|---|
| 01 | `pipeline/01_clean_rainfall.py` | CHIRPS dekadal rainfall → `out_rainfall_state_month.csv` |
| 02 | `pipeline/02_clean_conflict.py` | ACLED events and fatalities → `out_conflict_state_month.csv` |
| 03a | `pipeline/03a_parse_pms_xlsx.py` | NBS PMS spreadsheets → `out_pms_state_month_first.csv` (2016 – Oct 2024) |
| 03 | `pipeline/03_parse_pms.py` | NBS PMS spreadsheets and PDFs → `out_pms_state_month.csv` (Jun 2024 onward) |
| 04 | `pipeline/04_parse_cpi.py` | NBS state CPI (Table 5) → `out_cpi_state_month.csv` |
| 05 | `pipeline/05_clean_fx.py` | CBN exchange rates → `out_fx_national_month.csv` |
| 06 | `pipeline/06_clean_rtfp.py` | World Bank RTFP → `out_rtfp_state_month.csv` |
| 07 | `pipeline/07_parse_fmard.py` | FMARD Agricultural Performance Surveys → `fmard_all_years.csv` |
| 07a | `pipeline/07a_find_fmard_tables.py` | helper: lists the pages holding state crop tables in each survey PDF |
| 08 | `pipeline/08_merge_panel.py` | all cleaned sources → `master_panel.csv` (FMARD: 2008–2009 seasons) |
| 09 | `pipeline/09_supply_features.py` | → `master_panel_supply.csv` (HHI, breadbasket distances, fuel × distance) |
| – | `notebooks/00_exploratory_insights.ipynb` | figures in `images/` |
| – | `notebooks/01_feature_engineering.ipynb` | → `model_features.csv` (lags, rolling means, spike target) |
| – | `notebooks/02_classifiers_and_shap.ipynb` | persistence, logistic regression, XGBoost, cross-model SHAP |
| 10 | `pipeline/10_build_bsts_data.py` | → `bsts_model_data.csv` (all regressors lagged two months) |
| – | `notebooks/03_bsts_single_split.ipynb` | Bayesian model, train 2018–2022, test 2023–2024 |
| 11 | `pipeline/11_bsts_single_split_metrics.py` | PR-AUC and interval width for the single split |
| 12 | `pipeline/12_bsts_diagnose_interval_width.py` | which rows and regressors make the intervals very wide |
| 13 | `pipeline/13_bsts_clipping_fix.py` | clips standardised test regressors to ±5 SD and compares |
| 13a | `pipeline/13a_bsts_clip_sweep.py` | same for clipping thresholds of 3, 4, 5 and 7 SD → `bsts_clip_sweep.csv` |
| 14 | `pipeline/14_bsts_walk_forward.py` | seven-fold walk-forward validation |
| 15 | `pipeline/15_bsts_walk_forward_shrinkage.py` | same, with a shrinkage prior on the post-regime coefficients |
| 16 | `pipeline/16_build_ablation_features.py` | classifier features with and without the supply features |
| 17 | `pipeline/17_bsts_summary.py` | single split and walk-forward in one run, clipped and unclipped |
| 18 | `pipeline/18_classifier_ablation.py` | do the supply features improve the classifiers? (all together, across seeds) |
| 19 | `pipeline/19_isolated_ablation.py` | removes each supply feature group in turn → `isolated_ablation.csv` |

`pipeline/state_mapping.py` maps OCHA P-codes to state names, and
`pipeline/paths.py` sets the project folders, so every script runs from any
machine.

## How to run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. put the source files in data/raw/ (see data/raw/README.md)
# 2. build the panel and model inputs
python run_pipeline.py
# 3. figures and models
jupyter nbconvert --to notebook --execute --inplace notebooks/00_exploratory_insights.ipynb
jupyter nbconvert --to notebook --execute --inplace notebooks/02_classifiers_and_shap.ipynb
jupyter nbconvert --to notebook --execute --inplace notebooks/03_bsts_single_split.ipynb
cd pipeline
python 11_bsts_single_split_metrics.py
python 12_bsts_diagnose_interval_width.py
python 13_bsts_clipping_fix.py
python 13a_bsts_clip_sweep.py
python 14_bsts_walk_forward.py            # refits the model seven times; slow
python 15_bsts_walk_forward_shrinkage.py  # slow
python 17_bsts_summary.py                 # slow
python 18_classifier_ablation.py
python 19_isolated_ablation.py
```

All processed files are already in `outputs/`, so any step can be rerun on its
own without the raw data. The exceptions are the large posterior files
(`*.npy`, `*.nc`) that steps 11–13 read. They are not committed; running
`notebooks/03_bsts_single_split.ipynb` recreates them.

## Results

All figures are for the held-out test period, January 2023 – October 2024
(814 state-months for the Bayesian model, 740 labelled rows for the
classifiers; spike rate 31–32%).

| Model | ROC-AUC | Notes |
|---|---|---|
| Persistence baseline | 0.428 | |
| Logistic regression | 0.575 | PR-AUC 0.355 |
| XGBoost | 0.550 (CV-selected: 0.540) | PR-AUC 0.362 |
| Bayesian model, single split | 0.642 | 95% coverage 0.931; PR-AUC 0.481 |
| Bayesian model, 7-fold walk-forward | 0.595 | 95% coverage 0.791; PR-AUC 0.362 |
| Same, shrinkage prior | 0.594 | 95% coverage 0.784; PR-AUC 0.374 |

* SHAP rankings of the two classifiers agree moderately (Spearman ρ = 0.437,
  p = 0.013). The fuel × distance interaction ranks 9th for logistic
  regression and 17th for XGBoost. Adding the supply-concentration features
  changes logistic regression's ROC-AUC by +0.006 (95% CI −0.006 to +0.017)
  and XGBoost's by −0.016 (−0.051 to +0.015) (step 18).
* Clipping standardised test regressors to ±5 SD (77 of 814 rows) cuts the
  single-split mean 95% interval width from 12.9 to 8.7 percentage points with
  no change in coverage or ROC-AUC (step 13).
* Walk-forward performance is weakest in July–September 2023 (95% coverage
  0.53; mean forecast 0.89% against an actual 3.18%) and January–March 2024
  (0.46; 1.61% against 3.56%).

XGBoost and PyMC results can differ slightly between package versions; these
were produced with XGBoost 3.4 and PyMC 5.

## Notes

* **FMARD crop figures.** In the 2009 Agricultural Performance Survey, the
  table of millet, cowpea and groundnut production (page 80) sits under a
  heading carried over from the sorghum/maize/rice table. Step 07 identifies
  tables by their own titles and reads it correctly. An earlier parser, kept in
  `archive/`, read it as sorghum/maize/rice; results produced before this
  correction used those figures. The breadbasket states are now maize:
  Kaduna, Kano, Niger; rice: Niger, Kwara, Kaduna; sorghum: Borno, Kano,
  Zamfara.
* **Regressor timing.** Every regressor in the Bayesian model is lagged two
  months, so each prediction uses only information available two months
  ahead. An earlier input file lagged fuel × distance by one month.
* **Fuel prices.** Step 08 combines both PMS outputs; using only
  `out_pms_state_month.csv` would drop all fuel prices before June 2024.
* **NBS CPI, Bauchi.** In every report vintage examined, Bauchi's Food CPI
  equals the preceding state's All Items value, an error in the NBS template.
  These values are flagged (`flag_suspect`) rather than used.
* **World Bank RTFP** covers only 14 states and is used only in a secondary
  14-state model.
* **Step 15** fits with a few divergent transitions in five of seven folds
  (8 to 52 of 6,000 draws); all R-hat values are below 1.01.

## Data sources

National Bureau of Statistics (CPI and Inflation Reports; PMS Price Watch),
Central Bank of Nigeria (exchange rates), World Bank Real-Time Food Prices,
Climate Hazards Center CHIRPS rainfall (via WFP/HDX), ACLED (via HDX), and the
Federal Ministry of Agriculture and Rural Development Agricultural Performance
Survey. See `data/raw/README.md` for file names.

## Data availability

Processed panels and model outputs are included in `outputs/`. The raw source files in `data/raw/` (NBS price and CPI releases, FMARD/APS reports, rainfall and other inputs) are not included; they are available on request or can be obtained from the original sources listed above.

To request data, open an issue on the AIPITA-NG repository or contact [help@hamoye.org]. Please say briefly what you plan to use the data for. Files from third parties (e.g. NBS, CBN, FRSC, NIGGRID) remain subject to their original terms of use.

Place the files as described in the data README in this folder, then run the pipeline as described above.
