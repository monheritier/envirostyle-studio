"""Reads the whole map for the atlas: what each layer is, how much of it there is, and where it stands (read-only).

One pass over the features of each layer (at most MAX_READ). When the EnviroStyle Assistant is on, our model says
what a layer talks about and the goal of the map; without it, the rules do.
"""
from __future__ import annotations

from collections import Counter

from qgis.core import (
    Qgis, QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsCsException, QgsDistanceArea,
    QgsFeatureRequest, QgsGeometry, QgsGraduatedSymbolRenderer, QgsProject, QgsRectangle, QgsVectorLayer, QgsWkbTypes,
)

from .envirostyle.atlas_plan import dense_window
from .legend_names_qgis import legend_name

MAX_READ = 20000
QUIET = .06        # Oklab: classes this close are one colour to the eye
_READ = {}         # what was read, until a layer changes
FAR = 6            # a layer this many times larger than the typical one does not decide the framing


def _frame_in(layer, extent, crs):
    """The frame in the layer's own coordinates; None where it cannot be brought there."""
    try:
        return QgsCoordinateTransform(crs, layer.crs(), QgsProject.instance()).transformBoundingBox(extent)
    except QgsCsException:
        return None


def is_ground(layer, extent, crs):
    """One polygon that covers the whole frame: a sheet under the map, not a theme."""
    if layer.geometryType() != QgsWkbTypes.GeometryType.PolygonGeometry or layer.featureCount() != 1 or not layer.crs().isValid():
        return False
    frame = _frame_in(layer, extent, crs)
    if frame is None or not layer.extent().contains(frame):
        return False
    sheet, box = next(layer.getFeatures(), None), layer.extent()        # a boundary covers the frame too, but it is no rectangle
    return sheet is not None and sheet.geometry().area() > .9 * box.width() * box.height()


def is_backdrop(layer, extent, crs):
    """Something to put the map on, with nothing to explain in a legend: a plain sheet or an online background."""
    if isinstance(layer, QgsVectorLayer):
        return is_ground(layer, extent, crs)
    return layer.type() == Qgis.LayerType.VectorTile or layer.providerType() == 'wms'


def themes_of(layers, extent, crs):
    """The layers an atlas can talk about: vectors with a shape, without the sheet under the map."""
    vectors = [lyr for lyr in layers if isinstance(lyr, QgsVectorLayer) and lyr.isSpatial()]
    return [lyr for lyr in vectors if not is_ground(lyr, extent, crs)] or vectors


