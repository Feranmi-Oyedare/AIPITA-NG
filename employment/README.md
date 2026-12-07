# Nigerian Labour-Market Nowcasting Under Data Scarcity

This is the research pipeline for two tasks:

- Nowcasting Nigerian labour underutilisation (LU2) between NLFS releases.
- Building a state-level structural vulnerability index.

Only six national NLFS quarters are available under the current methodology, so the pipeline leans on proxy indicators:

- CBN monetary and FX series
- NBS CPI
- Manufacturing capacity utilisation
- VIIRS night-lights
- State IGR

> **Code only.** The NBS, CBN, World Bank and satellite source data are not redistributed here.
> Put your copies in `data/raw/` (see [`data/README.md`](data/README.md)). The notebooks rebuild every derived dataset from those files.

## Repository layout

```
├── notebooks/
│   ├── paths.py                  # shared folder definitions (RAW, PROCESSED, FIGURES, RESULTS)
│   ├── NLFS_Extraction_Notebook  # extraction notebooks …
│   ├── …                         # … and analysis notebooks AIPITA_01 … AIPITA_09
├── scripts/                      # command-line versions of two extractors
├── data/                         # git-ignored: raw/ (you supply) and processed/ (generated)
├── outputs/                      # git-ignored: figures/ and results/ (generated)
├── requirements.txt
└── .gitignore
```

Run every notebook from inside `notebooks/` so that `from paths import …` resolves. Output folders are created automatically.

## Run order

**Stage 1: extract source reports → `data/processed/`**

| Notebook | Input (`data/raw/…`) | Output (`data/processed/…`) |
|---|---|---|
| `NLFS_Extraction_Notebook` | `nlfs_reports/` (NLFS PDFs) | `NLFS_Extracted.xlsx`, `NLFS_Extracted_trend_panel.csv` |
| `Exchange_Rate_Extractor` | `cbn_monthly_reports/` (CBN Monthly Economic Report PDFs) | `CBN_Indicators.csv` (inflation, FX, oil, M3, reserves) |
| `CBN_Indicator_Extraction` | `cbn_statistical_bulletin/` (CBN Statistical Bulletin .xlsx) | `CBN_Bulletin_Indicators.xlsx/.csv` (credit, rates, deepening) |
| `merge_nbs_cpi` | `cpi_national_monthly/` (NBS CPI .xlsx) | `NBS_CPI_Master.xlsx` |
| `AIPITA_07_IGR_Extractor` | `igr_reports/` (NBS state IGR .xlsx/.pdf) | `IGR_state_year_wide.csv`, `IGR_state_year_panel.csv` |
| `AIPITA_08_CPI_Extractor` | `cpi_state_monthly/` (NBS CPI reports with state tables) | `CPI_state_month_panel.csv`, `CPI_state_latest_snapshot.csv` |

**Stage 2: build the master panel**

| Notebook | Purpose |
|---|---|
| `AIPITA_Master_Merge` | Annual master panel: CPI, CBN, ILO labour series, World Bank poverty |
| `integrate_viirs_informal` | Adds night-lights and the informal-employment rate; writes `VIIRS_Quarterly.csv` |
| `AIPITA_01_MasterPanel_Integration` | Adds NLFS quarters, CBN monthly indicators and MCU; writes the quarterly validation panel |

**Stage 3: analysis**

| Notebook | Purpose |
|---|---|
| `AIPITA_02_Phase1_Validation` | Six validation tests and the Phase 1 verdict (figures → `outputs/figures/`) |
| `AIPITA_03_Feature_Engineering` | Quarterly feature matrix, target series and aligned dataset |
| `AIPITA_04_Modeling` | Three-lens nowcast (composite index, Bayesian ridge, XGBoost) with leave-one-out validation |
| `AIPITA_05_BSTS` | Bayesian structural time-series estimate of latent labour-market stress (PyMC) |
| `AIPITA_06_Vulnerability_Index_FULL` | State vulnerability index from four proxies (MPI, CPI, IGR per capita, night-lights per capita) |
| `AIPITA_09_SHAP_Analysis` | SHAP feature attribution (exploratory) |

Results tables go to `outputs/results/`. These include:

- `Phase2_Model_Comparison.csv`
- `Phase2_Nowcast_LU2.csv`
- `Phase2_Feature_Engineering_Summary.xlsx`
- `State_Vulnerability_Index_FULL.csv`

### Command-line extractors

```bash
python scripts/merge_nbs_cpi.py --folder data/raw/cpi_national_monthly --output data/processed/NBS_CPI_Master.xlsx
python scripts/extract_cbn_indicators.py --folder data/raw/cbn_statistical_bulletin --output data/processed/CBN_Bulletin_Indicators.xlsx
```

`merge_nbs_cpi.py` is the same code as the `merge_nbs_cpi` notebook. `extract_cbn_indicators.py` is an earlier version of the CBN Statistical Bulletin extractor; the `CBN_Indicator_Extraction` notebook covers more tables.

## Key methodological notes

- The state vulnerability index is a **relative structural-vulnerability ranking**, not a per-state LU2 prediction. The data supports ranking, not calibrated forecasts.
- Night-lights and IGR are used **per capita**; CPI is used as **inflation**, not as a price level.
- Index inputs and weights were **locked before validation**. Weights are not tuned to fit MPI.
- With six target quarters, all nowcast results are validated leave-one-out and reported with explicit uncertainty. They should be read as weak-signal estimates.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cd notebooks && jupyter lab
```

The tested Python version is 3.11+. XGBoost results can differ in the second decimal place across library versions.

## Data availability

No data are included in this folder. The source files and processed datasets are available on request.

To request data, open an issue on the AIPITA-NG repository or contact [help@hamoye.org]. Please say briefly what you plan to use the data for. Files from third parties (e.g. NBS, CBN, FRSC, NIGGRID) remain subject to their original terms of use.

Place the files as described in the data README in this folder, then run the pipeline as described above.
