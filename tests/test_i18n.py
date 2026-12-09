"""Validate locale selection and English fallbacks without requiring PyQGIS desktop."""
from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

import pytest


@pytest.fixture
def translated(monkeypatch):
    settings_global = {'locale/userLocale': 'it_IT', 'locale/overrideFlag': False}
    settings_plugin = {}
    installed = []

    class FakeSettings:
        def __init__(self, *args):
            self.values = settings_plugin if args else settings_global

        def value(self, key, default=None):
            return self.values.get(key, default)

        def setValue(self, key, value):
            self.values[key] = value

    class FakeLocale:
        current_name = 'en_US'

        def name(self):
            return self.current_name

        @classmethod
        def system(cls):
            return cls()

    class FakeApplication:
        @staticmethod
        def translate(_context, string):
            return string

        @staticmethod
        def installTranslator(translator):
            installed.append(translator)

        @staticmethod
        def removeTranslator(translator):
            installed.remove(translator)

    class FakeTranslator:
        def load(self, path):
            return Path(path).exists()

    qgis = types.ModuleType('qgis')
    pyqt = types.ModuleType('qgis.PyQt')
    core = types.ModuleType('qgis.PyQt.QtCore')
    core.QSettings = FakeSettings
    core.QLocale = FakeLocale
    core.QCoreApplication = FakeApplication
    core.QTranslator = FakeTranslator
    qgis.PyQt = pyqt
    pyqt.QtCore = core
    monkeypatch.setitem(sys.modules, 'qgis', qgis)
    monkeypatch.setitem(sys.modules, 'qgis.PyQt', pyqt)
    monkeypatch.setitem(sys.modules, 'qgis.PyQt.QtCore', core)
    sys.modules.pop('envirostyle_qgis.i18n', None)
    module = importlib.import_module('envirostyle_qgis.i18n')
    yield module, settings_global, settings_plugin, FakeLocale, installed
    module.remove_translator()
    sys.modules.pop('envirostyle_qgis.i18n', None)


def test_follows_system_not_stale_qgis_user_locale(translated):
    t, _global, _plugin, locale, installed = translated
    locale.current_name = 'en_US'
    assert t.qgis_locale() == 'en'
    assert t.install_translator() is not None
    assert t.tr('Stile') == 'Style'
    assert t.tr('Palette acqua') == 'Water palette'
    assert t.tr('Suggerito per il layer') == 'Recommended for this layer'
    assert len(installed) == 1


def test_respects_qgis_explicit_italian_override(translated):
    t, glob, _, locale, installed = translated
    locale.current_name = 'en_US'
    glob['locale/overrideFlag'] = True
    glob['locale/userLocale'] = 'it_IT'
    assert t.qgis_locale() == 'it'
    assert t.install_translator() is None
    assert t.tr('Stile') == 'Stile'
    assert installed == []


def test_manual_language_switch_is_persistent_and_reversible(translated):
    t, glob, plugin, locale, installed = translated
    locale.current_name = 'it_IT'
    assert t.install_translator() is None
    t.set_language_preference('en')
    assert plugin['ui_language'] == 'en'
    t.install_translator()
    assert t.active_language() == 'en'
    assert t.tr('Contesto: {intent}. {explanation}').startswith('Context:')
    t.set_language_preference('it')
    t.install_translator()
    assert t.tr('Stile') == 'Stile'
    assert installed == []
    t.set_language_preference('auto')
    assert t.active_language() == 'it'


def test_supported_qgis_locales_and_english_fallback(translated):
    t, glob, plugin, locale, _installed = translated
    locale.current_name = 'fr_FR'
    assert t.active_language() == 'fr'
    t.install_translator()
    assert t.tr('Palette acqua') == 'Palette eau'
    assert t.tr('testo senza traduzione') == 'testo senza traduzione'
    glob['locale/overrideFlag'] = 'true'
    glob['locale/userLocale'] = 'de_DE'
    assert t.qgis_locale() == 'de'
    assert t.active_language() == 'de'
    glob['locale/userLocale'] = 'ja_JP'
    assert t.active_language() == 'en'      # unsupported language: English
    t.install_translator()
    assert t.tr('Palette acqua') == 'Water palette'
    t.set_language_preference('es')
    assert t.active_language() == 'es'
    with pytest.raises(ValueError):
        t.set_language_preference('ja')


def test_language_catalogues_are_consistent():
    import importlib
    import re
    from envirostyle_qgis.i18n_langs import EXTRA
    from envirostyle_qgis.i18n_langs.sources import SOURCES
    from envirostyle_qgis.i18n_catalog import EN
    placeholder = re.compile(r'\{[^{}]*\}')
    for lang in EXTRA:
        table = importlib.import_module('envirostyle_qgis.i18n_langs.' + lang).T
        assert set(table) <= set(SOURCES), (lang, sorted(set(table) - set(SOURCES)))
        assert len(table) >= 0.9 * len(SOURCES), (lang, len(table))
        for number, text in table.items():
            source = SOURCES[number]
            reference = EN.get(source, source)
            assert sorted(placeholder.findall(text)) == sorted(placeholder.findall(reference)), (lang, number, text)
            assert text.startswith(' ') == reference.startswith(' '), (lang, number)
            assert text.endswith(' ') == reference.endswith(' '), (lang, number)


def test_diagnostic_translation_preserves_layer_name(translated):
    t, _, _, _, _ = translated
    t.set_language_preference('en')
    t.install_translator()
    original = {'code': 'thin_line_contrast', 'title': 'Fiume Ofanto: contrasto potenzialmente basso',
                'explanation': 'La simbologia lineare ha poco contrasto rispetto allo sfondo. '
                               'Verifica a scala di stampa e sul progetto reale.'}
    localized = t.localize_diagnostic(original)
    assert localized['title'] == 'Fiume Ofanto: potentially low contrast'
    assert localized['explanation'].startswith('Line symbology')
    assert original['title'].endswith('basso')  # no mutation


def test_english_palette_descriptions_available(translated):
    t, *_ = translated
    t.set_language_preference('en')
    t.install_translator()
    it = 'Coste, porti e lungomare: acqua turchese luminosa, sabbia e verde secco.'
    assert t.tr(it).startswith('Coasts, ports')
    t.set_language_preference('it')
    t.install_translator()
    assert t.tr(it) == it
