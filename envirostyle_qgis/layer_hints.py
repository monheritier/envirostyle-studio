"""Quick, read-only hints about what EnviroStyle can do for the selected layer.

Runs on every layer change, so it only samples the first features and never
edits anything. The full analysis lives in Layer Doctor.
"""
from qgis.core import (
    Qgis, QgsCategorizedSymbolRenderer, QgsGraduatedSymbolRenderer, QgsRuleBasedRenderer,
    QgsVectorLayer, QgsWkbTypes,
)

from .i18n import tr
from .layer_doctor.engine.reconstruct import is_missing, optional_share

SAMPLE = 3000


def quick_quality(layer, sample=SAMPLE):
    """Missing values and broken geometries in the first `sample` features.

    Empty cells of optional attributes (filled in fewer than half the features, or not
    nearly all of them in OSM/Overture data) are not counted: they are not errors."""
    out = {'missing': 0, 'invalid': 0, 'empty': 0, 'sampled': 0}
    holes = {}
    if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
        return out
    kind = QgsWkbTypes.geometryType(layer.wkbType())
    check_valid = kind in (Qgis.GeometryType.Line, Qgis.GeometryType.Polygon)
    spatial = check_valid or kind == Qgis.GeometryType.Point
    pks = set(layer.primaryKeyAttributes() or [])
    for feature in layer.getFeatures():
        if out['sampled'] >= sample:
            break
        out['sampled'] += 1
        for i, value in enumerate(feature.attributes()):
            if i in pks:
                continue
            try:
                null = value is None or (hasattr(value, 'isNull') and value.isNull())
            except (TypeError, AttributeError):
                null = False
            if null or is_missing(value):
                holes[i] = holes.get(i, 0) + 1
        if spatial:
            geom = feature.geometry()
            if geom is None or geom.isNull() or geom.isEmpty():
                out['empty'] += 1
            elif check_valid and not geom.isGeosValid():
                out['invalid'] += 1
    n = out['sampled']
    share = optional_share(layer.fields().names())
    out['missing'] = sum(c for c in holes.values() if n and (n - c) / n >= share)
    return out


def problem_count(quality):
    return quality['missing'] + quality['invalid'] + quality['empty']


def layer_hints(layer, quality=None):
    """Up to three (text, section, action) hints for this layer."""
    if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
        return []
    quality = quality if quality is not None else quick_quality(layer)
    hints = []
    name = layer.name()
    problems = []
    if quality['missing']:
        problems.append(tr('{n} valori mancanti').format(n=quality['missing']))
    if quality['invalid']:
        problems.append(tr('{n} geometrie non valide').format(n=quality['invalid']))
    if quality['empty']:
        problems.append(tr('{n} elementi senza geometria').format(n=quality['empty']))
    if problems:
        hints.append((', '.join(problems) + ' → ' + tr('Ripara i dati'), 'quality', 'analyse'))
    renderer = layer.renderer()
    kind = QgsWkbTypes.geometryType(layer.wkbType())
    if isinstance(renderer, QgsCategorizedSymbolRenderer) and kind == Qgis.GeometryType.Polygon:
        try:
            from .adjacency_qgis import layer_nature
            qualitative = layer_nature(layer)['nature'] == 'qualitative'
        except Exception:   # hints are optional
            qualitative = False
        if qualitative:
            hints.append((tr('Categorie che si toccano → colori ben distinguibili'), 'colors', 'adjacency'))
    if kind in (Qgis.GeometryType.Point, Qgis.GeometryType.Line, Qgis.GeometryType.Polygon):
        from .symbol_studio_core import recommend_symbol
        geometry = {Qgis.GeometryType.Point: 'point', Qgis.GeometryType.Line: 'line'}.get(kind, 'polygon')
        rec = recommend_symbol(geometry, name, [f.name() for f in layer.fields()])
        if rec.get('confidence') in ('context', 'field'):   # not the generic fallback
            hints.append((tr('Simbolo adatto a «{name}» già pronto → Simboli').format(name=name), 'symbols', None))
    if isinstance(renderer, (QgsCategorizedSymbolRenderer, QgsGraduatedSymbolRenderer, QgsRuleBasedRenderer)):
        hints.append((tr('Mappa e legenda pronte da salvare o stampare → Legenda'), 'publish', None))
    return hints[:3]
