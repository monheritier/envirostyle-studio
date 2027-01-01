"""Integration tests: need PyQGIS (run with the QGIS Python)."""
import configparser, importlib, xml.etree.ElementTree as ET
import pytest
qgis_core = pytest.importorskip('qgis.core')
from qgis.core import (QgsApplication, QgsVectorLayer, QgsFeature, QgsGeometry, QgsStyle, QgsFeatureRequest,
                       QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsFillSymbol, QgsProject)

from qgis.PyQt import QtCore as _QtCore
_NativeSettings = _QtCore.QSettings


class _FileSettings(_NativeSettings):
    """QSettings(organization, application) always opens the registry on Windows, whatever the default
    format: here it opens a file in the temporary folder set by the fixture below."""

    def __init__(self, *args):
        if len(args) == 2 and all(isinstance(a, str) for a in args):
            args = (_NativeSettings.Format.IniFormat, _NativeSettings.Scope.UserScope, *args)
        super().__init__(*args)


_QtCore.QSettings = _FileSettings       # before the plugin is imported


@pytest.fixture(scope='session', autouse=True)
def qgis_app(tmp_path_factory):
    os.environ['QGIS_CUSTOM_CONFIG_PATH'] = str(tmp_path_factory.mktemp('profile'))
    # Settings go to a temporary file (never the real registry), and the interface language is fixed:
    # the tests compare texts, so the computer's own language must not decide the outcome.
    from qgis.PyQt.QtCore import QSettings
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp('settings')))
    QSettings('EnviroStyle', 'Studio').setValue('ui_language', 'it')
    app = QgsApplication([], True); app.initQgis()
    QSettings('EnviroStyle', 'Studio').setValue('ui_language', 'it')      # QGIS 3.34 moves the settings when it starts
    QSettings('EnviroStyle', 'Studio').setValue('news_seen', '1.1.0')     # shown by its own test only
    yield app
    # Orderly shutdown: without it object destruction order at exit is random.
    QgsProject.instance().clear()
    app.exitQgis()

import os
import sys
from pathlib import Path
es = importlib.import_module('envirostyle_qgis')
voc = importlib.import_module('envirostyle_qgis.envirostyle.vocabulary')


def _signals(iface):
    """Give an iface stub the real Qt signals the Studio connects to."""
    from qgis.PyQt.QtCore import QObject, pyqtSignal

    class Signals(QObject):
        currentLayerChanged = pyqtSignal(object)

    iface._signals = Signals()
    iface.currentLayerChanged = iface._signals.currentLayerChanged


def grid_layer(n=3, cats=None):
    lyr = QgsVectorLayer('Polygon?crs=EPSG:32633&field=zona:string', 'zone', 'memory')
    feats = []
    for i in range(n * n):
        r, c = divmod(i, n)
        f = QgsFeature(lyr.fields())
        f.setGeometry(QgsGeometry.fromWkt(f'POLYGON(({c*100} {r*100},{c*100+100} {r*100},{c*100+100} {r*100+100},{c*100} {r*100+100},{c*100} {r*100}))'))
        f['zona'] = (cats or [f'z{k}' for k in range(n*n)])[i]
        feats.append(f)
    lyr.dataProvider().addFeatures(feats); lyr.updateExtents()
    values = sorted({f['zona'] for f in feats})
    shades = ['#E8E4E0', '#E6E1DC', '#E9E5E1', '#E4E0DB', '#EAE6E2', '#E7E3DF', '#E5E1DD', '#E8E3DE', '#E6E2DD']
    cats_r = [QgsRendererCategory(v, QgsFillSymbol.createSimple({'color': shades[i % 9]}), f'Zona {v}') for i, v in enumerate(values)]
    lyr.setRenderer(QgsCategorizedSymbolRenderer('zona', cats_r))
    return lyr

def test_install_into_memory_style_and_uninstall():
    from envirostyle_qgis.style_library_qgis import install_palettes, uninstall_palettes, TAG
    style = QgsStyle(); style.createMemoryDatabase()
    pals = [voc.get_design_palette('es_litorale'), voc.get_design_palette('es_litorale_hc')]
    counts = install_palettes(pals, style)
    assert counts == {'ramps': 6, 'symbols': 10}
    names = style.symbolNames()
    hc = style.symbol('EnviroStyle · Litorale · Alto contrasto · Acqua')
    assert hc.symbolLayerCount() == 2   # fill + 3:1 outline
    assert TAG in style.tags()
    assert install_palettes(pals, style) == counts   # update is idempotent
    assert len(style.symbolNames()) == len(names)
    assert uninstall_palettes(style) == 16 and not style.symbolNames()

def test_color_schemes_registered():
    from envirostyle_qgis.style_library_qgis import register_color_schemes
    names = register_color_schemes([voc.get_design_palette('es_uliveto_hc')])
    reg = {s.schemeName(): s for s in QgsApplication.colorSchemeRegistry().schemes()}
    assert names[0] in reg
    labels = [c[1] for c in reg[names[0]].fetchColors()]
    assert 'Acqua' in labels and any('contorno' in l for l in labels)

def test_resource_sharing_repo(tmp_path):
    from envirostyle_qgis.style_library_qgis import export_resource_sharing_repo
    pals = [p for p in voc.vocabulary()['palettes']][:6]
    root = export_resource_sharing_repo(pals, tmp_path / 'repo', author='Alessio', email='a@example.org')
    cp = configparser.ConfigParser(interpolation=None); cp.read(root / 'metadata.ini')
    assert cp['general']['collections'] == 'envirostyle_palettes'
    for key in ('name', 'author', 'tags', 'description'):
        assert cp['envirostyle_palettes'][key]
    xml = root / 'collections/envirostyle_palettes/symbol/envirostyle_palettes.xml'
    tree = ET.parse(xml); assert tree.getroot().tag == 'qgis_style'
    assert (root / 'collections/envirostyle_palettes/preview/swatches.png').stat().st_size > 100
    # round trip: QGIS can import what we exported
    style = QgsStyle(); style.createMemoryDatabase(); assert style.importXml(str(xml))
    assert len(style.symbolNames()) > 0 and len(style.colorRampNames()) > 0
    with pytest.raises(ValueError):
        export_resource_sharing_repo(pals, tmp_path / 'r2', author='')

def test_category_adjacency_grid():
    from envirostyle_qgis.adjacency_qgis import category_adjacency
    edges = category_adjacency(grid_layer())
    assert len(edges) == 12 and all(abs(w - 100) < 1e-6 for w in edges.values())
    # same category neighbours are not edges; diagonal corner-touch ignored
    edges2 = category_adjacency(grid_layer(2, ['a', 'b', 'b', 'a']))
    assert edges2 == {('a', 'b'): 400.0}

def test_adjacency_recolor_improves_and_preserves_categories():
    from envirostyle_qgis.adjacency_qgis import adjacency_recolor, audit_layer
    lyr = grid_layer()
    before = audit_layer(lyr)
    assert before['summary']['critical'] > 0
    pal = voc.get_design_palette('es_delta')
    clone, res = adjacency_recolor(lyr, [s['hex'] for s in pal['swatches']] + list(pal['map_roles'].values()),
                                   keep=['z4'], background=pal['map_roles']['background'])
    assert res['summary']['worst_distance'] > before['summary']['worst_distance']
    assert res['summary']['critical'] == 0
    assert res['colors']['z4'] == '#EAE6E2'   # kept category unchanged
    assert [c.label() for c in clone.renderer().categories()] == [c.label() for c in lyr.renderer().categories()]
    assert lyr.renderer().categories()[0].symbol().color().name().upper() == '#E8E4E0'  # source untouched

def test_role_adjacency_cross_layer():
    from envirostyle_qgis.adjacency_qgis import role_adjacency
    water = QgsVectorLayer('Polygon?crs=EPSG:32633', 'fiume', 'memory')
    green = QgsVectorLayer('Polygon?crs=EPSG:32633', 'parco', 'memory')
    far = QgsVectorLayer('Polygon?crs=EPSG:32633', 'edifici', 'memory')
    for lyr, wkt in ((water, 'POLYGON((0 0,10 0,10 10,0 10,0 0))'), (green, 'POLYGON((10 0,20 0,20 10,10 10,10 0))'),
                     (far, 'POLYGON((100 100,110 100,110 110,100 110,100 100))')):
        f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt(wkt)); lyr.dataProvider().addFeatures([f])
    pairs = role_adjacency({'water': [water], 'green': [green], 'built': [far]})
    assert pairs == [('water', 'green', 1.0)]

def test_makeover_preview_hc_adds_outlines():
    from envirostyle_qgis.makeover_adapter import build_map_preview
    from envirostyle_qgis.envirostyle.makeover import makeover_presets
    water = QgsVectorLayer('Polygon?crs=EPSG:32633', 'fiumi', 'memory')
    f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt('POLYGON((0 0,10 0,10 10,0 10,0 0))'))
    water.dataProvider().addFeatures([f])
    QgsProject.instance().addMapLayer(water)
    preset = makeover_presets(collection='high_contrast')[0]
    bundle = build_map_preview([water], preset)
    assert water.id() in bundle.styled, bundle.warnings
    clone = bundle.styled[water.id()][1]
    sym = clone.renderer().symbol()
    assert sym.symbolLayer(sym.symbolLayerCount() - 1).layerType() == 'SimpleLine'
    assert water.renderer().symbol().symbolLayerCount() == 1   # source untouched

def test_plugin_loads_and_unloads():
    from qgis.PyQt.QtWidgets import QMainWindow
    from qgis.gui import QgsMapCanvas, QgsMessageBar
    class Iface:
        def __init__(s): _signals(s); s.w = QMainWindow(); s.c = QgsMapCanvas(); s.b = QgsMessageBar()
        def mainWindow(s): return s.w
        def mapCanvas(s): return s.c
        def messageBar(s): return s.b
        def __getattr__(s, n): return lambda *a, **k: None
    p = es.classFactory(Iface()); p.initGui(); p.run(); assert p.studio.isVisible(); p.unload()

def test_passport_uses_real_adjacency_and_outlines(tmp_path):
    from envirostyle_qgis.makeover_adapter import build_map_preview
    from envirostyle_qgis.project_audit_qgis import export_bundle_report
    from envirostyle_qgis.envirostyle.makeover import makeover_presets
    zone = grid_layer(); zone.setName('uso suolo')
    water = QgsVectorLayer('Polygon?crs=EPSG:32633', 'fiumi', 'memory')
    park = QgsVectorLayer('Polygon?crs=EPSG:32633', 'parchi', 'memory')
    for lyr, wkt in ((water, 'POLYGON((0 0,50 0,50 50,0 50,0 0))'), (park, 'POLYGON((50 0,90 0,90 50,50 50,50 0))')):
        f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt(wkt)); lyr.dataProvider().addFeatures([f])
    QgsProject.instance().addMapLayers([zone, water, park])
    preset = makeover_presets(collection='high_contrast')[0]
    bundle = build_map_preview([water, park, zone], preset)
    report = export_bundle_report(bundle, tmp_path / 'passport.html')
    assert report['map_adjacency']['summary']['pairs'] == 1
    assert {report['map_adjacency']['pairs'][0]['a'], report['map_adjacency']['pairs'][0]['b']} == {'water', 'green'}
    zone_rep = next(l for l in report['layers'] if l['layer'] == 'uso suolo')['assessment']
    assert zone_rep['adjacency_based'] is True
    from envirostyle_qgis.i18n import tr
    html = (tmp_path / 'passport.html').read_text(encoding='utf-8')
    assert tr('Adiacenze tra layer') in html
    # every check is written in the interface language, from its template
    checks = [c for layer in report['layers'] for c in layer['assessment']['checks']]
    assert all(c['title_tpl'].format(**c['title_args']) == c['title'] for c in checks)
    from envirostyle_qgis.project_audit_qgis import _check_text
    assert all(_check_text(c, 'title') in html for c in checks)
    export_bundle_report(bundle, tmp_path / 'passport.pdf')
    pdf = (tmp_path / 'passport.pdf').read_bytes()
    assert pdf.startswith(b'%PDF') and len(pdf) > 2000

def test_studio_palette_tab_adjacency_apply_and_undo():
    from qgis.PyQt.QtWidgets import QMainWindow
    from qgis.PyQt.QtCore import QEventLoop, QTimer
    from qgis.gui import QgsMapCanvas, QgsMessageBar
    zone = grid_layer(); QgsProject.instance().addMapLayer(zone)
    class Iface:
        def __init__(s): _signals(s); s.w = QMainWindow(); s.c = QgsMapCanvas(); s.b = QgsMessageBar(); s.c.setLayers([zone])
        def mainWindow(s): return s.w
        def mapCanvas(s): return s.c
        def messageBar(s): return s.b
        def activeLayer(s): return zone
        def __getattr__(s, n): return lambda *a, **k: None
    p = es.classFactory(Iface()); p.initGui(); p.run(); st = p.studio
    st._go_section('colors', layer_id=zone.id())
    loop = QEventLoop(); QTimer.singleShot(600, loop.quit); loop.exec()
    assert st._tab_key() == 'palette' and st.pal_adjacency.isChecked()
    assert st.apply_btn.isEnabled(), st.status.text()
    before = [c.symbol().color().name() for c in zone.renderer().categories()]
    st._apply_clicked()
    after = [c.symbol().color().name() for c in zone.renderer().categories()]
    assert before != after
    assert [c.label() for c in zone.renderer().categories()] == [f'Zona z{i}' for i in range(9)]
    st._undo_clicked()
    assert [c.symbol().color().name() for c in zone.renderer().categories()] == before
    p.unload()


# ---------------- 1.5 ----------------
def _voronoi(n=600):
    import sys
    # QGIS's own Python plugins folder (Linux packages, Windows installer, macOS app).
    for folder in (os.path.join(QgsApplication.pkgDataPath(), 'python', 'plugins'),
                   '/usr/share/qgis/python/plugins'):
        if os.path.isdir(folder) and folder not in sys.path:
            sys.path.append(folder)
    from processing.core.Processing import Processing
    Processing.initialize()
    import processing
    from qgis.analysis import QgsNativeAlgorithms
    reg = QgsApplication.processingRegistry()
    if reg.providerById('native') is None:
        reg.addProvider(QgsNativeAlgorithms())
    pts = processing.run('native:randompointsinextent', {'EXTENT': '0,1000,0,1000', 'POINTS_NUMBER': n,
                         'MIN_DISTANCE': 0, 'TARGET_CRS': 'EPSG:32633', 'OUTPUT': 'memory:'})['OUTPUT']
    return processing, processing.run('native:voronoipolygons', {'INPUT': pts, 'BUFFER': 0, 'OUTPUT': 'memory:'})['OUTPUT']


def test_processing_adjacency_polygons():
    from qgis.core import QgsProcessingContext, QgsProcessingFeedback, QgsSpatialIndex
    from envirostyle_qgis.processing_provider import EnviroStyleProvider
    reg = QgsApplication.processingRegistry()
    global _PROVIDER   # PyQGIS: keep a Python reference to providers
    if reg.providerById('envirostyle') is None:
        _PROVIDER = EnviroStyleProvider()
        reg.addProvider(_PROVIDER)
    processing, vor = _voronoi()
    for k in (4, 6):
        ctx = QgsProcessingContext()
        r = processing.run('envirostyle:adjacency_polygons', {'INPUT': vor, 'PALETTE': 0, 'COLORS': k, 'INTENSITY': 1,
                           'CORNERS': False, 'FIELD': 'es_color', 'CONFIRM_QUALITATIVE': True,
                           'OUTPUT': 'memory:'}, context=ctx,
                           feedback=QgsProcessingFeedback())
        out = r['OUTPUT'] if isinstance(r['OUTPUT'], QgsVectorLayer) else ctx.getMapLayer(r['OUTPUT'])
        assert r['CONFLICTS'] == 0 and out.featureCount() == vor.featureCount()
        assert r['COLORS_USED'] <= k
        # independent check with GEOS on the output
        feats = {f.id(): f for f in out.getFeatures()}
        index = QgsSpatialIndex(out.getFeatures())
        for fid, f in feats.items():
            for o in index.intersects(f.geometry().boundingBox()):
                if o > fid and f['es_color'] == feats[o]['es_color']:
                    inter = f.geometry().intersection(feats[o].geometry())
                    assert inter.isEmpty() or inter.type() == qgis_core.Qgis.GeometryType.Point
    assert vor.fields().lookupField('es_color') < 0   # input untouched


def test_processing_refuses_existing_field():
    from qgis.core import QgsProcessingException
    processing, vor = _voronoi(50)
    with pytest.raises(QgsProcessingException):
        processing.run('envirostyle:adjacency_polygons', {'INPUT': vor, 'PALETTE': 0, 'COLORS': 5, 'INTENSITY': 0,
                       'CORNERS': False, 'FIELD': 'id', 'OUTPUT': 'memory:'})


def test_qml_export_round_trip(tmp_path):
    from envirostyle_qgis.style_library_qgis import export_qml
    pal = voc.get_design_palette('es_litorale_hc')
    paths = export_qml(pal, tmp_path)
    assert len(paths) == 5
    lyr = QgsVectorLayer('Polygon?crs=EPSG:4326', 'x', 'memory')
    msg, ok = lyr.loadNamedStyle(str(tmp_path / 'es_litorale_hc_water.qml'))
    assert ok, msg
    sym = lyr.renderer().symbol()
    assert sym.color().name().upper() == pal['map_roles']['water'].upper()
    assert sym.symbolLayer(1).color().name().upper() == pal['outlines']['water'].upper()


def test_plugin_registers_processing_provider():
    from qgis.PyQt.QtWidgets import QMainWindow
    class Iface:
        def __init__(s): _signals(s); s.w = QMainWindow()
        def mainWindow(s): return s.w
        def __getattr__(s, n): return lambda *a, **k: None
    reg = QgsApplication.processingRegistry()
    p = es.classFactory(Iface()); p.initGui()   # must replace any provider left registered
    assert reg.algorithmById('envirostyle:adjacency_polygons') is not None
    p.unload()
    assert reg.providerById('envirostyle') is None


# ---------------- 1.6: one window, three actions ----------------
_OPEN = []   # one Studio at a time, as in QGIS: an old one's thumbnail queue must not run into the next test


def _studio(layers, active=None, home=False):
    from qgis.PyQt.QtWidgets import QMainWindow
    from qgis.gui import QgsMapCanvas, QgsMessageBar
    while _OPEN:
        try:
            _OPEN.pop().unload()
        except Exception:   # nosec B110: already unloaded by the test itself
            pass
    QgsProject.instance().addMapLayers(layers)
    class Iface:
        def __init__(s):
            _signals(s)
            s.w = QMainWindow(); s.c = QgsMapCanvas(); s.b = QgsMessageBar()
            s.c.setLayers(layers); s.c.setDestinationCrs(layers[0].crs()); s.c.setExtent(layers[0].extent())
        def mainWindow(s): return s.w
        def mapCanvas(s): return s.c
        def messageBar(s): return s.b
        def activeLayer(s): return active or layers[0]
        def __getattr__(s, n): return lambda *a, **k: None
    p = es.classFactory(Iface()); p.initGui(); p.run()
    _OPEN.append(p)
    if not home:
        # most tests work on the colours of one layer: the drawer is open on it
        p.studio._go_section('colors', layer_id=(active or layers[0]).id())
    return p, p.studio


