"""
CBN Statistical Bulletin — Indicator Extraction Script
=======================================================
AIPITA-NG Employment Sector Research Programme

Extracts 6 indicator tables from CBN annual Statistical Bulletin Excel files
and outputs a single merged long-format CSV/Excel.

Target sheets and columns extracted:
  A.1.2  Quarterly Monetary Aggregates    → NFA, NCG, CPS, M1, M2, M3
  A.4.1  Loans & Advances (DMBs)          → Total_DMB_Loans
  A.4.2  Sectoral Loans Distribution      → Agriculture, Manufacturing, Oil_Gas,
                                             Trade_Commerce, Services, Total
  A.4.3  Money Market Interest Rates      → MPR, TBill_Rate, Deposit_3M, Deposit_12M
  A.4.4  Deposit & Lending Rates          → Savings_Rate, Prime_Rate, Max_LendingRate,
                                             Spread (computed: Max - Savings)
  A.4.9  Loans to SMEs                    → SME_Loans_Mn, TotalCPS_Mn, SME_Share_pct
  A.7.2  Financial Deepening              → M3_GDP_pct, CPS_GDP_pct

Output date keys:
  - Quarterly data: Period column = "YYYY-QN" e.g. "2019-Q4"
  - Annual data:    Period column = "YYYY"    e.g. "2019"

Usage:
    python extract_cbn_indicators.py --file 2019_Statistical_Bulletin.xlsx
    python extract_cbn_indicators.py --folder data/raw/cbn_statistical_bulletin --output data/processed/CBN_Bulletin_Indicators.xlsx
"""

import pandas as pd
import numpy as np
import os
import glob
import argparse
import re


# ─────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────

def sf(v):
    """Safe float: returns float or None."""
    try:
        s = str(v).strip()
        # Skip range strings like "9.80 - 14.55" or "…"
        if '-' in s and any(c.isalpha() for c in s):
            return None
        if s in ('', '…', '-', 'nan', 'None', '*'):
            return None
        # Extract first number from range strings like "9.80 - 14.55"
        m = re.match(r'^([\d.]+)', s)
        if m:
            return float(m.group(1))
        return float(s)
    except:
        return None

def clean_year(v):
    """Extract clean integer year from a cell that may have superscripts like '20191' or '2017 1'."""
    try:
        s = str(v).strip()
        m = re.match(r'^(\d{4})', s)
        if m:
            y = int(m.group(1))
            if 1970 <= y <= 2030:
                return y
    except:
        pass
    return None

def quarter_label(year, quarter_str):
    """Convert year + 'Q1'/'Q2'/'Q3'/'Q4'/'Q42' → '2019-Q4'."""
    q = str(quarter_str).strip().upper()
    m = re.match(r'Q(\d)', q)
    if m:
        return f"{year}-Q{m.group(1)}"
    return None

def parse_period_col0_col1(df, data_start):
    """
    Generic parser for sheets where:
      col 0 = year (written only on first row of each year block)
      col 1 = quarter string Q1/Q2/Q3/Q4, or empty for annual rows
    Returns list of (period_str, row_index) tuples.
    """
    records = []
    current_year = None

    for i in range(data_start, len(df)):
        row = df.iloc[i]

        # Try to read year from col 0
        yr = clean_year(row.iloc[0])
        if yr:
            current_year = yr

        if current_year is None:
            continue

        # Check col 1 for quarter
        q_val = str(row.iloc[1]).strip() if len(row) > 1 else ''
        q_match = re.match(r'Q(\d)', q_val, re.IGNORECASE)

        if q_match:
            period = f"{current_year}-Q{q_match.group(1)}"
            records.append((period, i, 'quarterly'))
        elif q_val in ('', 'nan', 'None') and yr:
            # Annual row — year is in col 0, col 1 is blank
            records.append((str(current_year), i, 'annual'))

    return records

def find_data_start(df, start_search=2):
    """Find first row index where col 0 contains a 4-digit year."""
    for i in range(start_search, len(df)):
        if clean_year(df.iloc[i, 0]):
            return i
    return None