def whole_extent(layers, view, crs):
    """The extent of the whole map; layers far larger than the others (a national layer under a city) do not count."""
    found = []
    for layer in themes_of(layers, view, crs):
        try:
            box = QgsCoordinateTransform(layer.crs(), crs, QgsProject.instance()).transformBoundingBox(layer.extent())
        except QgsCsException:
            continue
        if layer.featureCount() and box.isFinite() and (box.width() > 0 or box.height() > 0):
            found.append((box.width() * box.height(), box))
    if not found:
        return QgsRectangle(view)
    typical = sorted(area for area, _b in found)[len(found) // 2]
    near = [box for area, box in found if area <= FAR * typical or not typical]
    whole = QgsRectangle(near[0])
    for box in near[1:]:
        whole.combineExtentWith(box)
    side = max(whole.width(), whole.height())
    if min(whole.width(), whole.height()) < .2 * side:      # a line of points is not a map
        whole = QgsRectangle(whole.center().x() - max(whole.width(), .2 * side) / 2, whole.center().y() - max(whole.height(), .2 * side) / 2,
                             whole.center().x() + max(whole.width(), .2 * side) / 2, whole.center().y() + max(whole.height(), .2 * side) / 2)
    whole.scale(1.06)
    return whole


def _classes(renderer):
    """[(key, label, colour)] of the classes, and the function that finds the class of a value."""
    if isinstance(renderer, QgsCategorizedSymbolRenderer):
        rows = [(i, c.label() or str(c.value()), c.symbol().color().name().upper()) for i, c in enumerate(renderer.categories())
                if c.symbol() is not None]
        return rows, renderer.categoryIndexForValue
    if isinstance(renderer, QgsGraduatedSymbolRenderer):
        ranges = renderer.ranges()
        rows = [(i, r.label(), r.symbol().color().name().upper()) for i, r in enumerate(ranges)]

        def find(value):
            try:
                number = float(value)
            except (TypeError, ValueError):
                return -1
            return next((i for i, r in enumerate(ranges) if r.lowerValue() <= number <= r.upperValue()), -1)
        return rows, find
    return [], None


def _ruler(layer):
    """Square metres or metres of a geometry, on the ellipsoid.

    Up to a region, the shape is laid on an equal-area plane centred on the layer: the same result within one part
    in a thousand, and tens of times faster than walking every edge on the ellipsoid."""
    context, area = QgsProject.instance().transformContext(), layer.geometryType() == Qgis.GeometryType.Polygon
    degrees = QgsCoordinateReferenceSystem('EPSG:4326')
    try:
        box = QgsCoordinateTransform(layer.crs(), degrees, context).transformBoundingBox(layer.extent())
        near = max(box.width(), box.height()) < 6 and abs(box.center().y()) < 80
    except QgsCsException:
        near = False
    if near:
        plane = QgsCoordinateReferenceSystem.fromProj(
            f'+proj=laea +lat_0={box.center().y()} +lon_0={box.center().x()} +ellps=WGS84 +units=m +no_defs')
        to_plane = QgsCoordinateTransform(layer.crs(), plane, context)

        def flat(shape):
            shape = QgsGeometry(shape)
            shape.transform(to_plane)
            return shape.area() if area else shape.length()
        return flat
    ruler = QgsDistanceArea()
    ruler.setSourceCrs(layer.crs(), context)
    ruler.setEllipsoid('EPSG:7030')
    return ruler.measureArea if area else ruler.measureLength


def _measure(total, area):
    if area:
        return f'{total / 1e6:.2f} km²' if total >= 1e6 else f'{total / 1e4:.2f} ha'
    return f'{total / 1000:.1f} km'


def read_layer(layer, extent, crs):
    from .archimap_qgis import time_fields
    from .envirostyle.matching import distance as apart
    renderer = layer.renderer()
    rows, find = _classes(renderer)
    colors = sorted({color for _i, _l, color in rows})
    quiet = len(rows) > 6 and all(apart(a, b) < QUIET for i, a in enumerate(colors) for b in colors[i + 1:])
    count = layer.featureCount()
    fact = {'id': layer.id(), 'name': legend_name(layer), 'theme': 'other', 'classes': len(rows) or (
        len(renderer.legendSymbolItems()) if renderer is not None and renderer.type() == 'RuleRenderer' else 0),
        'geometry': {Qgis.GeometryType.Point: 'point', Qgis.GeometryType.Line: 'line'}.get(layer.geometryType(), 'polygon'),
        'quiet': quiet, 'dates': time_fields(layer), 'count': count, 'inside': 0, 'window': None, 'measure': '', 'top': []}
    column = layer.fields().lookupField(renderer.classAttribute()) if rows else -1
    request = QgsFeatureRequest().setLimit(MAX_READ).setSubsetOfAttributes([column] if column >= 0 else [])
    transform = QgsCoordinateTransform(layer.crs(), crs, QgsProject.instance())
    frame = _frame_in(layer, extent, crs)
    measure = _ruler(layer)
    area, lines = fact['geometry'] == 'polygon', fact['geometry'] == 'line'
    points, found, total, read = [], Counter(), 0.0, 0
    for feature in layer.getFeatures(request):
        read += 1
        if not feature.hasGeometry():
            continue
        shape = feature.geometry()
        box = shape.boundingBox()
        if frame is not None and box.intersects(frame):
            fact['inside'] += 1
            centre = transform.transform(box.center())
            points.append((centre.x(), centre.y()))
        if column >= 0:
            found[find(feature.attribute(column))] += 1
        if (area or lines) and layer.crs().isValid():
            total += measure(shape)
    if read < MAX_READ or read == count:             # everything was read: what follows holds for the whole layer
        fact['count'] = read
        if total:
            fact['measure'] = _measure(total, area)
        fact['top'] = sorted(((label, color, found[i], i) for i, label, color in rows if found[i]), key=lambda r: -r[2])
    elif fact['inside']:
        fact['inside'] = max(fact['inside'], round(count * fact['inside'] / read))
    fact['window'] = dense_window(points, (extent.xMinimum(), extent.yMinimum(), extent.xMaximum(), extent.yMaximum()))
    return fact


def signature(layer):
    """What the drawing and the facts of a layer depend on, except the values edited in its table."""
    renderer = layer.renderer() if isinstance(layer, QgsVectorLayer) else None
    return (layer.id(), layer.source(), legend_name(layer), layer.opacity(), layer.hasScaleBasedVisibility(),
            layer.featureCount() if renderer is not None else 0, layer.subsetString() if renderer is not None else '',
            renderer.dump() if renderer is not None else '')


def _read(layer, extent, crs, fresh):
    key = (*signature(layer), extent.toString(3), crs.authid())
    if fresh or key not in _READ:
        while len(_READ) > 200:
            _READ.pop(next(iter(_READ)))
        _READ[key] = read_layer(layer, extent, crs)
    return dict(_READ[key])


def read_map(layers, extent, crs, plan=None, assistant=None, fresh=False):
    """([facts], goal). plan: SmartWorkflow's reading of the map (its goal); assistant: our model, or None;
    fresh: read the tables again even when nothing seems changed (before saving)."""
    from .archimap_qgis import theme_of
    from .makeover_adapter import describe_layer
    facts = []
    for layer in themes_of(layers, extent, crs):
        theme = None
        if assistant is not None:
            _role, sure, said = assistant.predict_role(describe_layer(layer))
            theme = said if sure >= assistant.threshold('role') else None
        facts.append({**_read(layer, extent, crs, fresh), 'theme': theme or theme_of(layer)})
    return facts, (plan or {}).get('goal') or 'generic'
