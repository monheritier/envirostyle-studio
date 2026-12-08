"""Experimental ("Lab") features are opt-in.

Off by default: EnviroMatch with local Ollama and the online palette
catalog. (Palette from photo is a primary feature, not Lab.) The core plugin works fully without them.
"""
from qgis.PyQt.QtCore import QSettings

KEY = 'lab/enabled'


def lab_enabled():
    value = QSettings('EnviroStyle', 'Studio').value(KEY, False)
    return str(value).lower() in ('true', '1', 'yes')


def set_lab_enabled(enabled):
    QSettings('EnviroStyle', 'Studio').setValue(KEY, bool(enabled))
