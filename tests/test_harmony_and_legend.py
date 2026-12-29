"""Pure Python harmony and mocked-QGIS legend tests; real QGIS still required."""
import importlib.util
import json
from pathlib import Path
import sys
import types
import zipfile

import pytest
from envirostyle_qgis.symbol_harmony import harmonize_symbol_spec, symbol_role
from envirostyle_qgis.symbol_studio_core import BUILTIN

MODULE_DIR = Path(__file__).resolve().parents[1] / 'envirostyle_qgis'

PALETTE = {
    'id':'matcha', 'name':'Matcha',
    'map_roles':{
        'background':'#F7F6EC', 'water':'#5A94B7', 'green':'#6A8D59',
        'built':'#D8C0A0', 'roads':'#B49F78', 'accent':'#B45E52',
    },
    'outlines':{'built':'#64462B'},
}

def test_railway_keeps_its_colours_under_a_palette():
    railway = next(s for s in BUILTIN if s['id'] == 'railway')
    harmonized, _role, changed = harmonize_symbol_spec(railway, PALETTE)
    assert not changed and harmonized['color'] == railway['color'] and railway['line_style'] == 'rail'


def test_motorway_symbol_is_the_road_by_type_and_a_field_is_not_a_wood():
    from envirostyle_qgis.envirostyle.road_classes import road_styles
    of = {s['id']: harmonize_symbol_spec(s, PALETTE)[0] for s in BUILTIN}
    style = road_styles(PALETTE['map_roles'])['motorway']
    assert (of['motorway']['color'], of['motorway']['outline_color']) == (style['fill'].upper(), style['casing'].upper())
    assert len({of[i]['color'] for i in ('motorway', 'trunk_road', 'secondary_road', 'local_road', 'dirt_road')}) == 5
    assert of['farmland']['color'] != of['vegetation']['color'] and of['parcel']['color'] == PALETTE['map_roles']['background']


@pytest.mark.parametrize('identifier,role', [
    ('watercourse','water'), ('road','roads'), ('trail','green'),
    ('vegetation','green'), ('residential','built'), ('hospital','accent'),
])
def test_symbol_role_mapping(identifier, role):
    symbol = next(s for s in BUILTIN if s['id'] == identifier)
    assert symbol_role(symbol) == role


def test_harmony_recolors_without_changing_original_or_shape():
    original = next(s for s in BUILTIN if s['id'] == 'watercourse')
    before = dict(original)
    changed, role, applied = harmonize_symbol_spec(original, PALETTE)
    assert applied and role == 'water'
    assert changed['color'] != before['color']
    assert changed['shape'] == before['shape']
    assert changed['width'] == before['width']
    assert original == before


def test_harmony_outlines_and_protected_native_qgis_xml():
    original = next(s for s in BUILTIN if s['id'] == 'residential')
    result, role, ok = harmonize_symbol_spec(original, PALETTE)
    assert role == 'built' and ok
    assert result['color'] == PALETTE['map_roles']['built']
    assert result['outline_color'] == PALETTE['outlines']['built']
    complex_symbol = dict(original, native_xml='<symbol name="x" />')
    output, _, did_apply = harmonize_symbol_spec(complex_symbol, PALETTE)
    assert not did_apply and output == complex_symbol


def test_harmony_requires_palette_roles_and_does_not_invent_colors():
    s = BUILTIN[0]
    result, role, changed = harmonize_symbol_spec(s, {'map_roles':{'background':'#FFFFFF'}})
    assert result == s and changed is False


