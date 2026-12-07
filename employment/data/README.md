# Data

Nothing in this folder is committed. Create the layout below and place your copies of the source files in `data/raw/`. Everything in `data/processed/` is written by the notebooks.

```
data/
├── raw/
│   ├── nlfs_reports/               NBS Nigeria Labour Force Survey reports (PDF)
│   ├── cbn_monthly_reports/        CBN Monthly Economic Reports (PDF)
│   ├── cbn_statistical_bulletin/   CBN Statistical Bulletin tables (.xlsx)
│   ├── cpi_national_monthly/       NBS monthly CPI releases (.xlsx), national Table 1
│   ├── cpi_state_monthly/          NBS monthly CPI releases (.xlsx) with state tables
│   ├── igr_reports/                NBS state Internally Generated Revenue reports (.xlsx / .pdf)
│   ├── Employment_by_sector.csv
│   ├── unemployment_rate_sex_age.csv
│   ├── Youth_NEET_rate.xlsx
│   ├── Worldbank_Nigeria_Poverty_Data.csv    World Bank WDI (standard 4-line header)
│   ├── Informal_Employment_Rate.xlsx
│   ├── Manufacturing_Capacity_Utilization.xlsx
│   ├── Nigeria_VIIRS_Monthly.csv             VIIRS night-lights, national monthly (Google Earth Engine export)
│   ├── Nigeria_state_nightlights_panel.csv   VIIRS night-lights by state (Google Earth Engine export)
│   └── MPI_2022_by_state.csv                 Multidimensional Poverty Index 2022, by state
└── processed/                      generated
```

## Notes

- **IGR file names.** The IGR extractor (`AIPITA_07`) ranks reports by publication date so that the most recent revision of each state-year wins. The dates are keyed by file name in `REPORT_DATES`. Names are matched with or without spaces turned into underscores. A report not listed there sorts as oldest, so add new reports to that dictionary.
- **CPI for notebook 03.** `AIPITA_03_Feature_Engineering` reads `data/processed/NBS_CPI_Master_1995_2024.csv`. This is the national CPI master, with the columns produced by `merge_nbs_cpi`, covering 1995–2024 and saved as CSV.
- **Two CBN outputs.** `CBN_Indicators.csv` comes from the Monthly Economic Reports (`Exchange_Rate_Extractor`) and feeds the panel. The Statistical Bulletin extractor writes `CBN_Bulletin_Indicators.*` so the two never overwrite each other.
