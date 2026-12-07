# Data

Nothing in this folder is committed. The data are available from the author on reasonable request. To rerun the notebook, place the files below in `data/raw/`:

| File | Source | Columns used |
|---|---|---|
| `Nigeria_VIIRS_Monthly.csv` | Google Earth Engine, `NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG`, `avg_rad` over Nigeria's boundary (500 m) | `date, year, month, mean_rad, median_rad, std_rad, max_rad, min_rad` |
| `Nigeria_Flaring_Monthly.csv` | Google Earth Engine, flare pixels in the Niger Delta states | `date, year, month, flare_mean_rad, flare_sum_rad, flare_pixel_count, flare_max_rad` |
| `Nigeria_Monthly_Energy_Generation_NISO.xlsx` | TCN NIGGRID dashboard, average monthly generation (transcribed) | `Year, Month` (Jan, Feb, …), `Avg_Gen_MW` |
| `Nigeria_LGA_Nightlights.csv` | Google Earth Engine, `avg_rad` zonal statistics per LGA (FAO GAUL level 2) | `date, year, month, lga_name, state_name, avg_rad_mean, avg_rad_median, avg_rad_stdDev` |
| `gadm41_NGA_shp/gadm41_NGA_1.shp`, `gadm41_NGA_2.shp` | [GADM 4.1](https://gadm.org/download_country.html), Nigeria levels 1 and 2 | `NAME_1`, `NAME_2` |

The notebook merges the three national series on `year` and `month`, and keeps the months present in all three.
