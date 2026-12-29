"""Internationalisation for EnviroStyle Studio.

Source labels are Italian. The interface follows the QGIS locale: Italian,
English, French, Spanish, German and Portuguese are bundled (see
i18n_langs/); any other locale, and any text missing from a catalogue, falls
back to English. Users can override the language from the Studio's Settings
menu (Language / Lingua). No network connection is required.
"""
from pathlib import Path
from qgis.PyQt.QtCore import QCoreApplication, QLocale, QSettings, QTranslator
from .i18n_catalog import EN
from .i18n_langs.ui_108 import TRANSLATIONS as _UI_108
from .i18n_langs.ui_109 import TRANSLATIONS as _UI_109
from .i18n_langs.ui_110 import TRANSLATIONS as _UI_110
from .i18n_langs.ui_atlas import TRANSLATIONS as _UI_ATLAS
from .i18n_langs.ui_map_first import TRANSLATIONS as _UI_MAP_FIRST
from .i18n_langs.ui_words import TRANSLATIONS as _UI_WORDS
from .i18n_langs import EXTRA, catalog

SUPPORTED = ('it', 'en') + EXTRA
# texts added after the six-language catalogues, newest release last
UI_108 = {code: {**_UI_108.get(code, {}), **_UI_109.get(code, {}), **_UI_110.get(code, {}),
                **_UI_ATLAS.get(code, {}), **_UI_MAP_FIRST.get(code, {}), **_UI_WORDS.get(code, {})}
          for code in set(_UI_108) | set(_UI_109) | set(_UI_110) | set(_UI_ATLAS) | set(_UI_MAP_FIRST) | set(_UI_WORDS)}

CONTEXT = 'EnviroStyle'
_translator = None
_active_language = 'it'
LANGUAGE_KEY = 'ui_language'


def language_preference():
    """Return 'auto', 'en' or 'it' from EnviroStyle's own settings."""
    value = str(QSettings('EnviroStyle', 'Studio').value(LANGUAGE_KEY, 'auto') or 'auto').lower()
    return value if value == 'auto' or value in SUPPORTED else 'auto'


def set_language_preference(language):
    if language != 'auto' and language not in SUPPORTED:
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
    return choice if choice in SUPPORTED else 'en'


def tr(text):
    if text in UI_108.get(_active_language, {}):
        return UI_108[_active_language][text]
    translated = QCoreApplication.translate(CONTEXT, text)
    # Python fallback covers labels added after the prebuilt Qt .qm and dynamic
    # display phrases, without relying on lrelease at runtime.
    if _active_language == 'en' and translated == text:
        return EN.get(text, text)
    if _active_language in EXTRA:
        return catalog(_active_language).get(text) or EN.get(text, text)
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
    if _active_language != 'en':
        return None   # extra languages use the bundled Python catalogues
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
    if _active_language == 'it':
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
