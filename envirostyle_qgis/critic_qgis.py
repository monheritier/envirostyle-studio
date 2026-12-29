"""Map Critic inside QGIS: render the proposed map, judge it, preview each correction.

Rendering runs in QGIS' own background jobs, so the window stays responsive.
Corrections only touch the preview clones; a correction on a layer the
proposal had left alone gets its own clone. Everything then goes through the
same MapMakeoverTransaction as the rest of the proposal: one Apply, one Undo.
"""
from __future__ import annotations

import threading

from qgis.PyQt.QtCore import QObject, QSize, pyqtSignal
from qgis.PyQt.QtGui import QColor, QImage
from qgis.core import (Qgis, QgsCoordinateTransform, QgsFeatureRequest, QgsProject, QgsMapLayerStyle, QgsMapRendererParallelJob, QgsPointXY,
                       QgsRectangle, QgsSingleSymbolRenderer, QgsVectorLayer, QgsVectorLayerSimpleLabeling)

from .envirostyle.critic import critique

RENDER_WIDTH = 200
COUNT_LIMIT = 5000


def _image_bytes(image):
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    ptr = image.constBits()
    ptr.setsize(image.sizeInBytes() if hasattr(image, 'sizeInBytes') else image.byteCount())
    width, height = image.width(), image.height()
    stride = image.bytesPerLine()
    raw = bytes(ptr)
    if stride == width * 4:
        return width, height, raw
    return width, height, b''.join(raw[y * stride:y * stride + width * 4] for y in range(height))


def _geometry(layer):
    if not isinstance(layer, QgsVectorLayer):
        return 'raster'
    kind = layer.geometryType()
    return {Qgis.GeometryType.Point: 'point', Qgis.GeometryType.Line: 'line',
            Qgis.GeometryType.Polygon: 'polygon'}.get(kind, 'other')


def _simple_label_settings(layer):
    if not isinstance(layer, QgsVectorLayer) or not layer.labelsEnabled():
        return None
    labeling = layer.labeling()
    if isinstance(labeling, QgsVectorLayerSimpleLabeling):
        return labeling.settings()
    return None


def layer_info(layer, source_id, extent_out, map_crs=None):
    """What the critic needs to know about one drawn layer (read-only)."""
    geometry = _geometry(layer)
    info = {'id': source_id, 'name': layer.name().replace(' [anteprima EnviroStyle]', ''), 'geometry': geometry,
            'renderer': 'other', 'fill': None, 'stroke': None, 'opaque': False, 'label_buffer': False,
            'count_out': 0, 'scale_limited': layer.hasScaleBasedVisibility()}
    if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
        return info
    renderer = layer.renderer()
    symbol = None
    if isinstance(renderer, QgsSingleSymbolRenderer):
        info['renderer'] = 'single'
        symbol = renderer.symbol()
    elif renderer is not None and hasattr(renderer, 'categories') and renderer.categories():
        info['renderer'] = 'categorized'
        categories = renderer.categories()      # the symbol lives as long as this list
        symbol = categories[0].symbol()
    if symbol is not None:
        color = symbol.color()
        if geometry == 'polygon':
            info['fill'] = color.name() if info['renderer'] == 'single' else None
            info['opaque'] = color.alphaF() * symbol.opacity() * layer.opacity() >= .6
        elif geometry == 'line':
            info['stroke'] = color.name()
    settings = _simple_label_settings(layer)
    if settings is not None:
        info['label_buffer'] = settings.format().buffer().enabled()
        info['label_color'] = settings.format().color().name()
    if geometry in ('point', 'line') and extent_out is not None:
        rect = extent_out
        if map_crs is not None and map_crs.isValid() and layer.crs().isValid() and layer.crs() != map_crs:
            try:   # the filter works in the layer's own coordinates
                rect = QgsCoordinateTransform(map_crs, layer.crs(), QgsProject.instance()).transformBoundingBox(extent_out)
            except Exception:   # noqa: BLE001 - outside the CRS area: count without a filter is still a fair estimate
                rect = layer.extent()
        request = QgsFeatureRequest().setFilterRect(rect).setNoAttributes().setLimit(COUNT_LIMIT)
        request.setFlags(QgsFeatureRequest.Flag.NoGeometry)
        info['count_out'] = sum(1 for _ in layer.getFeatures(request))
    return info


