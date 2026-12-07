"""Road infrastructure features by state.

Inputs (found anywhere under the data folder, by name):
  *roadsurface*.gpkg            HeiGIT "Planet Road Surface, Width and Passability" (Nigeria)
  nigeria_states*.geojson       state boundaries exported from GEE (FAO GAUL 2015 level 1)
  nigeria_roads.zip / Nigeria_Roads.shp   World Bank AICD federal roads (~2009), optional
  grip4_roads_state*.csv        GRIP4 road length by state from GEE, optional

Outputs (in the output folder):
  road_features_state.csv          one row per state (static features)
  road_paved_share_state_quarter.csv  paved share of arterial roads, interpolated 2020 -> 2024
  road_segments_by_state.csv       HeiGIT segments split at state borders (audit trail)

Needs geopandas (pip install geopandas). Only this step needs it.
"""
from __future__ import annotations

import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from .common import std_state

HPI_NOTE = "1 = paved dual-width ... 6 = unpaved narrow (HeiGIT Humanitarian Passability score)"
MAJOR = {"motorway", "motorway_link", "trunk", "trunk_link"}


def _find(root: Path, patterns):
    for pat in patterns:
        hits = sorted(p for p in root.rglob(pat) if not p.name.startswith((".", "~$")))
        if hits:
            return hits[0]
    return None


def heigit_by_state(gpkg: Path, states_geojson: Path, log):
    import geopandas as gpd

    states = gpd.read_file(states_geojson)[["ADM1_NAME", "geometry"]]
    states["state"] = states.ADM1_NAME.map(std_state)
    roads = gpd.read_file(gpkg)
    log(f"  HeiGIT: {len(roads):,} segments, {roads.OSM_length.sum() / 1000:,.0f} km")

    # Fill a missing year's surface with the other year's (the model gives 'unknown' under cloud etc.)
    s20 = roads.DL_road_class_2020.where(roads.DL_road_class_2020 != "unknown")
    s24 = roads.DL_road_class_2024.where(roads.DL_road_class_2024 != "unknown")
    roads["surf20"] = s20.fillna(s24).fillna("unknown")
    roads["surf24"] = s24.fillna(s20).fillna("unknown")

    utm = "EPSG:32632"                                   # UTM 32N, central Nigeria; used only for length ratios
    roads = roads.reset_index(names="seg")
    roads["len_full"] = roads.to_crs(utm).length
    pieces = gpd.overlay(roads, states[["state", "geometry"]], how="intersection", keep_geom_type=True)
    pieces["frac"] = pieces.to_crs(utm).length / pieces.len_full.replace(0, np.nan)
    pieces["km"] = pieces.OSM_length / 1000 * pieces.frac.fillna(0).clip(0, 1)
    lost = roads.OSM_length.sum() / 1000 - pieces.km.sum()
    log(f"  assigned {pieces.km.sum():,.0f} km to states ({lost:,.0f} km outside the state polygons, e.g. coast/border)")

    area = states.to_crs("EPSG:6933").set_index("state").area / 1e6   # equal-area km2
    return pieces, area


def summarise(pieces: pd.DataFrame, area: pd.Series) -> pd.DataFrame:
    def f(d):
        km = d.km
        known20, known24 = km[d.surf20 != "unknown"].sum(), km[d.surf24 != "unknown"].sum()
        p20 = km[d.surf20 == "paved"].sum()
        p24 = km[d.surf24 == "paved"].sum()
        newly = km[(d.surf20 == "unpaved") & (d.surf24 == "paved")].sum()
        hpi = d.Passability_Numerical_Risk_Score
        ok = hpi.notna()
        return pd.Series({
            "road_art_km": km.sum(),
            "road_major_share": km[d.osm_tags_highway.isin(MAJOR)].sum() / km.sum(),
            "road_paved_share_2020": p20 / known20 if known20 else np.nan,
            "road_paved_share_2024": p24 / known24 if known24 else np.nan,
            "road_unpaved_km_2024": km[d.surf24 == "unpaved"].sum(),
            "road_newly_paved_km": newly,
            "road_hpi_mean": np.average(hpi[ok], weights=km[ok]) if km[ok].sum() else np.nan,
            "road_poor_passability_share": km[ok & (hpi >= 3)].sum() / km[ok].sum() if km[ok].sum() else np.nan,
            "road_wide_share": km[d.rw_class == 3].sum() / km[d.rw_class.notna()].sum(),
        })
    out = pieces.groupby("state").apply(f)
    out["area_km2"] = area
    out["road_art_density"] = out.road_art_km / out.area_km2 * 1000          # km per 1,000 km2
    out["road_paved_change_pp"] = 100 * (out.road_paved_share_2024 - out.road_paved_share_2020)
    return out


