"""QGIS native symbol bridge for Universal Symbol Studio.

The full QGIS symbol XML is stored for advanced editor creations, preserving
symbol layers and data-defined effects, not only the visible HEX swatch.
"""
from __future__ import annotations

import base64
import re

from qgis.PyQt.QtXml import QDomDocument
from qgis.core import (
    Qgis, QgsFillSymbol, QgsFontMarkerSymbolLayer, QgsHashedLineSymbolLayer, QgsLinePatternFillSymbolLayer, QgsLineSymbol, QgsMarkerLineSymbolLayer, QgsMarkerSymbol,
    QgsPointPatternFillSymbolLayer, QgsProperty, QgsReadWriteContext, QgsSimpleMarkerSymbolLayer, QgsSimpleLineSymbolLayer, QgsSingleSymbolRenderer, QgsSymbolLayerUtils,
    QgsSvgMarkerSymbolLayer, QgsVectorLayer, QgsWkbTypes,
)
from qgis.PyQt.QtGui import QColor

from .symbol_studio_core import ICONS, ONE_SIDED, OWN_ICON, SIGNED, bedding_fields, icon_svg, looking_field, normalize, sign_svg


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


def numeric_fields(layer):
    return [f.name() for f in layer.fields() if f.isNumeric()] if isinstance(layer, QgsVectorLayer) else []


def _svg(text, size, fill, stroke='#FFFFFF'):
    marker = QgsSvgMarkerSymbolLayer('base64:' + base64.b64encode(text.encode('utf-8')).decode('ascii'), size)
    marker.setFillColor(QColor(fill))
    marker.setStrokeColor(QColor(stroke))
    return marker


def _mark(name, size, color, angle=0, stroke=0.0):
    """A simple marker, which map servers can draw too."""
    marker = QgsSimpleMarkerSymbolLayer.create({'name':name, 'size':str(round(size, 3)), 'color':color, 'outline_color':color,
                                                'outline_width':str(round(stroke, 3)), 'angle':str(angle), 'joinstyle':'miter'})
    return marker


def _along(symbol, marker, interval, offset=0.0, place=None):
    """The marker repeated along the line, turning with it; a positive offset is the right side of the line.
    place: only there (an end, the middle) instead of at every interval."""
    row = QgsMarkerLineSymbolLayer(True, interval)
    row.setSubSymbol(QgsMarkerSymbol([marker]))
    row.setOffset(offset)
    if place is None:
        row.setOffsetAlongLine(interval / 4)        # the first sign on the line, not before it
    else:
        row.setPlacements(place)
    symbol.appendSymbolLayer(row)


