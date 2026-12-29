"""ArchiMap: the map told as an atlas, in one editable QGIS Print Layout.

The plates come from a plan (envirostyle/atlas_plan.py) that the user can edit: cover, whole map with its legend,
one plate per theme (the other layers stay as a faint context), close-ups, the exploded axonometry of the layers,
the space-time cube, the layers side by side, and numbers with sources and method. One plate is one page.

Layers and styles of the project are never changed: the faint context and the forced
visibility are style overrides stored in the layout's own map items. The two axonometric
drawings are pictures embedded in the layout, so nothing depends on external files.
"""
from __future__ import annotations

import re
from datetime import date
from textwrap import wrap

from qgis.core import (
    Qgis, QgsCoordinateTransform, QgsFeatureRequest, QgsFillSymbol, QgsLayoutItemLegend, QgsLayoutItemMap,
    QgsLayoutItemPage, QgsLayoutItemPicture, QgsLayoutItemShape, QgsLayoutPoint, QgsLayoutSize, QgsLegendRenderer,
    QgsLegendStyle, QgsMapLayerLegendUtils, QgsMapLayerStyle, QgsMapRendererParallelJob, QgsMapSettings, QgsPrintLayout,
    QgsProject, QgsRectangle, QgsTextFormat, QgsVectorLayer, QgsWkbTypes,
)
from qgis.PyQt.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, QSize, Qt
from qgis.PyQt.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPen, QPolygonF, QTransform

from .envirostyle.assistant.role_words import subject_name
from .envirostyle.atlas_plan import MAPS, THEMES, groups, propose, words
from .envirostyle.core import detect_role
from .envirostyle.spacetime import corners, is_time_name, stack_geometry, time_slices, to_date
from .envirostyle.value_roles import infer_role
from .i18n import tr
from .legend_names_qgis import legend_name
from .legend_sheet_qgis import _fill, _label, _manual, _measure, _north_arrow, _scale_bar, _text_style, coordinate_grid
from .qt_compat import PICTURE_RASTER

PT = 25.4 / 72                                 # mm of one point
M = 16.0
TOP, BOTTOM = 46.0, 276.0                      # the content band, on a page 297 high
CONTEXT = .22                                  # opacity of the layers a page is not about
MAX_PLATES, MAX_CELLS, MAX_ROWS = 8, 12, 26
MAX_TIME_FEATURES = 100000
STACK_MM = 276.0                               # the printed width of the axonometric drawings, for their symbols
FORMATS = {'a3': (420.0, 297.0), 'a4': (297.0, 210.0), 'wide': (338.7, 190.5)}
TEXT_SIZES = {'small': .88, 'normal': 1.0, 'large': 1.18}
LOOKS = {
    'ivory': {'paper': '#FBF7EE', 'ink': '#1F2A2E', 'accent': '#12424A', 'muted': '#6A6F6E', 'hair': '#C9C2B2'},
    'white': {'paper': '#FFFFFF', 'ink': '#1F2328', 'accent': '#1F2328', 'muted': '#666B70', 'hair': '#CFD3D6'},
    'night': {'paper': '#162126', 'ink': '#EEF2F0', 'accent': '#93D3CC', 'muted': '#A3B1B0', 'hair': '#3B4B52'},
}
ROADS = re.compile(r'strad|road|street|via(bilit|ri)|highway|rail|ferrov|binar|metro|tram|cicla|bike|sentier|path', re.I)


class Atlas:
    """The layout, its page titles, and the drawings still to be made (they are slow: only on demand)."""

    def __init__(self, layout):
        self.layout, self.titles, self.notes = layout, [], []
        self.stand_ins = {}      # layer id -> copy without scale limits; alive as long as the atlas
        self._drawings, self._done = {}, {}

    @property
    def pages(self):
        return len(self.titles)

    def later(self, page, draw):
        self._drawings[page] = draw

    def prepare(self, page, px):
        if page in self._drawings and self._done.get(page, 0) < px:
            self._drawings[page](px)
            self._done[page] = px

    def prepare_all(self, px=2600):
        for page in list(self._drawings):
            self.prepare(page, px)


# ------------------------------------------------------------------ reading the layers
def theme_of(layer):
    geometry = {QgsWkbTypes.GeometryType.LineGeometry: 'line', QgsWkbTypes.GeometryType.PolygonGeometry: 'polygon',
                QgsWkbTypes.GeometryType.PointGeometry: 'point'}.get(layer.geometryType(), 'other')
    name = subject_name(layer.name(), geometry)
    found = infer_role(name, (), geometry)[0]
    if found:
        return found
    role = detect_role(name, partial=True)
    if role == 'water':
        return 'water'
    if role in ('parks', 'open_space'):
        return 'green'
    if role == 'base_buildings':
        return 'built'
    return 'roads' if ROADS.search(name) and geometry == 'line' else 'other'


def time_fields(layer):
    """The columns that hold dates or years, judged on their values."""
    names = [f.name() for f in layer.fields() if is_time_name(f.name()) or 'date' in f.typeName().lower()]
    if not names:
        return []
    request = QgsFeatureRequest().setLimit(300).setSubsetOfAttributes(names, layer.fields())
    request.setFlags(QgsFeatureRequest.Flag.NoGeometry)
    values = {name: [] for name in names}
    for feature in layer.getFeatures(request):
        for name in names:
            if feature[name] not in (None, '') and str(feature[name]) != 'NULL':
                values[name].append(to_date(feature[name]))
    out = []
    for name in names:
        good = [v for v in values[name] if v is not None]
        if len(set(good)) >= 2 and len(good) >= .8 * len(values[name]):
            out.append(name)
    return out


