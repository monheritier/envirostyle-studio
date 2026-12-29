"""Pure-Python behavior and static GUI contract tests (QGIS runtime tests pending)."""
from pathlib import Path
import ast
import importlib.util
import pytest

ROOT = Path(__file__).resolve().parents[1]
MODPATH = ROOT / 'envirostyle_qgis'
modspec = importlib.util.spec_from_file_location('automation_core', MODPATH / 'symbol_studio_core.py')
core = importlib.util.module_from_spec(modspec)
modspec.loader.exec_module(core)


@pytest.mark.parametrize('kind,name,preset,confidence', [
    ('line', 'Fiume Grande', 'watercourse', 'context'),
    ('line', 'Rete stradale', 'road', 'context'),
    ('line', 'Sentieri', 'trail', 'context'),
    ('point', 'Ospedali', 'hospital', 'context'),
    ('polygon', 'Aree protette', 'protected', 'context'),
    ('point', 'random points', 'monitoring', 'generic'),
    ('line', 'layer_01', 'boundary', 'generic'),
    ('polygon', 'layer_01', 'vegetation', 'generic'),
])
def test_recommendation_is_explainable(kind, name, preset, confidence):
    rec = core.recommend_symbol(kind, name)
    assert rec['id'] == core.recommend_symbol_id(kind, name) == preset
    assert rec['confidence'] == confidence
    assert rec['reason'] in ('layer name', 'field names', 'geometry only')


def test_recommendation_fields_are_only_a_fallback():
    rec = core.recommend_symbol('point', 'Incognita', ['ospedale_codice'])
    assert rec['id'] == 'hospital'
    assert rec['confidence'] == 'field'
    high_conf = core.recommend_symbol('point', 'Alberature', ['ospedale_codice'])
    assert high_conf['id'] == 'tree'
    assert high_conf['confidence'] == 'context'


def test_invalid_geometry_has_no_recommendation():
    result = core.recommend_symbol('raster', 'fiumi')
    assert result['id'] is None
    assert result['confidence'] == 'generic'


def methods(filename, class_name):
    tree = ast.parse((MODPATH / filename).read_text(encoding='utf-8'))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    return {f.name: f for f in cls.body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))}


def called_methods(node):
    return {n.func.attr for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}


def test_suggestion_and_layer_follow_never_apply_to_live_layer():
    ui = methods('symbol_studio_ui.py', 'SymbolStudioMixin')
    studio = methods('studio.py', 'EnviroStyleStudio')
    for node in [ui['_symbol_gallery_clicked'], ui['_symbol_use_recommendation'],
                 ui['_sync_symbol_tab'], ui['_symbol_preview'],
                 studio['_active_qgis_layer_changed']]:
        calls = called_methods(node)
        # Preview clones may set their renderer; active live layer remains unchanged.
        assert 'addStyleFromLayer' not in calls
        assert 'setCurrentStyle' not in calls
        assert 'commitChanges' not in calls
        assert 'startEditing' not in calls
    assert 'addStyleFromLayer' in called_methods(ui['_symbol_apply'])
    assert 'setRenderer' in called_methods(ui['_symbol_apply'])


def test_settings_menu_does_not_repeat_the_sections():
    text = (MODPATH / 'studio_palette.py').read_text(encoding='utf-8')
    begin = text.index('    def _build_more_menu(self):')
    end = text.index('\n    def ', begin + 10)
    menu_block = text[begin:end]
    for duplicate in ('Symbol Studio', 'Installa in QGIS', 'Accessibility Passport', 'Layer Doctor', 'design token'):
        assert duplicate not in menu_block, duplicate


def test_advanced_controls_are_hidden_by_default():
    source = (MODPATH / 'symbol_studio_ui.py').read_text(encoding='utf-8')
    assert 'self.symbol_customize_panel.hide()' in source
    assert 'self.symbol_share_panel.hide()' in source
    assert 'self.symbol_recommend_btn.clicked.connect(self._symbol_use_recommendation)' in source
    assert 'self.symbol_gallery.currentRowChanged.connect(self._symbol_gallery_clicked)' in source
    assert 'self._symbol_refresh_gallery(preferred_id=preferred if changed else None)' in source


def test_qgis_layer_follow_is_opt_out_and_non_persistent_style():
    studio = (MODPATH / 'studio.py').read_text(encoding='utf-8')
    menu = (MODPATH / 'studio_palette.py').read_text(encoding='utf-8')
    assert 'self.iface.currentLayerChanged.connect(self._active_qgis_layer_changed)' in studio
    assert "self._settings.setValue('follow_active_layer'" in studio
    assert 'follow.toggled.connect(self._set_follow_active_layer)' in menu


def test_all_crucial_original_features_still_present():
    studio = (MODPATH / 'studio.py').read_text(encoding='utf-8')
    plugin = (MODPATH / 'plugin.py').read_text(encoding='utf-8')
    assert 'self._build_palette_tab()' in studio
    assert 'self._build_auto_tab()' in studio
    assert 'self._build_symbol_tab()' in studio
    assert 'self._build_doctor_tab()' in studio
    navigation = (MODPATH / 'navigation.py').read_text(encoding='utf-8')
    for tool in ('areas', 'fibonacci', 'editor', 'quality', 'rules', 'borders', 'vision', 'critic', 'passport', 'kit'):
        assert f"('{tool}', " in navigation, tool      # one named button each
    assert 'self._build_match_tab()' in studio
    assert 'self._finish_home()' in studio
    assert 'EnviroStyleProvider' in plugin
    assert "_show_secondary('quality')" in plugin   # Layer Doctor opens inside the Studio


def test_symbol_pack_portability_remains_bounded(tmp_path):
    sample = tmp_path / 'creator.envirostylepack'
    core.write_pack(sample, 'Creator Pack', 'Author', 'CC-BY-4.0',
                    list(core.BUILTIN[:4]))
    meta, syms = core.read_pack(sample)
    assert meta['author'] == 'Author'
    assert len(syms) == 4
    assert {s['kind'] for s in syms} == {'point'}
