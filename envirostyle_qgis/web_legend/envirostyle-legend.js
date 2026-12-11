/*
 * EnviroStyle web legend: a legend that follows the zoom of a web map.
 *
 * Exported by EnviroStyle Studio for QGIS together with legend-data.js. It
 * uses the same scale rules as the QGIS project and the SLD styles: a layer is
 * listed while  min_scale_denominator <= scale < max_scale_denominator.
 * No dependencies, no network access.
 *
 *   <link rel="stylesheet" href="legend/envirostyle-legend.css">
 *   <div id="legend"></div>
 *   <script src="legend/legend-data.js"></script>
 *   <script src="legend/envirostyle-legend.js"></script>
 *   <script>
 *     EnviroStyleLegend.leaflet(map, 'legend');      // Leaflet
 *     EnviroStyleLegend.openlayers(map, 'legend');   // OpenLayers
 *     EnviroStyleLegend.maplibre(map, 'legend');     // MapLibre GL JS
 *     EnviroStyleLegend.create('legend').update(25000);   // any other map: pass the scale
 *   </script>
 */
(function (root) {
  'use strict';

  // Scale of Web Mercator zoom 0 with 256 px tiles (OGC 0.28 mm pixel), as GeoServer computes it.
  var SCALE_AT_ZOOM_0 = 559082264.0287178;
  var PIXEL_METERS = 0.00028;

  function element(target) {
    return typeof target === 'string' ? document.getElementById(target) : target;
  }

  function inRange(rule, scale) {
    var max = rule.max_scale_denominator, min = rule.min_scale_denominator;
    return (max == null || scale < max) && (min == null || scale >= min);
  }

  function formatScale(value) {
    return '1:' + Math.round(value).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
  }

  function text(tag, className, value) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (value) node.textContent = value;
    return node;
  }

  function icon(item) {
    var img = document.createElement('img');
    img.className = 'esl-icon';
    img.src = item.icon;
    img.alt = '';
    return img;
  }

  /**
   * create(target, data, options) -> {update(scale), data}
   * options.hidden: 'hide' (default) removes what is not drawn at this scale,
   *                 'dim' keeps it greyed with the scale where it appears.
   * options.title:  false to leave out the legend title.
   */
  function create(target, data, options) {
    var container = element(target);
    var legend = data || root.ENVIROSTYLE_LEGEND;
    var opts = options || {};
    if (!container || !legend) {
      throw new Error('EnviroStyleLegend: missing container or legend data (load legend-data.js first)');
    }
    container.classList.add('esl');
    container.setAttribute('aria-live', 'polite');
    var labels = legend.labels || {};

    function update(scale) {
      container.textContent = '';
      if (opts.title !== false && legend.title) container.appendChild(text('div', 'esl-title', legend.title));
      var list = text('ul', 'esl-layers');
      var shown = 0;
      legend.layers.forEach(function (layer) {
        var visible = inRange(layer, scale);
        if (!visible && opts.hidden !== 'dim') return;
        var items = layer.items.filter(function (item) { return inRange(item, scale) || opts.hidden === 'dim'; });
        if (!items.length) return;
        var entry = text('li', 'esl-layer' + (visible ? '' : ' esl-off'));
        var single = items.length === 1 && !items[0].label;
        if (single) {
          var row = text('div', 'esl-item');
          row.appendChild(icon(items[0]));
          row.appendChild(text('span', 'esl-label', layer.title));
          entry.appendChild(row);
        } else {
          entry.appendChild(text('div', 'esl-layer-title', layer.title));
          var sub = text('ul', 'esl-items');
          items.forEach(function (item) {
            var li = text('li', 'esl-item' + (inRange(item, scale) ? '' : ' esl-off'));
            li.appendChild(icon(item));
            li.appendChild(text('span', 'esl-label', item.label));
            sub.appendChild(li);
          });
          entry.appendChild(sub);
        }
        if (!visible && layer.max_scale_denominator) {
          entry.appendChild(text('div', 'esl-hint', (labels.visible_from || 'Visible from') + ' ' +
                                 formatScale(layer.visible_down_to || layer.max_scale_denominator)));
        }
        list.appendChild(entry);
        if (visible) shown += 1;
      });
      container.appendChild(list);
      if (!shown) container.appendChild(text('div', 'esl-empty', labels.zoom_in || 'Zoom in to see the layers'));
      if (opts.showScale) container.appendChild(text('div', 'esl-scale', formatScale(scale)));
    }

    return { update: update, data: legend };
  }

  function leaflet(map, target, data, options) {
    var legend = create(target, data, options);
    function scale() {
      var crs = map.options.crs, zoom = map.getZoom();
      var mercator = !crs || crs.code === 'EPSG:3857' || crs.code === 'EPSG:900913';
      // Proj4Leaflet CRS: crs.scale(zoom) is pixels per projected unit (metres assumed)
      return mercator ? SCALE_AT_ZOOM_0 / Math.pow(2, zoom) : 1 / crs.scale(zoom) / PIXEL_METERS;
    }
    function refresh() { legend.update(scale()); }
    map.on('zoomend', refresh);
    refresh();
    return legend;
  }

  function openlayers(map, target, data, options) {
    var legend = create(target, data, options);
    function refresh() {
      var view = map.getView();
      var resolution = view.getResolution();
      if (resolution == null) return;
      var metersPerUnit = view.getProjection().getMetersPerUnit() || 1;
      legend.update(resolution * metersPerUnit / PIXEL_METERS);
    }
    map.on('moveend', refresh);
    refresh();
    return legend;
  }

  function maplibre(map, target, data, options) {
    var legend = create(target, data, options);
    // MapLibre zoom levels use 512 px tiles: one level less than Leaflet/OpenLayers
    function refresh() { legend.update(SCALE_AT_ZOOM_0 / Math.pow(2, map.getZoom() + 1)); }
    map.on('zoomend', refresh);
    refresh();
    return legend;
  }

  root.EnviroStyleLegend = {
    create: create, leaflet: leaflet, openlayers: openlayers, maplibre: maplibre,
    formatScale: formatScale, inRange: inRange
  };
})(typeof window !== 'undefined' ? window : this);
