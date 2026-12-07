# Nigeria Grid Reliability from Nighttime Lights

This repository holds the code for *Estimating Electricity Grid Reliability in Nigeria Using Satellite-Derived Nighttime Lights, Grid Generation Statistics, and Bayesian Latent Variable Modelling*.

The pipeline combines three monthly series (January 2020 – February 2026):

- VIIRS nighttime radiance
- NIGGRID grid generation
- Niger Delta gas-flaring radiance

From these it does five things:

1. Builds a composite reliability score.
2. Models the score with XGBoost and SHAP.
3. Estimates a latent reliability series with a Bayesian model in PyMC.
4. Scores Nigeria's LGAs.
5. Maps the results at state and LGA level.

> **Code only.** The data are not included in this repository. The processed datasets are available from the author on reasonable request. See [`data/README.md`](data/README.md) for the expected inputs.

## Repository layout

```
├── notebooks/
│   ├── nigeria_grid_reliability.ipynb      # produces every result in the paper
│   ├── paths.py                            # folder definitions (RAW, OUTPUTS, FIGURES)
│   └── exploratory/
│       └── power_plant_sustainability.ipynb  # earlier exploratory work, not used in the paper
├── data/README.md                          # inputs to place in data/raw/ (git-ignored)
├── outputs/                                # generated tables and figures (git-ignored)
├── requirements.txt
└── .gitignore
```

## What the main notebook does

| Section | Paper section | Output |
|---|---|---|
| Load and merge VIIRS, flaring and generation; feature engineering | III-B, III-D | `outputs/master_nigeria_electricity.csv` |
| Ratio-based flare correction (`adjusted_rad_fixed`, α = 0.5) | III-C | |
| Composite score: 0.40 delivery + 0.35 supply + 0.25 stability, each min–max scaled | III-E, IV-A | |
| XGBoost with `TimeSeriesSplit` (3 folds), then refit without `anomaly_flag` (11 features) | III-F, IV-B, Tables II, IV, V | |
| Flare-correction sensitivity, α ∈ {0.3, 0.5, 0.7} | V, Table IX | `outputs/alpha_sensitivity.csv` |
| Bayesian latent model: logit-normal prior on reliability, HalfNormal(0.15) noise per signal; NUTS with 4 chains × 2,000 draws | III-H, IV-D, Table VI | `outputs/nigeria_master_final.csv`, `figures/bayesian_reliability.png` |
| SHAP summary, dependence and worst-month waterfall | III-G, IV-C | `figures/shap_*.png` |
| LGA scores (delivery and stability normalised within each LGA; national supply) | III-I, IV-E, IV-F, Tables VII, VIII | `outputs/lga_reliability_scores.csv` |
| State and LGA choropleth maps (GADM boundaries) | Fig. 6 | interactive Plotly maps |

At national level, `light_stability` is the spatial coefficient of variation in each month's composite (`std_rad / mean_rad`). At LGA level it is the 3-month rolling standard deviation of LGA mean radiance.

## Running

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cd notebooks && jupyter lab        # open nigeria_grid_reliability.ipynb and Run All
```

PyMC and ArviZ are pinned to the versions used for the paper. Results from XGBoost and SHAP can move slightly between XGBoost versions, because of differences in row and column subsampling.

## Data availability

No data are included in this folder. The VIIRS and gas-flaring series (Google Earth Engine exports), the transcribed NIGGRID generation series, the engineered master dataset and the LGA scores are available on request. LGA and state boundaries come from GADM 4.1.

To request data, open an issue on the AIPITA-NG repository or contact [help@hamoye.org]. Please say briefly what you plan to use the data for. Files from third parties (e.g. NBS, CBN, FRSC, NIGGRID) remain subject to their original terms of use.

Place the files as described in the data README in this folder, then run the pipeline as described above.
