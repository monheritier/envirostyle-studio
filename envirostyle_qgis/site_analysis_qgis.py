"""Site analyses on the open map (see envirostyle/site_analysis.py): read by the Assistant, drawn on clones.

read_site() asks the Assistant what every layer is about; build_analysis() returns the same PreviewBundle as
the palettes, so MapMakeoverTransaction applies it with a backup of every style and one undo.
"""
from __future__ import annotations

import json

from qgis.core import (
    Qgis, QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsExpression, QgsFeatureRequest,
    QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol, QgsProject, QgsProperty, QgsRendererCategory, QgsRuleBasedRenderer,
    QgsSingleSymbolRenderer, QgsVectorLayer,
)

from .envirostyle import site_analysis as sa
from .i18n import tr
from .qt_compat import STROKE_WIDTH

SAMPLE = 1500
MARK = 'envirostyle/analysis'
SAID = 'envirostyle/analysis_said'      # what the user said a layer is: saved with its style, undone with it
_DENSITY = {}


def _samples(layer):
    fields = [f for f in layer.fields()]
    names = [f.name() for f in fields if not f.name().lower() in ('fid', 'id', 'osm_id', 'ogc_fid')]
    request = QgsFeatureRequest().setLimit(SAMPLE).setSubsetOfAttributes(names, layer.fields())
    request.setFlags(Qgis.FeatureRequestFlag.NoGeometry if hasattr(Qgis, 'FeatureRequestFlag') else QgsFeatureRequest.Flag.NoGeometry)
    out = {name: [] for name in names}
    for feature in layer.getFeatures(request):
        for name in names:
            out[name].append(feature[name])
    return out


def read_site(layers, assistant, extent, crs):
    """[row] for site_analysis.propose(): what the Assistant says of each layer, and what its table holds."""
    from .archimap_qgis import theme_of
    from .atlas_facts_qgis import is_ground
    from .makeover_adapter import describe_layer
    from .thematic_style_qgis import geometry_of
    rows = []
    for layer in layers:
        if not isinstance(layer, QgsVectorLayer) or not layer.isSpatial() or not layer.isValid():
            continue
        if is_ground(layer, extent, crs):
            continue
        desc = describe_layer(layer)
        _role, sure, said = assistant.predict_role(desc)
        part = assistant.predict_part(desc)
        known = sure >= assistant.threshold('role')
        row = {'id': layer.id(), 'name': layer.name(), 'theme': said if known else theme_of(layer), 'sure': sure, 'known': known,
               'geometry': geometry_of(layer), 'count': layer.featureCount(), 'year': None, 'potential': None, 'part': part,
               'fields': [f.name() for f in layer.fields()]}
        if row['geometry'] == 'polygon':
            samples = _samples(layer)
            row['year_found'] = sa.year_field(samples)
            if row['theme'] == 'built':
                row['year'] = row['year_found']
            named = bool(sa.POTENTIAL.search(sa.plain(layer.name()))) if part is None else part == 'potential'
            row['potential'] = sa.potential_of(layer.name(), samples, named)
            row['potential_name'] = named
        if layer.customProperty(SAID) in sa.KINDS:
            row = sa.told(row, layer.customProperty(SAID))
        rows.append(row)
    return rows


# ------------------------------------------------------------------ symbols
def _fill(colour, line=None, width=.12, style='solid'):
    return QgsFillSymbol.createSimple({'color': colour, 'outline_color': line or colour, 'outline_width': str(width),
                                       'outline_style': style, 'joinstyle': 'miter'})


def _size(one, width):
    return round(width * one['size'], 2)


def _colour(one, cls):
    return next(colour for key, _label, colour in one['classes'] if key == cls)


def _line(colour, width, dash=None):
    symbol = QgsLineSymbol.createSimple({'line_color': colour, 'line_width': str(width), 'capstyle': 'flat' if dash else 'round',
                                         'joinstyle': 'round'})
    from .envirostyle.road_classes import width_scale_expression
    part = symbol.symbolLayer(0)
    if dash:
        part.setUseCustomDashPattern(True)
        part.setCustomDashVector(list(dash))
    part.setDataDefinedProperty(STROKE_WIDTH, QgsProperty.fromExpression(f'{width} * {width_scale_expression("primary")}'))
    return symbol


def _point(colour, size, shape='circle', line=None, width=.1):
    return QgsMarkerSymbol.createSimple({'name': shape, 'color': colour, 'outline_color': line or colour, 'outline_width': str(width),
                                         'size': str(size)})


def _quiet(theme, geometry):
    q = sa.QUIET
    if geometry == 'line':
        return _line(q.get(theme) if theme in ('water', 'roads', 'rail') else q['line'], {'roads': .5, 'water': .5}.get(theme, .25))
    if geometry == 'point':
        return _point(q['poi'], 1.1)
    if theme == 'built':
        return _fill(q['built'], q['built_line'])
    return _fill(q[theme] if theme in ('green', 'water') else q['ground'], q[theme] if theme in ('green', 'water') else q['line'])