def _wait(ms=700):
    from qgis.PyQt.QtCore import QEventLoop, QTimer
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()


def test_home_has_three_primary_actions_and_secondary_menu():
    p, st = _studio([grid_layer()])
    assert list(st.source_buttons) == ['describe', 'palette', 'photo', 'analysis']
    assert all(b.isVisible() for b in st.source_buttons.values())
    assert st.tabs.tabBar().isHidden() and st._tab_key() == 'palette'
    from envirostyle_qgis.i18n import tr
    names = [b.text() for b in st.tool_buttons.values() if b.isVisible()]
    assert names == [tr(n) for n in ('Palette', 'Analisi', 'Descrivi la mappa', 'Da foto', 'Simboli', 'Aree confinanti', 'Fibonacci',
                                     'Crea palette')]      # every tool of the step, by name, never in a menu
    texts = [a.text() for a in st.more_btn.menu().actions() if a.menu()]
    # settings only: the features live in their sections, not twice in a menu
    assert texts == ['Language / Lingua / Langue / Idioma / Sprache'], texts
    assert not hasattr(st, 'tool_strip') and not hasattr(st, 'legend_export_btn')
    palette_actions = [a.text() for a in st.palette_menu_btn.menu().actions() if a.text()]
    assert len(palette_actions) == 6, palette_actions      # what is done to a palette already chosen
    assert st.pal_list.count() == 33   # 13 originals + 3 Aqua 2027 + 10 flags + 7 combinations
    st._set_sector('heritage')
    assert 0 < st.pal_list.count() < 30   # the sector narrows the list (flag palettes joined it in 1.1)
    st._set_sector('mine')
    assert st.pal_list.count() == 0
    p.unload()


