"""The layers on the map, and the colour of one of them: click a layer in the card or on the map.

What is chosen here belongs to the proposal (``_layer_overrides``), not to the project: it is seen on
the "after" side and written only with "Applica alla mappa". Layers whose colours carry a value
(risk, temperature, classes in order) are listed but never offered another colour.
"""
from __future__ import annotations

from qgis.PyQt.QtCore import QSize, Qt, QTimer
from qgis.PyQt.QtGui import QColor, QPainter, QPixmap
from qgis.PyQt.QtWidgets import (QColorDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy,
                                 QToolButton, QVBoxLayout, QWidget)
from qgis.core import (Qgis, QgsCoordinateTransform, QgsFeatureRequest, QgsGeometry, QgsProject, QgsRectangle, QgsSingleSymbolRenderer,
                       QgsVectorLayer)

from .envirostyle.tokens import ROLE_LABELS
from .i18n import tr
from .icons import icon, picture

ROLES = ('water', 'green', 'built', 'roads', 'accent')
WIDTH = 238
BACK = (QgsCoordinateTransform.TransformDirection.ReverseTransform if hasattr(QgsCoordinateTransform, 'TransformDirection')
        else QgsCoordinateTransform.ReverseTransform)


def layer_colours(layer, limit=3):
    """The colours a reader sees for the layer (up to ``limit``), without touching its symbols."""
    from .studio import shown_color
    def seen(symbol):
        if symbol is not None and symbol.type() == Qgis.SymbolType.Line and symbol.symbolLayerCount() > 1:
            return symbol.symbolLayer(symbol.symbolLayerCount() - 1).color().name()     # the line above its casing
        return shown_color(symbol)
    renderer = layer.renderer() if isinstance(layer, QgsVectorLayer) else None
    if isinstance(renderer, QgsSingleSymbolRenderer):
        found = [seen(renderer.symbol())]
    elif renderer is not None:                      # categories, classes, rules
        items = renderer.legendSymbolItems()        # kept alive while their symbols are read
        found = [seen(item.symbol()) for item in items if item.symbol() is not None][:limit]
    else:
        found = []
    return [colour for colour in found if colour]


def _swatch(colours, size=QSize(22, 16)):
    pix = QPixmap(size)
    pix.fill(QColor('#C9D1D3') if not colours else QColor(colours[0]))
    painter = QPainter(pix)
    part = size.width() / max(1, len(colours))
    for i, colour in enumerate(colours):
        painter.fillRect(int(i * part), 0, int(part) + 1, size.height(), QColor(colour))
    painter.setPen(QColor(0, 0, 0, 90))
    painter.drawRect(0, 0, size.width() - 1, size.height() - 1)
    painter.end()
    return pix


