# EnviroStyle 1.0.8 — QA / pre-publication checklist

## Automated checks (completed in build environment)

- [x] Compile all Python sources without syntax errors.
- [x] Pure-Python unit tests: daily date boundaries, 730 consecutive dates,
  deterministic colour, 24 curated seasonal bases, 3 year + 3 day proposals,
  harmony checks, high-contrast boundaries, six-language UI text coverage.
- [x] Validate 1.0.8 metadata and the three permanent year-palette entries.
- [x] Validate the full merged vocabulary (26 designs including HC variants),
  with unique IDs and parsable HEX values.
- [x] ZIP archive integrity and path structure.
- [x] Colour-grade regression: the shared Soft/Vibrant/Accessible treatment
  changes water, green, built, accent and roads across seasonal, permanent Year
  and photo presets. Automated checks compare real map-role fills and gallery
  swatches under both normal and global high-contrast modes.
- [x] Six-language translations for the new Soft/Vibrant descriptions.
- [x] No changes to the Layer Doctor or undo/backup routines.
- [x] Audit the ten bundled original palettes and the three legacy
  makeover presets against role-weighted Oklab similarity; review close pairs.
- [x] Audit all six HEX-derived matching profiles across several seeds and
  all three locked semantic roles; verify their seed HEX stays bit-exact.
- [x] Update the 5 displayed legacy palette swatches to match real map fills,
  including derived high-contrast variants.
- [x] Keep stable palette IDs, personal imports, colour classification
  guardrails, and project data/undo logic untouched.

## QGIS desktop checks still required (not performed in build environment)

This environment has **no QGIS/PyQt runtime**, so UI smoke tests cannot be
claimed. Before publishing as a stable update, test at least QGIS 3.34 LTR
(Qt5) and a Qt6-based QGIS 4.x environment.

- [ ] Install the ZIP as an update and open the Studio Home without warnings.
- [ ] Verify 2027 headline, approximate HEX disclosure and official-source link.
- [ ] Verify today's colour and HEX; change the OS calendar date and reopen
  the Home, checking stable daily selection.
- [ ] Click **Explore 3 palettes** on both features, verify three distinct
  thumbnails, particularly Coastal vs Urban and Soft vs Vibrant across water, parks, buildings and roads and before/after preview; check the original project stays intact.
- [ ] Click **Create from colour**, edit, save and find the result under My Palettes.
- [ ] Confirm high-contrast outlines and check the accessibility summary.
- [ ] Compare the ten original palettes on the Vienna demo, especially Pietra
  calcarea/Uliveto, Litorale/Reti e mobilità, and Nebbia urbana/Base per il rischio.
- [ ] Check the six HEX-driven palette profiles and the three original map
  makeover presets against the actual project render, not just swatches.
- [ ] Confirm all four icon tiles open their correct existing destinations.
- [ ] Resize the Studio to 650x485 and 1220x790; verify content scrolls and
  tiles/cards reflow without cropped buttons in all six UI languages.
- [ ] Toggle QGIS light/dark theme while the Studio is open, checking icon ink.
- [ ] Regression check Layer Doctor fix + undo, palette preview + apply + undo,
  adjacent-area processing, QGIS legend and web styles.

Source for the Color of the Year label: https://www.pantone.com/color-of-the-year/2027.
The approximate HEX and independent cartographic designs are not certified or
endorsed by Pantone. No API connection is needed for either featured colour.
