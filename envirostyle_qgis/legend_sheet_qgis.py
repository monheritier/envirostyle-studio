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
    QgsVectorLayer,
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
    # source: data credit printed at the bottom; furniture: north arrow and scale bar.
    # grid: None, 'map' (coordinates of the map projection) or 'degrees'; areas: legend divided by subject.
    return {'grid': None, 'areas': False, 'title': 'Legend', 'columns': 0, 'position': 'right', 'background': 'light',
            'scale': None, 'visible_only': True, 'source': '', 'furniture': True}


# mm: a list taller than this gets another column, unless the legend would become wider than that
AUTO_HEIGHT = {'right': 125.0, 'below': 60.0, 'legend': 130.0}
AUTO_WIDTH = {'right': 110.0, 'below': 190.0, 'legend': 260.0}


def _visible_at(layer, scale):
    return not scale or not layer.hasScaleBasedVisibility() or layer.isInScaleRange(scale)


def legend_areas(layers, project=None):
    """[(title, [layers])]: the groups made in the QGIS layer panel; the other layers by what their name says."""
    from .archimap_qgis import theme_of
    from .envirostyle.sheet_tools import ORDER, TITLES, area_of
    from .i18n import tr
    root = (project or QgsProject.instance()).layerTreeRoot()
    own, found = {}, {}
    for layer in layers:
        node = root.findLayer(layer.id())
        parent = node.parent() if node is not None else None
        if parent is not None and parent != root and parent.name().strip():
            own.setdefault(parent.name().strip(), []).append(layer)
        else:
            role = theme_of(layer) if isinstance(layer, QgsVectorLayer) else None
            found.setdefault(area_of(layer.name(), role), []).append(layer)
    for key in ORDER:
        if key in found:            # a group with the same name takes them in
            own.setdefault(tr(TITLES[key]), []).extend(found[key])
    return list(own.items())


def _fill(legend, layers, areas=False):
    root = legend.model().rootGroup()
    root.removeAllChildren()
    if areas:
        for title, members in legend_areas(layers):
            group = root.addGroup(title)
            for layer in members:
                group.addLayer(layer)
    else:
        for layer in layers:
            root.addLayer(layer)
    from .legend_names_qgis import apply_to_legend
    apply_to_legend(legend)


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
        elif style == QgsLegendStyle.Style.Group:       # the areas: read before the layers under them
            font = fmt.font()
            font.setBold(True)
            fmt.setFont(font)
            fmt.setSize(13)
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


def _label(layout, text, size, color, bold=False):
    from qgis.core import QgsLayoutItemLabel, QgsTextFormat
    from qgis.PyQt.QtGui import QFont
    item = QgsLayoutItemLabel(layout)
    layout.addLayoutItem(item)
    item.setText(text)
    fmt = QgsTextFormat()
    font = QFont(fmt.font())
    font.setBold(bold)
    fmt.setFont(font)
    fmt.setSize(size)
    fmt.setColor(QColor(color))
    item.setTextFormat(fmt)
    item.setBackgroundEnabled(False)
    item.setFrameEnabled(False)
    return item


def _north_arrow(layout, item, color):
    from qgis.core import QgsLayoutItemPicture
    from .qt_compat import PICTURE_SVG
    arrow = QgsLayoutItemPicture(layout)
    layout.addLayoutItem(arrow)
    arrow.setPicturePath(':/images/north_arrows/layout_default_north_arrow.svg', PICTURE_SVG)
    arrow.setSvgFillColor(QColor(color))
    arrow.setSvgStrokeColor(QColor(color))
    arrow.setLinkedMap(item)            # turns with the map
    arrow.attemptResize(QgsLayoutSize(NORTH_W, NORTH_H))
    return arrow


