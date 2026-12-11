"""Map + legend sheet for the Studio's Legend section.

One temporary QGIS Print Layout is the single source of truth: the Studio
shows it as a preview, and the very same layout is saved (PNG, PDF or SVG,
one file), copied to the clipboard, or added to the project as an editable
layout. What you see is what you save.

Nothing here changes layers or styles. Only ``add_sheet_to_project`` changes
the project, and only when the user asks for it.
"""
from __future__ import annotations

from pathlib import Path

from qgis.core import (
    QgsFillSymbol, QgsLayoutExporter, QgsLayoutItemLegend, QgsLayoutItemMap, QgsLayoutPoint,
    QgsLayoutSize, QgsLayoutUtils, QgsLegendRenderer, QgsLegendStyle, QgsPrintLayout, QgsProject,
)
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QColor

POSITIONS = ('right', 'below', 'legend')
BACKGROUNDS = {'light': ('#ffffff', '#1f2328'), 'dark': ('#1f2328', '#f2f2ef')}
MARGIN = 10.0          # mm, around the page content
GAP = 8.0              # mm, between map and legend
A4_LONG, A4_SHORT = 297.0, 210.0


def default_options():
    # scale: None follows the given extent, a number prints the map at 1:scale around its centre.
    # visible_only: the legend lists only layers drawn at the map's scale (QGIS keeps it in
    # sync in the print layout when the scale changes).
    return {'title': 'Legend', 'columns': 1, 'position': 'right', 'background': 'light',
            'scale': None, 'visible_only': True}


def _visible_at(layer, scale):
    return not scale or not layer.hasScaleBasedVisibility() or layer.isInScaleRange(scale)


def _fill(legend, layers):
    root = legend.model().rootGroup()
    root.removeAllChildren()
    for layer in layers:
        root.addLayer(layer)


def _text_style(legend, color):
    """Text colour for the background, and a title that reads as a title."""
    styles = [QgsLegendStyle.Style.Title, QgsLegendStyle.Style.Group,
              QgsLegendStyle.Style.Subgroup, QgsLegendStyle.Style.SymbolLabel]
    for style in styles:
        rstyle = legend.rstyle(style)
        fmt = rstyle.textFormat()
        fmt.setColor(QColor(color))
        if style == QgsLegendStyle.Style.Title:
            fmt.setSize(18)
        rstyle.setTextFormat(fmt)


def _measure(layout, legend):
    """Legend size in mm before anything is drawn.

    QgsLayoutItemLegend reports 0 x 0 until its first paint, so ask the legend
    renderer directly, with the legend's own settings.
    """
    legend.updateLegend()
    context = QgsLayoutUtils.createRenderContextForLayout(layout, None)
    renderer = QgsLegendRenderer(legend.model(), legend.legendSettings())
    size = renderer.minimumSize(context)
    return float(size.width()) + 1.0, float(size.height()) + 1.0


def _manual(legend):
    from qgis.core import Qgis
    if hasattr(legend, 'setSyncMode') and hasattr(Qgis, 'LegendSyncMode'):
        legend.setSyncMode(Qgis.LegendSyncMode.Manual)
    else:
        legend.setAutoUpdateModel(False)


