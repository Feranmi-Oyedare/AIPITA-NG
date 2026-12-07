/****************************************************************************
 * Nigeria road-fatality project: ROAD NETWORK by STATE (GRIP4, Meijer et al. 2018)
 * Paste into the Google Earth Engine Code Editor, click Run, then in the "Tasks"
 * tab click RUN on the export. Output goes to Google Drive folder "road_safety_gee":
 *
 *   grip4_roads_state.csv
 *     ADM1_NAME, ADM1_CODE, area_km2,
 *     km_type1 .. km_type5   road length by GRIP road type
 *                            (1 highway, 2 primary, 3 secondary, 4 tertiary, 5 local)
 *     km_total, n_segments
 *
 * Each road segment is assigned to the state that contains its midpoint, so
 * segments crossing a border are counted once. Lengths are geodesic km.
 * The first print statements show the fields of each dataset, as a check.
 ****************************************************************************/

var FOLDER = 'road_safety_gee';

// Same state boundaries as gee_state_extraction.js (FAO GAUL 2015 level 1)
var states = ee.FeatureCollection('FAO/GAUL/2015/level1')
  .filter(ee.Filter.eq('ADM0_NAME', 'Nigeria'))
  .select(['ADM1_NAME', 'ADM1_CODE']);
var nigeria = states.geometry();

var grip = ee.FeatureCollection('projects/sat-io/open-datasets/GRIP4/Africa')
  .filterBounds(nigeria);
print('GRIP4 fields:', grip.first().propertyNames());
print('Example segment:', grip.first());

// One point per segment (its midpoint-ish centroid) carrying length and type
var pts = grip.map(function (f) {
  var g = f.geometry();
  return ee.Feature(g.centroid(100), {
    km: g.length(100).divide(1000),
    rtp: ee.Number(f.get('GP_RTP'))
  });
});

var types = [1, 2, 3, 4, 5];
var out = states.map(function (s) {
  var inside = pts.filterBounds(s.geometry());
  var props = {
    area_km2: s.geometry().area(100).divide(1e6),
    km_total: inside.aggregate_sum('km'),
    n_segments: inside.size()
  };
  types.forEach(function (t) {
    props['km_type' + t] = inside.filter(ee.Filter.eq('rtp', t)).aggregate_sum('km');
  });
  return s.set(props).setGeometry(null);
});

print('Preview (first 3 states):', out.limit(3));

Export.table.toDrive({
  collection: out, description: 'grip4_roads_state', folder: FOLDER, fileFormat: 'CSV',
  selectors: ['ADM1_NAME', 'ADM1_CODE', 'area_km2', 'km_type1', 'km_type2', 'km_type3',
              'km_type4', 'km_type5', 'km_total', 'n_segments']
});