def test_describe_and_photo_give_proposals_with_a_harmony(tmp_path):
    from qgis.PyQt.QtGui import QImage, QColor
    from envirostyle_qgis import studio_palette as sp
    p, st = _studio([grid_layer()])
    st._set_source('describe')
    assert not st.role_card.isVisibleTo(st) and len(st.describe_examples) == 10        # ideas instead of an old palette
    st.describe_examples[0].click()
    assert st._source == 'describe' and [c['id'] for c in st._candidates][0] == 'es_pietra_calcarea'
    assert 'centro storico' in st.describe_note.text() and st.role_card.isVisibleTo(st)
    st.describe_input.setText('xyzzy'); st._generate_described()                        # unknown: said, and still three palettes
    assert st.pal_list.count() == 3 and 'xyzzy' not in st.describe_note.text() and 'mappa' in st.describe_note.text()
    st.describe_input.setText('parchi #24B3A7'); st._generate_described()
    assert st.pal_list.count() == 4 and st._candidates[0]['map_roles']['green'] == '#24B3A7'
    img = QImage(60, 60, QImage.Format.Format_RGB32)
    for y in range(60):
        for x in range(60):
            img.setPixelColor(x, y, QColor(['#2E4A62', '#8FA9B8', '#D9CBB0', '#A0522D', '#556B2F'][(x // 12) % 5]))
    img.save(str(tmp_path / 'f.png'))
    orig = sp.QFileDialog.getOpenFileName
    sp.QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(tmp_path / 'f.png'), ''))
    try:
        st._set_source('photo')
    finally:
        sp.QFileDialog.getOpenFileName = orig
    assert st._source == 'photo' and st.pal_list.count() == 4
    assert st._candidates[1]['id'] == 'photo_harmony' and len(st._candidates[1]['swatches']) == 4
    assert st.source_buttons['photo'].isVisible()   # a primary mode, not Lab
    p.unload()


def test_map_scope_apply_and_undo_in_the_same_window():
    zone = grid_layer()
    water = QgsVectorLayer('Polygon?crs=EPSG:32633', 'fiumi', 'memory')
    f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt('POLYGON((0 0,300 120,300 150,0 30,0 0))'))
    water.dataProvider().addFeatures([f])
    p, st = _studio([water, zone])
    st._set_scope('map'); _wait(900)
    assert st.apply_btn.isEnabled() and st._bundle.count == 2
    from envirostyle_qgis.studio_palette import MAP_SCOPE
    assert st.layer_choice.currentData() == MAP_SCOPE      # the drop-down itself says "whole map"
    before = [c.symbol().color().name() for c in zone.renderer().categories()]
    st._apply_clicked()
    assert [c.symbol().color().name() for c in zone.renderer().categories()] != before
    st._undo_clicked()
    assert [c.symbol().color().name() for c in zone.renderer().categories()] == before
    # no water-like tone on land categories
    from envirostyle_qgis.envirostyle.matching import to_oklch
    st._render_map_preview()
    clone = st._bundle.styled[zone.id()][1]
    wh = to_oklch(st._effective(st._candidate())['map_roles']['water'])[2]
    for c in clone.renderer().categories():
        _, ch, h = to_oklch(c.symbol().color().name())
        assert not (ch > 0.035 and abs(((h - wh) + 180) % 360 - 180) < 40), ([x.symbol().color().name() for x in clone.renderer().categories()], st._bundle.notes, st._candidate()["id"])
    p.unload()


def test_every_section_reachable_from_home_and_section_bar():
    p, st = _studio([grid_layer()], home=True)
    assert st.current_section() == 'home'            # opens on "What do you want to do?"
    expected = {'colors': 'palette', 'symbols': 'symbol', 'quality': 'quality',
                'publish': 'publish', 'verify': 'doctor', 'share': 'share'}
    for key, tab in expected.items():
        assert st.section_buttons[key].isVisible()
        st.section_buttons[key].click()
        assert st._tab_key() == tab and st.current_section() == key
        assert st.section_buttons[key].isChecked()
        st.section_buttons['home'].click()
        assert st.current_section() == 'home'
    # the web package lives with the other sharing tools, under its own heading
    from qgis.PyQt.QtWidgets import QLabel
    from envirostyle_qgis.i18n import tr
    headings = [label.text() for label in st._share_widget.findChildren(QLabel)]
    assert tr('Per il web') in headings and tr('Palette in QGIS e nel team') in headings
    p.unload()


def _too_wide(tabs, limit):
    """Rows (layouts) or widgets that make a Studio page wider than limit."""

    def label(w):
        text = getattr(w, 'text', None)
        return (w.objectName() or type(w).__name__) + (':' + text()[:30] if callable(text) else '')

    def walk(layout, depth, out):
        for i in range(layout.count()):
            item = layout.itemAt(i)
            width = item.minimumSize().width()
            if width <= limit:
                continue
            w = item.widget()
            if w is not None:
                out.append((width, '  ' * depth + label(w)))
                if w.layout() is not None and depth < 6:
                    walk(w.layout(), depth + 1, out)
            elif item.layout() is not None:
                sub = item.layout()
                parts = [sub.itemAt(j).minimumSize().width() for j in range(sub.count())]
                names = [label(sub.itemAt(j).widget()) if sub.itemAt(j).widget() else 'layout'
                         for j in range(sub.count())]
                out.append((width, '  ' * depth + type(sub).__name__ + str(list(zip(parts, names)))))
                walk(sub, depth + 1, out)

    out = []
    for i in range(tabs.count()):
        page = tabs.widget(i)
        if page.minimumSizeHint().width() > limit and page.layout() is not None:
            out.append((page.minimumSizeHint().width(), 'PAGE ' + tabs.tabText(i)))
            walk(page.layout(), 1, out)
    return out[:25]


def test_left_column_never_wider_than_its_panel():
    """Long card texts or names must wrap, not cut the left column."""
    from envirostyle_qgis import i18n
    before = i18n.language_preference()
    try:
        for lang in ('it', 'de', 'fr'):
            i18n.set_language_preference(lang)
            i18n.install_translator()
            p, st = _studio([grid_layer()])
            for key in ('home', 'colors', 'symbols', 'quality', 'verify', 'publish', 'share'):
                st._go_section(key)
                if key in ('colors', 'publish'):
                    st._toggle_drawer(True)
                room = st.left_panel.minimumWidth()
                if st._drawer_open:
                    need = st.controls_scroll.widget().minimumSizeHint().width()
                    if need > room:
                        pytest.fail('\n'.join([f'{lang} {key}: needs {need}px, has {room}px']
                                              + [str(x) for x in _too_wide(st.tabs, room - 40)]))
                strip = st.strips.get(key)
                if strip is not None:
                    assert strip.minimumSizeHint().width() <= room, (lang, key)
            p.unload()
    finally:
        i18n.set_language_preference(before)
        i18n.install_translator()


def test_layer_doctor_preview_shows_what_was_repaired(tmp_path):
    from qgis.core import NULL
    rows = [(_sq(c * 100, r * 100), [r * 3 + c + 1, 'bosco']) for r in range(3) for c in range(3)]
    rows[4] = (rows[4][0], [5, NULL])
    lyr = _gpkg_layer(tmp_path, 'usi', 'Polygon', ['id:integer', 'uso:string'], rows)
    p, st = _studio([lyr])
    st.resize(1280, 820)
    st._show_secondary('quality')
    st._quality_analyse()
    assert st._quality_all_band is not None              # every feature to fix is outlined
    st.quality_table.selectRow(0)
    assert st._quality_band is not None and st._quality_callout.isVisible()
    assert 'bosco' in st._quality_callout.text()
    rect = st.preview.extent()
    assert rect.contains(st._quality_focus[1])           # zoomed on the fixed feature
    assert rect.width() < lyr.extent().width() * 1.2     # closer than the whole layer
    asked = []
    st._quality_ask_copy_mode = lambda layer: asked.append(layer.name()) or 'in_place'
    st._quality_repair()
    assert asked == ['usi']                              # asked even for an editable layer
    # after saving, the table keeps the values now in the layer and shows the first one
    assert st._quality_done is not None and st.quality_table.rowCount() >= 1
    assert st.quality_table.horizontalHeaderItem(2).text() in ('Valore inserito', 'Value set')
    assert st._quality_callout.isVisible() and 'bosco' in st._quality_callout.text()
    st._render_preview()                                 # a rebuilt preview keeps the focus
    assert st.preview.extent().contains(st._quality_focus[1])
    st._quality_undo()
    assert st._quality_done is None and st._quality_plan is not None
    p.unload()


def test_layer_hints_and_quality_badge():
    from qgis.core import NULL
    lyr = grid_layer()
    lyr.dataProvider().changeAttributeValues({next(lyr.getFeatures()).id(): {0: NULL}})
    p, st = _studio([lyr])
    st._refresh_hints()
    assert st.suggestion_bar.isVisibleTo(st)
    assert any('Ripara' in c.text() or 'Repair' in c.text() for c in st.hint_chips if c.isVisibleTo(st))
    assert st.section_buttons['quality'].text().rstrip().endswith('1')
    chip = next(c for c in st.hint_chips if c.isVisibleTo(st))
    chip.click()
    assert st.current_section() == 'quality' and st._quality_plan is not None
    p.unload()


def test_the_assistant_is_in_sight_and_says_what_it_read(tmp_path, monkeypatch):
    """New: a card on the Home and a button by the question bar; on: what it understood of this map."""
    import shutil
    from pathlib import Path
    from envirostyle_qgis import assistant_qgis
    from envirostyle_qgis.assistant_ui import AssistantDialog
    monkeypatch.setenv('ENVIROSTYLE_ASSISTANT_DIR', str(tmp_path))
    river = grid_layer(); river.setName('fiumi principali')
    p, st = _studio([river], home=True)
    st._refresh_smart_summary()
    assert st.assistant_card.isVisibleTo(st) and st.assistant_btn.objectName() == 'AssistantFresh'
    st._assistant_put_aside()
    assert not st.assistant_card.isVisibleTo(st) and st.assistant_btn.isVisibleTo(st)          # the button stays
    shutil.copy(Path(__file__).resolve().parents[1] / 'models' / assistant_qgis.base_path().name, tmp_path)
    st._home_workflow.plan = None
    st._refresh_smart_summary()
    assert st.assistant_btn.objectName() == 'AssistantOn' and st.assistant_card.isVisibleTo(st)
    dialog = AssistantDialog(st, st._assistant_readings)
    assert dialog.map_list.count() == 1 and 'fiumi' in dialog.map_list.item(0).text() and '%' in dialog.map_list.item(0).text()
    dialog.close(); p.unload()


def test_analyses_come_only_from_the_assistant_and_can_be_undone(tmp_path, monkeypatch):
    """Off: the page invites to switch it on and proposes nothing. On: it recognises the layers and proposes."""
    import shutil
    from pathlib import Path
    from envirostyle_qgis import assistant_qgis
    from envirostyle_qgis.site_analysis_qgis import MARK
    monkeypatch.setenv('ENVIROSTYLE_ASSISTANT_DIR', str(tmp_path))
    houses, risk = grid_layer(), _pai()
    houses.setName('edifici')
    p, st = _studio([houses, risk], home=True)
    st._use_tool('analysis')
    assert st.pal_list.count() == 0 and st.analysis_on.isVisibleTo(st)
    shutil.copy(Path(__file__).resolve().parents[1] / 'models' / assistant_qgis.base_path().name, tmp_path)
    st._refresh_smart_summary()
    st._refresh_candidates()
    assert not st.analysis_on.isVisibleTo(st) and houses.id() in st.analysis_kinds
    assert 'density' in [c['analysis']['id'] for c in st._candidates]
    st.pal_list.setCurrentRow([c['analysis']['id'] for c in st._candidates].index('density'))
    before, values = houses.renderer().dump(), risk.renderer().dump()
    st._render_preview()
    st.apply_btn.click()
    assert houses.customProperty(MARK) and houses.renderer().dump() != before
    assert risk.renderer().dump() == values             # colours that are values stay as they are
    st.undo_btn.click()
    assert houses.renderer().dump() == before and not houses.customProperty(MARK)
    p.unload()


def test_an_analysis_is_corrected_by_writing_what_is_wrong(tmp_path, monkeypatch):
    import shutil
    from pathlib import Path
    from envirostyle_qgis import assistant_qgis
    from envirostyle_qgis.site_analysis_qgis import SAID
    monkeypatch.setenv('ENVIROSTYLE_ASSISTANT_DIR', str(tmp_path))
    shutil.copy(Path(__file__).resolve().parents[1] / 'models' / assistant_qgis.base_path().name, tmp_path)
    houses, areas = grid_layer(), grid_layer()
    houses.setName('edifici'); areas.setName('zona_7')
    p, st = _studio([houses, areas], home=True)
    st._use_tool('analysis')
    shown = lambda: [c['analysis']['id'] for c in st._candidates]                 # noqa: E731
    assert 'green_blue' not in shown() and st.analysis_talk.isVisibleTo(st) and st.analysis_kinds[areas.id()].text() == 'Che cos’è?'
    st.analysis_input.setText('zona_7 è un parco'); st.analysis_send.click()
    assert 'green_blue' in shown() and st._candidate()['analysis']['id'] == 'green_blue' and 'zona_7' in st.analysis_reply.text()
    assert st.analysis_kinds[areas.id()].text() == 'Verde' and st.analysis_undo.isVisibleTo(st)
    st.analysis_undo.click()
    assert 'green_blue' not in shown() and not st.analysis_undo.isVisibleTo(st)
    st.analysis_input.setText('zona_7'); st.analysis_send.click()                 # half a sentence: a question with the answers
    assert st.analysis_answers.isVisibleTo(st) and 'set:green:' + areas.id() in st.analysis_chips
    menu = st.analysis_kinds[areas.id()].menu(); menu.aboutToShow.emit()         # the same answers in the row of the layer
    next(a for a in menu.actions() if a.text() == 'Verde').trigger(); _wait(50)
    assert 'green_blue' in shown() and not st.analysis_answers.isVisibleTo(st)
    st.ask_input.setText('il verde più scuro'); st._ask()                         # the question bar understands it too
    assert st._site_fix['colours']['green_blue']['green'] != '#A3CD9F'
    before = areas.renderer().dump()
    st._render_preview(); st.apply_btn.click()
    assert areas.renderer().dump() != before and areas.customProperty(SAID) == 'green'
    learned = lambda: [(r['name'], r['kind']) for r in assistant_qgis.load().lessons]        # noqa: E731
    assert learned() == [('zona_7', 'green')] and 'zona_7' in st.analysis_reply.text()       # remembered for the next maps
    st.undo_btn.click()
    assert areas.renderer().dump() == before and not areas.customProperty(SAID) and not learned()
    p.unload()


def test_links_are_readable_while_qgis_is_behind_our_window():
    from types import SimpleNamespace
    from qgis.PyQt.QtGui import QColor, QPalette
    from envirostyle_qgis.ui_theme import qt_tokens, relative_luminance
    Group, Role = QPalette.ColorGroup, QPalette.ColorRole
    for window, text in (('#1e1e1e', '#ffffff'), ('#f0f0f0', '#000000')):
        palette = QPalette()
        for role, colour in ((Role.Window, window), (Role.Base, window), (Role.Text, text), (Role.Highlight, '#ffb900')):
            palette.setColor(role, QColor(colour))
        palette.setColor(Group.Inactive, Role.Highlight, QColor(window))        # what Windows and Fusion do
        palette.setCurrentColorGroup(Group.Inactive)
        tokens = qt_tokens(SimpleNamespace(palette=lambda: palette))
        low, high = sorted(relative_luminance(tokens[k]) for k in ('link', 'window'))
        assert tokens['accent'] == '#FFB900' and (high + .05) / (low + .05) >= 4.5


def test_a_no_asks_what_was_meant_and_the_answer_is_learned(tmp_path, monkeypatch):
    """A refusal alone teaches nothing; the meaning the user chooses is tried, learned, listed, and can be shared or forgotten."""
    import shutil
    from pathlib import Path
    from qgis.PyQt.QtCore import QSettings, Qt
    from qgis.PyQt.QtWidgets import QPushButton
    from envirostyle_qgis import assistant_qgis, assistant_ui
    from envirostyle_qgis.i18n import tr
    monkeypatch.setenv('ENVIROSTYLE_ASSISTANT_DIR', str(tmp_path))
    shutil.copy(Path(__file__).resolve().parents[1] / 'models' / assistant_qgis.base_path().name, tmp_path)
    lyr = grid_layer(); lyr.setName('edifici')
    p, st = _studio([lyr], home=True)
    chips = lambda: {b.text(): b for b in st.guide_scroll.widget().findChildren(QPushButton) if b.objectName() == 'GoalChip'}       # noqa: E731
    st.ask_input.setText('più calda'); st._ask()
    assert st._proposal is not None and not chips()
    st._refuse_proposal(say=True)
    assert chips() and tr('più calda') not in chips() and not assistant_qgis.load().lessons
    st._meant('più calda', 'cooler')
    assert st._proposal is not None and assistant_qgis.requests().predict_intent('più calda')[0] == 'warmer'      # only tried
    st._accept_proposal()
    assert assistant_qgis.requests().predict_intent('più calda')[0] == 'cooler'
    dialog = assistant_ui.AssistantDialog(st)
    assert 'più calda' in dialog.listing.item(0).text()
    share = assistant_ui.ShareDialog(st, assistant_qgis.load())
    assert share.data()['requests'] == [{'text': 'più calda', 'intent': 'cooler'}]
    share.rows.item(0).setCheckState(Qt.CheckState.Unchecked)
    assert not share.data()['requests'] and not share.mail_btn.isEnabled()                   # nothing ticked, nothing to send
    QSettings('EnviroStyle', 'Studio').setValue(assistant_ui.INVITED, 0)
    st._sync_assistant()
    assert not st.assistant_help.isVisibleTo(st.assistant_card)
    from envirostyle_qgis.envirostyle.assistant.lessons import request_lesson
    assistant_qgis.teach([request_lesson(f'frase {w}', 'muted') for w in ('uno', 'due', 'tre', 'quattro')])
    st._sync_assistant()
    assert st.assistant_help.isVisibleTo(st.assistant_card)                                  # after five, one line
    st._assistant_invited('later')
    assert not st.assistant_help.isVisibleTo(st.assistant_card)
    dialog = assistant_ui.AssistantDialog(st)
    dialog.listing.setCurrentRow(dialog.listing.count() - 1 if not dialog.assistant.memory.get('goals') else 4)
    dialog._forget_sentence()
    assert len(assistant_qgis.load().lessons) == 4
    assistant_qgis.requests()
    p.unload()


def test_before_and_after_are_always_there(tmp_path):
    """From the first palette, for the map and for one layer; after Apply the left side keeps the old style."""
    lyr = grid_layer()
    p, st = _studio([lyr])
    for scope in ('map', 'layer'):
        st._set_scope(scope)
        st._go_section('colors'); st.pal_list.setCurrentRow(1)
        st._render_preview()
        assert st.before_box.isVisibleTo(st.stage) and st.before_canvas.layers()[0] is lyr, scope
        old = lyr.renderer().dump()
        st.apply_btn.click(); st._render_preview()
        left = st.before_canvas.layers()[0]
        assert lyr.renderer().dump() != old and left is not lyr and left.renderer().dump() == old, scope
        st.undo_btn.click(); st._render_preview()
        assert lyr.renderer().dump() == old and st.before_canvas.layers()[0] is lyr, scope
    st.compare_btn.click()
    st._render_preview()
    assert not st.before_box.isVisibleTo(st.stage)
    p.unload()


def test_first_run_tour_walks_and_remembers(tmp_path):
    from qgis.PyQt.QtCore import QSettings
    QSettings('EnviroStyle', 'Studio').remove('tour_done_v1')
    p, st = _studio([grid_layer()])
    bubble = st._start_tour()
    assert bubble is not None and bubble.isVisibleTo(st)
    for _ in range(len(bubble.steps)):
        bubble.next.click()
    assert st._start_tour() is None                    # done once: not shown again
    assert st._start_tour(force=True) is not None      # but available on request
    st._go_section('verify')
    assert st._tour is None                            # moving on closes it: it never covers another page
    p.unload()


def test_who_updates_sees_what_is_new_once_and_who_is_new_sees_the_tour():
    from qgis.PyQt.QtCore import QSettings
    from envirostyle_qgis.ask_ui import NEWS, NEWS_KEY
    settings = QSettings('EnviroStyle', 'Studio')
    p, st = _studio([grid_layer()], home=True)
    st.resize(1220, 790)
    _wait(500)
    st._tour = getattr(st, '_tour', None)
    st._tour and st._tour.finish()
    st._close_guide()
    settings.remove(NEWS_KEY); settings.setValue('tour_done_v1', 'true')         # who comes from an older version
    st._welcome()
    assert st.guide_panel.isVisibleTo(st) and NEWS[0] in st.guide_title.text() and st._tour is None
    st._news_tour(); _wait(50)
    assert st._tour is not None and not st.guide_panel.isVisibleTo(st)
    st._tour.finish()
    st._welcome()
    assert not st.guide_panel.isVisibleTo(st)                                     # once
    settings.remove(NEWS_KEY); settings.remove('tour_done_v1')                    # a new user: everything is new
    st._welcome()
    assert st._tour is not None and not st.guide_panel.isVisibleTo(st)
    st._tour.finish()
    p.unload()


# ---------------- 1.7: qualitative vs quantitative guards ----------------
def _pai():
    from qgis.core import QgsFillSymbol, QgsRendererCategory, QgsCategorizedSymbolRenderer
    lyr = grid_layer(2, ['R1', 'R2', 'R3', 'R4']); lyr.setName('rischio idraulico PAI')
    cats = [QgsRendererCategory(v, QgsFillSymbol.createSimple({'color': c}), v)
            for v, c in zip(['R1', 'R2', 'R3', 'R4'], ['#ffffb2', '#fecc5c', '#fd8d3c', '#e31a1c'])]
    lyr.setRenderer(QgsCategorizedSymbolRenderer('zona', cats))
    return lyr


def test_layer_nature_from_qgis_layers():
    from envirostyle_qgis.adjacency_qgis import layer_nature
    assert layer_nature(_pai())['nature'] == 'quantitative'
    q = QgsVectorLayer('Polygon?crs=EPSG:32633', 'Quartieri di Bari', 'memory')
    assert layer_nature(q)['nature'] == 'qualitative'


def test_processing_refuses_quantitative_unless_confirmed():
    from qgis.core import QgsProcessingException
    from envirostyle_qgis.processing_provider import EnviroStyleProvider
    global _PROVIDER
    reg = QgsApplication.processingRegistry()
    if reg.algorithmById('envirostyle:adjacency_polygons') is None:
        if reg.providerById('envirostyle') is not None:
            reg.removeProvider('envirostyle')
        _PROVIDER = EnviroStyleProvider(); reg.addProvider(_PROVIDER)
    processing, _ = _voronoi(20)
    pai = _pai(); QgsProject.instance().addMapLayer(pai)
    with pytest.raises(QgsProcessingException):
        processing.run('envirostyle:adjacency_polygons', {'INPUT': pai, 'PALETTE': 0, 'COLORS': 4, 'INTENSITY': 0,
                       'CORNERS': False, 'FIELD': 'es_color', 'OUTPUT': 'memory:'})
    r = processing.run('envirostyle:adjacency_polygons', {'INPUT': pai, 'PALETTE': 0, 'COLORS': 4, 'INTENSITY': 0,
                       'CORNERS': False, 'FIELD': 'es_color', 'CONFIRM_QUALITATIVE': True, 'OUTPUT': 'memory:'})
    assert r['CONFLICTS'] == 0


def test_map_mode_never_recolours_quantitative_layers():
    from envirostyle_qgis.makeover_adapter import build_map_preview
    from envirostyle_qgis.envirostyle.makeover import makeover_presets
    pai = _pai(); zone = grid_layer(); zone.setName('uso suolo')
    QgsProject.instance().addMapLayers([pai, zone])
    bundle = build_map_preview([pai, zone], makeover_presets(collection='high_contrast')[0])
    assert pai.id() not in bundle.styled and zone.id() in bundle.styled
    assert any('quantitativa' in s for s in bundle.skipped)


def test_contextual_area_action_preview_apply_undo(monkeypatch):
    from envirostyle_qgis import studio_palette
    monkeypatch.setattr(studio_palette.QMessageBox, 'question',   # temporary layer: confirm removal
                        staticmethod(lambda *a, **k: studio_palette.QMessageBox.StandardButton.Yes))
    pai = _pai()
    quart = QgsVectorLayer('Polygon?crs=EPSG:32633', 'Quartieri di Bari', 'memory')
    feats = []
    for i in range(16):
        r, c = divmod(i, 4); f = QgsFeature()
        f.setGeometry(QgsGeometry.fromWkt(f'POLYGON(({c} {r},{c+1} {r},{c+1} {r+1},{c} {r+1},{c} {r}))'))
        feats.append(f)
    quart.dataProvider().addFeatures(feats); quart.updateExtents()
    line = QgsVectorLayer('LineString?crs=EPSG:32633', 'strade', 'memory')
    p, st = _studio([quart, pai, line], active=quart)
    pick = lambda l: (st.layer_choice.setCurrentIndex(st.layer_choice.findData(l.id())), _wait(400))
    pick(quart)
    assert st.area_box.isVisible() and st.area_btn.isEnabled()
    st.area_btn.setChecked(True); _wait(700)
    assert st._area_layer is not None and st.apply_btn.isEnabled()
    n = len(QgsProject.instance().mapLayers())
    st._apply_clicked()
    assert len(QgsProject.instance().mapLayers()) == n + 1
    assert quart.fields().count() == 0          # source data untouched
    st._undo_clicked()
    assert len(QgsProject.instance().mapLayers()) == n
    pick(pai)
    assert st.area_box.isVisible() and not st.area_btn.isEnabled()
    assert not st.pal_adjacency.isEnabled() and not st.pal_adjacency.isChecked()
    assert [c.symbol().color().name() for c in pai.renderer().categories()] == ['#ffffb2', '#fecc5c', '#fd8d3c', '#e31a1c']
    pick(line)
    assert not st.area_box.isVisible()
    p.unload()


# ---------------- 1.0 release: the check cannot be bypassed ----------------
def _ensure_provider():
    from envirostyle_qgis.processing_provider import EnviroStyleProvider
    global _PROVIDER
    reg = QgsApplication.processingRegistry()
    if reg.algorithmById('envirostyle:adjacency_polygons') is None:
        if reg.providerById('envirostyle') is not None:
            reg.removeProvider('envirostyle')
        _PROVIDER = EnviroStyleProvider(); reg.addProvider(_PROVIDER)


def _gpkg(tmp_path, name, field, values):
    from qgis.core import QgsVectorFileWriter, QgsCoordinateTransformContext
    lyr = QgsVectorLayer(f'Polygon?crs=EPSG:32633&field={field}:string', 'x', 'memory')
    feats = []
    for i, v in enumerate(values):
        f = QgsFeature(lyr.fields())
        f.setGeometry(QgsGeometry.fromWkt(f'POLYGON(({i} 0,{i+1} 0,{i+1} 1,{i} 1,{i} 0))')); f[field] = v
        feats.append(f)
    lyr.dataProvider().addFeatures(feats)
    path = str(tmp_path / f'{name}.gpkg')
    QgsVectorFileWriter.writeAsVectorFormatV3(lyr, path, QgsCoordinateTransformContext(),
                                              QgsVectorFileWriter.SaveVectorOptions())
    return path


@pytest.mark.parametrize('kind', ['layer', 'id', 'selected', 'definition'])
def test_quantitative_check_not_bypassed_by_source_definitions(kind):
    from qgis.core import QgsProcessingException, QgsProcessingFeatureSourceDefinition
    _ensure_provider()
    processing, _ = _voronoi(10)
    pai = _pai(); QgsProject.instance().addMapLayer(pai); pai.selectAll()
    value = {'layer': pai, 'id': pai.id(),
             'selected': QgsProcessingFeatureSourceDefinition(pai.id(), True),
             'definition': QgsProcessingFeatureSourceDefinition(pai.id(), False)}[kind]
    with pytest.raises(QgsProcessingException):
        processing.run('envirostyle:adjacency_polygons', {'INPUT': value, 'PALETTE': 0, 'COLORS': 4,
                       'INTENSITY': 0, 'CORNERS': False, 'FIELD': 'es_color', 'OUTPUT': 'memory:'})


def test_file_inputs_judged_on_data_and_uncertain_needs_consent(tmp_path):
    from qgis.core import QgsProcessingException
    _ensure_provider()
    processing, _ = _voronoi(10)
    base = {'PALETTE': 0, 'COLORS': 4, 'INTENSITY': 0, 'CORNERS': False, 'FIELD': 'es_color', 'OUTPUT': 'memory:'}
    risky = _gpkg(tmp_path, 'zone', 'livello', ['alto', 'medio', 'basso', 'alto'])
    unknown = _gpkg(tmp_path, 'layer_17', 'cod', ['A', 'B', 'C', 'D'])
    ok = _gpkg(tmp_path, 'quartieri', 'nome', ['Murat', 'Libertà', 'Japigia', 'Carrassi'])
    for path in (risky, unknown):
        with pytest.raises(QgsProcessingException):
            processing.run('envirostyle:adjacency_polygons', dict(base, INPUT=path))
        assert processing.run('envirostyle:adjacency_polygons',
                              dict(base, INPUT=path, CONFIRM_QUALITATIVE=True))['CONFLICTS'] == 0
    assert processing.run('envirostyle:adjacency_polygons', dict(base, INPUT=ok))['CONFLICTS'] == 0


def test_area_preview_cache_invalidated_by_data_changes():
    from envirostyle_qgis.adjacency_qgis import data_fingerprint
    quart = QgsVectorLayer('Polygon?crs=EPSG:32633&field=nome:string', 'Quartieri di Bari', 'memory')
    feats = []
    for i in range(9):
        r, c = divmod(i, 3); f = QgsFeature(quart.fields())
        f.setGeometry(QgsGeometry.fromWkt(f'POLYGON(({c} {r},{c+1} {r},{c+1} {r+1},{c} {r+1},{c} {r}))'))
        f['nome'] = f'q{i}'; feats.append(f)
    quart.dataProvider().addFeatures(feats); quart.updateExtents()
    fp0 = data_fingerprint(quart)
    p, st = _studio([quart], active=quart)
    st.area_btn.setChecked(True); _wait(600)
    first = st._area_layer
    assert first is not None
    # move one vertex inside the extent: same id, count and extent
    quart.startEditing()
    fid = next(quart.getFeatures()).id()
    quart.changeGeometry(fid, QgsGeometry.fromWkt('POLYGON((0 0,1 0,1.5 0.5,0 1,0 0))'))
    assert data_fingerprint(quart) != fp0
    _wait(600)
    assert st._area_layer is not first          # recomputed, not served from cache
    geom = next(st._area_layer.getFeatures(QgsFeatureRequest().setFilterExpression('"nome" = \'q0\''))).geometry()
    assert 'POLYGON((0 0, 1 0, 1.5 0.5, 0 1, 0 0))' in geom.asWkt(1).replace('Polygon ', 'POLYGON').replace(' ((', '((') or \
        abs(geom.area() - QgsGeometry.fromWkt('POLYGON((0 0,1 0,1.5 0.5,0 1,0 0))').area()) < 1e-9
    quart.rollBack()
    p.unload()


def test_generated_geopackage_keep_or_delete(tmp_path):
    from envirostyle_qgis import generated_files as gf
    QgsProject.instance().setFileName(str(tmp_path / 'progetto.qgz'))
    quart = QgsVectorLayer('Polygon?crs=EPSG:32633&field=nome:string', 'Quartieri di Bari', 'memory')
    feats = []
    for i in range(4):
        f = QgsFeature(quart.fields())
        f.setGeometry(QgsGeometry.fromWkt(f'POLYGON(({i} 0,{i+1} 0,{i+1} 1,{i} 1,{i} 0))')); f['nome'] = f'q{i}'
        feats.append(f)
    quart.dataProvider().addFeatures(feats); quart.updateExtents()
    p, st = _studio([quart], active=quart)
    for choice in ('keep', 'delete'):
        st.area_btn.setChecked(True)
        for _ in range(40):                          # as the user does: only when the button is on
            _wait(250)
            if st._ready_to_apply and st._area_layer is not None:
                break
        st._apply_clicked()
        path = st._last_area[3]
        norm = lambda x: str(Path(x).resolve())      # the registry keeps resolved paths (Windows separators)
        assert path and os.path.exists(path) and norm(path) in gf.registered()
        orig = gf.ask_keep_or_delete
        gf.ask_keep_or_delete = (lambda parent, pth: (True, 'kept')) if choice == 'keep' else \
            (lambda parent, pth: gf.delete_file(pth))
        try:
            st._undo_clicked()
        finally:
            gf.ask_keep_or_delete = orig
        assert os.path.exists(path) == (choice == 'keep')
        assert (norm(path) in gf.registered()) == (choice == 'keep')
    # the manager dialog lists the kept file as unused and deletes it on request
    dlg = gf.GeneratedFilesDialog()
    assert dlg.tree.topLevelItemCount() == 1
    kept = dlg.tree.topLevelItem(0).text(0)
    ok, _ = gf.delete_file(kept)
    assert ok and not os.path.exists(kept) and not gf.registered()
    p.unload()
    QgsProject.instance().setFileName('')


def _feature_layer(uri, name, wkt):
    from qgis.core import QgsFeature, QgsGeometry
    lyr = QgsVectorLayer(uri, name, 'memory')
    f = QgsFeature(lyr.fields()); f.setGeometry(QgsGeometry.fromWkt(wkt)); lyr.dataProvider().addFeatures([f])
    return lyr


def test_cartographic_finishing_whole_map_and_reapply():
    from envirostyle_qgis.makeover_adapter import build_map_preview, describe_layer, MapMakeoverTransaction
    from envirostyle_qgis.cartography_qgis import TAG, own_dd_only, OUTLINE_MAX_SCALE, FOOTPRINT_MIN_SCALE
    import importlib
    v = importlib.import_module('envirostyle_qgis.envirostyle.vocabulary')
    from qgis.gui import QgsMapCanvas
    b = _feature_layer('Polygon?crs=EPSG:32633&field=altezza:double', 'edifici',
                       'POLYGON((0 0,20 0,20 20,0 20,0 0))')
    r = _feature_layer('LineString?crs=EPSG:32633', 'strade', 'LINESTRING(-50 -5,80 -5)')
    pal = v.get_design_palette('es_litorale')
    preset = {'name': 'Litorale', 'theme': 'quiet_context', 'water_scheme': 'adriatic', 'colors': dict(pal['map_roles'])}
    bundle = build_map_preview([b, r], preset)
    assert bundle.count == 2
    _, cb = bundle.styled[b.id()]; _, cr_ = bundle.styled[r.id()]
    sym = cb.renderer().symbol()
    outline = sym.symbolLayer(sym.symbolLayerCount() - 1)
    assert outline.layerType() == 'SimpleLine' and abs(outline.width() - 0.1) < 1e-6
    exprs = [outline.dataDefinedProperties().property(k).expressionString() for k in outline.dataDefinedProperties().propertyKeys()]
    assert any(TAG in e and str(OUTLINE_MAX_SCALE) in e for e in exprs)
    assert cb.hasScaleBasedVisibility() and cb.minimumScale() == FOOTPRINT_MIN_SCALE
    line_exprs = [cr_.renderer().symbol().symbolLayer(0).dataDefinedProperties().property(k).expressionString()
                  for k in cr_.renderer().symbol().symbolLayer(0).dataDefinedProperties().propertyKeys()]
    assert any('scale_linear(@map_scale' in e for e in line_exprs)
    assert any('Edifici' in n or 'edifici' in n for n in bundle.notes)
    # apply, then a second makeover still recognises the layers (own rules are not "protected")
    t = MapMakeoverTransaction(QgsMapCanvas()); t.commit(bundle)
    assert b.hasScaleBasedVisibility() and own_dd_only(b.renderer().symbol())
    assert describe_layer(r)['renderer'] == 'single'
    again = build_map_preview([b, r], preset)
    assert again.count == 2
    s2 = again.styled[b.id()][1].renderer().symbol()
    assert sum(1 for i in range(s2.symbolLayerCount()) if s2.symbolLayer(i).layerType() == 'SimpleLine') == 1
    # undo restores the original style, scale visibility included
    assert t.undo() and not b.hasScaleBasedVisibility()
    # options off: nothing added
    plain = build_map_preview([b, r], preset, building_outlines=False, scale_rules=False)
    assert not plain.styled[b.id()][1].hasScaleBasedVisibility()
    assert plain.styled[b.id()][1].renderer().symbol().symbolLayerCount() == 1


def test_scale_visibility_only_for_footprints_and_respects_user_settings():
    from envirostyle_qgis.cartography_qgis import finish
    zone = _feature_layer('Polygon?crs=EPSG:32633', 'zone residenziali', 'POLYGON((0 0,9 0,9 9,0 0))')
    mine = _feature_layer('Polygon?crs=EPSG:32633', 'edifici', 'POLYGON((0 0,9 0,9 9,0 0))')
    mine.setScaleBasedVisibility(True); mine.setMinimumScale(5000)
    preset = {'colors': {'background': '#FAF6EE', 'built': '#EFE7D9'}}
    finish(zone, mode='buildings', role='built', preset=preset)
    finish(mine, mode='buildings', role='built', preset=preset)
    assert not zone.hasScaleBasedVisibility()          # a land-use zone is not hidden
    assert mine.minimumScale() == 5000                 # the user's own setting wins


def test_layer_scope_finishing_and_dark_outline():
    from envirostyle_qgis.cartography_qgis import outline_colour
    from envirostyle_qgis.envirostyle.matching import to_oklch
    assert to_oklch(outline_colour('#53595F', '#141B24'))[0] > to_oklch('#53595F')[0]   # night theme: lighter
    b = _feature_layer('Polygon?crs=EPSG:32633', 'edifici', 'POLYGON((0 0,20 0,20 20,0 20,0 0))')
    p, st = _studio([b])
    st.pal_hc.setChecked(False)
    st._request_preview(); _wait(300)
    assert st._clone is not None
    st.pal_list.setCurrentRow(0); _wait(300)
    st.pal_role.setCurrentIndex(st.pal_role.findData('built')); _wait(300)
    st._apply_palette()
    sym = b.renderer().symbol()
    assert sym.symbolLayerCount() == 2 and b.hasScaleBasedVisibility()
    st.pal_scale.setChecked(False); st.pal_outline.setChecked(False); _wait(300)
    st._apply_palette()
    assert b.renderer().symbol().symbolLayerCount() == 1
    p.unload()


# ---------------- 1.1: Layer Doctor automatic repair ----------------
def _gpkg_layer(tmp_path, name, geom, fields, rows):
    """Editable GeoPackage layer (rows: (wkt, [values]))."""
    from qgis.core import QgsVectorFileWriter
    mem = QgsVectorLayer('{}?crs=EPSG:32633&{}'.format(geom, '&'.join('field=' + f for f in fields)), name, 'memory')
    feats = []
    for wkt, values in rows:
        f = QgsFeature(mem.fields())
        f.setGeometry(QgsGeometry.fromWkt(wkt))
        f.setAttributes(values)
        feats.append(f)
    mem.dataProvider().addFeatures(feats)
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName = 'GPKG'
    opts.layerName = name
    path = str(tmp_path / (name + '.gpkg'))
    QgsVectorFileWriter.writeAsVectorFormatV3(mem, path, QgsProject.instance().transformContext(), opts)
    lyr = QgsVectorLayer(path + '|layername=' + name, name, 'ogr')
    assert lyr.isValid()
    QgsProject.instance().addMapLayer(lyr)
    return lyr


def _sq(x, y, s=100):
    return 'POLYGON(({x} {y},{a} {y},{a} {b},{x} {b},{x} {y}))'.format(x=x, y=y, a=x + s, b=y + s)


def test_layer_doctor_rebuilds_values_repairs_saves_and_undoes(tmp_path):
    import os
    from qgis.core import NULL
    from envirostyle_qgis.layer_doctor.engine.repair_qgis import analyse_layer, apply_plan, undo_repair
    rows = []
    for i in range(9):
        r, c = divmod(i, 3)
        rows.append((_sq(c * 100, r * 100), [i + 1, 'bosco' if c < 2 else 'prato', 10000.0, 'R{}'.format(r)]))
    rows[4] = (rows[4][0], [NULL, NULL, NULL, 'R1'])             # centre: id, uso, area missing
    rows[8] = ('POLYGON((200 200,300 300,300 200,200 300,200 200))', [9, 'prato', 10000.0, 'R2'])  # bow-tie
    rows.append((_sq(0, 0), [1, 'bosco', 10000.0, 'R0']))        # exact duplicate of the first
    lyr = _gpkg_layer(tmp_path, 'zone', 'Polygon', ['id:integer', 'uso:string', 'area_mq:double', 'zona:string'], rows)
    plan = analyse_layer(lyr)
    got = {(f.fid, f.field): f for f in plan.fills}
    centre = [f.id() for f in lyr.getFeatures() if f['zona'] == 'R1' and f['id'] in (None, NULL)][0]
    assert got[(centre, 'id')].value == 10, plan.fills
    assert got[(centre, 'uso')].value == 'bosco', plan.fills
    assert abs(got[(centre, 'area_mq')].value - 10000.0) < 1, plan.fills
    assert plan.summary['geometry_invalid'] == 1 and plan.summary['removals'] == 1, plan.summary
    before = lyr.featureCount()
    record = apply_plan(lyr, plan)
    assert not lyr.isEditable() and not lyr.isModified()        # saved
    assert lyr.featureCount() == before - 1
    assert all(f.geometry().isGeosValid() for f in lyr.getFeatures())
    assert lyr.getFeature(centre)['uso'] == 'bosco'
    assert os.path.isfile(record.backup_path)
    undo_repair(lyr, record)
    assert lyr.featureCount() == before
    assert lyr.getFeature(centre)['uso'] in (None, NULL)
    assert sum(not f.geometry().isGeosValid() for f in lyr.getFeatures()) == 1


def test_layer_doctor_reconnects_line_ends(tmp_path):
    from envirostyle_qgis.layer_doctor.engine.repair_qgis import analyse_layer, apply_plan
    lyr = _gpkg_layer(tmp_path, 'strade', 'LineString', ['nome:string'], [
        ('LINESTRING(0 0, 100 0)', ['a']), ('LINESTRING(101 0, 200 0)', ['b'])])
    plan = analyse_layer(lyr, line_gap_m=2.0)
    assert plan.summary['geometry_gaps'] == 1, plan.summary
    apply_plan(lyr, plan)
    ends = sorted((round(p.x(), 3), round(p.y(), 3)) for f in lyr.getFeatures()
                  for p in (f.geometry().asPolyline()[0], f.geometry().asPolyline()[-1]))
    assert ends.count((100.0, 0.0)) == 2 or ends.count((101.0, 0.0)) == 2, ends


def test_layer_doctor_is_a_studio_section():
    p, st = _studio([grid_layer()])
    p.open_layer_doctor()
    assert st._tab_key() == 'quality'
    st._quality_analyse()
    assert st.apply_btn.text() in ('Ripara layer', 'Repair layer')
    p.unload()


def test_layer_doctor_replaces_read_only_layer_in_project_and_undo_puts_it_back(tmp_path):
    from qgis.core import QgsProject
    from envirostyle_qgis.layer_doctor.engine.repair_qgis import copy_folder
    csv = tmp_path / 'usi.csv'
    lines = ['id;uso;wkt']
    for r in range(3):
        for c in range(3):
            n = r * 3 + c + 1
            lines.append('{};{};{}'.format(n, '' if n == 5 else 'bosco', _sq(c * 100, r * 100)))
    csv.write_text('\n'.join(lines), encoding='utf-8')
    uri = '{}?delimiter=;&wktField=wkt&crs=EPSG:32633'.format(csv.as_uri())
    lyr = QgsVectorLayer(uri, 'usi del suolo', 'delimitedtext')
    assert lyr.isValid() and not lyr.supportsEditing()
    other = grid_layer()
    p, st = _studio([other, lyr])
    st.layer_choice.setCurrentIndex(st.layer_choice.findData(lyr.id()))
    st._show_secondary('quality')
    st._quality_analyse()
    asked = []
    st._quality_ask_copy_mode = lambda layer: asked.append(layer.name()) or 'replace'
    root = QgsProject.instance().layerTreeRoot()
    slot = [n.layerId() for n in root.findLayers()].index(lyr.id())
    original_id = lyr.id()
    st._quality_repair()
    assert asked == ['usi del suolo']                      # the user was asked first
    assert QgsProject.instance().mapLayer(original_id) is None
    copy = st.selected_layer()
    assert copy.name() == 'usi del suolo' and copy.providerType() == 'ogr'
    assert [n.layerId() for n in root.findLayers()].index(copy.id()) == slot   # same place
    assert sorted(f['uso'] for f in copy.getFeatures()) == ['bosco'] * 9      # fixed
    assert st.undo_btn.isEnabled()
    copy_id = copy.id()
    st._quality_undo()
    back = st.selected_layer()
    assert back.providerType() == 'delimitedtext' and back.name() == 'usi del suolo'
    assert QgsProject.instance().mapLayer(copy_id) is None
    assert [n.layerId() for n in root.findLayers()].index(back.id()) == slot
    gpkg = _gpkg_layer(tmp_path, 'z', 'Polygon', ['a:integer'], [(_sq(0, 0), [1])])
    assert copy_folder(gpkg) == tmp_path                   # repaired copies go next to the file
    p.unload()
    QgsProject.instance().removeMapLayer(back.id())


def test_layer_doctor_always_asks_how_to_repair(tmp_path, monkeypatch):
    from qgis.PyQt.QtWidgets import QMessageBox
    lyr = _gpkg_layer(tmp_path, 'usi', 'Polygon', ['id:integer'], [(_sq(0, 0), [1])])
    p, st = _studio([lyr])
    seen = []

    def click(text):
        def fake_exec(box):
            buttons = {b.text(): b for b in box.buttons()}
            seen.append(sorted(buttons))
            box.clickedButton = lambda: buttons.get(text)
            return 0
        monkeypatch.setattr(QMessageBox, 'exec', fake_exec)

    expected = {'Correggi il layer': 'in_place', 'Copia al posto del layer': 'replace', 'Copia accanto': 'beside',
                'Fix the layer': 'in_place', 'Copy in place of the layer': 'replace', 'Copy alongside': 'beside'}
    answers = set()
    for text, mode in expected.items():
        click(text)
        result = st._quality_ask_copy_mode(lyr)
        if result is not None:
            assert result == mode
            answers.add(result)
    assert answers == {'in_place', 'replace', 'beside'}    # editable: three ways to repair
    assert len(seen[0]) == 4                               # ...plus Cancel
    click('nothing')
    assert st._quality_ask_copy_mode(lyr) is None          # closed / cancelled
    p.unload()


@pytest.mark.parametrize('mode', ['replace', 'beside'])
def test_layer_doctor_editable_layer_can_be_repaired_as_a_loaded_copy(tmp_path, mode):
    from qgis.core import NULL, QgsProject
    rows = [(_sq(c * 100, r * 100), [r * 3 + c + 1, 'bosco']) for r in range(3) for c in range(3)]
    rows[4] = (rows[4][0], [5, NULL])
    lyr = _gpkg_layer(tmp_path, 'usi', 'Polygon', ['id:integer', 'uso:string'], rows)
    other = grid_layer()                 # the stub's active layer must survive the swap
    p, st = _studio([other, lyr])
    st.layer_choice.setCurrentIndex(st.layer_choice.findData(lyr.id()))
    st._show_secondary('quality')
    st._quality_analyse()
    st._quality_ask_copy_mode = lambda layer: mode
    original_id = lyr.id()
    st._quality_repair()
    copy = st.selected_layer()
    assert copy.id() != original_id and copy.providerType() == 'ogr'
    assert '_riparato' in copy.source() and QgsProject.instance().mapLayer(copy.id()) is copy
    assert sorted(f['uso'] for f in copy.getFeatures()) == ['bosco'] * 9      # copy fixed
    original = QgsProject.instance().mapLayer(original_id)
    if mode == 'replace':
        assert original is None and copy.name() == 'usi'
    else:
        assert original is not None and copy.name() == 'usi (riparato)'
        assert NULL in [f['uso'] for f in original.getFeatures()]            # original untouched
    st._quality_undo()
    p.unload()
    folder = str(tmp_path).replace('\\', '/')
    QgsProject.instance().removeMapLayers(
        [i for i, l in QgsProject.instance().mapLayers().items()
         if l.source().replace('\\', '/').startswith(folder)] + [other.id()])


def test_legend_section_previews_map_and_legend_and_saves_one_file(tmp_path, monkeypatch):
    from qgis.core import QgsLayoutItemLegend, QgsLayoutItemMap
    from envirostyle_qgis import legend_ui
    zone = grid_layer()
    water = QgsVectorLayer('Polygon?crs=EPSG:32633', 'fiumi', 'memory')
    f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt('POLYGON((0 0,300 120,300 150,0 30,0 0))'))
    water.dataProvider().addFeatures([f])
    p, st = _studio([water, zone])
    st.legend_position.setCurrentIndex(st.legend_position.findData('right'))
    st._go_section('publish'); _wait(900)
    # the sheet replaces the layer canvas, and shows exactly what will be saved
    assert st.preview.isHidden() and not st.legend_view.isHidden()
    assert st.apply_btn.isHidden() and st.layer_choice.isHidden()   # nothing to pick or apply here
    assert st.legend_layers.count() == 2 and ' · ' in st.legend_title.text()
    assert not st.legend_view.pixmap().isNull() and st.legend_save_btn.isEnabled()

    def legend_and_map(layout):
        items = layout.items()
        legend = next(i for i in items if isinstance(i, QgsLayoutItemLegend))
        maps = [i for i in items if isinstance(i, QgsLayoutItemMap)]
        return legend, maps

    legend, maps = legend_and_map(st._legend_layout)
    assert len(maps) == 1 and legend.linkedMap() is maps[0]
    assert len(legend.model().rootGroup().children()) == 2
    st.legend_layers.item(1).setCheckState(legend_ui.Qt.CheckState.Unchecked); _wait(700)
    legend, maps = legend_and_map(st._legend_layout)
    assert [n.layer().name() for n in legend.model().rootGroup().findLayers()] == ['fiumi']
    assert len(maps[0].layers()) == 2           # the map still shows every visible layer

    # a complete sheet: title, source, scale bar and north arrow; the source stays in the project
    from qgis.core import QgsLayoutItemLabel, QgsLayoutItemPicture, QgsLayoutItemScaleBar
    st.legend_source.textEdited.emit('Comune di Vienna'); st.legend_source.setText('Comune di Vienna'); _wait(700)

    def kinds(layout):
        items = layout.items()
        return ([i.text() for i in items if isinstance(i, QgsLayoutItemLabel)],
                sum(isinstance(i, QgsLayoutItemScaleBar) for i in items),
                sum(isinstance(i, QgsLayoutItemPicture) for i in items))

    labels, bars, arrows = kinds(st._legend_layout)
    assert st.legend_title.text() in labels and any('Comune di Vienna' in t for t in labels)
    assert bars == 1 and arrows == 1
    assert QgsProject.instance().readEntry('EnviroStyle', 'sheet_source')[0] == 'Comune di Vienna'
    st.legend_furniture.setChecked(False); _wait(700)
    assert kinds(st._legend_layout)[1:] == (0, 0)
    st.section_buttons['share'].click(); _wait(300)
    assert st.current_section() == 'share'
    st._go_section('publish'); _wait(700)

    st.legend_position.setCurrentIndex(st.legend_position.findData('legend')); _wait(700)
    legend, maps = legend_and_map(st._legend_layout)
    assert not maps and st._legend_layout.pageCollection().page(0).pageSize().width() < 150

    monkeypatch.setattr(legend_ui.QFileDialog, 'getSaveFileName',
                        staticmethod(lambda *a, **k: (str(tmp_path / 'sheet'), 'PDF (*.pdf)')))
    st._legend_save()
    assert (tmp_path / 'sheet.pdf').stat().st_size > 0
    before = len(QgsProject.instance().layoutManager().layouts())
    st._legend_open_layout()
    assert len(QgsProject.instance().layoutManager().layouts()) == before + 1
    st._go_section('colors')
    assert not st.preview.isHidden() and st.legend_view.isHidden()
    assert not st.apply_btn.isHidden() and not st.layer_choice.isHidden()
    for layout in QgsProject.instance().layoutManager().layouts():
        QgsProject.instance().layoutManager().removeLayout(layout)
    p.unload()


