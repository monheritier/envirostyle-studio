# EnviroStyle Studio 1.0.6

**Make QGIS maps look professional in minutes, safely and offline, with Before/After and undo.**

## New in 1.0.6 — colours that understand your data

### Thematic layers, coloured by what they mean
- **Symbol Studio › Colours by category** recognises the theme of a field and gives each value a fitting colour: WFD water status, water bodies, contaminated sites, environmental risk, energy, power lines, CORINE, noise zoning, planning zones, protected areas, air quality, seismic zones, landslides, lithology, utility networks, waste, monitoring stations, Seveso sites, wells, building energy class and land take.
- Normative classes keep their required hues (e.g. WFD high = blue, bad = red); the rest follows your palette.
- **Themes it has never seen are understood from their values**, offline and without any model: woodland, farmland, water, built-up, danger, safe…; levels in five languages ("Very strong" after "Strong", "Class III", "R2"); uncertain states such as "Suspected contamination" are drawn dashed.
- Optional: **Interpret with local AI** (an Ollama model on your computer). Colours and legend are still built by EnviroStyle from the real values.

### Roads by road type
- Motorways, trunk and primary roads, local streets, pedestrian and historic streets (dotted), cycleways, paths and tracks, each with its own width and colour from the palette.
- Widths follow the zoom; minor roads appear only when you zoom in; tunnels are dashed.
- **Railways** in the Map Makeover get a thin dashed line instead of a thick road line.

### Palette Harmony Builder
- **Build from a colour**: one Main colour gives an Accent rotated by the golden angle (137.5°), a Light and a Dark, with guaranteed contrast (Dark on Light ≥ 7:1, Accent on Light ≥ 3:1).
- They become map roles that stay distinguishable for colour-blind readers.
- Also offered for palettes **from a photo**, **from a HEX colour** and **from a description**.

### Also new
- **Data quality**: optional fields are no longer counted as missing values, including OpenStreetMap and Overture tags that are filled for most features but not all (name, maxspeed, bridge, num_floors…).
- **Legend**: readable role names and layer names you can edit, also used by the web legend.
- **Web package**: gradients and textures fall back to a simple fill of the same colour instead of being dropped.
- **Map Doctor**: no more false "water similar to buildings" with gradient water.
- **Cleaner Studio**: every feature in one place — no repeated tool row, settings menu with settings only, legends only in the Legend section, a **Palette ▸** button in Colours.
- A small **Buy me a coffee** link (PayPal) at the bottom of every page.

## Install

In QGIS: *Plugins › Manage and Install Plugins › Install from ZIP*, then pick `envirostyle_qgis-1.0.6.zip` from the assets below. Requires QGIS 3.34 or later, including 4.x.

Full history: [CHANGELOG.md](../CHANGELOG.md). Previous release: [RELEASE_NOTES_1.0.5.md](RELEASE_NOTES_1.0.5.md).
