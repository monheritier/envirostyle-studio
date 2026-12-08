"""Processing provider: EnviroStyle algorithms (usable in models and batch)."""
from __future__ import annotations

from pathlib import Path

from .qt_compat import INT, STRING
from qgis.PyQt.QtGui import QIcon
from qgis.core import (QgsCategorizedSymbolRenderer, QgsVectorLayer, QgsProject, QgsFeature, QgsFeatureSink, QgsField, QgsFields,
                       QgsFillSymbol, QgsProcessing, QgsProcessingAlgorithm, QgsProcessingException,
                       QgsProcessingLayerPostProcessorInterface, QgsProcessingOutputNumber,
                       QgsProcessingParameterBoolean, QgsProcessingParameterEnum,
                       QgsProcessingParameterFeatureSink, QgsProcessingParameterFeatureSource,
                       QgsProcessingParameterNumber, QgsProcessingParameterString,
                       QgsProcessingProvider, QgsRendererCategory)

from .i18n import tr

ICON = str(Path(__file__).with_name('icon.png'))


def _palettes():
    from .envirostyle.vocabulary import vocabulary
    return [p for p in vocabulary()['palettes']]


class _StyleOutput(QgsProcessingLayerPostProcessorInterface):
    """Apply the categorised style to the output layer once it is loaded."""
    _keep = []   # Processing does not own post-processors: keep them alive

    def __init__(self, field, pool):
        super().__init__()
        self.field, self.pool = field, pool

    def postProcessLayer(self, layer, context, feedback):
        cats = []
        for i, hx in enumerate(self.pool):
            sym = QgsFillSymbol.createSimple({'color': hx, 'outline_color': '#FFFFFF',
                                              'outline_width': '0.15'})
            cats.append(QgsRendererCategory(i, sym, f'{tr("Colore")} {i + 1}'))
        layer.setRenderer(QgsCategorizedSymbolRenderer(self.field, cats))
        layer.triggerRepaint()

    @classmethod
    def create(cls, field, pool):
        obj = cls(field, pool)
        cls._keep.append(obj)
        return obj


