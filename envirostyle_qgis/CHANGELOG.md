# Changelog

## 1.1.0 — The assistant that reads your map

- **The EnviroStyle assistant, new.** Our own small model reads every layer —
  name, fields and values — and recognises what it is about and what the map is
  for. The suggested colours and the atlas start from there. Turn it on from
  the *Assistant* button beside the question bar: one 5.5 MB file, checked before
  use, then everything happens on your computer and no data is sent. It gets
  the layer role right for 87% of 400 real titles and file names, labelled by
  hand, that it had never seen, and knows the layer names and tables of the main
  map products (OpenStreetMap, ISTAT, the Italian topographic database, BKG,
  IGN France and Spain, Ordnance Survey, Eurostat); when it is not sure, the
  rules decide. Open it again to see what it
  understood of each layer, or to switch it off.
- **Design Memory:** the assistant remembers the palettes you keep or undo and
  the atlas sheets you take out. Each preference is a sentence you can switch
  off or forget.
- **It learns from what you tell it, on your computer:** correct a layer in an
  analysis and it remembers that name in the next maps; say no to a proposal
  and pick what you meant, and it learns how you speak. Every lesson is a line
  you can read and forget. What it guessed by itself and nobody checked no
  longer teaches it anything. After a few corrections you may choose to send
  them, line by line, to improve the next version for everyone.
- **What is new, once:** after the update a page of the guide lists the new tools;
  each opens its own page, and the button under them shows the new window.
- **Ask EnviroStyle:** write a question and the right page of the guide opens;
  write a request ("rivers more visible") and you get a proposal to accept or
  refuse. It follows the sense of "more", "less" and "too" in six languages.
- **Analyses, prepared by the assistant:** it recognises the layers and proposes
  the site analyses your map can carry: building density, age of the buildings,
  green and water, mobility, urban potential. One subject takes colour, the
  rest of the map goes grey. It says which layers it used and what the missing
  analyses would need. Density is the share of ground covered within a square
  of 150 m, with limits that stay the same unless you change them, so two maps
  can be compared. Tables are not touched, maps of values stay as they are, one
  undo restores everything.
- **Tell the assistant what does not add up:** write "the trails are cycle
  paths", "high above 40 %", "leave the parks out" or "darker water", or
  choose what a layer is from the menu beside its name. The preview is corrected at once, with what changed and
  a way back; half a sentence gets a question, never a guess.
- **Before and after, always:** the slider is there from the first palette, for
  the whole map and for one layer. After Apply it keeps showing the old style.
- **21 more symbols, so that each road looks like itself:** motorway, trunk road,
  provincial, local and dirt road with their borders, tram, metro, bus and ferry
  lines, stops, stations, car parks, schools, monuments, wells, lakes, fields,
  parcels, contours, power lines, water mains. Schools, stops, car parks,
  hospitals, stations and monuments have a real icon, kept inside the style: it shows without the plugin too. The right one is suggested from the
  layer name, and roads take the same colours as the roads by type.
- **The assistant knows the signs too.** When the name of a layer is not in the word
  lists, the assistant proposes a sign, and the panel says that it was the assistant.
  On 172 real titles it had never seen, in six languages, the lists alone found the
  right sign for 68% of the layers that have one, lists and assistant together for 81%.
  Always check: about one proposal in five was wrong.
- **Geology, landslides, floods, civil protection:** 25 signs drawn by us, most of
  them missing in QGIS. Normal, reverse and strike-slip faults with
  their bars, teeth and arrows; scarps, levees, flow direction, section lines;
  strike and dip that turns with its field and writes the angle; boreholes,
  hydrants, roadblocks; landslide bodies, flood-prone and burnt areas. Geological
  ages take the official colours of the International Chronostratigraphic Chart, whatever
  the language of the table; faults, flood hazard P1-P3 and the areas of an
  emergency plan are recognised from their values, with the colours of the
  Italian national symbols of 2024.