def _signs_on_line(symbol, spec):
    style, color, width = spec['line_style'], spec['color'], spec['width']
    side = -1 if style.endswith(' left') else 1
    style = style.replace(' left', '')
    if style == 'barbs':                                  # sparse bars on the side that went down
        long = 1.1 + width
        _along(symbol, _mark('line', long, color, stroke=width * 0.9), 5.0, side * long / 2)
    elif style == 'teeth':                                # triangles on the side that rode over the other
        tooth = 1.5 + width
        _along(symbol, _mark('triangle', tooth, color, 180 if side > 0 else 0), 5.0, side * (tooth / 2 + width * 0.3))
    elif style == 'comb':                                 # dense hachures pointing down the slope
        long = 1.0 + width
        _along(symbol, _mark('line', long, color, stroke=width * 0.6), 1.3, side * long / 2)
    elif style in ('dextral', 'sinistral'):
        _along(symbol, _svg(sign_svg(style), 5.2 + width, color), 10, place=Qgis.MarkerLinePlacement.CentralPoint)
    elif style == 'arrows':
        _along(symbol, _mark('filled_arrowhead', 1.6 + 2.0 * width, color), 9.0)
    elif style == 'section':                              # at both ends, an arrow towards the side one looks at
        for place in (Qgis.MarkerLinePlacement.FirstVertex, Qgis.MarkerLinePlacement.LastVertex):
            for marker, offset in ((_mark('line', 2.6, color, stroke=width * 1.6), 1.3), (_mark('filled_arrowhead', 2.2, color, 90), 3.4)):
                _along(symbol, marker, 10, offset, place)
    elif style == 'push':                                 # short arrows away from the line: where the coast is going
        long = 2.2 + width
        _along(symbol, _mark('arrow', long, color, 180 if side > 0 else 0), 5.0, side * long / 2)
    elif style in SIGN_ALONG:
        sign, size, apart = SIGN_ALONG[style]
        _along(symbol, _svg(sign_svg(sign), size + width, color), apart)
    elif style == 'view':                                 # from here to there
        for angle, place in ((180, Qgis.MarkerLinePlacement.FirstVertex), (0, Qgis.MarkerLinePlacement.LastVertex)):
            _along(symbol, _mark('filled_arrowhead', 2.4, color, angle), 10, place=place)
    elif style == 'front':                                # a shop beside the other
        _along(symbol, _mark('diamond', 1.7 + width, color), 2.4)
    elif style == 'greenway':
        _along(symbol, _mark('circle', 1.6 + width, color), 5.5)
    elif style == 'pluses':
        _along(symbol, _mark('cross', 1.4 + width, color, stroke=width), 3.2)
    elif style == 'crosses':
        _along(symbol, _mark('cross2', 1.3 + width, color, stroke=width), 3.4)
    elif style == 'transect':                             # the stops of the survey, a dot at both ends
        _along(symbol, _mark('line', 1.6 + width, color, stroke=width), 3.0)
        for place in (Qgis.MarkerLinePlacement.FirstVertex, Qgis.MarkerLinePlacement.LastVertex):
            _along(symbol, _mark('circle', 1.6 + width, color), 10, place=place)
    elif style == 'pipe':                                 # joints
        ring = _mark('circle', 1.2 + width, color, stroke=width * 0.8)
        ring.setColor(QColor('#FFFFFF'))
        _along(symbol, ring, 5.0)
    elif style == 'blocks':                               # a row of boulders
        _along(symbol, _mark('pentagon', 1.5 + width, color), 1.9)
    elif style == 'hedge':                                # round crowns, one after the other
        _along(symbol, _mark('circle', 1.2 + width, color), 2.0)
    elif style in ('bank', 'stones', 'double dash', 'lane', 'planned', 'tracks'):      # two edges: a levee, a wall seen from above, a road that is no longer there
        gap, long = 0.55, 0.9
        symbol.symbolLayer(0).setOffset(gap)
        other = symbol.symbolLayer(0).clone()
        other.setOffset(-gap)
        symbol.appendSymbolLayer(other)
        if style == 'bank':
            for sign in (1, -1):                          # the slopes, outside
                _along(symbol, _mark('line', long, color, stroke=width * 0.8), 1.5, sign * (gap + long / 2))
        elif style == 'planned':                          # a veil of the same colour between the edges
            veil = QColor(color)
            veil.setAlpha(70)
            symbol.insertSymbolLayer(0, QgsSimpleLineSymbolLayer(veil, 2 * gap))
        elif style == 'lane':
            _along(symbol, _mark('filled_arrowhead', 1.5, color), 9.0)
        elif style == 'stones':                           # the joints, inside
            _along(symbol, _mark('line', 2 * gap, color, stroke=width * 0.9), 1.7)


# signs repeated along a line: name, size, distance in mm
SIGN_ALONG = {'paws':('paw', 2.6, 8.0), 'cable':('cable', 3.0, 7.0), 'boots':('boots', 2.6, 8.0), 'horseshoe':('horseshoe', 2.1, 7.5), 'grapes':('vine', 2.3, 8.0),
              'paddle':('paddle', 2.3, 7.5), 'gondola':('gondola', 2.6, 9.0)}
SIGNED_LINES = (*SIGN_ALONG, 'dextral', 'sinistral', 'arrows', 'section', 'bank', 'hedge', 'stones', 'double dash', 'crosses', 'transect',
                'pipe', 'blocks', 'lane', 'planned', 'view', 'front', 'greenway', 'pluses', 'tracks')
# side of the sign, distance across and down, in mm
SPACING = {'waves':(2.6, 5.6, 4.2), 'flames':(2.1, 5.6, 4.2), 'vine':(2.0, 4.4, 3.4), 'olive':(2.2, 4.8, 3.8), 'rice':(2.0, 4.6, 3.4),
           'grass':(1.7, 4.4, 3.2), 'drops':(1.5, 5.0, 3.8), 'shards':(2.2, 4.8, 3.8), 'bricks':(3.0, 3.0, 3.0), 'grave':(1.9, 4.6, 3.6),
           'amphora':(1.9, 4.8, 3.8), 'leaf':(1.9, 4.8, 3.8), 'flower':(1.8, 4.8, 3.8), 'dune':(2.5, 5.4, 3.8), 'mud':(2.0, 3.8, 3.0),
           'rocks':(2.3, 4.8, 3.6), 'pebbles':(2.3, 4.6, 3.6), 'seagrass':(2.2, 4.4, 3.6), 'coral':(2.0, 4.6, 3.8), 'fish':(2.4, 5.4, 3.8),
           'no_anchor':(3.2, 6.8, 5.4), 'houses':(2.6, 5.6, 4.2), 'temple':(2.0, 5.0, 4.0),
           'factory':(2.2, 5.0, 4.0), 'bag':(1.9, 4.8, 3.8), 'landscape':(2.5, 5.6, 4.0), 'renew':(2.3, 5.4, 4.2), 'no_build':(2.9, 6.2, 5.0),
           'snow':(2.4, 5.2, 4.0), 'umbrella':(2.3, 5.0, 3.9), 'tent':(2.1, 5.0, 3.8), 'compass':(2.0, 5.2, 4.0)}