# ─────────────────────────────────────────────────────────────
# A.1.2 — Quarterly Monetary Aggregates
# Columns: NFA(1), NCG(2), CPS(3), M1(6), M2(8), M3(11)
# ─────────────────────────────────────────────────────────────
def extract_a12(df):
    """
    Header rows 2-3:
      col: 0      1    2    3    4     5     6   7    8   9    10   11     12      13    14
           Period NFA  NCG  CPS  CCP   CSLG  RM  M1   QM  ..   CBS  M3    PSDD    Res   CIC
    We need: NFA=col1, NCG=col2, CPS=col3, M1=col6, M2=col8 (QM in row3), M3=col11
    """
    data_start = find_data_start(df)
    if data_start is None:
        return pd.DataFrame()

    records = []
    current_year = None

    for i in range(data_start, len(df)):
        row = df.iloc[i]

        yr = clean_year(row.iloc[0])
        if yr:
            current_year = yr

        if current_year is None:
            continue

        q_val = str(row.iloc[0]).strip() if yr is None else str(row.iloc[1]).strip() if len(row) > 1 else ''

        # For a1.2: col0 has year, col1 has nothing (blank). Quarters are rows where col0='Q1' etc
        # Actually in this sheet: year row has col0=year, col1=blank.
        # Quarter rows have col0='Q1'/'Q2' etc (WAIT — let me re-check)
        # From inspection: year row e.g. row 4 col0=1981, row 5 col0='Q1' (col0!)
        # So quarter is in col0, year is also in col0 on year anchor rows
        col0_str = str(row.iloc[0]).strip()
        q_match = re.match(r'^Q(\d)', col0_str, re.IGNORECASE)

        if q_match:
            period = f"{current_year}-Q{q_match.group(1)}"
            records.append({
                'Period':   period,
                'Freq':     'Q',
                'A12_NFA':  sf(row.iloc[1]),
                'A12_NCG':  sf(row.iloc[2]),
                'A12_CPS':  sf(row.iloc[3]),
                'A12_M1':   sf(row.iloc[6]),
                'A12_M2':   sf(row.iloc[8]),
                'A12_M3':   sf(row.iloc[11]),
            })

    return pd.DataFrame(records)


# ─────────────────────────────────────────────────────────────
# A.4.1 — Loans and Advances (DMBs)
# Shape: (24,4): Period | CBs | MBs | DMBs
# Annual 2008-2017, then quarterly 2018-2019
# ─────────────────────────────────────────────────────────────
def extract_a41(df):
    data_start = 3  # row 2 is header "Period | CBs | MBs | DMBs", data from row 3
    records = []
    current_year = None

    for i in range(data_start, len(df)):
        row = df.iloc[i]
        col0 = str(row.iloc[0]).strip()

        yr = clean_year(col0)
        if yr:
            current_year = yr
            # Annual row — col1 has the annual value
            val = sf(row.iloc[3])  # col3 = DMBs total
            if val is not None:
                records.append({
                    'Period': str(current_year),
                    'Freq':   'A',
                    'A41_TotalDMB_Loans_Bn': val,
                })
            continue

        q_match = re.match(r'^Q(\d)', col0, re.IGNORECASE)
        if q_match and current_year:
            period = f"{current_year}-Q{q_match.group(1)}"
            records.append({
                'Period': period,
                'Freq':   'Q',
                'A41_TotalDMB_Loans_Bn': sf(row.iloc[3]),
            })

    return pd.DataFrame(records)


