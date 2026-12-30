# EnviroStyle Studio

**Make QGIS maps look professional in minutes — safely, offline, with Before/After and undo.**

A QGIS plugin for the whole path from raw layers to a published map: colours, symbols, data repair, a print sheet with its legend, and the same scale rules on the web.

QGIS 3.34 or later, including 3.44 (the final 3.x LTR) and 4.x · Windows, Linux, macOS · English, Italiano, Français, Español, Deutsch, Português · GPL-3.0-or-later · [Italiano](README.it.md)

[![Buy me a coffee with PayPal](https://img.shields.io/badge/PayPal-buy%20me%20a%20coffee-0070BA?logo=paypal&logoColor=white)](https://paypal.me/alessiolerede)

> **Highlights** (every release is listed in the [changelog](CHANGELOG.md)):
>
> - **New: the EnviroStyle assistant.** Optional, our own model, it runs on your computer: you download it on request, it reads layer names *and attribute tables* (a layer called `tavola_12` whose `landuse` says `grass` is a green space) and understands written requests such as "keep the green spaces green, don't categorise them". **It learns from you**: it remembers the corrections you make in the analyses and what you meant by your own words. Everything it learned stays on your computer, reads as one line and can be forgotten; if you wish, you can send it yourself to improve the next version.
> - **Suggested colours**, from the *Home*: EnviroStyle reads the whole map and proposes a palette, previewed Before/After and undone in one click.
> - **An atlas from your map**: the sheets are proposed, you keep, edit and reorder them, then save one PDF.
> - **Green stays green and water stays blue**, whatever the palette (a lilac palette no longer paints parks purple). Tick *Original palette colours* to use the palette as it is.
> - **Map Critic** judges the proposed map as a reader sees it (colour-blind readers, roads fading into areas, unreadable labels, too dense when zoomed out) and offers style-only fixes you can preview.
> - **Palettes**: flag palettes and combinations, colours of the year and of the day, Fibonacci palettes, and one palette shared by QGIS, GeoServer and the web.
> - **Installing palettes in QGIS** adds an optional *EnviroStyle* tag to the Style Manager items: you are asked, and the choice is remembered.
> - Value maps stay protected and nothing leaves your computer unless you export it.

*All screenshots are the plugin itself, running in QGIS 4.2 on OpenStreetMap data of Vienna (© OpenStreetMap contributors) and on the bundled sample project.*

## One window, everything one click away

Open *Plugins › EnviroStyle › EnviroStyle Studio*. Your map is always in sight on the right, and the work goes in three steps: **1 Style**, **2 Check**, **3 Publish**, each with its own tools. Hide a layer or click it on the map to change its colour; if you don't know where something is, write it in the **Ask** bar. **Start with the suggested colours** is the shortest way: it reads the map and proposes a palette.

![Studio home page](docs/images/studio_home.png)

## Colours for the whole map

Pick *Whole map*, then a palette: thirteen original basemap palettes, filtered by sector, each thumbnail rendered **on your own map**. You can also **describe** the map in a few words or extract colours **from a photo** (on your computer, nothing is uploaded). **Before and after** are always there, under one slider; then **Apply to map**; **Restore style** undoes it.

![Whole-map palette preview on Vienna](docs/images/studio_colours.png)

**Describe the map** understands a theme, a mood or colours ("historic centre", "city at night", "blue and gold"), says what it understood and proposes three palettes on your map.

![Describe the map: three proposals for "historic centre"](docs/images/studio_describe.png)

### Analyses, prepared by the assistant

With the assistant on, **Analyses** recognises your layers and proposes what the map can tell: **building density**, **age of the buildings**, **green and water**, **mobility**, **urban potential**. One subject takes colour, everything else goes grey. The page says which layer was used for what, and which data the missing analyses would need. **Something does not add up?** Write it (“the trails are cycle paths”, “high above 40 %”, “leave the parks out”) or choose what a layer is from the menu beside its name: the assistant corrects the preview, says what it changed and can take it back. Your tables are not touched, and **Restore style** undoes it.

![Analyses proposed by the assistant on Vienna](docs/images/studio_analysis.png)

### A whole palette from one colour

In the palette editor, **Build from one colour**: a Main colour gives an Accent rotated by the golden angle (137.5°), a Light and a Dark, computed in Oklch with guaranteed contrast (Dark on Light ≥ 7:1, Accent on Light ≥ 3:1). **Use for the map roles** turns them into background, water, green, built-up, accent and roads that stay distinguishable for colour-blind readers. Palettes from a photo, a HEX colour or a description also offer their harmony.

![Palette Harmony Builder](docs/images/palette_harmony.png)

Value maps (risk R1-R4, hazard, temperature, ordered classes) are recognised and never recoloured automatically: see [Value maps are protected](#value-maps-are-protected).

## Symbols

**Symbol Studio** suggests a symbol from the layer name and geometry (here the new **Railway** symbol for the `rail` layer), with a personal library and shareable packs. Colours follow the chosen palette.

![Symbol Studio suggesting the railway symbol](docs/images/studio_symbols.png)

### Roads by road type

For a road network, **Style by road type** reads the type field (OSM `highway`/`class`, or Italian names such as *autostrada*, *statale*, *comunale*) and gives each type its width and colour from the palette: motorways, main roads, local streets, pedestrian and historic streets (dotted), cycleways, paths. Widths follow the zoom and minor roads appear only when you zoom in.

![Roads of Vienna styled by road type](docs/images/studio_roads.png)

### Colours by category, for any theme

**Colours by category** recognises the theme of a field and colours each value accordingly: WFD water status, contaminated sites, environmental risk, energy, power lines, CORINE, noise, planning zones, protected areas, air quality, seismic zones, landslides, lithology, utility networks, waste, monitoring stations, Seveso sites, wells, energy class, land take. Normative classes keep their required hues. A theme it has never seen is **understood from its values**, offline: here a land-use field (residential, commercial, industrial, park, services) on the sample project. Optionally, *Interpret with local AI* asks an Ollama model on your computer.

![Land use coloured from its values](docs/images/studio_theme.png)

## Repair the data

**Layer Doctor** rebuilds missing values from the layer itself — geometry, related fields, identifier sequences, neighbouring features — each with a confidence level, and repairs invalid geometries and broken line ends. Select a row to see the feature on the map. **Repair layer** writes a GeoPackage backup first; **Undo repair** puts everything back. Values with no evidence stay empty: nothing is invented.

![Data quality on a layer of the sample project with six values removed](docs/images/studio_quality.png)

## Map and legend on one sheet

The **Map and legend** tool shows the map with its legend exactly as it will be saved: title, legend beside or below the map (or alone), columns, light or dark background, print scale, grid, **scale bar, north arrow** and a **data source** line kept in the project. **Save** one PNG, PDF or SVG, or use **More** to copy it into a document or open it as a QGIS layout.

![Map and legend sheet](docs/images/studio_legend.png)

### An atlas from your map

**Atlas** reads the whole map and proposes the sheets, each with its reason: cover, map and legend, one sheet per theme, close-ups where features pile up, the exploded layers, numbers and sources. Tick, reorder and edit them one by one; choose format (A3, A4, 16:9), look, font and grid. The result is one PDF or an editable layout.

![Atlas: the proposed sheets and the close-up on the buildings](docs/images/studio_atlas.png)

### Visibility by zoom

Choose from which scale each layer is drawn, or press **Suggest scales**: addresses and trees from 1:10 000, buildings and paths from 1:25 000, minor roads from 1:50 000, railways from 1:250 000; boundaries, monitoring stations and motorways always visible. The rules are standard QGIS scale visibility, saved in the project: they work in QGIS, print layouts, QGIS Server and Lizmap, and the legend lists only what is drawn. **Restore** undoes them.

![Visibility by zoom](docs/images/studio_zoom.png)

### The same rules on the web

**Web & sharing › Web package** writes a folder with SLD styles that carry the scale rules (ready for **GeoServer**), QML styles, and a small legend for **Leaflet, OpenLayers and MapLibre** that follows the zoom. The demo page in the package shows it: at 1:21 000 every layer is listed, at 1:166 000 only what is still drawn.

![The web legend at two scales](docs/images/web_legend.png)

Copy the folder next to your web map and add a few lines (instructions in the package README):

```html
<link rel="stylesheet" href="legend/envirostyle-legend.css">
<div id="legend"></div>
<script src="legend/legend-data.js"></script>
<script src="legend/envirostyle-legend.js"></script>
<script>EnviroStyleLegend.leaflet(map, 'legend');   // or .openlayers(map, 'legend') / .maplibre(map, 'legend')</script>
```

## Check and share

| Check | Web & sharing | Create |
|---|---|---|
| **Accessibility Passport**: PDF (or HTML/JSON) on contrast, outlines and areas that really touch | **Web package**: SLD with scales, QML, legend that follows the zoom | **New palette**: editor with live contrast and colour-vision preview |
| **Colour vision**: simulated protan, deutan, tritan | **Design tokens**: JSON, CSS, SLD, MapLibre, GPL | **Edit**: modify or duplicate a palette |
| **Adjacency**: which categories really touch | **In QGIS** and **to the team**: Style Manager, Resource Sharing repository | **From tokens**: import your organisation's colours |

## Colour neighbouring areas (qualitative maps)

![Neighbouring areas: Vienna districts, no two neighbours share a colour](docs/images/studio_neighbours.png)

Select a **polygon layer** and the contextual action **Colour neighbouring areas** appears; it does not appear for lines, points or rasters.
- **What happens:** every area receives a palette colour different from its neighbours, with an immediate preview.
- **What Apply creates:** a new layer, saved as a GeoPackage next to the project. The source data are not modified.
- **Undoing:** *Restore* removes the new layer and asks whether to keep or delete the file.
- **In batch:** the same engine is available in *Processing › EnviroStyle › Cartography*, for models and batch runs.

**How it relates to QGIS.** QGIS already ships the native **Topological coloring** algorithm, which assigns colour *indices* so that adjacent polygons differ. EnviroStyle adds:
- real colours from curated palettes;
- a choice that maximises the perceptual (Oklab) distance between neighbours;
- an indicative check under simulated protanopia, deuteranopia and tritanopia. This is a design aid, not a clinical validation.

How it works: DSatur colouring. When very few colours are available, it adds Kempe-chain swaps and, as a last resort, a time-limited tabu search. The result always reports remaining conflicts and the weakest neighbouring pair. Measured on Voronoi polygons: 20,000 areas take about 3 s with 6 colours and about 14 s with 4, with no same-colour neighbours.

### Value maps are protected

Recolouring areas only makes sense when colours carry no value. Before any recolouring, EnviroStyle checks whether a layer's colours encode a value: risk, hazard, temperature, concentrations, density, elevation, or ordered classes such as R1-R4 or high/medium/low.

The check uses deterministic rules:
- the renderer type;
- the names of the layer and its fields;
- the values of the classification field;
- for data without a style (Processing sources, files), any field holding ordered classes.

| Verdict | Studio | Whole map | Processing |
|---|---|---|---|
| Quantitative | action blocked, reason shown; "distinguishable neighbours" disabled | layer left unchanged and listed | stops unless explicitly confirmed |
| Uncertain | asks for confirmation | layer left unchanged | stops unless explicitly confirmed |
| Qualitative | available | recoloured with the palette | runs |

The Processing check also covers "selected features only" and file inputs. With the optional local AI (Lab), a local model can only make the verdict **more cautious**, never less.

## High contrast and accessibility

Every palette has an automatic **high-contrast twin**. Basemap fills stay quiet, but each area gets an outline of at least 3:1 against both background and fill, and roads are darkened. This follows WCAG 2.2 SC 1.4.11, which concerns the boundary of graphical objects.

The **Accessibility Passport** checks colour separability only on the pairs that really touch on the map, inside a layer and between layers. Each pair is judged on the worst case across typical and simulated colour vision.

All checks are **preliminary**. They read symbol colours, not rendered pixels, and they do not certify WCAG, EN 301 549 or AgID conformance. Labels, legends, stroke widths, alternative text and user testing remain the author's job. See [docs/ACCESSIBILITY.md](envirostyle_qgis/docs/ACCESSIBILITY.md).

## Keep QGIS and WebGIS aligned

- **Export** a palette as W3C DTCG design tokens, CSS custom properties, OGC SLD 1.0 for GeoServer, a MapLibre style, a GIMP/QGIS `.gpl` palette, or QML styles per role.
- **Import** your organisation's tokens (DTCG `$value`, Style Dictionary `value`, CSS variables; role names in Italian or English).
- **Check drift**: load a published SLD or MapLibre style and get a report matching every colour to the nearest token. It reads MapLibre expressions, `rgb()`, `hsl()` and `#rgb`.

To convert complete QGIS styles to SLD/MapLibre, use [GeoCat Bridge](https://plugins.qgis.org/plugins/geocatbridge/), then check the result here.

## Share palettes with colleagues

- **Install in QGIS**: fill and line symbols plus colour ramps go into the Style Manager, tagged `EnviroStyle`, and the palette appears in every colour button. Colleagues can use them without the plugin.
- **QGIS style XML**: import it through *Style Manager › Import/Export*.
- **Resource Sharing repository**: `metadata.ini`, symbols, preview and licence. Push the folder to GitHub or GitLab; colleagues add it in *Plugins › Resource Sharing › Settings* and receive updates with *Reload*. The published Resource Sharing plugin currently declares QGIS 3.x only, so this route is **not verified on QGIS 4**. Colleagues on QGIS 4 can use the style XML, or the QGIS Hub plugin (QGIS 4 compatible) to download styles published on the QGIS Hub.

The palette editor uses QGIS colour buttons and shows contrast, the suggested 3:1 outline and the colour-vision simulation while you edit. User palettes are stored in `~/.envirostyle/`, never inside the plugin.

## Palettes and provenance

The public package contains **thirteen original palettes**: Litorale, Pietra calcarea, Uliveto, Delta, Nebbia urbana, Reti e mobilità, Inchiostro, Sicura per tutti, Base per il rischio, Notte, Carta e corallo, Salvia e lavanda, Grigio bugiardo. The audit of every palette is in [docs/PALETTE_AUDIT.md](docs/PALETTE_AUDIT.md).

**Cartographic finishing** (on by default, both switchable): thin 0.1 mm building outlines, and scale-aware styles (line and symbol widths follow the map scale, building outlines from 1:20,000, footprints visible from 1:75,000).
- **How they are made:** every colour is computed from explicit Oklch rules in [`scripts/design_original_palettes.py`](scripts/design_original_palettes.py).
- **How they are checked:** roads ≥ 3:1, and roles that usually touch distinguishable under simulated colour vision.
- **The rule:** palettes whose provenance or rights are not confirmed are not published. See [docs/PALETTE_PROVENANCE.md](docs/PALETTE_PROVENANCE.md).

## Sample project

[`sample_data/envirostyle_demo.qgs`](sample_data/) is a fully synthetic city: districts, land use, a river, roads and an R1-R4 hydraulic risk layer. Open it to try every feature. In QGIS, the quickest way is *Plugins › EnviroStyle › Open sample map…*: it opens a fresh copy, so the bundled demo is never modified. Regenerate it with `python scripts/make_sample_data.py` using QGIS' Python.

## Privacy

Everything runs locally and offline. Photos are processed on your computer and never uploaded. The two optional Lab features are off by default:
- **Local AI:** Ollama on `127.0.0.1`, installed separately by you. Only layer names, field names and up to 20 class values are sent.
- **Online catalogue:** an HTTPS palette catalogue with SHA-256 verification, opt-in.

All HTTP goes through QGIS' network stack.

## What it never does

It never modifies source data, geometries, attribute values, classification values, numeric breaks or raster pixels. Palettes are design palettes for basemaps, not scientific scales.

## Development

```
envirostyle_qgis/   the plugin (envirostyle/ is a pure-Python library, no QGIS needed)
tests/              pytest: test_pure.py (any Python) + test_qgis.py (QGIS Python)
scripts/            translations, sample data, packaging
sample_data/        synthetic demo project
```

- Pure library tests: `python -m pytest tests/test_pure.py`
- Full suite with QGIS' Python: `QT_QPA_PLATFORM=offscreen python -m pytest tests/`
- Translations: `python scripts/update_translations.py` (needs `lrelease`). Source strings are Italian; English ships in `i18n/`.
- Plugin ZIP for the QGIS repository: `python scripts/package_plugin.py` writes `dist/envirostyle_qgis-<version>.zip`. The ZIP has no tests, caches or hidden files. The build refuses placeholders in the metadata and palettes without confirmed rights.
- Checks run in CI and before upload: `pyflakes`; `bandit -r envirostyle_qgis` (the plugin repository scans uploads); `python scripts/check_qt6.py`, which resolves every Qt name used against PyQt6.
- CI: [`.github/workflows/tests.yml`](.github/workflows/tests.yml) runs the library tests plus the full PyQGIS suite in QGIS 3.44 and 4.2 containers.
- Desktop acceptance: open `sample_data/envirostyle_demo.qgs` in QGIS desktop and run [`scripts/desktop_smoke_test.py`](scripts/desktop_smoke_test.py) from the Python console. It writes a report and screenshots next to the project.

## Author and licence

Alessio Lerede · alessioleredework@gmail.com · [Issues](https://github.com/monheritier/envirostyle-studio/issues)

EnviroStyle is free. If it saves you time, you can [buy me a coffee with PayPal](https://paypal.me/alessiolerede) — even 1 € helps keep it going.

GPL-3.0-or-later. The bundled palettes are original design palettes for basemaps, not scientific scales. Accessibility references are listed in [PUBLIC_SOURCES.md](envirostyle_qgis/docs/PUBLIC_SOURCES.md) and do not endorse this plugin.

### Interface language

The interface follows the QGIS language automatically: **English, Italiano, Français, Español, Deutsch and Português** are included, and any other QGIS language falls back to English. To choose a language independently of QGIS, open **⚙ Settings → Language / Lingua / Langue / Idioma / Sprache** in the Studio and pick one, or **Automatic (QGIS)**. The Studio window refreshes; previously applied styles remain unchanged. Everything works offline.
