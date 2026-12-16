# Nigeria Road Safety Outlook

**Live dashboard:** https://nigeria-road-safety-outlook.streamlit.app · **API:** https://roadsafety-api.onrender.com/docs

Quarterly forecasts of **reported** road-crash deaths for Nigeria's 37 states, with surge warnings.
The pipeline validates the data, replays history to measure accuracy, retrains, and republishes the
Outlook automatically every week. The forecasting method comes from the accompanying research paper
(below); this part of the repository turns it into a tested, deployed system.

## Architecture

```mermaid
flowchart LR
    A["NBS / FRSC road transport releases<br/>(PDF and Excel, irregular)"] -->|research pipeline<br/>manual step on each release| B["master_panel.csv"]
    subgraph GHA["GitHub Actions - every Monday"]
        C["ingest<br/>manifest + data hash"] --> D{"validate"}
        D -- "errors" --> X["job fails<br/>email alert"]
        D -- "ok" --> E["evaluate<br/>leakage-safe backtest"]
        E --> F["train<br/>model.pkl + metadata"]
        F --> G["forecast<br/>Outlook"]
    end
    B --> C
    E --> H[("monitoring/<br/>metrics_history.csv")]
    G --> I[("published/<br/>Outlook files")]
    I --> J["Streamlit dashboard"]
    B --> K["Docker image on Render<br/>runs the pipeline at build"]
    K --> L["FastAPI<br/>/outlook /warnings /metrics"]
```

## How it works

| Stage | Module | What it does |
|---|---|---|
| ingest | `roadsafety.ingest` | Loads the state x quarter panel and NBS release dates; writes a manifest with a SHA-256 data fingerprint |
| validate | `roadsafety.validate` | Checks states, duplicates, death counts and release dates; errors stop the pipeline, warnings are logged |
| evaluate | `roadsafety.backtest`, `roadsafety.metrics` | Replays 2018-2026: each forecast uses only data published by its issue date; scores MAE, WAPE, bias and surge warnings |
| train | `roadsafety.train` | Fits the production model on everything public today and saves it with metadata |
| forecast | `roadsafety.forecast` | Current and next quarter for every state, 80% ranges, surge warnings |
| serve | `roadsafety.api`, `dashboard/app.py` | FastAPI service (Docker, Render) and Streamlit dashboard |

## Run it yourself

```bash
cd road-safety
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,api,dashboard]"

roadsafety run                         # ingest -> validate -> evaluate -> train -> forecast
pytest                                 # 29 tests, including the paper regression tests
uvicorn roadsafety.api:app --reload    # API at http://127.0.0.1:8000/docs
streamlit run dashboard/app.py         # dashboard at http://localhost:8501

docker build -t roadsafety-api . && docker run -p 8000:8000 roadsafety-api
```

## Engineering decisions

- **No look-ahead.** NBS publishes 2-14 months late. `roadsafety.availability` restricts every forecast,
  in the backtest and in production, to quarters released by its issue date; a test checks every
  historical forecast for leakage.
- **The refactor is proven, not assumed.** Regression tests require the package to reproduce the paper
  exactly (Tier 2 MAE 12.92 on 481 test state-quarters; 65 warnings, 34 correct; the 22 Oct 2026 Outlook).
- **Batch prediction.** Forecasts are computed on a schedule and served from files, so the API never
  refits a model during a request.
- **Independent front ends.** The dashboard reads the published files, not the API, so it keeps working
  when the free-tier API is asleep.
- **Bad data fails loudly.** Validation errors stop the scheduled job, which emails the repository owner.
- **Traceable results.** Every metrics row and saved model records the hash of the data it came from;
  the metrics history gains a row only when the data changes.

## Limitations

- Forecasts are of **reported** deaths. The WHO estimated about 36,700 road deaths in Nigeria in 2021, against 6,205 reported.
- New NBS releases are published as PDFs at irregular times with no API, so adding a new quarter (its
  release date and the rebuilt panel) is a manual step; everything after it is automated.
- Tier 1 (all quarters) was identified on the test quarters and is reported as exploratory.
- The free Render instance sleeps when idle; the first request after a pause takes about a minute.

The research code is unchanged in `research/`; run the commands in the section below from that folder.

---

## Research paper: Forecasting reported road deaths for Nigeria's 37 states in real time

Code and processed data for *Forecasting Reported Road Deaths for Nigeria's 37 States in Real Time: Simple
Models, Early Warnings and the Limits of the Data* (Feranmi Oyedare, Hamoye Foundation).

The project builds a state × quarter panel of reported road-crash deaths (NBS/FRSC, 2017–2026) with
population, rainfall, night-time lights, temperature, conflict, fuel prices and calendar features, and uses
it to:

1. forecast each state's reported deaths for the next quarter with three models of increasing complexity
   (a seasonal state-level model, a negative binomial model, and an XGBoost correction), compared with naive
   baselines;
2. evaluate them **in real time**: every forecast uses only the NBS releases that were public on its issue
   date (publication delays are 42–431 days);
3. issue surge warnings and a prototype quarterly **Outlook** for all 37 states; and
4. explore whether road infrastructure and access to emergency care relate to deaths and to what gets
   recorded.

## Repository layout

```
├── run_pipeline.py        build the state x quarter panel from the raw downloads
├── run_roads.py           optional: road and emergency-access features (needs geopandas)
├── run_windows.bat        double-click helper for run_pipeline.py on Windows
├── pipeline/              data extraction and cleaning (one module per source)
├── notebooks/             models, evaluation, warnings, Outlook and exploratory tests
├── gee/                   Google Earth Engine scripts for the satellite and road inputs
├── output/                the panel, intermediate files and all results
└── data/                  raw downloads (not committed; see data/README.md)
```

