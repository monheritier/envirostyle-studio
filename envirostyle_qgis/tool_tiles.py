"""The icon drawn for the coffee link of the Studio."""
from __future__ import annotations

from qgis.PyQt.QtCore import QPointF, QRectF, Qt
from qgis.PyQt.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _canvas(size=48):
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    return pix, p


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