def build_sheet(project, map_layers, legend_layers, extent, crs, options=None, *, name='EnviroStyle | Legend'):
    """Return a QgsPrintLayout with the map and its legend (not added to the project).

    map_layers: layers drawn in the map, top first (as in the QGIS canvas).
    legend_layers: the subset listed in the legend, in the same order.
    position: 'right' (map with the legend beside it), 'below', or 'legend' (legend only).
    """
    opts = dict(default_options(), **(options or {}))
    position = opts['position'] if opts['position'] in POSITIONS else 'right'
    paper, ink = BACKGROUNDS.get(opts['background'], BACKGROUNDS['light'])
    map_layers = [lyr for lyr in map_layers if lyr is not None and lyr.isValid()]
    legend_layers = [lyr for lyr in legend_layers if lyr is not None and lyr.isValid()]
    if position == 'legend' and opts['visible_only']:
        legend_layers = [lyr for lyr in legend_layers if _visible_at(lyr, opts['scale'])]
    if not legend_layers and position == 'legend':
        raise ValueError('Nessun layer da mettere in legenda.')
    if not map_layers and position != 'legend':
        raise ValueError('Nessun layer visibile nella mappa.')

    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName(name)
    page = layout.pageCollection().page(0)
    page.setPageStyleSymbol(QgsFillSymbol.createSimple(
        {'color': paper, 'outline_style': 'no'}))

    legend = QgsLayoutItemLegend(layout)
    layout.addLayoutItem(legend)
    legend.setTitle(str(opts['title']).strip())
    _manual(legend)
    _fill(legend, legend_layers)
    legend.setColumnCount(max(1, min(4, int(opts['columns']))))
    legend.setSplitLayer(True)
    legend.setEqualColumnWidth(False)
    legend.setSymbolWidth(8)
    legend.setSymbolHeight(4.5)
    legend.setBoxSpace(0)
    legend.setColumnSpace(6)
    legend.setBackgroundEnabled(False)
    legend.setFrameEnabled(False)
    _text_style(legend, ink)
    legend.setResizeToContents(True)
    lw, lh = _measure(layout, legend)
    legend.attemptResize(QgsLayoutSize(lw, lh))
    if not legend_layers:
        lw = lh = 0.0
        legend.setVisible(False)

    if position == 'legend':
        page.setPageSize(QgsLayoutSize(max(60.0, lw + 2 * MARGIN), max(40.0, lh + 2 * MARGIN)))
        legend.attemptMove(QgsLayoutPoint(MARGIN, MARGIN))
        return layout

    item = QgsLayoutItemMap(layout)
    layout.addLayoutItem(item)
    item.setCrs(crs)
    item.setLayers(map_layers)
    item.setKeepLayerSet(True)
    item.setFrameEnabled(False)
    if position == 'right':
        width, height = A4_LONG, max(A4_SHORT, lh + 2 * MARGIN)
        legend_w = lw + GAP if lw else 0.0
        map_w, map_h = width - 2 * MARGIN - legend_w, height - 2 * MARGIN
        if map_w < 120.0:            # very wide legend: widen the page instead of a tiny map
            width += 120.0 - map_w
            map_w = 120.0
        map_x, map_y = MARGIN, MARGIN
        legend_x, legend_y = MARGIN + map_w + GAP, MARGIN
    else:   # below
        width = max(A4_SHORT, lw + 2 * MARGIN)
        map_w = width - 2 * MARGIN
        map_h = map_w * 0.78
        height = map_h + 2 * MARGIN + (lh + GAP if lh else 0.0)
        map_x, map_y = MARGIN, MARGIN
        legend_x, legend_y = MARGIN, MARGIN + map_h + GAP
    page.setPageSize(QgsLayoutSize(width, height))
    item.attemptMove(QgsLayoutPoint(map_x, map_y))
    item.attemptResize(QgsLayoutSize(map_w, map_h))
    item.zoomToExtent(extent)
    if opts['scale']:
        item.setScale(float(opts['scale']))
    legend.setLinkedMap(item)
    if opts['visible_only']:
        legend.setLegendFilterByMapEnabled(True)
        shown = [lyr for lyr in legend_layers if _visible_at(lyr, item.scale())]
        if shown != legend_layers:
            # measure what is really listed, so the page fits it
            _fill(legend, shown)
            lw, lh = _measure(layout, legend) if shown else (0.0, 0.0)
            legend.attemptResize(QgsLayoutSize(max(lw, 1.0), max(lh, 1.0)))
            legend.setVisible(bool(shown))
            if position == 'below':
                page.setPageSize(QgsLayoutSize(width, map_h + 2 * MARGIN + (lh + GAP if lh else 0.0)))
    legend.attemptMove(QgsLayoutPoint(legend_x, legend_y))
    return layout


def render_image(layout, max_width_px=900, max_height_px=700):
    """The first page as a QImage that fits the given box (for the Studio preview)."""
    page = layout.pageCollection().page(0).pageSize()
    w_mm, h_mm = float(page.width()), float(page.height())
    scale = min(max_width_px / w_mm, max_height_px / h_mm, 4.0)   # 4 px/mm: a small legend stays small
    size = QSize(max(1, int(w_mm * scale)), max(1, int(h_mm * scale)))
    return QgsLayoutExporter(layout).renderPageToImage(0, size)


def clipboard_image(layout, dpi=200):
    return QgsLayoutExporter(layout).renderPageToImage(0, QSize(), dpi)


def save_sheet(layout, path, dpi=200):
    """Save to one file; the format follows the extension (.png, .pdf, .svg)."""
    target = Path(path)
    ext = target.suffix.lower().lstrip('.')
    exporter = QgsLayoutExporter(layout)
    if ext == 'png':
        settings = QgsLayoutExporter.ImageExportSettings()
        settings.dpi = dpi
        code = exporter.exportToImage(str(target), settings)
    elif ext == 'pdf':
        settings = QgsLayoutExporter.PdfExportSettings()
        settings.dpi = dpi
        code = exporter.exportToPdf(str(target), settings)
    elif ext == 'svg':
        code = exporter.exportToSvg(str(target), QgsLayoutExporter.SvgExportSettings())
    else:
        raise ValueError('Formato non supportato: ' + (ext or '?'))
    if code != QgsLayoutExporter.ExportResult.Success or not target.is_file() or not target.stat().st_size:
        raise RuntimeError(exporter.errorMessage() or f'{ext.upper()}: esportazione non riuscita')
    return target


def add_sheet_to_project(layout, base_name):
    """Add the layout to the project under a unique name; a deliberate project change."""
    project = layout.project() or QgsProject.instance()
    names = {existing.name() for existing in project.layoutManager().layouts()}
    name, number = base_name, 2
    while name in names:
        name = f'{base_name} ({number})'
        number += 1
    layout.setName(name)
    if not project.layoutManager().addLayout(layout):
        raise RuntimeError('Impossibile aggiungere il layout al progetto QGIS.')
    return layout
