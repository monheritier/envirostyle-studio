"""Conservative, non-destructive color-only restyling of *local thematic* rasters.

This never reclassifies pixel values, touches raster data or tries to tint
RGB orthophotos/WMS services. The caller passes a QgsRasterLayer CLONE.
"""

from __future__ import annotations

from qgis.PyQt.QtGui import QColor
from qgis.core import (
    QgsRasterLayer, QgsSingleBandPseudoColorRenderer, QgsSingleBandGrayRenderer,
    QgsPalettedRasterRenderer, QgsRasterShader, QgsColorRampShader,
)
from .envirostyle.thematic import class_colors, numeric_break_colors

NETWORK_PROVIDERS = {'wms', 'arcgismapserver', 'xyz', 'vtpk'}
MAX_RASTER_CLASSES = 128


def raster_kind(layer):
    if not isinstance(layer, QgsRasterLayer) or not layer.isValid():
        return None
    if str(layer.providerType()).lower() in NETWORK_PROVIDERS:
        return 'raster_service'
    renderer = layer.renderer()
    if isinstance(renderer, QgsSingleBandPseudoColorRenderer):
        return 'raster_pseudocolor'
    if isinstance(renderer, QgsPalettedRasterRenderer):
        return 'raster_paletted'
    if isinstance(renderer, QgsSingleBandGrayRenderer):
        return 'raster_gray'
    return 'raster_rgb'


def _clamped_colors(preset, count, category=False, divergent=False):
    """Use a deterministic anchor ramp while keeping all class/value breaks."""
    if count < 1 or count > MAX_RASTER_CLASSES:
        raise ValueError(f'Raster con {count} classi: limite sicuro {MAX_RASTER_CLASSES}.')
    # class_colors is intentionally bounded to 12 explicit steps; sample a
    # 12-stop perceptual reference when a raster has more than 12 entries.
    if category and count>32:
        raise ValueError('Troppe classi nominali per un set cromatico distinguibile (>32). Visualizzazione originale preservata.')
    if count <= 32:
        return class_colors(preset, count,
                            kind='categorized' if category else 'graduated',
                            divergent=divergent)
    palette = class_colors(preset, 12,
                           kind='categorized' if category else 'graduated',
                           divergent=divergent)
    if category:
        raise ValueError('Palette categoriale troppo numerosa.')
    from .envirostyle.matching import to_oklch, _make_oklch
    from .envirostyle.matching import clean_hex
    # Interpolated sampled colour stops in OKLCH; no value changes.
    result = []
    for i in range(count):
        x = i * (len(palette)-1)/max(1,count-1)
        idx = min(int(x), len(palette)-2)
        a, b = to_oklch(clean_hex(palette[idx])), to_oklch(clean_hex(palette[idx+1]))
        w = x-idx
        dh = ((b[2]-a[2]+180)%360)-180
        result.append(_make_oklch(a[0]*(1-w)+b[0]*w,
                                  a[1]*(1-w)+b[1]*w,
                                  (a[2]+dh*w)%360))
    return result


def raster_definitions(layer):
    """The numeric values and labels that must remain identical after recolor."""
    renderer = layer.renderer()
    if isinstance(renderer, QgsSingleBandPseudoColorRenderer):
        shader = renderer.shader()
        ramp = shader.rasterShaderFunction() if shader else None
        if not isinstance(ramp, QgsColorRampShader):
            raise ValueError('Shader raster non compatibile.')
        return ('pseudocolor', int(renderer.band()),
                tuple((float(it.value), str(it.label)) for it in ramp.colorRampItemList()),
                str(ramp.colorRampType()))
    if isinstance(renderer, QgsPalettedRasterRenderer):
        if hasattr(renderer,'multiValueClasses') and renderer.multiValueClasses():
            raise ValueError('Raster con classi multivalore: non toccato per preservare le definizioni.')
        return ('paletted', int(renderer.band()),
                tuple((float(it.value), str(it.label)) for it in renderer.classes()))
    if isinstance(renderer, QgsSingleBandGrayRenderer):
        ce = renderer.contrastEnhancement()
        if ce is None:
            raise ValueError('Raster grayscale senza limiti di visualizzazione affidabili.')
        return ('gray', int(renderer.band()), float(ce.minimumValue()),float(ce.maximumValue()))
    raise ValueError('Renderer raster non supportato: RGB/WMS/immagine invariata.')