def test_visibility_by_zoom_suggests_saves_and_restores_layer_scales():
    from qgis.core import QgsLayoutItemLegend
    zone = grid_layer()
    buildings = QgsVectorLayer('Polygon?crs=EPSG:32633', 'edifici', 'memory')
    f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt('POLYGON((10 10,20 10,20 20,10 20,10 10))'))
    buildings.dataProvider().addFeatures([f])
    p, st = _studio([buildings, zone])
    st.legend_position.setCurrentIndex(st.legend_position.findData('right'))
    st._go_section('publish'); _wait(900)
    assert st.zoom_table.rowCount() == 2 and not st.zoom_restore_btn.isEnabled()
    assert all(st.zoom_table.cellWidget(r, 1).currentData() is None for r in range(2))
    st._zoom_suggest(); _wait(700)
    # buildings only from 1:25 000; the polygon grid has no hint and stays visible
    assert buildings.hasScaleBasedVisibility() and buildings.minimumScale() == 25250   # 1:25 000 included
    assert not zone.hasScaleBasedVisibility() and st.zoom_restore_btn.isEnabled()

    def listed():
        legend = next(i for i in st._legend_layout.items() if isinstance(i, QgsLayoutItemLegend))
        return [n.layer().name() for n in legend.model().rootGroup().findLayers()]

    st.legend_scale.setCurrentIndex(st.legend_scale.findData(25000)); _wait(700)
    assert listed() == ['edifici', 'zone']
    st.legend_scale.setCurrentIndex(st.legend_scale.findData(50000)); _wait(700)
    assert listed() == ['zone']                   # not drawn at 1:50 000, not in the legend
    st.legend_visible_only.setChecked(False); _wait(700)
    assert listed() == ['edifici', 'zone']
    # a single layer by hand, then undo everything
    st.zoom_table.cellWidget(1, 1).setCurrentIndex(st.zoom_table.cellWidget(1, 1).findData(500000))
    assert zone.hasScaleBasedVisibility() and zone.minimumScale() == 505000
    st._zoom_restore()
    assert not buildings.hasScaleBasedVisibility() and not zone.hasScaleBasedVisibility()
    assert not st.zoom_restore_btn.isEnabled()
    p.unload()


