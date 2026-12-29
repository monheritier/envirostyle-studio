"""Names that work on QGIS 3.34 (Qt5) and QGIS 4.x (Qt6).

QGIS >= 3.38 uses QMetaType.Type for QgsField; PyQt6 has no QVariant.Int /
QVariant.String at all. Older QGIS 3.34/3.36 still expect QVariant.Type.
"""
from qgis.core import Qgis, QgsLayoutItemPicture, QgsSymbolLayer

if Qgis.QGIS_VERSION_INT >= 33800:
    from qgis.PyQt.QtCore import QMetaType
    INT = QMetaType.Type.Int
    STRING = QMetaType.Type.QString
else:  # QGIS 3.34 / 3.36 (Qt5 only)
    from qgis.PyQt.QtCore import QVariant
    INT = QVariant.Int        # qt6-check: skip (branch never runs on Qt6)
    STRING = QVariant.String  # qt6-check: skip (branch never runs on Qt6)

# QGIS 3.34 has these two under their older names
if hasattr(Qgis, 'PictureFormat'):
    PICTURE_SVG, PICTURE_RASTER = Qgis.PictureFormat.SVG, Qgis.PictureFormat.Raster
else:
    PICTURE_SVG, PICTURE_RASTER = QgsLayoutItemPicture.Format.FormatSVG, QgsLayoutItemPicture.Format.FormatRaster
STROKE_WIDTH = getattr(QgsSymbolLayer.Property, 'StrokeWidth', None)
if STROKE_WIDTH is None:
    STROKE_WIDTH = QgsSymbolLayer.Property.PropertyStrokeWidth


def is_string(field):
    """True for text fields, whatever the Qt/QGIS version."""
    return field.type() == STRING
