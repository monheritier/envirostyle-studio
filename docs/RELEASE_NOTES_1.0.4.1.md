# EnviroStyle Studio 1.0.4.1

**Make QGIS maps look professional in minutes, safely and offline, with Before/After and undo.**

## New in 1.0.4.1

- **English interface polish**: built-in Symbol Studio names and categories follow the interface language (e.g. "Main road", "Category: Transport"); your own symbol names are never changed. The legend title and the automatic Print Layout name are translated too.
- Italian: "Sanità" and "Viabilità principale" now carry their accents.

## New in 1.0.4

### Everything one click away
- **Home page "What would you like to do today?"** with six cards (Colours, Symbols, Data quality, Legend & web, Check, Share) and a section bar that is always visible. No feature is hidden in menus any more.
- **Suggestions for the selected layer**: the Studio shows what it can do for it, one click each. A **badge** on Data quality counts the problems found.
- **Quick guide** on first launch (four steps; reopen it from ⚙ Settings).

### Layer Doctor rebuilds your layer
- Now a section of the Studio window.
- **Missing values are rebuilt** from the layer itself, each with a confidence level (high / medium / low): geometric measures (area, length, perimeter, coordinates), values determined by another field (e.g. code → name), identifier sequences (12, 13… or P-001, P-002…), neighbouring features. Values with no evidence stay empty: nothing is invented.
- **Geometries are repaired**: invalid geometries made valid, line ends reconnected, zero-length lines and exact duplicates removed.
- **One click, your choice**: Layer Doctor always asks how to repair — **fix the layer** itself (GeoPackage backup → fixes → save) or create a **repaired GeoPackage copy loaded in the project**, in place of the layer (same name, style and position) or alongside it. Read-only layers offer only the copy. **Undo repair** puts everything back; with a copy the original file is never touched.
- **See what changed**: select a fix and the preview zooms to it with a callout showing the field and the value set; every fixed feature is outlined.

### Six languages
- Interface in **English, Italiano, Français, Español, Deutsch and Português**, following the QGIS language automatically (other languages: English). Override from ⚙ Settings → Language.

### Try it in one click
- **Open sample map** (*Plugins › EnviroStyle › Open sample map…*) loads a synthetic demo city and opens the Studio. The demo opens as a fresh copy, so the bundled files never change.

## Highlights from 1.0.3

- **Symbol Studio**: symbols for points, lines and polygons, with contextual suggestions, a personal library and shareable packs.
- **One-click whole-map harmony**: Before/After preview, apply, undo. Value maps such as risk R1-R4 are never recoloured automatically.
- **Native legends**: PNG, SVG or PDF, or an editable Print Layout legend.
- **WebGIS export**: QML, SLD for GeoServer, MapLibre, CSS and design tokens.

## Install

In QGIS: *Plugins › Manage and Install Plugins › Install from ZIP*, then pick `envirostyle_qgis-1.0.4.1.zip` from the assets below. Requires QGIS 3.34 or later, including 4.x.

Full history: [CHANGELOG.md](../CHANGELOG.md). GeoServer notes: [RELEASE_NOTES_1.0.3.md](RELEASE_NOTES_1.0.3.md).