def _rules(rows):
    """Rule-based renderer from [(symbol, filter, label)]."""
    root = QgsRuleBasedRenderer.Rule(None)
    for symbol, expression, label in rows:
        root.appendChild(QgsRuleBasedRenderer.Rule(symbol, 0, 0, expression, label))
    return QgsRuleBasedRenderer(root)


def _label(one, cls):
    return sa.say(next(label for key, label, _colour in one['classes'] if key == cls), tr)


def _in(field, values):
    return f'{QgsExpression.quotedColumnRef(field)} IN ({", ".join(QgsExpression.quotedValue(v) for v in values)})'


# ------------------------------------------------------------------ the five subjects
def densities(layer):
    """{feature id: % of ground covered around it}; kept while the layer does not change."""
    key = (layer.id(), layer.source(), layer.featureCount())
    if key not in _DENSITY:
        crs, change = layer.crs(), None
        if crs.isGeographic() or crs.mapUnits() != Qgis.DistanceUnit.Meters:
            from .envirostyle.metric_crs import utm_for_location
            centre = QgsCoordinateTransform(crs, QgsCoordinateReferenceSystem('EPSG:4326'), QgsProject.instance()).transform(
                layer.extent().center())
            change = QgsCoordinateTransform(crs, QgsCoordinateReferenceSystem(utm_for_location(centre.x(), centre.y())),
                                            QgsProject.instance())
        found = []
        for feature in layer.getFeatures(QgsFeatureRequest().setNoAttributes()):
            shape = feature.geometry()
            if shape.isEmpty():
                continue
            if change is not None:
                shape.transform(change)
            middle = shape.boundingBox().center()
            found.append((feature.id(), middle.x(), middle.y(), shape.area()))
        _DENSITY.clear()                    # one large table at a time
        _DENSITY[key] = sa.coverage(found)
    return _DENSITY[key]


def _density(layer, _part, _row, one):
    """One class per building, written in the style itself: the table of the layer is not touched."""
    marks = {'high': '3', 'medium': '2', 'low': '1'}
    found = {fid: marks[sa.density_class(share, one['limits'])] for fid, share in densities(layer).items()}
    if not found:
        raise ValueError(tr('Nessun edificio con una forma.'))
    first, last = min(found), max(found)
    if last - first < 4 * len(found) + 1000:            # a text with one mark per building: small and quick to read
        text = ''.join(found.get(i, '0') for i in range(first, last + 1))
        expression = f"substr('{text}', $id - {first - 1}, 1)"
    else:
        text = json.dumps({str(k): v for k, v in found.items()}, separators=(',', ':'))
        expression = f"map_get(from_json('{text}'), to_string($id))"
    line = sa.QUIET['built_line']
    used = set(found.values())
    rows = [QgsRendererCategory(marks[key], _fill(colour, '#8E5049' if key == 'high' else line), sa.say(label, tr))
            for key, label, colour in one['classes'] if marks[key] in used]
    rows.append(QgsRendererCategory('', _fill(sa.QUIET['built'], line), tr('Altri edifici')))
    renderer = QgsCategorizedSymbolRenderer(expression, rows)
    counts = {key: sum(v == mark for v in found.values()) for key, mark in marks.items()}
    note = tr('{n} edifici; suolo coperto entro 150 m: alto {h}, medio {m}, basso {l}.').format(
        n=len(found), h=counts['high'], m=counts['medium'], l=counts['low'])
    return renderer, note


def _age(layer, _part, row, one):
    field = layer.fields().field(row['year'])
    ref = QgsExpression.quotedColumnRef(row['year'])
    year = ref if field.isNumeric() else f"to_int(regexp_substr(to_string({ref}), '(1[0-9][0-9][0-9]|20[0-9][0-9])'))"
    rows, top = [], None
    for start, key in one['limits']:
        test = f'{year} >= {start or 1000}' + (f' AND {year} < {top}' if top else '')
        rows.append((_fill(_colour(one, key), sa.QUIET['built_line']), test, _label(one, key)))
        top = start
    rows.append((_fill(_colour(one, 'unknown'), sa.QUIET['line']), 'ELSE', _label(one, 'unknown')))
    return _rules(rows), tr('anno letto dal campo «{f}».').format(f=row['year'])


def _green_blue(_layer, part, row, one):
    colour = _colour(one, part)
    symbol = _point(colour, _size(one, 1.7)) if part == 'trees' else _line(colour, _size(one, .8)) if row['geometry'] == 'line' else _fill(colour)
    return QgsSingleSymbolRenderer(symbol), ''


WAYS = {'cycleway': 'cycle', 'path': 'foot', 'pedestrian': 'foot'}


