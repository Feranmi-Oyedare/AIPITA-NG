from paths import RAW, OUT, IMG  # project folders (see paths.py)
import pandas as pd

rain = pd.read_csv(str(OUT / "out_rainfall_state_month.csv"))
conflict = pd.read_csv(str(OUT / "out_conflict_state_month.csv"))

master = pd.merge(
    conflict, rain, on=["state", "year_month"], how="outer", validate="one_to_one"
)
master = master.sort_values(["state", "year_month"]).reset_index(drop=True)

master.to_csv(str(OUT / "master_panel_v0.csv"), index=False)

print(f"Master panel: {len(master):,} rows, {master['state'].nunique()} states")
print(f"Date range: {master['year_month'].min()} to {master['year_month'].max()}")
print(f"\nColumns: {master.columns.tolist()}")
print(f"\nMissing values per column:")
print(master.isna().sum())
print(f"\nSample (Kaduna, recent months):")
print(master[(master.state == "Kaduna")].tail(6).to_string())
