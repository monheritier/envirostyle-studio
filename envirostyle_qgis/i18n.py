"""Translation helpers.

Source strings are Italian (the plugin's first audience). An English
translation ships in i18n/envirostyle_en.qm and is loaded automatically when
QGIS runs in any non-Italian locale. Update with scripts/update_translations.py.
"""
from pathlib import Path

from qgis.PyQt.QtCore import QCoreApplication, QSettings, QTranslator

CONTEXT = 'EnviroStyle'
_translator = None


def tr(text):
    return QCoreApplication.translate(CONTEXT, text)


def qgis_locale():
    value = QSettings().value('locale/userLocale', '') or ''
    if not value or str(QSettings().value('locale/overrideFlag', False)).lower() not in ('true', '1'):
        from qgis.PyQt.QtCore import QLocale
        value = value or QLocale.system().name()
    return str(value)[:2].lower()


def install_translator():
    """Load the .qm matching QGIS' locale (English for every non-Italian one)."""
    global _translator
    lang = qgis_locale()
    if lang == 'it':
        return None
    qm = Path(__file__).with_name('i18n') / f'envirostyle_{lang}.qm'
    if not qm.is_file():
        qm = Path(__file__).with_name('i18n') / 'envirostyle_en.qm'
    if not qm.is_file():
        return None
    translator = QTranslator()
    if translator.load(str(qm)):
        from .envirostyle import data_nature
        data_nature.TRANSLATE = tr   # pure library messages go through the same catalogue
        QCoreApplication.installTranslator(translator)
        _translator = translator
        return str(qm)
    return None


def remove_translator():
    global _translator
    if _translator is not None:
        QCoreApplication.removeTranslator(_translator)
        _translator = None
