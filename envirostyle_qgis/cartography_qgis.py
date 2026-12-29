"""Cartographic finishing applied on top of a palette: thin building outlines
and styles that change with the map scale.

Everything EnviroStyle adds is tagged (``/* envirostyle */`` in the
data-defined expressions), so it can be recognised, replaced on a new
preview and never mistaken for a user's own data-defined styling.
"""

import re

from qgis.PyQt.QtGui import QColor
from qgis.core import (Qgis, QgsCategorizedSymbolRenderer, QgsGraduatedSymbolRenderer,
                       QgsProperty, QgsRuleBasedRenderer,
                       QgsSingleSymbolRenderer, QgsSymbolLayer, QgsVectorLayer)

from .envirostyle.matching import _make_oklch, to_oklch

TAG = '/* envirostyle */'
BUILDING_OUTLINE_MM = 0.1
# Scale denominators (1:N)
FOOTPRINT_MIN_SCALE = 75000      # building footprints are hidden when zoomed out beyond 1:75,000
OUTLINE_MAX_SCALE = 20000        # thin outlines are drawn only from 1:20,000 inwards
SCALE_NEAR, SCALE_FAR = 2500, 100000
FOOTPRINT_RE = re.compile(r'edific|fabbricat|building|footprint|impront|costruz|bldg|gebaeude|gebäude|batiment|bâtiment',
                          re.IGNORECASE)


def _prop(name):
    """Symbol-layer property enum across QGIS 3 (flat) and QGIS 4 (scoped)."""
    scoped = getattr(QgsSymbolLayer, 'Property', None)
    if scoped is not None and hasattr(scoped, name):
        return getattr(scoped, name)
    return getattr(QgsSymbolLayer, 'Property' + name)


def _all_props(sl):
    coll = sl.dataDefinedProperties()
    return [(k, coll.property(k)) for k in coll.propertyKeys()]


def is_own_expression(prop):
    return prop is not None and prop.isActive() and TAG in (prop.expressionString() or '')


def own_dd_only(symbol):
    """True when every active data-defined property of the symbol was added by EnviroStyle."""
    if symbol is None:
        return True
    for i in range(symbol.symbolLayerCount()):
        for _, prop in _all_props(symbol.symbolLayer(i)):
            if prop.isActive() and not is_own_expression(prop):
                return False
    for prop in _symbol_level_props(symbol):
        if prop.isActive() and not is_own_expression(prop):
            return False
    return True


def _symbol_level_props(symbol):
    try:
        coll = symbol.dataDefinedProperties()
        return [coll.property(k) for k in coll.propertyKeys()]
    except AttributeError:
        return []


def strip_own(symbol):
    """Remove what EnviroStyle added earlier (tagged properties, tagged outline layers)."""
    symbol = symbol.clone()
    for i in reversed(range(symbol.symbolLayerCount())):
        sl = symbol.symbolLayer(i)
        tagged = [k for k, p in _all_props(sl) if is_own_expression(p)]
        if sl.layerType() == 'SimpleLine' and symbol.symbolLayerCount() > 1 and \
                any(k == _prop('StrokeWidth') for k in tagged) and symbol.type() == Qgis.SymbolType.Fill:
            symbol.deleteSymbolLayer(i)
            continue
        for k in tagged:
            sl.setDataDefinedProperty(k, QgsProperty())
    return symbol


def is_footprint(layer):
    """Building footprints (not land-use zones): recognised from name or fields."""
    if not isinstance(layer, QgsVectorLayer) or layer.geometryType() != Qgis.GeometryType.Polygon:
        return False
    text = ' '.join([layer.name()] + [f.name() for f in layer.fields()])
    return bool(FOOTPRINT_RE.search(text))


def outline_colour(fill_hex, background):
    """A thin outline a step darker than the fill (lighter on night themes)."""
    l, c, h = to_oklch(fill_hex)
    dark = to_oklch(background)[0] < .5
    target = min(.97, l + .16) if dark else max(.05, l - .16)
    return _make_oklch(target, min(c * 1.2, .12), h)