# ─────────────────────────────────────────────────────────────
# A.4.2 — Sectoral Distribution of Loans
# CRITICAL: Layout changes at row 39 (2014 onward — new column structure)
#
# Pre-2014 columns (rows 6-38):
#   col0=Period, col1=Agriculture, col2=Manufacturing, col3=Mining,
#   col4=RealEstate+Construction, col5=Bills, col6=DomesticTrade,
#   col7=Exports, col8=Imports, col9=PublicUtilities,
#   col10=Transport+Comms, col11=CreditFinInstitutions, col12=Govt,
#   col13=Personal+Professional, col14=Misc, col15=Total
#
# Post-2014 columns (rows 41-54):
#   col0=Period, col1=Agriculture, col2=MiningQuarrying, col3=Manufacturing,
#   col4=OilGas, col5=PowerEnergy, col6=RealEstate, col7=FinInsurance,
#   col8=Education, col9=..., col10=..., col11=Trade/Commerce,
#   col12=Govt, col13=Services, col14=Misc, col15=Total
# For 2014+, col mapping:
#   Agriculture=col1, Manufacturing=col3, Oil&Gas=col4,
#   Trade/Commerce=col11, Government=col12, Services=col13, Total=col15
# ─────────────────────────────────────────────────────────────
def extract_a42(df):
    records = []
    current_year = None
    in_new_format = False  # True after row 39

    for i in range(6, len(df)):
        row = df.iloc[i]
        col0 = str(row.iloc[0]).strip()

        # Detect format switch at row 39 (header row for new columns)
        if i == 39:
            in_new_format = True
            continue
        if i == 40:  # sub-header row
            continue

        yr = clean_year(col0)
        if yr:
            current_year = yr

        if current_year is None:
            continue

        q_match = re.match(r'^Q(\d)', col0, re.IGNORECASE)
        if q_match and current_year:
            period = f"{current_year}-Q{q_match.group(1)}"
            freq = 'Q'
        elif yr:
            period = str(current_year)
            freq = 'A'
        else:
            continue

        if not in_new_format:
            rec = {
                'Period':          period,
                'Freq':            freq,
                'A42_Agric_Bn':    sf(row.iloc[1]),
                'A42_Manuf_Bn':    sf(row.iloc[2]),
                'A42_Mining_Bn':   sf(row.iloc[3]),
                'A42_RealEst_Bn':  sf(row.iloc[4]),
                'A42_Trade_Bn':    sf(row.iloc[6]),
                'A42_OilGas_Bn':   None,
                'A42_Services_Bn': sf(row.iloc[10]),
                'A42_Total_Bn':    sf(row.iloc[15]) if row.shape[0] > 15 else None,
                'A42_Format':      'pre2014',
            }
        else:
            rec = {
                'Period':          period,
                'Freq':            freq,
                'A42_Agric_Bn':    sf(row.iloc[1]),
                'A42_Manuf_Bn':    sf(row.iloc[3]),
                'A42_Mining_Bn':   sf(row.iloc[2]),
                'A42_RealEst_Bn':  sf(row.iloc[6]),
                'A42_Trade_Bn':    sf(row.iloc[11]) if row.shape[0] > 11 else None,
                'A42_OilGas_Bn':   sf(row.iloc[4]),
                'A42_Services_Bn': sf(row.iloc[13]) if row.shape[0] > 13 else None,
                'A42_Total_Bn':    sf(row.iloc[15]) if row.shape[0] > 15 else None,
                'A42_Format':      'post2014',
            }

        records.append(rec)

    return pd.DataFrame(records)


# ─────────────────────────────────────────────────────────────
# A.4.3 — Money Market Interest Rates
# col0=Period, col1=MRR/MPR, col2=MPR(later), col3=TBill,
# col6=Deposit3M, col7=Deposit6M, col8=Deposit12M, col9=DepositOver12M
# Note: From 2008, col3 becomes a range like "9.55 - 4.50"; take col1 as MPR
# Annual 1981-2017, then quarterly 2018-2019
# ─────────────────────────────────────────────────────────────
def extract_a43(df):
    records = []
    current_year = None

    for i in range(6, len(df)):
        row = df.iloc[i]
        col0 = str(row.iloc[0]).strip()

        if col0.startswith('Source') or col0.startswith('Note'):
            break

        yr = clean_year(col0)
        if yr:
            current_year = yr

        if current_year is None:
            continue

        q_match = re.match(r'^Q(\d)', col0, re.IGNORECASE)
        if q_match and current_year:
            period = f"{current_year}-Q{q_match.group(1)}"
            freq = 'Q'
        elif yr:
            period = str(current_year)
            freq = 'A'
        else:
            continue

        records.append({
            'Period':           period,
            'Freq':             freq,
            'A43_MPR_pct':      sf(row.iloc[1]) if sf(row.iloc[1]) is not None else sf(row.iloc[2]),
            'A43_TBill_pct':    sf(row.iloc[3]) if row.shape[0] > 3 else None,
            'A43_Deposit3M_pct':  sf(row.iloc[6]) if row.shape[0] > 6 else None,
            'A43_Deposit12M_pct': sf(row.iloc[8]) if row.shape[0] > 8 else None,
        })

    return pd.DataFrame(records)


