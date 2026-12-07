"""
Adds three feature groups to master_panel.csv, per the supply-concentration /
logistics-exposure idea:

  1. Production concentration (HHI) per staple crop, per year -- how
     concentrated national output is across states. Slow-moving/structural,
     so it's computed once per year and broadcast across that year's 12 months
     (same pattern as the FMARD annual->monthly broadcast already in the panel).

  2. Distance-to-nearest-breadbasket per state, per staple crop -- great-circle
     distance from each state's capital to the nearest top-producing state for
     that crop. "Breadbasket" = top-3 states by total production summed across
     all years currently in FMARD data.

  3. Interaction term: month-over-month PMS price % change x distance-to-
     -breadbasket. Captures the idea that fuel-price shocks should hit
     transport-dependent (far-from-supply) states harder than states that
     produce their own staples.

CROPS covers maize, rice, sorghum -- the three staples with the broadest state
coverage in FMARD right now (20 states each; cf. cotton/cowpea/groundnut/melon
/millet/soybean, which only have 6-15 reporting states and would give a much
noisier HHI). Easy to extend: add a crop name to CROPS below once its FMARD
coverage looks broad enough (check via fmard_all_years.csv).

NOTE: the merge (08_merge_panel.py, FMARD_YEARS) uses only the 2008-2009
figures from the 2009 survey. Concentration and breadbasket states are meant
to be structural and slow-moving, but this does mean the concentration index
is constant across the modelling window. Widen FMARD_YEARS to let it vary.

Input:  master_panel.csv
Output: master_panel_supply.csv (all original columns + new ones below)

New columns:
    hhi_<crop>                              (0-1, higher = more concentrated)
    breadbasket_states_<crop>               (comma-separated, same value in every row -- for reference)
    dist_km_<crop>                          (state's distance to nearest breadbasket state for that crop; 0 if the state IS a breadbasket state)
    dist_km_nearest_breadbasket_any_staple  (min across the three crops)
    pms_price_pct_change_mom                (state-level month-over-month PMS price % change)
    fuel_x_distance                         (pms_price_pct_change_mom * dist_km_nearest_breadbasket_any_staple)
"""
from paths import RAW, OUT, IMG  # project folders (see paths.py)
import math
import pandas as pd

IN_PATH = str(OUT / "master_panel.csv")
OUT_PATH = str(OUT / "master_panel_supply.csv")

CROPS = ["maize", "rice", "sorghum"]  # see NOTE above re: coverage-based choice
N_BREADBASKET_STATES = 3

# State capital coordinates, used as a centroid proxy for each state.
# (lat, lon) in decimal degrees.
STATE_COORDS = {
    "Abia": (5.5244, 7.4860), "Adamawa": (9.2035, 12.4954), "Akwa Ibom": (5.0377, 7.9128),
    "Anambra": (6.2120, 7.0691), "Bauchi": (10.3158, 9.8442), "Bayelsa": (4.9267, 6.2676),
    "Benue": (7.7322, 8.5391), "Borno": (11.8333, 13.1500), "Cross River": (4.9517, 8.3220),
    "Delta": (6.2000, 6.7333), "Ebonyi": (6.3249, 8.1137), "Edo": (6.3350, 5.6037),
    "Ekiti": (7.6211, 5.2214), "Enugu": (6.5244, 7.5086), "Federal Capital Territory": (9.0765, 7.3986),
    "Gombe": (10.2897, 11.1673), "Imo": (5.4840, 7.0351), "Jigawa": (11.7564, 9.3389),
    "Kaduna": (10.5222, 7.4383), "Kano": (12.0022, 8.5920), "Katsina": (12.9908, 7.6006),
    "Kebbi": (12.4539, 4.1975), "Kogi": (7.8023, 6.7333), "Kwara": (8.4966, 4.5426),
    "Lagos": (6.6018, 3.3515), "Nasarawa": (8.4939, 8.5170), "Niger": (9.6139, 6.5569),
    "Ogun": (7.1475, 3.3619), "Ondo": (7.2571, 5.2058), "Osun": (7.7719, 4.5561),
    "Oyo": (7.3775, 3.9470), "Plateau": (9.8965, 8.8583), "Rivers": (4.8156, 7.0498),
    "Sokoto": (13.0059, 5.2476), "Taraba": (8.8833, 11.3667), "Yobe": (11.7460, 11.9608),
    "Zamfara": (12.1704, 6.6641),
}


