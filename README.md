# EnviroStyle Studio

**Make QGIS maps look professional in minutes — safely, offline, with Before/After and undo.**

> **New in 1.0.5:** the **Legend** section puts map and legend on one sheet, sets which layers appear at which zoom, and exports a web package where the legend follows the zoom in GeoServer, Leaflet, OpenLayers and MapLibre.
>
> **New in 1.0.3:** **Layer Doctor** data-quality checks with guided fixes · **Symbol Studio** for points, lines and polygons with suggestions, library and shareable packs · **one-click whole-map harmony** · native **legends** (PNG/SVG/PDF or editable Print Layout) · **QML/SLD** export for GeoServer.

Curated basemap palettes for QGIS: colour neighbouring areas with perceptual distance, keep value maps untouched, and share one palette across QGIS, GeoServer and the web.

QGIS 3.34 or later, including 3.44 (the final 3.x LTR) and 4.x · Windows, Linux, macOS · Italian and English · GPL-3.0-or-later · [Italiano](README.it.md)

![EnviroStyle Studio on the sample project: the basemap is restyled, the R1-R4 risk bands keep their colours](docs/images/demo_whole_map.png)

## What it does

**One window, three ways to start.** Open *Plugins › EnviroStyle › EnviroStyle Studio*, pick *This layer* or *Whole map* in the header, then:

- **Describe**: type what the map shows ("natural rivers", "historic centre") and get three proposals.
- **Choose a palette**: ten original basemap palettes, filtered by sector (Planning, Environment, Water, Mobility, Heritage, Editorial, Mine). Each thumbnail is rendered **on your own map**, not as five squares.
- **From photo**: extract a palette from an image. Processing happens on your computer and nothing is uploaded.

Preview on the right, toggle *Show original* to compare Before/After, then **Apply**. **Restore** undoes the last change.

Under the preview, the tool tiles keep the other features visible:

| Check | Share | Create |
|---|---|---|
| **Accessibility**: HTML/JSON passport | **In QGIS**: Style Manager and colour buttons | **New palette**: editor with live contrast and colour-vision preview |
| **Colour vision**: simulated protan, deutan, tritan | **To the team**: a QGIS Resource Sharing repository | **Edit**: modify or duplicate a palette |
| **Adjacency**: which categories really touch | **For the web**: design tokens (JSON, CSS, SLD, MapLibre, GPL) | **From tokens**: import your organisation's colours |

## Colour neighbouring areas (qualitative maps)

![Neighbouring areas](docs/images/demo_neighbouring_areas.png)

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

![A risk layer is recognised and left untouched](docs/images/quantitative_protected.png)

## High contrast and accessibility

Every palette has an automatic **high-contrast twin**. Basemap fills stay quiet, but each area gets an outline of at least 3:1 against both background and fill, and roads are darkened. This follows WCAG 2.2 SC 1.4.11, which concerns the boundary of graphical objects.

The **Accessibility Passport** checks colour separability only on the pairs that really touch on the map, inside a layer and between layers. Each pair is judged on the worst case across typical and simulated colour vision.

All checks are **preliminary**. They read symbol colours, not rendered pixels, and they do not certify WCAG, EN 301 549 or AgID conformance. Labels, legends, stroke widths, alternative text and user testing remain the author's job. See [docs/ACCESSIBILITY.md](envirostyle_qgis/docs/ACCESSIBILITY.md).

## Keep QGIS and WebGIS aligned

- **Export** a palette as W3C DTCG design tokens, CSS custom properties, OGC SLD 1.0 for GeoServer, a MapLibre style, a GIMP/QGIS `.gpl` palette, or QML styles per role.
- **Import** your organisation's tokens (DTCG `$value`, Style Dictionary `value`, CSS variables; role names in Italian or English).
- **Check drift**: load a published SLD or MapLibre style and get an HTML report matching every colour to the nearest token. It reads MapLibre expressions, `rgb()`, `hsl()` and `#rgb`.

To convert complete QGIS styles to SLD/MapLibre, use [GeoCat Bridge](https://plugins.qgis.org/plugins/geocatbridge/), then check the result here.

## Share palettes with colleagues

- **Install in QGIS**: fill and line symbols plus colour ramps go into the Style Manager, tagged `EnviroStyle`, and the palette appears in every colour button. Colleagues can use them without the plugin.
- **QGIS style XML**: import it through *Style Manager › Import/Export*.
- **Resource Sharing repository**: `metadata.ini`, symbols, preview and licence. Push the folder to GitHub or GitLab; colleagues add it in *Plugins › Resource Sharing › Settings* and receive updates with *Reload*. The published Resource Sharing plugin currently declares QGIS 3.x only, so this route is **not verified on QGIS 4**. Colleagues on QGIS 4 can use the style XML, or the QGIS Hub plugin (QGIS 4 compatible) to download styles published on the QGIS Hub.

The palette editor uses QGIS colour buttons and shows contrast, the suggested 3:1 outline and the colour-vision simulation while you edit. User palettes are stored in `~/.envirostyle/`, never inside the plugin.

## Palettes and provenance

The public package contains **ten original palettes**: Litorale, Pietra calcarea, Uliveto, Delta, Nebbia urbana, Reti e mobilità, Inchiostro, Sicura per tutti, Base per il rischio, Notte. The audit of every palette is in [docs/PALETTE_AUDIT.md](docs/PALETTE_AUDIT.md).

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

GPL-3.0-or-later. The bundled palettes are original design palettes for basemaps, not scientific scales. Accessibility references are listed in [PUBLIC_SOURCES.md](envirostyle_qgis/docs/PUBLIC_SOURCES.md) and do not endorse this plugin.

### Interface language

The interface follows the QGIS language automatically: **English, Italiano, Français, Español, Deutsch and Português** are included, and any other QGIS language falls back to English. To choose a language independently of QGIS, open **⚙ Settings → Language / Lingua / Langue / Idioma / Sprache** in the Studio and pick one, or **Automatic (QGIS)**. The Studio window refreshes; previously applied styles remain unchanged. Everything works offline.