def world_bank(shp_or_zip: Path, tmp: Path, log) -> pd.DataFrame:
    import pyogrio
    shp = shp_or_zip
    if shp.suffix.lower() == ".zip":
        dest = tmp / "_wb_roads"
        dest.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(shp) as z:
            z.extractall(dest)
        shp = next(dest.rglob("*.shp"))
    w = pyogrio.read_dataframe(shp, on_invalid="ignore", read_geometry=False)
    w["state"] = w.REGION.replace({"Ondu": "Ondo", "Fct": "FCT"}).map(std_state)
    w = w[w.LENGTHKM > 0]

    def f(d):
        L = d.LENGTHKM
        return pd.Series({"wb_fed_km": L.sum(),
                          "wb_good_share": L[d.CONDITION == "Good"].sum() / L.sum(),
                          "wb_poor_share": L[d.CONDITION == "Poor"].sum() / L.sum(),
                          "wb_aadt": np.average(d.AADT, weights=L)})
    out = w.groupby("state").apply(f)
    log(f"  World Bank roads (~2009): {len(w)} federal links in {len(out)} states (treat as indicative)")
    return out


def grip4(csv: Path, log) -> pd.DataFrame:
    g = pd.read_csv(csv)
    g["state"] = g.ADM1_NAME.map(std_state)
    g = g.set_index("state")
    out = pd.DataFrame({"grip_km_total": g.km_total,
                        "grip_density": g.km_total / g.area_km2 * 1000,
                        "grip_main_share": (g.km_type1 + g.km_type2 + g.km_type3) / g.km_total})
    log(f"  GRIP4: {out.grip_km_total.sum():,.0f} km in {len(out)} states")
    return out


def paved_share_quarterly(feat: pd.DataFrame, first="2016Q1", last="2026Q4") -> pd.DataFrame:
    """Linear path from the 2020 to the 2024 paved share (images taken over each year: anchored at
    2020Q3 and 2024Q3), held flat before and after. NOTE: values between the anchors use the 2024
    image, so in a strict real-time test they are not available before 2024Q3."""
    q = pd.period_range(first, last, freq="Q")
    a, b = pd.Period("2020Q3", "Q").ordinal, pd.Period("2024Q3", "Q").ordinal
    w = np.clip((q.asi8 - a) / (b - a), 0, 1)
    rows = []
    for s, r in feat.iterrows():
        v = r.road_paved_share_2020 + w * (r.road_paved_share_2024 - r.road_paved_share_2020)
        rows.append(pd.DataFrame({"state": s, "period": q.astype(str), "road_paved_share_q": v}))
    return pd.concat(rows, ignore_index=True)


def build(root: Path, out: Path, log):
    gpkg = _find(root, ["*roadsurface*.gpkg", "*road*surface*.gpkg"])
    geo = _find(root, ["nigeria_states*.geojson", "*states*.geojson"])
    if not (gpkg and geo):
        log.warn("road step skipped: need the HeiGIT .gpkg and nigeria_states_gaul.geojson in the data folder")
        return None
    log(f"Road features from {gpkg.name} + {geo.name}")
    pieces, area = heigit_by_state(gpkg, geo, log)
    feat = summarise(pieces, area)
    wb = _find(root, ["Nigeria_Roads.shp", "nigeria_roads.zip"])
    if wb:
        feat = feat.join(world_bank(wb, out, log))
    gr = _find(root, ["grip4_roads_state*.csv"])
    if gr:
        feat = feat.join(grip4(gr, log))
    feat.index.name = "state"
    feat.round(4).to_csv(out / "road_features_state.csv")
    paved_share_quarterly(feat).round(4).to_csv(out / "road_paved_share_state_quarter.csv", index=False)
    cols = ["seg", "osm_id", "state", "osm_tags_highway", "surf20", "surf24", "rw_class",
            "Passability_Numerical_Risk_Score", "km"]
    pieces[cols].to_csv(out / "road_segments_by_state.csv", index=False)
    log(f"  wrote road_features_state.csv ({len(feat)} states, {feat.shape[1]} features)")
    return feat