class MapCritic(QObject):
    """Renders the After map at the current and at a 4x wider scale, then critiques it."""

    finished = pyqtSignal(object)      # critique() result, or {'error': str}
    _computed = pyqtSignal(int, object)   # from the worker thread; queued to the window's thread

    def __init__(self, parent=None):
        super().__init__(parent)
        self._jobs = {}
        self._images = {}
        self._labels = None
        self._context = None
        self._generation = 0
        self._computed.connect(self._deliver)

    def running(self):
        return bool(self._jobs)

    def cancel(self):
        self._generation += 1          # a result still being computed is dropped
        for job in self._jobs.values():
            job.cancelWithoutBlocking()
        self._jobs = {}

    def run(self, canvas, layers, id_map, background, protected=()):
        """canvas: the After canvas (its view is judged); layers: drawn layers, top first;
        protected: source layer ids whose colours no correction may change."""
        self.cancel()
        base = canvas.mapSettings()
        extent = canvas.extent()
        if extent.isEmpty() or not layers:
            self.finished.emit({'findings': []})
            return
        ratio = max(.3, min(3, extent.height() / max(extent.width(), 1e-9)))
        size = QSize(RENDER_WIDTH, max(80, int(RENDER_WIDTH * ratio)))
        out = QgsRectangle(extent)
        out.scale(4)
        views = {'current': extent, 'out': out}
        self._images, self._labels = {}, None
        self._context = {'layers': layers, 'id_map': id_map, 'background': background, 'scale': canvas.scale(),
                         'protected': tuple(protected),
                         'out_extent': out, 'crs': base.destinationCrs(), 'settings': {}}
        for name, view in views.items():
            settings = base.__class__(base)
            settings.setOutputSize(size)
            settings.setExtent(view)
            settings.setLayers(list(layers))
            settings.setBackgroundColor(QColor(background))
            if name == 'current':
                engine = settings.labelingEngineSettings()
                try:
                    engine.setFlag(Qgis.LabelingFlag.CollectUnplacedLabels, True)
                except AttributeError:
                    pass
                settings.setLabelingEngineSettings(engine)
            else:
                settings.setFlag(Qgis.MapSettingsFlag.DrawLabeling, False)
            self._context['settings'][name] = settings
            job = QgsMapRendererParallelJob(settings)
            job.finished.connect(lambda n=name, j=job: self._done(n, j))
            self._jobs[name] = job
            job.start()

    def _done(self, name, job):
        if self._jobs.get(name) is not job:
            return    # cancelled or replaced
        self._images[name] = job.renderedImage()
        if name == 'current':
            self._labels = job.takeLabelingResults()
        del self._jobs[name]
        if not self._jobs:
            self._analyse()

    def _label_boxes(self):
        ctx = self._context
        results = self._labels
        if results is None:
            return []
        settings = ctx['settings']['current']
        m2p = settings.mapToPixel()
        colours = {}
        for layer in ctx['layers']:
            s = _simple_label_settings(layer)
            if s is not None:
                colours[layer.id()] = s.format().color().name()
        boxes = []
        for pos in results.labelsWithinRect(settings.visibleExtent()):
            lid = pos.layerID
            if lid not in colours:
                continue
            rect = pos.labelRect
            a = m2p.transform(QgsPointXY(rect.xMinimum(), rect.yMaximum()))
            b = m2p.transform(QgsPointXY(rect.xMaximum(), rect.yMinimum()))
            boxes.append({'layer': ctx['id_map'].get(lid, lid), 'box': (a.x(), a.y(), b.x(), b.y()),
                          'color': colours[lid], 'unplaced': bool(getattr(pos, 'isUnplaced', False))})
        return boxes

    def _analyse(self):
        """QGIS objects are read here; the pixel analysis (pure Python) runs on a worker thread."""
        from .timing import timed
        ctx = self._context
        generation = self._generation
        try:
            with timed('critic: read layers and renders'):
                infos = [layer_info(lyr, ctx['id_map'].get(lyr.id(), lyr.id()), ctx['out_extent'], ctx['crs'])
                         for lyr in ctx['layers']]
                renders = {name: _image_bytes(image) for name, image in self._images.items()}
                boxes = self._label_boxes()
        except Exception as exc:    # the critic advises: it must never break the window
            self.finished.emit({'findings': [], 'error': str(exc)})
            return
        background, scale, protected = ctx['background'], ctx['scale'], ctx.get('protected', ())

        def work():
            try:
                with timed('critic: pixel analysis'):
                    result = critique(infos, renders, boxes, background=background, scale=scale, protected=protected)
            except Exception as exc:    # noqa: BLE001
                result = {'findings': [], 'error': str(exc)}
            self._computed.emit(generation, result)

        threading.Thread(target=work, daemon=True).start()

    def _deliver(self, generation, result):
        if generation == self._generation:      # not cancelled or replaced meanwhile
            self.finished.emit(result)


