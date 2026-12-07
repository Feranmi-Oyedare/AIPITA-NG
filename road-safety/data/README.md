# Raw data

Put all downloaded source files anywhere inside this folder (sub-folders and ZIP files are fine), then run
`python run_pipeline.py --data data` from the repository root. Files are recognised by their names and
contents, so folder names do not matter. Nothing in this folder is committed to the repository.

| Data | Source | File name must contain |
|---|---|---|
| Road traffic crashes by state, quarterly (Excel or PDF) | National Bureau of Statistics (NBS), *Road Transport Data*, compiled from FRSC returns — https://nigerianstat.gov.ng/elibrary | `road` and `transport` |
| Population | NBS *Demographic Bulletin* 2020 (PDF) and 2023 datasheet (Excel) | `demographic` |
| Petrol (PMS) prices by state, monthly | NBS *Premium Motor Spirit Price Watch* | `pms`, `fuel` or `petrol` |
| Conflict events | ACLED, event-level or weekly-by-state export — https://acleddata.com | `acled` |
| Rainfall, night-time lights, temperature, population grids | Google Earth Engine exports from `gee/gee_state_extraction.js` (CHIRPS, VIIRS, ERA5, WorldPop) | `chirps_state_month`, `viirs_state_month`, `era5_state_month`, `worldpop_state_year`, `worldpop_gp_state_year` |

For the optional road and emergency-access step (`run_roads.py`):

| Data | Source |
|---|---|
| `heigit_NG_planet_roadsurface_lines.gpkg` | HeiGIT *Planet Road Surface, Width and Passability*, Nigeria (HDX) |
| `nigeria_states_gaul.geojson` | `gee/gee_state_boundaries.js` (FAO GAUL 2015) |
| `nga_health_facilities*.gpkg` | GRID3 *Nigeria Health Facilities* v2.0 (HDX) |
| `grip4_roads_state.csv` (optional) | `gee/gee_road_network.js` (GRIP4) |
| `emergency_access_state.csv` (optional) | `gee/gee_emergency_access.js` (Malaria Atlas Project travel time) |
| `nigeria_roads.zip` (optional) | World Bank AICD federal roads (about 2009) |