def _lines(symbol, color, angle, distance, width):
    lines = QgsLinePatternFillSymbolLayer()
    lines.setLineAngle(angle)
    lines.setDistance(distance)
    lines.setSubSymbol(QgsLineSymbol.createSimple({'line_color':color, 'line_width':str(width), 'line_width_unit':'MM'}))
    symbol.appendSymbolLayer(lines)


def _pattern(symbol, spec):
    """Signs over the fill, in the colour of the border: debris, waves, flames; or a hatch in the colour of the area."""
    style, color = spec['fill_style'], spec['outline_color']
    if style == 'hatch':
        veil = QColor(spec['color'])
        veil.setAlpha(60)
        symbol.symbolLayer(0).setFillColor(veil)
        return _lines(symbol, spec['color'], 45, 1.5, 0.45)
    if style == 'furrows':
        return _lines(symbol, color, 20, 1.7, 0.16)
    if style == 'wide':
        return _lines(symbol, color, 45, 3.2, 0.22)
    if style == 'grid':
        _lines(symbol, color, 0, 1.6, 0.14)
        return _lines(symbol, color, 90, 1.6, 0.14)
    if style == 'debris':
        marker, dx, dy = _mark('triangle', 1.2, color), 4.2, 3.4
    elif style == 'dots':
        marker, dx, dy = _mark('circle', 0.45, color), 1.9, 1.6
    elif style == 'orchard':                              # crowns seen from above, planted in a square
        marker, dx, dy = _mark('circle', 1.3, color), 3.0, 3.0
    else:
        size, dx, dy = SPACING[style]
        marker = _svg(sign_svg(style), size, color)
    pattern = QgsPointPatternFillSymbolLayer()
    pattern.setDistanceX(dx)
    pattern.setDistanceY(dy)
    if style not in ('orchard', 'bricks'):
        pattern.setDisplacementX(dx / 2)
    drawn = [marker]
    if style in ('no_anchor', 'no_build'):                              # struck through, with a gap of the colour of the area on both sides of the bar
        gap = 0.75 if style == 'no_anchor' else 0.5
        drawn += [_mark('line', size * 1.25, spec['color'], 45, gap), _mark('line', size * 1.25, color, 45, 0.26)]
    pattern.setSubSymbol(QgsMarkerSymbol(drawn))
    symbol.appendSymbolLayer(pattern)


def _bedding(symbol, spec, fields):
    """Turn strike and dip with the fields of the layer and write the angle beside the short side."""
    from .cartography_qgis import _prop
    direction, turn, dip = bedding_fields(fields)
    if direction is None:
        return
    quoted = '"' + direction.replace('"', '""') + '"'
    angle = f'({quoted} + {turn}) % 360' if turn else quoted
    symbol.symbolLayer(0).setDataDefinedProperty(_prop('Angle'), QgsProperty.fromExpression(angle))
    if dip is None:
        return
    number = QgsFontMarkerSymbolLayer('Arial', '0', spec['size'] * 0.46, QColor(spec['color']))
    far = round(spec['size'] * 0.62, 2)
    number.setDataDefinedProperty(_prop('Character'), QgsProperty.fromExpression(
        'coalesce(to_string(round("' + dip.replace('"', '""') + '")), \'\')'))
    number.setDataDefinedProperty(_prop('Offset'), QgsProperty.fromExpression(
        f"to_string({far} * sin(radians(coalesce({angle}, 0)))) || ',' || to_string(-{far} * cos(radians(coalesce({angle}, 0))))"))
    symbol.appendSymbolLayer(number)


