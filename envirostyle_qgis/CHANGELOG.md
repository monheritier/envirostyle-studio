# Changelog

## 1.0.4 — Try it in one click

- **Open sample map** in the EnviroStyle menu: loads a fresh copy of the synthetic demo city (districts, land use, river, roads, R1-R4 hydraulic risk) and opens the Studio. QGIS asks to save the current project first; the bundled demo is never modified.
- Clearer plugin description, tags ordered around cartography and symbology.
- Layer Doctor JSON reports now record the installed plugin version automatically.
- Maintenance: unused imports removed; CI lint now covers every plugin subpackage; release tests no longer hard-code version numbers.

## 1.0.3 — Design Studio

This release consolidates the Layer Doctor, Symbol Studio, guided automation, palette harmony and native legend/WebGIS export features into the first stable (non-experimental) release.

### Layer Doctor
- Integrated in EnviroStyle's checks and QGIS plugin menu, with project or active-layer scanning, geometry and attribute diagnostics, read-only overlays and JSON reports.
- Improved Back to Studio navigation, grouped optional-NULL findings, filtering and guided QGIS attribute corrections. Any edits require preview and confirmation, remain in QGIS's edit buffer, and are never automatically saved.

### Symbol Studio
- Geometry-aware gallery for points, lines and polygons; native QGIS symbol editor, personal library and portable creator packs.
- Suggestions based on layer name and fields, safe preview, synced active layer, simplified gallery with expandable advanced controls, creator defaults and imported-pack selection. Styles are only changed after explicit Apply; style backup/undo is preserved.

### Palette harmony, legends and WebGIS
- One-click whole-map harmony entry using the existing Before/After preview and reversible apply mechanism.
- Optional automatic palette-aware colour harmony for simple symbols, without altering geometry, sizing, dash pattern or multilevel QGIS-native symbols.
- Native QGIS renderer-based legend graphics (PNG/SVG/PDF when supported) bundled with QML styles, best-effort SLD exports, GeoServer instructions and compatibility warnings.
- Separate action for creating an editable QGIS Print Layout with native legend elements.



## 1.0.2 — Qt6 enum compatibility

- Use `Qgis.GeometryType.Point/Line/Polygon` for layer geometry checks on QGIS 3.34+ and 4.x.
- Use `Qgis.ShaderInterpolationMethod.Linear` on QGIS 3.38+ / 4.x, falling back to `QgsColorRampShader.Type.Interpolated` on QGIS 3.34–3.36.
- Resolve the 18 unscoped-enum warnings reported by the QGIS plugin repository Qt6 checker.
- No changes to color palettes, data handling, user interface, or existing styling behavior.
- This is still an experimental release; PyQGIS desktop testing is required.

## 1.0.1 — Language support

- English and Italian interface selectable from **All features / Tutte le funzioni → Language / Lingua**.
- Language follows QGIS by default, with a persistent manual override.
- Fixed locale detection and translated previously hardcoded Italian controls, descriptions, and warnings.
- Retains map styling and Undo history when switching language.

## 1.0.0 - First public release, consolidated cartographic edition (experimental)

The first public release consolidated the original cartographic palette and export tools.

- **Ten original, reproducible basemap palettes**: Litorale, Pietra calcarea, Uliveto, Delta, Nebbia urbana, Reti e mobilita, Inchiostro, Sicura per tutti, Base per il rischio, and Notte. Unverified screenshot-based palettes are NOT distributed.
- Four additional designs: **Inchiostro** (strong contrast in key strokes), **Sicura per tutti** (designed using indicative colour-vision simulations), **Base per il rischio** (quiet background for hazard/risk maps), and **Notte** (dark cartography).
- Cartographic finishing: **0.1 mm building outlines**, adjusted for dark backgrounds and optional 3:1 high-contrast outlines.
- **Scale-aware styling** for roads, water and points; building outlines from 1:20,000 inwards; building footprint visibility from 1:75,000 inwards. It never overrides a layer's existing scale constraints; these features are user-switchable.
- Data-defined cartographic rules created by EnviroStyle are identifiable, safely replaced on previews and do not block later makeovers.
- High-contrast outline generation also supports dark map backgrounds. The accent in Reti e mobilita was darkened to improve contrast.
- Single responsive QGIS window: Describe / Choose a palette / From photo, one layer or whole map, real Before/After, apply and undo.
- Perceptual colouring for neighbouring polygons in **qualitative** maps, also as a Processing algorithm; protection and explicit consent for quantitative or uncertain maps, including selected-feature inputs.
- Accessibility Passport for actual map adjacencies, palette editor with live preliminary checks, and high-contrast palette variants. These are **not** accessibility certificates.
- Style Manager integration, native QGIS XML/QML and Resource Sharing exports, DTCG/CSS/SLD/MapLibre/GPL tokens and drift checks.
- Off-by-default Lab: optional local Ollama and optional online catalogue; no cloud dependency for primary functionality.
- Pure-Python tests, PyQGIS integration suite, palette provenance and palette audit report. **QGIS desktop tests are still required before declaring the build stable**.
