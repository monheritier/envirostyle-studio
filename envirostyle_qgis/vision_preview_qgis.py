"""Visual map screenshot comparison for colour-vision accessibility REVIEW.

Uses the actual rendered QGIS preview, not synthetic palettes. Pixel-level
transforms are illustrative approximations (never an accessibility certificate).
No screenshots are uploaded or retained by this feature.
"""
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QImage, QPixmap, QColor, QPalette
from qgis.PyQt.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea, QWidget

from .envirostyle.accessibility import _simulated_rgb
from .i18n import tr


def transform_image(source, mode):
    """Return a SMALL simulated screenshot. Full-deficiency models are only triage."""
    if mode not in ('protan','deutan','tritan','greyscale'):
        raise ValueError('Unknown preview mode')
    image = source.convertToFormat(QImage.Format.Format_ARGB32)
    width = image.width(); height = image.height()
    if width <= 0 or height <= 0:
        raise ValueError('Image not rendered yet')
    out = QImage(width, height, QImage.Format.Format_ARGB32)
    # Cache identical map colours (large flat polygon areas) to avoid cost.
    cache={}
    for y in range(height):
        for x in range(width):
            c=image.pixelColor(x,y)
            ident=(c.red(),c.green(),c.blue())
            new=cache.get(ident)
            if new is None:
                if mode == 'greyscale':
                    # sRGB luminance approximation; for preview only.
                    from .envirostyle.matching import _to_linear, _to_srgb
                    linear = [_to_linear(v/255.) for v in ident]
                    luminance = .2126*linear[0]+.7152*linear[1]+.0722*linear[2]
                    v=round(max(0,min(1,_to_srgb(luminance)))*255)
                    new=QColor(v,v,v)
                else:
                    color='#' + ''.join(f'{v:02X}' for v in ident)
                    new=QColor(_simulated_rgb(color,mode))
                cache[ident]=new
            out.setPixelColor(x,y,QColor(new.red(),new.green(),new.blue(),c.alpha()))
    return out


class VisionPreviewDialog(QDialog):
    def __init__(self, map_canvas, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr('EnviroStyle - Map Vision Check'))
        self.resize(790, 710)
        layout = QVBoxLayout(self)
        heading=QLabel(tr('<b>Vision Check — rendering della proposta</b>'))
        layout.addWidget(heading)
        note=QLabel(tr('Confronto illustrativo di una schermata QGIS, non simulazione clinica e non certificazione. '
                    'Verifica anche etichette, legende, spessori, pattern e descrizioni testuali.'))
        note.setWordWrap(True)
        layout.addWidget(note)
        shot=map_canvas.grab().toImage()
        if shot.isNull():
            raise ValueError('L\'anteprima non e ancora stata renderizzata.')
        shot=shot.scaled(360,270,Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
        scroll=QScrollArea(self); scroll.setWidgetResizable(True)
        body=QWidget(scroll); row=QVBoxLayout(body)
        for label,mode in [('Originale',None),('Protanopia (appross.)','protan'),
                           ('Deuteranopia (appross.)','deutan'),
                           ('Tritanopia (appross.)','tritan'),('Scala di grigi','greyscale')]:
            tile=QWidget(body); line=QHBoxLayout(tile)
            title=QLabel(label,tile); title.setMinimumWidth(210)
            line.addWidget(title)
            img = shot if mode is None else transform_image(shot,mode)
            preview=QLabel(tile)
            preview.setAccessibleName(label+' - confronto visivo')
            preview.setPixmap(QPixmap.fromImage(img))
            border = self.palette().color(QPalette.ColorRole.Mid).name()
            preview.setStyleSheet(f'border:1px solid {border}')
            line.addWidget(preview)
            row.addWidget(tile)
        scroll.setWidget(body);layout.addWidget(scroll)
