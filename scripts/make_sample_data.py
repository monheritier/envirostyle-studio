"""Build sample_data/envirostyle_demo.gpkg + envirostyle_demo.qgs (synthetic city).

Run with the QGIS Python:  python scripts/make_sample_data.py
All data are synthetic: no real place, person or measurement.
Layers: quartieri (qualitative), uso_suolo (qualitative classes), fiume,
strade, rischio_idraulico (quantitative R1-R4: EnviroStyle must not recolour it).
"""
import math
import os
import random
import sys
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from qgis.PyQt.QtCore import QVariant  # noqa: E402
from qgis.core import (QgsApplication, QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem,  # noqa: E402
                       QgsCoordinateTransformContext, QgsFeature, QgsField, QgsFields, QgsFillSymbol,
                       QgsGeometry, QgsLineSymbol, QgsMemoryProviderUtils, QgsPointXY, QgsProject,
                       QgsRendererCategory, QgsSingleSymbolRenderer, QgsVectorFileWriter, QgsVectorLayer,
                       QgsWkbTypes, QgsRectangle)

OUT = Path(__file__).resolve().parents[1] / 'sample_data'
GPKG = OUT / 'envirostyle_demo.gpkg'
CRS = QgsCoordinateReferenceSystem('EPSG:32633')
X0, Y0, W, H = 655000, 4550000, 6000, 4000


def layer(name, geom, fields=()):
    f = QgsFields()
    for n, t in fields:
        f.append(QgsField(n, t))
    return QgsMemoryProviderUtils.createMemoryLayer(name, f, geom, CRS)


def add(lyr, geom, **attrs):
    f = QgsFeature(lyr.fields())
    f.setGeometry(geom)
    for k, v in attrs.items():
        f[k] = v
    lyr.dataProvider().addFeature(f)


