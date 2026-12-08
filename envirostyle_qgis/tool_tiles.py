"""Visible tools: the secondary features as labelled icon tiles.

Grouped as Verifica · Condividi · Crea under the preview, so features that
used to hide in a menu are seen (and understood through their tooltips).
"""
from __future__ import annotations

from qgis.PyQt.QtCore import QPointF, QRectF, QSize, Qt
from qgis.PyQt.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from qgis.PyQt.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QToolButton, QVBoxLayout, QWidget
from qgis.core import QgsApplication

from .i18n import tr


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


def tile(text, icon, tooltip, callback):
    b = QToolButton()
    b.setText(text)
    b.setIcon(icon)
    b.setIconSize(QSize(26, 26))
    b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
    b.setAutoRaise(True)
    b.setToolTip(tooltip)
    b.setAccessibleName(text)
    b.setAccessibleDescription(tooltip)
    b.setMinimumSize(86, 60)
    b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    b.setObjectName('ToolTile')
    b.clicked.connect(callback)
    return b


def group(title, tiles):
    frame = QFrame()
    frame.setObjectName('ToolGroup')
    v = QVBoxLayout(frame)
    v.setContentsMargins(6, 4, 6, 4)
    v.setSpacing(2)
    label = QLabel(title.upper())
    label.setObjectName('ToolGroupTitle')
    v.addWidget(label)
    h = QHBoxLayout()
    h.setSpacing(2)
    for t in tiles:
        h.addWidget(t)
    v.addLayout(h)
    return frame


def build_tool_strip(studio):
    s = studio
    strip = QWidget()
    strip.setObjectName('ToolStrip')
    h = QHBoxLayout(strip)
    h.setContentsMargins(0, 2, 0, 2)
    h.setSpacing(8)
    h.addWidget(group(tr('Verifica'), [
        tile(tr('Accessibilità'), badge_icon(),
             tr('Accessibility Passport della mappa: contrasto, contorni e adiacenze reali in un report HTML. '
                'Controllo preliminare, non una certificazione.'), s._export_passport),
        tile(tr('Visione colori'), eye_icon(),
             tr('Mostra l’anteprima come la vedrebbe una persona con protanopia, deuteranopia o tritanopia '
                '(simulazione indicativa).'), s._vision_check),
        tile(tr('Adiacenze'), qgis_icon('/mIconTopologicalEditing.svg'),
             tr('Controlla quali categorie del layer si toccano davvero e se sono distinguibili.'),
             lambda: s._show_secondary('doctor', run_adjacency=True)),
    ]))
    h.addWidget(group(tr('Condividi'), [
        tile(tr('In QGIS'), qgis_icon('/mActionStyleManager.svg'),
             tr('Installa la palette nello Style Manager (simboli e color ramp) e nei pulsanti colore di QGIS.'),
             lambda: s._install_palettes(all_in_collection=False)),
        tile(tr('Al team'), qgis_icon('/mActionSharing.svg'),
             tr('Crea un repository QGIS Resource Sharing: i colleghi installano e aggiornano le palette con un clic.'),
             s._export_resource_sharing),
        tile(tr('Per il web'), qgis_icon('/mIconWms.svg'),
             tr('Esporta design token per WebGIS e GeoServer: JSON, CSS, SLD, MapLibre, GPL. '
                'Dal menu "Tutte le funzioni" puoi anche controllare uno stile già pubblicato.'), s._export_tokens),
    ]))
    h.addWidget(group(tr('Crea'), [
        tile(tr('Nuova palette'), palette_icon(),
             tr('Crea una palette con l’editor: contrasto e visione dei colori controllati mentre scegli.'),
             lambda: s._open_editor(None)),
        tile(tr('Modifica'), qgis_icon('/mActionToggleEditing.svg'),
             tr('Modifica o duplica la palette selezionata.'),
             lambda: s._open_editor(s._current_palette(base=True))),
        tile(tr('Da token'), qgis_icon('/mActionSharingImport.svg'),
             tr('Importa i colori ufficiali del tuo ente da design token (JSON o CSS).'), s._import_tokens),
    ]))
    return strip
