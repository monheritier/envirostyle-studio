"""Categorized styles for thematic GIS layers (see envirostyle/thematic_domains.py).

thematic_plan() looks at a layer (never edits it) and recognises the meaning of
a category field: water status, contaminated sites, risk, energy sources, power
lines, CORINE land cover... category_renderer() returns a categorized renderer:
colours fixed by a norm keep their hue, ordered levels get a single warm ramp,
any other field gets the colours of the active palette.
"""
import re

from qgis.core import (
    Qgis, QgsCategorizedSymbolRenderer, QgsFeatureRequest, QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol, QgsRendererCategory,
    QgsSimpleFillSymbolLayer, QgsSimpleLineSymbolLayer, QgsSimpleMarkerSymbolLayer, QgsVectorLayer, QgsWkbTypes,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor

from .envirostyle.high_contrast import darken_to_contrast
from .envirostyle.matching import _make_oklch, clean_hex, to_oklch
from .envirostyle.value_sense import interpret, usable
from .envirostyle.thematic_domains import (
    BY_ID, LONGEST, MAX_GENERIC, _RISK_CODE, class_styles, find_domain, generic_colors, match_value, normalise,
    order_values,
)
from .i18n import tr

SAMPLE = 3000
MAX_DISTINCT = 200
NEUTRAL = '#B9B4AA'
_KINDS = {Qgis.GeometryType.Point: 'point', Qgis.GeometryType.Line: 'line', Qgis.GeometryType.Polygon: 'polygon'}


def geometry_of(layer):
    if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
        return None
    return _KINDS.get(QgsWkbTypes.geometryType(layer.wkbType()))


def _samples(layer, names):
    """The first values of each field, without geometry; a field with too many different values is left early."""
    samples = {name: [] for name in names}
    seen = {name: set() for name in names}
    request = QgsFeatureRequest().setLimit(SAMPLE).setSubsetOfAttributes(list(names), layer.fields())
    request.setFlags(QgsFeatureRequest.Flag.NoGeometry)
    reading = list(names)
    for feature in layer.getFeatures(request):
        for name in tuple(reading):
            value = feature[name]
            if isinstance(value, str) and len(value) > LONGEST:
                samples[name] = []
                reading.remove(name)      # notes or packed data (a city's open data had 470,000 characters)
                continue
            samples[name].append(value)
            seen[name].add(str(value))
            if len(seen[name]) > MAX_DISTINCT:
                reading.remove(name)      # names, identifiers: never a category
        if not reading:
            break
    return samples


def category_fields(layer):
    """Fields that make sense as categories: text, or whole numbers (codes, voltages)."""
    out = []
    for field in layer.fields():
        if field.isNumeric() and field.type() not in (2, 4, 32, 33) and 'int' not in field.typeName().lower():
            continue   # decimals are measures: graduated, not categorized
        out.append(field.name())
    return out


def thematic_plan(layer, field=None):
    """{'domain', 'field', 'share', 'values', 'geometry'} or None.

    With field: that field, recognised or generic (if it has few values).
    Without: the best recognised field of the layer, or None."""
    kind = geometry_of(layer)
    if kind is None:
        return None
    names = [field] if field else category_fields(layer)
    if not names or (field and layer.fields().indexOf(field) < 0):
        return None
    samples = _samples(layer, names)
    domain, found, share = find_domain(samples, layer.name(), kind)
    if domain is None and not field:
        # no known theme: a field whose values the built-in interpreter understands well
        return _best_sensed(layer, samples, kind)
    field = found or field
    values = [v for v in layer.uniqueValues(layer.fields().indexOf(field), MAX_DISTINCT) if normalise(v)]
    if not values:
        return None
    if domain is None:
        if len(values) > MAX_GENERIC:
            return None
        values = sorted(values, key=lambda v: normalise(v))
        sense = interpret(layer.name(), field, values)
        plan = {'domain': None, 'field': field, 'share': share, 'values': values, 'geometry': kind}
        if usable(sense):
            plan['sense'] = sense
        return plan
    values = order_values(domain, values)
    return {'domain': domain, 'field': field, 'share': share, 'values': values, 'geometry': kind}


AUTO_COVERAGE = 0.7


def _best_sensed(layer, samples, kind):
    """The field the interpreter understands best, when it understands it well enough to start with."""
    best = None
    for name, sampled in samples.items():
        distinct = {normalise(v) for v in {str(v) for v in sampled if v is not None}} - {''}
        if not 2 <= len(distinct) <= MAX_GENERIC or len(distinct) > 0.5 * max(1, len(sampled)):
            continue      # one value per feature is a name or an identifier, not a category
        if all(re.fullmatch(r'[-+]?\d+([.,]\d+)?', v) for v in distinct):
            continue      # bare numbers (codes, counts, widths) do not say what they mean: parks must not turn pink
        values = [v for v in layer.uniqueValues(layer.fields().indexOf(name), MAX_DISTINCT) if normalise(v)]
        sense = interpret(layer.name(), name, values)
        if sense['coverage'] >= AUTO_COVERAGE and len(sense['classes']) >= 3 and \
                (best is None or sense['coverage'] > best[0]):
            best = (sense['coverage'], name, values, sense)
    if best is None:
        return None
    _cov, name, values, sense = best
    return {'domain': None, 'field': name, 'share': sense['coverage'], 'geometry': kind, 'sense': sense,
            'values': sorted(values, key=lambda v: normalise(v))}


FAMILY_LABELS = {
    'water': 'Acqua', 'vegetation': 'Vegetazione', 'agriculture': 'Agricoltura', 'urban': 'Urbano',
    'industry': 'Industria', 'danger': 'Pericolo', 'warning': 'Attenzione', 'safe': 'Sicuro', 'energy': 'Energia',
    'earth': 'Suolo e roccia', 'protected': 'Area protetta', 'infrastructure': 'Infrastrutture',
    'culture': 'Cultura e servizi', 'air': 'Aria e rumore', 'neutral': 'Neutro', 'scale': 'Scala',
}


def describe(plan):
    if plan.get('llm') and not plan['domain']:
        theme = plan['llm'].get('theme') or plan['field']
        return tr('AI locale: «{theme}», {n} categorie. Proposta da verificare nell’anteprima.').format(
            theme=theme, n=len(plan['values']))
    if plan.get('sense') and not plan['domain']:
        sense = plan['sense']
        value, info = next(((v, sense['classes'][str(v)]) for v in plan['values'] if str(v) in sense['classes']),
                           (None, None))
        example = tr('es. «{value}» → {family}').format(value=value, family=tr(FAMILY_LABELS[info['family']])) \
            if info and not sense['ordered'] else ''
        text = tr('Interpretato dai valori: {k} di {n} riconosciuti').format(k=len(sense['classes']),
                                                                             n=len(plan['values']))
        if sense['ordered']:
            text += ', ' + tr('in ordine di livello')
        return text + (f' ({example})' if example else '')
    if plan['domain']:
        return tr('Riconosciuto: {theme} (campo «{field}», {n} valori)').format(
            theme=tr(BY_ID[plan['domain']]['label']), field=plan['field'], n=len(plan['values']))
    return tr('Campo «{field}»: {n} categorie con i colori della palette').format(
        field=plan['field'], n=len(plan['values']))


def _stroke_for(fill):
    L, C, H = to_oklch(clean_hex(fill))
    return _make_oklch(max(0.2, L - 0.22), min(0.14, C * 0.9), H)


def _symbol(kind, fill, stroke, *, dash=False, width=None, halo='#FFFFFF'):
    if kind == 'polygon':
        layer = QgsSimpleFillSymbolLayer(QColor(fill), Qt.BrushStyle.SolidPattern, QColor(stroke))
        layer.setStrokeWidth(0.26)
        layer.setPenJoinStyle(Qt.PenJoinStyle.RoundJoin)
        if dash:
            layer.setStrokeStyle(Qt.PenStyle.DashLine)
        return QgsFillSymbol([layer])
    if kind == 'line':
        layer = QgsSimpleLineSymbolLayer(QColor(fill), width or 0.7)
        layer.setPenCapStyle(Qt.PenCapStyle.RoundCap)
        layer.setPenJoinStyle(Qt.PenJoinStyle.RoundJoin)
        if dash:
            layer.setUseCustomDashPattern(True)
            layer.setCustomDashVector([2.0, 1.0])
            layer.setPenCapStyle(Qt.PenCapStyle.FlatCap)
        return QgsLineSymbol([layer])
    layer = QgsSimpleMarkerSymbolLayer(Qgis.MarkerShape.Circle, 3.4)
    layer.setColor(QColor(fill))
    layer.setStrokeColor(QColor(halo if not dash else stroke))
    layer.setStrokeWidth(0.4)
    if dash:
        layer.setStrokeStyle(Qt.PenStyle.DashLine)
    return QgsMarkerSymbol([layer])


def _drawn(name, kind, style):
    """The Symbol Studio symbol of a class (a fault with its teeth, an assembly area), in the colour of the class; None without one."""
    from .symbol_studio_core import BUILTIN
    from .symbol_studio_qgis import symbol_from_spec
    if isinstance(name, dict):
        name = name.get(kind)
    spec = next((s for s in BUILTIN if s['id'] == name and s['kind'] == kind), None)
    if spec is None:
        return None
    if spec['category'] == 'Protezione civile' and kind == 'point':
        return symbol_from_spec(dict(spec))              # its plates are blue whatever they show
    spec = dict(spec, color=style['fill'].upper())
    if kind == 'polygon' and spec['fill_style'] != 'hatch':
        spec['outline_color'] = darken_to_contrast(spec['outline_color'], style['fill'], minimum=3).upper()     # grapes stay purple, but readable
    return symbol_from_spec(spec)


def _label(domain, cls, value, shared):
    if cls is None:
        return str(value)
    if domain['id'] in ('risk', 'power_lines') and _RISK_CODE.match(normalise(value)) or shared:
        return str(value)
    return tr(dict((k, lab) for k, lab, *_r in domain['classes'])[cls])


def category_renderer(plan, roles=None):
    """Categorized renderer for the plan, coloured for its theme or from the palette."""
    kind = plan['geometry']
    halo = (roles or {}).get('background') or '#FFFFFF'
    categories = []
    if plan['domain']:
        domain = BY_ID[plan['domain']]
        classes = [match_value(domain, v) for v in plan['values']]
        styles = class_styles(plan['domain'], roles, set(c for c in classes if c))
        counts = {}
        for cls in classes:
            counts[cls] = counts.get(cls, 0) + 1
        for value, cls in zip(plan['values'], classes):
            style = styles.get(cls)
            if style is None:
                symbol = _symbol(kind, NEUTRAL, _stroke_for(NEUTRAL), halo=halo)
            else:
                symbol = _drawn(style.get('symbol'), kind, style) or _symbol(
                    kind, style['fill'], style['stroke'], dash=style['dash'], width=style['width'], halo=halo)
            categories.append(QgsRendererCategory(value, symbol, _label(domain, cls, value, counts[cls] > 1)))
    elif plan.get('llm') or plan.get('sense'):
        from .envirostyle.style_llm import grey_cover, spare_greys, styles as llm_styles
        reading = plan.get('llm') or plan['sense']
        found = llm_styles(reading, plan['values'], roles, areas=kind == 'polygon')
        values = list(plan['values'])
        if reading.get('ordered'):
            ranks = reading['classes']
            values.sort(key=lambda v: (ranks.get(str(v), {}).get('rank', 99), normalise(v)))
        # values nobody understood: palette colours for the built-in reading, neutral for the model's
        missing = max(1, len(values) - len(found))
        spare = iter(spare_greys(missing) if grey_cover(reading, roles) else generic_colors(missing, roles))
        for value in values:
            style = found.get(str(value))
            if style:
                fill, stroke, dash = style['fill'], style['stroke'], style['dash']
            elif plan.get('llm'):
                fill, stroke, dash = NEUTRAL, _stroke_for(NEUTRAL), False
            else:
                fill = next(spare)
                stroke, dash = _stroke_for(fill), False
            categories.append(QgsRendererCategory(value, _symbol(kind, fill, stroke, dash=dash, halo=halo),
                                                  str(value)))
    else:
        for value, colour in zip(plan['values'], generic_colors(len(plan['values']), roles)):
            categories.append(QgsRendererCategory(value, _symbol(kind, colour, _stroke_for(colour), halo=halo),
                                                  str(value)))
    # everything else (empty cells, values added later) in a quiet neutral
    categories.append(QgsRendererCategory(None, _symbol(kind, NEUTRAL, _stroke_for(NEUTRAL), halo=halo),
                                          tr('Altri valori')))
    return QgsCategorizedSymbolRenderer(plan['field'], categories)
