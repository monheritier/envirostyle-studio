"""The map as the centre of the window: before and after under one slider, clicks on layers, pins on problems.

MapStage holds the preview canvas at full size. The original map lies on top of it, clipped at the
slider, so both halves show the same place. Anything that floats on the map (layer card, pins) is a
child of the stage and never takes room from it.
"""
from __future__ import annotations

from qgis.PyQt.QtCore import QPoint, QPointF, QRect, QSize, Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor, QPainter, QPen, QPolygonF
from qgis.PyQt.QtWidgets import QLabel, QLayout, QSizePolicy, QToolButton, QWidget
from qgis.core import Qgis, QgsCoordinateTransform, QgsFeatureRequest, QgsGeometry, QgsProject, QgsRectangle, QgsVectorLayer
from qgis.gui import QgsMapToolPan

from .i18n import tr

CLICK_SLACK = 5         # pixels: less movement than this is a click, not a drag
MAX_PIN_FEATURES = 200


class FlowLayout(QLayout):
    """Buttons in a row that continue on the next line when the window is narrow."""

    def __init__(self, parent=None, gap=6):
        super().__init__(parent)
        self._items, self._gap = [], gap
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientations() if hasattr(Qt, 'Orientations') else Qt.Orientation(0)     # qt6-check: skip (Qt5 / Qt6)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._place(QRect(0, 0, width, 0), dry=True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._place(rect)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            if not item.isEmpty():
                size = size.expandedTo(item.minimumSize())
        return size

    def _place(self, rect, dry=False):
        x, y, line = rect.x(), rect.y(), 0
        for item in self._items:
            if item.isEmpty():          # hidden: takes no room
                continue
            hint = item.sizeHint()
            if x > rect.x() and x + hint.width() > rect.right() + 1:
                x, y, line = rect.x(), y + line + self._gap, 0
            if not dry:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._gap
            line = max(line, hint.height())
        return y + line - rect.y()


class PickPan(QgsMapToolPan):
    """Drag to move the map, click to choose what is under the pointer."""

    def __init__(self, canvas, on_click):
        super().__init__(canvas)
        self._canvas, self._on_click, self._start = canvas, on_click, None

    def canvasPressEvent(self, event):
        self._start = event.pos()
        super().canvasPressEvent(event)

    def canvasReleaseEvent(self, event):
        start, self._start = self._start, None
        if start is not None and (event.pos() - start).manhattanLength() < CLICK_SLACK:
            if event.button() == Qt.MouseButton.LeftButton:
                self._on_click(self._canvas, event.pos())
            return                      # the pan tool would move the map under the pointer
        super().canvasReleaseEvent(event)


def layer_at(canvas, pos, slack=5):
    """The topmost vector layer drawn under a pixel of ``canvas``, or None."""
    settings = canvas.mapSettings()
    corner = settings.mapToPixel().toMapCoordinates
    box = QgsRectangle(corner(pos.x() - slack, pos.y() + slack), corner(pos.x() + slack, pos.y() - slack))
    for layer in canvas.layers():
        if not isinstance(layer, QgsVectorLayer) or not layer.isValid() or not layer.isInScaleRange(canvas.scale()):
            continue
        try:
            there = QgsCoordinateTransform(settings.destinationCrs(), layer.crs(), QgsProject.instance()).transformBoundingBox(box)
        except Exception:               # nosec B112 - outside the projection: nothing to pick here
            continue
        area = QgsGeometry.fromRect(there)
        for feature in layer.getFeatures(QgsFeatureRequest().setFilterRect(there).setNoAttributes().setLimit(200)):
            if feature.hasGeometry() and feature.geometry().intersects(area):
                return layer
    return None


class SwipeHandle(QWidget):
    """The line between before and after: drag it, or use the arrow keys."""
    moved = pyqtSignal(float)
    WIDTH = 30

    def __init__(self, parent):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.SplitHCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(tr('Confronto tra prima e dopo'))
        self.setToolTip(tr('Trascina per confrontare prima e dopo'))
        self._drag = None

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        middle, y = self.width() / 2, self.height() / 2
        painter.setPen(QPen(QColor(0, 0, 0, 70), 5))
        painter.drawLine(QPointF(middle, 0), QPointF(middle, self.height()))
        painter.setPen(QPen(QColor('#FFFFFF'), 3))
        painter.drawLine(QPointF(middle, 0), QPointF(middle, self.height()))
        accent = self.palette().highlight().color()
        painter.setPen(QPen(accent if self.hasFocus() else QColor('#6B7A80'), 3 if self.hasFocus() else 1))
        painter.setBrush(QColor('#FFFFFF'))
        painter.drawEllipse(QPointF(middle, y), 13, 13)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor('#22333A'))
        for side in (-1, 1):
            painter.drawPolygon(QPolygonF([QPointF(middle + side * 9, y), QPointF(middle + side * 3.5, y - 5),
                                           QPointF(middle + side * 3.5, y + 5)]))

    def _at(self, event):
        point = event.position().toPoint() if hasattr(event, 'position') else event.pos()
        return self.mapToParent(point).x()

    def mousePressEvent(self, event):
        self._drag = self._at(event) - self.geometry().center().x()

    def mouseMoveEvent(self, event):
        if self._drag is not None:
            self.moved.emit((self._at(event) - self._drag) / max(1, self.parentWidget().width()))

    def mouseReleaseEvent(self, _event):
        self._drag = None

    def keyPressEvent(self, event):
        step = {Qt.Key.Key_Left: -.05, Qt.Key.Key_Right: .05}.get(event.key())
        if step is None:
            return super().keyPressEvent(event)
        self.moved.emit(self.geometry().center().x() / max(1, self.parentWidget().width()) + step)


