"""Real adjacency from QGIS layers, and adjacency-aware recolouring.

* category_adjacency(layer)  -> {(cat_a, cat_b): shared boundary length}
  for a polygon layer and its category field/expression;
* role_adjacency(layers_by_role) -> which map roles really touch/overlap;
* adjacency_recolor(layer)   -> clone with categorised colours re-assigned so
  that neighbouring categories stay distinguishable (also with CVD).

Read-only on the data. Categories, values, labels and order are preserved:
only symbol colours change, and only on a clone until the user applies.
"""
from __future__ import annotations

from .qt_compat import INT, STRING
from qgis.PyQt.QtGui import QColor
from qgis.core import (Qgis, QgsCategorizedSymbolRenderer, QgsExpression, QgsExpressionContext,
                       QgsExpressionContextUtils, QgsFeatureRequest, QgsGeometry,
                       QgsSpatialIndex, QgsVectorLayer, QgsCoordinateTransform, QgsProject)

from .envirostyle.adjacency import assign_colors, audit_pairs, expand_candidates, summary

MAX_FEATURES = 30000
CALM_COLOURS, CALM_LIGHTNESS = 12, (.7, .62, .55, .45)


def _shared_length(g1, g2):
    inter = g1.intersection(g2)
    if inter is None or inter.isEmpty():
        return 0.0
    kind = inter.type()
    if kind == Qgis.GeometryType.Line:
        return inter.length()
    if kind == Qgis.GeometryType.Polygon:   # overlap: use its perimeter
        return inter.constGet().perimeter()
    return 0.0                                 # corner touch: not a real border


def _category_getter(layer, field=None):
    renderer = layer.renderer()
    attr = field or (renderer.classAttribute() if isinstance(renderer, QgsCategorizedSymbolRenderer) else None)
    if not attr:
        raise ValueError('Serve un campo di categoria o un renderer categorizzato.')
    idx = layer.fields().lookupField(attr)
    if idx >= 0:
        return (lambda f: f.attribute(idx)), [attr]
    expr = QgsExpression(attr)
    if expr.hasParserError():
        raise ValueError(f'Espressione non valida: {expr.parserErrorString()}')
    ctx = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    expr.prepare(ctx)

    def get(feature):
        ctx.setFeature(feature)
        return expr.evaluate(ctx)
    return get, list(expr.referencedColumns())


def _key(value):
    return '' if value is None else str(value)


def category_adjacency(layer, field=None, *, max_features=MAX_FEATURES, feedback=None):
    """Shared-border length between categories of one polygon layer."""
    if not isinstance(layer, QgsVectorLayer) or layer.geometryType() != Qgis.GeometryType.Polygon:
        raise ValueError('L’analisi delle adiacenze richiede un layer poligonale.')
    if layer.featureCount() > max_features:
        raise ValueError(f'Layer con più di {max_features} elementi: filtrare o ritagliare prima.')
    get, _ = _category_getter(layer, field)
    geoms, cats = {}, {}
    index = QgsSpatialIndex()
    for f in layer.getFeatures(QgsFeatureRequest()):
        g = f.geometry()
        if g is None or g.isEmpty():
            continue
        if not g.isGeosValid():
            g = g.makeValid()
        geoms[f.id()] = g
        cats[f.id()] = _key(get(f))
        index.addFeature(f.id(), g.boundingBox())
    edges = {}
    total = len(geoms)
    for n, (fid, g) in enumerate(geoms.items()):
        if feedback is not None and feedback(n, total):
            break
        engine = QgsGeometry.createGeometryEngine(g.constGet())
        engine.prepareGeometry()
        for other in index.intersects(g.boundingBox()):
            if other <= fid or cats[other] == cats[fid]:
                continue
            og = geoms[other]
            if not engine.intersects(og.constGet()):
                continue
            w = _shared_length(g, og)
            if w <= 0:
                continue
            key = tuple(sorted((cats[fid], cats[other])))
            edges[key] = edges.get(key, 0.0) + w
    return edges


def _to(layer, target_crs):
    if layer.crs() == target_crs:
        return None
    return QgsCoordinateTransform(layer.crs(), target_crs, QgsProject.instance())


