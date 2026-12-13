# EnviroStyle 1.0.8 — Colour Inspiration

## Sources and colour rights

Pantone announced PANTONE 14-4812 Aqua Splash as the 2027 Color of the Year on 1 December 2026:
https://www.pantone.com/color-of-the-year/2027

EnviroStyle does not distribute Pantone's proprietary digital colour library,
logos, or their six official companion palettes. `#85CED1` is merely a visual
**approximation in sRGB**, not a Pantone-approved equivalence. The bundled
Coastal, Urban and High Contrast map palettes are independent original designs
computed from the approximation with the EnviroStyle Oklch Harmony Builder.
All three now receive the same perceptually distinct treatments used by the
Color of the Day; the identical original water fill previously used for both
Coastal and Urban has been corrected in the bundled library and live generator.

## Colour of the Day

`envirostyle/color_inspiration.py` stores six reference hues per meteorological
season (24 hues in total). The local date's ordinal selects one hue and a small
bounded Oklch lightness variation. The result is deterministic, works offline,
does not depend on Python's randomised hash seed or external APIs, and changes
every day. A 60-second Qt timer checks the local date while the Studio stays open.
This is an editorial colour exercise, **not an official Pantone daily selection**.

### Soft, Vibrant and High Contrast treatments

The three daily variants deliberately have different actual map-role fills,
and the **same shared treatment engine** also powers the Year and the Soft / Contrast
photo-based styles:
**Soft** has pale water and vegetation, low-chroma built areas, subtle roads
and a muted accent; **Vibrant** uses more chromatic water and vegetation,
a stronger urban fill, and much darker roads and accent. Both retain
recognisable water/green hues rather than recolouring semantic roles to
arbitrary hues. The inspiration gallery swatches are derived from the exact colours
passed to the QGIS renderer (not from the four underlying harmony seeds).
**High Contrast** is a third, deeper-toned treatment, with stronger area
separation and high-contrast boundaries where necessary, not a barely darkened Soft.
With the optional global high-contrast checkbox on, boundaries are applied
to every variant, but the distinct fills are retained.

## Home actions and data safety

**Explore 3 palettes** sends three proposals to the original palette gallery.
It reuses the QGIS map preview, high-contrast settings, "show original" toggle,
existing explicit Apply and Undo. The action never writes to the project.
**Create from colour** opens the existing editor with harmonised map roles and
can save only into the user's private palette collection on confirmation.

Colour roles are background, water, green, built-up, accent and roads. Proposed
basemap styles must not replace risk, temperature, pollution or other data
classification colours or normative styles. CVD and contrast checks remain
preliminary, not a certificate. No new plugin permission or network call.

## More tools and translation

The four buttons are now `QToolButton` objects with original icons painted via
`QPainter`: Quick Styles, Adjacent Areas, Map Options, Create Palette. Standard
Qt keyboard navigation, tooltips and accessibility names are set. QGIS's
active palette drives borders, text and surfaces (light and dark). The Home
uses a native `QScrollArea` and three width breakpoints. New UI strings are
localised in IT/EN/DE/FR/ES/PT (`i18n_langs/ui_108.py`).

## QA

Run `python -m pytest tests/` from the repository root (the new checks are
`tests/test_color_inspiration.py`, `tests/test_existing_palettes.py` and
`tests/test_match_ui_contract.py`), and compile all Python files. QGIS GUI smoke testing on
3.34 LTR and 4.x is required before repository publishing; automated tests
cannot substitute for it.

## Unified treatment and generated palette checks

`envirostyle/palette_treatments.py` is the pure-Python Oklch treatment engine.
`soft`, `vibrant`, and `accessible` regrade all six renderer roles. The Year
Coastal/Urban/High Contrast editions, every daily date, and photo-derived
Soft/Contrast proposals share it. The original HEX and Harmony Builder seed
are preserved as reference, not silently overwritten. No treatment is applied
to thematic or normative classifications, imported custom palettes, or actual
QGIS layers without the established explicit Apply workflow.