# ─────────────────────────────────────────────────────────────
# A.4.4 — Deposit & Lending Rates
# col0=Period, col1=Savings, col2=Prime, col3=Maximum
# Annual 1981-2017, then quarterly 2018-2019
# ─────────────────────────────────────────────────────────────
def extract_a44(df):
    records = []
    current_year = None

    for i in range(3, len(df)):
        row = df.iloc[i]
        col0 = str(row.iloc[0]).strip()

        if col0.startswith('Source') or col0.startswith('Note'):
            break

        yr = clean_year(col0)
        if yr:
            current_year = yr

        if current_year is None:
            continue

        q_match = re.match(r'^Q(\d)', col0, re.IGNORECASE)
        if q_match and current_year:
            period = f"{current_year}-Q{q_match.group(1)}"
            freq = 'Q'
        elif yr:
            period = str(current_year)
            freq = 'A'
        else:
            continue

        savings = sf(row.iloc[1])
        prime   = sf(row.iloc[2])
        maxrate = sf(row.iloc[3])
        spread  = round(maxrate - savings, 4) if (maxrate is not None and savings is not None) else None

        records.append({
            'Period':               period,
            'Freq':                 freq,
            'A44_Savings_Rate_pct': savings,
            'A44_Prime_Rate_pct':   prime,
            'A44_Max_Rate_pct':     maxrate,
            'A44_Spread_pct':       spread,
        })

    return pd.DataFrame(records)


# ─────────────────────────────────────────────────────────────
# A.4.9 — Loans to SMEs
# col0=Period, col1=SME_Loans_Mn, col2=TotalCPS_Mn, col3=SME_Share_pct
# Annual 1992-2017, then quarterly 2018-2019
# ─────────────────────────────────────────────────────────────
def extract_a49(df):
    records = []
    current_year = None

    for i in range(5, len(df)):
        row = df.iloc[i]
        col0 = str(row.iloc[0]).strip()

        if col0.startswith('Source') or col0.startswith('Note'):
            break

        yr = clean_year(col0)
        if yr:
            current_year = yr

        if current_year is None:
            continue

        q_match = re.match(r'^Q(\d)', col0, re.IGNORECASE)
        if q_match and current_year:
            period = f"{current_year}-Q{q_match.group(1)}"
            freq = 'Q'
        elif yr:
            period = str(current_year)
            freq = 'A'
        else:
            continue

        records.append({
            'Period':                period,
            'Freq':                  freq,
            'A49_SME_Loans_Mn':      sf(row.iloc[1]),
            'A49_TotalCPS_Mn':       sf(row.iloc[2]),
            'A49_SME_Share_pct':     sf(row.iloc[3]),
        })

    return pd.DataFrame(records)


# ─────────────────────────────────────────────────────────────
# A.7.2 — Financial Deepening
# col0=Year, col1=M2_M3_Bn, col2=CPS_Bn, col3=GDP_Bn,
# col4=M3_GDP_pct, col5=CPS_GDP_pct
# Annual only
# ─────────────────────────────────────────────────────────────
def extract_a72(df):
    records = []

    for i in range(4, len(df)):
        row = df.iloc[i]
        col0 = str(row.iloc[0]).strip()

        if col0.startswith('Source') or col0.startswith('Note'):
            break

        yr = clean_year(col0)
        if not yr:
            continue

        records.append({
            'Period':           str(yr),
            'Freq':             'A',
            'A72_M3_Bn':        sf(row.iloc[1]),
            'A72_CPS_Bn':       sf(row.iloc[2]),
            'A72_GDP_Bn':       sf(row.iloc[3]),
            'A72_M3_GDP_pct':   sf(row.iloc[4]),
            'A72_CPS_GDP_pct':  sf(row.iloc[5]),
        })

    return pd.DataFrame(records)


# ─────────────────────────────────────────────────────────────
# MASTER EXTRACTOR
# ─────────────────────────────────────────────────────────────

# Map of sheet name fragments → extractor function
# We use substring matching because sheet names have trailing spaces
EXTRACTORS = {
    'a1.2':  ('A12', extract_a12),
    'a4.1':  ('A41', extract_a41),
    'a4.2':  ('A42', extract_a42),
    'a4.3':  ('A43', extract_a43),
    'a4.4':  ('A44', extract_a44),
    'a4.9':  ('A49', extract_a49),
    'a7.2':  ('A72', extract_a72),
}

