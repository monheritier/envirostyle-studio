"""Palette thumbnails: see the palette on a territory, not as five squares.

* ``sample_map`` draws an instant stylised territory (river, parks, blocks,
  roads, a highlighted site) with the palette, including HC outlines;
* ``ProjectThumbnailer`` then replaces it, one card at a time and in the
  background, with a real render of the user's own visible layers at the
  current map extent (layer clones; the project is never modified).
"""
from __future__ import annotations

import time

from qgis.PyQt.QtCore import QObject, QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from qgis.PyQt.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

SIZE = QSize(224, 100)
BAND = ('background', 'water', 'green', 'built', 'roads', 'accent')


def _pen(color, width):
    pen = QPen(QColor(color))
    pen.setWidthF(width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def sample_map(roles, outlines=None, size=SIZE):
    """Stylised territory painted with the palette roles (instant)."""
    outlines = outlines or {}
    w, h = size.width(), size.height()
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(roles.get('background', '#FFFFFF')))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    def area(role, poly):
        p.setBrush(QBrush(QColor(roles[role])))
        p.setPen(_pen(outlines[role], 1.1) if role in outlines else Qt.PenStyle.NoPen)
        p.drawPolygon(QPolygonF([QPointF(x * w, y * h) for x, y in poly]))

    # parks / green
    area('green', [(0, .58), (.22, .5), (.34, .66), (.3, 1), (0, 1)])
    area('green', [(.7, 0), (1, 0), (1, .28), (.84, .34), (.72, .2)])
    # built blocks
    for bx, by in ((.40, .10), (.52, .10), (.40, .26), (.52, .26), (.64, .44), (.76, .44),
                   (.64, .60), (.76, .60), (.88, .60), (.10, .12), (.22, .12)):
        area('built', [(bx, by), (bx + .09, by), (bx + .09, by + .11), (bx, by + .11)])
    # highlighted site
    area('accent', [(.88, .76), (.98, .76), (.98, .94), (.88, .94)])
    # river
    path = QPainterPath(QPointF(-.02 * w, .36 * h))
    path.cubicTo(QPointF(.25 * w, .30 * h), QPointF(.45 * w, .62 * h), QPointF(1.02 * w, .80 * h))
    if 'water' in outlines:
        p.setPen(_pen(outlines['water'], 9.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
    p.setPen(_pen(roles['water'], 7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)
    # roads
    p.setPen(_pen(roles['roads'], 2.2))
    p.drawLine(QPointF(.36 * w, 0), QPointF(.36 * w, h))
    p.drawLine(QPointF(0, .47 * h), QPointF(w, .40 * h))
    p.drawLine(QPointF(.6 * w, .40 * h), QPointF(.62 * w, h))
    p.end()
    return QPixmap.fromImage(img)


def card(pixmap, roles):
    """The palette as it is chosen: the map above, its six colours large and flat below."""
    w, h, band = SIZE.width(), SIZE.height(), 46
    out = QPixmap(w, h + band)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    shape = QPainterPath()
    shape.addRoundedRect(QRectF(.5, .5, w - 1, h + band - 1), 9, 9)
    p.setClipPath(shape)
    p.drawPixmap(QRectF(0, 0, w, h), pixmap, QRectF(pixmap.rect()))
    colours = [roles[r] for r in BAND if roles.get(r)]
    part = w / max(1, len(colours))
    for i, colour in enumerate(colours):
        p.fillRect(QRectF(i * part, h, part + 1, band), QColor(colour))
    p.setClipping(False)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(_pen('#8A9699', 1))
    p.drawPath(shape)
    p.end()
    return out


class ProjectThumbnailer(QObject):
    """Render real thumbnails of the project, one preset at a time."""
    ready = pyqtSignal(str, QPixmap)

    def __init__(self, canvas, parent=None, max_layers=20):
        super().__init__(parent)
        self.canvas = canvas
        self.max_layers = max_layers
        self.queue = []
        self.job = None
        self._alive = []   # bundles/clones must outlive their render job
        self.cache = {}

    def layers(self):
        from qgis.core import QgsVectorLayer, QgsRasterLayer
        return [lyr for lyr in self.canvas.layers() if lyr.isValid() and
                isinstance(lyr, (QgsVectorLayer, QgsRasterLayer))][:self.max_layers]

    def _watch(self, layers):
        for layer in layers:
            if layer.id() not in getattr(self, '_watched', set()) and hasattr(layer, 'dataChanged'):
                self._watched = getattr(self, '_watched', set()) | {layer.id()}
                layer.dataChanged.connect(self.cache.clear)   # edited data -> fresh thumbnails
                if hasattr(layer, 'layerModified'):
                    layer.layerModified.connect(self.cache.clear)

    def key(self, preset):
        self._watch(self.layers())
        ext = self.canvas.extent()
        return f"{preset['id']}|{sorted(preset['colors'].items())}|{sorted((preset.get('outlines') or {}).items())}|" \
               f"{[lyr.id() for lyr in self.layers()]}|{ext.toString(1)}"

    def request(self, presets):
        """Replace the queue (newest request wins); cached images return immediately."""
        self.queue = []
        for preset in presets:
            k = self.key(preset)
            if k in self.cache:
                self.ready.emit(preset['id'], self.cache[k])
            else:
                self.queue.append((k, preset))
        if self.job is None:
            self._next()

    def cancel(self):
        self.queue = []

    def shutdown(self):
        """Stop for good: wait for the running job before clones are freed."""
        self.queue = []
        self._stopped = True
        job = self.job
        if job is not None:
            try:
                job.finished.disconnect()
            except (TypeError, RuntimeError):
                pass
            job.cancel()          # blocks until the render threads have stopped
        self.job = None
        self._alive = []

    def _next(self):
        from qgis.core import QgsMapRendererParallelJob, QgsMapSettings
        from qgis.PyQt import sip
        from .makeover_adapter import build_map_preview
        if (sip.isdeleted(self) or getattr(self, '_stopped', False) or sip.isdeleted(self.canvas)
                or not self.queue or not self.layers()):
            self.job = None
            return
        k, preset = self.queue.pop(0)
        started = time.monotonic()
        try:
            if preset.get('analysis'):
                from .site_analysis_qgis import build_analysis
                bundle = build_analysis(self.layers(), preset)
            else:
                bundle = build_map_preview(self.layers(), preset, adjacency=3000, scale_rules=False)  # cheap: small layers only
        except Exception:
            self._next()
            return
        if any(sip.isdeleted(lyr) or not lyr.isValid() for lyr in bundle.layers):
            self.job = None       # a layer went away while the queue waited: stop, the next request starts again
            return
        # each card is prepared in the main thread: on a heavy project the drawn territory stays, and QGIS stays free
        cost = time.monotonic() - started
        if cost > .5:
            self.queue = []
        elif cost > .2:
            self.queue = self.queue[:5]
        settings = QgsMapSettings(self.canvas.mapSettings())
        settings.setLayers(bundle.layers)
        settings.setOutputSize(SIZE)
        settings.setBackgroundColor(QColor(preset['colors'].get('background', '#FFFFFF')))
        view = self.canvas.extent()
        view.scale(.6)              # the middle of the map fills the card: colours large enough to be judged
        settings.setExtent(view)
        job = QgsMapRendererParallelJob(settings)
        self._alive.append(bundle)
        self.job = job
        job.finished.connect(lambda k=k, pid=preset['id'], job=job, bundle=bundle: self._done(k, pid, job, bundle))
        job.start()

    def _done(self, k, pid, job, bundle):
        from qgis.PyQt import sip
        if sip.isdeleted(self) or getattr(self, '_stopped', False):
            return    # the render ended after the thumbnailer was closed (an error here aborts QGIS)
        image = job.renderedImage()
        pix = QPixmap.fromImage(image)
        self.cache[k] = pix
        self.ready.emit(pid, pix)
        # Never start the next render inside this job's own finished signal, and keep the job alive
        # until then: deleting or replacing it here crashed QGIS 3.44 (PyQt5) now and then.
        self._finished_job = job
        self.job = None
        QTimer.singleShot(60, self._after_done)      # room for clicks between one card and the next

    def _after_done(self):
        from qgis.PyQt import sip
        if sip.isdeleted(self):
            return
        self._finished_job = None
        # keep only the last few bundles alive (render finished, safe to drop)
        self._alive = self._alive[-3:]
        if self.job is None:      # a request() may already have started the next one
            self._next()
