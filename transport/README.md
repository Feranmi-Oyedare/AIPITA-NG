# Nigeria road transport data

Scripts to extract and clean Nigeria's official road-crash statistics into
tidy, analysis-ready tables:

* **NBS Road Transport Data** – road traffic crashes, injuries and deaths by
  state and quarter, Q2 2017 – Q1 2026 (plus the 2019 annual table).
* **FRSC Statistical Digests** – the same state table from the FRSC quarterly
  digests, Q2 2024 – Q4 2025, used to cross-check the NBS figures.
* **OECD/ITF Road Safety Annual Reports** – national road-safety indicators
  for Nigeria from the 2015–2017 editions.
* **NiMet Seasonal Rainfall Prediction** – predicted rainfall season and
  totals by state and LGA for 2026.

## Repository layout

```
├── run_all.py                     rebuild all processed files
├── scripts/
│   ├── extract_nbs_rtc_state.py   NBS spreadsheets  -> data/processed/nbs_rtc_state.csv
│   ├── extract_frsc_digest.py     FRSC digest PDFs  -> data/processed/frsc_digest_rtc_state.csv
│   ├── extract_oecd_indicators.py OECD/ITF reports  -> data/processed/oecd_nigeria_indicators.{csv,json}
│   └── fetch_nimet_rainfall.py    NiMet API         -> data/processed/nimet_srp_2026.json
├── data/
│   ├── raw/                       source files (not committed; see data/raw/README.md)
│   └── processed/                 outputs (committed)
├── requirements.txt
└── .env.example                   template for the NiMet API key
```

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# put the source files in data/raw/ (see data/raw/README.md), then:
python run_all.py
```

To re-download the NiMet data you need your own API key:

```bash
cp .env.example .env            # then edit .env and add your key
export $(cat .env | xargs)
python run_all.py --with-nimet
```

## Outputs

### `nbs_rtc_state.csv` and `frsc_digest_rtc_state.csv`

One row per period and state (36 states and the FCT).

| Column | Meaning |
|---|---|
| `period` | `Q# YYYY`, or `Annual 2019` for the 2019 annual table |
| `source_file` | file the row was taken from |
| `state` | standardised state name (e.g. *Nassarawa* → *Nasarawa*) |
| `fatal`, `serious`, `minor` | crashes by severity |
| `total_cases` | total crashes |
| `number_injured`, `number_killed` | people injured and killed |
| `total_casualty`, `people_involved` | casualties and people involved |

The NBS file covers 31 periods from Q2 2017 to Q1 2026. Q3 2018 and Q1 2020
are not in the source files used here, and 2019 is available only as an
annual table.

Notes on how the NBS tables are read:

* Tables are found by their content (a `STATE | FATAL | SERIOUS` header), not
  by sheet name, because sheet names vary between releases.
* Newer releases repeat earlier quarters. When two files cover the same
  quarter, the file whose latest quarter is most recent is kept (with `rev`
  files last). This does not depend on file modification dates.
* An untitled extra table in a workbook is skipped if the workbook also has
  labelled tables. In `Road Transport FRSC Q3 2022.xlsx`, Sheet2 holds the
  Q4 2022 figures and would otherwise be mislabelled Q3 2022.

For the seven quarters covered by both sources (Q2 2024 – Q4 2025), the FRSC
digest figures match the NBS figures exactly.

### `oecd_nigeria_indicators.csv` / `.json`

One row per indicator, one column per report edition (2015, 2016, 2017).
Each edition reports data for one or two years before its publication year;
`fatalities_latest_year` gives the year of the fatality count. The 2018 file
is the short summary edition without country chapters, so it is skipped.
Indicators an edition does not report are left blank (e.g. phone use in 2016).

### `nimet_srp_2026.json`

The NiMet API response for each state: a list of LGA records with rainfall
onset, season end, season length (days) and predicted annual rainfall (mm).
No data was returned for Rivers State.

## Data sources

* National Bureau of Statistics (NBS), *Road Transport Data*, compiled from
  Federal Road Safety Corps (FRSC) returns.
* Federal Road Safety Corps, *Statistical Digest* (quarterly).
* OECD/International Transport Forum, *Road Safety Annual Report* (IRTAD),
  2015–2017 editions, Nigeria chapter. Data in these chapters come from FRSC
  and were not validated by IRTAD.
* Nigerian Meteorological Agency (NiMet), Seasonal Rainfall Prediction API.

Reported road deaths in Nigeria are known to be well below the true number;
the WHO estimated about 36,700 road deaths in 2021 against 6,205 reported.

## Data availability

Processed state-level tables are included in `data/processed/`. The raw source files (NBS and FRSC reports, OECD/ITF data, NiMet rainfall) are not included; they are available on request or can be obtained from the original sources listed above.

To request data, open an issue on the AIPITA-NG repository or contact [help@hamoye.org]. Please say briefly what you plan to use the data for. Files from third parties (e.g. NBS, CBN, FRSC, NIGGRID) remain subject to their original terms of use.

Place the files as described in the data README in this folder, then run the pipeline as described above.