class MapStage(QWidget):
    """The preview canvas with everything that floats on it."""

    def __init__(self, canvas, before_canvas, parent=None):
        super().__init__(parent)
        self.setMinimumSize(265, 165)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.canvas, self.before_canvas = canvas, before_canvas
        canvas.setParent(self)
        self.before_box = QWidget(self)             # clips the original at the slider
        before_canvas.setParent(self.before_box)
        self.handle = SwipeHandle(self)
        self.handle.moved.connect(self.set_fraction)
        self.fraction = .5
        self.before_caption, self.after_caption = (QLabel(text, self) for text in (tr('Prima'), tr('Dopo')))
        for caption in (self.before_caption, self.after_caption):
            caption.setObjectName('StageCaption')
            caption.adjustSize()
        self.card = None
        self._pins = []
        self.set_compare(False)
        canvas.extentsChanged.connect(self._place_pins)

    # ---------------------------------------------------------------- before / after
    def set_compare(self, on):
        for widget in (self.before_box, self.handle, self.before_caption, self.after_caption):
            widget.setVisible(on)
        self._arrange()

    def set_fraction(self, fraction):
        self.fraction = min(.97, max(.03, fraction))
        self._arrange()

    def set_card(self, card):
        self.card = card
        card.setParent(self)
        self._arrange()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()
        self._place_pins()

    def _arrange(self):
        width, height, x = self.width(), self.height(), int(self.width() * self.fraction)
        self.canvas.setGeometry(0, 0, width, height)
        self.before_canvas.setGeometry(0, 0, width, height)
        self.before_box.setGeometry(0, 0, x, height)
        self.handle.setGeometry(x - SwipeHandle.WIDTH // 2, 0, SwipeHandle.WIDTH, height)
        for caption in (self.before_caption, self.after_caption):
            caption.adjustSize()
        self.before_caption.move(max(6, x - self.before_caption.width() - 20), 8)
        self.after_caption.move(min(x + 20, width - self.after_caption.width() - 6), 8)
        self.before_box.raise_()
        self.before_caption.raise_()
        self.after_caption.raise_()
        self.handle.raise_()
        for pin, _place in self._pins:
            pin.raise_()
        if self.card is not None:
            self.card.fit(width, height)
            self.card.raise_()
            if not self.card.isHidden() and self.after_caption.geometry().intersects(self.card.geometry()):
                for caption in (self.before_caption, self.after_caption):       # a small window: both under the card
                    caption.move(caption.x(), min(self.card.geometry().bottom() + 8, height - caption.height() - 8))

    # ---------------------------------------------------------------- pins
    def clear_pins(self):
        for pin, _place in self._pins:
            pin.hide()
            pin.deleteLater()
        self._pins = []

    def show_pins(self, marks):
        """marks: [(number, text, layer, on_click)]; the pin sits on a feature of the layer that is on screen."""
        self.clear_pins()
        for number, text, layer, on_click in marks:
            pin = QToolButton(self)
            pin.setObjectName('MapPin')
            pin.setText(str(number))
            pin.setToolTip(text)
            pin.setAccessibleName(text)
            pin.setCursor(Qt.CursorShape.PointingHandCursor)
            pin.setFixedSize(26, 26)
            pin.clicked.connect(lambda _on=False, run=on_click: run())
            self._pins.append((pin, layer))
        self._place_pins()

    def _place_pins(self, *_):
        taken = []
        for pin, layer in self._pins:
            spot = self._spot(layer, taken)
            pin.setVisible(spot is not None)
            if spot is not None:
                taken.append(spot)
                pin.move(int(spot.x()) - 13, int(spot.y()) - 13)
                pin.raise_()

    def _spot(self, layer, taken):
        """A pixel on a feature of ``layer`` inside the view, away from the other pins."""
        try:
            if not layer.isValid():
                return None
            settings = self.canvas.mapSettings()
            to_map = QgsCoordinateTransform(layer.crs(), settings.destinationCrs(), QgsProject.instance())
            view = self.canvas.extent()
            there = to_map.transformBoundingBox(view, QgsCoordinateTransform.TransformDirection.ReverseTransform
                                                if hasattr(QgsCoordinateTransform, 'TransformDirection')
                                                else QgsCoordinateTransform.ReverseTransform)
            window, best = QgsGeometry.fromRect(there), None
            for feature in layer.getFeatures(QgsFeatureRequest().setFilterRect(there).setNoAttributes().setLimit(MAX_PIN_FEATURES)):
                shown = feature.geometry().intersection(window) if feature.hasGeometry() else QgsGeometry()
                if shown.isEmpty():
                    continue
                middle = shown.interpolate(shown.length() / 2) if layer.geometryType() == Qgis.GeometryType.Line \
                    else shown.pointOnSurface()
                pixel = settings.mapToPixel().transform(to_map.transform(middle.asPoint()))
                spot = QPointF(pixel.x(), pixel.y())
                if not self.rect().contains(spot.toPoint()):
                    continue
                crowded = any((spot - other).manhattanLength() < 40 for other in taken)
                key = (crowded, (spot - QPointF(self.width() / 2, self.height() / 2)).manhattanLength())
                if best is None or key < best[0]:       # the one nearest to the middle that covers no other pin
                    best = (key, spot)
            return best[1] if best is not None else None
        except Exception:               # noqa: BLE001 - a pin is a help, never an error
            return None