def haversine_km(coord_a, coord_b) -> float:
    lat1, lon1 = map(math.radians, coord_a)
    lat2, lon2 = map(math.radians, coord_b)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(a))  # 6371 km = Earth radius


def compute_hhi(annual: pd.DataFrame, crop: str) -> pd.DataFrame:
    """HHI per year, using shares of national production among reporting states."""
    col = f"fmard_{crop}_production_000mt"
    rows = []
    for year, grp in annual.dropna(subset=[col]).groupby("year"):
        total = grp[col].sum()
        if total <= 0:
            continue
        shares = grp[col] / total
        hhi = (shares ** 2).sum()
        rows.append({"year": year, f"hhi_{crop}": hhi})
    return pd.DataFrame(rows)


def top_producing_states(annual: pd.DataFrame, crop: str, n: int) -> list:
    col = f"fmard_{crop}_production_000mt"
    totals = annual.groupby("state")[col].sum().dropna().sort_values(ascending=False)
    return totals.head(n).index.tolist()


def distance_to_nearest(state: str, breadbasket_states: list) -> float:
    if state in breadbasket_states:
        return 0.0
    if state not in STATE_COORDS:
        return float("nan")
    return min(haversine_km(STATE_COORDS[state], STATE_COORDS[b]) for b in breadbasket_states)


def main():
    df = pd.read_csv(IN_PATH)
    df["year"] = df["year_month"].str[:4]

    # de-broadcast FMARD production back to one row per state-year for HHI/breadbasket calcs
    prod_cols = [f"fmard_{c}_production_000mt" for c in CROPS]
    annual = df.drop_duplicates(subset=["state", "year"])[["state", "year"] + prod_cols]

    breadbasket = {}
    for crop in CROPS:
        hhi_df = compute_hhi(annual, crop)
        df = df.merge(hhi_df, on="year", how="left")
        # hhi_<crop> is only non-null for years FMARD currently covers
        # (2008-2009 as of writing) -- left as NaN elsewhere rather than
        # filled forward/backward, since silently extrapolating a 2-year
        # snapshot across the full 1981-2026 panel would overstate confidence
        # in years we have no actual production data for. If you want a
        # filled version for modeling, do it explicitly downstream and note
        # it as an assumption, rather than baking it into this script.

        bb_states = top_producing_states(annual, crop, N_BREADBASKET_STATES)
        breadbasket[crop] = bb_states
        df[f"breadbasket_states_{crop}"] = ", ".join(bb_states)
        df[f"dist_km_{crop}"] = df["state"].apply(lambda s: distance_to_nearest(s, bb_states))

        print(f"{crop}: breadbasket = {bb_states}, "
              f"HHI range = {hhi_df[f'hhi_{crop}'].min():.3f}-{hhi_df[f'hhi_{crop}'].max():.3f} "
              f"across {len(hhi_df)} year(s)")

    dist_cols = [f"dist_km_{c}" for c in CROPS]
    df["dist_km_nearest_breadbasket_any_staple"] = df[dist_cols].min(axis=1)

    # month-over-month PMS price % change, per state
    df = df.sort_values(["state", "year_month"])
    df["pms_price_pct_change_mom"] = (
        df.groupby("state")["pms_price_ngn_per_litre"].pct_change() * 100
    )

    df["fuel_x_distance"] = (
        df["pms_price_pct_change_mom"] * df["dist_km_nearest_breadbasket_any_staple"]
    )

    df = df.drop(columns=["year"]).sort_values(["state", "year_month"]).reset_index(drop=True)
    df.to_csv(OUT_PATH, index=False)

    print(f"\nWrote {len(df):,} rows, {df.shape[1]} columns -> {OUT_PATH}")
    print(f"New columns: {[c for c in df.columns if c not in pd.read_csv(IN_PATH, nrows=0).columns]}")
    print("\nNon-null counts, new columns:")
    new_cols = [c for c in df.columns if any(c.startswith(p) for p in
                ["hhi_", "breadbasket_", "dist_km_", "pms_price_pct_change_mom", "fuel_x_distance"])]
    print(df[new_cols].notna().sum())


if __name__ == "__main__":
    main()
