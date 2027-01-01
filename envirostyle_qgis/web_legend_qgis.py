"""Web package: SLD and QML styles with the scale rules, and a web legend
that follows the zoom of Leaflet, OpenLayers or MapLibre.

The legend data are read from the real QGIS renderers (labels, symbols and
per-rule scales) and the layers' own scale visibility, so GeoServer, the QGIS
project and the web legend agree. Nothing is uploaded; layers are not changed.
"""
from __future__ import annotations

import base64
import json
import re
import shutil
from pathlib import Path

from qgis.core import QgsLayerTreeLayer, QgsSymbolLayerUtils, QgsVectorLayer
from qgis.PyQt.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt

ASSETS = Path(__file__).with_name('web_legend')
ICON_SIZE = QSize(64, 32)        # drawn at 2x, shown at 32 x 16 px


def _slug(value):
    return re.sub(r'[^a-zA-Z0-9._-]+', '_', str(value)).strip('._-')[:64] or 'layer'


def _png_data_uri(image):
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, 'PNG')
    buffer.close()
    return 'data:image/png;base64,' + base64.b64encode(bytes(data)).decode('ascii')


def _denominator(value):
    return float(value) if value and value > 0 else None


def _zoom(scale):
    from .envirostyle.scale_rules import zoom_for_scale
    return round(zoom_for_scale(scale), 2) if scale else None


def layer_rule(layer):
    """The layer's own scale range in OGC terms (SLD Min/MaxScaleDenominator)."""
    if not layer.hasScaleBasedVisibility():
        return None, None
    # QGIS: minimumScale is the zoomed-out limit (largest denominator)
    return _denominator(layer.minimumScale()), _denominator(layer.maximumScale())


def legend_items(layer):
    """[{label, icon, max_scale_denominator, min_scale_denominator}] for one layer."""
    items = []
    renderer = layer.renderer() if isinstance(layer, QgsVectorLayer) else None
    if renderer is not None:
        for item in renderer.legendSymbolItems():
            symbol = item.symbol()
            if symbol is None:
                continue
            pixmap = QgsSymbolLayerUtils.symbolPreviewPixmap(symbol, ICON_SIZE, 4)
            items.append({'label': item.label() or '',
                          'icon': _png_data_uri(pixmap.toImage()),
                          'max_scale_denominator': _denominator(item.scaleMaxDenom()),
                          'min_scale_denominator': _denominator(item.scaleMinDenom())})
        if items:
            return items
    # rasters and anything else: the layer's own QGIS legend nodes
    node = QgsLayerTreeLayer(layer)
    for legend_node in layer.legend().createLayerTreeModelLegendNodes(node) if layer.legend() else []:
        decoration = legend_node.data(Qt.ItemDataRole.DecorationRole)
        image = None
        if hasattr(decoration, 'pixmap'):
            image = decoration.pixmap(ICON_SIZE).toImage()
        elif hasattr(decoration, 'toImage'):
            image = decoration.toImage()
        if image is None or image.isNull():
            continue
        items.append({'label': str(legend_node.data(Qt.ItemDataRole.DisplayRole) or ''),
                      'icon': _png_data_uri(image),
                      'max_scale_denominator': None, 'min_scale_denominator': None})
    return items


def legend_data(layers, title, labels=None):
    """The dictionary written to legend.json / legend-data.js."""
    out = []
    for layer in layers:
        max_scale, min_scale = layer_rule(layer)
        items = legend_items(layer)
        if not items:
            continue
        from .envirostyle.scale_rules import rule_from_stored
        from .legend_names_qgis import legend_name
        out.append({'id': layer.id(), 'name': layer.name(), 'title': legend_name(layer),
                    'max_scale_denominator': max_scale, 'min_scale_denominator': min_scale,
                    # the scale chosen in the Studio (1:25 000), for people; the denominators are for machines
                    'visible_down_to': rule_from_stored(max_scale),
                    'minzoom': _zoom(max_scale), 'maxzoom': _zoom(min_scale),
                    'items': items})
    return {'format': 'envirostyle-web-legend/1', 'title': title, 'labels': dict(labels or {}),
            'scale_rule': 'visible while min_scale_denominator <= scale < max_scale_denominator',
            'layers': out}


def _unique_folder(parent, name):
    target = Path(parent) / name
    number = 2
    while target.exists():
        target = Path(parent) / f'{name}_{number}'
        number += 1
    return target


# symbol layers that SLD can describe; the others (shapeburst, gradient, raster
# fills, geometry generators...) are replaced by a plain fill of the same colour
SLD_FRIENDLY = {'SimpleFill', 'SimpleLine', 'SimpleMarker', 'SvgMarker', 'FontMarker', 'MarkerLine',
                'LinePatternFill', 'PointPatternFill', 'SVGFill', 'CentroidFill'}