def _override(layer, opacity=None, always=False, labels=True):
    """The layer's own style with another opacity and/or without its scale limits, as XML."""
    style = QgsMapLayerStyle()
    style.readFromLayer(layer)
    xml = style.xmlData()
    if opacity is not None:
        value = f'{layer.opacity() * opacity:.3f}'
        xml = re.sub(r'<layerOpacity>[^<]*</layerOpacity>', f'<layerOpacity>{value}</layerOpacity>', xml, count=1)
        xml = re.sub(r'(<rasterrenderer\b[^>]*?\bopacity=")[^"]*(")', rf'\g<1>{value}\g<2>', xml, count=1)
    if always:
        xml = xml.replace('hasScaleBasedVisibilityFlag="1"', 'hasScaleBasedVisibilityFlag="0"', 1)
    if not labels:
        xml = xml.replace('labelsEnabled="1"', 'labelsEnabled="0"', 1)
    return xml


# ------------------------------------------------------------------ the axonometric drawings
def _render(layers, extent, crs, size, overrides=None, symbols=1.0):
    settings = QgsMapSettings()
    settings.setDestinationCrs(crs)
    settings.setTransformContext(QgsProject.instance().transformContext())
    settings.setEllipsoid(QgsProject.instance().ellipsoid())
    settings.setLayers(layers)
    settings.setLayerStyleOverrides(overrides or {})
    settings.setOutputSize(size)
    settings.setOutputDpi(max(72, symbols * size.width() / (STACK_MM * .55 / 25.4)))
    settings.setExtent(extent)
    settings.setBackgroundColor(QColor(0, 0, 0, 0))
    settings.setFlag(Qgis.MapSettingsFlag.DrawLabeling, False)
    job = QgsMapRendererParallelJob(settings)
    job.start()
    job.waitForFinished()
    return job.renderedImage()


def draw_stack(plates, extent, px, *, ratio=.79, look=LOOKS['ivory'], cube=False, axis=''):
    """plates: [(label, function(QSize) -> QImage)], bottom first. Returns the drawing on a clear ground."""
    width, height = px, int(px * ratio)
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    pad = (.062 if cube else .04) * width
    text_w = .2 * width
    ratio = extent.height() / max(extent.width(), 1e-9)
    geo = stack_geometry(len(plates), width - 2 * pad - text_w, height - 2 * pad, ratio)
    geo['origins'] = [(x + pad, y + pad) for x, y in geo['origins']]
    u, v = geo['u'], geo['v']
    ratio = (v[0] ** 2 + v[1] ** 2) ** .5 / (u[0] ** 2 + u[1] ** 2) ** .5
    side = max(200, int(1.15 * (u[0] ** 2 + u[1] ** 2) ** .5))
    size = QSize(side, max(1, int(side * ratio)))
    hair = max(1.0, px / 1400)
    painter = QPainter(image)
    try:
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
                               | QPainter.RenderHint.TextAntialiasing)
        font = painter.font()
        font.setPixelSize(max(8, int(px * .019)))
        painter.setFont(font)
        ground, roof = corners(geo, 0), corners(geo, len(plates) - 1)

        def edges(which, style):
            pen = QPen(QColor(look['accent']), hair * (1.6 if cube else 1), style)
            painter.setPen(pen)
            for i in which:
                painter.drawLine(QPointF(*ground[i]), QPointF(*roof[i]))

        edges((0,), Qt.PenStyle.DashLine)              # the far edge stays behind the plates
        for level, (label, source) in enumerate(plates):
            shape = QPolygonF([QPointF(*p) for p in corners(geo, level)])
            painter.setPen(QPen(QColor(look['accent'] if cube else look['muted']), hair))
            painter.setBrush(QColor(255, 255, 255, 255 if level == 0 else 120))
            painter.drawPolygon(shape)
            plate = source(size)
            x, y = geo['origins'][level]
            painter.save()
            painter.setTransform(QTransform(u[0] / plate.width(), u[1] / plate.width(), v[0] / plate.height(),
                                            v[1] / plate.height(), x, y))
            painter.drawImage(0, 0, plate)
            painter.restore()
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPolygon(shape)
            right = corners(geo, level)[1]
            start = QPointF(right[0] + .008 * px, right[1])
            painter.drawLine(QPointF(*right), QPointF(start.x() + .02 * px, right[1]))
            painter.setPen(QColor(look['ink']))
            box = QRectF(start.x() + .026 * px, right[1] - .03 * px, width - start.x() - .03 * px, .06 * px)
            painter.drawText(box, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap),
                             label)
        edges((1, 2, 3), Qt.PenStyle.SolidLine if cube else Qt.PenStyle.DotLine)
        if cube:                                       # the time axis, upwards along the left edge
            x, low, high = ground[3][0] - .012 * px, ground[3][1], roof[3][1]
            painter.setPen(QPen(QColor(look['accent']), hair * 2))
            painter.drawLine(QPointF(x, low), QPointF(x, high))
            painter.setBrush(QColor(look['accent']))
            tip = .008 * px
            painter.drawPolygon(QPolygonF([QPointF(x, high - 2 * tip), QPointF(x - tip, high), QPointF(x + tip, high)]))
            painter.save()
            painter.translate(x - .012 * px, (low + high) / 2)
            painter.rotate(-90)
            painter.drawText(QRectF(-.2 * px, -.03 * px, .4 * px, .03 * px), int(Qt.AlignmentFlag.AlignCenter), axis)
            painter.restore()
    finally:
        painter.end()
    return image