def role_adjacency(layers_by_role, *, sample=4000):
    """Which roles touch or overlap on the map (cross-layer, sampled).

    ``layers_by_role``: {role: [QgsVectorLayer, ...]}. Returns
    [(role_a, role_b, weight)] with weight = number of touching samples.
    """
    roles = [r for r, ls in layers_by_role.items() if ls]
    if len(roles) < 2:
        return []
    crs = next(lyr.crs() for r in roles for lyr in layers_by_role[r])
    indexed = {}
    for role in roles:
        geoms, index = {}, QgsSpatialIndex()
        n = 0
        for layer in layers_by_role[role]:
            if not isinstance(layer, QgsVectorLayer) or layer.geometryType() not in (
                    Qgis.GeometryType.Polygon, Qgis.GeometryType.Line):
                continue
            tr = _to(layer, crs)
            for f in layer.getFeatures(QgsFeatureRequest().setLimit(sample)):
                g = QgsGeometry(f.geometry())
                if g.isEmpty():
                    continue
                if tr:
                    g.transform(tr)
                geoms[n] = g
                index.addFeature(n, g.boundingBox())
                n += 1
        indexed[role] = (geoms, index)
    out = []
    for i, a in enumerate(roles):
        for b in roles[i + 1:]:
            ga, _ = indexed[a]
            gb, ib = indexed[b]
            hits = 0
            for g in ga.values():
                for other in ib.intersects(g.boundingBox()):
                    if g.intersects(gb[other]):
                        hits += 1
                        break
            if hits:
                out.append((a, b, float(hits)))
    return out


def renderer_colors(layer):
    renderer = layer.renderer()
    if not isinstance(renderer, QgsCategorizedSymbolRenderer):
        raise ValueError('Il layer non usa un renderer categorizzato.')
    return {_key(c.value()): c.symbol().color().name().upper()
            for c in renderer.categories() if c.symbol() is not None}


def audit_layer(layer, field=None):
    edges = category_adjacency(layer, field)
    rows = audit_pairs(renderer_colors(layer), edges)
    return {'edges': edges, 'audit': rows, 'summary': summary(rows)}


def adjacency_recolor(layer, palette_colors, *, keep=None, background=None, edges=None, roles=None, calm=False):
    """Return (clone, result) with categories recoloured by adjacency.

    ``calm``: a few light tones, repeated where areas do not touch, instead of one colour per category. With
    dozens of categories no reader matches colours to a legend: the labels say which area is which.

    ``keep``: category values whose current colour must stay (e.g. water).
    Labels, values and order of categories are unchanged (checked).
    """
    renderer = layer.renderer()
    if not isinstance(renderer, QgsCategorizedSymbolRenderer):
        raise ValueError('Serve un renderer categorizzato (Simbologia > Categorizzato).')
    edges = edges if edges is not None else category_adjacency(layer)
    current = renderer_colors(layer)
    cats = list(current)
    keep = {_key(k) for k in (keep or ())}
    fixed = {c: current[c] for c in cats if c in keep}
    avoid = ()
    if roles:
        from .envirostyle.adjacency import semantic_fixed
        for cat, hx in semantic_fixed(cats, roles).items():
            fixed.setdefault(cat, hx)
        # other classes must not look like water
        avoid = [roles['water']] if 'water' in roles else ()
        palette_colors = [c for c in palette_colors if c.upper() != str(roles.get('water', '')).upper()]
    # basemap-friendly: prefer light/medium tones, relax only if too few
    pool = expand_candidates(palette_colors, minimum=len(cats), background=background,
                             min_lightness=0.62, avoid=avoid)
    if calm:
        for light in CALM_LIGHTNESS:      # darker tones only when the light ones cannot keep neighbours apart
            pool = expand_candidates(palette_colors, minimum=CALM_COLOURS, background=background, min_lightness=light, avoid=avoid)
            if pool and not assign_colors(cats, edges, pool, fixed=fixed)['summary']['critical']:
                break
    elif len(pool) < len(cats):
        pool = expand_candidates(palette_colors, minimum=len(cats), background=background,
                                 min_lightness=0.45, avoid=avoid)
    if roles and 'water' in roles and not any(v == roles['water'] for v in fixed.values()):
        from .envirostyle.adjacency import drop_water_like
        pool = drop_water_like(pool, roles['water'], keep_min=len(cats))
    result = assign_colors(cats, edges, pool, fixed=fixed)
    clone = layer.clone()
    new = clone.renderer().clone()
    before = [(c.value(), c.label(), c.renderState()) for c in new.categories()]
    for i, cat in enumerate(new.categories()):
        symbol = cat.symbol().clone()
        symbol.setColor(QColor(result['colors'][_key(cat.value())]))
        new.updateCategorySymbol(i, symbol)
    after = [(c.value(), c.label(), c.renderState()) for c in new.categories()]
    if before != after:
        raise RuntimeError('Categorie alterate: operazione annullata.')
    clone.setRenderer(new)
    before_rows = audit_pairs(current, edges)
    result['before'] = summary(before_rows)
    return clone, result


