/****************************************************************************
 * Nigeria road-fatality project: satellite covariates by STATE x MONTH
 * Paste into the Google Earth Engine Code Editor (https://code.earthengine.google.com),
 * click Run, then open the "Tasks" tab and click RUN on each export.
 * Each export writes one CSV to your Google Drive folder "road_safety_gee".
 *
 * Outputs
 *   1. chirps_state_month.csv    rainfall total, rainy days, heavy-rain days, max daily rain
 *   2. viirs_state_month.csv     night-time lights (mean + sum radiance, cloud-free coverage)
 *   3. era5_state_month.csv      mean 2 m temperature (C), ERA5-Land precipitation (mm)
 *   4. worldpop_state_year.csv   WorldPop R2025A population 2015-2030 (100 m, constrained)
 *   5. worldpop_gp_state_year.csv WorldPop official GEE collection 2016-2020 (cross-check)
 *
 * Exports are independent: if one fails, the others still run.
 ****************************************************************************/

var START = '2016-01-01';   // one year before the crash panel, for lagged features
var END   = '2026-09-01';   // exclusive; months with no data yet are skipped automatically
var FOLDER = 'road_safety_gee';

// ---------- State boundaries: FAO GAUL 2015 level 1 (36 states + FCT) ----------
var states = ee.FeatureCollection('FAO/GAUL/2015/level1')
  .filter(ee.Filter.eq('ADM0_NAME', 'Nigeria'))
  .select(['ADM1_NAME', 'ADM1_CODE']);
print('Number of states (expect 37):', states.size());
print('State names:', states.aggregate_array('ADM1_NAME'));
Map.addLayer(states, {color: 'red'}, 'Nigeria states');
Map.centerObject(states, 6);
var nigeria = states.geometry();

var start = ee.Date(START);
var nMonths = ee.Date(END).difference(start, 'month').round();
var monthIdx = ee.List.sequence(0, nMonths.subtract(1));

function tag(fc, s, extra) {
  return fc.map(function (f) {
    return f.set(ee.Dictionary(extra || {})).set({
      year: s.get('year'), month: s.get('month')
    }).setGeometry(null);
  });
}

// ---------- 1. CHIRPS daily rainfall (v2.0, ~5.5 km) ----------
var chirps = ee.ImageCollection('UCSB-CHG/CHIRPS/DAILY').select('precipitation');
var chirpsFC = ee.FeatureCollection(monthIdx.map(function (i) {
  var s = start.advance(ee.Number(i), 'month');
  var e = s.advance(1, 'month');
  var col = chirps.filterDate(s, e);
  return ee.Algorithms.If(col.size().gt(0), (function () {
    var img = col.sum().rename('rain_mm')
      .addBands(col.map(function (im) { return im.gt(1); }).sum().rename('rain_days_gt1mm'))
      .addBands(col.map(function (im) { return im.gt(20); }).sum().rename('heavy_rain_days_gt20mm'))
      .addBands(col.max().rename('max_daily_rain_mm'));
    var fc = img.reduceRegions({collection: states, reducer: ee.Reducer.mean(),
                                scale: 5566, tileScale: 4});
    return tag(fc, s, {chirps_days_available: col.size()});
  })(), ee.FeatureCollection([]));
})).flatten();
Export.table.toDrive({collection: chirpsFC, description: 'chirps_state_month',
  folder: FOLDER, fileFormat: 'CSV',
  selectors: ['ADM1_NAME', 'ADM1_CODE', 'year', 'month', 'rain_mm', 'rain_days_gt1mm',
              'heavy_rain_days_gt20mm', 'max_daily_rain_mm', 'chirps_days_available']});