def test_web_package_has_sld_with_scales_and_a_legend_that_follows_the_zoom(tmp_path, monkeypatch):
    import json
    from envirostyle_qgis import legend_ui
    zone = grid_layer()
    buildings = QgsVectorLayer('Polygon?crs=EPSG:32633', 'edifici', 'memory')
    f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt('POLYGON((10 10,20 10,20 20,10 20,10 10))'))
    buildings.dataProvider().addFeatures([f])
    p, st = _studio([buildings, zone])
    st._go_section('publish'); _wait(700)
    st._zoom_suggest(); _wait(500)
    monkeypatch.setattr(legend_ui.QFileDialog, 'getExistingDirectory', staticmethod(lambda *a, **k: str(tmp_path)))
    monkeypatch.setattr(legend_ui.QMessageBox, 'exec', lambda self: 0)
    st._legend_export_web()
    root = tmp_path / 'envirostyle_web'
    for name in ('README.md', 'demo.html', 'legend/envirostyle-legend.js', 'legend/envirostyle-legend.css',
                 'legend/legend-data.js', 'sld/01_edifici.sld', 'sld/02_zone.sld', 'qml/01_edifici.qml'):
        assert (root / name).is_file(), name
    assert 'MaxScaleDenominator>25250<' in (root / 'sld/01_edifici.sld').read_text(encoding='utf-8')
    data = json.loads((root / 'legend/legend.json').read_text(encoding='utf-8'))
    first, second = data['layers']
    assert first['name'] == 'edifici' and first['max_scale_denominator'] == 25250
    assert first['visible_down_to'] == 25000 and 14 < first['minzoom'] < 15
    assert second['max_scale_denominator'] is None
    assert [i['label'] for i in second['items']] == [c.label() for c in zone.renderer().categories()]
    assert all(item['icon'].startswith('data:image/png;base64,') for item in second['items'])
    assert data['title'] == st.legend_title.text() and data['labels']['visible_from']
    st._legend_export_web()                     # never overwrites an earlier package
    assert (tmp_path / 'envirostyle_web_2' / 'legend' / 'legend.json').is_file()
    st._zoom_restore()
    p.unload()



def _roads_layer():
    roads = QgsVectorLayer('LineString?crs=EPSG:32633&field=class:string&field=surface:string'
                           '&field=is_tunnel:boolean', 'roads', 'memory')
    rows = [('motorway', 'asphalt', False), ('primary', 'asphalt', False), ('primary', 'asphalt', True),
            ('residential', 'asphalt', False), ('residential', 'sett', False), ('footway', None, False)] * 3
    feats = []
    for i, (cls, surface, tunnel) in enumerate(rows):
        f = QgsFeature(roads.fields())
        f.setGeometry(QgsGeometry.fromWkt(f'LINESTRING({i * 10} 0, {i * 10} 100)'))
        f.setAttributes([cls, surface, tunnel])
        feats.append(f)
    roads.dataProvider().addFeatures(feats)
    return roads


def test_road_renderer_one_rule_per_road_type_with_historic_and_tunnels():
    from qgis.core import QgsRenderContext, QgsRuleBasedRenderer
    from envirostyle_qgis.road_style_qgis import road_plan, road_renderer
    roads = _roads_layer()
    plan = road_plan(roads)
    assert plan['field'] == 'class' and plan['surface'] == 'surface' and plan['tunnel'] == 'is_tunnel'
    renderer = road_renderer(plan, {'background': '#F6F1E7', 'accent': '#C8553D', 'roads': '#8A8178'})
    assert isinstance(renderer, QgsRuleBasedRenderer) and renderer.usingSymbolLevels()
    labels = [r.label() for r in renderer.rootRule().children()]
    assert any('in galleria' in label or 'in tunnel' in label for label in labels)
    ctx = QgsRenderContext()
    renderer.startRender(ctx, roads.fields())
    by_class = {}
    for f in roads.getFeatures():
        rules = renderer.rootRule().rulesForFeature(f, ctx)
        assert len(rules) == 1, (f.attributes(), [r.label() for r in rules])   # every road drawn once
        by_class.setdefault((f['class'], f['surface'], f['is_tunnel']), rules[0].label())
    renderer.stopRender(ctx)
    paved = by_class[('residential', 'sett', False)]
    assert paved != by_class[('residential', 'asphalt', False)]
    assert by_class[('primary', 'asphalt', True)] != by_class[('primary', 'asphalt', False)]
    # minor streets hide when zooming out, motorways never do
    rules = {r.label(): r for r in renderer.rootRule().children()}
    assert rules[by_class[('motorway', 'asphalt', False)]].minimumScale() == 0
    assert 0 < rules[by_class[('residential', 'asphalt', False)]].minimumScale() <= 60000


def test_symbol_studio_road_style_preview_and_apply_with_backup(monkeypatch):
    from qgis.core import QgsRuleBasedRenderer
    from envirostyle_qgis import symbol_studio_ui
    roads = _roads_layer()
    p, st = _studio([roads], active=roads)
    st._go_section('symbols'); st.tabs.setCurrentWidget(st._symbol_widget); _wait(300)
    st._sync_symbol_tab()
    assert st.symbol_roads.isVisibleTo(st) and st.symbol_roads.isChecked()
    assert 'class' in st.symbol_roads_note.text()
    clone = roads.clone()
    st._symbol_preview(clone)
    assert isinstance(clone.renderer(), QgsRuleBasedRenderer)
    assert not isinstance(roads.renderer(), QgsRuleBasedRenderer)        # preview never touches the layer
    monkeypatch.setattr(symbol_studio_ui.QMessageBox, 'question',
                        staticmethod(lambda *a, **k: symbol_studio_ui.QMessageBox.StandardButton.Yes))
    styles_before = len(roads.styleManager().styles())
    st._symbol_apply()
    assert isinstance(roads.renderer(), QgsRuleBasedRenderer)
    assert len(roads.styleManager().styles()) == styles_before + 1        # original style saved first
    st.symbol_gallery.itemClicked.emit(st.symbol_gallery.item(0))
    assert not st.symbol_roads.isChecked()                                # a gallery symbol means one symbol
    p.unload()


def test_legend_names_are_readable_editable_and_never_rename_the_layer():
    from envirostyle_qgis.legend_names_qgis import legend_name, set_legend_name
    from envirostyle_qgis.web_legend_qgis import legend_data
    green = QgsVectorLayer('Polygon?crs=EPSG:32633', 'green_spaces', 'memory')
    QgsProject.instance().addMapLayer(green)
    try:
        assert legend_name(green) == 'Green spaces'
        set_legend_name(green, 'Parchi e giardini')
        assert legend_name(green) == 'Parchi e giardini' and green.name() == 'green_spaces'
        assert legend_data([green], 'Vienna')['layers'][0]['title'] == 'Parchi e giardini'
        set_legend_name(green, '')
        assert legend_name(green) == 'Green spaces'
    finally:
        QgsProject.instance().removeMapLayer(green.id())


def test_web_package_keeps_layers_whose_symbols_sld_cannot_describe(tmp_path):
    from qgis.core import QgsShapeburstFillSymbolLayer, QgsSingleSymbolRenderer
    from qgis.PyQt.QtGui import QColor
    from envirostyle_qgis.web_legend_qgis import export_web_package
    water = QgsVectorLayer('Polygon?crs=EPSG:32633', 'water', 'memory')
    f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt('POLYGON((0 0,100 0,100 50,0 50,0 0))'))
    water.dataProvider().addFeatures([f])
    symbol = QgsFillSymbol()
    symbol.changeSymbolLayer(0, QgsShapeburstFillSymbolLayer(QColor('#2F7FA3'), QColor('#D9EEF5')))
    water.setRenderer(QgsSingleSymbolRenderer(symbol))
    result = export_web_package(str(tmp_path), [water], title='Vienna')
    sld = (tmp_path / 'envirostyle_web' / 'sld' / '01_water.sld').read_text(encoding='utf-8')
    assert 'PolygonSymbolizer' in sld and '#2f7fa3' in sld.lower()
    assert any('SLD' in w and 'water' in w for w in result['warnings'])
    assert isinstance(water.renderer().symbol().symbolLayer(0), QgsShapeburstFillSymbolLayer)   # layer untouched


def test_quality_badge_ignores_optional_attributes():
    from envirostyle_qgis.layer_hints import quick_quality
    lyr = QgsVectorLayer('Point?crs=EPSG:32633&field=name:string&field=wikidata:string&field=height:double',
                         'osm', 'memory')
    feats = []
    for i in range(40):
        f = QgsFeature(lyr.fields()); f.setGeometry(QgsGeometry.fromWkt(f'POINT({i} {i})'))
        f.setAttributes([f'n{i}', 'Q1' if i < 3 else None, None if i == 5 else 2.5])
        feats.append(f)
    lyr.dataProvider().addFeatures(feats)
    assert quick_quality(lyr)['missing'] == 1        # the empty height counts, the sparse tag does not


def _sites_layer():
    sites = QgsVectorLayer('Polygon?crs=EPSG:32633&field=nome:string&field=stato_proc:string',
                           'siti_contaminati', 'memory')
    states = ['Contaminato', 'Potenzialmente contaminato', 'In bonifica', 'Bonificato', 'Contaminato', None]
    feats = []
    for i, state in enumerate(states * 2):
        f = QgsFeature(sites.fields())
        f.setGeometry(QgsGeometry.fromWkt(f'POLYGON(({i*20} 0,{i*20+15} 0,{i*20+15} 15,{i*20} 15,{i*20} 0))'))
        f.setAttributes([f'Sito {i}', state])
        feats.append(f)
    sites.dataProvider().addFeatures(feats)
    return sites


def test_thematic_renderer_recognises_contaminated_sites():
    from qgis.core import QgsCategorizedSymbolRenderer, QgsSimpleFillSymbolLayer
    from qgis.PyQt.QtCore import Qt
    from envirostyle_qgis.thematic_style_qgis import category_renderer, thematic_plan
    sites = _sites_layer()
    plan = thematic_plan(sites)
    assert plan['domain'] == 'contamination' and plan['field'] == 'stato_proc'
    assert plan['values'][0] == 'Contaminato'                  # ordered by meaning, not alphabetically
    renderer = category_renderer(plan, {'accent': '#C8644E', 'background': '#F4F1EA'})
    assert isinstance(renderer, QgsCategorizedSymbolRenderer)
    cats = {c.value(): c for c in renderer.categories()}
    assert set(plan['values']) < set(cats) and None in cats   # empty cells still drawn, as 'other values'
    potential = cats['Potenzialmente contaminato'].symbol().symbolLayer(0)
    assert isinstance(potential, QgsSimpleFillSymbolLayer) and potential.strokeStyle() == Qt.PenStyle.DashLine
    red = cats['Contaminato'].symbol().color()
    assert red.red() > red.green() and red.red() > red.blue()
    # any other field: palette colours, one per value
    generic = thematic_plan(sites, 'nome')
    assert generic['domain'] is None and len(generic['values']) == 12


def test_symbol_studio_colours_a_recognised_theme_and_applies_with_backup(monkeypatch):
    from qgis.core import QgsCategorizedSymbolRenderer
    from envirostyle_qgis import symbol_studio_ui
    sites = _sites_layer()
    p, st = _studio([sites], active=sites)
    st._go_section('symbols'); st.tabs.setCurrentWidget(st._symbol_widget); _wait(300)
    st._sync_symbol_tab()
    assert st.symbol_theme.isChecked() and st.symbol_theme_field.currentData() == 'stato_proc'
    assert not st.symbol_roads.isVisibleTo(st)
    clone = sites.clone()
    st._symbol_preview(clone)
    assert isinstance(clone.renderer(), QgsCategorizedSymbolRenderer)
    assert not isinstance(sites.renderer(), QgsCategorizedSymbolRenderer)
    monkeypatch.setattr(symbol_studio_ui.QMessageBox, 'question',
                        staticmethod(lambda *a, **k: symbol_studio_ui.QMessageBox.StandardButton.Yes))
    before = len(sites.styleManager().styles())
    st._symbol_apply()
    assert isinstance(sites.renderer(), QgsCategorizedSymbolRenderer)
    assert sites.renderer().classAttribute() == 'stato_proc'
    assert len(sites.styleManager().styles()) == before + 1
    st.symbol_gallery.itemClicked.emit(st.symbol_gallery.item(0))
    assert not st.symbol_theme.isChecked()
    p.unload()


def test_category_renderer_draws_a_local_llm_interpretation():
    from envirostyle_qgis.thematic_style_qgis import category_renderer, thematic_plan
    lyr = QgsVectorLayer('Polygon?crs=EPSG:32633&field=habitat:string', 'habitat_alpini', 'memory')
    feats = []
    for i, value in enumerate(['Torbiera', 'Ghiacciaio', 'Da verificare', 'Torbiera']):
        f = QgsFeature(lyr.fields())
        f.setGeometry(QgsGeometry.fromWkt(f'POLYGON(({i*10} 0,{i*10+8} 0,{i*10+8} 8,{i*10} 8,{i*10} 0))'))
        f.setAttributes([value]); feats.append(f)
    lyr.dataProvider().addFeatures(feats)
    plan = thematic_plan(lyr, 'habitat')
    assert plan['domain'] is None
    plan['llm'] = {'theme': 'Habitat', 'ordered': False, 'classes': {
        'Torbiera': {'family': 'water', 'rank': 0, 'uncertain': False},
        'Da verificare': {'family': 'neutral', 'rank': 0, 'uncertain': True}}}
    cats = {c.value(): c for c in category_renderer(plan).categories()}
    assert cats['Torbiera'].label() == 'Torbiera'            # the legend shows the data, not model text
    assert cats['Torbiera'].symbol().color().blue() > cats['Torbiera'].symbol().color().red()
    assert 'Ghiacciaio' in cats                               # skipped by the model: drawn neutral, not lost


def test_palette_editor_builds_roles_from_one_main_colour():
    from qgis.PyQt.QtGui import QColor
    from envirostyle_qgis.palette_editor import PaletteEditor
    from envirostyle_qgis.envirostyle.harmony_builder import harmony, map_roles
    dlg = PaletteEditor(None)
    dlg.harmony_main.setColor(QColor('#24B3A7'))
    expected = harmony('#24B3A7')
    assert dlg._harmony == expected and '#24B3A7' in dlg.harmony_chips['main'][1].text()
    dlg.harmony_apply.click()
    assert dlg.roles() == map_roles(expected)
    entry = dlg.entry()
    assert entry['harmony'] == expected and entry['map_roles'] == map_roles(expected)
    dlg.harmony_flip.setChecked(True)
    assert dlg._harmony['accent'] != expected['accent']
    dlg.deleteLater()


def test_home_has_a_quiet_donation_link(monkeypatch):
    from envirostyle_qgis import navigation
    opened = []
    monkeypatch.setattr(navigation, '_open_donation', lambda *a: opened.append(navigation.DONATE_URL))
    p, st = _studio([grid_layer()], home=True)
    assert st.footer_coffee.isVisibleTo(st) and 'paypal.me' in st.footer_coffee.toolTip()
    assert navigation.DONATE_URL.startswith('https://paypal.me/')
    assert st.footer_coffee.autoRaise() and not st.footer_coffee.icon().isNull()  # a small link, not a button
    st._go_section('colors')
    assert st.footer_coffee.isVisibleTo(st)                                       # on every page, below
    p.unload()


def test_unknown_theme_is_interpreted_from_its_values():
    from envirostyle_qgis.thematic_style_qgis import category_renderer, describe, thematic_plan
    lyr = QgsVectorLayer('Polygon?crs=EPSG:32633&field=nome:string&field=uso:string', 'uso_suolo_comunale',
                         'memory')
    uses = ['Seminativo', 'Oliveto', 'Bosco ceduo', 'Tessuto residenziale', 'Corso d acqua', 'Seminativo']
    feats = []
    for i, use in enumerate(uses * 2):
        f = QgsFeature(lyr.fields())
        f.setGeometry(QgsGeometry.fromWkt(f'POLYGON(({i*10} 0,{i*10+8} 0,{i*10+8} 8,{i*10} 8,{i*10} 0))'))
        f.setAttributes([f'Particella {i}', use]); feats.append(f)
    lyr.dataProvider().addFeatures(feats)
    plan = thematic_plan(lyr)                       # automatic: the names field is skipped
    assert plan['field'] == 'uso' and plan['domain'] is None and plan['sense']['coverage'] == 1.0
    assert 'Interpretato' in describe(plan) or 'Interpreted' in describe(plan)
    cats = {c.value(): c for c in category_renderer(plan).categories()}
    water = cats['Corso d acqua'].symbol().color()
    assert water.blue() > water.red() and cats['Corso d acqua'].label() == 'Corso d acqua'


def _lines(name, n=3):
    lyr = QgsVectorLayer('LineString?crs=EPSG:32633', name, 'memory')
    feats = []
    for i in range(n):
        f = QgsFeature(lyr.fields()); f.setGeometry(QgsGeometry.fromWkt(f'LINESTRING(0 {i*50}, 500 {i*50})'))
        feats.append(f)
    lyr.dataProvider().addFeatures(feats)
    return lyr


def test_railway_gets_its_own_quiet_symbol_in_the_makeover():
    from envirostyle_qgis.envirostyle.makeover import is_rail, makeover_presets
    from envirostyle_qgis.makeover_adapter import build_map_preview
    assert is_rail('rail') and is_rail('Ferrovie_RFI') and is_rail('u-bahn') and not is_rail('autobahn_a1')
    roads, rail = _lines('roads'), _lines('rail')
    preset = makeover_presets()[0]
    bundle = build_map_preview([roads, rail], preset, scale_rules=False)
    road_sym = bundle.styled[roads.id()][1].renderer().symbol()
    rail_sym = bundle.styled[rail.id()][1].renderer().symbol()
    assert road_sym.symbolLayerCount() == 1
    assert rail_sym.symbolLayerCount() == 2 and rail_sym.symbolLayer(1).useCustomDashPattern()
    assert rail_sym.symbolLayer(0).width() < road_sym.symbolLayer(0).width()
    assert rail_sym.symbolLayer(0).color().lightness() < road_sym.symbolLayer(0).color().lightness()


def test_doctor_reads_the_water_colour_not_the_pale_edge_of_the_gradient():
    from envirostyle_qgis.qgis_adapter import apply_style
    from envirostyle_qgis.studio import shown_color
    water = QgsVectorLayer('Polygon?crs=EPSG:32633', 'water', 'memory')
    f = QgsFeature(water.fields()); f.setGeometry(QgsGeometry.fromWkt('POLYGON((0 0,400 0,400 300,0 300,0 0))'))
    water.dataProvider().addFeatures([f])
    colours = {'water': '#367F98', 'green': '#B5CFB1', 'built': '#E2DDD2', 'accent': '#C98776',
               'background': '#F6F5EE', 'roads': '#C7C4BD'}
    apply_style(water, theme='muted_earth', mode='water_gradient', water_method='shapeburst',
                match_colors=colours, backup=False)
    symbol = water.renderer().symbol()
    assert symbol.color().name().upper() != '#367F98'          # the pale edge
    assert shown_color(symbol).upper() == '#367F98'


# ---------------- 1.0.7: safety and reliability ----------------
def _usi_rows():
    from qgis.core import NULL
    rows = [(_sq(c * 100, r * 100), [r * 3 + c + 1, 'bosco']) for r in range(3) for c in range(3)]
    rows[4] = (rows[4][0], [5, NULL])
    rows[0] = (rows[0][0], [1, NULL])
    return rows


