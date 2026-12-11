"""QGIS native symbol bridge for Universal Symbol Studio.

The full QGIS symbol XML is stored for advanced editor creations, preserving
symbol layers and data-defined effects, not only the visible HEX swatch.
"""
from __future__ import annotations

from qgis.PyQt.QtXml import QDomDocument
from qgis.core import (
    Qgis, QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol,
    QgsReadWriteContext, QgsSimpleLineSymbolLayer, QgsSingleSymbolRenderer, QgsSymbolLayerUtils,
    QgsVectorLayer, QgsWkbTypes,
)

from .symbol_studio_core import normalize


def geometry_kind(layer):
    if not isinstance(layer, QgsVectorLayer) or not layer.isValid() or not layer.isSpatial():
        return None
    t = QgsWkbTypes.geometryType(layer.wkbType())
    if t == Qgis.GeometryType.Point:
        return 'point'
    if t == Qgis.GeometryType.Line:
        return 'line'
    if t == Qgis.GeometryType.Polygon:
        return 'polygon'
    return None


def qgis_symbol_type(kind):
    return {'point':Qgis.SymbolType.Marker,
            'line':Qgis.SymbolType.Line,
            'polygon':Qgis.SymbolType.Fill}[kind]


def symbol_from_spec(data):
    spec = normalize(data)
    xml = spec.get('native_xml')
    if xml:
        return symbol_from_xml(xml, spec['kind'])
    if spec['kind'] == 'point':
        symbol = QgsMarkerSymbol.createSimple({
            'name': spec['shape'],
            'color': spec['color'],
            'outline_color': spec['outline_color'],
            'outline_width': str(spec['outline_width']),
            'outline_width_unit':'MM',
            'size': str(spec['size']),
            'size_unit':'MM',
        })
    elif spec['kind'] == 'line':
        rail = spec['line_style'] == 'rail'
        symbol = QgsLineSymbol.createSimple({
            'line_color':spec['color'],
            'line_width':str(spec['width']),
            'line_width_unit':'MM',
            'line_style':'solid' if rail else spec['line_style'],
        })
        if rail and symbol is not None:
            # the classic railway: white dashes along the middle of the line
            dashes = QgsSimpleLineSymbolLayer.create({
                'line_color':'#ffffff', 'line_width':str(round(spec['width'] * 0.55, 3)),
                'line_width_unit':'MM', 'use_custom_dash':'1',
                'customdash':'2.5;2.5', 'customdash_unit':'MM', 'capstyle':'flat'})
            symbol.appendSymbolLayer(dashes)
    else:
        symbol = QgsFillSymbol.createSimple({
            'color':spec['color'],
            'outline_color':spec['outline_color'],
            'outline_width':str(spec['outline_width']),
            'outline_width_unit':'MM',
            'outline_style':'solid',
            'style':spec['fill_style'],
        })
    if symbol is None:
        raise ValueError('QGIS could not construct this symbol.')
    return symbol


def symbol_to_xml(symbol):
    doc = QDomDocument()
    elem = QgsSymbolLayerUtils.saveSymbol(
        'EnviroStyle', symbol, doc, QgsReadWriteContext())
    if elem.isNull():
        raise ValueError('QGIS could not serialize this symbol.')
    doc.appendChild(elem)
    return doc.toString(0)


def symbol_from_xml(xml, kind):
    if not isinstance(xml, str) or len(xml) > 150000 or any(
            word in xml.upper() for word in ('<!DOCTYPE', '<!ENTITY', '<?XML-STYLESHEET', '<SCRIPT')):
        raise ValueError('Invalid native QGIS symbol XML.')
    doc = QDomDocument()
    parsed = doc.setContent(xml)
    good = parsed[0] if isinstance(parsed, tuple) else parsed
    if not good:
        raise ValueError('Corrupted QGIS symbol XML.')
    element = doc.documentElement()
    if element.isNull() or element.tagName().lower() != 'symbol':
        raise ValueError('Invalid QGIS symbol root element.')
    symbol = QgsSymbolLayerUtils.loadSymbol(element, QgsReadWriteContext())
    if symbol is None or symbol.type() != qgis_symbol_type(kind):
        raise ValueError('QGIS symbol geometry does not match the pack.')
    return symbol


def nonportable_native_symbol(spec):
    """Block packs which refer to local SVG/image files not bundled in v1."""
    xml = spec.get('native_xml') or ''
    return any(s in xml.lower() for s in (
        'svgmarker', 'rasterfill', 'imagefill', 'svgfill', 'svgline',
    ))


def renderer_for(spec):
    return QgsSingleSymbolRenderer(symbol_from_spec(spec))
