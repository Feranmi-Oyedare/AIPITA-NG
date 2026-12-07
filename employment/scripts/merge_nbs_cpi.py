"""
NBS CPI Table 1 Merge Script — AIPITA-NG Research Programme
==============================================================
Usage:
    python merge_nbs_cpi.py --folder data/raw/cpi_national_monthly --output data/processed/NBS_CPI_Master.xlsx

What it does:
    - Reads any number of NBS CPI monthly Excel files from a folder
    - Auto-detects two format versions:
        Format A (pre-~Oct 2023): All Items | All Items less Farm Produce | Food
        Format B (Oct 2023+):     All Items | Food | All Items less Farm Produce and Energy
    - Extracts Table 1 data from sheet 0 of each file
    - Deduplicates by date (keeps the row from the latest-dated file)
    - Outputs a clean long-format CSV or Excel: one row per month

Output columns:
    Date                          — YYYY-MM string
    Year, Month, Month_Name       — integers and name
    AllItems_Monthly/12mAvg/MoM_pct/YoY_pct/12mAvgChg_pct
    Food_Monthly/12mAvg/MoM_pct/YoY_pct/12mAvgChg_pct
    AllItems_LessFarm_*           — available in Format A files only (pre-2023)
    Core_LessFarmEnergy_*         — available in Format B files only (2023+)
    Format_Version                — which format version the row came from
    Source_File                   — which Excel file the row was extracted from
"""

import pandas as pd
import numpy as np
import os
import glob
import argparse
from datetime import datetime


MONTH_ABBR = {
    'jan':'January','feb':'February','mar':'March','apr':'April',
    'may':'May','jun':'June','jul':'July','aug':'August',
    'sep':'September','oct':'October','nov':'November','dec':'December'
}
MONTH_TO_NUM = {
    'january':1,'february':2,'march':3,'april':4,'may':5,'june':6,
    'july':7,'august':8,'september':9,'october':10,'november':11,'december':12
}

COL_ORDER = [
    'Date','Year','Month','Month_Name',
    'AllItems_Monthly','AllItems_12mAvg','AllItems_MoM_pct',
    'AllItems_YoY_pct','AllItems_12mAvgChg_pct',
    'Food_Monthly','Food_12mAvg','Food_MoM_pct',
    'Food_YoY_pct','Food_12mAvgChg_pct',
    'AllItems_LessFarm_Monthly','AllItems_LessFarm_12mAvg',
    'AllItems_LessFarm_MoM_pct','AllItems_LessFarm_YoY_pct',
    'AllItems_LessFarm_12mAvgChg_pct',
    'Core_LessFarmEnergy_Monthly','Core_LessFarmEnergy_12mAvg',
    'Core_LessFarmEnergy_MoM_pct','Core_LessFarmEnergy_YoY_pct',
    'Core_LessFarmEnergy_12mAvgChg_pct',
    'Format_Version','Source_File'
]


def sf(v):
    """Safe float conversion — returns None for NaN or non-numeric."""
    try:
        f = float(v)
        return f if not np.isnan(f) else None
    except:
        return None