- **Farms and archaeology:** 30 more signs. Vineyards, olive groves, orchards, rice
  fields, pastures, greenhouses, hedges, dry stone walls, canals, farms, apiaries;
  excavation areas and limits, walls in plan, hypothetical structures, cuts,
  necropolises, pottery scatters, ancient roads. Crops take the hues of CORINE Land
  Cover, soils the colours of the eight capability classes, archaeological
  periods, site types and potential the vocabulary of the Italian National
  Geoportal for Archaeology.
- **Ecology and sea:** 41 more signs. Wildlife and rare plant records, nests, invasive
  species, camera traps, wildlife crossings, ecological corridors, core areas, buffer
  zones, stepping stones, dunes; the buoys of the IALA system (region A) in their own
  colours, moorings, whales and turtles, depth contours, submarine cables and
  pipelines, retreating and advancing coasts, breakwaters, shipping lanes, seagrass,
  coral, seabeds, fish farms, no-anchoring areas. Nine themes are read from the table:
  habitats (Annex I and EUNIS codes), conservation status, Red List categories,
  ecological network, seabed substrate, sea marks, bathing water quality, shoreline
  change, zones of marine reserves. The sea marks are for maps, not for navigation.
- **Import SVG:** use your own icons as point symbols, several files at a time. A
  drawing of one colour, alone or with white, follows the palette; one of more colours
  keeps its own. It travels inside the style and in the packs, without the file. Only
  plain shapes get in: no scripts, links or images, and what is left out is told.
  Symbols you saved can now be removed.
- **Town planning and tourism:** 38 more signs. Plan limits, compulsory building lines
  and building limits, planned roads, view axes, shopping fronts, green links, historic
  centres, public services, industrial and shopping areas, regeneration, no-building
  areas; walking, horse, wine and canoe routes, scenic roads, via ferrata, ski runs and
  tracks, cableways, spas, wineries, beaches with services. A photo point turns towards
  the direction written in the table. Nine themes are read from the table: areas of the
  German plans, zones of the French PLU, constraints, state of the plans, public
  services, ski run and trail difficulty, tourist accommodation, use of beaches.
- **Grigio bugiardo ("lying grey"), a palette of greys:** stone greys and one ember
  orange. The water is an exact grey (R = G = B) that looks bluish next to the warm
  tones. The plugin now leaves an exact grey as it is, so a map asked in black and
  white no longer gets blue water. Roads and land cover stay grey on it too.
- **Fix:** a table of lakes with `water` in every row was read as hydroelectric plants.
- **Two new palettes and six symbols** for planning maps: *Carta e corallo*,
  *Salvia e lavanda*; car street, walking and cycling network, point not
  accessible, possible park, possible homes.
- **ArchiMap atlas:** EnviroStyle reads the whole map and proposes the sheets,
  each with its reason: cover, map and legend, one sheet per theme, close-ups
  where features pile up, the exploded layers, the space-time cube, numbers and
  sources. Tick, reorder and edit them one by one; choose format (A3, A4,
  16:9), look, font and grid. The result is one PDF, or an editable layout.
