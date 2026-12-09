# Layer Doctor — EnviroStyle Studio v1.0.3

This feature is integrated into the original EnviroStyle Studio plugin, not installed separately. It adds a **Layer Doctor · Qualità dei dati / Data Quality** action in **Tutte le funzioni / All features → Controlli / Checks**, in the existing Studio **Controlli / Checks** panel, and in the QGIS **Plugins → EnviroStyle** menu.

## Workflow

1. Open EnviroStyle Studio, select **Tutte le funzioni → Controlli → Layer Doctor**.
2. The Studio window hides (without closing or losing its palette state) and a dock opens alongside QGIS's map. Use the prominent **← Torna a EnviroStyle Studio** button to return with one click; closing the dock also returns to Studio.
3. Choose whole project or active layer. Configure line terminal gap search radius (metres) and the maximum features sampled per vector layer (default 2,000).
4. Click **Analizza dati / Analyze project**. You can cancel between layers; a single large layer may need to finish its ongoing check.
5. Select an issue to highlight it on the canvas, then use **Localizza / Locate** to centre on it. If offered, **Anteprima / Preview** displays a dashed overlay of an illustrative repair; this **never modifies a feature**.
6. Filter findings with **Important + field summaries / All findings / Review only**. Optional NULL fields are condensed into one informational row per layer, because NULL does not always mean an error. For attribute findings, use **Open attribute table** or **Fix values…** to open a separate, explicit wizard.
7. In **Fix values…**, choose one target field and a QGIS expression (e.g. `0`, `'Confirmed text'`, or `"other_field"`). Preview the proposed values, then explicitly confirm. Only NULL cells change, maximum 5,000 features; to work with larger layers, select a subset in QGIS first. The plugin places changes in a **reversible QGIS edit buffer**, never saves them. Review, save or discard in QGIS as you normally would.
8. Export a JSON report if desired. Neither a scan nor a preview edits any layer.

The original **Map Doctor** remains available for cartographic contrast and colour-adjacency diagnostics. Layer Doctor is specifically about **underlying data quality**, not map styling.

## Checks included

- **Any layer**: invalid/unavailable datasource and invalid CRS where spatial CRS is applicable.
- **Point layers**: close or coincident features (default within 0.2 m, informational), exact duplicate geometries and missing geometry.
- **Line layers**: valid GEOS geometry, exact duplicates, zero-length lines and candidate gaps between outward-facing line endpoints in a local UTM CRS (default within 2 m). This is an alignment-based *heuristic*, not a network topology proof.
- **Polygon layers**: GEOS geometry validity, exact duplicates and possible **enclosed holes** within the union of up to 400 complete polygon features. It does **not** locate open boundary coverage gaps or enforce a known reference coverage area.
- **Attribute tables**: same-value rows, constrained required-field nulls where available, and one condensed summary per layer of optional fields with over 50% missing values in the checked sample. Optional NULL values are informational, not automatically errors. Tables without geometry do not need a CRS.
- **Local GDAL-backed rasters**: approximate enclosed NoData regions sampled on a 96 × 96 grid; no pixel-perfect assessment of a large raster, and no change to cell values. Remote/virtual layers are not sampled and receive a notice.
- **Unsupported layer types**: only general source/CRS checks, with explicit limitations.

The initial scan processes **the first N features returned by each provider**, not a statistically representative sample. Results include **Partial scan** warnings when the feature limit is reached before the full provider feature count. Results are potential problems requiring GIS judgement; cul-de-sacs, river sources, lakes, empty attribute fields and raster NoData can all be valid by design.

## Safety and compatibility

Scans, geometry overlays and preview remain read-only. The guided attribute correction wizard can call `startEditing`, `beginEditCommand` and `changeAttributeValue` **only after explicit user confirmation**. It does not call `commitChanges()`. Corrections remain in QGIS's edit buffer and can be undone or discarded by the user. Raster pixels, geometries, map styles and the existing palette undo system are not changed. The JSON report is only written after the user selects its destination.

No network service, API key, AI inference, new pip package or QGIS Processing side effect is required. Standard-library helpers plus PyQGIS via `qgis.PyQt` are used. The existing plugin Processing provider is not changed.

This version is distributed with **experimental=False**. Source/unit/mocked lifecycle tests can be run without QGIS. Desktop testing on QGIS 3.44 and 4.x with real layers and both Qt bindings is still necessary to validate compatibility. The original GitHub Actions workflow and `scripts/check_qt6.py` were not part of the uploaded plugin ZIP, so their previous CI failures have not been independently fixed by this package.
