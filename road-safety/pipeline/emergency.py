"""Emergency-care access by state (for the under-reporting / data-gap tests).

Inputs (anywhere under the data folder):
  nga_health_facilities*.gpkg     GRID3 NGA Health Facilities v2.0 (HDX)
  *roadsurface*.gpkg              HeiGIT main roads (crash sites are on roads)
  nigeria_states*.geojson         state boundaries (GEE, FAO GAUL)
  emergency_access_state*.csv     optional: MAP travel time to any clinic/hospital (gee_emergency_access.js)

Output: output/emergency_features_state.csv
  hospitals                    secondary + tertiary facilities in the state
  hosp_per100k                 hospitals per 100,000 people (2020 WorldPop if available, else none)
  road_hosp_dist_km            average distance from a point on a main road to the nearest hospital (length-weighted)
  road_share_gt10km / gt25km   share of main-road length more than 10 / 25 km from a hospital
  tt_motor_mean ...            from the MAP travel-time file, if present
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .common import std_state
from .roads import _find

UTM = "EPSG:32632"


def build(root: Path, out: Path, log):
    fac = _find(root, ["nga_health_facilities*.gpkg", "*health_facilities*.gpkg"])
    roads = _find(root, ["*roadsurface*.gpkg"])
    geo = _find(root, ["nigeria_states*.geojson"])
    if not (fac and roads and geo):
        log.warn("emergency step skipped: need the GRID3 health-facilities .gpkg, HeiGIT .gpkg and states .geojson")
        return None
    import geopandas as gpd

    f = gpd.read_file(fac)
    f["st"] = f.state.replace({"Fct": "FCT"}).map(std_state)
    hosp = f[f.facility_level.isin(["Secondary", "Tertiary"])].to_crs(UTM)
    log(f"Emergency access: {len(f):,} facilities, {len(hosp):,} hospitals (secondary/tertiary)")

    st = gpd.read_file(geo)
    st["state"] = st.ADM1_NAME.map(std_state)
    st = st[["state", "geometry"]].to_crs(UTM)
    r = gpd.read_file(roads).to_crs(UTM)
    pts = gpd.GeoDataFrame({"km": r.OSM_length / 1000}, geometry=r.geometry.interpolate(0.5, normalized=True), crs=UTM)
    pts = gpd.sjoin(pts, st, how="left", predicate="within").drop(columns="index_right")
    nn = gpd.sjoin_nearest(pts, hosp[["geometry"]], distance_col="d_m", how="left")
    pts["d_km"] = nn[~nn.index.duplicated()].d_m / 1000
    pts = pts.dropna(subset=["state"])

    def agg(x):
        return pd.Series({"road_hosp_dist_km": np.average(x.d_km, weights=x.km),
                          "road_share_gt10km": x.km[x.d_km > 10].sum() / x.km.sum(),
                          "road_share_gt25km": x.km[x.d_km > 25].sum() / x.km.sum()})
    feat = pts.groupby("state").apply(agg).join(hosp.groupby("st").size().rename("hospitals"))

    tt = _find(root, ["emergency_access_state*.csv"])
    if tt:
        a = pd.read_csv(tt)
        a["state"] = a.ADM1_NAME.map(std_state)
        a = a.set_index("state")
        feat = feat.join(pd.DataFrame({"tt_motor_mean": a.tt_motor_mean, "tt_walk_mean": a.tt_walk_mean,
                                       "pop_share_gt30min": a.pop_gt30 / a.pop_total,
                                       "pop_share_gt60min": a.pop_gt60 / a.pop_total,
                                       "pop_worldpop_2020": a.pop_total}))
        feat["hosp_per100k"] = feat.hospitals / feat.pop_worldpop_2020 * 1e5
        log("  + MAP travel time to care")
    feat.index.name = "state"
    feat.round(4).to_csv(out / "emergency_features_state.csv")
    log(f"  wrote emergency_features_state.csv ({len(feat)} states)")
    return feat
