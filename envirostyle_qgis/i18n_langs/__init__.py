"""Extra interface languages. Each module (fr, es, de, pt) maps a source
number (sources.py) to its translation; missing texts fall back to English."""
import importlib

from .sources import SOURCES

LANGUAGE_NAMES = (('en', 'English'), ('it', 'Italiano'), ('fr', 'Français'),
                  ('es', 'Español'), ('de', 'Deutsch'), ('pt', 'Português'))
EXTRA = ('fr', 'es', 'de', 'pt')
_CACHE = {}


def catalog(lang):
    """Italian source text -> translation in `lang` (empty for unknown languages)."""
    if lang not in _CACHE:
        table = {}
        if lang in EXTRA:
            try:
                table = importlib.import_module('.' + lang, __name__).T
            except ImportError:
                table = {}
        _CACHE[lang] = {SOURCES[i]: text for i, text in table.items() if i in SOURCES}
    return _CACHE[lang]