@pytest.fixture
def fake_qgis(monkeypatch):
    """Use honest QGIS-interface stubs; not a substitute for desktop QA."""
    class FakeLayer:
        def __init__(self, name, identifier, sld=True):
            self._name = name
            self._id = identifier
            self.sld_ok = sld
        def isValid(self): return True
        def name(self): return self._name
        def id(self): return self._id
        def saveNamedStyle(self, uri):
            Path(uri).write_text('<qgis/>', encoding='utf-8')
            return ('ok', True)
        def saveSldStyle(self, uri):
            if not self.sld_ok:
                return ('not supported', False)
            Path(uri).write_text('<StyledLayerDescriptor/>', encoding='utf-8')
            return ('ok', True)

    class FakeRoot:
        def __init__(self): self.layers=[]
        def removeAllChildren(self): self.layers.clear()
        def addLayer(self, x): self.layers.append(x)
    class FakeModel:
        def __init__(self): self.root=FakeRoot()
        def rootGroup(self): return self.root
    class FakeSize:
        def __init__(self, w, h): self._w=w; self._h=h
        def width(self): return self._w
        def height(self): return self._h
    class FakePage:
        def setPageSize(self, size): self.size=size
    class FakePageCollection:
        def __init__(self): self.first=FakePage()
        def page(self, _): return self.first
    class FakeLayout:
        def __init__(self, p): self._name=''; self.page=FakePageCollection(); self.items=[]
        def initializeDefaults(self): pass
        def setName(self, v): self._name=v
        def name(self): return self._name
        def addLayoutItem(self, v): self.items.append(v)
        def pageCollection(self): return self.page
    class FakeLegend:
        def __init__(self, layout): self._model=FakeModel(); self.layout=layout
        def setTitle(self, v): self.title=v
        def setSyncMode(self, v): self.syncmode=v
        def setSymbolWidth(self, v): self.sw=v
        def setSymbolHeight(self, v): self.sh=v
        def setBoxSpace(self, v): self.bs=v
        def setResizeToContents(self, v): self.resize=v
        def attemptMove(self, pt): self.position=pt
        def model(self): return self._model
        def refresh(self): pass
        def adjustBoxSize(self): pass
        def sizeWithUnits(self): return FakeSize(83, 91)
    class FakeExport:
        class ImageExportSettings: pass
        class SvgExportSettings: pass
        class PdfExportSettings: pass
        def __init__(self, layout): self.layout=layout
        def _write(self, path): Path(path).write_bytes(b'fake-rendered-graphic');return 0
        def exportToImage(self, path, *_): return self._write(path)
        def exportToSvg(self, path, *_): return self._write(path)
        def exportToPdf(self, path, *_): return self._write(path)
    class FakeManager:
        def __init__(self): self.saved=[]
        def layouts(self): return self.saved
        def addLayout(self, layout): self.saved.append(layout);return True
    class FakeProject:
        manager=FakeManager()
        @classmethod
        def instance(cls): return cls
        @classmethod
        def layoutManager(cls): return cls.manager
    FakeProject.manager = FakeManager()
    fakecore = types.ModuleType('qgis.core')
    fakecore.Qgis = types.SimpleNamespace(LegendSyncMode=types.SimpleNamespace(Manual='manual'))
    fakecore.QgsLayoutExporter = FakeExport
    fakecore.QgsLayoutItemLegend = FakeLegend
    fakecore.QgsLayoutPoint = lambda x,y: (x,y)
    fakecore.QgsLayoutSize = lambda x,y: (x,y)
    fakecore.QgsPrintLayout = FakeLayout
    fakecore.QgsProject = FakeProject
    qgismod = types.ModuleType('qgis')
    qgismod.core = fakecore
    monkeypatch.setitem(sys.modules, 'qgis', qgismod)
    monkeypatch.setitem(sys.modules, 'qgis.core', fakecore)
    spec = importlib.util.spec_from_file_location('test_mocked_native_legend', MODULE_DIR/'legend_export_qgis.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, FakeLayer, FakeProject


def test_native_legend_uses_original_renderer_order_and_is_not_saved(fake_qgis):
    mod, Layer, Project = fake_qgis
    a, b = Layer('Reti stradali','a'), Layer('Fiumi','b')
    native = mod.build_native_legend(Project, [a,b])
    assert native.items[0].model().rootGroup().layers == [a,b]
    assert native.items[0].syncmode == 'manual'
    assert native.page.first.size[0] >= 105
    assert Project.manager.saved == []


def test_pack_contains_native_legend_sld_qml_and_reports_failure(fake_qgis, tmp_path):
    mod, Layer, Project = fake_qgis
    layers = [Layer('Fiumi','1',True), Layer('Satellite','2',False)]
    canvas = types.SimpleNamespace(layers=lambda: layers)
    out = tmp_path / 'bundle.zip'
    result = mod.export_portable_bundle(out, canvas, palette=PALETTE)
    assert result['layers'] == 2
    assert result['sld'] == 1 and result['qml'] == 2
    assert result['legend_exports'] == ['pdf','png','svg']
    assert result['warnings'] and 'Satellite' in result['warnings'][0]
    with zipfile.ZipFile(out) as z:
        items = set(z.namelist())
        assert {'legend.png','legend.svg','legend.pdf', 'manifest.json',
                'README_GEOSERVER.txt','palette.json'}.issubset(items)
        assert len([p for p in items if p.endswith('.sld')]) == 1
        assert len([p for p in items if p.endswith('.qml')]) == 2
        manifest = json.loads(z.read('manifest.json'))
        assert len(manifest['layers']) == 2
        assert manifest['transfers_source_geometries'] is False
        assert 'GetLegendGraphic' in z.read('README_GEOSERVER.txt').decode()
    assert Project.manager.saved == []  # export never modifies project


def test_layout_creation_requires_explicit_request(fake_qgis):
    mod, Layer, Project = fake_qgis
    canvas = types.SimpleNamespace(layers=lambda: [Layer('Stazioni','id')])
    first = mod.add_editable_legend_to_project(canvas)
    second = mod.add_editable_legend_to_project(canvas)
    assert first.name() != second.name()
    assert len(Project.manager.saved) == 2


def test_no_empty_legend(fake_qgis, tmp_path):
    mod, _Layer, _Project = fake_qgis
    with pytest.raises(ValueError):
        mod.export_portable_bundle(tmp_path/'empty.zip',types.SimpleNamespace(layers=lambda: []))
    assert not (tmp_path/'empty.zip').exists()


def test_colours_page_has_harmony_and_palette_actions_but_no_second_legend_export():
    ui=(MODULE_DIR/'studio_palette.py').read_text(encoding='utf-8')
    studio=(MODULE_DIR/'studio.py').read_text(encoding='utf-8')
    assert "self.layer_choice.addItem(tr('Tutta la mappa'), MAP_SCOPE)" in studio   # one control for "whole map"
    assert 'harmonize_map_btn' not in ui
    assert 'legend_export_btn' not in ui                     # the Legend section is the one place for legends
    assert 'self.palette_menu_btn.setMenu(palette_menu)' in ui
    assert '_render_map_preview()' in ui


def test_legend_export_never_uploads_or_edits_source():
    text=(MODULE_DIR/'legend_export_qgis.py').read_text(encoding='utf-8')
    assert 'https://' in text  # documented, never actually fetched
    for forbidden in ('requests.', 'urllib.request.', 'commitChanges(', 'setRenderer(', 'startEditing('):
        assert forbidden not in text


def test_qgis3_manual_legend_api_fallback(fake_qgis):
    mod, _Layer, _Project = fake_qgis
    class OldLegend:
        def setAutoUpdateModel(self, enabled): self.enabled = enabled
    old = OldLegend()
    mod._set_manual_legend(old)
    assert old.enabled is False


def test_export_reports_total_native_render_failure(fake_qgis, tmp_path, monkeypatch):
    mod, Layer, _Project = fake_qgis
    monkeypatch.setattr(mod, '_render_formats', lambda *args: ({}, ['PNG unavailable', 'SVG unavailable']))
    dest=tmp_path/'no_graphics.zip'
    with pytest.raises(RuntimeError, match='non e stata esportata'):
        mod.export_portable_bundle(dest,types.SimpleNamespace(layers=lambda:[Layer('Strade','id')]))
    assert not dest.exists()