// ---------- 2. VIIRS monthly night-time lights (stray-light corrected, ~460 m) ----------
var viirs = ee.ImageCollection('NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG').select(['avg_rad', 'cf_cvg']);
var viirsFC = ee.FeatureCollection(monthIdx.map(function (i) {
  var s = start.advance(ee.Number(i), 'month');
  var col = viirs.filterDate(s, s.advance(1, 'month'));
  return ee.Algorithms.If(col.size().gt(0), (function () {
    var im = col.first();
    var rad = im.select('avg_rad').max(0).rename('ntl');       // clip small negative noise
    var img = rad.addBands(im.select('cf_cvg').rename('cloudfree_obs'));
    var red = ee.Reducer.mean().combine({reducer2: ee.Reducer.sum(), sharedInputs: true});
    var fc = img.reduceRegions({collection: states, reducer: red, scale: 463.83, tileScale: 4});
    return tag(fc, s);
  })(), ee.FeatureCollection([]));
})).flatten();
Export.table.toDrive({collection: viirsFC, description: 'viirs_state_month',
  folder: FOLDER, fileFormat: 'CSV',
  selectors: ['ADM1_NAME', 'ADM1_CODE', 'year', 'month', 'ntl_mean', 'ntl_sum',
              'cloudfree_obs_mean']});

// ---------- 3. ERA5-Land monthly (temperature, precipitation, ~11 km) ----------
var era5 = ee.ImageCollection('ECMWF/ERA5_LAND/MONTHLY_AGGR')
  .select(['temperature_2m', 'total_precipitation_sum']);
var era5FC = ee.FeatureCollection(monthIdx.map(function (i) {
  var s = start.advance(ee.Number(i), 'month');
  var col = era5.filterDate(s, s.advance(1, 'month'));
  return ee.Algorithms.If(col.size().gt(0), (function () {
    var im = col.first();
    var img = im.select('temperature_2m').subtract(273.15).rename('temp_mean_c')
      .addBands(im.select('total_precipitation_sum').multiply(1000).rename('era5_precip_mm'));
    var fc = img.reduceRegions({collection: states, reducer: ee.Reducer.mean(),
                                scale: 11132, tileScale: 4});
    return tag(fc, s);
  })(), ee.FeatureCollection([]));
})).flatten();
Export.table.toDrive({collection: era5FC, description: 'era5_state_month',
  folder: FOLDER, fileFormat: 'CSV',
  selectors: ['ADM1_NAME', 'ADM1_CODE', 'year', 'month', 'temp_mean_c', 'era5_precip_mm']});

// ---------- 4. WorldPop R2025A, 2015-2030 (community catalog, 100 m) ----------
var wp = ee.ImageCollection('projects/sat-io/open-datasets/WORLDPOP/pop')
  .filter(ee.Filter.eq('country', 'NGA'));
print('WorldPop R2025A Nigeria images (expect 16 = 2015-2030):', wp.size());
print('Example WorldPop image properties:', wp.first());
var wpFC = ee.FeatureCollection(ee.List.sequence(2015, 2030).map(function (y) {
  y = ee.Number(y);
  var col = wp.filter(ee.Filter.calendarRange(y, y, 'year'));
  return ee.Algorithms.If(col.size().gt(0), (function () {
    var img = col.select('population').mosaic().rename('pop');
    var fc = img.reduceRegions({collection: states, reducer: ee.Reducer.sum(),
                                scale: 100, tileScale: 16});
    return fc.map(function (f) { return f.set('year', y).setGeometry(null); });
  })(), ee.FeatureCollection([]));
})).flatten();
Export.table.toDrive({collection: wpFC, description: 'worldpop_state_year',
  folder: FOLDER, fileFormat: 'CSV', selectors: ['ADM1_NAME', 'ADM1_CODE', 'year', 'sum']});

// ---------- 5. WorldPop official GEE collection, 2016-2020 (cross-check) ----------
var wpgp = ee.ImageCollection('WorldPop/GP/100m/pop').filter(ee.Filter.eq('country', 'NGA'));
var wpgpFC = ee.FeatureCollection(ee.List.sequence(2016, 2020).map(function (y) {
  y = ee.Number(y);
  var img = wpgp.filter(ee.Filter.eq('year', y)).first().select('population');
  var fc = img.reduceRegions({collection: states, reducer: ee.Reducer.sum(),
                              scale: 100, tileScale: 16});
  return fc.map(function (f) { return f.set('year', y).setGeometry(null); });
})).flatten();
Export.table.toDrive({collection: wpgpFC, description: 'worldpop_gp_state_year',
  folder: FOLDER, fileFormat: 'CSV', selectors: ['ADM1_NAME', 'ADM1_CODE', 'year', 'sum']});
