"""Pictures of the in-plugin guide, taken from the Studio itself on the demo map.

    <QGIS python> scripts/make_guide_images.py [folder with pytest]

Writes envirostyle_qgis/guide/<topic>.jpg (560 px wide). Run it again when the window changes.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QPA_FONTDIR', r'C:\Windows\Fonts')
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]
sys.path.extend(sys.argv[1:2])

import conftest  # noqa: E402,F401  (the QGIS paths of the tests)
from qgis.core import QgsApplication, QgsProject                    # noqa: E402

app = QgsApplication([], True)
app.initQgis()

import test_qgis as t                                               # noqa: E402
from qgis.PyQt.QtCore import QPoint, QRect, Qt                      # noqa: E402
from qgis.PyQt.QtGui import QColor, QImage, QLinearGradient, QPainter, QPixmap, QPolygon     # noqa: E402

OUT = ROOT / 'envirostyle_qgis' / 'guide'
WIDE, TALL = 560, 420


def save(topic, picture, rect=None):
    pixmap = picture if isinstance(picture, QPixmap) else picture.grab()
    if rect is not None:
        pixmap = pixmap.copy(rect)
    pixmap = pixmap.scaledToWidth(WIDE, Qt.TransformationMode.SmoothTransformation)
    if pixmap.height() > TALL:
        pixmap = pixmap.copy(0, 0, WIDE, TALL)
    pixmap.save(str(OUT / f'{topic}.jpg'), 'JPG', 82)
    print(topic, pixmap.width(), 'x', pixmap.height(), (OUT / f'{topic}.jpg').stat().st_size // 1024, 'KB')


def sunset():
    """A drawn landscape: no photograph, no rights."""
    image = QImage(300, 190, QImage.Format.Format_RGB32)
    painter = QPainter(image)
    sky = QLinearGradient(0, 0, 0, 120)
    sky.setColorAt(0, QColor('#3C6E91'))
    sky.setColorAt(1, QColor('#F0B27A'))
    painter.fillRect(image.rect(), sky)
    painter.setPen(Qt.PenStyle.NoPen)
    for colour, points in (('#7C8F6B', [(0, 120), (90, 70), (180, 125), (300, 85), (300, 190), (0, 190)]),
                           ('#4F6B4A', [(0, 150), (120, 115), (300, 150), (300, 190), (0, 190)]),
                           ('#4C9DB5', [(110, 190), (150, 140), (170, 140), (210, 190)])):
        painter.setBrush(QColor(colour))
        painter.drawPolygon(QPolygon([QPoint(*p) for p in points]))
    painter.end()
    return image


def town(areas):
    """Invented buildings, closer together towards the middle."""
    from qgis.core import QgsFeature, QgsGeometry, QgsRectangle, QgsVectorLayer
    layer = QgsVectorLayer('Polygon?crs=' + areas.crs().authid(), 'edifici', 'memory')
    box, features = areas.extent(), []
    step = box.width() / 46
    for column in range(1, 45):
        for row in range(1, int(box.height() / step) - 1):
            x, y = box.xMinimum() + column * step, box.yMinimum() + row * step
            far = ((x - box.center().x()) ** 2 + (y - box.center().y()) ** 2) ** .5 / box.width()
            if (column * 37 + row * 53) % 97 / 97 < far * 1.1 - .1:
                continue
            side = step * max(.42, .84 - far * .7)
            feature = QgsFeature()
            feature.setGeometry(QgsGeometry.fromRect(QgsRectangle(x, y, x + side, y + side)))
            features.append(feature)
    layer.dataProvider().addFeatures(features)
    layer.updateExtents()
    return layer


def strip(st, width=640):
    st.strip.grab()
    return st.strip.grab(QRect(0, 0, width, st.strip.height()))


def main():
    from envirostyle_qgis.envirostyle.photo_palette import extract_photo_palette_pixels, photo_presets_from_swatches
    from envirostyle_qgis.studio_palette import _candidate_from_proposal
    OUT.mkdir(exist_ok=True)
    from envirostyle_qgis import i18n
    i18n.set_language_preference('it')
    i18n.install_translator()
    project = QgsProject.instance()
    project.read(str(ROOT / 'sample_data' / 'envirostyle_demo.qgs'))
    layers = project.layerTreeRoot().layerOrder()
    named = {layer.name(): layer for layer in layers}
    plugin, st = t._studio(layers, home=True)
    st.resize(1000, 700)
    st.layer_card.head.setChecked(False)
    t._wait(700)
    st._improve()
    t._wait(1500)
    save('improve', st.stage)
    save('palette', strip(st))
    st._open_layer_card(named['fiume'].id())
    st._override_layer(named['fiume'].id(), color='#2F78B7')
    t._wait(900)
    save('layer', st.stage)
    st._override_layer(named['fiume'].id())
    st.layer_card.open(None)
    st._use_tool('describe')
    st.describe_input.setText('fiumi e boschi')
    st._generate_described()
    t._wait(1500)
    save('describe', strip(st))
    # the model of the repository, in the temporary folder of the tests
    import shutil
    from envirostyle_qgis import assistant_qgis
    model = Path(os.environ['ENVIROSTYLE_ASSISTANT_DIR']) / assistant_qgis.base_path().name
    shutil.copy(ROOT / 'models' / model.name, model)
    houses, canvas = town(named['quartieri']), st.iface.mapCanvas()
    shown, extent = canvas.layers(), canvas.extent()
    project.addMapLayer(houses)
    canvas.setLayers([named['strade'], houses, named['fiume'], named['quartieri']])
    canvas.setExtent(named['quartieri'].extent())
    st.layer_card.head.setChecked(False)
    st._home_workflow.plan = None
    st._use_tool('analysis')
    st._refresh_candidates()
    st.pal_list.setCurrentRow([c['analysis']['id'] for c in st._candidates].index('density'))
    t._wait(1500)
    st.layer_card.head.setChecked(False)
    st.preview.setExtent(houses.extent())
    st.preview.refresh()
    t._wait(1500)
    save('analysis', st.stage)
    model.unlink()
    canvas.setLayers(shown)
    canvas.setExtent(extent)
    project.removeMapLayer(houses.id())
    st._home_workflow.plan = None
    st._use_tool('describe')
    image = sunset()
    pixels = [image.pixelColor(x, y).getRgb()[:3] for y in range(0, 190, 3) for x in range(0, 300, 3)]
    presets = photo_presets_from_swatches(extract_photo_palette_pixels(pixels, 5))
    board = QPixmap(560, 200)
    board.fill(QColor('#FFFFFF'))
    painter = QPainter(board)
    painter.drawImage(QRect(5, 5, 300, 190), image)
    for row, preset in enumerate(presets[:3]):
        for column, colour in enumerate(list(preset['colors'].values())[:6]):
            painter.fillRect(330 + column * 37, 12 + row * 62, 35, 48, QColor(colour))
    painter.end()
    save('photo', board)
    assert _candidate_from_proposal(presets[0])
    st._go_section('symbols', layer_id=named['quartieri'].id())
    t._wait(1200)
    save('symbols', st.controls_scroll)
    st._go_section('colors', layer_id=named['quartieri'].id())
    st._area_verdict = {'nature': 'qualitative', 'reasons': []}
    st.area_btn.setChecked(True)
    t._wait(1200)
    save('areas', st.stage)
    st.area_btn.setChecked(False)
    st._go_section('colors')
    t._wait(1200)
    from envirostyle_qgis.fibonacci_ui import FibonacciDialog
    from envirostyle_qgis.palette_editor import PaletteEditor
    from envirostyle_qgis.style_rules_ui import StyleRulesDialog
    from envirostyle_qgis.vision_preview_qgis import VisionPreviewDialog
    for topic, make in (('fibonacci', lambda: FibonacciDialog(st)), ('editor', lambda: PaletteEditor(None, st)),
                        ('rules', lambda: StyleRulesDialog(st.iface, st)),
                        ('vision', lambda: VisionPreviewDialog(st.preview, st))):
        dialog = make()
        dialog.show()
        t._wait(900)
        save(topic, dialog)
        dialog.close()
    roads = named['strade'].renderer().symbol().clone()
    before = named['strade'].renderer().clone()
    roads.setColor(QColor('#E3E3E0'))
    from qgis.core import QgsSingleSymbolRenderer
    named['strade'].setRenderer(QgsSingleSymbolRenderer(roads.clone()))
    st._go_section('verify')
    t._wait(1500)
    whole = st.grab()
    save('verify', whole, QRect(0, 50, 660, 480))
    named['strade'].setRenderer(before.clone())
    st._go_section('quality', layer_id=named['quartieri'].id())
    st._quality_analyse()
    t._wait(900)
    save('quality', st.controls_scroll)
    named['strade'].setRenderer(QgsSingleSymbolRenderer(roads.clone()))
    st._use_tool('critic')
    t._wait(4000)
    save('critic', st.grab(), QRect(0, 50, 660, 480))
    named['strade'].setRenderer(before.clone())
    st._use_tool('zoom')
    t._wait(1500)
    save('zoom', st.controls_scroll)
    st._use_tool('atlas')
    t._wait(1500)
    from envirostyle_qgis.legend_sheet_qgis import render_image

    def page(layout, number=0):
        return QPixmap.fromImage(render_image(layout, 1100, 780, number))
    atlas = st._legend_build('atlas')
    number = next(i for i, title in enumerate(atlas.es_atlas.titles) if 'strati' in title.lower())
    atlas.es_atlas.prepare(number, 1400)
    save('atlas', page(atlas, number))
    save('legend', page(st._legend_build('right')))
    st._use_tool('web')
    t._wait(700)
    save('web', st.controls_scroll)
    st._go_section('home')
    t._wait(900)
    save('sample', st.stage)
    from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer
    trees = QgsVectorLayer('Point?crs=' + layers[0].crs().authid() + '&field=piantato:date', 'alberi', 'memory')
    box = named['quartieri'].extent()
    features = []
    for i in range(60):
        feature = QgsFeature(trees.fields())
        feature.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(
            box.xMinimum() + box.width() * ((i * 37) % 97) / 97, box.yMinimum() + box.height() * ((i * 53) % 89) / 89)))
        feature.setAttributes([f'{1990 + i // 2}-05-01'])
        features.append(feature)
    trees.dataProvider().addFeatures(features)
    project.addMapLayer(trees)
    st.iface.mapCanvas().setLayers([trees] + layers)
    st._use_tool('atlas')
    t._wait(900)
    atlas = st._legend_build('atlas')
    number = next(i for i, title in enumerate(atlas.es_atlas.titles) if 'cubo' in title.lower())
    atlas.es_atlas.prepare(number, 1400)
    save('timecube', page(atlas, number))


if __name__ == '__main__':
    main()
    sys.stdout.flush()
    os._exit(0)             # QGIS clean-up outside a desktop session can hang