def _embed(picture, image):
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, 'PNG')
    buffer.close()
    picture.setPicturePath('base64:' + bytes(data.toBase64()).decode('ascii'), PICTURE_RASTER)
    picture.refreshPicture()


class TimeCube:
    """The features of one layer sorted into periods, within the map's frame."""

    def __init__(self, layer, field, extent, crs):
        self.layer, self.field = layer, field
        transform = QgsCoordinateTransform(crs, layer.crs(), QgsProject.instance())
        request = QgsFeatureRequest().setFilterRect(transform.transformBoundingBox(extent))
        request.setSubsetOfAttributes([field], layer.fields()).setLimit(MAX_TIME_FEATURES + 1)
        request.setFlags(QgsFeatureRequest.Flag.NoGeometry)
        dates, self.undated, self.capped = {}, 0, False
        for feature in layer.getFeatures(request):
            if len(dates) + self.undated >= MAX_TIME_FEATURES:
                self.capped = True
                break
            value = to_date(feature[field])
            if value is None:
                self.undated += 1
            else:
                dates[feature.id()] = value
        self.slices = [(label, [fid for fid, d in dates.items() if inside(d)]) for label, inside in time_slices(dates.values())]
        self._parts = {}

    def part(self, index):
        """The features of one period with the layer's own style."""
        if index not in self._parts:
            part = self.layer.materialize(QgsFeatureRequest().setFilterFids(self.slices[index][1]))
            part.setRenderer(self.layer.renderer().clone())
            part.setOpacity(self.layer.opacity())
            self._parts[index] = part
        return self._parts[index]


# ------------------------------------------------------------------ what a plate says
def _number(n):
    return f'{n:,}'.replace(',', '\u202f')


def said(template, params):
    """A sentence of atlas_plan in the user's language, with readable numbers."""
    return tr(template).format(**{k: _number(v) if isinstance(v, int) else v for k, v in params.items()})


def of_page(page, facts):
    """The facts of the layers a plate is about, in its own order; every theme when none is chosen."""
    if not page['layers']:
        return list(facts)
    found = {f['id']: f for f in facts}
    return [found[i] for i in page['layers'] if i in found]


def page_title(page, facts, options=None):
    if page['title'].strip():
        return page['title'].strip()
    kind, about = page['kind'], of_page(page, facts)
    if kind == 'cover':
        return (options or {}).get('title') or tr('Atlante')
    if kind in ('theme', 'zoom'):
        if not page['layers'] or not about:
            name = tr('Tutti i temi')
        elif len(about) == 1:
            name = about[0]['name']
        else:
            themes = {f['theme'] for f in about}
            name = tr(THEMES[themes.pop()]) if len(themes) == 1 else about[0]['name'] + ' + ' + str(len(about) - 1)
        return tr('{name}, da vicino').format(name=name) if kind == 'zoom' else name
    return {'map': tr('Mappa e legenda'), 'layers': tr('Gli strati della mappa'), 'compare': tr('Layer affiancati'),
            'time': tr('Cubo spazio-tempo'), 'numbers': tr('Numeri, fonti e metodo')}[kind]


def page_text(page, facts):
    """The words of a plate: the user's, or what the data say."""
    if page['text'].strip():
        return page['text'].strip()
    kind, about = page['kind'], of_page(page, facts)
    if kind == 'cover':
        return tr('Atlante ArchiMap')
    if kind in ('map', 'theme', 'zoom'):
        first = [tr('{n} temi nella stessa inquadratura.').format(n=len(groups(about)))] if kind == 'map' else []
        return '\n'.join(first + [said(*row) for row in words(page, about)][:9])
    if kind == 'layers':
        return tr('Leggi dal basso verso l’alto: i piani seguono l’ordine di disegno della mappa. '
                  'La distanza tra i piani non ha un significato geografico.')
    if kind == 'compare':
        return tr('Stesso inquadramento e stessa scala')
    if kind == 'time':
        return tr('Il piano è lo spazio, l’altezza è il tempo: ogni piano mostra gli elementi di quel periodo.')
    return tr('Tutto il layer, non solo la vista')


def _tall(text, width, size, bold=False):
    """The height in mm of a text wrapped in ``width`` mm at ``size`` points."""
    font = QFont(QgsTextFormat().font())
    font.setPixelSize(100)
    font.setBold(bold)
    per_mm = 100 / (size * PT)
    box = QFontMetricsF(font).boundingRect(QRectF(0, 0, width * .97 * per_mm, 1e7), int(Qt.TextFlag.TextWordWrap), text)
    return box.height() / per_mm * 1.12 + 1


def _drawn(layer, scale):
    return not layer.hasScaleBasedVisibility() or layer.isInScaleRange(scale)