class LayerCard(QFrame):
    """Overlay on the map: the layers, each with its colour and its eye; below, the one being changed."""

    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.setObjectName('LayerCard')
        self.layer_id = None
        self.rows = {}
        box = QVBoxLayout(self)
        box.setContentsMargins(10, 8, 10, 9)
        box.setSpacing(6)
        self.head = QPushButton(tr('Layer della mappa'))
        self.head.setObjectName('CardHead')
        self.head.setCheckable(True)
        self.head.setChecked(True)
        self.head.setToolTip(tr('Mostra o nascondi l’elenco dei layer'))
        self.head.toggled.connect(lambda _on: self._sync())
        box.addWidget(self.head)
        self.scroll = QScrollArea()
        self.scroll.setObjectName('CardScroll')
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        box.addWidget(self.scroll)
        self.editor = QWidget()
        edit = QVBoxLayout(self.editor)
        edit.setContentsMargins(0, 4, 0, 0)
        edit.setSpacing(6)
        self.name = QLabel()
        self.name.setObjectName('SectionLabel')
        self.name.setWordWrap(True)
        edit.addWidget(self.name)
        chips = QHBoxLayout()
        chips.setSpacing(5)
        self.chips = {}
        for role in ROLES:
            chip = QToolButton()
            chip.setObjectName('ColourChip')
            chip.setCheckable(True)
            chip.setFixedSize(30, 30)
            chip.setAccessibleName(tr(ROLE_LABELS[role]))
            chip.clicked.connect(lambda _on=False, r=role: self.studio._override_layer(self.layer_id, role=r))
            self.chips[role] = chip
            chips.addWidget(chip)
        chips.addStretch(1)
        edit.addLayout(chips)
        self.note = QLabel()
        self.note.setObjectName('Muted')
        self.note.setWordWrap(True)
        edit.addWidget(self.note)
        self.other = QPushButton(tr('Altro colore…'))
        self.other.clicked.connect(lambda _on=False: self._choose())
        self.keep = QPushButton(tr('Lascia com’è'))
        self.keep.setToolTip(tr('Questo layer conserva il suo stile attuale'))
        self.keep.clicked.connect(lambda _on=False: self.studio._override_layer(self.layer_id, keep=True))
        self.auto = QPushButton(tr('Torna alla proposta'))
        self.auto.clicked.connect(lambda _on=False: self.studio._override_layer(self.layer_id))
        self.symbol = QPushButton(tr('Cambia simbolo…'))
        self.symbol.clicked.connect(lambda _on=False: self.studio._verify_go('symbols', self.layer_id))
        for button in (self.other, self.keep, self.auto, self.symbol):
            button.setObjectName('CardAction')
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            edit.addWidget(button)
        box.addWidget(self.editor)
        self._sync()

    # ---------------------------------------------------------------- what is shown
    def fill(self):
        """Read the layers again: in the project's order, the hidden ones too (their eye brings them back)."""
        root = QgsProject.instance().layerTreeRoot()
        shown = list(self.studio.iface.mapCanvas().layers())
        ids = {layer.id() for layer in shown}
        hidden = [node.layer() for node in root.findLayers()
                  if node.layer() is not None and node.layer().id() not in ids and not node.itemVisibilityChecked()]
        bundle = getattr(self.studio, '_bundle', None)
        styled = bundle.styled if bundle is not None and self.studio._tab_key() == 'palette' else {}
        page = QWidget()
        page.setObjectName('CardPage')
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(1)
        self.rows = {}
        for layer in shown + hidden:
            lid = layer.id()
            row = QHBoxLayout()
            row.setSpacing(4)
            button = QPushButton(layer.name())
            button.setObjectName('LayerRow')
            button.setCheckable(True)
            button.setChecked(lid == self.layer_id)
            button.setIcon(picture(_swatch(layer_colours(styled[lid][1] if lid in styled else layer))))
            button.setIconSize(QSize(22, 16))
            button.setToolTip(layer.name())
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            button.setEnabled(lid in ids and isinstance(layer, QgsVectorLayer))
            button.clicked.connect(lambda _on=False, i=lid: self.studio._open_layer_card(None if i == self.layer_id else i))
            row.addWidget(button, 1)
            node = root.findLayer(lid)
            if node is not None:
                eye = QToolButton()
                eye.setObjectName('LayerEye')
                eye.setCheckable(True)
                eye.setChecked(lid in ids)
                eye.setIcon(icon('eye' if lid in ids else 'eye-off', self))
                eye.setToolTip(tr('Mostra o nascondi il layer, anche in QGIS'))
                eye.setAccessibleName(eye.toolTip() + ': ' + layer.name())
                eye.clicked.connect(lambda on=False, i=lid: self._toggle_layer(i, on))
                row.addWidget(eye)
            box.addLayout(row)
            self.rows[lid] = button
        box.addStretch(1)
        old = self.scroll.takeWidget()
        self.scroll.setWidget(page)
        if old is not None:             # the button being clicked may live inside it
            old.hide()
            old.deleteLater()
        self._sync()

    @staticmethod
    def _toggle_layer(layer_id, on):
        node = QgsProject.instance().layerTreeRoot().findLayer(layer_id)
        if node is not None:
            node.setItemVisibilityChecked(on)

    def open(self, layer_id):
        self.layer_id = layer_id
        if layer_id is not None:
            self.head.setChecked(True)
        for lid, button in self.rows.items():
            button.setChecked(lid == layer_id)
        self._sync()

    def _sync(self):
        layer = QgsProject.instance().mapLayer(self.layer_id) if self.layer_id else None
        opened = self.head.isChecked()
        self.head.setIcon(icon('chevron-down' if opened else 'chevron-right', self))
        self.scroll.setVisible(opened)
        self.editor.setVisible(opened and layer is not None)
        if layer is not None:
            self._sync_editor(layer)
        parent = self.parentWidget()
        if parent is not None:
            self.fit(parent.width(), parent.height())

    def _sync_editor(self, layer):
        from .envirostyle.data_nature import explain
        studio = self.studio
        override = studio._layer_overrides.get(self.layer_id) or {}
        candidate = studio._effective(studio._candidate()) or {}
        colours = candidate.get('map_roles') or {}
        plain = isinstance(layer.renderer(), QgsSingleSymbolRenderer)
        verdict = {'nature': 'qualitative'}
        if not plain:
            from .adjacency_qgis import layer_nature
            verdict = layer_nature(layer)
        protected = verdict['nature'] != 'qualitative'
        self.name.setText(layer.name())
        for role, chip in self.chips.items():
            colour = colours.get(role, '#CCCCCC')
            chip.setStyleSheet(f'background:{colour};')
            chip.setToolTip(f'{tr(ROLE_LABELS[role])} {colour}')
            chip.setChecked(override.get('role') == role)
            chip.setVisible(plain)
        self.other.setVisible(plain)
        self.keep.setVisible(not protected and not override.get('keep'))
        self.auto.setVisible(bool(override))
        self.note.setText(
            explain(verdict) if protected else
            tr('Lasciato com’è.') if override.get('keep') else
            tr('Colore scelto: {hex}').format(hex=override['color']) if override.get('color') else
            '' if plain else tr('Le categorie prendono i colori della palette. Per sceglierli uno a uno: «Cambia simbolo».'))
        self.note.setVisible(bool(self.note.text()))

    def _choose(self):
        layer = QgsProject.instance().mapLayer(self.layer_id)
        if layer is None:
            return
        now = (self.studio._layer_overrides.get(self.layer_id) or {}).get('color') or (layer_colours(layer) or ['#4C9DB5'])[0]
        colour = QColorDialog.getColor(QColor(now), self.studio, tr('Colore di «{name}»').format(name=layer.name()))
        if colour.isValid():
            self.studio._override_layer(self.layer_id, color=colour.name().upper())

    def fit(self, width, height):
        """As tall as its content, never taller than the map."""
        page = self.scroll.widget()
        room = height - 24
        rest = self.head.sizeHint().height() + 30 + (self.editor.sizeHint().height() if self.editor.isVisibleTo(self) else 0)
        wanted = page.sizeHint().height() + 2 if page is not None else 0
        self.scroll.setFixedHeight(max(28, min(wanted, room - rest)))
        self.setFixedWidth(min(WIDTH, max(160, width - 24)))
        self.adjustSize()
        self.move(width - self.width() - 12, 12)


