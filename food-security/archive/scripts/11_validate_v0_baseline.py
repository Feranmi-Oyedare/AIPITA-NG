"""
Validate that the current rainfall + conflict sources (out_rainfall_state_month.csv,
out_conflict_state_month.csv) haven't regressed relative to master_panel_v0.csv --
the last known-good rainfall+conflict panel, before PMS/CPI/RTFP/FX/FMARD were
added on top of it.

This does NOT merge v0 into the pipeline. It's a standalone check to run once
before trusting 08_merge_panel.py's output, and again any time the rainfall
or conflict source scripts are re-run.

Checks:
  1. Date-range regression: does the current combined range still cover
     everything v0 covered? (v0 goes back to 1981 -- if a current source
     script was regenerated with a narrower window, e.g. only 2016+, this
     catches it before it silently shrinks the master panel.)
  2. Missing cells: any (state, year_month) present in v0 but absent from
     the current sources.
  3. Value drift: for cells present in both, do rainfall_mm, rainfall_pct_of_avg,
     n_dekads, conflict_events, conflict_fatalities still match (within a
     small float tolerance)?

Exits with a non-zero-ish summary printed either way -- read the printed
report rather than relying on a return code.
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import pandas as pd

V0_PATH = str(OUT / "master_panel_v0.csv")
RAIN_PATH = str(OUT / "out_rainfall_state_month.csv")
CONFLICT_PATH = str(OUT / "out_conflict_state_month.csv")

FLOAT_COLS = ["rainfall_mm", "rainfall_pct_of_avg"]
INT_COLS = ["n_dekads", "conflict_events", "conflict_fatalities"]
TOLERANCE = 1e-6


def build_current_panel() -> pd.DataFrame:
    rain = pd.read_csv(RAIN_PATH)
    conflict = pd.read_csv(CONFLICT_PATH)
    return pd.merge(rain, conflict, on=["state", "year_month"], how="outer")


def check_range(v0: pd.DataFrame, current: pd.DataFrame) -> None:
    v0_min, v0_max = v0["year_month"].min(), v0["year_month"].max()
    cur_min, cur_max = current["year_month"].min(), current["year_month"].max()
    print(f"v0 range:      {v0_min} -> {v0_max}  ({v0['year_month'].nunique()} distinct months)")
    print(f"current range: {cur_min} -> {cur_max}  ({current['year_month'].nunique()} distinct months)")

    if cur_min > v0_min:
        print(f"⚠️  REGRESSION: current sources start at {cur_min}, v0 had data back to {v0_min}. "
              f"Rainfall/conflict history before {cur_min} would be silently dropped from the master panel.")
    if cur_max < v0_max:
        print(f"⚠️  current sources end at {cur_max}, earlier than v0's {v0_max}. "
              f"(Expected if v0 was simply built more recently -- not necessarily a bug.)")
    if cur_min <= v0_min and cur_max >= v0_max:
        print("✅  current sources fully cover v0's date range.")


def check_missing_cells(v0: pd.DataFrame, current: pd.DataFrame) -> pd.DataFrame:
    v0_keys = v0.set_index(["state", "year_month"]).index
    cur_keys = current.set_index(["state", "year_month"]).index
    missing = v0_keys.difference(cur_keys)
    print(f"\n(state, year_month) cells in v0 but missing from current sources: {len(missing)}")
    if len(missing):
        missing_df = pd.DataFrame(missing.tolist(), columns=["state", "year_month"])
        by_month = missing_df.groupby("year_month")["state"].apply(list)
        preview = by_month.head(15)
        for month, states in preview.items():
            print(f"  {month}: {states}")
        if len(by_month) > 15:
            print(f"  ... ({len(by_month) - 15} more months affected)")
    return missing_df if len(missing) else pd.DataFrame(columns=["state", "year_month"])


def check_value_drift(v0: pd.DataFrame, current: pd.DataFrame) -> pd.DataFrame:
    compare_cols = [c for c in FLOAT_COLS + INT_COLS if c in v0.columns and c in current.columns]
    merged = pd.merge(
        v0[["state", "year_month"] + compare_cols],
        current[["state", "year_month"] + compare_cols],
        on=["state", "year_month"], how="inner", suffixes=("_v0", "_current"),
    )

    mismatches = []
    for col in compare_cols:
        a, b = merged[f"{col}_v0"], merged[f"{col}_current"]
        both_present = a.notna() & b.notna()
        if col in FLOAT_COLS:
            diff = (a - b).abs()
            bad = both_present & (diff > TOLERANCE)
        else:
            bad = both_present & (a != b)
        if bad.any():
            bad_rows = merged.loc[bad, ["state", "year_month"]].copy()
            bad_rows["column"] = col
            bad_rows["v0_value"] = merged.loc[bad, f"{col}_v0"].values
            bad_rows["current_value"] = merged.loc[bad, f"{col}_current"].values
            mismatches.append(bad_rows)

    print(f"\nCells compared (present in both v0 and current): {len(merged)}")
    if mismatches:
        all_mismatches = pd.concat(mismatches, ignore_index=True)
        print(f"⚠️  {len(all_mismatches)} value mismatch(es) across {len(mismatches)} column(s):")
        print(all_mismatches.head(30).to_string(index=False))
        if len(all_mismatches) > 30:
            print(f"  ... ({len(all_mismatches) - 30} more mismatches not shown)")
        return all_mismatches
    else:
        print("✅  No value drift in overlapping cells.")
        return pd.DataFrame()


def main():
    v0 = pd.read_csv(V0_PATH)
    current = build_current_panel()

    print("=" * 70)
    print("1. DATE RANGE CHECK")
    print("=" * 70)
    check_range(v0, current)

    print("\n" + "=" * 70)
    print("2. MISSING CELLS CHECK")
    print("=" * 70)
    missing = check_missing_cells(v0, current)

    print("\n" + "=" * 70)
    print("3. VALUE DRIFT CHECK")
    print("=" * 70)
    mismatches = check_value_drift(v0, current)

    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    ok = missing.empty and mismatches.empty
    print("✅  Current rainfall+conflict sources match v0 baseline -- safe to proceed with 08_merge_panel.py."
          if ok else
          "⚠️  Differences found vs v0 baseline -- review above before trusting the master panel output.")

    missing.to_csv(str(OUT / "v0_diff_missing_cells.csv"), index=False)
    mismatches.to_csv(str(OUT / "v0_diff_value_mismatches.csv"), index=False)
    print("\n(Details written to v0_diff_missing_cells.csv and v0_diff_value_mismatches.csv)")


if __name__ == "__main__":
    main()
