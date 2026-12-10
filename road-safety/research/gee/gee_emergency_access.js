/****************************************************************************
 * Nigeria road-fatality project: ACCESS TO EMERGENCY CARE by STATE
 * Travel time to the nearest hospital or clinic (Malaria Atlas Project / Oxford,
 * Weiss et al. 2020, 2019 road network), weighted by where people live
 * (WorldPop 2020).
 *
 * Paste into a new script, click Run, then Tasks -> RUN.
 * Output (Google Drive, folder road_safety_gee): emergency_access_state.csv
 *   ADM1_NAME, ADM1_CODE,
 *   tt_motor_mean   population-weighted mean travel time by motor vehicle (minutes)
 *   tt_walk_mean    the same, walking only (minutes)
 *   pop_gt30 / pop_gt60 / pop_gt120   people more than 30 / 60 / 120 min (motorised) from care
 *   pop_total
 * If the accessibility asset has moved, swap in the commented replacement asset ID.
 ****************************************************************************/

var states = ee.FeatureCollection('FAO/GAUL/2015/level1')
  .filter(ee.Filter.eq('ADM0_NAME', 'Nigeria'))
  .select(['ADM1_NAME', 'ADM1_CODE']);

var acc = ee.Image('Oxford/MAP/accessibility_to_healthcare_2019');
// replacement if the above is removed:
// var acc = ee.Image('projects/malariaatlasproject/assets/accessibility/accessibility_to_healthcare/2019');
var motor = acc.select('accessibility');
var walk = acc.select('accessibility_walking_only');

// WorldPop 2020 population counts (100 m), the official GEE collection
var pop = ee.ImageCollection('WorldPop/GP/100m/pop')
  .filter(ee.Filter.eq('country', 'NGA'))
  .filter(ee.Filter.eq('year', 2020)).first().rename('pop');

var img = ee.Image.cat([
  pop.rename('pop_total'),
  motor.multiply(pop).rename('motor_x_pop'),
  walk.multiply(pop).rename('walk_x_pop'),
  pop.updateMask(motor.gt(30)).rename('pop_gt30'),
  pop.updateMask(motor.gt(60)).rename('pop_gt60'),
  pop.updateMask(motor.gt(120)).rename('pop_gt120')
]).unmask(0);

Map.addLayer(motor, {min: 0, max: 180, palette: ['1a9850', 'fee08b', 'd73027']}, 'minutes to care (motorised)');
Map.centerObject(states, 6);

var out = img.reduceRegions({collection: states, reducer: ee.Reducer.sum(), scale: 100, tileScale: 16})
  .map(function (f) {
    var p = ee.Number(f.get('pop_total'));
    return f.set({
      tt_motor_mean: ee.Number(f.get('motor_x_pop')).divide(p),
      tt_walk_mean: ee.Number(f.get('walk_x_pop')).divide(p)
    }).setGeometry(null);
  });

Export.table.toDrive({
  collection: out, description: 'emergency_access_state', folder: 'road_safety_gee', fileFormat: 'CSV',
  selectors: ['ADM1_NAME', 'ADM1_CODE', 'tt_motor_mean', 'tt_walk_mean', 'pop_gt30', 'pop_gt60',
              'pop_gt120', 'pop_total']
});
