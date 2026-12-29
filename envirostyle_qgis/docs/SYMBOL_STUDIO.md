# Universal Symbol Studio - EnviroStyle Studio

This feature is integrated into the EXISTING EnviroStyle plugin. It does not
install a separate QGIS plugin or create a detached workspace.

## Fast workflow (v1.0.3)

1. Open EnviroStyle Studio and select a vector layer in QGIS. By default the
   Studio follows the active layer (opt out from **Tutte le funzioni -> Strumenti
   -> Segui automaticamente il layer selezionato in QGIS**).
2. Open **Tutte le funzioni -> Simbologia -> Symbol Studio**. There is only one
   Symbol Studio entry.
3. EnviroStyle chooses a suggested preset, explains whether it came from the
   layer name, field names or a generic geometry fallback, and displays the
   result on the existing clone-based map preview. The selected symbol also
   appears first in the gallery. Use **Usa suggerito** to return to it later.
4. If you like it, choose the EXISTING main footer **Applica simbolo** button.
   A named QGIS style backup is saved before changing a renderer, and the
   existing **Ripristina stile** action remains available. Replacing an
   existing categorized/rule-based renderer still requires confirmation.
5. Only when needed, expand **Personalizza simbolo** for colours, sizes, line
   patterns and the native QGIS symbol editor, or **Libreria e Pack** to save,
   import/export or share styles.

Suggestions and previews NEVER change the real layer. They are keyword-based
heuristics, not AI predictions or cartographic guarantees. No automatic
application, geometry changes, attribute edits or automatic saving occurs.

## EnviroStyle Packs

The `envirostyle-symbol-pack/1` format is ZIP with exactly two JSON files:
`manifest.json` and `symbols.json`. It can include native QGIS symbol XML,
so multilayer symbols from the QGIS editor can survive round-trip. Packs
contain no Python code and do not install anything executable.

- To publish a pack, save your symbols to **My Symbols** first, then choose
  **Crea EnviroStyle Pack**. Specify a collection name, creator and license,
  and confirm you have the distribution rights.
- To use a creator's pack, select **Importa Pack** in the same Studio panel.
  The symbols are validated and listed alongside installed presets.
- Symbols made in the QGIS editor with SVG or raster image files cannot go into a
  pack: bring the SVG in with **Importa SVG** instead.
- The pack is a local exchange format, not a payment system. There is NO
  marketplace, accounts, creator payout or online licensing in this build.
- Local symbols are stored in the user's QGIS profile at
  `<qgisSettingsDirPath>/envirostyle/symbols.json`; changing the plugin ZIP
  does not remove them.

## Your own icons (Import SVG)

- **Importa SVG** beside the categories turns one or more SVG files into point
  symbols, saved in your library. The file is read once and written again with plain
  shapes only: scripts, links, images, texts, filters and clippings stay out, and the
  panel says which parts were left out. Convert texts to paths before importing.
- A drawing of one colour, alone or with white, takes the colours of the palette and of
  **Personalizza simbolo**. A drawing of more colours keeps its own. Gradients become
  their first colour.
- Wide empty margins are cut, so that an icon in the corner of a page is not a dot.
- The drawing goes inside the QGIS style and inside EnviroStyle Packs. Share only icons
  you have the right to distribute.
- **Libreria e Pack → Togli dai miei simboli** removes a saved symbol. Layers that
  already use it do not change.

## Geology, landslides, floods and civil protection

- Bars, teeth and hachures stand on the **right** of the direction the line was
  drawn in, as in the geological map standards. If your line goes the other way,
  choose the same style "on the left" in **Personalizza simbolo**. A layer called
  just "Faglie" gets a plain line: the side is never guessed.
- **Strike and dip** turns with a number field called `immersione`, `dip_dir`,
  `strike` or `direzione` (strike: the bed dips 90 degrees clockwise of it) and
  writes the angle of `inclinazione` or `dip`. A field called only `azimut` may
  mean either one, so it is not used.