def reassign_in_place(clone, roles, *, max_features=15000, swatches=None):
    """Map Makeover helper: keep the proposed colours as the pool, but give
    neighbouring categories the most distinguishable ones. Returns summary
    dict or None when not applicable (non-polygon, too large, no edges)."""
    renderer = clone.renderer()
    if not isinstance(renderer, QgsCategorizedSymbolRenderer) or \
            clone.geometryType() != Qgis.GeometryType.Polygon or clone.featureCount() > max_features:
        return None
    edges = category_adjacency(clone, max_features=max_features)
    if not edges:
        return None
    current = renderer_colors(clone)
    from .envirostyle.adjacency import semantic_fixed
    fixed = semantic_fixed(list(current), roles)
    # colours come from the chosen palette, not from a generic hue ramp
    seeds = list(swatches or []) + [v for k, v in roles.items() if k not in ('background', 'water')]
    pool = expand_candidates(seeds or list(current.values()), minimum=len(current),
                             background=roles.get('background'), min_lightness=0.55,
                             avoid=[roles['water']] if 'water' in roles and
                             not any(v == roles['water'] for v in fixed.values()) else ())
    if 'water' in roles and not any(v == roles['water'] for v in fixed.values()):
        from .envirostyle.adjacency import drop_water_like
        pool = drop_water_like(pool, roles['water'], keep_min=min(len(current), 2))
    if len(pool) < 2:
        return None
    result = assign_colors(list(current), edges, pool, fixed=fixed)
    before = summary(audit_pairs(current, edges))
    if not swatches and (result['summary']['worst_distance'] or 0) <= (before['worst_distance'] or 0):
        return {'changed': False, 'before': before, 'after': before}
    new = renderer.clone()
    for i, cat in enumerate(new.categories()):
        symbol = cat.symbol().clone()
        symbol.setColor(QColor(result['colors'][_key(cat.value())]))
        new.updateCategorySymbol(i, symbol)
    clone.setRenderer(new)
    return {'changed': True, 'before': before, 'after': result['summary']}


def feature_adjacency(features, *, include_corners=False, feedback=None):
    """Neighbour pairs between individual polygons.

    ``features``: iterable of (key, QgsGeometry). Polygons that share a
    border (or overlap) are neighbours; corner-only contacts count only with
    ``include_corners``. Returns (keys, [(a, b), ...]).
    """
    geoms, keys = {}, []
    index = QgsSpatialIndex()
    for n, (key, g) in enumerate(features):
        if g is None or g.isEmpty():
            continue
        if not g.isGeosValid():
            g = g.makeValid()
        geoms[n] = (key, g)
        keys.append(key)
        index.addFeature(n, g.boundingBox())
    edges = []
    total = len(geoms)
    for i, (n, (key, g)) in enumerate(geoms.items()):
        if feedback is not None and feedback(i, total):
            break
        engine = QgsGeometry.createGeometryEngine(g.constGet())
        engine.prepareGeometry()
        for other in index.intersects(g.boundingBox()):
            if other <= n:
                continue
            okey, og = geoms[other]
            if not engine.intersects(og.constGet()):
                continue
            inter = g.intersection(og)
            if inter is None or inter.isEmpty():
                continue
            kind = inter.type()
            if kind in (Qgis.GeometryType.Line, Qgis.GeometryType.Polygon) or include_corners:
                edges.append((key, okey))
    return keys, edges


