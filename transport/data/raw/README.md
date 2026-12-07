# Raw data

The raw source files are not stored in this repository. Download them and
place them in the folders below, then run `python run_all.py` from the
repository root.

| Folder | Contents | Where to get it |
|---|---|---|
| `nbs_road_transport/` | NBS *Road Transport Data* spreadsheets (.xlsx), Q2 2017 – Q1 2026, including the 2019 annual file | National Bureau of Statistics e-library: https://nigerianstat.gov.ng/elibrary |
| `frsc_statistical_digest/` | FRSC quarterly *Statistical Digest* PDFs, Q2 2024 – Q4 2025 | Federal Road Safety Corps: https://frsc.gov.ng |
| `oecd_irtad/` | OECD/ITF *Road Safety Annual Report* PDFs, 2015–2018 editions, named `oecd_<year>.pdf` | International Transport Forum: https://www.itf-oecd.org |

File names do not need to follow a fixed pattern, except that each NBS file
or table must carry its quarter (in a title or label inside the sheet, or in
the file name), each FRSC digest file name must contain its quarter and year,
and each OECD file name must contain its edition year.