def paint_layer(bundle, source, colour):
    """One colour on the preview clone of ``source``: the symbol keeps its shape, width and outline."""
    from .critic_qgis import _ensure_clone
    clone, _new = _ensure_clone(bundle, source)
    renderer = clone.renderer()
    if not isinstance(renderer, QgsSingleSymbolRenderer):
        renderer = source.renderer()
        if not isinstance(renderer, QgsSingleSymbolRenderer):
            return False
    symbol = renderer.symbol().clone()
    symbol.setColor(QColor(colour))
    for part in symbol.symbolLayers():
        if hasattr(part, 'setColor2'):          # a gradient has two colours: the one asked for, exactly, takes both
            part.setColor2(QColor(colour))
    clone.setRenderer(QgsSingleSymbolRenderer(symbol))
    clone.triggerRepaint()
    return True


class LayerCardMixin:
    """The Studio's side: which layers were given a colour of their own in the proposal."""

    def _open_layer_card(self, layer_id, near=None):
        if layer_id is not None and self.current_section() != 'colors':
            self._go_section('colors')
        self.layer_card.open(layer_id)
        self._focus_layer(layer_id, near)

    def _layer_view(self, layer, near=None):
        """Where to look to see ``layer`` change colour: all of it when it is small, otherwise one of its
        features, large enough to be read. None when the view of QGIS already shows it best."""
        main = self.iface.mapCanvas().extent()
        try:
            bounds = self._preview_bounds(layer)
            if bounds.isNull() or not bounds.isFinite() or main.isEmpty():
                return None
            least = QgsRectangle(main)
            least.scale(.06)
            if near is None and (not bounds.intersects(main) or bounds.width() * bounds.height() < .4 * main.width() * main.height()):
                view = bounds
            else:
                feature = self._typical_feature(layer, near or main, whole=near is None)
                if feature is None:
                    return bounds           # hardly anything of it here: all of the layer
                view = feature
                view.scale(1.7)
                most = QgsRectangle(main)
                most.scale(.45)
                least.scale(2)
                if view.width() > most.width() or view.height() > most.height():
                    view = most if near is None and layer.geometryType() == Qgis.GeometryType.Point else QgsRectangle.fromCenterAndSize(
                        view.center(), most.width(), most.height())
        except Exception:               # noqa: BLE001 - outside the projection: the view stays as it is
            return None
        if view.width() < least.width() and view.height() < least.height():
            view = QgsRectangle.fromCenterAndSize(view.center(), least.width(), least.height())
        if self.layer_card.isVisible():                 # what matters must not end up under the card
            covered = min(.45, (self.layer_card.width() + 20) / max(1, self.preview.width()))
            view.setXMaximum(view.xMaximum() + view.width() * covered / (1 - covered))
        return view

    def _typical_feature(self, layer, where, whole=False):
        """The box, in map coordinates, of the largest piece of ``layer`` inside ``where``."""
        crs = self.iface.mapCanvas().mapSettings().destinationCrs()
        to_map = QgsCoordinateTransform(layer.crs(), crs, QgsProject.instance())
        there = to_map.transformBoundingBox(where, BACK)
        window = QgsGeometry.fromRect(there)
        best = None
        for feature in layer.getFeatures(QgsFeatureRequest().setFilterRect(there).setNoAttributes().setLimit(400)):
            shown = feature.geometry().intersection(window) if feature.hasGeometry() else QgsGeometry()
            if not shown.isEmpty() and not whole:
                shown = QgsGeometry(feature.geometry())     # the one clicked, all of it
            if shown.isEmpty():
                continue
            size = shown.area() or shown.length()       # what is really drawn there, not the box around it
            if best is None or size > best[0]:
                best = (size, shown)
        if best is None:
            return None
        size, shown = best
        if whole and shown.type() == Qgis.GeometryType.Polygon and size < .004 * there.width() * there.height():
            return None                                 # a speck: the layer is better seen elsewhere
        box = shown.boundingBox()
        middle = there.center() if not whole else shown.pointOnSurface().asPoint() if shown.type() == Qgis.GeometryType.Polygon else box.center()
        reach, room = max(box.width(), box.height()), max(there.width(), there.height())
        if not whole:
            seen = to_map.transformBoundingBox(self.iface.mapCanvas().extent(), BACK)
            room = max(seen.width(), seen.height())
        if reach > .45 * room:    # a long river: look where it is, not at the middle of its box
            box = QgsRectangle.fromCenterAndSize(middle, reach / 2, reach / 2)
        return to_map.transformBoundingBox(box)

    def _focus_layer(self, layer_id, near=None):
        """Zoom the preview on a layer, so that its new colour is seen; None goes back to the view of QGIS."""
        if layer_id == self._focused:
            return
        layer = QgsProject.instance().mapLayer(layer_id) if layer_id else None
        self._focused = layer_id if layer is not None else None
        self.whole_btn.setVisible(self._focused is not None)
        self._source_for_extent = '__map__'
        self._frame_map(near)
        self.preview.refresh()

    def _frame_map(self, near=None):
        """The preview of the whole map looks where QGIS looks, or at the layer chosen in the card."""
        layer = QgsProject.instance().mapLayer(self._focused) if self._focused else None
        view = self._layer_view(layer, near) if layer is not None else None
        self._compare_syncing = True
        try:
            for canvas in (self.preview, self.before_canvas):
                canvas.setExtent(view or self.iface.mapCanvas().extent())
        finally:
            self._compare_syncing = False
        if self.before_box.isVisible():
            self.before_canvas.refresh()

    def _override_layer(self, layer_id, **choice):
        """role=, color= or keep=True; nothing puts the layer back in the proposal."""
        if layer_id is None:
            return
        if choice:
            self._layer_overrides[layer_id] = choice
        else:
            self._layer_overrides.pop(layer_id, None)
        self.layer_card._sync()
        self._request_preview()

    def _override_options(self):
        """layer_options for build_map_preview()."""
        return {lid: ({'enabled': False} if choice.get('keep') else {'role': choice['role']})
                for lid, choice in self._layer_overrides.items() if choice.get('keep') or choice.get('role')}

    def _paint_overrides(self, bundle, layers):
        for source in layers:
            colour = (self._layer_overrides.get(source.id()) or {}).get('color')
            if colour and isinstance(source, QgsVectorLayer):
                paint_layer(bundle, source, colour)

    def _map_clicked(self, canvas, pos):
        """A click on the map opens the card of the layer under the pointer."""
        from .map_stage import layer_at
        if self.current_section() not in ('home', 'colors', 'verify'):
            return
        layer = layer_at(canvas, pos)
        if layer is None:
            self.layer_card.open(None)
            return
        styled = self._bundle.styled if self._bundle is not None else {}
        source = next((lid for lid, (_source, clone) in styled.items() if clone is layer or clone.id() == layer.id()), layer.id())
        settings = canvas.mapSettings()
        corner = settings.mapToPixel().toMapCoordinates
        near = QgsRectangle(corner(pos.x() - 5, pos.y() + 5), corner(pos.x() + 5, pos.y() - 5))
        # the click is still being handled by the canvas: move it once it is over
        QTimer.singleShot(0, lambda: self._open_layer_card(source, near))