def _sld_can_draw(part):
    """An icon inside the style ("base64:...") is not an address a map server can open."""
    if part.layerType() not in SLD_FRIENDLY or (part.layerType() == 'SvgMarker' and str(part.properties().get('name', '')).startswith('base64:')):
        return False
    if part.layerType() == 'FontMarker' and part.dataDefinedProperties().hasActiveProperties():
        return False                     # a number read from the data would become a fixed letter
    inner = part.subSymbol()
    return inner is None or all(_sld_can_draw(p) for p in inner.symbolLayers())


def _marker_size(symbol):
    """The size of a point symbol, read from its properties.

    Not symbol.size(): PyQGIS may hand back an old wrapper of another class when QGIS reuses the
    memory of a deleted symbol, and then the methods of the real class are missing."""
    return max((float(sl.properties().get('size') or 0) for sl in symbol.symbolLayers()), default=0) or 2


def sld_friendly_copy(layer):
    """A copy of the layer whose symbols SLD can express, or None when nothing changes."""
    from qgis.core import Qgis, QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol, QgsSimpleFillSymbolLayer
    from qgis.PyQt.QtCore import Qt
    renderer = layer.renderer() if hasattr(layer, 'renderer') else None
    if renderer is None or not hasattr(renderer, 'legendSymbolItems'):
        return None
    clone = layer.clone()
    changed = False
    for item in clone.renderer().legendSymbolItems():
        symbol = item.symbol()
        if symbol is None:
            continue
        kept = [sl.clone() for sl in symbol.symbolLayers() if _sld_can_draw(sl)]
        if len(kept) == symbol.symbolLayerCount():
            continue
        changed = True
        if symbol.type() == Qgis.SymbolType.Fill:
            new = QgsFillSymbol.createSimple({'color': symbol.color().name(), 'outline_style': 'no'})
        elif symbol.type() == Qgis.SymbolType.Line:
            new = QgsLineSymbol.createSimple({'color': symbol.color().name()})
        else:
            new = QgsMarkerSymbol.createSimple({'color': symbol.color().name(), 'outline_color': '#ffffff', 'size': str(_marker_size(symbol))})
        if kept:
            new.deleteSymbolLayer(0)
            if symbol.type() == Qgis.SymbolType.Fill and not any(isinstance(sl, QgsSimpleFillSymbolLayer) for sl in kept):
                base = QgsSimpleFillSymbolLayer(symbol.color())
                base.setStrokeStyle(Qt.PenStyle.NoPen)
                kept.insert(0, base)
            for sl in kept:
                new.appendSymbolLayer(sl)
        new.setOpacity(symbol.opacity())
        clone.renderer().setLegendSymbolItem(item.ruleKey(), new)
    return clone if changed else None


def export_web_package(parent_dir, layers, *, title, labels=None, folder_name='envirostyle_web'):
    """Write the package into a new folder inside parent_dir and return a summary."""
    parent = Path(parent_dir)
    if not parent.is_dir():
        raise ValueError('Cartella di destinazione inesistente.')
    layers = [layer for layer in layers if layer is not None and layer.isValid()]
    if not layers:
        raise ValueError('Non ci sono layer visibili validi nella mappa QGIS.')
    root = _unique_folder(parent, folder_name)
    (root / 'legend').mkdir(parents=True)
    (root / 'sld').mkdir()
    (root / 'qml').mkdir()
    warnings, sld_count, scaled = [], 0, 0
    for index, layer in enumerate(layers, start=1):
        stem = f'{index:02d}_{_slug(layer.name())}'
        for folder, method in (('qml', 'saveNamedStyle'), ('sld', 'saveSldStyle')):
            if not hasattr(layer, method):
                warnings.append(f'{layer.name()}: {folder.upper()} non supportato da questo layer.')
                continue
            path = root / folder / f'{stem}.{folder}'
            source = layer
            if folder == 'sld':
                simpler = sld_friendly_copy(layer)
                if simpler is not None:
                    source = simpler
                    warnings.append(f'{layer.name()}: SLD semplificato, con un riempimento pieno dello stesso '
                                    'colore al posto di sfumature o texture che SLD non descrive.')
            message, ok = getattr(source, method)(str(path))
            if not ok or not path.is_file():
                warnings.append(f'{layer.name()}: {folder.upper()} non esportato: {message}')
                continue
            if folder == 'sld':
                sld_count += 1
                if layer_rule(layer)[0] and 'MaxScaleDenominator' in path.read_text(encoding='utf-8'):
                    scaled += 1
    data = legend_data(layers, title, labels)
    text = json.dumps(data, ensure_ascii=False, indent=1)
    (root / 'legend' / 'legend.json').write_text(text, encoding='utf-8')
    (root / 'legend' / 'legend-data.js').write_text(
        '// EnviroStyle web legend data, exported from QGIS\nwindow.ENVIROSTYLE_LEGEND = ' + text + ';\n',
        encoding='utf-8')
    for name in ('envirostyle-legend.js', 'envirostyle-legend.css'):
        shutil.copyfile(ASSETS / name, root / 'legend' / name)
    for name in ('demo.html', 'README.md'):
        shutil.copyfile(ASSETS / name, root / name)
    return {'folder': str(root), 'layers': len(data['layers']), 'sld': sld_count,
            'sld_with_scales': scaled, 'warnings': warnings}
