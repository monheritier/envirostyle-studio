"""Screenshots of the README, taken from the Studio itself.

    <QGIS python> scripts/make_readme_images.py <vienna.gpkg> <en|it> <part> [folder with pytest]

vienna.gpkg: a copy of the OpenStreetMap layers rail, roads, buildings, water, green_spaces, districts.
part: colours, symbols, legend or demo; the parts are independent and can run at the same time.
English pictures go to docs/images, Italian ones to docs/images/it.
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QPA_FONTDIR', r'C:\Windows\Fonts')
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]
DATA, LANG, PART = sys.argv[1:4]
sys.path.extend(sys.argv[4:5])

import conftest  # noqa: E402,F401  (the QGIS paths of the tests)
from qgis.core import QgsApplication, QgsFeatureRequest, QgsProject, QgsRectangle, QgsVectorLayer      # noqa: E402

app = QgsApplication([], True)
app.initQgis()

import test_qgis as t                                               # noqa: E402

from qgis.PyQt.QtCore import QSettings                             # noqa: E402

# settings of this process only: two languages at the same time, and never the ones of the user
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp(prefix='envirostyle-readme-'))

OUT = ROOT / 'docs' / 'images' / ('' if LANG == 'en' else LANG)
ORDER = ('rail', 'roads', 'buildings', 'water', 'green_spaces', 'districts')


def save(name, widget):
    canvas = getattr(widget, 'preview', None)
    for _ in range(80):                 # a big map may still be drawing
        if canvas is None or not (canvas.isDrawing() or widget.before_canvas.isDrawing()):
            break
        t._wait(250)
    t._wait(300)
    widget.grab().save(str(OUT / f'{name}.png'))
    print(name, flush=True)


def vienna(title='Vienna'):
    QgsProject.instance().clear()
    QgsProject.instance().setTitle(title)
    layers = [QgsVectorLayer(f'{DATA}|layername={name}', name, 'ogr') for name in ORDER]
    assert all(layer.isValid() for layer in layers)
    return layers


def studio(layers, width=1440, height=900):
    _plugin, st = t._studio(layers, home=True)
    st.resize(width, height)
    canvas = st.iface.mapCanvas()
    canvas.setDestinationCrs(layers[0].crs())
    return st, canvas


def city():
    """The whole Vienna map, already in the colours of a palette, on the centre."""
    layers = vienna()
    named = {layer.name(): layer for layer in layers}
    st, canvas = studio(layers)
    box = named['roads'].extent()
    x, y, half = box.center().x(), box.center().y(), box.width() * .17
    canvas.setExtent(QgsRectangle(x - half, y - half * .7, x + half, y + half * .7))
    st._use_tool('palette')
    st._select_palette('es_litorale')
    t._wait(2500)
    st.apply_btn.click()
    t._wait(1500)
    return st, canvas, named


def read_by_the_assistant(st):
    """The model of the repository, in a temporary folder: nothing is downloaded or left behind."""
    import shutil
    from envirostyle_qgis import assistant_qgis
    shutil.copy(ROOT / 'models' / assistant_qgis.base_path().name, os.environ['ENVIROSTYLE_ASSISTANT_DIR'])
    st._home_workflow.plan = None
    st._refresh_smart_summary()


def colours():
    st, _canvas, _named = city()
    st._go_section('home')
    t._wait(1500)
    save('studio_home', st)
    st._use_tool('palette')
    t._wait(4500)
    save('studio_colours', st)
    st._use_tool('describe')
    st.describe_examples[0].click()
    t._wait(3500)
    save('studio_describe', st)
    read_by_the_assistant(st)
    st._use_tool('analysis')
    t._wait(5000)
    st.analysis_input.setText(i18n.tr('alta oltre il 40 %'))         # what does not add up is written, and corrected
    st.analysis_send.click()
    t._wait(4000)
    save('studio_analysis', st)


def symbols():
    st, canvas, named = city()
    for name, layer in (('studio_symbols', 'rail'), ('studio_roads', 'roads')):
        st._go_section('symbols', layer_id=named[layer].id())
        t._wait(800)
        st.preview.setExtent(canvas.extent())
        st.preview.refresh()
        t._wait(3000)
        save(name, st)


def legend():
    st, _canvas, _named = city()
    st._use_tool('legend')
    st.legend_source.setText('© OpenStreetMap contributors')
    st._legend_source_edited('© OpenStreetMap contributors')
    t._wait(2500)
    save('studio_legend', st)
    st._use_tool('zoom')
    st.zoom_suggest_btn.click()
    t._wait(2000)
    save('studio_zoom', st)
    st._zoom_restore()
    st._use_tool('atlas')
    t._wait(2000)
    st.page_list.setCurrentRow(3)
    t._wait(14000)
    save('studio_atlas', st)


def look(st, layer):
    """The whole layer in the preview."""
    box = layer.extent()
    box.scale(1.08)
    st.preview.setExtent(box)
    st.preview.refresh()
    t._wait(1500)


def demo():
    layers = vienna()[-1:]
    st, _canvas = studio(layers)
    st._select_palette('es_pietra_calcarea')
    st._go_section('colors', layer_id=layers[0].id())
    st.area_btn.setChecked(True)
    t._wait(2500)
    look(st, layers[0])
    save('studio_neighbours', st)
    from envirostyle_qgis.palette_editor import PaletteEditor
    dialog = PaletteEditor(None, st)
    dialog.resize(680, 860)
    dialog.show()
    t._wait(500)
    save('palette_harmony', dialog)
    dialog.close()
    project = QgsProject.instance()
    project.read(str(ROOT / 'sample_data' / 'envirostyle_demo.qgs'))
    layers = [layer for layer in project.layerTreeRoot().layerOrder() if isinstance(layer, QgsVectorLayer)]
    named = {layer.name(): layer for layer in layers}
    st, _canvas = studio(layers)
    st._go_section('symbols', layer_id=named['uso_suolo'].id())
    t._wait(1500)
    look(st, named['uso_suolo'])
    save('studio_theme', st)
    # a copy in memory of the districts, with six values taken away
    source = named['quartieri']
    gaps = source.materialize(QgsFeatureRequest())
    gaps.setName('quartieri')
    gaps.setRenderer(source.renderer().clone())
    gaps.startEditing()
    for at, feature in enumerate(gaps.getFeatures()):
        for field, holes in (('nome', (3, 6, 12)), ('abitanti', (4, 9, 15))):
            if at in holes:
                gaps.changeAttributeValue(feature.id(), gaps.fields().indexOf(field), None)
    gaps.commitChanges()
    project.clear()
    st, _canvas = studio([gaps])
    st._go_section('quality', layer_id=gaps.id())
    st._quality_analyse()
    st.quality_table.selectRow(0)
    t._wait(800)
    look(st, gaps)
    save('studio_quality', st)


from envirostyle_qgis import i18n                                   # noqa: E402

i18n.set_language_preference(LANG)
i18n.install_translator()
{'colours': colours, 'symbols': symbols, 'legend': legend, 'demo': demo}[PART]()
sys.stdout.flush()
os._exit(0)