def _memory_usi():
    lyr = QgsVectorLayer('Polygon?crs=EPSG:32633&field=id:integer&field=uso:string', 'usi_tmp', 'memory')
    feats = []
    for wkt, values in _usi_rows():
        f = QgsFeature(lyr.fields()); f.setGeometry(QgsGeometry.fromWkt(wkt)); f.setAttributes(values)
        feats.append(f)
    lyr.dataProvider().addFeatures(feats)
    QgsProject.instance().addMapLayer(lyr)
    return lyr


def _uso(lyr):
    return {f['id']: f['uso'] for f in lyr.getFeatures()}


def test_backups_and_copies_never_overwrite(tmp_path):
    from envirostyle_qgis.layer_doctor.engine import repair_qgis as rq
    (tmp_path / 'a.gpkg').write_text('x')
    assert rq.unique_path(tmp_path, 'a').name == 'a_2.gpkg'
    lyr = _gpkg_layer(tmp_path, 'usi', 'Polygon', ['id:integer', 'uso:string'], _usi_rows())
    with pytest.raises(rq.RepairError):
        rq.write_copy(lyr, tmp_path / 'a.gpkg')
    assert (tmp_path / 'a.gpkg').read_text() == 'x'          # untouched
    first = rq.apply_plan(lyr, rq.analyse_layer(lyr))
    rq.undo_repair(lyr, first)
    second = rq.apply_plan(lyr, rq.analyse_layer(lyr))         # same layer, same second
    assert first.backup_path != second.backup_path
    assert os.path.exists(first.backup_path) and os.path.exists(second.backup_path)
    one, two = rq.make_editable_copy(lyr, tmp_path), rq.make_editable_copy(lyr, tmp_path)
    assert one.source().split('|')[0] != two.source().split('|')[0]
    QgsProject.instance().removeMapLayer(lyr.id())


def test_temporary_layer_swapped_for_a_copy_comes_back_with_its_features(tmp_path):
    from envirostyle_qgis.layer_doctor.engine import repair_qgis as rq
    lyr = _memory_usi()
    original_id, before = lyr.id(), _uso(lyr)
    copy = rq.make_editable_copy(lyr, tmp_path)
    rq.apply_plan(copy, rq.analyse_layer(copy))
    swap = rq.replace_in_project(lyr, copy)
    copy_id = copy.id()
    assert QgsProject.instance().mapLayer(original_id) is None
    del lyr
    import gc; gc.collect()
    back = rq.restore_original(swap)
    assert back.id() == original_id and QgsProject.instance().mapLayer(original_id) is back
    assert back.featureCount() == 9 and _uso(back) == before   # not an empty memory layer
    assert QgsProject.instance().mapLayer(copy_id) is None
    QgsProject.instance().removeMapLayer(original_id)


def test_restore_refuses_while_the_copy_has_unsaved_edits(tmp_path):
    from envirostyle_qgis.layer_doctor.engine import repair_qgis as rq
    lyr = _memory_usi()
    copy = rq.make_editable_copy(lyr, tmp_path)
    swap = rq.replace_in_project(lyr, copy)
    copy.startEditing()
    fid = next(copy.getFeatures()).id()
    copy.changeAttributeValue(fid, copy.fields().indexFromName('uso'), 'prato')
    with pytest.raises(rq.RepairError):
        rq.restore_original(swap)
    assert QgsProject.instance().mapLayer(copy.id()) is copy   # nothing removed
    copy.rollBack()
    rq.restore_original(swap)
    QgsProject.instance().removeMapLayer(swap.original_id)


def test_undo_keeps_values_edited_after_the_repair(tmp_path):
    from envirostyle_qgis.layer_doctor.engine import repair_qgis as rq
    lyr = _gpkg_layer(tmp_path, 'usi', 'Polygon', ['id:integer', 'uso:string'], _usi_rows())
    record = rq.apply_plan(lyr, rq.analyse_layer(lyr))
    assert _uso(lyr)[1] == 'bosco' and _uso(lyr)[5] == 'bosco'
    fid = next(f.id() for f in lyr.getFeatures() if f['id'] == 5)
    lyr.startEditing()
    lyr.changeAttributeValue(fid, lyr.fields().indexFromName('uso'), 'prato')   # the user's own edit
    assert lyr.commitChanges()
    conflicts = rq.undo_repair(lyr, record)
    values = _uso(lyr)
    assert conflicts == 1
    assert values[5] == 'prato'                     # kept
    assert values[1] in (None, '') or str(values[1]) == 'NULL'   # repaired value undone
    QgsProject.instance().removeMapLayer(lyr.id())


def test_failed_save_is_reported_honestly(tmp_path):
    from envirostyle_qgis.layer_doctor.engine import repair_qgis as rq
    lyr = _gpkg_layer(tmp_path, 'usi', 'Polygon', ['id:integer', 'uso:string'], _usi_rows())
    before = _uso(lyr)
    lyr.commitChanges = lambda *a, **k: False                  # nothing reaches the file
    with pytest.raises(rq.RepairError) as nothing:
        rq.apply_plan(lyr, rq.analyse_layer(lyr))
    assert nothing.value.record is None and 'nothing was changed' in str(nothing.value)
    assert _uso(lyr) == before and not lyr.isEditable()
    del lyr.commitChanges
    real = lyr.commitChanges
    lyr.commitChanges = lambda *a, **k: (real(*a, **k), False)[1]   # written, but reported as failed
    with pytest.raises(rq.RepairError) as partial:
        rq.apply_plan(lyr, rq.analyse_layer(lyr))
    assert partial.value.record is not None and 'only in part' in str(partial.value)
    del lyr.commitChanges
    rq.undo_repair(lyr, partial.value.record)                 # the way back still works
    assert _uso(lyr) == before
    QgsProject.instance().removeMapLayer(lyr.id())


def test_language_switch_keeps_every_way_back(tmp_path):
    from envirostyle_qgis.i18n import language_preference, set_language_preference
    from envirostyle_qgis.layer_doctor.engine import repair_qgis as rq
    tmp = _memory_usi()
    p, st = _studio([tmp, grid_layer()])
    copy = rq.make_editable_copy(tmp, tmp_path)
    record = rq.apply_plan(copy, rq.analyse_layer(copy))
    st._quality_record, st._quality_swap = record, rq.replace_in_project(tmp, copy)
    st._zoom_backup, st._zoom_applied = {'x': (False, 0.0, 0.0)}, {'x': (True, 1.0, 0.0)}
    saved = language_preference()
    try:
        p.change_language('en' if saved != 'en' else 'it')
        _wait(300)
        new = p.studio
        assert new is not st
        assert new._quality_record is record and new._quality_swap.layer is not None
        assert new._zoom_backup == {'x': (False, 0.0, 0.0)} and new.zoom_restore_btn.isEnabled()
        back = rq.restore_original(new._quality_swap)
        assert back.featureCount() == 9
    finally:
        set_language_preference(saved)
        p.unload()


def test_undoing_a_temporary_area_layer_asks_first(monkeypatch):
    from envirostyle_qgis import studio_palette
    quart = QgsVectorLayer('Polygon?crs=EPSG:32633', 'Quartieri di Bari', 'memory')
    feats = []
    for i in range(16):
        r, c = divmod(i, 4); f = QgsFeature()
        f.setGeometry(QgsGeometry.fromWkt(f'POLYGON(({c} {r},{c+1} {r},{c+1} {r+1},{c} {r+1},{c} {r}))'))
        feats.append(f)
    quart.dataProvider().addFeatures(feats); quart.updateExtents()
    p, st = _studio([quart], active=quart)
    st.layer_choice.setCurrentIndex(st.layer_choice.findData(quart.id())); _wait(400)
    st.area_btn.setChecked(True); _wait(700)
    n = len(QgsProject.instance().mapLayers())
    st._apply_clicked()
    assert len(QgsProject.instance().mapLayers()) == n + 1
    asked = []
    no = studio_palette.QMessageBox.StandardButton.No
    monkeypatch.setattr(studio_palette.QMessageBox, 'question',
                        staticmethod(lambda *a, **k: asked.append(a[2]) or no))
    st._undo_clicked()
    assert asked and len(QgsProject.instance().mapLayers()) == n + 1   # kept: user said no
    assert st._last_area is not None
    monkeypatch.setattr(studio_palette.QMessageBox, 'question',
                        staticmethod(lambda *a, **k: studio_palette.QMessageBox.StandardButton.Yes))
    st._undo_clicked()
    assert len(QgsProject.instance().mapLayers()) == n
    p.unload()


def test_zoom_restore_leaves_scales_changed_later_by_hand():
    from envirostyle_qgis.scale_visibility_qgis import restore, set_max_scale, snapshot
    a, b = grid_layer(), grid_layer()
    QgsProject.instance().addMapLayers([a, b])
    saved = snapshot([a, b])
    set_max_scale(a, 25000); set_max_scale(b, 25000)
    applied = snapshot([a, b])
    b.setMinimumScale(5000.0)                       # the user changes b afterwards in QGIS
    kept = restore(QgsProject.instance(), saved, applied)
    assert kept == [b.name()]
    assert snapshot([a])[a.id()] == saved[a.id()]
    assert b.minimumScale() == 5000.0
    QgsProject.instance().removeMapLayers([a.id(), b.id()])


def test_style_undo_keeps_later_edits_in_the_previous_style():
    from qgis.PyQt.QtGui import QColor
    from envirostyle_qgis.qgis_adapter import apply_style
    lyr = QgsVectorLayer('Polygon?crs=EPSG:32633', 'aree', 'memory')
    f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt(_sq(0, 0))); lyr.dataProvider().addFeatures([f])
    lyr.renderer().symbol().setColor(QColor('#112233'))
    manager = lyr.styleManager()
    first = manager.currentStyle()
    result = apply_style(lyr, theme='muted_earth', mode='site')
    lyr.renderer().symbol().setColor(QColor('#abcdef'))          # edited after EnviroStyle
    assert manager.setCurrentStyle(result['backup'])
    assert lyr.renderer().symbol().color().name() == '#112233'
    assert manager.setCurrentStyle(first)
    assert lyr.renderer().symbol().color().name() == '#abcdef'   # nothing thrown away


# ---------------- 1.0.9: Smart Map Makeover ----------------
def _named_layer(uri, name, wkt):
    lyr = QgsVectorLayer(uri, name, 'memory')
    f = QgsFeature(lyr.fields()); f.setGeometry(QgsGeometry.fromWkt(wkt))
    lyr.dataProvider().addFeatures([f]); lyr.updateExtents()
    return lyr


def test_smart_makeover_goal_drives_proposals_and_explains_them():
    roads = _named_layer('LineString?crs=EPSG:32633', 'strade traffico', 'LINESTRING(0 0, 300 300)')
    stops = _named_layer('Point?crs=EPSG:32633', 'fermate bus', 'POINT(150 150)')
    water = _named_layer('Polygon?crs=EPSG:32633', 'fiume', 'POLYGON((0 200,300 200,300 260,0 260,0 200))')
    p, st = _studio([roads, stops, water])
    st._open_makeover()
    dlg = st._makeover_dialog
    _wait(900)
    # the project's layers point to mobility; the dialog preselects it
    assert dlg._goal == 'mobility' and dlg.goal_buttons['mobility'].isChecked()
    assert [r.text() for r in dlg._radios][:1] == ['Reti e mobilità']
    assert dlg.why_card.isVisible(), dlg.status.text()
    from envirostyle_qgis.i18n import tr   # CI runs in English
    assert tr('Mobilità') in dlg.why_summary.text()
    assert tr('Non cambia: classi, soglie, rampe quantitative e colori normativi.') in dlg.why_details.text()
    first = [r.text() for r in dlg._radios]
    dlg.goal_buttons['environment'].click()
    _wait(900)
    assert dlg._goal == 'environment'
    assert [r.text() for r in dlg._radios] != first
    names = [r.text() for r in dlg._radios]
    assert dlg.more_btn.isEnabled()
    dlg.more_btn.click(); _wait(700)
    assert [r.text() for r in dlg._radios] != names
    # choosing a goal never touches the map
    before = roads.renderer().symbol().color().name()
    dlg.goal_buttons['generic'].click(); _wait(700)
    assert [r.text() for r in dlg._radios] == ['Adriatic Natural', 'Nordic Quiet', 'Earth Editorial']
    assert roads.renderer().symbol().color().name() == before
    dlg.close()
    p.unload()


def test_map_critic_corrects_and_undoes_in_the_list_of_problems():
    """The critic judges the map as it is, beside it: a correction changes the project, one undo takes it back."""
    from qgis.core import QgsFillSymbol, QgsLineSymbol, QgsSingleSymbolRenderer
    roads = _named_layer('LineString?crs=EPSG:32633', 'strade', 'LINESTRING(0 0, 300 300)')
    roads.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({'line_color': '#E8E4DA', 'line_width': '1.2'})))
    zone = _named_layer('Polygon?crs=EPSG:32633', 'zona', 'POLYGON((0 0,300 0,300 300,0 300,0 0))')
    zone.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'color': '#F3EFE4', 'outline_style': 'no'})))
    p, st = _studio([roads, zone])
    st._use_tool('critic'); _wait(2500)
    assert st.tool_buttons['critic'].isChecked()
    faint = [r for r in st.doctor_list.problems() if r['layer_id'] == roads.id()]
    assert faint and st.apply_btn.isEnabled()
    st._verify_fix(faint[0]); _wait(2500)
    assert roads.renderer().symbol().color().name() != '#e8e4da'
    assert not [r for r in st.doctor_list.problems() if r['text'] == faint[0]['text']]      # checked again, same check
    st._undo_clicked(); _wait(300)
    assert roads.renderer().symbol().color().name() == '#e8e4da'
    st.close(); p.unload()


def test_neighbours_are_told_apart_with_the_chosen_palette_in_one_click(monkeypatch):
    from qgis.PyQt.QtGui import QColor
    from qgis.PyQt.QtWidgets import QMessageBox
    from envirostyle_qgis.adjacency_qgis import audit_layer, renderer_colors
    zone = grid_layer()
    renderer = zone.renderer().clone()
    for i, cat in enumerate(renderer.categories()):
        symbol = cat.symbol().clone(); symbol.setColor(QColor('#EFECE4' if i % 2 else '#F0EDE5')); renderer.updateCategorySymbol(i, symbol)
    zone.setRenderer(renderer)
    before = renderer_colors(zone)
    monkeypatch.setattr(QMessageBox, 'question', staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    p, st = _studio([zone])
    st._use_tool('borders'); _wait(300)
    rows = st.doctor_list.problems()
    assert len(rows) == 1 and rows[0]['chips'] and not st.doctor_list.fixable()    # one colour everywhere may be wanted: never automatic
    st.doctor_list.buttons[0].click(); _wait(300)
    assert st.current_section() == 'verify' and not st.doctor_list.problems()      # solved here, not sent back to the palettes
    assert not audit_layer(zone)['summary']['critical'] and [str(c.value()) for c in zone.renderer().categories()] == list(before)
    st._undo_clicked()
    assert renderer_colors(zone) == before
    st.close(); p.unload()


def test_apply_report_keeps_quantitative_layer_protected_and_never_overclaims(tmp_path):
    from qgis.core import QgsGraduatedSymbolRenderer, QgsRendererRange, QgsFillSymbol
    roads = _named_layer('LineString?crs=EPSG:32633', 'strade traffico', 'LINESTRING(0 0, 300 300)')
    water = _named_layer('Polygon?crs=EPSG:32633', 'fiume', 'POLYGON((0 200,300 200,300 260,0 260,0 200))')
    risk = QgsVectorLayer('Polygon?crs=EPSG:32633&field=rischio:double', 'rischio sanitario', 'memory')
    f = QgsFeature(risk.fields()); f.setGeometry(QgsGeometry.fromWkt('POLYGON((0 0,150 0,150 150,0 150,0 0))')); f.setAttributes([3.0])
    risk.dataProvider().addFeatures([f]); risk.updateExtents()
    ranges = [QgsRendererRange(0, 5, QgsFillSymbol.createSimple({'color': '#ffeda0'}), 'basso'),
              QgsRendererRange(5, 10, QgsFillSymbol.createSimple({'color': '#bd0026'}), 'alto')]
    risk.setRenderer(QgsGraduatedSymbolRenderer('rischio', ranges))
    before = [r.symbol().color().name() for r in risk.renderer().ranges()]
    p, st = _studio([roads, water, risk])
    st._improve(); _wait(1500)
    st._apply_clicked(); _wait(500)
    report = st._home_workflow.last_report
    assert report is not None
    assert 'rischio sanitario' not in [r['name'] for r in report['layers']['changed']]
    assert [r.symbol().color().name() for r in risk.renderer().ranges()] == before     # values keep their colours
    # nothing is declared resolved unless the same view was checked before and after
    if not report['critic']['verified']:
        assert report['critic']['resolved'] == []
    from envirostyle_qgis.publication_kit_qgis import export_kit
    from envirostyle_qgis.envirostyle.change_report import report_html
    manifest = export_kit(tmp_path, None, [roads], title='Prova', change_report=report, change_report_html=report_html(report))
    assert 'before_after.json' in manifest['files'] and 'before_after.html' in manifest['files']
    st._undo_clicked()
    assert st._home_workflow.last_report is None       # the account of an Apply that no longer holds
    p.unload()


def test_readiness_check_and_publication_kit(tmp_path):
    import json
    from envirostyle_qgis.publication_kit_qgis import export_kit
    zone = grid_layer()
    p, st = _studio([zone])
    report = st._readiness_check()
    assert report['status'] in ('ready', 'review', 'blocking') and st.doctor_verdict.text()
    manifest = export_kit(tmp_path, st._legend_build(), [zone], title='Prova', readiness=report, version='1.0.9')
    folder = tmp_path / 'EnviroStyle_Prova'
    assert manifest['folder'] == str(folder) and not manifest['errors'], manifest['errors']
    for name in ('map.pdf', 'map.png', 'styles/zone.qml', 'styles/zone.sld', 'readiness.json', 'manifest.json'):
        assert (folder / name).is_file(), name
    assert (folder / 'web').is_dir()
    assert json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))['readiness'] == report['status']
    p.unload()


def test_fibonacci_dialog_adds_a_colour_ramp():
    from qgis.core import QgsStyle
    from envirostyle_qgis.fibonacci_ui import FibonacciDialog
    dlg = FibonacciDialog()
    dlg.count.setCurrentIndex(0)
    name = dlg.add_ramp()
    ramp = QgsStyle.defaultStyle().colorRamp(name)
    assert ramp is not None and len(ramp.colors()) == 5
    QgsStyle.defaultStyle().removeColorRamp(name)


