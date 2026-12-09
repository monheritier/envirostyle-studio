# EnviroStyle Studio

Curated basemap palettes for QGIS: perceptual colouring of neighbouring areas for qualitative maps, value maps protected, high-contrast variants and one palette shared by QGIS, GeoServer and the web.

Documentation, sample project and issue tracker: https://github.com/monheritier/envirostyle-studio

New here? Open **Plugins › EnviroStyle › Open sample map…** to try every feature on a synthetic demo city.

Author: Alessio Lerede · alessioleredework@gmail.com · GPL-3.0-or-later

### Interface language

The interface follows the QGIS language by default (Italian or English). To change it independently, open **All features → Language / Lingua** and choose **English**, **Italiano**, or **Automatic (QGIS)**. The studio window will refresh; previously applied styles remain unchanged.

### Layer Doctor — data quality

Open **EnviroStyle Studio → Tutte le funzioni / All features → Controlli / Checks → Layer Doctor**, or the same action in QGIS **Plugins → EnviroStyle**. The existing Studio checks panel also has a prominent Layer Doctor button. This opens a QGIS map-side panel with a prominent **← Back to EnviroStyle Studio** button; the Studio window is only hidden, never discarded.

Choose **Whole project** or **Active layer**, a line gap search radius in metres, and a maximum number of sampled vector features; click **Analyze**. Findings are advisory and include manually verified gap candidates, invalid or duplicated geometries, polygon enclosed empty areas, suspicious point proximity, missing CRS, table nulls and an indicative local raster NoData scan. Click any finding to highlight the problem; **Locate** recentres the QGIS canvas and **Preview** adds only a temporary illustration. **Export report** saves JSON to a user-chosen location. Scanning and previews never edit layers. Optional confirmed corrections to missing attribute values are put in the QGIS edit buffer without saving, and can be undone or discarded by the user.

Please note: line gaps are heuristics, not definitive missing segments; polygon holes can be intentional (lakes, parks, exclusions); raster scans use a coarse overview. A default scan samples at most 2,000 features per vector layer and checks small polygon groups. A partial scan is explicitly reported. For large networks, run a specialist validation on a data copy. This version does not contain GeoAI models; GeoAI remains planned separately.


**Guided null corrections:** optional missing fields are grouped per layer (not dozens of alerts). On editable vector layers, use **Open attribute table** or **Fix values…** to select a field and QGIS expression, preview every NULL replacement and explicitly confirm. The changes stay unsaved in QGIS; use its own Save/Undo/Discard controls. See `docs/LAYER_DOCTOR.md` for limitations and safety details.


### Universal Symbol Studio - point, line and polygon styling

Inside the EXISTING EnviroStyle Studio: **Tutte le funzioni -> Simbologia -> Symbol Studio**.
The active QGIS layer is followed automatically by default (can be disabled in
**Strumenti**). A geometry-aware preset is preselected and explained; the
existing right-hand preview updates without editing the live layer. Click the
shared **Applica simbolo** button only if you approve the result. Advanced
editor, personal library and EnviroStyle Pack actions are tucked into
expandable sections to keep the menu uncluttered. Styles are backed up and
undoable. See `docs/SYMBOL_STUDIO.md`. The paid marketplace is not implemented.


### v1.0.3: automatic color harmony and native legend

Choose a palette, then use **Armonizza tutta la mappa** to preview a coherent map across eligible layers. Select **Symbol Studio** to automatically preview harmonized point, line or polygon presets; only explicit **Applica simbolo** changes the QGIS layer. Complex QGIS-native symbols retain their original multilevel definitions.

**Esporta legenda + WebGIS…** on the Palette screen builds an export from actual QGIS layer renderer legend entries. The ZIP contains `legend.png`, `legend.svg`, `legend.pdf` (for formats successfully rendered), layer QMLs, best-effort SLDs, `manifest.json`, and GeoServer publishing instructions. The static legend graphics are not a GeoServer style: publish the matching SLD with the dataset on GeoServer and use WMS `GetLegendGraphic` for a server-side dynamic legend. Use **Tutte le funzioni → Installa e condividi → Crea legenda QGIS editabile nel progetto** for an editable Print Layout.

**Important:** QGIS-to-SLD export cannot guarantee exact rendering of every advanced QGIS symbol, expression or custom SVG in GeoServer. Test visually on your target GeoServer. No geometries, features or credentials are exported or uploaded by EnviroStyle. If the project already includes remote WMS layers, native QGIS rendering may request their existing legend graphics from the server.