def _field_values(layer_or_source, max_fields=15, limit=13, scan=3000):
    """Distinct values of short text fields (to spot R1-R4, alto/medio/basso)."""
    fields = [f for f in layer_or_source.fields() if f.type() == STRING][:max_fields]
    out = {}
    if not fields:
        return out
    if hasattr(layer_or_source, 'uniqueValues') and isinstance(layer_or_source, QgsVectorLayer):
        for f in fields:
            vals = layer_or_source.uniqueValues(layer_or_source.fields().lookupField(f.name()), limit)
            if 0 < len(vals) < limit:
                out[f.name()] = sorted(str(v) for v in vals)
        return out
    seen = {f.name(): set() for f in fields}
    req = QgsFeatureRequest().setFlags(QgsFeatureRequest.Flag.NoGeometry).setLimit(scan)
    for feat in layer_or_source.getFeatures(req):
        for f in fields:
            if len(seen[f.name()]) < limit:
                seen[f.name()].add(str(feat[f.name()]))
    return {k: sorted(v) for k, v in seen.items() if 0 < len(v) < limit}


def source_descriptor(source, name=None):
    """Descriptor when only a feature source is available (style unknown)."""
    return {'name': name or source.sourceName(), 'geometry': 'polygon', 'renderer': 'unknown',
            'fields': [f.name() for f in source.fields()], 'field_values': _field_values(source),
            'style_known': False}


def layer_descriptor(layer, max_values=60):
    """Facts used by envirostyle.data_nature.classify (read-only)."""
    from qgis.core import (QgsGraduatedSymbolRenderer, QgsRasterLayer, QgsRuleBasedRenderer,
                           QgsSingleSymbolRenderer)
    if isinstance(layer, QgsRasterLayer):
        from .raster_adapter import raster_kind
        try:
            kind = raster_kind(layer)
        except Exception:
            kind = 'raster'
        return {'name': layer.name(), 'geometry': 'raster', 'renderer': kind or 'raster'}
    renderer = layer.renderer()
    kind = ('categorized' if isinstance(renderer, QgsCategorizedSymbolRenderer) else
            'graduated' if isinstance(renderer, QgsGraduatedSymbolRenderer) else
            'rule_based' if isinstance(renderer, QgsRuleBasedRenderer) else
            'single' if isinstance(renderer, QgsSingleSymbolRenderer) else 'other')
    geom = {Qgis.GeometryType.Polygon: 'polygon', Qgis.GeometryType.Line: 'line',
            Qgis.GeometryType.Point: 'point'}.get(layer.geometryType(), 'other')
    d = {'name': layer.name(), 'geometry': geom, 'renderer': kind,
         'fields': [f.name() for f in layer.fields()], 'field_values': _field_values(layer)}
    if kind == 'categorized':
        d['class_field'] = renderer.classAttribute()
        cats = renderer.categories()
        d['values'] = [c.value() for c in cats][:max_values]
        idx = layer.fields().lookupField(renderer.classAttribute())
        if idx >= 0:
            fld = layer.fields().at(idx)
            d['class_field_type'] = 'number' if fld.isNumeric() else 'string'
            if fld.name().lower() in ('fid', 'id', 'objectid', 'gid', 'ogc_fid'):
                d['class_field_type'] = 'id'
    elif kind == 'graduated':
        d['class_field'] = renderer.classAttribute()
    return d


def layer_nature(layer, *, use_llm=False, descriptor=None):
    """Rules first; optional local LLM can only add caution."""
    from .envirostyle.data_nature import classify, classify_with_local_llm, merge_with_llm
    desc = descriptor or layer_descriptor(layer)
    verdict = classify(desc)
    if use_llm and verdict['nature'] != 'quantitative':
        try:
            from .qgis_http import post_json
            verdict = merge_with_llm(verdict, classify_with_local_llm(desc, post=post_json))
        except Exception as exc:   # Ollama not running: rules stand
            verdict = dict(verdict)
            verdict['reasons'] = list(verdict['reasons']) + [f'AI locale non disponibile ({str(exc)[:60]}).']
    return verdict


def _free_field(fields, base):
    name, n = base, 2
    while fields.lookupField(name) >= 0 or fields.lookupField(name + '_hex') >= 0:
        name, n = f'{base}{n}', n + 1
    return name