class AdjacencyColorAlgorithm(QgsProcessingAlgorithm):
    INPUT, PALETTE, COLORS, INTENSITY, CORNERS, FIELD, OUTPUT, CONFIRM = (
        'INPUT', 'PALETTE', 'COLORS', 'INTENSITY', 'CORNERS', 'FIELD', 'OUTPUT', 'CONFIRM_QUALITATIVE')
    INTENSITIES = ('tenue', 'medio', 'deciso')

    def name(self):
        return 'adjacency_polygons'

    def displayName(self):
        return tr('Colora le aree confinanti con una palette (distanza percettiva)')

    def group(self):
        return tr('Cartografia')

    def groupId(self):
        return 'cartography'

    def icon(self):
        return QIcon(ICON)

    def shortHelpString(self):
        return tr('Per mappe QUALITATIVE (quartieri, lotti, comuni, zone senza ordinamento numerico). '
                  'Non usarlo per mappe di rischio, temperatura o altri valori: il layer viene controllato e, '
                  'se sembra quantitativo, l’algoritmo si ferma salvo conferma esplicita.\n\n'
                  'Per i soli indici di colore tra poligoni adiacenti esiste l’algoritmo nativo di QGIS '
                  '"Topological coloring" (Cartografia). Questo algoritmo aggiunge: colori reali da palette curate, '
                  'scelta che massimizza la distanza percettiva (Oklab) tra vicini e una verifica indicativa per '
                  'protanopia, deuteranopia e tritanopia simulate (non una validazione clinica). '
                  'Usa DSatur, scambi di Kempe e, come ultima risorsa, una ricerca tabù; riporta sempre conflitti '
                  'residui e coppia più debole. Crea un nuovo layer con campo indice e HEX e uno stile categorizzato: '
                  'il layer di input non viene modificato.')

    def createInstance(self):
        return AdjacencyColorAlgorithm()

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.INPUT, tr('Layer poligonale'), [QgsProcessing.SourceType.TypeVectorPolygon]))
        names = [p['name'] for p in _palettes()]
        self.addParameter(QgsProcessingParameterEnum(self.PALETTE, tr('Palette'), options=names, defaultValue=0))
        self.addParameter(QgsProcessingParameterNumber(
            self.COLORS, tr('Numero di colori'), QgsProcessingParameterNumber.Type.Integer, 6, False, 4, 12))
        self.addParameter(QgsProcessingParameterEnum(
            self.INTENSITY, tr('Intensità'), options=[tr('Tenue (mappa di base)'), tr('Media'), tr('Decisa')],
            defaultValue=0))
        self.addParameter(QgsProcessingParameterBoolean(
            self.CORNERS, tr('Considera vicini anche i poligoni che si toccano solo in un punto'), False))
        self.addParameter(QgsProcessingParameterString(self.FIELD, tr('Nome del campo colore'), 'es_color'))
        self.addParameter(QgsProcessingParameterBoolean(
            self.CONFIRM, tr('Confermo che le aree NON rappresentano valori (rischio, temperatura, classi ordinate)'),
            False))
        self.addParameter(QgsProcessingParameterFeatureSink(self.OUTPUT, tr('Poligoni colorati'),
                                                            QgsProcessing.SourceType.TypeVectorPolygon))
        for key, label in (('CONFLICTS', tr('Vicini con lo stesso colore')),
                           ('WORST_DISTANCE', tr('Distanza minima tra vicini (Oklab)')),
                           ('COLORS_USED', tr('Colori usati'))):
            self.addOutput(QgsProcessingOutputNumber(key, label))

    def _resolve_layer(self, parameters, context):
        """The QGIS layer behind INPUT, also for 'selected features only'
        and other source definitions (where parameterAsVectorLayer is None)."""
        from qgis.core import QgsProcessingFeatureSourceDefinition, QgsProcessingUtils, QgsProperty
        layer = self.parameterAsVectorLayer(parameters, self.INPUT, context)
        if layer is not None:
            return layer
        value = parameters.get(self.INPUT)
        if isinstance(value, QgsProcessingFeatureSourceDefinition):
            value = value.source
        if isinstance(value, QgsProperty):
            value = value.staticValue()
        if isinstance(value, str) and value:
            return QgsProcessingUtils.mapLayerFromString(value, context)
        return None

    def _check_nature(self, parameters, context, source, feedback):
        """Fail closed: quantitative or uncertain data need explicit consent."""
        from .adjacency_qgis import layer_nature, source_descriptor
        from .envirostyle.data_nature import explain
        confirmed = self.parameterAsBool(parameters, self.CONFIRM, context)
        layer = self._resolve_layer(parameters, context)
        if isinstance(layer, QgsVectorLayer):
            verdict = layer_nature(layer)
            # a layer read from file may lack its style: also judge the data alone
            project = context.project() or QgsProject.instance()
            if verdict['nature'] == 'qualitative' and project.mapLayer(layer.id()) is None:
                verdict = layer_nature(None, descriptor=source_descriptor(source, layer.name()))
        else:
            verdict = layer_nature(None, descriptor=source_descriptor(source))
        feedback.pushInfo(explain(verdict))
        if verdict['nature'] != 'qualitative' and not confirmed:
            if verdict['nature'] == 'quantitative':
                raise QgsProcessingException(tr('Il layer sembra rappresentare valori o classi ordinate: '
                                                'i colori non vengono sostituiti. Se le aree sono davvero '
                                                'qualitative, attiva la conferma esplicita.'))
            raise QgsProcessingException(tr('Natura dei dati incerta: conferma esplicitamente che le aree '
                                            'non rappresentano valori (parametro di conferma).'))
        if verdict['nature'] != 'qualitative':
            feedback.reportError(tr('Proseguo su conferma esplicita dell’utente.'), fatalError=False)

    def processAlgorithm(self, parameters, context, feedback):
        from .adjacency_qgis import feature_adjacency
        from .envirostyle.graph_coloring import color_graph, pool_from_palette
        source = self.parameterAsSource(parameters, self.INPUT, context)
        if source is None:
            raise QgsProcessingException(self.invalidSourceError(parameters, self.INPUT))
        palette = _palettes()[self.parameterAsEnum(parameters, self.PALETTE, context)]
        k = self.parameterAsInt(parameters, self.COLORS, context)
        intensity = self.INTENSITIES[self.parameterAsEnum(parameters, self.INTENSITY, context)]
        corners = self.parameterAsBool(parameters, self.CORNERS, context)
        field = (self.parameterAsString(parameters, self.FIELD, context) or 'es_color').strip()[:10]
        if source.fields().lookupField(field) >= 0 or source.fields().lookupField(field + '_hex') >= 0:
            raise QgsProcessingException(tr('Il campo {f} esiste già: scegli un altro nome.').format(f=field))
        self._check_nature(parameters, context, source, feedback)
        feats = []
        for f in source.getFeatures():
            if feedback.isCanceled():
                return {}
            feats.append(QgsFeature(f))
        feedback.pushInfo(tr('{n} poligoni letti. Calcolo delle adiacenze…').format(n=len(feats)))

        def progress(i, total):
            feedback.setProgress(70.0 * i / max(1, total))
            return feedback.isCanceled()
        keys, edges = feature_adjacency(((f.id(), f.geometry()) for f in feats),
                                        include_corners=corners, feedback=progress)
        if feedback.isCanceled():
            return {}
        pool = pool_from_palette(palette, k, intensity=intensity)
        if len(pool) < k:
            feedback.reportError(tr('La palette offre solo {n} colori distinti con questa intensità.').format(n=len(pool)))
        feedback.pushInfo(tr('{e} coppie di vicini. Assegnazione di {k} colori…').format(e=len(edges), k=len(pool)))
        result = color_graph(keys, edges, pool)
        feedback.setProgress(90)
        rep = result['report']
        fields = QgsFields(source.fields())
        fields.append(QgsField(field, INT))
        fields.append(QgsField(field + '_hex', STRING, len=7))
        sink, dest_id = self.parameterAsSink(parameters, self.OUTPUT, context, fields,
                                             source.wkbType(), source.sourceCrs())
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, self.OUTPUT))
        for f in feats:
            out = QgsFeature(fields)
            out.setGeometry(f.geometry())
            idx = result['assignment'].get(f.id())
            out.setAttributes(f.attributes() + [idx, pool[idx] if idx is not None else None])
            sink.addFeature(out, QgsFeatureSink.Flag.FastInsert)
        if context.willLoadLayerOnCompletion(dest_id):
            context.layerToLoadOnCompletionDetails(dest_id).setPostProcessor(_StyleOutput.create(field, pool))
        verdict = tr('nessun vicino con lo stesso colore') if rep['conflicts'] == 0 else \
            tr('ATTENZIONE: {c} coppie di vicini hanno lo stesso colore: aumenta il numero di colori').format(c=rep['conflicts'])
        feedback.pushInfo(tr('Risultato: {v}; distanza minima tra vicini {d} (caso peggiore tra le visioni); '
                             '{u} colori usati; grado massimo {g}.').format(
            v=verdict, d=rep['worst_distance'], u=rep['colors_used'], g=rep['max_degree']))
        if rep['worst_distance'] is not None and rep['worst_distance'] < 0.04:
            feedback.reportError(tr('Alcuni vicini restano poco distinguibili: prova intensità "Media" o "Decisa" '
                                    'o più colori.'), fatalError=False)
        feedback.setProgress(100)
        return {self.OUTPUT: dest_id, 'CONFLICTS': rep['conflicts'],
                'WORST_DISTANCE': rep['worst_distance'] or 0.0, 'COLORS_USED': rep['colors_used']}


class EnviroStyleProvider(QgsProcessingProvider):
    def id(self):
        return 'envirostyle'

    def name(self):
        return 'EnviroStyle'

    def icon(self):
        return QIcon(ICON)

    def loadAlgorithms(self):
        self.addAlgorithm(AdjacencyColorAlgorithm())