- In SLD, icons, wave and flame patterns become plain marks and fills.

## Farms and archaeology

- A layer whose table says `Vigneto`, `Oliveto`, `Seminativo`... gets one colour
  and one sign per crop. Capability classes are read with their limits too
  (`IIIw`, `IVes`), only when the layer name speaks of land capability.
- Archaeological periods, site types and potential follow the words of the GNA
  template (`DTR`, `OGD`, `VRPS`, `VRDS`); the usual English, German, French,
  Spanish and Portuguese words are read as well.
- Hachures of a cut stand on the right of the line: draw it clockwise and they
  point into the pit.

## Ecology and sea

- Habitat codes are read as they are: `6210*`, `91E0`, `G1.6`, `T17`. Conservation
  status accepts the trend (`U1-`), the Red List its criteria (`EN (B1)`).
- The arrows of a retreating coast stand on the right of the line: draw it with the
  land on the right. When the table says which stretches retreat, colour alone tells
  them apart, because the side of an arrow would depend on how the line was drawn.
- Sea marks follow the IALA system, region A, and never take the palette's colours.
  **They are for maps and reports, not for navigation.**

## Town planning and tourism

- A photo point turns when the table has a number field called `direction`, `direzione`,
  `heading`, `azimut` and the like, in degrees clockwise from north. `direction` is the
  field QGIS writes when it imports geotagged photos. Without it the cone looks north.
- Red dash-dot lines are compulsory building lines, blue ones the limits of building,
  as in the German regulation. For other countries they are a clear convention, not a rule.
- Zone letters mean different things in each country: they are read as French only in
  layers named like a PLU, as German only in layers named like a `Bebauungsplan`.
- The arrows of a ski run follow the direction in which the line was drawn.
- **A map drawn with these signs is not a legal planning document.**

## Scope and limits

- This release handles **single-symbol renderers** for point, line and polygon
  layers. It does NOT reinterpret categorized, graduated or rule-based maps.
  Replacing a more complex renderer requires explicit confirmation and a
  successful named-style backup.
- Raster, mesh and point-cloud symbology is outside Symbol Studio v1.
- A suggested preset is a deterministic layer-name heuristic, not machine
  learning or quality certification.
- Existing palettes, Map Makeover, Layer Doctor and Processing tools remain.
- Symbols and styles are visual data only; source geometries, features and
  attributes are never modified by Symbol Studio.

## Runtime acceptance checklist (must be executed in QGIS Desktop)

- Install from ZIP on QGIS 3.44 and the applicable QGIS 4.x release.
- Select a point layer and a line layer and a polygon layer; verify the gallery
  changes type, and at least three presets render for each geometry.
- Edit a native QGIS multilayer symbol, preview and save to My Symbols.
- Apply to a scratch layer, then use Ripristina stile; compare renderer before
  and after.
- With a categorized layer verify no changes occur if the confirmation is
  declined, and that accepted changes create a named backup.
- Export a `.qml` and load it using QGIS's Layer Properties.
- Export a `.envirostylepack`, import it in another QGIS profile and verify
  colors, properties and native symbol layers.
- Open/close Symbol Studio, Layer Doctor and Palette Studio repeatedly; verify
  menu, focus, selected layer and palette state remain valid.
- Run CI on QGIS 3.44/4.x and verify Qt6 checking, PyQGIS smoke tests and
  package checks before publishing to plugins.qgis.org.

## Release scope

Symbol Studio is included in EnviroStyle Studio 1.0.3, together with Layer Doctor, palette harmony and legend/WebGIS exports. It remains part of the existing plugin rather than a separate installation. The paid marketplace is planned for a future release.

## Tests performed here

Python compilation and pure Python unit/integration static tests are run in the
build environment. QGIS Desktop, PyQGIS and Qt are unavailable here. No actual
QGIS GUI smoke test was executed. This is a candidate build, not a certified
working QGIS 3.44/4.x release until the runtime checklist is completed.
