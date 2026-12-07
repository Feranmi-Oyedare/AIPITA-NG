# Raw data

The source files are not stored in this repository. Download them and place
them here with the names and folders below, then run `python run_pipeline.py`
from the repository root.

| Put here | Source | Used by |
|---|---|---|
| `nga-rainfall-subnat-full.csv` | WFP / CHIRPS dekadal rainfall for Nigeria, subnational, via the Humanitarian Data Exchange (HDX) | `01_clean_rainfall.py` |
| `nigeria_hrp_political_violence_events_and_fatalities_by_month-year_as-of-23jul2026.xlsx` | ACLED political violence events and fatalities by month, via HDX | `02_clean_conflict.py` |
| `pms/` (all PMS *Price Watch* reports and tables, .xlsx and .pdf, any subfolders) | National Bureau of Statistics (NBS), *Premium Motor Spirit (Petrol) Price Watch* | `03a_parse_pms_xlsx.py`, `03_parse_pms.py` |
| `cpi/` (monthly *CPI and Inflation Report* spreadsheets, Jan 2019 – Oct 2024) | NBS, *CPI and Inflation Report* | `04_parse_cpi.py` |
| `Monthly_Average_Exchange_Rates_Data_in_Excel.xlsx`, `NFEM_Rates_Data_in_Excel.xlsx` | Central Bank of Nigeria (CBN) exchange-rate data | `05_clean_fx.py` |
| `NGA_RTFP_mkt_2007_2026-07-06.csv` | World Bank, Real-Time Food Prices (RTFP), Nigeria market level | `06_clean_rtfp.py` |
| `Agricultural_Performance_Survey/` (`Agricultural-Performance-Survey-of-<year>-Wet-Season-in-Nigeria.pdf`) | Federal Ministry of Agriculture (FMARD), *Agricultural Performance Survey* | `07_parse_fmard.py`, `07a`, `07b` |

Also used in exploratory work but not in the pipeline: FAO FPMA food prices
(`Food Prices FPMA.csv`) and WFP HungerMap data (`wfp-hungermap-data-for-nga*.csv`).

NBS reports are on the NBS e-library (https://nigerianstat.gov.ng/elibrary);
HDX datasets on https://data.humdata.org.