# ------------------------------------------------------------------ the plates
class _Builder:
    """Draws the plates of a plan. Everything is measured on a page 297 high and then scaled to the format."""

    def __init__(self, project, layers, facts, extent, crs, options):
        self.project, self.layers, self.facts = project, layers, facts
        self.crs, self.opts, self.extent = crs, options, extent
        self.title = str(options.get('title') or '').strip() or tr('Atlante')
        self.source = str(options.get('source') or '').strip()
        width, height = FORMATS.get(options.get('format'), FORMATS['a3'])
        self.k = height / 297.0
        self.w, self.h = width / self.k, 297.0
        self.type = TEXT_SIZES.get(options.get('text'), 1.0)
        self.font = options.get('font') or ''
        self.look = {**LOOKS['ivory'], **LOOKS.get(options.get('look'), {}), **(options.get('colors') or {})}
        self.side_w = 104.0
        self.map_w = self.w - 2 * M - self.side_w - 12
        self.layout = QgsPrintLayout(project)
        self.layout.initializeDefaults()
        self.atlas = Atlas(self.layout)

    # -- pieces ---------------------------------------------------------------
    def put(self, item, x, y, w, h):
        k = self.k
        item.attemptResize(QgsLayoutSize(w * k, h * k))
        item.attemptMove(QgsLayoutPoint(x * k, y * k), True, False, self.atlas.pages - 1)
        return item

    def text(self, text, x, y, w, h, size=12, color='ink', bold=False, right=False, grow=True):
        item = _label(self.layout, text, size * self.k * (self.type if grow else 1), self.look.get(color, color), bold)
        if self.font:
            fmt = item.textFormat()
            font = QFont(self.font)
            font.setBold(bold)
            fmt.setFont(font)
            item.setTextFormat(fmt)
        item.setMarginX(0)
        item.setMarginY(0)
        if right:
            item.setHAlign(Qt.AlignmentFlag.AlignRight)
        return self.put(item, x, y, w, h)

    def rule(self, x, y, w, h=.25, color='hair'):
        item = QgsLayoutItemShape(self.layout)
        item.setShapeType(QgsLayoutItemShape.Shape.Rectangle)
        item.setSymbol(QgsFillSymbol.createSimple({'color': self.look.get(color, color), 'outline_style': 'no'}))
        self.layout.addLayoutItem(item)
        return self.put(item, x, y, w, h)

    def new_page(self, title):
        collection = self.layout.pageCollection()
        if self.atlas.pages:
            collection.addPage(QgsLayoutItemPage(self.layout))
        page = collection.page(collection.pageCount() - 1)
        page.setPageSize(QgsLayoutSize(self.w * self.k, self.h * self.k))
        page.setPageStyleSymbol(QgsFillSymbol.createSimple({'color': self.look['paper'], 'outline_style': 'no'}))
        self.atlas.titles.append(title)

    def heading(self, title, number):
        """The name of the atlas, the title of the plate, its number and the source."""
        self.text(self.title.upper(), M, 10, self.w / 2, 6, 9, 'muted', grow=False)
        self.text(number, self.w - M - 40, 10, 40, 6, 10, 'muted', right=True, grow=False)
        size = next((s for s in (30, 26, 22, 18) if _tall(title, self.w - 2 * M, s, True) < s * PT * 1.9), 16)
        self.text(title, M, 17, self.w - 2 * M, 17, size, 'accent', True, grow=False)
        self.rule(M, 38, self.w - 2 * M)
        if self.source:
            self.text(tr('Fonte') + ': ' + self.source, M, 282, self.w * .6, 7, 9, 'muted', grow=False)

    def always(self, layer):
        """The layer, or a copy of it that is drawn at any scale: QGIS drops a layer out of its scale range before
        it reads the style, so the style alone cannot bring it back. Not in a layout to be kept in the project,
        where the copy would be lost: there the note on the page says why the layer does not show."""
        if self.opts.get('editable') or not isinstance(layer, QgsVectorLayer) or not layer.hasScaleBasedVisibility():
            return layer
        if layer.id() not in self.atlas.stand_ins:
            copy = layer.clone()
            copy.setScaleBasedVisibility(False)
            self.atlas.stand_ins[layer.id()] = copy
        return self.atlas.stand_ins[layer.id()]

    def map(self, x, y, w, h, subject=None, context=CONTEXT, extent=None, frame=True, grid=True):
        """The map; with ``subject`` the other layers are faint (or left out) and the subject always shows."""
        item = QgsLayoutItemMap(self.layout)
        self.layout.addLayoutItem(item)
        self.put(item, x, y, w, h)
        item.setCrs(self.crs)
        layers = self.layers
        if subject is not None:
            ids = {lyr.id() for lyr in subject}
            others = [lyr for lyr in self.layers if lyr.id() not in ids] if context else []
            if context < 1:                    # faint layers go under the subject, the background under them all
                others.sort(key=lambda lyr: not isinstance(lyr, QgsVectorLayer))
                layers = [self.always(lyr) for lyr in self.layers if lyr.id() in ids] + others
            else:
                layers = [self.always(lyr) if lyr.id() in ids else lyr for lyr in self.layers]
            styles = {} if context >= 1 else {lyr.id(): _override(lyr, context, labels=False) for lyr in others}
            styles.update({self.always(lyr).id(): _override(lyr, always=True) for lyr in subject})
            item.setLayerStyleOverrides(styles)
            item.setKeepLayerStyles(True)
        item.setLayers(layers)
        item.setKeepLayerSet(True)
        item.setFrameEnabled(frame)
        item.setFrameStrokeColor(QColor(self.look['hair']))
        item.setBackgroundColor(self.project.backgroundColor())
        item.zoomToExtent(extent or self.extent)
        if self.opts.get('grid') and grid:
            on_map = self.on_map()
            name = coordinate_grid(item, self.opts['grid'], self.look['ink'] if frame else on_map, self.look['muted'], inside=not frame)
            if name:
                self.text(tr('Griglia') + ': ' + name, self.w * .6, 282 if frame else 272, self.w * .4 - M, 7, 9,
                          'muted' if frame else on_map, right=True, grow=False)
        return item

    def on_map(self):
        """A colour for the small texts printed on a whole-page map."""
        return '#4A5054' if self.project.backgroundColor().lightnessF() > .5 else '#E6EAE8'

    def furniture(self, item, x, y):
        self.put(_north_arrow(self.layout, item, self.look['ink']), x, y, 9, 13)
        bar = _scale_bar(self.layout, item, self.look['ink'], self.look['paper'])
        bar.attemptMove(QgsLayoutPoint((x + 13) * self.k, (y + 3) * self.k), True, False, self.atlas.pages - 1)

    def legend(self, facts, x, y, w, h, *, counts=False, areas=False):
        """The legend made to fit its box: smaller first, then only the largest classes. Returns its height."""
        legend = QgsLayoutItemLegend(self.layout)
        self.layout.addLayoutItem(legend)
        legend.setTitle('')
        _manual(legend)
        _fill(legend, [self.by_id[f['id']] for f in facts], areas)
        legend.setSplitLayer(True)
        legend.setEqualColumnWidth(False)
        legend.setBoxSpace(0)
        legend.setBackgroundEnabled(False)
        legend.setFrameEnabled(False)
        _text_style(legend, self.look['ink'])
        named = {f['id']: f for f in facts}
        cut = False
        for most, factor in ((None, 1.25), (None, 1.1), (None, .95), (None, .8), (12, .9), (8, .85), (5, .8), (3, .75), (1, .7)):
            cut = self.choose_classes(legend, named, most, counts)
            size = factor * self.k * self.type
            for style, points in ((QgsLegendStyle.Style.Group, 15), (QgsLegendStyle.Style.Subgroup, 13),
                                  (QgsLegendStyle.Style.SymbolLabel, 12)):
                shown = legend.rstyle(style)
                fmt = shown.textFormat()
                if self.font:
                    fmt.setFont(QFont(self.font))
                fmt.setSize(points * size)
                shown.setTextFormat(fmt)
            legend.setSymbolWidth(9 * size)
            legend.setSymbolHeight(5 * size)
            legend.setColumnSpace(5 * size)
            legend.setColumnCount(1)
            lw, lh = _measure(self.layout, legend)
            if lw > w * self.k:                 # long names: on more lines instead of out of the page
                legend.setWrapString('\n')
                self.wrap(legend, w * self.k - 11 * size, 12 * size)
                lw, lh = _measure(self.layout, legend)
            if lh <= (h - (7 if cut else 0)) * self.k:
                break
        else:
            self.atlas.notes.append(tr('La legenda è troppo lunga per una pagina: togli qualche layer dall’elenco.'))
        legend.setResizeToContents(True)
        self.put(legend, x, y, lw / self.k, lh / self.k)
        if cut:
            self.text(tr('Solo le classi più numerose.'), x, y + lh / self.k + 1, w, 6, 9.5, 'muted')
        return lh / self.k + (7 if cut else 0)

    def choose_classes(self, legend, facts, most, counts):
        """Classes of almost one colour become one entry; with ``most`` only the largest stay, in their order."""
        cut, model = False, legend.model()
        for node in model.rootGroup().findLayers():
            fact = facts.get(node.layerId())
            if fact is None or fact['classes'] < 2:
                continue
            if fact['quiet']:
                QgsMapLayerLegendUtils.setLegendNodeOrder(node, [0])
                QgsMapLayerLegendUtils.setLegendNodeUserLabel(node, 0, fact['name'])
                QgsLegendRenderer.setNodeLegendStyle(node, QgsLegendStyle.Style.Hidden)
            else:
                rows = fact['top']                # (label, colour, count, position), the largest first
                if rows:
                    kept = sorted(row[3] for row in rows[:most])
                    cut |= len(kept) < len(rows)
                    for label, _color, n, at in rows:
                        QgsMapLayerLegendUtils.setLegendNodeUserLabel(node, at, f'{label} · {_number(n)}' if counts else label)
                else:
                    kept = list(range(min(fact['classes'], most or fact['classes'])))
                    cut |= len(kept) < fact['classes']
                QgsMapLayerLegendUtils.setLegendNodeOrder(node, kept)
            model.refreshLayerLegend(node)
        return cut

    @staticmethod
    def wrap(legend, width, points):
        room = max(8, int(width / (points * PT * .5)))
        model = legend.model()
        for node in model.rootGroup().findLayers():
            title = str(node.customProperty('legend/title-label') or node.name())
            node.setCustomProperty('legend/title-label', '\n'.join(wrap(title.replace('\n', ' '), room)) or title)
            for at, entry in enumerate(model.layerOriginalLegendNodes(node)):
                label = str(entry.data(Qt.ItemDataRole.DisplayRole) or '').replace('\n', ' ')
                if len(label) > room:
                    QgsMapLayerLegendUtils.setLegendNodeUserLabel(node, at, '\n'.join(wrap(label, room)))
            model.refreshLayerLegend(node)

    def drawing(self, plates, box, *, cube=False, axis=''):
        picture = QgsLayoutItemPicture(self.layout)
        self.layout.addLayoutItem(picture)
        self.put(picture, *box)
        extent, ratio, ink = self.extent, box[3] / box[2], self.look
        self.atlas.later(self.atlas.pages - 1, lambda px: _embed(
            picture, draw_stack(plates, extent, px, ratio=ratio, look=ink, cube=cube, axis=axis)))

    # -- the atlas --------------------------------------------------------------
    def build(self, pages, only=None):
        """The plates that are on, in their order; ``only``: the id of the one plate to draw."""
        self.by_id = {lyr.id(): lyr for lyr in self.layers}
        shown = [p for p in pages if p['on']]
        self.names = [page_title(p, self.facts, self.opts) for p in shown]
        for at, page in enumerate(shown):
            if only is None or page['id'] == only:
                self.draw(page, self.names[at], f'{at + 1:02d} / {len(shown):02d}')
        return self.atlas

    def draw(self, page, title, number):
        self.new_page(title)
        about = [f for f in of_page(page, self.facts) if f['id'] in self.by_id]
        layers = [self.by_id[f['id']] for f in about]
        kind = page['kind']
        extent = QgsRectangle(*page['extent']) if page['extent'] else self.extent
        if kind == 'numbers':
            self.heading(title, number)
            return self.numbers(about, page_text(page, self.facts))
        if kind == 'compare':
            self.heading(title, number)
            return self.side_by_side(about, page_text(page, self.facts) if page['words'] else '')
        extra, cube = '', None
        if kind == 'time':
            cube, extra = self.read_time(page)
        full = page['place'] == 'full' and kind in MAPS
        beside = page['words'] or page['legend'] or page['furniture']
        if kind == 'cover':
            return self.cover(page, title, extent, layers)
        if full:
            x, y, w, h, side = 0, 0, self.w, self.h, 14 + M / 2
        else:
            self.heading(title, number)
            y, h = TOP, BOTTOM - TOP
            w = self.map_w if beside else self.w - 2 * M
            x = M + self.side_w + 12 if beside and page['place'] == 'left' else M
            side = M if page['place'] == 'left' else M + self.map_w + 12
        item = None
        if kind in MAPS:
            subject = None if kind == 'map' and not page['layers'] else layers
            if full and beside:
                extent = self.beside(extent, M / 2 + self.side_w + 28)
            item = self.map(x, y, w, h, subject, page['context'] / 100, extent, frame=not full)
            if subject is None:                # the map as it is: no legend for what it does not draw at this scale
                far = [lyr for lyr in layers if not _drawn(lyr, item.scale())]
                extra = '\n'.join(tr('{name}: si vede solo da vicino.').format(name=legend_name(lyr)) for lyr in far)
                about = [f for f in about if self.by_id[f['id']] not in far]
                layers = [lyr for lyr in layers if lyr not in far]
        elif kind == 'layers':
            self.drawing(self.plates(about), (x, y, w, h))
        elif cube is not None:
            self.drawing(cube, (x, y, w, h), cube=True, axis=tr('Tempo'))
        top, low = TOP, BOTTOM
        if full:
            top, low = M + 4, self.h - M - 4
            panel = self.rule(M / 2, M / 2, self.side_w + 28, 10, 'paper')
            panel.setItemOpacity(.93)
            size = next((s for s in (26, 22, 18) if _tall(title, self.side_w, s, True) < 3 * s * PT * 1.3), 15)
            tall = _tall(title, self.side_w, size, True)
            self.text(title, side, top, self.side_w, tall, size, 'accent', True, grow=False)
            top += tall + 4
        if page['words']:
            text = '\n\n'.join(filter(None, [page_text({**page, 'layers': [f['id'] for f in about]}, self.facts), extra, self.hidden(layers, item)]))
            size = next((s for s in (16, 15, 14, 13, 12, 11, 10) if _tall(text, self.side_w, s * self.type) < .42 * (low - top)), 9.5)
            tall = min(_tall(text, self.side_w, size * self.type), low - top)
            self.text(text, side, top, self.side_w, tall, size)
            top += tall + 5
        if page['legend'] and kind in MAPS and about:
            if page['words']:
                self.rule(side, top - 2, self.side_w)
                top += 3
            areas = kind == 'map' and self.opts.get('areas')
            top += self.legend(about, side, top, self.side_w, low - top - (20 if page['furniture'] else 0),
                               counts=kind != 'map', areas=areas) + 5
        if item is not None and page['furniture']:
            self.furniture(item, side, top if full else BOTTOM - 14)
            top += 16
        if full:
            if beside:
                self.put(panel, M / 2, M / 2, self.side_w + 28, min(self.h - M, top + 4 - M / 2))
            self.text(number, self.w - M - 40, 284, 40, 7, 10, self.on_map(), right=True, grow=False)
            if self.source:
                self.text(tr('Fonte') + ': ' + self.source, self.w - M - 220, 278, 220, 6, 9, self.on_map(), right=True, grow=False)

    def hidden(self, layers, item):
        """Why a layer is missing from a layout that is kept in the project (see always())."""
        if item is None:
            return ''
        return '\n'.join(tr('Nel progetto {name} non si vede a questa scala.').format(name=legend_name(lyr)) for lyr in layers
                         if self.always(lyr) is lyr and not _drawn(lyr, item.scale()))

    def beside(self, extent, panel):
        """The extent of a whole-page map that leaves the framing free of the panel on its left."""
        free = self.w - panel
        unit = max(extent.width() / free, extent.height() / self.h) * 1.03          # map units in one mm of the plate
        right = extent.center().x() + unit * free / 2
        middle = extent.center().y()
        return QgsRectangle(right - unit * self.w, middle - unit * self.h / 2, right, middle + unit * self.h / 2)

    def cover(self, page, title, extent, layers):
        width = self.w if page['place'] == 'full' else self.w - 156
        x = 0 if page['place'] in ('left', 'full') else 156
        left = self.w - 156 + 14 if page['place'] == 'left' else M
        if page['place'] == 'full':
            extent = self.beside(extent, 156)
        self.map(x, 0, width, self.h, layers if page['layers'] else None, page['context'] / 100, extent, frame=False, grid=False)
        if page['place'] == 'full':
            self.rule(0, 0, 156, self.h, 'paper').setItemOpacity(.93)
        self.rule(left, 58, 44, 1.6, 'accent')
        size = next((s for s in (44, 38, 32, 27, 22) if _tall(title, 126, s, True) < 72), 18)
        tall = _tall(title, 126, size, True)
        self.text(title, left, 66, 126, tall, size, 'accent', True, grow=False)
        y = 66 + tall + 5
        if page['words']:
            text = page_text(page, self.facts)
            tall = min(60, _tall(text, 126, 15 * self.type))
            self.text(text, left, y, 126, tall, 15)
            self.text(date.today().isoformat(), left, y + tall + 1, 126, 8, 11, 'muted')
            y += tall + 16
        if page['legend'] and len(self.names) > 1:
            index = '\n'.join(f'{i:02d}   {name}' for i, name in enumerate(self.names[1:17], 2))
            size = next((s for s in (15, 13.5, 12, 11, 10) if _tall(index, 126, s * self.type) < 262 - y), 8.5)
            self.text(index, left, y, 126, 264 - y, size)
        if self.source:
            self.text(tr('Fonte') + ': ' + self.source, left, 272, 126, 16, 10, 'muted', grow=False)

    def groups(self, facts):
        """[(title, [layers])], one for each theme."""
        out = []
        for _theme, members in groups(facts, self.opts.get('goal') or 'generic'):
            page = {'kind': 'theme', 'title': '', 'layers': [f['id'] for f in members]}
            out.append((page_title(page, self.facts), [self.by_id[f['id']] for f in members]))
        return out

    def plate(self, layers, always=True):
        if always:
            layers = [self.always(lyr) for lyr in layers]
        styles = {lyr.id(): _override(lyr, always=always) for lyr in layers}
        return lambda size: _render(layers, self.extent, self.crs, size, styles)

    def plates(self, facts):
        # areas at the bottom, lines and points above, as on the map
        place = {lyr.id(): i for i, lyr in enumerate(self.layers)}
        found = sorted(self.groups(facts), key=lambda g: -min(place[lyr.id()] for lyr in g[1]))
        if len(found) > MAX_PLATES:
            rest = found[:len(found) - MAX_PLATES + 1]
            found = [(tr('Altri layer'), sorted((lyr for _t, ls in rest for lyr in ls), key=lambda lyr: place[lyr.id()]))
                     ] + found[len(rest):]
        return [(title, self.plate(layers)) for title, layers in found]

    def read_time(self, page):
        """(the plates of the cube or None, its words)."""
        layer_id, _sep, field = page['time'].partition('\n')
        layer = self.by_id.get(layer_id)
        if layer is None or layer.fields().lookupField(field) < 0:
            return None, tr('Scegli il layer e il campo con le date.')
        cube = TimeCube(layer, field, self.extent, self.crs)
        if not cube.slices:
            text = tr('Il cubo spazio-tempo non c’è: in questa vista «{name}» ha meno di due date.').format(name=legend_name(layer))
            self.atlas.notes.append(text)
            return None, text
        others = [lyr for lyr in self.layers if lyr.id() != layer.id()]
        plates = [(tr('Mappa di base'), self.plate(others, always=False))] if others else []
        points = layer.geometryType() == QgsWkbTypes.GeometryType.PointGeometry    # the slant flattens small dots

        def period(index):
            return lambda size: _render([cube.part(index)], self.extent, self.crs, size, symbols=2 if points else 1)

        plates += [(label, period(i)) for i, (label, _ids) in enumerate(cube.slices)]
        lines = [tr('{name} nel tempo, campo «{field}»').format(name=legend_name(layer), field=field)]
        lines += [f'{label}:  {_number(len(ids))}' for label, ids in reversed(cube.slices)]
        if cube.undated:
            lines += ['', tr('{n} elementi senza data non sono nel cubo.').format(n=cube.undated)]
        if cube.capped:
            lines += ['', tr('Letti solo i primi {n} elementi.').format(n=MAX_TIME_FEATURES)]
        return plates, '\n'.join(lines)

    def side_by_side(self, facts, text):
        found = self.groups(facts)[:MAX_CELLS]
        top = TOP
        if text:
            self.text(text, M, TOP - 2, self.w - 2 * M, 8, 12, 'muted')
            top += 9
        ratio = self.extent.height() / max(self.extent.width(), 1e-9)

        def cell(columns):
            rows = -(-len(found) // columns)
            return (self.w - 2 * M - 8 * (columns - 1)) / columns, (BOTTOM - top - 8 * (rows - 1)) / rows - 9

        def width(columns):                    # how wide the framing is drawn: the larger the better
            w, h = cell(columns)
            return min(w, h / ratio)
        if not found:
            return
        columns = max(range(1, min(6, len(found)) + 1), key=width)
        w, h = cell(columns)
        step_x, step_y = w + 8, h + 17
        for i, (title, layers) in enumerate(found):
            x, y = M + (i % columns) * step_x, top + (i // columns) * step_y
            self.map(x, y, w, h, layers, grid=False)
            self.text(title, x, y + h + 1.5, step_x - 8, 7.5, 13 if columns < 4 else 10.5, 'accent', True)

    def numbers(self, facts, text):
        """Counts and measures, straight from the data, then the sources and how the atlas was made."""
        from .envirostyle.style_rules import check_series, describe, read_style
        rows = facts[:MAX_ROWS]
        step = min(14.0, (BOTTOM - TOP - 100) / max(1, len(rows)))
        size = min(15.0, step / PT * .55)
        room = self.w - 2 * M
        columns = [(name, M + room * at, room * w) for name, at, w in (
            (tr('Layer'), 0, .42), (tr('Elementi'), .43, .13), (tr('In questa inquadratura'), .57, .2), (tr('Misura'), .78, .13),
            (tr('Classi'), .92, .08))]
        for name, x, w in columns:
            self.text(name, x, TOP - 3, w, 7, 12, 'accent', True, grow=False)
        for i, fact in enumerate(rows):
            y = TOP + 6 + i * step
            self.rule(M, y - step * .16, room)
            name = fact['name'] if len(fact['name']) < 64 else fact['name'][:62] + '…'
            cells = (name, _number(fact['count']) if fact['count'] >= 0 else '–', _number(fact['inside']), fact['measure'] or '–',
                     str(fact['classes']) if fact['classes'] > 1 else '–')
            for cell, (_n, x, w) in zip(cells, columns):
                self.text(cell, x, y, w, step, size, grow=False)
        if len(facts) > len(rows):
            self.atlas.notes.append(tr('… e altri {n}').format(n=len(facts) - len(rows)))
        y = TOP + 14 + len(rows) * step
        conflicts = check_series([{'name': self.title, 'layers': live_layers([self.by_id[f['id']] for f in facts], read_style)}])
        colours = ['• ' + describe(f, tr) for f in conflicts[:5]] or [tr('Ogni significato ha un solo colore in tutto l’atlante.')]
        if len(conflicts) > 5:
            colours.append(tr('… e altri {n}').format(n=len(conflicts) - 5))
        width = (room - 24) / 3
        blocks = ((tr('Fonti'), [self.source or tr('Fonte non indicata.')]),
                  (tr('Metodo'), [text, tr('Sistema di riferimento: {crs}').format(crs=f'{self.crs.authid()} {self.crs.description()}'),
                                  tr('Conteggi e misure vengono dai dati del progetto e non sono una certificazione.'),
                                  'EnviroStyle Studio · ArchiMap']),
                  (tr('Coerenza dei colori'), colours))
        for i, (name, lines) in enumerate(blocks):
            x, body = M + i * (width + 12), '\n'.join(lines)
            self.rule(x, y - 3, width, .8, 'accent')
            self.text(name, x, y, width, 8, 16, 'accent', True, grow=False)
            fits = next((s for s in (15, 14, 12.5, 11.5, 10.5, 9.5) if _tall(body, width, s * self.type) < BOTTOM - y - 9), 8.5)
            self.text(body, x, y + 9, width, BOTTOM - y - 9, fits)


def live_layers(layers, read_style):
    """The open project's layers, read like those of a project file (unsaved styles included)."""
    from .envirostyle.style_rules import _parse
    out = []
    for layer in layers:
        style = QgsMapLayerStyle()
        style.readFromLayer(layer)
        out.append(read_style(_parse(style.xmlData()), layer.name(), layer.id()))
    return out


def build_atlas(project, map_layers, extent, crs, pages=None, facts=None, options=None, *, only=None, name='EnviroStyle | ArchiMap'):
    """pages, facts: the plan and what was read of the map (envirostyle/atlas_plan.py); both are made here when missing.

    options: title, source, format (FORMATS), look (LOOKS), colors {paper, ink, accent, muted, hair}, text (TEXT_SIZES),
    font, grid and areas as in build_sheet(), goal, editable. only: the id of one plate. Returns an Atlas."""
    map_layers = [lyr for lyr in map_layers if lyr is not None and lyr.isValid()]
    if not map_layers:
        raise ValueError(tr('Nessun layer visibile nella mappa.'))
    options = dict(options or {})
    if facts is None:
        from .atlas_facts_qgis import read_map
        facts, options['goal'] = read_map(map_layers, extent, crs)
    if pages is None:
        pages = propose(facts, options.get('goal') or 'generic')
    if not any(p['on'] for p in pages):
        raise ValueError(tr('Nessuna tavola scelta: metti la spunta ad almeno una.'))
    atlas = _Builder(project, map_layers, facts, extent, crs, options).build(pages, only)
    atlas.layout.setName(name)
    return atlas