def _thin_outline(symbol, background, scale_aware):
    from qgis.core import QgsSimpleLineSymbolLayer
    symbol = strip_own(symbol)       # always a new symbol: the renderer will own it
    if symbol.type() != Qgis.SymbolType.Fill:
        return symbol
    fill = symbol.color().name().upper()
    line = QgsSimpleLineSymbolLayer(QColor(outline_colour(fill, background)), BUILDING_OUTLINE_MM)
    expr = (f'{TAG} CASE WHEN @map_scale <= {OUTLINE_MAX_SCALE} THEN {BUILDING_OUTLINE_MM} ELSE 0 END'
            if scale_aware else f'{TAG} {BUILDING_OUTLINE_MM}')
    line.setDataDefinedProperty(_prop('StrokeWidth'), QgsProperty.fromExpression(expr))
    symbol.appendSymbolLayer(line)
    return symbol


def _scale_widths(symbol):
    """Lines get thicker when zooming in and thinner when zooming out; points too."""
    symbol = strip_own(symbol)
    for i in range(symbol.symbolLayerCount()):
        sl = symbol.symbolLayer(i)
        if symbol.type() == Qgis.SymbolType.Line and hasattr(sl, 'width') and sl.width() > 0:
            w = sl.width()
            sl.setDataDefinedProperty(_prop('StrokeWidth'), QgsProperty.fromExpression(
                f'{TAG} scale_linear(@map_scale, {SCALE_NEAR}, {SCALE_FAR}, {w * 1.8:.3f}, {w * 0.45:.3f})'))
        elif symbol.type() == Qgis.SymbolType.Marker and hasattr(sl, 'size') and sl.size() > 0:
            s = sl.size()
            sl.setDataDefinedProperty(_prop('Size'), QgsProperty.fromExpression(
                f'{TAG} scale_linear(@map_scale, {SCALE_NEAR}, {SCALE_FAR}, {s * 1.4:.3f}, {s * 0.6:.3f})'))
    return symbol


def _map_symbols(renderer, fn):
    n = 0
    if isinstance(renderer, QgsSingleSymbolRenderer):
        renderer.setSymbol(fn(renderer.symbol())); n += 1
    elif isinstance(renderer, QgsCategorizedSymbolRenderer):
        for i, cat in enumerate(renderer.categories()):
            renderer.updateCategorySymbol(i, fn(cat.symbol())); n += 1
    elif isinstance(renderer, QgsGraduatedSymbolRenderer):
        for i, rng in enumerate(renderer.ranges()):
            renderer.updateRangeSymbol(i, fn(rng.symbol())); n += 1
    elif isinstance(renderer, QgsRuleBasedRenderer):
        for rule in renderer.rootRule().descendants():
            if rule.symbol() is not None:
                rule.setSymbol(fn(rule.symbol())); n += 1
    return n


def finish(layer, *, mode, role, preset, building_outlines=True, scale_rules=True):
    """Apply the cartographic finishing to a preview clone. Returns short notes."""
    from .i18n import tr
    notes = []
    if not isinstance(layer, QgsVectorLayer) or layer.renderer() is None:
        return notes
    background = preset['colors'].get('background', '#FFFFFF')
    geom = layer.geometryType()
    renderer = layer.renderer()
    building = geom == Qgis.GeometryType.Polygon and (mode == 'buildings' or role == 'built')
    if building and building_outlines and not preset.get('outlines'):
        # with high contrast on, the 3:1 boundary is already there: no second line
        if _map_symbols(renderer, lambda s: _thin_outline(s, background, scale_rules)):
            notes.append(tr('bordo sottile {w} mm').format(w=str(BUILDING_OUTLINE_MM).replace('.', ',')) +
                         (tr(' da 1:{s} in giù').format(s=f'{OUTLINE_MAX_SCALE:,}'.replace(',', '.')) if scale_rules else ''))
    if scale_rules:
        if geom in (Qgis.GeometryType.Line, Qgis.GeometryType.Point) and role in ('roads', 'water', 'accent'):
            if _map_symbols(renderer, _scale_widths):
                notes.append(tr('spessori che cambiano con la scala'))
        if building and is_footprint(layer) and not layer.hasScaleBasedVisibility():
            layer.setScaleBasedVisibility(True)
            layer.setMinimumScale(FOOTPRINT_MIN_SCALE)   # most zoomed-out scale at which it is drawn
            layer.setMaximumScale(0)
            notes.append(tr('edifici visibili da 1:{s} in giù').format(s=f'{FOOTPRINT_MIN_SCALE:,}'.replace(',', '.')))
    layer.triggerRepaint()
    return notes
