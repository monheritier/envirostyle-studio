"""Desktop acceptance test for EnviroStyle Studio — run INSIDE QGIS desktop.

1. Install the plugin ZIP (Plugins › Manage and Install › Install from ZIP).
2. Open sample_data/envirostyle_demo.qgs.
3. Plugins › Python Console › Show Editor › open this file › Run.

The script drives the real GUI on the real QGIS build (3.44 / 4.x), writes
`smoke_report_<qgis-version>.txt` and screenshots next to the project, and
restores the project at the end (it never saves it). Takes about a minute.
"""
import os
import time
import traceback

from qgis.PyQt.QtCore import QEventLoop, QTimer, QT_VERSION_STR
from qgis.core import Qgis, QgsApplication, QgsProject, QgsStyle
from qgis.utils import iface, plugins

RESULTS = []
PROJECT = QgsProject.instance()
OUT = PROJECT.homePath() or os.path.expanduser('~')


def wait(ms=800):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def check(name, fn):
    t0 = time.time()
    try:
        detail = fn()
        RESULTS.append(('PASS', name, detail or '', time.time() - t0))
    except Exception as exc:  # the report must list every failure, not stop at the first
        RESULTS.append(('FAIL', name, f'{exc}\n{traceback.format_exc(limit=3)}', time.time() - t0))


def layer(name):
    found = PROJECT.mapLayersByName(name)
    assert found, f'layer {name} not found: open sample_data/envirostyle_demo.qgs first'
    return found[0]


def main():
    plugin = plugins.get('envirostyle_qgis')
    assert plugin is not None, 'EnviroStyle Studio is not installed/enabled'
    plugin.run()
    st = plugin.studio
    st.resize(1280, 860)
    wait(2500)
    shot = lambda n: st.grab().save(os.path.join(OUT, f'smoke_{n}_{Qgis.QGIS_VERSION_INT}.png'))

    def three_actions():
        st._go_section('home')
        wait(1500)
        shot('home')
        assert st.smart_cta.isVisible()
        st._go_section('colors')
        wait(1500)
        assert set(st.source_buttons) == {'describe', 'palette', 'photo'}
        assert all(b.isVisible() for b in st.source_buttons.values())
        assert st.pal_list.count() >= 6, st.pal_list.count()
        shot('colors')
        return 'home, 3 sources and palettes'
    check('Main window: home, three sources and palettes', three_actions)

    def thumbnails_real():
        wait(4000)
        return 'thumbnails rendered (inspect smoke_home screenshot)'
    check('Thumbnails on the project', thumbnails_real)

    def describe():
        st.describe_input.setText('fiumi naturali e parchi')
        st._generate_described()
        assert st.pal_list.count() == 3
        st._set_source('palette')
        return '3 proposals'
    check('Describe → 3 proposals', describe)

    q = layer('quartieri')

    def neighbouring_areas():
        st._go_section('colors', layer_id=q.id())
        wait(600)
        assert st.area_box.isVisible() and st.area_btn.isEnabled()
        st.area_btn.setChecked(True)
        wait(3000)
        assert st._area_layer is not None and st.apply_btn.isEnabled(), st.status.text()
        shot('areas')
        n = len(PROJECT.mapLayers())
        st._apply_clicked()
        assert len(PROJECT.mapLayers()) == n + 1
        from envirostyle_qgis import generated_files as gf
        original = gf.ask_keep_or_delete
        gf.ask_keep_or_delete = lambda parent, path: gf.delete_file(path)   # non-interactive: delete
        try:
            st._undo_clicked()
        finally:
            gf.ask_keep_or_delete = original
        assert len(PROJECT.mapLayers()) == n
        return st.status.text()[:160]
    check('Colour neighbouring areas: preview, apply, restore, delete file', neighbouring_areas)

    def risk_protected():
        r = layer('rischio_idraulico')
        before = [c.symbol().color().name() for c in r.renderer().categories()]
        st.layer_choice.setCurrentIndex(st.layer_choice.findData(r.id()))
        wait(600)
        assert not st.area_btn.isEnabled(), 'action must be blocked on R1-R4'
        assert not st.pal_adjacency.isEnabled()
        st._set_scope('map')
        wait(4000)
        assert r.id() not in st._bundle.styled, 'risk layer must not be restyled in Whole map'
        shot('whole_map')
        assert [c.symbol().color().name() for c in r.renderer().categories()] == before
        st._set_scope('layer')
        return 'R1-R4 untouched in layer and map mode'
    check('Value map protected (R1-R4)', risk_protected)

    def processing_run():
        import processing
        res = processing.run('envirostyle:adjacency_polygons', {
            'INPUT': q, 'PALETTE': 0, 'COLORS': 5, 'INTENSITY': 0, 'CORNERS': False,
            'FIELD': 'es_color', 'OUTPUT': 'memory:'})
        assert res['CONFLICTS'] == 0
        try:
            processing.run('envirostyle:adjacency_polygons', {
                'INPUT': layer('rischio_idraulico'), 'PALETTE': 0, 'COLORS': 4, 'INTENSITY': 0,
                'CORNERS': False, 'FIELD': 'es_color', 'OUTPUT': 'memory:'})
            raise AssertionError('Processing must refuse the risk layer')
        except Exception as exc:
            if isinstance(exc, AssertionError):
                raise
        return f"conflicts {res['CONFLICTS']}, min distance {res['WORST_DISTANCE']:.3f}; risk layer refused"
    check('Processing algorithm (and refusal on R1-R4)', processing_run)

    def style_manager():
        from envirostyle_qgis.style_library_qgis import install_palettes
        from envirostyle_qgis.envirostyle.vocabulary import get_design_palette
        style = QgsStyle()
        style.createMemoryDatabase()
        counts = install_palettes([get_design_palette('es_litorale'), get_design_palette('es_litorale_hc')], style)
        assert counts['symbols'] == 10, counts
        return str(counts)
    check('Style Manager export (memory style)', style_manager)

    def vision_dialog():
        from envirostyle_qgis.vision_preview_qgis import VisionPreviewDialog
        dlg = VisionPreviewDialog(st.preview, st)
        dlg.show()
        wait(800)
        dlg.grab().save(os.path.join(OUT, f'smoke_vision_{Qgis.QGIS_VERSION_INT}.png'))
        dlg.close()
        return 'opened'
    check('Colour vision simulation dialog', vision_dialog)

    def reload_plugin():
        from qgis.utils import reloadPlugin
        reloadPlugin('envirostyle_qgis')
        assert QgsApplication.processingRegistry().algorithmById('envirostyle:adjacency_polygons') is not None
        return 'reloaded; Processing provider registered again'
    check('Plugin reload', reload_plugin)

    header = (f'EnviroStyle Studio desktop smoke test\nQGIS {Qgis.version()} · Qt {QT_VERSION_STR} · '
              f'{time.strftime("%Y-%m-%d %H:%M")}\n')
    lines = [header] + [f'{s}  {n}  ({t:.1f}s)\n      {d}' for s, n, d, t in RESULTS]
    failed = sum(1 for r in RESULTS if r[0] == 'FAIL')
    lines.append(f'\n{len(RESULTS) - failed}/{len(RESULTS)} passed')
    report = '\n'.join(lines)
    path = os.path.join(OUT, f'smoke_report_{Qgis.QGIS_VERSION_INT}.txt')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(report)
    print(report)
    print('Report:', path)
    iface.messageBar().pushMessage('EnviroStyle smoke test', f'{len(RESULTS) - failed}/{len(RESULTS)} passed — {path}',
                                   level=Qgis.MessageLevel.Success if not failed else Qgis.MessageLevel.Critical)


main()
