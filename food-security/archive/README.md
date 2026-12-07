# Archive

Earlier versions kept for the record. They are not part of the pipeline.

| File | What it was | Replaced by |
|---|---|---|
| `scripts/03_merge_master_v0.py` | First merge of rainfall and conflict only | `pipeline/08_merge_panel.py` |
| `scripts/07_parse_fmard_v1.py` | First FMARD parser (page-by-page config for the 2009 survey). It labelled the millet/cowpea/groundnut production table on page 80 as sorghum/maize/rice, because that table sits under a heading carried over from the previous table. Its output is `outputs/out_fmard_all_years_state_crop.csv` | `pipeline/07_parse_fmard.py`, whose figures match the survey |
| `scripts/10_build_bsts_data_v1.py` | First Bayesian input file, with fuel × distance lagged one month instead of two | `pipeline/10_build_bsts_data.py` |
| `scripts/11_validate_v0_baseline.py` | Check that the full pipeline still matches the v0 rainfall/conflict panel | (one-off check; its outputs are in `outputs/` here) |
| `notebooks/02_train_xgboost_v1.ipynb` | First classifier run (fixed national spike threshold) | `notebooks/02_classifiers_and_shap.ipynb` |
| `notebooks/02_train_xgboost_v2.ipynb` | Second run, before the CV search and SHAP comparison | `notebooks/02_classifiers_and_shap.ipynb` |
| `notebooks/03_shap_analysis_v1.ipynb` | XGBoost-only SHAP analysis | SHAP section of `notebooks/02_classifiers_and_shap.ipynb` |
