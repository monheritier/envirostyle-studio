# EnviroStyle Studio v1.0.3 — QA and install notes

This release consolidates the previous development snapshot into v1.0.3, including Layer Doctor, Symbol Studio, Palette Studio, colour harmony, legend exports and the original design tools. The plugin identifier remains **envirostyle_qgis**; it is **not** an additional plugin.

## New UI actions

- **Palette Studio → Armonizza tutta la mappa**: enters the existing whole-map preview. Preview is read-only. Source styles change only via the existing **Applica alla mappa** button and reversible transaction.
- **Symbol Studio → Armonia automatica con la palette scelta**: checked by default. Simple preset colors follow the current palette; size, pattern and shape are preserved. QGIS native multilevel symbols are protected against lossy recoloring. Original layer changes only after user explicitly applies.
- **Palette Studio → Esporta legenda + WebGIS…**: creates a ZIP from currently **applied** QGIS layer renderers, not staged palette preview. Contains native legend graphics PNG/SVG/PDF when each export succeeds, plus QML, best-effort SLD, palette manifest and GeoServer instructions.
- **Tutte le funzioni → Installa e condividi → Crea legenda QGIS editabile nel progetto**: deliberately adds an editable native QGIS Print Layout; the normal ZIP export does **not** add a layout or change project styles.

## GeoServer limitations

- GeoServer does not interpret a standalone QGIS Print Layout as a map style. Import **SLD** for the relevant layer and use GeoServer WMS `GetLegendGraphic` to retrieve a dynamic server legend. Keep the included PNG/SVG/PDF for static legend display and print.
- Complex QGIS-native symbols, custom SVG, nested rules, expression-based rendering or raster processing can export imperfectly to SLD. Always compare QGIS vs GeoServer visually and check `manifest.json` warnings.
- EnviroStyle does not upload data to a remote server. Rendering an already-connected remote WMS layer can trigger QGIS's ordinary WMS legend request.

## Verification

- Pure-Python and simulated PyQGIS tests, static Python compilation and ZIP/metadata checks: see validation at the end of the accompanying GitHub guide.
- Original plugin structure retained, including earlier functions and resources.
- The plugin is deliberately published in the ZIP with `experimental=False`; this does not certify QGIS desktop or GeoServer interoperability.

## Not yet tested here

- Actual Qt/QGIS Desktop GUI behavior and final appearance.
- QGIS 3.34, 3.44 or 4.x runtime paths, real SVG/PDF/PNG QGIS rendering, server-side GeoServer SLD parity, and upstream GitHub Actions CI.

## Acceptance checklist for QGIS Desktop

1. Install the plugin ZIP under Plugins → Manage and Install Plugins → Install from ZIP.
2. Open Studio; choose a palette; choose “Armonizza tutta la mappa”: check that preview changes, live layers do not until **Applica alla mappa**, and undo works.
3. Open Symbol Studio for a rivers layer, then roads, buildings and hospitals; palette colors should match the mapped roles. Turn off harmony and check the original symbol colors return.
4. Test advanced creator symbols with QGIS XML: they must not lose shape layers, custom SVGs or size.
5. Apply styles to test layers. Export legend/WebGIS bundle and verify PNG, SVG, PDF, QML, SLD per layer where supported.
6. Import the SLD in GeoServer in a test workspace, assign it to the published layer, validate map rendering, and confirm WMS GetLegendGraphic. Check against the QGIS print legend.
7. Create native QGIS editable legend layout with the secondary menu; test opening in Layout Designer and save/reopen project.
8. Confirm all previous Palette Studio, Layer Doctor and creator Pack commands still work.
9. Run GitHub Actions (including Qt6) against the full repository; this ZIP does not contain repo workflows.

## Release numbering

This 1.0.3 archive incorporates features built during intermediate development snapshots. It is not a new feature rewrite and does not include the planned marketplace or a template-based Layout Studio.