def color_areas(layer, palette, *, k=5, intensity='tenue', include_corners=False, name=None):
    """Coloured COPY of a polygon layer (source data untouched).

    Returns (memory_layer, report, pool, field). The copy carries the colour
    index and HEX fields and a categorised style using the palette colours.
    """
    from qgis.core import (QgsFeature, QgsField, QgsFields, QgsFillSymbol, QgsMemoryProviderUtils,
                           QgsRendererCategory)
    from .envirostyle.graph_coloring import color_graph, pool_from_palette
    if not isinstance(layer, QgsVectorLayer) or layer.geometryType() != Qgis.GeometryType.Polygon:
        raise ValueError('Serve un layer poligonale.')
    feats = [QgsFeature(f) for f in layer.getFeatures()]
    keys, edges = feature_adjacency(((f.id(), f.geometry()) for f in feats), include_corners=include_corners)
    pool = pool_from_palette(palette, k, intensity=intensity)
    result = color_graph(keys, edges, pool)
    field = _free_field(layer.fields(), 'es_color')
    fields = QgsFields(layer.fields())
    fields.append(QgsField(field, INT))
    fields.append(QgsField(field + '_hex', STRING, len=7))
    out = QgsMemoryProviderUtils.createMemoryLayer(name or f'{layer.name()} · aree confinanti',
                                                   fields, layer.wkbType(), layer.crs())
    rows = []
    for f in feats:
        g = QgsFeature(fields)
        g.setGeometry(f.geometry())
        idx = result['assignment'].get(f.id())
        g.setAttributes(list(f.attributes()) + [idx, pool[idx] if idx is not None else None])
        rows.append(g)
    out.dataProvider().addFeatures(rows)
    out.updateExtents()
    outline = (palette.get('outlines') or {}).get('built') or '#FFFFFF'
    cats = [QgsRendererCategory(i, QgsFillSymbol.createSimple({'color': hx, 'outline_color': outline,
                                                               'outline_width': '0.2'}), f'{i + 1}')
            for i, hx in enumerate(pool)]
    out.setRenderer(QgsCategorizedSymbolRenderer(field, cats))
    return out, result['report'], pool, field


def save_beside_project(layer, folder_name='envirostyle'):
    """Persist a memory layer as GeoPackage next to the saved project.

    Returns the new (file-backed) layer, or None when the project is not
    saved yet (the caller keeps the temporary layer and tells the user)."""
    import os
    from qgis.core import QgsVectorFileWriter, QgsCoordinateTransformContext
    home = QgsProject.instance().homePath()
    if not home:
        return None
    folder = os.path.join(home, folder_name)
    os.makedirs(folder, exist_ok=True)
    base = ''.join(c if c.isalnum() or c in '-_' else '_' for c in layer.name())[:60] or 'aree'
    path = os.path.join(folder, base + '.gpkg')
    n = 2
    while os.path.exists(path):
        path = os.path.join(folder, f'{base}_{n}.gpkg')
        n += 1
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName = 'GPKG'
    err = QgsVectorFileWriter.writeAsVectorFormatV3(layer, path, QgsCoordinateTransformContext(), opts)
    if err[0] != QgsVectorFileWriter.WriterError.NoError:
        raise RuntimeError(f'GeoPackage non scritto: {err[1]}')
    saved = QgsVectorLayer(path, layer.name(), 'ogr')
    saved.setRenderer(layer.renderer().clone())
    return saved


def data_fingerprint(layer):
    """Content hash of a vector layer: geometries, attributes, filter, CRS.

    Unlike id/count/extent it changes when a vertex moves or an attribute is
    edited (also uncommitted edits in an edit session)."""
    import zlib
    crc = zlib.crc32(f'{layer.id()}|{layer.subsetString()}|{layer.crs().authid()}|'
                     f'{layer.fields().names()}'.encode('utf-8'))
    for f in layer.getFeatures():
        crc = zlib.crc32(str(f.id()).encode(), crc)
        g = f.geometry()
        if g is not None and not g.isNull():
            crc = zlib.crc32(bytes(g.asWkb()), crc)
        crc = zlib.crc32(repr(f.attributes()).encode('utf-8'), crc)
    return crc