def coordinate_grid(item, kind, ink, muted, inside=False):
    """Coordinate lines with their values outside the frame, or inside on the right for a whole-page map. Returns the CRS caption, or '' when not drawable."""
    from qgis.core import (Qgis, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsCsException, QgsLayoutItemMapGrid,
                           QgsLineSymbol, QgsTextFormat)
    from .envirostyle.sheet_tools import grid_step
    crs = item.crs() if kind == 'map' else QgsCoordinateReferenceSystem('EPSG:4326')
    if not crs.isValid() or not item.crs().isValid():
        return ''
    area = item.extent()
    try:
        if crs != item.crs():
            area = QgsCoordinateTransform(item.crs(), crs, item.layout().project()).transformBoundingBox(area)
    except QgsCsException:
        return ''
    degrees = crs.mapUnits() == Qgis.DistanceUnit.Degrees
    step = grid_step(max(area.width(), area.height()), degrees)
    if not step:
        return ''
    grid = QgsLayoutItemMapGrid(crs.authid() or 'EnviroStyle', item)
    grid.setCrs(crs)
    grid.setUnits(QgsLayoutItemMapGrid.GridUnit.MapUnit)
    grid.setIntervalX(step)
    grid.setIntervalY(step)
    grid.setStyle(QgsLayoutItemMapGrid.GridStyle.Solid)
    line = QgsLineSymbol.createSimple({'line_color': muted, 'line_width': '0.12'})
    line.setOpacity(.6)
    grid.setLineSymbol(line)
    grid.setAnnotationEnabled(True)
    form = QgsLayoutItemMapGrid.AnnotationFormat
    grid.setAnnotationFormat(form.Decimal if not degrees or step < 1 / 3600
                             else form.DegreeMinute if step >= 1 / 60 else form.DegreeMinuteSecond)
    grid.setAnnotationPrecision(0 if step >= 1 or (degrees and step >= 1 / 3600) else 5 if degrees else 2)
    text = QgsTextFormat()
    text.setSize(7)
    text.setColor(QColor(ink))
    grid.setAnnotationTextFormat(text)
    grid.setAnnotationFrameDistance(1)
    side, show = QgsLayoutItemMapGrid.BorderSide, QgsLayoutItemMapGrid.DisplayMode
    near, far = (side.Right, side.Left) if inside else (side.Left, side.Right)
    where = QgsLayoutItemMapGrid.AnnotationPosition
    for border, mode in ((near, show.LatitudeOnly), (side.Bottom, show.LongitudeOnly),
                         (far, show.HideAll), (side.Top, show.HideAll)):
        grid.setAnnotationDisplay(mode, border)
        grid.setAnnotationPosition(where.InsideMapFrame if inside else where.OutsideMapFrame, border)
    grid.setAnnotationDirection(QgsLayoutItemMapGrid.AnnotationDirection.Vertical, near)
    item.grids().addGrid(grid)
    if not inside:
        item.setFrameEnabled(True)
        item.setFrameStrokeColor(QColor(muted))
    item.updateBoundingRect()
    return crs.userFriendlyIdentifier()


def _scale_bar(layout, item, ink, paper):
    from qgis.core import QgsLayoutItemScaleBar, QgsTextFormat
    bar = QgsLayoutItemScaleBar(layout)
    layout.addLayoutItem(bar)
    bar.setLinkedMap(item)
    bar.applyDefaultSettings()
    bar.setStyle('Single Box')
    bar.applyDefaultSize(bar.guessUnits())
    bar.setNumberOfSegmentsLeft(0)
    bar.setNumberOfSegments(2)
    bar.setHeight(2.0)
    fmt = QgsTextFormat(bar.textFormat())
    fmt.setColor(QColor(ink))
    fmt.setSize(8)
    bar.setTextFormat(fmt)
    fill = QgsFillSymbol.createSimple({'color': ink, 'outline_style': 'no'})
    alternate = QgsFillSymbol.createSimple({'color': paper, 'outline_style': 'no'})
    bar.setFillSymbol(fill)
    bar.setAlternateFillSymbol(alternate)
    line = bar.lineSymbol().clone()
    line.setColor(QColor(ink))
    bar.setLineSymbol(line)
    bar.update()
    bar.refresh()
    return bar


