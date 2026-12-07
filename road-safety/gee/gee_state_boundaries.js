/****************************************************************************
 * Nigeria road-fatality project: export the 37 STATE BOUNDARIES as GeoJSON
 * (the same FAO GAUL 2015 boundaries used for every other GEE covariate).
 * Paste into a new script, click Run, then in "Tasks" click RUN.
 * Output: Google Drive folder "road_safety_gee" -> nigeria_states_gaul.geojson
 * Used to place each HeiGIT road segment in its state.
 ****************************************************************************/
var states = ee.FeatureCollection('FAO/GAUL/2015/level1')
  .filter(ee.Filter.eq('ADM0_NAME', 'Nigeria'))
  .select(['ADM1_NAME', 'ADM1_CODE'])
  .map(function (f) { return f.simplify(100); });   // ~100 m tolerance keeps the file small
print('States (expect 37):', states.size());
Map.addLayer(states, {color: 'red'}, 'states');
Map.centerObject(states, 6);

Export.table.toDrive({collection: states, description: 'nigeria_states_gaul',
  folder: 'road_safety_gee', fileFormat: 'GeoJSON'});
