# EnviroStyle Studio

Curated basemap palettes for QGIS: perceptual colouring of neighbouring areas for qualitative maps, value maps protected, high-contrast variants and one palette shared by QGIS, GeoServer and the web.

Documentation, sample project and issue tracker: https://github.com/monheritier/envirostyle-studio

New here? Open **Plugins › EnviroStyle › Open sample map…** to try every feature on a synthetic demo city.

Author: Alessio Lerede · alessioleredework@gmail.com · GPL-3.0-or-later

### Interface language

The interface follows the QGIS language automatically: **English, Italiano, Français, Español, Deutsch and Português** are included, and any other QGIS language falls back to English. To choose a language independently of QGIS, open **⚙ Settings → Language / Lingua / Langue / Idioma / Sprache** in the Studio and pick one, or **Automatic (QGIS)**. The Studio window refreshes; previously applied styles remain unchanged. Everything works offline.

### Layer Doctor — automatic repair

Open **Plugins › EnviroStyle › Layer Doctor**, or the **Data quality** section of the Studio (also reachable from the home page card **Repair the data**). It is a section of the Studio window: pick the layer, press **Analyse layer**, then **Repair layer**.

- **Missing values are rebuilt** from the layer itself, each with a confidence level (high / medium / low): geometric measures (area, length, perimeter, coordinates, in any unit the column already uses); values determined by another field (e.g. municipality code → name); the next number for identifiers (12, 13… or P-001, P-002…); the most frequent value or distance-weighted mean of touching / nearest features. Values with no evidence stay empty and are listed: nothing is invented.
- **Geometries are repaired**: invalid geometries made valid (same type kept), line ends within the tolerance reconnected, zero-length lines and exact duplicates (same geometry and attributes) removed.
- **One click, safe**: a GeoPackage backup of the whole layer is written first, then all fixes are applied and saved. **Undo repair** puts back values, geometries and removed features. Before repairing you are always asked how: **fix the layer** itself, or create a repaired GeoPackage copy (saved next to the original file when possible) that **replaces the layer in the project** with the same name, style, labels and position, or is added alongside. Read-only sources (WFS, CSV, zipped files…) offer only the copy. With a copy the original file is never touched; **Undo repair** puts the original back.

Polygon holes, nearby points and missing CRS are listed as notes to check by hand: they are often intentional.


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
