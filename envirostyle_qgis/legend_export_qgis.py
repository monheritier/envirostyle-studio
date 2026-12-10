"""QGIS-native legend and interoperable WebGIS export for EnviroStyle.

The native legend is derived from the *current real QGIS renderers* (including
categorized, graduated, rule-based and raster entries). QML is lossless for
QGIS. SLD is a best-effort interchange format and can differ in GeoServer.
This module does not upload data or alter source layers. QGIS may still fetch existing WMS legend graphics from remote layers while rendering.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import tempfile
import zipfile

from qgis.core import (
    Qgis, QgsLayoutExporter, QgsLayoutItemLegend, QgsLayoutPoint,
    QgsLayoutSize, QgsPrintLayout, QgsProject,
)


def _slug(value):
    name = re.sub(r'[^a-zA-Z0-9._-]+', '_', str(value)).strip('._-')[:64]
    return name or 'layer'


def collect_visible_layers(canvas):
    """Use the map canvas's actual order/visibility, not hidden project nodes."""
    return [layer for layer in canvas.layers() if layer is not None and layer.isValid()]


def _set_manual_legend(legend):
    if hasattr(legend, 'setSyncMode') and hasattr(Qgis, 'LegendSyncMode'):
        legend.setSyncMode(Qgis.LegendSyncMode.Manual)
    else:
        legend.setAutoUpdateModel(False)


def build_native_legend(project, layers, title='Legenda', *, name='EnviroStyle | Legenda automatica'):
    """Construct an editable QGIS Print Layout with authentic QGIS legend.

    The caller decides if/when to add this layout to the project. Exports keep
    it temporary; creating the layout adds it to the layout manager explicitly.
    """
    actual = [layer for layer in layers if layer is not None and layer.isValid()]
    if not actual:
        raise ValueError('Nessun layer valido visibile per generare la legenda.')
    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName(name)
    legend = QgsLayoutItemLegend(layout)
    layout.addLayoutItem(legend)
    legend.setTitle(str(title).strip() or 'Legenda')
    _set_manual_legend(legend)
    root = legend.model().rootGroup()
    root.removeAllChildren()
    for layer in actual:
        root.addLayer(layer)
    legend.setSymbolWidth(8)
    legend.setSymbolHeight(4)
    legend.setBoxSpace(2)
    legend.setResizeToContents(True)
    legend.attemptMove(QgsLayoutPoint(8, 8))
    legend.refresh()
    legend.adjustBoxSize()
    # The page fits the actual legend, including long labels and raster ramps.
    # Do not silently crop large categorized legends into an A4 page.
    legend_size = legend.sizeWithUnits()
    width = max(105.0, float(legend_size.width()) + 19.0)
    height = max(85.0, float(legend_size.height()) + 19.0)
    page = layout.pageCollection().page(0)
    page.setPageSize(QgsLayoutSize(width, height))
    return layout


def _render_formats(layout, target_dir, requested=('png', 'svg', 'pdf')):
    exporter = QgsLayoutExporter(layout)
    result = {}
    errors = []
    for ext in requested:
        target = Path(target_dir) / ('legend.' + ext)
        if ext == 'png':
            settings = QgsLayoutExporter.ImageExportSettings()
            settings.dpi = 160
            code = exporter.exportToImage(str(target), settings)
        elif ext == 'svg':
            settings = QgsLayoutExporter.SvgExportSettings()
            code = exporter.exportToSvg(str(target), settings)
        elif ext == 'pdf':
            code = exporter.exportToPdf(str(target), QgsLayoutExporter.PdfExportSettings())
        else:
            raise ValueError('Unsupported export format: ' + ext)
        if int(code) == 0 and target.is_file() and target.stat().st_size:
            result[ext] = target
        else:
            errors.append(f'{ext.upper()}: esportazione QGIS non riuscita (codice {code})')
    return result, errors


def _save_style(layer, target, method):
    """Check QGIS's success flag, do not claim GeoServer compatibility blindly."""
    message, success = getattr(layer, method)(str(target))
    if not success or not target.exists() or not target.stat().st_size:
        raise RuntimeError(str(message) or f'{method} non riuscito')
    return target


