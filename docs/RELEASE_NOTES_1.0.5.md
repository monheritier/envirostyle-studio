# EnviroStyle Studio 1.0.5

**Make QGIS maps look professional in minutes, safely and offline, with Before/After and undo.**

## New in 1.0.5 — map and legend, zoom by zoom

### Map and legend on one sheet
- The new **Legend** section shows the map and its legend together, in a live preview that is exactly what gets saved.
- A **complete sheet**: title, legend beside or below the map (or the legend alone), columns, light or dark background, print scale, **scale bar, north arrow** and a **data source** line saved in the project.
- **Save** one PNG, PDF or SVG file, **Copy** it into a document or e-mail, or **Open as print layout** to keep working in QGIS.
- With "Legend: only what is visible", the legend lists only the layers drawn at that scale.

### Visibility by zoom
- Choose from which scale each layer appears, or let **Suggest scales** do it: addresses and trees from 1:10 000, buildings and paths from 1:25 000, minor roads from 1:50 000, railways from 1:250 000; boundaries, monitoring stations and motorways always visible. **Restore** undoes everything.
- Saved as standard QGIS scale visibility, so it works the same in QGIS, print layouts, QGIS Server and Lizmap.

### The same rules on the web
- The **web package** (in **Web & sharing**) writes a folder with:
  - **SLD** styles with the scale rules, ready for **GeoServer**;
  - **QML** styles for QGIS and QGIS Server;
  - a small legend for **Leaflet, OpenLayers and MapLibre** that follows the zoom: out-of-scale layers are hidden or dimmed;
  - a demo page and a README with step-by-step instructions.
- No styling code to write: copy the folder and add a few lines to your web map.

### Also new
- **Accessibility Passport** as an A4 **PDF** (HTML and JSON still available), now fully in your interface language.
- Clearer home page: card texts wrap instead of being cut.
- **Railway** symbol in Symbol Studio, suggested automatically for railway, tram and metro layers.
- The Share section is now **Web & sharing**, grouped into *For the web* and *Palettes in QGIS and the team*.

## Highlights from 1.0.4

- **Home page "What would you like to do today?"** with every feature one click away, suggestions for the selected layer and a quick guide.
- **Layer Doctor** rebuilds missing values (each with a confidence level) and repairs geometries, with backup and undo.
- Interface in **English, Italiano, Français, Español, Deutsch and Português**; built-in symbol names and legend titles follow the interface language.
- **Open sample map** to try everything without your own data.

## Install

In QGIS: *Plugins › Manage and Install Plugins › Install from ZIP*, then pick `envirostyle_qgis-1.0.5.zip` from the assets below. Requires QGIS 3.34 or later, including 4.x.

Full history: [CHANGELOG.md](../CHANGELOG.md). GeoServer notes: [RELEASE_NOTES_1.0.3.md](RELEASE_NOTES_1.0.3.md).
