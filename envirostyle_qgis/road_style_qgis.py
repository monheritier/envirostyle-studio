"""Road styles by type for QGIS line layers (see envirostyle/road_classes.py).

road_plan() looks at the layer (never edits it); road_renderer() returns a
rule-based renderer with one rule per road class present, casings drawn under
all fills through symbol levels.
"""
from collections import Counter

from qgis.core import (
    Qgis, QgsExpression, QgsFeatureRequest, QgsLineSymbol, QgsProperty, QgsRuleBasedRenderer, QgsSimpleLineSymbolLayer,
    QgsVectorLayer, QgsWkbTypes,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor

from .envirostyle.road_classes import (
    HISTORIC_ELIGIBLE, HISTORIC_FIELDS, HISTORIC_SURFACES, LABELS, ORDER, SURFACE_FIELDS, TUNNEL_FIELDS,
    VISIBLE_DOWN_TO, classify, find_field, find_type_field, is_historic_surface,
    road_styles, width_scale_expression,
)
from .i18n import tr
from .qt_compat import STROKE_WIDTH

SAMPLE = 4000
MAX_DISTINCT = 200


def road_plan(layer):
    """{'field', 'share', 'classes': Counter, 'values': {class: [values]}, 'surface', 'historic'} or None."""
    if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
        return None
    if QgsWkbTypes.geometryType(layer.wkbType()) != Qgis.GeometryType.Line:
        return None
    fields = layer.fields()
    text_like = [f.name() for f in fields if not f.isNumeric()]
    samples = {name: [] for name in text_like}
    request = QgsFeatureRequest().setLimit(SAMPLE).setSubsetOfAttributes(text_like, fields)
    request.setFlags(QgsFeatureRequest.Flag.NoGeometry)
    for feature in layer.getFeatures(request):
        for name in text_like:
            samples[name].append(feature[name])
    field, share = find_type_field(samples)
    if field is None:
        return None
    values = {}
    for value in layer.uniqueValues(fields.indexOf(field), MAX_DISTINCT):
        cls = classify(value) or 'other'
        values.setdefault(cls, []).append(value)
    counts = Counter()
    for value, times in Counter(str(v) for v in samples[field] if v is not None).items():
        counts[classify(value) or 'other'] += times
    names = [f.name() for f in fields]
    return {'field': field, 'share': share, 'classes': counts, 'values': values,
            'surface': find_field(names, SURFACE_FIELDS), 'historic': find_field(names, HISTORIC_FIELDS),
            'tunnel': find_field(names, TUNNEL_FIELDS)}


def describe(plan):
    """'Field «class»: 6 road types (Motorway, Main road…)' in the interface language."""
    present = [cls for cls in ORDER if plan['classes'].get(cls) and cls != 'other']
    names = ', '.join(tr(LABELS[c]) for c in present[:3]) + (' …' if len(present) > 3 else '')
    return tr('Campo «{field}»: {n} tipi di strada ({names})').format(field=plan['field'], n=len(present), names=names)


def _line(color, width, *, order, dash=None, cap=Qt.PenCapStyle.RoundCap, cls=None):
    layer = QgsSimpleLineSymbolLayer(QColor(color), width)
    layer.setPenJoinStyle(Qt.PenJoinStyle.RoundJoin)
    layer.setPenCapStyle(cap)
    if dash:
        layer.setUseCustomDashPattern(True)
        layer.setCustomDashVector(list(dash))
    layer.setRenderingPass(order)
    # widths are designed for 1:10 000: thinner when zooming out, a little bolder when zooming in
    layer.setDataDefinedProperty(STROKE_WIDTH,
                                 QgsProperty.fromExpression(f'{width} * {width_scale_expression(cls)}'))
    return layer


def road_symbol(style, casing_pass=0, top_pass=20, tunnel=False, cls=None):
    if tunnel:
        # under ground: a pale dashed edge and a faded fill, below every surface road
        symbol = QgsLineSymbol()
        symbol.deleteSymbolLayer(0)
        if style['casing']:
            symbol.appendSymbolLayer(_line(style['casing'], style['casing_width'], order=0, dash=(1.6, 0.9),
                                           cap=Qt.PenCapStyle.FlatCap, cls=cls))
        symbol.appendSymbolLayer(_line(style['fill'], style['width'], order=0, cls=cls))
        symbol.setOpacity(0.45)
        return symbol
    symbol = QgsLineSymbol()
    symbol.deleteSymbolLayer(0)
    if style['casing']:
        symbol.appendSymbolLayer(_line(style['casing'], style['casing_width'], order=casing_pass, cls=cls))
    flat = Qt.PenCapStyle.FlatCap if style['dash'] else Qt.PenCapStyle.RoundCap
    symbol.appendSymbolLayer(_line(style['fill'], style['width'], order=style['order'], dash=style['dash'], cap=flat, cls=cls))
    if style.get('centre'):
        symbol.appendSymbolLayer(_line(style['centre'], 0.12, order=top_pass, cls=cls))
    if style.get('dots'):
        # paving: small round dots along the street
        symbol.appendSymbolLayer(_line(style['dots'], 0.26, order=top_pass, dash=(0.01, 0.75), cls=cls))
    return symbol


def _historic_condition(plan):
    parts = []
    if plan.get('surface'):
        quoted = ', '.join(QgsExpression.quotedValue(s) for s in HISTORIC_SURFACES)
        parts.append(f'lower({QgsExpression.quotedColumnRef(plan["surface"])}) IN ({quoted})')
    if plan.get('historic'):
        ref = QgsExpression.quotedColumnRef(plan['historic'])
        parts.append(f"({ref} IS NOT NULL AND trim(to_string({ref})) NOT IN ('', 'no', '0', 'false'))")
    return ' OR '.join(parts)


def _tunnel_condition(plan):
    if not plan.get('tunnel'):
        return ''
    ref = QgsExpression.quotedColumnRef(plan['tunnel'])
    return f"lower(to_string({ref})) IN ('true', '1', 'yes', 'si', 'sì', 't')"


def road_renderer(plan, roles=None):
    """Rule-based renderer for the classes found in plan, coloured from palette roles."""
    styles = road_styles(roles)
    field = QgsExpression.quotedColumnRef(plan['field'])
    historic = _historic_condition(plan)
    tunnel = _tunnel_condition(plan)
    root = QgsRuleBasedRenderer.Rule(None)
    for cls in ORDER:
        values = plan['values'].get(cls, [])
        if cls == 'historic':
            conditions = []
            if values:
                conditions.append(f'{field} IN ({", ".join(QgsExpression.quotedValue(v) for v in values)})')
            eligible = [v for c in HISTORIC_ELIGIBLE for v in plan['values'].get(c, [])]
            if historic and eligible:
                conditions.append(f'(({historic}) AND {field} IN '
                                  f'({", ".join(QgsExpression.quotedValue(v) for v in eligible)}))')
            if not conditions:
                continue
            expression = ' OR '.join(conditions)
        else:
            if not values:
                continue
            expression = f'{field} IN ({", ".join(QgsExpression.quotedValue(v) for v in values)})'
            if historic and cls in HISTORIC_ELIGIBLE:
                expression = f'({expression}) AND NOT ({historic})'
        down_to = VISIBLE_DOWN_TO.get(cls) or 0
        if tunnel:
            root.appendChild(QgsRuleBasedRenderer.Rule(
                road_symbol(styles[cls], tunnel=True, cls=cls), 0, down_to, f'({expression}) AND ({tunnel})',
                tr(LABELS[cls]) + ' · ' + tr('in galleria')))
            expression = f'({expression}) AND NOT ({tunnel})'
        rule = QgsRuleBasedRenderer.Rule(road_symbol(styles[cls], cls=cls), 0, down_to, expression, tr(LABELS[cls]))
        root.appendChild(rule)
    renderer = QgsRuleBasedRenderer(root)
    renderer.setUsingSymbolLevels(True)
    return renderer


def historic_count(layer, plan, limit=SAMPLE):
    """How many sampled roads have a historic surface (for the note in the Studio)."""
    if not plan.get('surface'):
        return 0
    n = 0
    for i, feature in enumerate(layer.getFeatures()):
        if i >= limit:
            break
        n += is_historic_surface(feature[plan['surface']])
    return n