- **Describe the map, rebuilt:** ordinary words in six languages ("historic
  centre at night", "vineyards in autumn", "blue and gold") choose among the
  designed palettes by topic, mood, country and colour. It says what it
  understood; unknown words get palettes that follow your map.
- **Map and legend in one tool:** choose the map with its legend or the legend
  alone, with every option in sight.
- **Your opinion:** a vote and a comment from the plugin, sent with your own
  e-mail program. Nothing leaves until you press Send. After a save, one line
  asks if it was useful; close it and it does not come back for that version.
- **Three steps, map first:** Style, Check, Publish. Every tool is a button with
  its name, and a guide shows each one on the real controls.
- **Problems are solved where you read them,** with a suggested colour close to
  the layer's own and an undo. Map Critic, neighbouring areas and house style
  rules (mandatory colours, least contrast, coherent map series) are there too.
- **Tidier legends:** plain backgrounds and basemaps start out of the legend,
  and a long legend opens more columns by itself.
- **Fixed on QGIS 3.34:** the map and legend sheet, the atlas and the
  road styles failed there because of names that only later QGIS versions have. The
  whole test suite now also runs on QGIS 3.34.
- **Fixed:** the Studio froze on layers with a very long text in a field, such as
  the districts in Vienna's open data; such a field is no longer read as a
  category.
- **Fixed:** "Strade metropolitane" got the railway symbol.
- **Fixed:** a line named after a colour ("BRT Green", "Linea verde") was taken for a
  park or a wood, by the rules and by the assistant; hedges, rows of trees and
  green corridors still are green.
- **Fixed:** railways exported from OpenStreetMap were styled as dirt tracks or
  cycleways because of words among their other tags; points with a "confidence"
  field were mistaken for a value map and kept out of the palette.

## 1.0.9 — From palette to publication

- **Automatic symbology for the whole map:** "Harmonise the whole map" now
  also builds the symbology from the data, in the active palette's colours.
  Road networks are styled by road type with their widths; a field whose values
  are recognised (land use, risk classes, energy…) gets one palette colour per
  value. No field to pick, no box to tick per layer; the proposal says what was
  done for each layer. It can be turned off in More options → Automatic
  symbology from the data. Preview, Apply, Undo and backups as always; colours
  that encode values are never replaced.
- **Fibonacci as a palette rule:** a new "✦ Create Fibonacci palette" button
  in Colours, and a Rule menu in the palette editor (Golden harmony · 4
  colours, Fibonacci 5/8/13, Fibonacci Matcha). The map roles are filled in
  from the main colour; the Fibonacci colours are saved with the palette and
  used for categories in the whole-map makeover and in Symbol Studio.
- **Smart Map Makeover:** choose the map's goal — General, Urban planning,
  Environment, Healthcare or Mobility. The goal the layers point to is
  preselected; palettes come from its sectors, its key roles reach 3:1 contrast
  and the others step back, without creating look-alike colours or touching a
  locked HEX. "3 more proposals" walks through further palettes.
- **Why this proposal?** Goal and sectors, what comes forward, provenance,
  contrast and colour-vision results, and what never changes (classes,
  thresholds, quantitative ramps, regulatory colours).
- **Map Readiness Check** (Verify): Map Doctor and data quality in one verdict —
  ready, review or blocking — with "Go and fix" opening the right section.
  Nothing is edited; it is a preflight, not a certification.
- **Publication Kit** (Web & sharing): one folder with the map sheet as PDF and
  PNG with its legend, QML and SLD per layer, the web package, readiness.json
  and manifest.json. It runs the check first and warns about blocking points,
  but never prevents the export.
- **Check and publish →** appears after a makeover is applied.
- **Fibonacci Palette** (Colours → Palette menu): 5, 8 or 13 categorical
  colours with hues spread by the golden angle, H_n = (H_0 + n·137.508°) mod 360,
  in Standard or soft Matcha style. Lightness alternates and every pair is
  checked in Oklch and simulated colour vision; close pairs are adjusted and
  any that remain are reported. Copy the HEX or add them to QGIS as a colour
  ramp. For categories only: ordered values need a sequential scale.

## 1.0.8 — Daily colour inspiration and a refreshed Home

- **Legacy palette audit:** six of the ten existing curated EnviroStyle styles
  have been perceptually differentiated where base-map fills were near twins,
  especially Pietra calcarea/Uliveto, Litorale/Reti e mobilità and Nebbia urbana.
  The five preview swatches now correspond to real water, greenery, buildings,
  accent and roads colours. Existing IDs, groups and purposes remain unchanged.
- **Distinct suggestions from an HEX:** the six long-standing matching profiles
  (Coastal, Earth, Nordic, Warm, Soft, Crisp) now generate different colour
  recipes for all six cartographic roles, while keeping the selected locked
  HEX precisely unchanged. The three original makeover styles are differentiated
  as well, and road colours are no longer replaced by building fills.
- **High-contrast swatch accuracy:** derived HC entries display their actual
  renderer fills. Original, user-created and imported palette data remain intact;
  only bundled aesthetic styles were regraded, not normative colour scales.
- **Regression audit:** new tests measure pairwise distances on the actual map
  roles, validate derived HC borders/chips and check the locked HEX safeguard.

- **Consistent palette personality everywhere:** the shared perceptual treatment
  engine now creates perceptibly different actual map-role fills for the Color
  of the Day and all three permanent Aqua 2027 palettes (Coastal = Soft,
  Urban = Vibrant, High Contrast = stronger fills + contrast boundaries).
  The photo-inspired Soft and Contrast options also use the shared treatment.
  The library's saved Aqua 2027 colours and visible gallery swatches have been
  regenerated, so stored and on-demand previews are consistent.

- **Daily palettes refined:** Soft and Vibrant now re-grade **all six map roles** in perceptual Oklch, not just the accent; Soft uses pastel fills and light roads, Vibrant uses punchier water, vegetation, buildings and more legible roads. Gallery swatches now reflect the actual map roles. High Contrast stays a separate third option.
- **Pantone Color of the Year 2027:** the Home highlights **PANTONE 14-4812 Aqua Splash** (announced 1 December 2026), with a link to the original source. The displayed `#85CED1` is an **indicative EnviroStyle sRGB interpretation**, not an official Pantone conversion. No Pantone marks, proprietary official palettes or assets are bundled.
- **Three original Aqua 2027 map palettes:** Coastal, Urban, and High Contrast, produced using EnviroStyle's existing Oklch Harmony Builder and available in the regular palette library, with semantic water/green roles. The design is independent and is not affiliated with or endorsed by Pantone.
- **Colour of the Day:** a new offline, deterministic, season-aware colour based on the computer's local date. Three instant cartographic proposals (Soft, Vibrant, High Contrast); the Home updates on return and during an extended open session.
- **Explore or create:** both featured colours let you open three proposals in the existing **Before/After map preview**, or launch the colour-seeded palette editor and save the result to **My Palettes**. Neither action modifies the project's features or styles until the existing explicit Apply action is used.
- **More Tools redesigned:** four consistent vector icons replace the text-only buttons (Quick Styles, Adjacent Areas, Map Options, Create Palette), using native Qt painting, keyboard focus, accessible labels and QGIS light/dark colours.
- **Responsive Home:** an independent scroll area; the featured cards, six main navigation cards and tool tiles reflow on smaller QGIS windows. All new UI strings (including daily colour names) are translated in Italian, English, German, French, Spanish and Portuguese.
- **EnviroMatch shows all six roles:** fixes the `KeyError: 'roads'` when opening
  the Studio on QGIS 4.2.x. The swatch row now has a chip for roads, tolerates
  extra or missing roles without crashing and clears missing chips instead of
  showing stale colours. A QGIS-independent regression test checks the six roles.
- **Two regraded palettes made safe for tritan vision:** in Nebbia urbana and Reti
  e mobilità the green was nudged (#A4C2B8, #D6E3A5) so that green and buildings
  stay distinguishable under simulated tritanopia, as the palette rules require.
- Existing undo/data-safety protections, thematic and scientific-value protections, sample map, web exports and settings are unchanged.
- **Verification:** pure-Python unit tests and syntax/metadata/ZIP validation; PyQGIS GUI smoke tests require a QGIS desktop and are not claimed as executed here.

## 1.0.7 — Safety and reliability

No new features: this release makes every undo and restore safe, so that no data are lost.

- **Temporary layers**: when Layer Doctor puts a repaired copy in place of a temporary (memory) layer, *Undo repair* brings back the very same layer with all its features. Before, it came back empty.
- **Backups never overwrite**: Layer Doctor backups and repaired copies always get a new file name (`_2`, `_3`…), even for two repairs in the same second.
- **Undo respects your later edits**: undoing a repair puts back only what the repair wrote. Values and geometries you edited afterwards are left as you set them, and the message says how many.
- **Failed saves are reported honestly**: if saving a repair fails, EnviroStyle checks what actually reached the file. "Nothing was changed" is said only when it is true; if the repair was saved in part, *Undo repair* stays available.
- **Undo survives a language change**: Layer Doctor undo and the zoom-scale restore are kept when the interface is rebuilt in another language.
- **Removing a temporary layer asks first**: undoing the areas layer asks for confirmation when that layer exists only in memory or has unsaved edits.
- **Zoom scales**: *Restore* in the Legend section leaves alone the scales you changed later in QGIS.
- **Restore style** tells you under which name the layer keeps the style you had, with any change made after EnviroStyle.
- New regression tests for each case; all new texts in six languages.

## 1.0.6 — Colours that understand your data

### Thematic layers: categorized colours that mean something
- **Symbol Studio › Colours by category** recognises the theme of a field and colours each value accordingly: WFD water status (ecological and chemical), water bodies, contaminated sites, environmental risk, energy, power lines, CORINE land cover, noise zoning, planning zones, protected areas, air quality, seismic zones, landslides, lithology, utility networks, waste, monitoring stations, Seveso sites, wells, building energy class and land take. Normative classes keep their required hues; everything else follows the palette.
- **Unknown themes are understood from their values**, offline and without any model: families (water, woodland, farmland, built-up, danger, safe…), levels in five languages ("Very strong" after "Strong", "Class III", "R2") and uncertain states ("Suspected contamination", drawn dashed). When most values are understood the categorized style switches on by itself; names and codes are left alone.
- Optional: **Interpret with local AI** asks an Ollama model on your own computer what the values mean. Colours and legend are still built by EnviroStyle from the real values.

### Roads by road type
- Road networks get a refined hierarchy: motorways, trunk and primary roads, secondary, local streets, pedestrian and historic streets (dotted), cycleways, paths and tracks, each with its own width and colour from the palette.
- Widths follow the zoom, minor roads appear only when you zoom in, tunnels are drawn as dashed casings.
- **Railways** in the Map Makeover get a thin dashed line in the palette tones instead of a thick road line.

### Palette Harmony Builder
- In the palette editor, **Build from a colour**: one Main colour gives an Accent rotated by the golden angle (137.5°), a Light and a Dark, computed in Oklch with guaranteed contrast (Dark on Light ≥ 7:1, Accent on Light ≥ 3:1).
- The four colours become map roles (background, water, green, built-up, accent, roads) that stay distinguishable for colour-blind readers.
- The same harmony is offered for palettes made **from a photo** (its most vivid tone), **from a HEX colour** and **from a description**.

### Also in this release
- **Data quality**: optional fields are no longer counted as missing values: in ordinary layers those filled in fewer than half of the features, in OpenStreetMap and Overture exports those not filled almost everywhere (name, maxspeed, bridge, num_floors…). On the Vienna OSM data the railway goes from thousands of "missing values" to none; names and codes are never filled from a neighbour.
- **Legend names**: readable, translated role names, and layer names you can edit for the legend; saved in the project and used by the web legend.
- **Web package**: symbol layers SLD cannot express (gradients, textures) fall back to a simple fill of the same colour, with a warning, instead of dropping the layer.
- **Map Doctor** no longer reports "water similar to buildings" for gradient water fills: it compares the colour of the water, not the pale edge of its gradient.
- **Cleaner Studio**: every feature lives in one place. The row of Check · Share · Create tiles under every page is gone, the ⚙ Settings menu holds only settings, legends are made only in the Legend section, and palette actions (new, edit, save, import your organisation's colours) are in a **Palette ▸** button in Colours. The optional local AI shows only when Lab is on.
- A small **Buy me a coffee** link at the bottom of every page (PayPal), for those who want to support EnviroStyle.
- All new texts in English, Italiano, Français, Español, Deutsch and Português.

## 1.0.5 — Map and legend, zoom by zoom

### Legend section: map and legend on one sheet
- The old Legend & web page becomes **Legend**: the map and its legend shown together in a live preview, exactly as they will be saved.
- **Complete sheet**: title (the project title, or "Legend · <palette>"), legend at the side or below the map, or the legend alone; columns, light or dark background, print scale; **scale bar, north arrow** and a **data source** line, which is saved in the project.
- **Save** as one PNG, PDF or SVG file, **Copy** to paste into a document or e-mail, or **Open as print layout** to keep editing in QGIS.
- "Legend: only what is visible" lists only the layers actually drawn at the sheet scale.

### Visibility by zoom
- A table of the map layers with the scale from which each one appears (always, or from 1:500 000 down to 1:5 000).
- **Suggest scales** proposes sensible values from the layer name and type: addresses and trees from 1:10 000, buildings and paths from 1:25 000, minor roads from 1:50 000, railways from 1:250 000; boundaries, monitoring stations and motorways stay always visible. **Restore** undoes every change.
- Saved as standard QGIS scale visibility in the project, so it also works in QGIS Server and Lizmap, and print legends hide layers that are not drawn.

### Web & sharing
- The **web package** creates a folder with SLD styles that carry the scale rules (Min/MaxScaleDenominator, ready for GeoServer), QML styles, and a small legend for **Leaflet, OpenLayers and MapLibre** that follows the zoom: layers out of scale are hidden or dimmed. It includes a demo page and a README with instructions; an existing package is never overwritten.
- The Share section is now **Web & sharing**, with two groups: *For the web* (web package, design tokens, QML per role, check a published style) and *Palettes in QGIS and the team*.

### Also in this release
- **Accessibility Passport** is exported as an A4 **PDF** by default (HTML and JSON are still available), entirely in the interface language: headings, results and every check.
- Home page: card descriptions wrap instead of being cut, "Web & sharing" shows its "&", and the cards keep their style when QGIS changes theme.
- New **Railway** symbol in Symbol Studio (dark line with white dashes), suggested for layers named railway, tram, metro…; it keeps its colours when a palette is applied.
- All new texts in English, Italiano, Français, Español, Deutsch and Português.

## 1.0.4.1 — English interface polish

- Symbol Studio: built-in symbol names and categories now follow the interface language (e.g. "Main road", "Category: Transport"); names of your own symbols are never changed.
- Legends: the legend title ("Legend · <palette>") and the automatic Print Layout name follow the interface language.
- Italian: "Sanità" and "Viabilità principale" now carry their accents.

## 1.0.4 — Everything one click away

### Studio home page
- New **"What would you like to do today?"** home page with six cards (Colours, Symbols, Data quality, Legend & web, Check, Share) and a section bar that is always visible: every feature is reachable without the old "All features" menu.
- **Layer suggestions**: when a layer is selected the Studio shows up to three things it can do for it (e.g. "3 to fix in 'roads'"), one click each.
- **Badge** on Data quality with the number of problems found in the selected layer.
- **Quick guide** shown on first launch (four steps, can be skipped and reopened from ⚙ Settings).

### Layer Doctor — automatic repair
- Now a section of the Studio window instead of a side panel.
- Missing values are rebuilt from the layer itself, each with a confidence level: geometric measures, values determined by another field, identifier sequences, neighbouring features. Values with no evidence stay empty: nothing is invented.
- Geometries repaired: invalid geometries made valid, line ends reconnected, zero-length lines and exact duplicates removed.
- One click: Layer Doctor always asks how to repair — fix the layer itself (GeoPackage backup → fixes → save) or create a repaired GeoPackage copy that is loaded in the project, in place of the layer (same name, style and position) or alongside it. Read-only layers offer only the copy. **Undo repair** restores everything; with a copy the original file is never touched.
- Clear preview: selecting a fix zooms to it, outlines it and shows a callout with field, new value, confidence and method; every fixed feature is outlined in orange. After **Repair layer** the list keeps the values now in the layer and opens on the first one.
- The JSON report export and the raster checks of the old panel have been removed.

### Languages
- Interface in **English, Italiano, Français, Español, Deutsch and Português**, following the QGIS language automatically; other languages fall back to English. Can be overridden from ⚙ Settings.

### Also in this release
- **Open sample map** in the EnviroStyle menu: loads a fresh copy of the synthetic demo city (districts, land use, river, roads, R1-R4 hydraulic risk) and opens the Studio. QGIS asks to save the current project first; the bundled demo is never modified.
- Clearer plugin description, tags ordered around cartography and symbology.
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
