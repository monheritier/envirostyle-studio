# EnviroStyle Studio 1.0.9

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