## How to run

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 1. put the downloads in data/ (see data/README.md), then build the panel
python run_pipeline.py --data data
python run_roads.py --data data                       # optional, needs geopandas

# 2. model notebooks (Tier 1, Tier 2, Tier 3)
jupyter nbconvert --to notebook --execute --inplace notebooks/01_exploration_and_seasonal_baseline.ipynb
jupyter nbconvert --to notebook --execute --inplace notebooks/02_exploration_baseline_tier2.ipynb
jupyter nbconvert --to notebook --execute --inplace notebooks/03_tier3_xgboost.ipynb

# 3. real-time evaluation, warnings and the Outlook
python notebooks/realtime_evaluation.py
python notebooks/realtime_warnings.py
python notebooks/warning_cutoffs.py
python notebooks/outlook.py 2026-10-22

# 4. exploratory tests and the summary workbook
python notebooks/reporting_gap_tests.py
python notebooks/road_tests.py
python notebooks/build_comparison_workbook.py
```

Every file in `output/` is already included, so each step in 2–4 can be rerun on its own without the raw
data. The scripts in `notebooks/` are run from the repository root.

| Step | Writes |
|---|---|
| `run_pipeline.py` | `master_panel.csv` / `.xlsx`, one file per source, `pipeline_log.txt`, extraction checks |
| `run_roads.py` | `road_features_state.csv`, `road_paved_share_state_quarter.csv`, `emergency_features_state.csv` |
| notebooks 01–03 | `tier1_*`, `tier2_*`, `tier3_*` forecasts and validation files |
| `realtime_evaluation.py` | `realtime_model_comparison.csv`, `realtime_forecasts.csv`, `realtime_mae_by_state.csv`, `release_dates_*.csv` |
| `realtime_warnings.py`, `warning_cutoffs.py` | `warning_cutoff_options.csv`, `warning_cutoff_detail.csv` |
| `outlook.py` | `outlook_prototype.csv`, `outlook_prototype_national.csv`, `outlook_option_summary.csv`, `outlook_meta.csv` |
| `reporting_gap_tests.py` | `reporting_gap_*.csv`, `reporting_quality_provisional.csv` |
| `road_tests.py` | `road_test_*.csv` |
| `build_comparison_workbook.py` | `Model_Comparison_RealTime.xlsx` (all results in one workbook) |

`notebooks/build_notebook.py` regenerates notebook 01 from source; it is not needed to reproduce results.

## Main results

Test period: Q1 2023 – Q1 2026, 481 state-quarters. Forecasts issued at the start of each quarter using
only the data published by then.

| Model | MAE (deaths per state-quarter) |
|---|---|
| Tier 2: negative binomial | 12.92 |
| Tier 3: Tier 2 + XGBoost | 13.05 |
| Tier 1: state level × season (last 8 quarters) | 13.35 |
| Seasonal average (3 years) | 13.45 |
| Persistence | 15.74 |
| Seasonal naive | 16.06 |
| Tier 1, all quarters (*identified on the test quarters; exploratory*) | 12.65 |

Model settings were chosen on a validation window (Q3 2021 – Q4 2022); the all-quarters version of Tier 1
was identified on the test quarters and is reported separately. Tier 3 results vary slightly between
XGBoost versions (13.09 in the paper's run).

**Warnings.** A surge is reported deaths more than 20% above the state's usual level (average of the last
three published values for the same quarter); 119 of the 481 test state-quarters were surges. At the
pre-specified 50% cut-off, Tier 1 issues 135 warnings, of which 41% are followed by a surge, catching 47% of
surges. At the 65% cut-off used in the Outlook (chosen after the test results were seen), it issues 65
warnings, 52% correct, catching 29% of surges.

**Outlook (issued 22 October 2026).** At the 65% cut-off, 7 states are warned for October–December 2026
and 4 for January–March 2027; national forecast 1,529 reported deaths for October–December 2026.

## Notes on the data

- Every crash and cause table must contain all 37 states and add up to the TOTAL row NBS prints; problems
  are flagged in `pipeline_log.txt` and `nbs_extraction_log.csv`, never silently fixed.
- Newer NBS releases repeat earlier quarters; the newest release is used, and figures appearing in several
  releases are compared (none have been revised).
- Cause tables that are corrupted in a release (e.g. Q1–Q2 2023 in the 2025–26 files) are taken from the
  newest release where they pass the checks.
- Missing quarters stay empty. There are no state-level crash data for 2017Q1, 2017Q2, 2018Q3, 2019Q1–Q4
  (2019 was published as a full-year report only) and 2020Q1. Q4 2017 cause data are a scanned image and
  cannot be read.
- The forecasts are of **reported** deaths. The WHO estimated about 36,700 road deaths in Nigeria in 2021,
  against 6,205 reported.
- The reporting-pattern groups in `reporting_quality_provisional.csv` are a provisional, unvalidated
  indicator of recording patterns, not a ranking of how complete each state's reporting is.

## Data sources

National Bureau of Statistics (Road Transport Data, compiled from FRSC returns; Demographic Bulletin; PMS
Price Watch), ACLED, CHIRPS rainfall, VIIRS night-time lights, ERA5 temperature, WorldPop, HeiGIT road
surface data, GRIP4, GRID3 health facilities and the Malaria Atlas Project travel-time surface. See
`data/README.md` for file names and links.

## Data availability

The processed panel, model outputs and forecasts are included in `output/`. The raw downloads in `data/` are not included; they are available on request or can be obtained from the original sources listed above.

To request data, open an issue on the AIPITA-NG repository or contact [help@hamoye.org]. Please say briefly what you plan to use the data for. Files from third parties (e.g. NBS, CBN, FRSC, NIGGRID) remain subject to their original terms of use.

Place the files as described in the data README in this folder, then run the pipeline as described above.