def _icon(spec):
    """A school, a bus, a P: the drawing travels inside the style, so the map needs neither the plugin nor a file."""
    from .envirostyle.matching import contrast_ratio
    sign = spec['outline_color']
    if contrast_ratio(sign, spec['color']) < 3:          # a white sign on a pale plate would vanish
        sign = max(('#FFFFFF', '#1F2A2C'), key=lambda c: contrast_ratio(c, spec['color']))
    drawing = spec['svg'] if spec['shape'] == OWN_ICON else icon_svg(spec['shape'])
    return QgsMarkerSymbol([_svg(drawing, spec['size'], spec['color'], sign)])


def spec_from_svg(path):
    """(symbol of Symbol Studio, what was left out) for an SVG file of the user; ValueError when it cannot be a symbol."""
    from pathlib import Path
    from .svg_import import MAX_FILE, framed, read_svg
    path = Path(path)
    if path.stat().st_size > MAX_FILE:
        raise ValueError('Il file SVG è troppo grande.')
    drawing = read_svg(path.read_bytes(), lambda name: QColor(name).name() if QColor(name).isValid() else None)
    box = _drawn_part(drawing['svg'], drawing['box'])
    name = re.sub(r'[\W_]+', ' ', path.stem).strip()[:96] or 'SVG'
    return {'name': name[:1].upper() + name[1:], 'kind': 'point', 'category': 'My Symbols', 'shape': OWN_ICON, 'size': 5.0,
            'color': drawing['color'], 'outline_color': drawing['outline_color'], 'svg': framed(box, drawing['body'])}, drawing['left_out']


def _drawn_part(svg, box, side=200):
    """The frame of what is really drawn: an icon in the corner of an A4 page would be a dot on the map."""
    from qgis.PyQt.QtCore import QByteArray, QRectF
    from qgis.PyQt.QtGui import QImage, QPainter
    from qgis.PyQt.QtSvg import QSvgRenderer
    x, y, w, h = box
    renderer = QSvgRenderer(QByteArray(re.sub(r'param\(\w+\) ', '', svg).encode('utf-8')))
    scale = side / max(w, h)
    image = QImage(max(1, round(w * scale)), max(1, round(h * scale)), QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    renderer.render(painter, QRectF(0, 0, w * scale, h * scale))
    painter.end()
    drawn = [(i, j) for j in range(image.height()) for i in range(image.width()) if image.pixelColor(i, j).alpha() > 8]
    if not drawn:
        raise ValueError('Il disegno è vuoto o fuori dalla pagina.')
    left, right = min(i for i, _j in drawn), max(i for i, _j in drawn) + 1
    top, bottom = min(j for _i, j in drawn), max(j for _i, j in drawn) + 1
    if max(right - left, bottom - top) > .75 * side:          # the margins of a well made icon are left as they are
        return box
    return [x + (left - 2) / scale, y + (top - 2) / scale, (right - left + 4) / scale, (bottom - top + 4) / scale]


def symbol_from_spec(data, fields=()):
    """The QGIS symbol. fields: the number fields of the layer, for the symbols that turn with the data."""
    spec = normalize(data)
    xml = spec.get('native_xml')
    if xml:
        return symbol_from_xml(xml, spec['kind'])
    if spec['kind'] == 'point' and (spec['shape'] in ICONS or spec['shape'] == OWN_ICON):
        symbol = _icon(spec)
        if spec['shape'] == 'icon_bedding':
            _bedding(symbol, spec, fields)
        elif spec['shape'] == 'icon_view' and looking_field(fields):
            from .cartography_qgis import _prop
            name = looking_field(fields).replace('"', '""')
            symbol.symbolLayer(0).setDataDefinedProperty(_prop('Angle'), QgsProperty.fromExpression(f'"{name}"'))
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
            'line_style':style if style in ('dash', 'dot', 'dash dot') else {'section':'dash dot', 'double dash':'dash', 'lane':'dash', 'paws':'dash',
                                                                                               'planned':'dash', 'view':'dot', 'greenway':'dash', 'boots':'dash', 'horseshoe':'dash'}.get(style, 'solid'),
        })
        if symbol is not None and (style.replace(' left', '') in ONE_SIDED or style in SIGNED_LINES):
            _signs_on_line(symbol, spec)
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
        signs = spec['fill_style'] in SIGNED
        symbol = QgsFillSymbol.createSimple({
            'color':spec['color'],
            'outline_color':spec['outline_color'],
            'outline_width':str(spec['outline_width']),
            'outline_width_unit':'MM',
            'outline_style':'solid',
            'style':'solid' if signs else spec['fill_style'],
        })
        if signs and symbol is not None:
            _pattern(symbol, spec)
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


def renderer_for(spec, fields=()):
    return single_renderer(symbol_from_spec(spec, fields))
