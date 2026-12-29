"""Interface icons: Lucide (ISC licence, see icons/lucide/LICENSE.txt), drawn as SVG in the colour of QGIS' theme.

The same line icons React projects use (react-icons ships them too), without React: plain SVG files
recoloured at load time, so they follow QGIS' light or dark theme.
"""
from __future__ import annotations

from pathlib import Path

from qgis.PyQt.QtCore import QByteArray, QRectF, Qt
from qgis.PyQt.QtGui import QColor, QIcon, QPainter, QPixmap
from qgis.PyQt.QtSvg import QSvgRenderer

FOLDER = Path(__file__).resolve().parent / 'icons' / 'lucide'
_CACHE = {}


def available(name):
    return (FOLDER / f'{name}.svg').is_file()


def pixmap(name, color='#3E5C6B', size=20):
    key = (name, color, size)
    if key in _CACHE:
        return _CACHE[key]
    svg = (FOLDER / f'{name}.svg').read_text(encoding='utf-8').replace('currentColor', color)
    renderer = QSvgRenderer(QByteArray(svg.encode('utf-8')))
    ratio = 2                                   # crisp on high-DPI screens
    pix = QPixmap(size * ratio, size * ratio)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    renderer.render(painter, QRectF(0, 0, size * ratio, size * ratio))
    painter.end()
    pix.setDevicePixelRatio(ratio)
    _CACHE[key] = pix
    return pix


def picture(pixmap_):
    """An icon that Qt does not tint when its row is selected: a palette must keep its colours."""
    out = QIcon(pixmap_)
    out.addPixmap(pixmap_, QIcon.Mode.Selected)
    return out


def icon(name, widget=None, size=20):
    """An icon in the text colour of ``widget`` (or of the application when none is given)."""
    from qgis.PyQt.QtGui import QPalette
    from qgis.PyQt.QtWidgets import QApplication
    palette = (widget.palette() if widget is not None else QApplication.palette())
    color = palette.color(QPalette.ColorGroup.Active, QPalette.ColorRole.Text).name()
    out = QIcon()
    out.addPixmap(pixmap(name, color, size), QIcon.Mode.Normal)
    out.addPixmap(pixmap(name, color, size), QIcon.Mode.Selected)
    out.addPixmap(pixmap(name, QColor(color).lighter(180).name(), size), QIcon.Mode.Disabled)
    return out