def main():
    app = QgsApplication([], False)
    app.initQgis()
    rnd = random.Random(42)
    OUT.mkdir(exist_ok=True)
    if GPKG.exists():
        GPKG.unlink()
    city = QgsGeometry.fromRect(QgsRectangle(X0, Y0, X0 + W, Y0 + H))
    # river: a meandering band across the city
    pts = [QgsPointXY(X0 - 200 + i * (W + 400) / 60, Y0 + H * .45 + 420 * math.sin(i / 7)) for i in range(61)]
    river_line = QgsGeometry.fromPolylineXY(pts)
    river = river_line.buffer(110, 12)
    # neighbourhoods: Voronoi cells clipped to the city, minus the river
    seeds = QgsGeometry.fromMultiPointXY([QgsPointXY(X0 + rnd.random() * W, Y0 + rnd.random() * H) for _ in range(38)])
    cells = seeds.voronoiDiagram(city.buffer(500, 4))
    quartieri = layer('quartieri', QgsWkbTypes.MultiPolygon, [('nome', QVariant.String), ('abitanti', QVariant.Int)])
    for i, cell in enumerate(cells.asGeometryCollection()):
        g = cell.intersection(city).difference(river)
        if not g.isEmpty():
            g.convertToMultiType()
            add(quartieri, g, nome=f'Quartiere {i + 1:02d}', abitanti=rnd.randint(2000, 18000))
    # land use: blocks with qualitative classes
    uso = layer('uso_suolo', QgsWkbTypes.MultiPolygon, [('uso', QVariant.String)])
    classes = ['residenziale', 'commerciale', 'parco', 'industriale', 'servizi', 'residenziale']
    step = 400
    for ix in range(int(W / step)):
        for iy in range(int(H / step)):
            block = QgsGeometry.fromRect(QgsRectangle(X0 + ix * step + 25, Y0 + iy * step + 25,
                                                      X0 + (ix + 1) * step - 25, Y0 + (iy + 1) * step - 25))
            g = block.difference(river)
            if not g.isEmpty():
                g.convertToMultiType()
                add(uso, g, uso=rnd.choice(classes))
    fiume = layer('fiume', QgsWkbTypes.MultiPolygon, [('nome', QVariant.String)])
    g = river.intersection(city.buffer(300, 4)); g.convertToMultiType()
    add(fiume, g, nome='Fiume di esempio')
    strade = layer('strade', QgsWkbTypes.MultiLineString, [('tipo', QVariant.String)])
    for x in range(X0 + 500, X0 + W, 1300):
        g = QgsGeometry.fromPolylineXY([QgsPointXY(x, Y0), QgsPointXY(x + 300, Y0 + H)]); g.convertToMultiType()
        add(strade, g, tipo='principale')
    g = QgsGeometry.fromPolylineXY([QgsPointXY(X0, Y0 + 900), QgsPointXY(X0 + W, Y0 + 1300)]); g.convertToMultiType()
    add(strade, g, tipo='principale')
    # hydraulic risk: nested bands around the river, classes R4 (closest) .. R1
    rischio = layer('rischio_idraulico', QgsWkbTypes.MultiPolygon, [('classe', QVariant.String)])
    previous = river
    for cls, dist in (('R4', 220), ('R3', 380), ('R2', 560), ('R1', 760)):
        band = river_line.buffer(dist, 12).difference(previous).intersection(city)
        band.convertToMultiType()
        add(rischio, band, classe=cls)
        previous = river_line.buffer(dist, 12)

    project = QgsProject.instance()
    project.setCrs(CRS)
    written = []
    for lyr in (rischio, quartieri, uso, strade, fiume):
        opts = QgsVectorFileWriter.SaveVectorOptions()
        opts.driverName = 'GPKG'
        opts.layerName = lyr.name()
        opts.actionOnExistingFile = (QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer
                                     if GPKG.exists() else QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteFile)
        err = QgsVectorFileWriter.writeAsVectorFormatV3(lyr, str(GPKG), QgsCoordinateTransformContext(), opts)
        if err[0] != QgsVectorFileWriter.WriterError.NoError:
            sys.exit(f'write failed: {err}')
        written.append(QgsVectorLayer(f'{GPKG}|layername={lyr.name()}', lyr.name(), 'ogr'))
    r, q, u, s, f = written
    ramp = {'R1': '#FFFFB2', 'R2': '#FECC5C', 'R3': '#FD8D3C', 'R4': '#E31A1C'}
    r.setRenderer(QgsCategorizedSymbolRenderer('classe', [QgsRendererCategory(
        k, QgsFillSymbol.createSimple({'color': v, 'outline_style': 'no'}), f'Rischio {k}') for k, v in ramp.items()]))
    r.setOpacity(0.75)
    q.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'color': '#E9E6E1', 'outline_color': '#9A948B'})))
    grey = ['#DDDAD5', '#D6D3CE', '#E2DFDA', '#D9D6D1', '#E0DDD8']
    u.setRenderer(QgsCategorizedSymbolRenderer('uso', [QgsRendererCategory(
        k, QgsFillSymbol.createSimple({'color': grey[i]}), k) for i, k in enumerate(
            ['commerciale', 'industriale', 'parco', 'residenziale', 'servizi'])]))
    s.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({'line_color': '#8C8C8C', 'line_width': '0.6'})))
    f.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'color': '#9FC5D8', 'outline_style': 'no'})))
    root = project.layerTreeRoot()
    for i, lyr in enumerate((s, f, r, q, u)):   # top to bottom: roads, river, risk, districts, land use
        project.addMapLayer(lyr, False)
        root.insertLayer(i, lyr)
    u_node = project.layerTreeRoot().findLayer(u.id())
    u_node.setItemVisibilityChecked(False)   # one qualitative layer visible at a time
    project.writeEntryBool('Paths', '/Absolute', False)
    project.write(str(OUT / 'envirostyle_demo.qgs'))
    attachments = OUT / 'envirostyle_demo_attachments.zip'   # QGIS side file: no zips in the repo
    if attachments.exists():
        attachments.unlink()
    print('ok', {l.name(): l.featureCount() for l in written})
    app.exitQgis()


if __name__ == '__main__':
    main()
