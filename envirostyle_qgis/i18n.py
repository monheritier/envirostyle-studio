"""Internationalisation for EnviroStyle Studio.

The Italian source labels are translated to English automatically for QGIS
installations using English or another non-Italian locale. Users can choose
English or Italian from Language / Lingua in the plugin's More menu.
No network connection is required.
"""
from pathlib import Path
from qgis.PyQt.QtCore import QCoreApplication, QLocale, QSettings, QTranslator
from .i18n_catalog import EN

CONTEXT = 'EnviroStyle'
_translator = None
_active_language = 'it'
LANGUAGE_KEY = 'ui_language'


def language_preference():
    """Return 'auto', 'en' or 'it' from EnviroStyle's own settings."""
    value = str(QSettings('EnviroStyle', 'Studio').value(LANGUAGE_KEY, 'auto') or 'auto').lower()
    return value if value in ('auto', 'en', 'it') else 'auto'


def set_language_preference(language):
    if language not in ('auto', 'en', 'it'):
        raise ValueError('Unsupported UI language')
    QSettings('EnviroStyle', 'Studio').setValue(LANGUAGE_KEY, language)


def qgis_locale():
    """Respect the QGIS locale override; otherwise use the system locale."""
    settings = QSettings()
    override = settings.value('locale/overrideFlag', False)
    if str(override).lower() in ('true', '1', 'yes'):
        locale = settings.value('locale/userLocale', '') or QLocale.system().name()
    else:
        locale = QLocale.system().name()
    return str(locale).split('_', 1)[0].split('-', 1)[0].lower()


def active_language():
    choice = language_preference()
    if choice == 'auto':
        choice = qgis_locale()
    return 'it' if choice == 'it' else 'en'


def tr(text):
    translated = QCoreApplication.translate(CONTEXT, text)
    # Python fallback covers labels added after the prebuilt Qt .qm and dynamic
    # display phrases, without relying on lrelease at runtime.
    if _active_language == 'en' and translated == text:
        return EN.get(text, text)
    return translated


def install_translator():
    """Install the chosen English catalogue or leave the original Italian UI."""
    global _translator, _active_language
    remove_translator()
    _active_language = active_language()
    from .envirostyle import data_nature
    data_nature.TRANSLATE = tr
    if _active_language == 'it':
        return None
    qm = Path(__file__).with_name('i18n') / 'envirostyle_en.qm'
    if not qm.is_file():
        return None  # The bundled Python catalogue is still available.
    translator = QTranslator()
    if translator.load(str(qm)):
        QCoreApplication.installTranslator(translator)
        _translator = translator
        return str(qm)
    return None


def remove_translator():
    global _translator, _active_language
    if _translator is not None:
        QCoreApplication.removeTranslator(_translator)
        _translator = None
    _active_language = 'it'
    try:
        from .envirostyle import data_nature
        data_nature.TRANSLATE = None
    except ImportError:
        pass


def localize_diagnostic(finding):
    """Localize pure-Python Map Doctor findings without changing the engine."""
    if _active_language != 'en':
        return finding
    item = dict(finding)
    name = item.get('layer_id', '')
    # Layer names are user-supplied; preserve their spelling exactly.
    title = item.get('title', '')
    code = item.get('code')
    original_name, sep, remainder = title.partition(': ')
    name = original_name if sep else ''
    if code == 'missing_crs':
        item['title'] = f'{name}: missing or invalid CRS'
    elif code == 'many_categories':
        item['title'] = f'{name}: ' + remainder.replace(' categorie', ' categories')
    elif code == 'thin_line_contrast':
        item['title'] = f'{name}: potentially low contrast'
    elif code == 'similar_roles':
        other = remainder[len('colore simile a '):] if remainder.startswith('colore simile a ') else remainder
        item['title'] = f'{name}: similar colour to {other}'
    else:
        item['title'] = tr(title)
    item['explanation'] = tr(item.get('explanation', ''))
    return item
