"""Icons drawn for the Studio (section bar, home cards, the coffee link)."""
from __future__ import annotations

from qgis.PyQt.QtCore import QPointF, QRectF, Qt
from qgis.PyQt.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from qgis.core import QgsApplication


def _canvas(size=48):
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    return pix, p


def eye_icon():
    pix, p = _canvas()
    path = QPainterPath(QPointF(4, 24))
    path.quadTo(QPointF(24, 4), QPointF(44, 24))
    path.quadTo(QPointF(24, 44), QPointF(4, 24))
    p.setPen(QPen(QColor('#3E5C6B'), 3))
    p.drawPath(path)
    for i, c in enumerate(('#D55E00', '#009E73', '#0072B2')):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c))
        p.drawPie(QRectF(15, 15, 18, 18), int(90 * 16 + i * 120 * 16), 120 * 16)
    p.setBrush(QColor('#1F2D33'))
    p.drawEllipse(QRectF(21, 21, 6, 6))
    p.end()
    return QIcon(pix)


def coffee_icon(colour='#8A5A3B'):
    """A small cup with steam, drawn (the ☕ emoji renders as a coloured dot in some Qt fonts)."""
    pix, p = _canvas()
    ink = QColor(colour)
    p.setPen(QPen(ink, 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(QColor('#F3E6D8'))
    cup = QPainterPath(QPointF(8, 20))
    cup.lineTo(34, 20); cup.lineTo(32, 36); cup.quadTo(QPointF(31, 42), QPointF(25, 42))
    cup.lineTo(17, 42); cup.quadTo(QPointF(11, 42), QPointF(10, 36)); cup.closeSubpath()
    p.drawPath(cup)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawArc(QRectF(29, 23, 12, 11), -90 * 16, 180 * 16)            # handle
    for x in (15, 21, 27):                                              # steam
        steam = QPainterPath(QPointF(x, 15))
        steam.quadTo(QPointF(x - 3, 11), QPointF(x, 8)); steam.quadTo(QPointF(x + 3, 5), QPointF(x, 2))
        p.setPen(QPen(ink, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawPath(steam)
    p.end()
    return QIcon(pix)


def badge_icon():
    pix, p = _canvas()
    path = QPainterPath(QPointF(24, 4))
    path.lineTo(42, 11); path.lineTo(40, 28); path.quadTo(QPointF(36, 40), QPointF(24, 45))
    path.quadTo(QPointF(12, 40), QPointF(8, 28)); path.lineTo(6, 11); path.closeSubpath()
    p.setPen(QPen(QColor('#2C6E49'), 2.5))
    p.setBrush(QColor('#DCEFE2'))
    p.drawPath(path)
    p.setPen(QPen(QColor('#2C6E49'), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawPolyline([QPointF(15, 24), QPointF(22, 31), QPointF(34, 17)])
    p.end()
    return QIcon(pix)


def palette_icon():
    pix, p = _canvas()
    for i, c in enumerate(('#85CED1', '#CED9C9', '#E8D9B5', '#BDA477', '#806044')):
        p.setPen(QPen(QColor('#555'), 1))
        p.setBrush(QColor(c))
        p.drawRoundedRect(QRectF(5 + (i % 3) * 13, 9 + (i // 3) * 16, 12, 14), 2, 2)
    p.setPen(QPen(QColor('#2C6E49'), 3.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(37, 31), QPointF(37, 45)); p.drawLine(QPointF(30, 38), QPointF(44, 38))
    p.end()
    return QIcon(pix)


def qgis_icon(name, fallback=None):
    icon = QgsApplication.getThemeIcon(name)
    if icon.isNull() or icon.pixmap(24, 24).isNull():
        return fallback() if fallback else QIcon()
    return icon




def more_tool_icon(kind, ink='#315661'):
    """Four original vector icons for the Home's compact More Tools gallery.

    Drawn with Qt (no emoji/font/web/SVG asset dependency), crisp in both
    QGIS light and dark themes. The icon ink follows the active Qt text colour.
    """
    names = {'quick': 'sliders-horizontal', 'adjacency': 'shapes', 'options': 'settings', 'create': 'palette'}
    if kind not in names:
        raise ValueError(f'Unknown home tool icon: {kind}')
    from .icons import pixmap
    return QIcon(pixmap(names[kind], QColor(ink).name(), 32))
    pix, p = _canvas(64)      # legacy drawn icons, no longer reached
    stroke = QColor(ink)
    p.setPen(QPen(stroke, 2.8, Qt.PenStyle.SolidLine,
                  Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    if kind == 'quick':
        for n, fill in enumerate(('#85CED1', '#9DBF8B', '#D6B794')):
            y = 10 + 15 * n
            p.setBrush(QColor(fill))
            p.drawRoundedRect(QRectF(8, y, 35, 10), 4, 4)
        p.setBrush(QColor('#FFD88B'))
        glint = QPainterPath(QPointF(49, 8))
        glint.lineTo(53, 17); glint.lineTo(62, 21)
        glint.lineTo(53, 25); glint.lineTo(49, 34)
        glint.lineTo(45, 25); glint.lineTo(36, 21)
        glint.lineTo(45, 17); glint.closeSubpath()
        p.drawPath(glint)
    elif kind == 'adjacency':
        tiles = ((8, 8, '#85CED1'), (33, 8, '#C4D19C'),
                 (8, 33, '#E7C59A'), (33, 33, '#B89DCE'))
        for x, y, fill in tiles:
            p.setBrush(QColor(fill))
            p.drawRoundedRect(QRectF(x, y, 22, 22), 4, 4)
    elif kind == 'options':
        for y, knot in ((14, 23), (32, 43), (50, 17)):
            p.setPen(QPen(stroke, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(9, y), QPointF(55, y))
            p.setBrush(QColor('#85CED1'))
            p.drawEllipse(QRectF(knot - 6, y - 6, 12, 12))
    elif kind == 'create':
        for x, y, fill in ((9, 15, '#85CED1'), (17, 9, '#BDD1B6'), (25, 4, '#E6C7AB')):
            p.setBrush(QColor(fill))
            p.drawRoundedRect(QRectF(x, y, 28, 38), 5, 5)
        p.setPen(QPen(stroke, 3.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(44, 49), QPointF(60, 49))
        p.drawLine(QPointF(52, 41), QPointF(52, 57))
    else:
        p.end()
        raise ValueError(f'Unknown home tool icon: {kind}')
    p.end()
    return QIcon(pix)
