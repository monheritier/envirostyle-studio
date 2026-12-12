"""Apply zoom-dependent visibility to QGIS layers, with an undo snapshot.

A rule is the largest scale denominator at which the layer is still drawn
(QGIS calls it the layer's minimum scale, stored 1% higher so that the
scale itself is included); None means always visible. A
"most zoomed-in" limit the user already set (maximum scale) is kept.
The rules live in the project, so QGIS Server and Lizmap use them too.
"""
from qgis.core import Qgis, QgsVectorLayer, QgsWkbTypes

from .envirostyle.scale_rules import rule_from_stored, stored_scale


def geometry_of(layer):
    if not isinstance(layer, QgsVectorLayer):
        return None
    kind = QgsWkbTypes.geometryType(layer.wkbType())
    return {Qgis.GeometryType.Point: 'point', Qgis.GeometryType.Line: 'line',
            Qgis.GeometryType.Polygon: 'polygon'}.get(kind)


def current_max_scale(layer):
    if layer.hasScaleBasedVisibility() and layer.minimumScale() > 0:
        return rule_from_stored(layer.minimumScale())
    return None


def snapshot(layers):
    return {layer.id(): (layer.hasScaleBasedVisibility(), layer.minimumScale(), layer.maximumScale())
            for layer in layers}


def set_max_scale(layer, max_scale):
    layer.setMinimumScale(float(stored_scale(max_scale) or 0))
    layer.setScaleBasedVisibility(bool(max_scale) or layer.maximumScale() > 0)
    layer.triggerRepaint()


def restore(project, saved, applied=None):
    """Put back the saved scales. With ``applied`` (layer id -> state EnviroStyle
    set), a layer whose scales were changed since by hand is left alone.
    Returns the names of the layers left alone."""
    kept = []
    for layer_id, (enabled, minimum, maximum) in saved.items():
        layer = project.mapLayer(layer_id)
        if layer is None:
            continue
        if applied is not None and layer_id in applied and snapshot([layer])[layer_id] != applied[layer_id]:
            kept.append(layer.name())
            continue
        layer.setMinimumScale(minimum)
        layer.setMaximumScale(maximum)
        layer.setScaleBasedVisibility(enabled)
        layer.triggerRepaint()
    return kept


def visible_at(layer, scale):
    return not layer.hasScaleBasedVisibility() or layer.isInScaleRange(scale)