def extract_cpi_table1(path):
    """
    Extract Table 1 from a single NBS CPI Excel file.
    Returns a DataFrame with one row per month.
    """
    source_label = os.path.basename(path)
    df = pd.read_excel(path, sheet_name=0, header=None)

    # Detect format version from category row (row index 2)
    cat_row = [str(c).strip() for c in df.iloc[2].tolist()]
    is_format_b = any('Energy' in c for c in cat_row)

    # Find data start row: first row where col 0 is a 4-digit year
    data_start = None
    for i, row in df.iterrows():
        try:
            y = int(float(row.iloc[0]))
            if 1990 <= y <= 2030:
                data_start = i
                break
        except:
            continue

    if data_start is None:
        print(f"  WARNING: Could not find data start in {source_label}, skipping.")
        return pd.DataFrame()

    records = []
    current_year = None
    prev_month_num = None

    for i in range(data_start, len(df)):
        row = df.iloc[i]

        # Update year if explicitly written in col 0
        explicit_year = None
        try:
            y = int(float(row.iloc[0]))
            if 1990 <= y <= 2030:
                explicit_year = y
                current_year = y
        except:
            pass

        # Parse month
        month_raw = str(row.iloc[1]).strip()
        month_clean = MONTH_ABBR.get(month_raw.lower(), month_raw)
        month_num = MONTH_TO_NUM.get(month_clean.lower())

        if month_num is None or current_year is None:
            prev_month_num = None
            continue

        # Year rollover: only when year not explicit and month goes backward
        if explicit_year is None and prev_month_num is not None and month_num < prev_month_num:
            current_year += 1

        prev_month_num = month_num

        rec = {
            'Date': f"{current_year}-{month_num:02d}",
            'Year': current_year,
            'Month': month_num,
            'Month_Name': month_clean,
            'AllItems_Monthly':       sf(row.iloc[2]),
            'AllItems_12mAvg':        sf(row.iloc[3]),
            'AllItems_MoM_pct':       sf(row.iloc[4]),
            'AllItems_YoY_pct':       sf(row.iloc[5]),
            'AllItems_12mAvgChg_pct': sf(row.iloc[6]),
        }

        if not is_format_b:
            # Format A: col 7-11 = All Items less Farm Produce; col 12-16 = Food
            rec.update({
                'AllItems_LessFarm_Monthly':       sf(row.iloc[7]),
                'AllItems_LessFarm_12mAvg':        sf(row.iloc[8]),
                'AllItems_LessFarm_MoM_pct':       sf(row.iloc[9]),
                'AllItems_LessFarm_YoY_pct':       sf(row.iloc[10]),
                'AllItems_LessFarm_12mAvgChg_pct': sf(row.iloc[11]),
                'Food_Monthly':        sf(row.iloc[12]),
                'Food_12mAvg':         sf(row.iloc[13]),
                'Food_MoM_pct':        sf(row.iloc[14]),
                'Food_YoY_pct':        sf(row.iloc[15]),
                'Food_12mAvgChg_pct':  sf(row.iloc[16]),
                'Core_LessFarmEnergy_Monthly':       None,
                'Core_LessFarmEnergy_12mAvg':        None,
                'Core_LessFarmEnergy_MoM_pct':       None,
                'Core_LessFarmEnergy_YoY_pct':       None,
                'Core_LessFarmEnergy_12mAvgChg_pct': None,
            })
        else:
            # Format B: col 7-11 = Food; col 12-16 = All Items less Farm Produce and Energy
            rec.update({
                'Food_Monthly':        sf(row.iloc[7]),
                'Food_12mAvg':         sf(row.iloc[8]),
                'Food_MoM_pct':        sf(row.iloc[9]),
                'Food_YoY_pct':        sf(row.iloc[10]),
                'Food_12mAvgChg_pct':  sf(row.iloc[11]),
                'Core_LessFarmEnergy_Monthly':       sf(row.iloc[12]),
                'Core_LessFarmEnergy_12mAvg':        sf(row.iloc[13]),
                'Core_LessFarmEnergy_MoM_pct':       sf(row.iloc[14]),
                'Core_LessFarmEnergy_YoY_pct':       sf(row.iloc[15]),
                'Core_LessFarmEnergy_12mAvgChg_pct': sf(row.iloc[16]),
                'AllItems_LessFarm_Monthly':       None,
                'AllItems_LessFarm_12mAvg':        None,
                'AllItems_LessFarm_MoM_pct':       None,
                'AllItems_LessFarm_YoY_pct':       None,
                'AllItems_LessFarm_12mAvgChg_pct': None,
            })

        rec['Format_Version'] = 'B_2023plus' if is_format_b else 'A_pre2023'
        rec['Source_File'] = source_label
        records.append(rec)

    result = pd.DataFrame(records)
    print(f"  {source_label}: {len(result)} rows | {result['Date'].min()} → {result['Date'].max()} | {rec['Format_Version']}")
    return result


def merge_all_files(folder, output_path):
    """
    Read all .xlsx files from folder, merge into one clean master dataset.
    """
    files = sorted(glob.glob(os.path.join(folder, '*.xlsx')))
    if not files:
        print(f"No .xlsx files found in {folder}")
        return

    print(f"\nFound {len(files)} files in {folder}")
    print("Extracting...")

    all_dfs = []
    for path in files:
        df = extract_cpi_table1(path)
        if not df.empty:
            all_dfs.append(df)

    if not all_dfs:
        print("No data extracted.")
        return

    # Concatenate all
    combined = pd.concat(all_dfs, ignore_index=True)

    # Sort by date, then by source file name descending (so later files win on dedupe)
    combined = combined.sort_values(['Date', 'Source_File'], ascending=[True, False])

    # Deduplicate: for each date, keep the row from the most-recently-named file
    combined = combined.drop_duplicates(subset='Date', keep='first')
    combined = combined.sort_values('Date').reset_index(drop=True)

    # Apply column order
    available_cols = [c for c in COL_ORDER if c in combined.columns]
    combined = combined[available_cols]

    print(f"\nMASTER DATASET:")
    print(f"  Rows:       {len(combined)}")
    print(f"  Date range: {combined['Date'].min()} → {combined['Date'].max()}")
    print(f"  Duplicates: {combined.duplicated('Date').sum()}")

    # Save
    if output_path.endswith('.xlsx'):
        combined.to_excel(output_path, index=False, sheet_name='CPI_Master')
    else:
        combined.to_csv(output_path, index=False)

    print(f"\n  Saved to: {output_path}")

    # Validation report
    print("\nCOLUMN COMPLETENESS:")
    for c in available_cols[4:]:
        n_null = combined[c].isnull().sum()
        pct = (1 - n_null/len(combined)) * 100
        bar = '█' * int(pct/5) + '░' * (20 - int(pct/5))
        print(f"  {c:<45} [{bar}] {pct:.0f}%")

    return combined


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Merge NBS CPI Excel files into master dataset.')
    parser.add_argument('--folder', required=True, help='Folder containing NBS CPI .xlsx files')
    parser.add_argument('--output', default='NBS_CPI_Master.csv', help='Output file path (.csv or .xlsx)')
    args = parser.parse_args()
    merge_all_files(args.folder, args.output)