def _copy_common(source, dest):
    """Copy renderer-level opacity and alpha-band, not pixel values."""
    if hasattr(dest, 'copyCommonProperties'):
        try:
            # QGIS native method also covers raster transparency and min/max
            # origin, which generic getters below do not fully capture.
            dest.copyCommonProperties(source)
            return
        except (TypeError, RuntimeError, AttributeError):
            pass
    for getter, setter in (('opacity','setOpacity'),('alphaBand','setAlphaBand'),
                           ('nodataColor','setNodataColor')):
        if hasattr(source,getter) and hasattr(dest,setter):
            try:
                getattr(dest,setter)(getattr(source,getter)())
            except (TypeError,RuntimeError,ValueError):
                pass


def recolor_raster_clone(clone, preset):
    """Recolour cloned local raster, preserving existing breaks or range."""
    mode = raster_kind(clone)
    if mode not in ('raster_pseudocolor', 'raster_paletted', 'raster_gray'):
        raise ValueError('Solo raster tematici locali (pseudocolor, paletted, gray).')
    before = raster_definitions(clone)
    renderer = clone.renderer()
    if mode == 'raster_pseudocolor':
        ramp = renderer.shader().rasterShaderFunction()
        items = list(ramp.colorRampItemList())
        if not items: raise ValueError('Rampa raster senza stop colore.')
        values = [float(it.value) for it in items]
        if values != sorted(values): raise ValueError('Rampa con valori non ordinati.')
        colors = (numeric_break_colors(preset,values) if min(values)<0<max(values)
                  else _clamped_colors(preset,len(items),divergent=False))
        new_items=[]
        for old,color in zip(items,colors):
            qc = QColor(color)
            qc.setAlpha(old.color.alpha())
            new_items.append(QgsColorRampShader.ColorRampItem(old.value, qc, old.label))
        ramp.setColorRampItemList(new_items)
    elif mode == 'raster_paletted':
        classes = list(renderer.classes())
        if not classes: raise ValueError('Raster categoriale vuoto.')
        colors = _clamped_colors(preset,len(classes),category=True)
        replacement=[]
        for old,color in zip(classes,colors):
            qc=QColor(color)
            qc.setAlpha(old.color.alpha())
            replacement.append(QgsPalettedRasterRenderer.Class(old.value,qc,old.label))
        new_renderer = QgsPalettedRasterRenderer(clone.dataProvider(),renderer.band(),replacement)
        _copy_common(renderer,new_renderer)
        clone.setRenderer(new_renderer)
    else:
        # Single-band gray has a numeric display range, not categories. Its
        # contrast enhancement bounds must be explicit; never guess from pixels.
        _, band, lo, hi = before
        if not (lo < hi and abs(lo) < 1e15 and abs(hi)<1e15):
            raise ValueError('Intervallo min/max non disponibile: raster invariato.')
        positions=[lo+(hi-lo)*i/6 for i in range(7)]
        colors=numeric_break_colors(preset,positions)
        fcn=QgsColorRampShader()
        # QGIS 3.38+ uses Qgis.ShaderInterpolationMethod.Linear;
        # QGIS 3.34 retains QgsColorRampShader.Type.Interpolated.
        # Both scoped names work without Qt5-only, unscoped enum aliases.
        from qgis.core import Qgis
        if hasattr(Qgis, 'ShaderInterpolationMethod'):
            interpolation = Qgis.ShaderInterpolationMethod.Linear
        else:
            interpolation = QgsColorRampShader.Type.Interpolated
        fcn.setColorRampType(interpolation)
        # Positions were established from the original gray display range.
        fcn.setColorRampItemList([QgsColorRampShader.ColorRampItem(x,QColor(col),f'{x:g}')
                                   for x,col in zip(positions,colors)])
        shader=QgsRasterShader()
        shader.setRasterShaderFunction(fcn)
        new_renderer=QgsSingleBandPseudoColorRenderer(clone.dataProvider(),band,shader)
        _copy_common(renderer,new_renderer)
        clone.setRenderer(new_renderer)
        # The renderer type intentionally changes: there are no class breaks
        # or labels to preserve, but the original numeric view range is fixed.
    if mode != 'raster_gray' and raster_definitions(clone) != before:
        raise RuntimeError('Valori o etichette della legenda raster alterati: operazione annullata.')
    clone.triggerRepaint()
    return {'type':mode,'classes':len(colors),'original_definitions':before,
            'note':'Ricolorazione cartografica; i dati e i valori raster sono invariati.'}
