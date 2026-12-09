# EnviroStyle Studio v1.0.3 - automation and QA

## Implemented
- One single Symbol Studio entry under the existing Simbologia menu.
- Contextual symbol suggestion when changing the selected QGIS layer (geometry,
  layer name and fields only); generic cases clearly labelled.
- A suggested preset is automatically highlighted and previewed on the cloned
  QGIS layer; **Use suggested** restores it after another choice.
- Advanced editor and Pack actions are collapsible; they remain available.
- Active QGIS layer selection is synchronized by default; opt-out under Tools.
- Contextual **Apply symbol** button is the existing Studio Apply button.
- Imported compatible Pack symbols are automatically brought into view.
- Creator name and licence defaults persist only after explicit Pack export.

## Intentionally not automated
- No automatic apply or overwrite of live QGIS renderer.
- No automatic saving of geometries, attribute changes or project files.
- No silent loss of classified renderer; explicit warning and named style backup.
- No cloud account, ecommerce or creator payouts: EnviroStyle Market is future.

## Local verification
- Pure-Python tests of catalog, heuristics, Pack format and library safety.
- AST/static assertions verifying menu integration and safe preview method calls.
- Python compilation for all plugin Python files.

## Mandatory manual QGIS desktop acceptance before publication
1. QGIS 3.44 and an available QGIS 4.x version: install the ZIP, open Studio.
2. With a point/line/polygon selected in the QGIS Layers panel, confirm Studio
   tracks the active layer and the suggested symbol previews correctly.
3. Test generic names and mixed attribute fields to check false suggestions.
4. Verify the opt-out under Tools disables active-layer sync.
5. Expand/collapse customizations and Pack sections repeatedly.
6. Import a valid Pack and ensure imported compatible symbols appear selected.
7. On a copied layer apply then restore; check style backups and undo.
8. Confirm cancelled replacement of graduated/categorized renderers changes nothing.
9. Test Italian, English, French, Spanish, German and Portuguese after language switching (and an unsupported QGIS locale, which must show English).
10. Check other original Studio functionality, processing provider and Layer Doctor.
11. Run the GitHub Actions PyQGIS/Qt6 workflow; it was not present in the
    supplied plugin ZIP and could not be run locally.

No actual QGIS/PyQt runtime was available in this build environment.