# ------------------------------------------------------------------ corrections on the preview
def _ensure_clone(bundle, source):
    """The preview clone of ``source``, created when the proposal had left the layer alone."""
    from .makeover_adapter import _source_signature, describe_layer
    lid = source.id()
    if lid in bundle.styled:
        return bundle.styled[lid][1], False
    clone = source.clone()
    clone.setName(source.name() + ' [anteprima EnviroStyle]')
    bundle.styled[lid] = (source, clone)
    bundle.styled_types[lid] = describe_layer(source)['renderer']
    bundle.source_signatures[lid] = _source_signature(source)
    bundle.layers = [clone if lyr.id() == lid else lyr for lyr in bundle.layers]
    return clone, True


def apply_fix(bundle, fix, sources):
    """Apply one correction to the preview; returns an undo record, or None if it does not apply.

    sources: source layer id -> project layer."""
    if fix['type'] == 'draw_order':
        record = {'type': 'draw_order', 'order': getattr(bundle, 'layer_order', None), 'layers': list(bundle.layers)}
        pos = {lid: i for i, lid in enumerate(fix['order'])}
        source_of = {clone.id(): lid for lid, (_src, clone) in bundle.styled.items()}
        bundle.layers = sorted(bundle.layers, key=lambda lyr: pos.get(source_of.get(lyr.id(), lyr.id()), len(pos)))
        bundle.layer_order = list(fix['order'])
        return record
    source = sources.get(fix['layer'])
    if source is None or not isinstance(source, QgsVectorLayer):
        return None
    clone, created = _ensure_clone(bundle, source)
    saved = QgsMapLayerStyle()
    saved.readFromLayer(clone)
    record = {'type': fix['type'], 'layer': fix['layer'], 'created': created, 'style': saved,
              'scale': (clone.hasScaleBasedVisibility(), clone.minimumScale())}
    kind = fix['type']
    if kind in ('area_fill', 'line_colour'):
        renderer = clone.renderer()
        if not isinstance(renderer, QgsSingleSymbolRenderer):
            revert_fix(bundle, record, sources)
            return None
        symbol = renderer.symbol().clone()
        symbol.setColor(QColor(fix['color']))
        renderer.setSymbol(symbol)
    elif kind == 'scale_visibility':
        clone.setScaleBasedVisibility(True)
        clone.setMinimumScale(float(fix['min_scale']))
    elif kind in ('label_buffer', 'label_size'):
        settings = _simple_label_settings(clone)
        if settings is None:
            revert_fix(bundle, record, sources)
            return None
        fmt = settings.format()
        if kind == 'label_buffer':
            buffer = fmt.buffer()
            buffer.setEnabled(True)
            buffer.setSize(float(fix.get('size', 1.0)))
            buffer.setColor(QColor(fix.get('color', '#FFFFFF')))
            fmt.setBuffer(buffer)
        else:
            fmt.setSize(fmt.size() * float(fix.get('factor', .85)))
        settings.setFormat(fmt)
        clone.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    else:
        revert_fix(bundle, record, sources)
        return None
    clone.triggerRepaint()
    return record


def revert_fix(bundle, record, sources):
    if record['type'] == 'draw_order':
        bundle.layers = record['layers']
        bundle.layer_order = record['order']
        return
    lid = record['layer']
    if lid not in bundle.styled:
        return
    source, clone = bundle.styled[lid]
    if record['created']:
        del bundle.styled[lid]
        bundle.styled_types.pop(lid, None)
        bundle.source_signatures.pop(lid, None)
        bundle.layers = [source if lyr.id() == clone.id() else lyr for lyr in bundle.layers]
        return
    record['style'].writeToLayer(clone)
    clone.setScaleBasedVisibility(record['scale'][0])
    clone.setMinimumScale(record['scale'][1])
    clone.triggerRepaint()