def export_portable_bundle(output_zip, canvas, *, palette=None, title='Legenda EnviroStyle'):
    """Write SVG/PNG/PDF native legend, QML, SLD and honest warnings.

    Returns a structured summary. A partial failure for an unsupported SLD
    cannot hide the QML/legend export, and must be reported to the user.
    """
    visible = collect_visible_layers(canvas)
    if not visible:
        raise ValueError('Non ci sono layer visibili validi nella mappa QGIS.')
    dest = Path(output_zip)
    if dest.suffix.lower() != '.zip':
        raise ValueError('La destinazione deve avere estensione .zip')
    if not dest.parent.is_dir():
        raise ValueError('Cartella di destinazione inesistente.')
    dest_abs = dest.resolve()
    project = QgsProject.instance()
    warnings = []
    exported = []
    with tempfile.TemporaryDirectory(prefix='envirostyle_legend_') as scratch:
        root = Path(scratch)
        (root / 'styles' / 'qml').mkdir(parents=True)
        (root / 'styles' / 'sld').mkdir(parents=True)
        layout = build_native_legend(project, visible, title=title)
        images, format_errors = _render_formats(layout, root)
        warnings.extend(format_errors)
        if not images:
            raise RuntimeError('La legenda non e stata esportata in alcun formato: ' + '; '.join(format_errors))
        for index, layer in enumerate(visible, start=1):
            filename = f'{index:02d}_{_slug(layer.name())}'
            status = {'name': layer.name(), 'id': layer.id(), 'qml': None, 'sld': None}
            # Raster/wms/mesh may be unsupported, but still remain in native legend.
            for ext, method in (('qml', 'saveNamedStyle'), ('sld', 'saveSldStyle')):
                path = root / 'styles' / ext / (filename + '.' + ext)
                if not hasattr(layer, method):
                    warnings.append(f'{layer.name()}: formato {ext.upper()} non supportato da questo layer.')
                    continue
                try:
                    _save_style(layer, path, method)
                    status[ext] = path.relative_to(root).as_posix()
                except (RuntimeError, ValueError, OSError, TypeError) as exc:
                    warnings.append(f'{layer.name()}: {ext.upper()} non esportato: {exc}')
                    if path.exists():
                        path.unlink()
            exported.append(status)
        palette_summary = None
        if palette:
            palette_summary = {'name': str(palette.get('name', 'EnviroStyle')),
                               'map_roles': dict(palette.get('map_roles') or {})}
            (root / 'palette.json').write_text(
                json.dumps(palette_summary, indent=2, ensure_ascii=False), encoding='utf-8')
        manifest = {'format': 'envirostyle-webgis-export/1',
                    'legend_source': 'QGIS native QgsLayoutItemLegend',
                    'legend_exports': sorted(images), 'layers': exported,
                    'palette': palette_summary, 'warnings': warnings,
                    'transfers_source_geometries': False,
                    'uploads_to_server': False}
        (root / 'manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')
        (root / 'README_GEOSERVER.txt').write_text(
            'ENVIROSTYLE - QGIS LEGEND & WEBGIS PACKAGE\n'
            'legend.png/.svg/.pdf: static graphics rendered by the native QGIS legend.\n'
            'styles/qml/: full QGIS-native styles for reuse in QGIS.\n'
            'styles/sld/: best-effort SLD styles to upload in GeoServer Styles.\n'
            'To use in GeoServer: publish the dataset separately, upload its .sld,\n'
            'assign the uploaded style to the layer, verify actual rendering, then\n'
            'use WMS GetLegendGraphic for a DYNAMIC legend:\n'
            'https://YOUR-SERVER/geoserver/wms?SERVICE=WMS&REQUEST=GetLegendGraphic&VERSION=1.0.0&FORMAT=image/png&LAYER=workspace:layer\n'
            'SLD may differ from QGIS for expression-based, advanced or custom\n'
            'SVG symbols; PNG/SVG/PDF legend itself is not a GeoServer style.\n'
            'No data or geometry is exported or uploaded by this plugin.\n'
            'QGIS may access existing remote WMS layers while rendering the native legend.\n',
            encoding='utf-8')
        # Never leave a partial/invalid ZIP if the process fails mid-write.
        tmp_dest = dest.parent / (dest.name + '.partial')
        try:
            with zipfile.ZipFile(tmp_dest, 'w', compression=zipfile.ZIP_DEFLATED) as z:
                for file in sorted(root.rglob('*')):
                    if file.is_file():
                        z.write(file, file.relative_to(root).as_posix())
            if not zipfile.is_zipfile(tmp_dest):
                raise RuntimeError('Archivio ZIP non valido.')
            tmp_dest.replace(dest_abs)
        finally:
            if tmp_dest.exists():
                tmp_dest.unlink()
    return {'destination': str(dest_abs), 'layers': len(visible),
            'sld': sum(bool(row['sld']) for row in exported),
            'qml': sum(bool(row['qml']) for row in exported),
            'legend_exports': sorted(images), 'warnings': warnings}


def add_editable_legend_to_project(canvas, *, title='Legenda EnviroStyle',
                                   layout_name='EnviroStyle | Legenda automatica'):
    """Create a QGIS-native editable layout; a deliberate project mutation."""
    project = QgsProject.instance()
    layers = collect_visible_layers(canvas)
    names = {layout.name() for layout in project.layoutManager().layouts()}
    base = layout_name
    name = base
    number = 2
    while name in names:
        name = f'{base} ({number})'
        number += 1
    layout = build_native_legend(project, layers, title=title, name=name)
    if not project.layoutManager().addLayout(layout):
        raise RuntimeError('Impossibile aggiungere la legenda al progetto QGIS.')
    return layout