def test_a_chosen_grey_water_stays_exactly_grey_on_the_map():
    from envirostyle_qgis.envirostyle import get_design_palette
    from envirostyle_qgis.envirostyle.makeover import design_entry_preset
    from envirostyle_qgis.makeover_adapter import build_map_preview
    lakes = QgsVectorLayer('Polygon?crs=EPSG:32633', 'laghi', 'memory')
    f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt('POLYGON((0 0,100 0,100 100,0 100,0 0))')); lakes.dataProvider().addFeatures([f]); lakes.updateExtents()
    bundle = build_map_preview([lakes], design_entry_preset(get_design_palette('es_grigio_bugiardo')))
    assert not bundle.preset.get('natural_adjusted')                # not turned blue
    from qgis.PyQt.QtCore import QSize
    from qgis.core import QgsMapRendererParallelJob, QgsMapSettings
    s = QgsMapSettings(); s.setLayers([bundle.styled[lakes.id()][1]]); s.setExtent(lakes.extent().buffered(-10)); s.setOutputSize(QSize(80, 80))
    job = QgsMapRendererParallelJob(s); job.start(); job.waitForFinished(); image = job.renderedImage()
    seen = [image.pixelColor(x, y) for x in range(0, 80, 9) for y in range(0, 80, 9)]
    assert all(c.red() == c.green() == c.blue() for c in seen)      # neither the paper texture nor the gradient tints it


def test_green_stays_green_and_a_flattened_layer_returns_with_undo():
    from envirostyle_qgis.makeover_adapter import build_map_preview, MapMakeoverTransaction
    from envirostyle_qgis.envirostyle.matching import to_oklch
    from qgis.gui import QgsMapCanvas
    purple = {'name': 'Glicine', 'theme': 'quiet_context', 'water_scheme': 'adriatic',
              'colors': {'water': '#8FB8D8', 'green': '#9B7FC9', 'built': '#E4DCEA', 'accent': '#C46B8A',
                         'roads': '#5A4A6A', 'background': '#F4F0F8'}}
    # a layer whose NAME says nothing, but whose table says "parks"
    anon = QgsVectorLayer('Polygon?crs=EPSG:32633&field=landuse:string', 'tavola_12', 'memory')
    for i, value in enumerate(('grass', 'forest', 'park', 'meadow')):
        f = QgsFeature(anon.fields()); f['landuse'] = value
        f.setGeometry(QgsGeometry.fromWkt(f'POLYGON(({i*30} 0,{i*30+20} 0,{i*30+20} 20,{i*30} 20,{i*30} 0))'))
        anon.dataProvider().addFeatures([f])
    bundle = build_map_preview([anon], purple)
    colour = bundle.styled[anon.id()][1].renderer().symbol().color().name()
    assert 100 <= to_oklch(colour)[2] <= 180                       # green, not purple
    assert bundle.preset.get('natural_adjusted') == ['green']
    original = build_map_preview([anon], purple, natural_colors=False)
    assert to_oklch(original.styled[anon.id()][1].renderer().symbol().color().name())[2] > 280
    # a categorised qualitative layer of parks: one colour only when asked, classes back with Undo
    cats = QgsVectorLayer('Polygon?crs=EPSG:32633&field=tipo:string', 'parchi', 'memory')
    for i, value in enumerate(('parco', 'giardino', 'bosco', 'prato')):
        f = QgsFeature(cats.fields()); f['tipo'] = value
        f.setGeometry(QgsGeometry.fromWkt(f'POLYGON(({i*30} 0,{i*30+20} 0,{i*30+20} 20,{i*30} 20,{i*30} 0))'))
        cats.dataProvider().addFeatures([f])
    cats.setRenderer(QgsCategorizedSymbolRenderer('tipo', [
        QgsRendererCategory(v, QgsFillSymbol.createSimple({'color': c}), v)
        for v, c in (('parco', '#ff0000'), ('giardino', '#00ff00'), ('bosco', '#0000ff'), ('prato', '#ffff00'))]))
    QgsProject.instance().addMapLayers([cats])
    plain = build_map_preview([cats], purple)
    assert not plain.flattened
    flat = build_map_preview([cats], purple, flatten_roles={'green'})
    assert flat.flattened == {cats.id()}
    if True:
        clone = flat.styled[cats.id()][1]
        assert clone.renderer().type() == 'singleSymbol'
        transaction = MapMakeoverTransaction(QgsMapCanvas())
        transaction.commit(flat)
        assert cats.renderer().type() == 'singleSymbol'
        assert transaction.undo()
        assert cats.renderer().type() == 'categorizedSymbol' and len(cats.renderer().categories()) == 4


def test_whole_map_choice_stays_across_tools_and_layers_come_from_the_drop_down():
    from envirostyle_qgis.studio_palette import MAP_SCOPE
    QgsProject.instance().clear()          # layers left by earlier tests would change the drop-down and slow the overview
    zone = grid_layer()
    water = QgsVectorLayer('Polygon?crs=EPSG:32633', 'fiumi', 'memory')
    f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt('POLYGON((0 0,300 120,300 150,0 30,0 0))'))
    water.dataProvider().addFeatures([f])
    p, st = _studio([water, zone])
    assert st.layer_choice.itemData(0) == MAP_SCOPE and st.layer_choice.count() == 3   # whole map + two layers
    st.layer_choice.setCurrentIndex(0)                       # "Tutta la mappa", picked from the drop-down
    assert st._scope == 'map'
    for section in ('quality', 'publish', 'share', 'symbols', 'colors'):
        st._go_section(section); _wait(200)
        assert st._scope == 'map' and st.layer_choice.currentData() == MAP_SCOPE, section   # never reset to a layer
    st._go_section('quality'); st._quality_analyse()
    assert 'mappa' in st.quality_summary.text().lower() or 'map' in st.quality_summary.text().lower()
    st.layer_choice.setCurrentIndex(st.layer_choice.findData(zone.id()))   # one layer, from the same drop-down
    assert st._scope == 'layer' and st.selected_layer() is zone
    p.unload()


def test_archimap_atlas_pages_time_cube_and_legend_alone(tmp_path, monkeypatch):
    import json
    from qgis.PyQt.QtCore import Qt
    from envirostyle_qgis import legend_ui
    zone = grid_layer()
    trees = QgsVectorLayer('Point?crs=EPSG:32633&field=anno:integer', 'alberi', 'memory')
    feats = []
    for i in range(12):
        f = QgsFeature(trees.fields()); f.setAttributes([2018 + i % 4])
        f.setGeometry(QgsGeometry.fromWkt(f'POINT({20 * i + 10} {15 * i + 10})')); feats.append(f)
    trees.dataProvider().addFeatures(feats); trees.updateExtents()
    before = trees.renderer().symbol().color().name(), trees.opacity()
    p, st = _studio([trees, zone])
    st._go_section('publish'); _wait(1200)
    kinds = [page['kind'] for page in st._atlas_pages if page['on']]
    assert st._is_atlas() and kinds[:2] == ['cover', 'map'] and 'time' in kinds and kinds[-1] == 'numbers'
    st._atlas_select_kind('time')
    assert st._atlas.titles == [legend_ui.tr('Cubo spazio-tempo')] and st._atlas.pages == 1       # one plate at a time
    assert not st.legend_view.pixmap().isNull() and st.atlas_page_time.currentText().endswith('· anno')
    row = next(i for i in range(st.page_list.count()) if st.page_list.item(i).text() == legend_ui.tr('Cubo spazio-tempo'))
    st.page_list.item(row).setCheckState(Qt.CheckState.Unchecked)                                # left out of the atlas
    st._atlas_select_kind('theme')
    st.atlas_page_title.setText('Il mio titolo'); st.atlas_page_title.textEdited.emit('Il mio titolo')
    st._atlas_move(-1); st._atlas_setting('format', 'a4')
    st._atlas_add('zoom', extent=[0, 0, 50, 50]); _wait(900)
    page = st._atlas_page()
    assert page['kind'] == 'zoom' and st.page_list.currentItem().text() == legend_ui.tr('{name}, da vicino').format(name=legend_ui.tr('Tutti i temi'))
    whole = st._legend_build()
    titles = whole.es_atlas.titles
    assert whole.pageCollection().pageCount() == len(titles) and round(whole.pageCollection().page(0).pageSize().width()) == 297
    assert titles.index('Il mio titolo') == 1 and legend_ui.tr('Cubo spazio-tempo') not in titles
    saved = json.loads(QgsProject.instance().readEntry('EnviroStyle', 'atlas', '')[0])
    st._atlas_pages = []; st._atlas_ready([trees, zone])                                          # opened again: the same atlas
    assert st._atlas_pages == saved['pages'] and st._atlas_set['format'] == 'a4'
    st._render_legend_preview()
    monkeypatch.setattr(legend_ui.QFileDialog, 'getSaveFileName',
                        staticmethod(lambda *a, **k: (str(tmp_path / 'atlas.pdf'), 'PDF (*.pdf)')))
    st._legend_save()
    assert (tmp_path / 'atlas.pdf').stat().st_size > 5000
    assert (trees.renderer().symbol().color().name(), trees.opacity()) == before      # layers untouched
    st.legend_position.setCurrentIndex(st.legend_position.findData('legend')); _wait(700)
    assert st._atlas is None and st._legend_layout.pageCollection().pageCount() == 1
    dialog = st._open_style_rules()
    dialog.from_map(); dialog.check_map()
    assert dialog.table.rowCount() >= 2
    assert not [f for f in dialog.report['projects'][0]['findings'] if f['code'] == 'color']
    dialog.close(); st.close(); p.unload()


def test_verify_corrects_the_map_rechecks_and_undoes(monkeypatch):
    """A problem is solved where it is read: contrast by itself, a mandatory colour from the rules."""
    from qgis.core import QgsLineSymbol, QgsSingleSymbolRenderer
    from envirostyle_qgis import style_rules_ui as rules_ui
    from envirostyle_qgis.envirostyle.matching import contrast_ratio
    from envirostyle_qgis.envirostyle.style_rules import SCHEMA, clean_rules

    def line(name, color):
        lyr = QgsVectorLayer('LineString?crs=EPSG:32633', name, 'memory')
        f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt('LINESTRING(0 0, 300 120)'))
        lyr.dataProvider().addFeatures([f]); lyr.updateExtents()
        lyr.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({'line_color': color, 'line_width': '1.3'})))
        return lyr
    roads, river = line('strade', '#f1efe8'), line('fiume', '#2b7fb8')
    rules = clean_rules({'schema': SCHEMA, 'name': 'Comune', 'colors': [{'meaning': 'fiume', 'names': [], 'color': '#1F5F8B'}],
                         'min_contrast': {'lines': 3, 'labels': 0}, 'proportions': None})
    monkeypatch.setattr(rules_ui, 'last_rules', lambda: rules)
    p, st = _studio([roads, river])
    st._go_section('verify'); _wait(400)                        # checked on arrival, no button to find
    assert len(st.doctor_list.fixable()) == 2 and st.apply_btn.isEnabled()
    st.doctor_list.buttons[0].click()                           # one row
    assert len(st.doctor_list.fixable()) == 1
    st._apply_clicked()                                         # the rest
    colour = {lyr.name(): lyr.renderer().symbol().color().name() for lyr in (roads, river)}
    assert colour['fiume'] == '#1f5f8b' and contrast_ratio(colour['strade'], '#FFFFFF') >= 3
    assert roads.renderer().symbol().width() == 1.3 and not st.doctor_list.problems()
    assert len(roads.styleManager().styles()) == 2              # the style it had stays in the layer
    st._undo_clicked(); st._undo_clicked()
    assert roads.renderer().symbol().color().name() == '#f1efe8' and river.renderer().symbol().color().name() == '#2b7fb8'
    p.unload()


def test_a_page_is_as_tall_as_itself():
    """At a laptop size no section scrolls because of another, taller one."""
    p, st = _studio([grid_layer()])
    st.resize(1250, 800)
    for key in ('colors', 'symbols', 'quality', 'publish', 'verify', 'share'):
        st._go_section(key); _wait(250)
        assert not st.controls_scroll.isVisible() or st.controls_scroll.verticalScrollBar().maximum() == 0, key
        assert sum(b.isVisible() for k, b in st.section_buttons.items() if k != 'home') == 2      # only this step's tools
        assert st.tool_bar.height() < (50 if sys.platform == 'win32' else 80), key      # one line; two with the wide fonts of Linux
        main = [b for b in (st.smart_cta, st.apply_btn, st.legend_save_btn) if b.isVisible()]
        assert len(main) <= 1, key                     # one main button
    p.unload()


def test_a_symbol_given_to_a_renderer_is_always_a_new_one():
    """Returning the renderer's own symbol makes it owned twice: QGIS crashes at the next drawing."""
    from qgis.core import QgsLineSymbol
    from envirostyle_qgis.cartography_qgis import _thin_outline
    from envirostyle_qgis.makeover_adapter import _outline_symbol
    line = QgsLineSymbol.createSimple({})
    assert _outline_symbol(line, '#000000') is not line and _thin_outline(line, '#FFFFFF', True) is not line


def test_ask_answers_a_question_or_makes_a_proposal_to_accept():
    """A question opens its page; a request is tried on the map and written only when accepted."""
    river, roads = QgsVectorLayer('Polygon?crs=EPSG:32633', 'fiume', 'memory'), QgsVectorLayer('LineString?crs=EPSG:32633', 'strade', 'memory')
    for lyr, wkt in ((river, 'POLYGON((0 0,300 120,300 150,0 30,0 0))'), (roads, 'LINESTRING(0 100, 300 20)')):
        f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt(wkt)); lyr.dataProvider().addFeatures([f]); lyr.updateExtents()
    p, st = _studio([roads, river], home=True)

    def ask(text):
        st.ask_input.setText(text); st._ask(); _wait(500)
    paper = st.iface.mapCanvas().canvasColor().name()
    before, other = (lyr.renderer().symbol().color().name() for lyr in (river, roads))
    ask('come esporto la legenda?')
    assert st._guide_topic == 'legend' and st._proposal is None and st.current_section() == 'home'
    ask('fiume #2B7FB8')
    assert st._proposal is not None and river.renderer().symbol().color().name() == before      # only on the preview
    st.refuse_btn.click()
    assert not st._layer_overrides and st.current_section() == 'home'
    ask('fiume #2B7FB8')
    st.accept_btn.click(); _wait(400)
    from envirostyle_qgis.layer_card import layer_colours
    assert layer_colours(river) == ['#2b7fb8'] and st._proposal is None
    assert roads.renderer().symbol().color().name() == other                                    # only what was asked
    assert st.iface.mapCanvas().canvasColor().name() == paper
    assert st.next_btn.objectName() == 'PrimaryButton' and not st.apply_btn.isVisible()         # nothing left to apply
    ask('torna come prima')
    assert river.renderer().symbol().color().name() == before
    ask('colori più caldi')
    assert st._proposal is not None and st._candidates[0]['id'].startswith('asked_')
    st.section_buttons['verify'].isVisible() or st.step_buttons['check'].click()                # leaving is a no
    assert st._proposal is None and not st._asked
    p.unload()


def test_every_guide_topic_can_be_shown_on_the_real_controls():
    from envirostyle_qgis.guide_topics import TOPICS
    p, st = _studio([grid_layer()], home=True)
    for topic, (_icon, _title, _line, _go, steps) in TOPICS.items():
        st._guide_page(topic)
        st._guide_walk(topic); _wait(20)
        for _step in steps:
            target = st._tour.steps[st._tour.index][0]()
            assert target.isVisibleTo(st), (topic, st._tour.index)
            st._tour.advance()
        assert st._tour is None
    p.unload()


def test_a_layer_is_chosen_on_the_map_and_keeps_its_own_colour():
    from qgis.PyQt.QtCore import QPoint
    zone = QgsVectorLayer('Polygon?crs=EPSG:32633', 'quartieri', 'memory')
    f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt('POLYGON((0 0,300 0,300 300,0 300,0 0))'))
    zone.dataProvider().addFeatures([f]); zone.updateExtents()
    p, st = _studio([zone], home=True)
    st._go_section('colors'); _wait(500)
    middle = QPoint(st.preview.width() // 2, st.preview.height() // 2)
    st._map_clicked(st.preview, middle); _wait(50)
    assert st.layer_card.layer_id == zone.id() and st.layer_card.editor.isVisible()
    st.layer_card.chips['water'].click(); _wait(500)
    from envirostyle_qgis.layer_card import layer_colours
    water = st._effective(st._candidate())['map_roles']['water'].lower()
    assert layer_colours(st._bundle.styled[zone.id()][1]) == [water]
    st.layer_card.keep.click(); _wait(500)
    assert zone.id() not in st._bundle.styled
    p.unload()


def test_a_clicked_layer_is_zoomed_on_until_the_whole_map_is_asked_for():
    river = QgsVectorLayer('Polygon?crs=EPSG:32633', 'fiume', 'memory')
    f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt('POLYGON((700 700,760 700,760 760,700 760,700 700))'))
    river.dataProvider().addFeatures([f]); river.updateExtents()
    ground = QgsVectorLayer('Polygon?crs=EPSG:32633', 'comune', 'memory')
    f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt('POLYGON((0 0,1000 0,1000 1000,0 1000,0 0))'))
    ground.dataProvider().addFeatures([f]); ground.updateExtents()
    p, st = _studio([river, ground], home=True)
    p.iface.mapCanvas().setExtent(ground.extent())
    st._go_section('colors'); _wait(500)
    whole = st.preview.extent().width()
    st.layer_card.rows[river.id()].click(); _wait(100)
    near = st.preview.extent()
    assert near.width() < whole / 3 and near.contains(river.extent()) and st.whole_btn.isVisible()
    st.layer_card.chips['accent'].click(); st.pal_list.setCurrentRow(3); _wait(500)
    assert abs(st.preview.extent().width() - near.width()) < 1       # it stays there while the colours change
    st.layer_card.rows[ground.id()].click(); _wait(100)
    assert st.preview.extent().width() < whole                       # as large as the map: a detail of it
    st.whole_btn.click(); _wait(100)
    assert abs(st.preview.extent().width() - whole) < 1 and not st.whole_btn.isVisible()
    p.unload()


def test_sheet_has_a_coordinate_grid_and_a_legend_divided_by_subject():
    from envirostyle_qgis.archimap_qgis import build_atlas
    from envirostyle_qgis.legend_sheet_qgis import build_sheet
    from qgis.core import QgsLayoutItemLegend, QgsLayoutItemMap
    project = QgsProject.instance()
    layers = []
    for name in ('fiumi', 'fauna', 'edifici', 'pozzi'):
        lyr = QgsVectorLayer('Polygon?crs=EPSG:32633', name, 'memory')
        f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt('POLYGON((500000 4500000,501000 4500000,501000 4500800,500000 4500000))'))
        lyr.dataProvider().addFeatures([f]); lyr.updateExtents(); layers.append(lyr)
    project.addMapLayers(layers)
    group = project.layerTreeRoot().addGroup('Progetto')         # a group of the user wins over the name
    node = project.layerTreeRoot().findLayer(layers[2].id())
    group.addChildNode(node.clone()); node.parent().removeChildNode(node)

    def parts(layout):
        items = layout.items()
        maps = [i for i in items if isinstance(i, QgsLayoutItemMap) and i.grids().size()]
        legend = next(i for i in items if isinstance(i, QgsLayoutItemLegend))
        return maps, [g.name() for g in legend.model().rootGroup().children()]
    args = (project, layers, layers, layers[0].extent(), layers[0].crs())
    for kind, step in (('map', 200), ('degrees', None)):
        sheet = build_sheet(*args, {'grid': kind, 'areas': True})        # its items live as long as it does
        maps, titles = parts(sheet)
        assert len(titles) == 3 and 'Progetto' in titles         # hydrology takes fiumi and pozzi
        grid = maps[0].grids().grid(0)
        assert grid.intervalX() == step if step else 0 < grid.intervalX() < .01
    sheet = build_sheet(*args)
    assert not parts(sheet)[0]
    atlas = build_atlas(project, layers, *args[3:], options={'grid': 'map', 'areas': True})
    assert len(parts(atlas.layout)[0]) >= 3                      # the whole map and the pages of the themes


