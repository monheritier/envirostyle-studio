# EnviroStyle web package

Exported by EnviroStyle Studio for QGIS. Each layer is drawn down to a set
scale. The QGIS project, the SLD styles and the web legend all use that same
rule, so nothing needs to be written by hand.

| Folder / file | What it is |
|---|---|
| `sld/` | One SLD style per layer, **with the scale rules** (`MaxScaleDenominator`), for GeoServer |
| `qml/` | The same styles in QGIS format (lossless), for QGIS, QGIS Server and Lizmap |
| `legend/` | The web legend: `envirostyle-legend.js`, `envirostyle-legend.css`, `legend-data.js` (also as `legend.json`) |
| `demo.html` | Open it in a browser: a scale slider previews the legend |

## GeoServer

1. Publish each dataset as usual.
2. *Styles › Add a new style › Upload a style file*: pick the layer's `.sld`. Assign it as the layer's default style.
3. GeoServer now shows and hides the layer by scale on its own. Its WMS legend
   follows the map if you pass the scale:
   `…/wms?SERVICE=WMS&REQUEST=GetLegendGraphic&FORMAT=image/png&LAYER=ws:layer&SCALE=25000`

SLD is a shared standard, not QGIS itself. Simple symbols match exactly.
Expressions or custom SVG symbols may need a check in GeoServer.

## Web map: the legend that follows the zoom

Copy the `legend/` folder next to your page, then:

```html
<link rel="stylesheet" href="legend/envirostyle-legend.css">
<div id="legend"></div>
<script src="legend/legend-data.js"></script>
<script src="legend/envirostyle-legend.js"></script>
<script>
  EnviroStyleLegend.leaflet(map, 'legend');      // Leaflet
  // EnviroStyleLegend.openlayers(map, 'legend'); // OpenLayers
  // EnviroStyleLegend.maplibre(map, 'legend');   // MapLibre GL JS
</script>
```

Options are passed as the fourth argument. For example,
`EnviroStyleLegend.leaflet(map, 'legend', null, { hidden: 'dim' })` keeps hidden
layers greyed out and shows the scale where each one appears.

For any other map library, call `EnviroStyleLegend.create('legend').update(scale)`
whenever the scale changes.

`minzoom` in `legend.json` is the Leaflet/OpenLayers zoom where each layer
appears. For a MapLibre layer of your own, use `minzoom - 1`.

## QGIS Server and Lizmap

The rules are saved in the QGIS project itself. Publish the `.qgz` as usual and
the layers appear and disappear at the same scales. The `qml/` styles let you
reuse them in other projects.

---

# Pacchetto web EnviroStyle (italiano)

- **GeoServer**: carica lo `.sld` di ogni layer in *Stili › Aggiungi uno stile ›
  Carica un file di stile* e assegnalo al layer. Le regole di scala sono già
  dentro. La legenda WMS segue la mappa con `GetLegendGraphic` e `&SCALE=…`.
- **Mappa web** (Leaflet, OpenLayers, MapLibre): copia la cartella `legend/` e
  aggiungi le quattro righe dell'esempio sopra. La legenda mostra solo i layer
  visibili allo zoom corrente.
- **QGIS Server / Lizmap**: le regole sono salvate nel progetto `.qgz` e valgono
  così come sono.
- Apri `demo.html` nel browser per provare la legenda con il cursore della scala.