NORTH_W, NORTH_H = 8.0, 12.0     # mm
FURNITURE_W = 62.0                # mm, north arrow + scale bar
TITLE_H = 13.0                    # mm, sheet title band
SOURCE_H = 6.0                    # mm, data source line


def build_sheet(project, map_layers, legend_layers, extent, crs, options=None, *, name='EnviroStyle | Legend'):
    """Return a QgsPrintLayout with the map and its legend (not added to the project).

    map_layers: layers drawn in the map, top first (as in the QGIS canvas).
    legend_layers: the subset listed in the legend, in the same order.
    position: 'right' (map with the legend beside it), 'below', or 'legend' (legend only).
    With a map, the sheet is complete: title on top, legend, north arrow, scale
    bar and (when given) the data source.
    """
    opts = dict(default_options(), **(options or {}))
    position = opts['position'] if opts['position'] in POSITIONS else 'right'
    paper, ink = BACKGROUNDS.get(opts['background'], BACKGROUNDS['light'])
    muted = '#6a6f75' if opts['background'] != 'dark' else '#b9bdc2'
    map_layers = [lyr for lyr in map_layers if lyr is not None and lyr.isValid()]
    legend_layers = [lyr for lyr in legend_layers if lyr is not None and lyr.isValid()]
    if position == 'legend' and opts['visible_only']:
        legend_layers = [lyr for lyr in legend_layers if _visible_at(lyr, opts['scale'])]
    if not legend_layers and position == 'legend':
        raise ValueError('Nessun layer da mettere in legenda.')
    if not map_layers and position != 'legend':
        raise ValueError('Nessun layer visibile nella mappa.')
    title = str(opts['title']).strip()
    source = str(opts.get('source') or '').strip()
    furniture = bool(opts.get('furniture', True))
    with_grid = opts['grid'] in ('map', 'degrees') and position != 'legend'

    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName(name)
    page = layout.pageCollection().page(0)
    page.setPageStyleSymbol(QgsFillSymbol.createSimple({'color': paper, 'outline_style': 'no'}))

    legend = QgsLayoutItemLegend(layout)
    layout.addLayoutItem(legend)
    # on a sheet the title is the sheet's own; the legend alone keeps it
    legend.setTitle(title if position == 'legend' else '')
    _manual(legend)
    _fill(legend, legend_layers, opts['areas'])
    columns = max(0, min(4, int(opts['columns'])))          # 0: automatic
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

    def measure():
        if not legend.model().rootGroup().findLayers():
            return 0.0, 0.0
        legend.setColumnCount(columns or 1)
        w, h = _measure(layout, legend)
        for n in range(2, 5):
            if columns or h <= AUTO_HEIGHT[position]:
                break
            legend.setColumnCount(n)            # one more column, as long as it makes the list shorter
            wider, lower = _measure(layout, legend)
            if wider > AUTO_WIDTH[position] or lower > .92 * h:
                legend.setColumnCount(n - 1)
                break
            w, h = wider, lower
        legend.attemptResize(QgsLayoutSize(w, h))
        return w, h

    lw, lh = measure()
    legend.setVisible(bool(lw))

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
    title_h = TITLE_H if title else 0.0
    source_h = (SOURCE_H if source else 0.0) + (SOURCE_H if with_grid else 0.0)
    furniture_h = NORTH_H if furniture else 0.0

    def geometry(lw, lh):
        """Page size and the rectangles of every item, in mm."""
        g = {}
        top = MARGIN + title_h
        if position == 'right':
            column = max(lw, FURNITURE_W if furniture else 0.0, 40.0 if source_h else 0.0)
            side = column + GAP if (lw or furniture or source_h) else 0.0
            bottom_block = furniture_h + (GAP / 2 if furniture else 0.0) + source_h
            height = max(A4_SHORT, top + lh + GAP + bottom_block + MARGIN)
            width = A4_LONG
            map_w = width - 2 * MARGIN - side
            if map_w < 120.0:            # very wide legend: widen the page, never a tiny map
                width += 120.0 - map_w
                map_w = 120.0
            g['map'] = (MARGIN, top, map_w, height - top - MARGIN)
            col_x = MARGIN + map_w + GAP
            g['legend'] = (col_x, top)
            y = height - MARGIN - source_h
            g['source'] = (col_x, y, column)
            g['furniture'] = (col_x, y - (GAP / 2 if source_h else 0.0) - furniture_h)
        else:   # below
            width = max(A4_SHORT, lw + 2 * MARGIN + (FURNITURE_W + GAP if furniture else 0.0))
            map_w = width - 2 * MARGIN
            map_h = map_w * 0.72
            below = MARGIN + title_h + map_h + GAP
            block = max(lh, furniture_h)
            height = below + block + (GAP / 2 + source_h if source_h else 0.0) + MARGIN
            g['map'] = (MARGIN, top, map_w, map_h)
            g['legend'] = (MARGIN, below)
            g['furniture'] = (width - MARGIN - FURNITURE_W, below)
            g['source'] = (MARGIN, height - MARGIN - source_h, map_w)
        g['page'] = (width, height)
        return g

    def place(g):
        page.setPageSize(QgsLayoutSize(*g['page']))
        x, y, w, h = g['map']
        item.attemptMove(QgsLayoutPoint(x, y))
        item.attemptResize(QgsLayoutSize(w, h))
        item.zoomToExtent(extent)
        if opts['scale']:
            item.setScale(float(opts['scale']))

    g = geometry(lw, lh)
    place(g)
    legend.setLinkedMap(item)
    if opts['visible_only']:
        legend.setLegendFilterByMapEnabled(True)
        shown = [lyr for lyr in legend_layers if _visible_at(lyr, item.scale())]
        if shown != legend_layers:
            # measure what is really listed, so the page fits it
            _fill(legend, shown, opts['areas'])
            lw, lh = measure()
            legend.setVisible(bool(shown))
            g = geometry(lw, lh)
            place(g)
    legend.attemptMove(QgsLayoutPoint(*g['legend']))

    if title:
        heading = _label(layout, title, 20, ink, bold=True)
        heading.attemptMove(QgsLayoutPoint(MARGIN, MARGIN - 1.0))
        heading.attemptResize(QgsLayoutSize(g['page'][0] - 2 * MARGIN, TITLE_H - 2.0))
    if furniture:
        fx, fy = g['furniture']
        arrow = _north_arrow(layout, item, ink)
        arrow.attemptMove(QgsLayoutPoint(fx, fy))
        bar = _scale_bar(layout, item, ink, paper)
        bar.attemptMove(QgsLayoutPoint(fx + NORTH_W + 4.0, fy + NORTH_H - 8.0))
    if with_grid:
        from .i18n import tr
        sx, sy, sw = g['source']
        name = coordinate_grid(item, opts['grid'], ink, muted)
        if name:
            caption = _label(layout, tr('Griglia') + ': ' + name, 8, muted)
            caption.attemptMove(QgsLayoutPoint(sx, sy + (SOURCE_H if source else 0.0)))
            caption.attemptResize(QgsLayoutSize(sw, SOURCE_H))
    if source:
        sx, sy, sw = g['source']
        credit = _label(layout, source, 8, muted)
        credit.attemptMove(QgsLayoutPoint(sx, sy))
        credit.attemptResize(QgsLayoutSize(sw, SOURCE_H))
    return layout


def render_image(layout, max_width_px=900, max_height_px=700, page_number=0):
    """One page as a QImage that fits the given box (for the Studio preview)."""
    page = layout.pageCollection().page(page_number).pageSize()
    w_mm, h_mm = float(page.width()), float(page.height())
    scale = min(max_width_px / w_mm, max_height_px / h_mm, 4.0)   # 4 px/mm: a small legend stays small
    size = QSize(max(1, int(w_mm * scale)), max(1, int(h_mm * scale)))
    return QgsLayoutExporter(layout).renderPageToImage(page_number, size)


def clipboard_image(layout, dpi=200, page_number=0):
    return QgsLayoutExporter(layout).renderPageToImage(page_number, QSize(), dpi)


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