def test_bare_codes_never_decide_the_colours_of_a_layer():
    """The parks of Vienna carry a column of codes (1, 10, 100): they were painted pink with every palette."""
    from envirostyle_qgis.thematic_style_qgis import thematic_plan
    parks = QgsVectorLayer('Polygon?crs=EPSG:32633&field=O:integer&field=T:string', 'Vienna public green spaces', 'memory')
    features = []
    for i in range(30):
        f = QgsFeature(parks.fields()); f.setAttributes([(1, 10, 100)[i % 3], ('1', '2', '3')[i % 3]])
        f.setGeometry(QgsGeometry.fromWkt(f'POLYGON(({i} 0,{i + 1} 0,{i + 1} 1,{i} 0))')); features.append(f)
    parks.dataProvider().addFeatures(features)
    assert thematic_plan(parks) is None


def test_one_tool_for_map_and_legend_with_its_options_in_sight():
    from envirostyle_qgis.navigation import TOOLS
    p, st = _studio([grid_layer()])
    assert 'legend_only' not in {t[0] for t in TOOLS}
    st._use_tool('legend')
    assert st.legend_position.currentData() == 'right' and st.legend_with_map.isChecked() and not st._drawer_open
    for control in (st.legend_title, st.legend_layers, st.legend_columns, st.legend_scale, st.legend_source, st.legend_areas):
        assert control.isVisibleTo(st)
    st.legend_place.setCurrentIndex(1); st.legend_place.activated.emit(1)
    assert st.legend_position.currentData() == 'below'
    st.legend_alone.click()
    assert st.legend_position.currentData() == 'legend' and st.tool_buttons['legend'].isChecked()
    assert not st.legend_scale.isVisibleTo(st) and st.legend_columns.isVisibleTo(st)
    st._use_tool('atlas'); st._use_tool('legend')
    assert st.legend_alone.isChecked()                    # the last choice is remembered
    st.legend_with_map.click()
    assert st.legend_position.currentData() == 'below'
    st._use_tool('zoom')
    assert st.zoom_table.isVisibleTo(st) and not st.strip.isVisibleTo(st)
    p.unload()


def test_feedback_opens_a_ready_mail_and_sends_nothing_by_itself(monkeypatch):
    from urllib.parse import unquote
    from envirostyle_qgis import feedback_ui as f
    layer = grid_layer(); layer.setName('Dato riservato')
    p, st = _studio([layer])
    assert st.footer_feedback.isVisibleTo(st)
    urls = []
    monkeypatch.setattr(f.QDesktopServices, 'openUrl', staticmethod(lambda url: urls.append(url.toString(f.QUrl.ComponentFormattingOption.FullyEncoded)) or True))
    dlg = f.FeedbackDialog(st)
    assert not dlg.send_btn.isEnabled() and dlg.coffee.toolTip()
    voted = []                                           # on the Home a star opens the window with that vote
    monkeypatch.setattr(f.FeedbackDialog, 'exec', lambda self: voted.append(self.stars))
    st._go_section('home')
    assert st.feedback_card.isVisibleTo(st)
    st.feedback_card.stars.buttons[4].click()
    assert voted == [5]
    dlg._vote(4); dlg.text.setPlainText('Più luce & colore?\nGrazie'); dlg.send_btn.click()
    assert len(urls) == 1 and urls[0].startswith('mailto:' + f.about()[0])
    text = unquote(urls[0])
    assert '★★★★☆' in text and 'Più luce & colore?\r\nGrazie' in text and 'QGIS' in text and 'riservato' not in text
    assert 'Chi sei?' not in text                        # not answered: not in the message
    dlg.who.setCurrentIndex(1)
    assert 'Chi sei? Ente pubblico' in dlg.message()[1] and 'Per cosa' not in dlg.message()[1]
    dlg.who.setCurrentIndex(0); dlg.system.setChecked(False); dlg.text.setPlainText('è' * 900); dlg._send()          # too long for a link: clipboard
    assert len(urls[1]) < f.MAX_URL and f.QApplication.clipboard().text() == 'è' * 900 and 'QGIS' not in unquote(urls[1])
    dlg.deleteLater(); p.unload()


def test_after_a_save_one_line_asks_for_a_vote_until_it_is_answered(tmp_path, monkeypatch):
    from envirostyle_qgis import feedback_ui as f, legend_ui
    f.QSettings('EnviroStyle', 'Studio').remove(f.ANSWERED)
    p, st = _studio([grid_layer()])
    st._use_tool('legend'); st._render_legend_preview()
    monkeypatch.setattr(legend_ui.QFileDialog, 'getSaveFileName', staticmethod(lambda *a, **k: (str(tmp_path / 'x.png'), 'PNG (*.png)')))
    assert not st.thanks_row.isVisibleTo(st)
    st._legend_save()
    assert (tmp_path / 'x.png').is_file() and st.thanks_row.isVisibleTo(st) and not st.footer_feedback.isVisibleTo(st)
    st._go_section('colors')                                        # elsewhere it is gone, and the footer is back
    assert not st.thanks_row.isVisibleTo(st) and st.footer_feedback.isVisibleTo(st) and st.footer_coffee.isVisibleTo(st)
    st._use_tool('legend'); st._render_legend_preview(); st._legend_save()
    assert st.thanks_row.isVisibleTo(st)
    monkeypatch.setattr(f.FeedbackDialog, 'exec', lambda self: 0)   # opened and closed without sending: still there
    st.thanks_row.stars.buttons[3].click()
    assert st.thanks_row.isVisibleTo(st)
    st.thanks_row.close_btn.click(); st._legend_save()
    assert not st.thanks_row.isVisibleTo(st) and f.answered()
    st.resize(760, 720); _wait(1200)                                # the sheet is drawn again for the new room
    assert st.legend_view.pixmap().width() <= st.legend_view.width()
    p.unload()


def test_the_legend_leaves_out_backgrounds_and_opens_columns_when_long():
    from qgis.core import QgsLayoutItemLegend
    from envirostyle_qgis.atlas_facts_qgis import is_ground

    def one(name, wkt):
        layer = QgsVectorLayer('Polygon?crs=EPSG:32633', name, 'memory')
        f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt(wkt)); layer.dataProvider().addFeatures([f]); layer.updateExtents()
        return layer
    zones = grid_layer(6)                                            # 36 classes
    sheet = one('sfondo', 'POLYGON((-900 -900, 900 -900, 900 900, -900 900, -900 -900))')
    border = one('confine', 'POLYGON((-900 0, 0 900, 900 0, 0 -900, -900 0))')
    p, st = _studio([zones, border, sheet])
    crs, view = zones.crs(), zones.extent()
    assert is_ground(sheet, view, crs) and not is_ground(border, view, crs)      # a boundary is not a background
    st._use_tool('legend'); st._render_legend_preview()
    ticks = {st.legend_layers.item(i).text(): st.legend_layers.item(i).checkState() == st.legend_layers.item(i).checkState().__class__.Checked
             for i in range(st.legend_layers.count())}
    assert ticks == {'Zone': True, 'Confine': True, 'Sfondo': False}
    legend = next(i for i in st._legend_layout.items() if isinstance(i, QgsLayoutItemLegend))
    assert st.legend_columns.value() == 0 and legend.columnCount() > 1
    st.legend_columns.setValue(1); st._render_legend_preview()
    legend = next(i for i in st._legend_layout.items() if isinstance(i, QgsLayoutItemLegend))
    assert legend.columnCount() == 1
    st.legend_layers.item(2).setCheckState(st.legend_layers.item(0).checkState())            # ticked by hand: it stays
    st._legend_fill_layers()
    assert st.legend_layers.item(2).checkState() == st.legend_layers.item(0).checkState()
    p.unload()


def test_roads_and_trams_have_their_own_symbol_on_the_map():
    """"Autostrade" gets border, fill and middle line on their own levels; the tram its sleepers; every built-in one draws."""
    from envirostyle_qgis.symbol_map_qgis import build_symbol_map_preview
    from envirostyle_qgis.symbol_studio_core import BUILTIN
    from envirostyle_qgis.symbol_studio_qgis import renderer_for, symbol_from_xml, symbol_to_xml
    layers = {name: QgsVectorLayer('LineString?crs=EPSG:32633', name, 'memory') for name in ('Autostrade', 'Linee tram', 'Fiumi')}
    bundle = build_symbol_map_preview(list(layers.values()), None, '#FFFFFF', harmony=False)
    made = {source.name(): clone.renderer() for source, clone in bundle.styled.values()}
    assert made['Autostrade'].usingSymbolLevels() and made['Autostrade'].symbol().symbolLayerCount() == 3
    assert [made['Autostrade'].symbol().symbolLayer(i).renderingPass() for i in range(3)] == [0, 1, 2]
    assert made['Linee tram'].symbol().symbolLayer(1).layerType() == 'HashLine' and not made['Fiumi'].usingSymbolLevels()
    for spec in BUILTIN:
        renderer = renderer_for(dict(spec))         # it owns the symbol: keep it while the symbol is used
        symbol = renderer.symbol()
        again = symbol_from_xml(symbol_to_xml(symbol), spec['kind'])        # as saved in the library and in the packs
        assert again.symbolLayerCount() == symbol.symbolLayerCount(), spec['id']


def test_geological_and_emergency_signs_follow_the_data():
    """Ages in the official colours, teeth on the thrust, strike and dip turned by its field, areas of the emergency plan with their sign."""
    from envirostyle_qgis.symbol_map_qgis import build_symbol_map_preview
    from envirostyle_qgis.web_legend_qgis import sld_friendly_copy

    def layer(kind, name, fields, rows):
        made = QgsVectorLayer(f'{kind}?crs=EPSG:32633&' + '&'.join('field=' + f for f in fields), name, 'memory')
        features = []
        for row in rows:
            features.append(QgsFeature(made.fields()))
            features[-1].setAttributes(list(row))
        made.dataProvider().addFeatures(features)
        return made
    layers = [layer('Polygon', 'Carta geologica', ['eta:string'], [('Giurassico superiore',), ('Miocene',)]),
              layer('LineString', 'Faglie principali', ['tipo:string'], [('Diretta',), ('Sovrascorrimento',)]),
              layer('Point', 'Giaciture', ['immersione:integer', 'inclinazione:integer'], [(90, 30)]),
              layer('Polygon', 'Aree di emergenza', ['tipo:string'], [('Attesa',), ('Ammassamento',)])]
    bundle = build_symbol_map_preview(layers, None, '#FFFFFF', harmony=False)
    made = {source.name(): clone for source, clone in bundle.styled.values()}
    ages = made['Carta geologica'].renderer().categories()
    assert {c.value(): c.symbol().color().name().upper() for c in ages if c.value()} == {'Giurassico superiore': '#34B2C9', 'Miocene': '#FFE619'}
    faults = made['Faglie principali'].renderer().categories()
    teeth = next(c for c in faults if c.value() == 'Sovrascorrimento').symbol().symbolLayer(1)
    assert teeth.layerType() == 'MarkerLine' and teeth.offset() > 0          # on the right of the line
    bedding = made['Giaciture'].renderer().symbol()
    turned = [p.expressionString() for i in range(bedding.symbolLayerCount()) for c in [bedding.symbolLayer(i).dataDefinedProperties()]
              for p in [c.property(k) for k in c.propertyKeys()] if p.isActive()]
    assert '"immersione"' in turned and any('inclinazione' in t for t in turned)
    plain = sld_friendly_copy(made['Giaciture'])
    assert plain.renderer().symbol().symbolLayer(0).layerType() == 'SimpleMarker'       # no fixed letter in place of the number
    from envirostyle_qgis.thematic_style_qgis import category_renderer, thematic_plan
    crops = layer('Polygon', 'Colture', ['coltura:string'], [('Vigneto',), ('Seminativo',)])
    drawn = category_renderer(thematic_plan(crops))
    signs = [c.symbol().symbolLayer(1).layerType() for c in drawn.categories() if c.value()]
    assert signs == ['LinePatternFill', 'PointPatternFill']                    # furrows, then grapes
    areas = made['Aree di emergenza'].renderer().categories()
    assert all(c.symbol().symbolLayer(1).layerType() == 'LinePatternFill' for c in areas if c.value())


def test_sea_marks_keep_their_colours_and_seabeds_their_signs():
    from envirostyle_qgis.symbol_harmony import harmonize_symbol_spec
    from envirostyle_qgis.symbol_studio_core import BUILTIN, icon_svg
    from envirostyle_qgis.thematic_style_qgis import category_renderer, thematic_plan

    def drawn(kind, name, field, values):
        layer = QgsVectorLayer(f'{kind}?crs=EPSG:32633&field={field}:string', name, 'memory')
        for value in values:
            feature = QgsFeature(layer.fields())
            feature.setAttributes([value])
            layer.dataProvider().addFeature(feature)
        return {c.value(): c.symbol().clone() for c in category_renderer(thematic_plan(layer)).categories() if c.value()}
    buoys = drawn('Point', 'Boe', 'tipo', ['cardinale nord', 'cardinale sud', 'pericolo isolato'])
    assert len({s.symbolLayer(0).path() for s in buoys.values()}) == 3
    north = next(s for s in BUILTIN if s['id'] == 'buoy_north')
    palette = {'map_roles': {'background': '#10151C', 'accent': '#E0A050', 'water': '#4080A0'}}
    assert harmonize_symbol_spec(dict(north), palette)[0]['color'] == north['color']
    assert 'param(' not in icon_svg('icon_buoy_north') and icon_svg('icon_buoy_north').index('#1A1A1A') < icon_svg('icon_buoy_north').index('#F7D117')
    bed = drawn('Polygon', 'Substrato dei fondali', 'folk', ['Sand', 'Mud', 'Mixed sediment'])
    assert [bed[v].symbolLayerCount() for v in ('Sand', 'Mud', 'Mixed sediment')] == [2, 2, 1]


def test_an_svg_of_the_user_becomes_a_symbol(monkeypatch, tmp_path):
    from envirostyle_qgis import symbol_studio_ui as ui
    from envirostyle_qgis.symbol_studio_core import read_library
    head = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 210 297">'
    (tmp_path / 'casa-dell_acqua.svg').write_text(head + '<path d="M10 10h20v20h-20z"/></svg>')            # small, in the corner of an A4 page
    (tmp_path / 'due.svg').write_text(head + '<rect width="200" height="90" fill="red"/><rect y="99" width="200" height="90" fill="navy"/></svg>')
    (tmp_path / 'rotto.svg').write_text('niente')
    warned = []
    monkeypatch.setattr(ui.SymbolStudioMixin, '_symbol_library_path', lambda self: tmp_path / 'symbols.json')
    monkeypatch.setattr(ui.QMessageBox, 'warning', staticmethod(lambda *a, **k: warned.append(a[2])))
    monkeypatch.setattr(ui.QMessageBox, 'question', staticmethod(lambda *a, **k: ui.QMessageBox.StandardButton.Yes))
    points = QgsVectorLayer('Point?crs=EPSG:3857', 'Punti', 'memory')
    p, st = _studio([points], active=points)
    st._go_section('symbols'); st.tabs.setCurrentWidget(st._symbol_widget); _wait(300)
    st._sync_symbol_tab()
    st._symbol_add_svg([str(tmp_path / n) for n in ('casa-dell_acqua.svg', 'due.svg', 'rotto.svg')])
    assert len(warned) == 1 and warned[0].startswith('rotto.svg')
    one, two = read_library(tmp_path / 'symbols.json')
    assert one['name'] == 'Casa dell acqua' and 'viewBox="5.94 5.94 28' in one['svg'] and 'param(fill)' in one['svg']
    assert 'param(' not in two['svg'] and '#000080' in two['svg']
    assert st._symbol_current_spec['svg'] == one['svg'] and st.symbol_shape.currentData() == 'icon_own'
    assert st.symbol_native_btn.symbol().symbolLayer(0).path().startswith('base64:')
    st.symbol_size.setValue(8)
    assert st._symbol_current_spec['size'] == 8 and st._symbol_current_spec['svg'] == one['svg']
    st.symbol_shape.setCurrentIndex(st.symbol_shape.findData('circle'))
    assert 'svg' not in st._symbol_current_spec                                      # another shape: the drawing is gone, not hidden
    st._symbol_gallery_clicked(st.symbol_gallery.currentRow())
    assert st.symbol_remove.isEnabled()
    st._symbol_remove_current()
    assert [s['name'] for s in read_library(tmp_path / 'symbols.json')] == ['Due']
    p.unload()


def test_a_photo_point_looks_where_its_field_says():
    from envirostyle_qgis.symbol_studio_core import BUILTIN
    from envirostyle_qgis.symbol_studio_qgis import symbol_from_spec
    spec = next(s for s in BUILTIN if s['id'] == 'photo_point')
    turned = []
    for fields in (('id', 'direction'), ('id', 'directory_n'), ()):
        symbol = symbol_from_spec(dict(spec), fields)
        turned.append(symbol.symbolLayer(0).dataDefinedProperties().hasActiveProperties())
    assert turned == [True, False, False]


def test_icons_travel_inside_the_style_and_become_a_plain_mark_in_sld():
    from envirostyle_qgis.symbol_studio_core import BUILTIN, ICONS
    from envirostyle_qgis.symbol_studio_qgis import renderer_for
    from envirostyle_qgis.web_legend_qgis import sld_friendly_copy
    from qgis.core import QgsFillSymbol, QgsSingleSymbolRenderer
    icons = [s for s in BUILTIN if s['shape'] in ICONS]
    assert {s['shape'] for s in icons} == set(ICONS)
    # old wrappers of deleted fills: QGIS reuses their memory and Python takes a new marker for a fill
    gone = [QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({})) for _ in range(300)]
    stale = [(r.symbol(), r.symbol().symbolLayer(0)) for r in gone]
    del gone
    for spec in icons:
        layer = QgsVectorLayer('Point?crs=EPSG:32633', spec['id'], 'memory')
        layer.setRenderer(renderer_for(dict(spec)))
        part = layer.renderer().symbol().symbolLayer(0)
        assert part.properties()['name'].startswith('base64:') and layer.renderer().symbol().color().name().upper() == spec['color']
        copy = sld_friendly_copy(layer)             # the copy owns its symbol
        plain = copy.renderer().symbol()
        assert plain.symbolLayer(0).layerType() == 'SimpleMarker'
        assert float(plain.symbolLayer(0).properties()['size']) == spec['size']
    del stale
    pale = renderer_for(dict(next(s for s in icons if s['id'] == 'school'), color='#F6E9B8'))
    assert pale.symbol().symbolLayer(0).strokeColor().name() != '#ffffff'         # the sign stays readable on a pale plate