def _way(one, kind, main=True):
    colour = _colour(one, kind)
    return _line(colour, _size(one, 1.5 if main else .8)) if kind == 'car' else _line(
        colour, _size(one, .6), (2.4, 1.3)) if kind == 'foot' else _line(colour, _size(one, .7))


def _mobility(layer, part, row, one):
    if part == 'barrier':
        colour = _colour(one, 'barrier')
        return QgsSingleSymbolRenderer(_point(colour, _size(one, 3.6), 'cross2', width=.8) if row['geometry'] == 'point' else
                                       _line(colour, _size(one, 1))), ''
    if part == 'car' and row.get('said') != 'car':          # told by the user: the whole layer is one thing
        from .envirostyle.road_classes import MAJOR
        from .road_style_qgis import road_plan
        plan = road_plan(layer)
        if plan is not None:
            groups = {}
            for cls, values in plan['values'].items():
                kind = WAYS.get(cls, 'car')
                groups.setdefault((kind, cls in MAJOR or kind != 'car'), []).extend(str(v) for v in values if v not in (None, ''))
            rows = [(_way(one, kind, main), _in(plan['field'], values), _label(one, kind) if main or kind != 'car' else
                     tr('Strade minori')) for (kind, main), values in sorted(groups.items(), key=lambda g: (g[0][0] != 'car', not g[0][1]))
                    if values]
            return _rules(rows), tr('tipi di strada letti dal campo «{f}».').format(f=plan['field'])
    return QgsSingleSymbolRenderer(_way(one, part)), ''


def _potential(_layer, _part, row, one):
    def area(cls):
        return _fill(_colour(one, cls), '#4A4752', .35)
    found = row['potential']
    if found['field'] is None:
        return QgsSingleSymbolRenderer(area(found['class'])), ''
    rows = [(area(cls), _in(found['field'], found['values'][cls]), _label(one, cls))
            for cls, *_ in one['classes'] if found['values'].get(cls)]
    rows.append((_fill(sa.QUIET['ground'], sa.QUIET['line']), 'ELSE', tr('Altre aree')))
    return _rules(rows), tr('usi letti dal campo «{f}».').format(f=found['field'])


DRAW = {'density': _density, 'age': _age, 'green_blue': _green_blue, 'mobility': _mobility, 'potential': _potential}


def build_analysis(layers, preset):
    """PreviewBundle: the layers of the analysis in its colours, all the others quiet. Never edits a layer.

    Layers whose colours are values (risk, temperature) stay as they are, and the bundle says so."""
    from .adjacency_qgis import layer_nature
    from .makeover_adapter import PreviewBundle, _source_signature, describe_layer
    analysis = preset['analysis']
    known = {row['id']: row for row in analysis['rows']}
    one = sa.tuned(analysis['id'], analysis.get('fixes'))
    bundle = PreviewBundle(preset=preset, layers=[])
    for source in layers:
        row = known.get(source.id())
        part = analysis['layers'].get(source.id())
        try:
            if row is None:
                raise LookupError
            kind = describe_layer(source)['renderer']
            if part is None and kind != 'single' and not source.customProperty(MARK):
                nature = layer_nature(source)['nature']
                if nature == 'quantitative' or (nature == 'uncertain' and row['theme'] in ('other', 'boundary', 'poi')):
                    bundle.notes.append(source.name() + ': ' + tr('colori lasciati invariati perché rappresentano valori.'))
                    raise LookupError
            clone = source.clone()
            if clone is None or not clone.isValid():
                raise RuntimeError('Clone non disponibile')
            clone.setName(source.name() + ' [anteprima EnviroStyle]')
            if part is None:
                # areas on paper must not hide the buildings they lie on
                renderer = QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
                    {'style': 'no', 'color': sa.QUIET['line'], 'outline_color': sa.QUIET['line'], 'outline_width': '.15'}) if row.get('potential_name')
                    else _quiet(row['theme'], row['geometry']))
            else:
                renderer, note = DRAW[analysis['id']](source, part, row, one)
                if note:
                    bundle.notes.insert(0, source.name() + ': ' + note)
            clone.setRenderer(renderer)
            if analysis['id'] == 'potential' and part:
                clone.setOpacity(.85)
            clone.setCustomProperty(MARK, analysis['id'])       # ours: the next analysis may replace it
            if row.get('said'):
                clone.setCustomProperty(SAID, row['said'])
            bundle.layers.append(clone)
            bundle.styled[source.id()] = (source, clone)
            bundle.source_signatures[source.id()] = _source_signature(source)
            bundle.styled_types[source.id()] = kind
            bundle.flattened.add(source.id())           # asked for: classes give way, Undo brings them back
        except Exception as exc:
            bundle.layers.append(source)
            bundle.skipped.append(source.name())
            if not isinstance(exc, LookupError):
                bundle.warnings.append(f'{source.name()}: {exc}')
    return bundle