def find_sheet(sheet_names, key):
    """Find a sheet name that starts with key (case-insensitive, ignoring spaces)."""
    key_clean = key.replace('.', '').replace(' ', '').lower()
    for name in sheet_names:
        name_clean = name.replace('.', '').replace(' ', '').lower()
        if name_clean.startswith(key_clean) or key_clean in name_clean:
            return name
    return None

def extract_from_file(path):
    """Extract all 7 indicator tables from a single CBN bulletin file."""
    source_label = os.path.basename(path)
    print(f"\n  Processing: {source_label}")

    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True)
    sheet_names = wb.sheetnames
    wb.close()

    results = {}
    for key, (label, func) in EXTRACTORS.items():
        sheet = find_sheet(sheet_names, key)
        if sheet is None:
            print(f"    WARNING: Sheet '{key}' not found in {source_label}")
            continue
        df_raw = pd.read_excel(path, sheet_name=sheet, header=None)
        try:
            extracted = func(df_raw)
            if not extracted.empty:
                extracted['Source_File'] = source_label
                results[label] = extracted
                print(f"    {label} ({sheet.strip()}): {len(extracted)} rows | "
                      f"{extracted['Period'].min()} → {extracted['Period'].max()}")
        except Exception as e:
            print(f"    ERROR extracting {label}: {e}")

    return results


def merge_results(all_results_list):
    """
    Concatenate and deduplicate extracted tables across multiple files.
    For each indicator table, keep the row from the file with the latest period coverage.
    """
    # Group by indicator label
    by_label = {}
    for file_results in all_results_list:
        for label, df in file_results.items():
            if label not in by_label:
                by_label[label] = []
            by_label[label].append(df)

    merged = {}
    for label, dfs in by_label.items():
        combined = pd.concat(dfs, ignore_index=True)
        # Rank files by max period (latest file wins)
        file_max = combined.groupby('Source_File')['Period'].max().rename('file_max')
        combined = combined.join(file_max, on='Source_File')
        combined = combined.sort_values(['Period', 'file_max'], ascending=[True, False])
        combined = combined.drop_duplicates(subset='Period', keep='first')
        combined = combined.drop(columns=['file_max'])
        combined = combined.sort_values('Period').reset_index(drop=True)
        merged[label] = combined
        print(f"  {label}: {len(combined)} unique periods | {combined['Period'].min()} → {combined['Period'].max()}")

    return merged


def save_outputs(merged, output_path):
    """Save each indicator table to a separate sheet in one Excel file, plus a combined long CSV."""
    # Excel: one sheet per indicator
    with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
        for label, df in merged.items():
            df.to_excel(writer, sheet_name=label, index=False)
        print(f"\n  Saved Excel: {output_path} ({len(merged)} sheets)")

    # CSV: concatenate all — long format with a 'Table' column
    all_dfs = []
    for label, df in merged.items():
        df2 = df.copy()
        df2.insert(0, 'Table', label)
        all_dfs.append(df2)

    csv_path = output_path.replace('.xlsx', '.csv')
    combined = pd.concat(all_dfs, ignore_index=True)
    combined.to_csv(csv_path, index=False)
    print(f"  Saved CSV:  {csv_path}")

    return combined


# ─────────────────────────────────────────────────────────────
# CLI ENTRY POINT
# ─────────────────────────────────────────────────────────────

def run(files, output_path):
    print(f"\nCBN Indicator Extraction — {len(files)} file(s)")
    print("=" * 60)

    all_results = []
    for path in files:
        results = extract_from_file(path)
        all_results.append(results)

    print(f"\nMerging...")
    merged = merge_results(all_results)

    print(f"\nSaving outputs...")
    save_outputs(merged, output_path)

    return merged


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Extract CBN Statistical Bulletin indicators.')
    parser.add_argument('--file',   help='Single CBN Excel file path')
    parser.add_argument('--folder', help='Folder containing multiple CBN Excel files')
    parser.add_argument('--output', default='CBN_Bulletin_Indicators.xlsx', help='Output Excel path (a CSV with the same name is also written)')
    args = parser.parse_args()

    files = []
    if args.file:
        files = [args.file]
    elif args.folder:
        files = sorted(glob.glob(os.path.join(args.folder, '*.xlsx')))
    else:
        print("Provide --file or --folder")
        exit(1)

    run(files, args.output)
