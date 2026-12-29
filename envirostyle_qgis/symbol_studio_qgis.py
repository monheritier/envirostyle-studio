"""QGIS native symbol bridge for Universal Symbol Studio.

The full QGIS symbol XML is stored for advanced editor creations, preserving
symbol layers and data-defined effects, not only the visible HEX swatch.
"""
from __future__ import annotations

import base64

from qgis.PyQt.QtXml import QDomDocument
from qgis.core import (
    Qgis, QgsFillSymbol, QgsHashedLineSymbolLayer, QgsLineSymbol, QgsMarkerSymbol,
    QgsReadWriteContext, QgsSimpleLineSymbolLayer, QgsSingleSymbolRenderer, QgsSymbolLayerUtils,
    QgsSvgMarkerSymbolLayer, QgsVectorLayer, QgsWkbTypes,
)
from qgis.PyQt.QtGui import QColor

from .symbol_studio_core import ICONS, icon_svg, normalize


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


def _case(symbol, spec):
    """A border under the line and, for a motorway, a thin line in its middle; each on its own drawing level."""
    def line(width):
        return QgsSimpleLineSymbolLayer.create({'line_color':spec['outline_color'], 'line_width':str(round(width, 3)),
                                                'line_width_unit':'MM', 'joinstyle':'round', 'capstyle':'square'})
    symbol.insertSymbolLayer(0, line(spec['width'] + 2 * spec['outline_width']))
    if spec['line_style'] == 'dual':
        symbol.appendSymbolLayer(line(max(0.12, spec['width'] * 0.12)))
    for level in range(symbol.symbolLayerCount()):
        symbol.symbolLayer(level).setRenderingPass(level)


def single_renderer(symbol):
    """One symbol for the layer. Borders are drawn before every fill, so roads join at the crossings."""
    renderer = QgsSingleSymbolRenderer(symbol)
    renderer.setUsingSymbolLevels(any(layer.renderingPass() for layer in symbol.symbolLayers()))
    return renderer


def _icon(spec):
    """A school, a bus, a P: the drawing travels inside the style, so the map needs neither the plugin nor a file."""
    from .envirostyle.matching import contrast_ratio
    sign = spec['outline_color']
    if contrast_ratio(sign, spec['color']) < 3:          # a white sign on a pale plate would vanish
        sign = max(('#FFFFFF', '#1F2A2C'), key=lambda c: contrast_ratio(c, spec['color']))
    marker = QgsSvgMarkerSymbolLayer('base64:' + base64.b64encode(icon_svg(spec['shape']).encode('utf-8')).decode('ascii'), spec['size'])
    marker.setFillColor(QColor(spec['color']))
    marker.setStrokeColor(QColor(sign))
    return QgsMarkerSymbol([marker])


def symbol_from_spec(data):
    spec = normalize(data)
    xml = spec.get('native_xml')
    if xml:
        return symbol_from_xml(xml, spec['kind'])
    if spec['kind'] == 'point' and spec['shape'] in ICONS:
        symbol = _icon(spec)
    elif spec['kind'] == 'point':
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
        style = spec['line_style']
        rail = style == 'rail'
        symbol = QgsLineSymbol.createSimple({
            'line_color':spec['color'],
            'line_width':str(spec['width']),
            'line_width_unit':'MM',
            'line_style':'solid' if style in ('rail', 'cased', 'dual', 'ticks') else style,
        })
        if style in ('cased', 'dual') and symbol is not None:
            _case(symbol, spec)
        if style == 'ticks' and symbol is not None:
            sleepers = QgsHashedLineSymbolLayer(True, 2.6)
            sleepers.setSubSymbol(QgsLineSymbol.createSimple({
                'line_color':spec['color'], 'line_width':str(round(spec['width'] * 0.8, 3)), 'capstyle':'flat'}))
            sleepers.setHashLength(round(spec['width'] * 3.6, 3))
            symbol.appendSymbolLayer(sleepers)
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
    return single_renderer(symbol_from_spec(spec))
