# Existing palette distinctness audit — EnviroStyle 1.0.8

## Scope

The audit compares **actual background, water, vegetation, building, accent and
road colours** in the bundled 1.0.8 palette library. Comparison uses weighted
Euclidean distance in Oklab (weight 2 for water/green/built/roads; weight 1 for
background/accent) as a *relative* perceptual-difference indicator. It is not
a human visual study, a ΔE2000 calculation, or an accessibility certification.

## Results

| Check | Prior 1.0.8 package | Updated package |
| --- | ---: | ---: |
| Built-in original palettes | 10 | 10 (stable IDs) |
| Original-palette pairs checked | 45 | 45 |
| Pairs with weighted Oklab distance <0.045 | 9 | 0 |
| Pairs with weighted Oklab distance <0.060 | 16 | 0 |
| Minimum distance across the 45 pairs | 0.019 | 0.062 |
| Pietra calcarea / Uliveto | 0.019 | 0.077 |
| Litorale / Reti e mobilità | 0.027 | 0.097 |
| Nebbia urbana / Base per il rischio | 0.059 | 0.089 |

Six of the ten original palette map-role designs were regraded: **Pietra
calcarea, Uliveto, Delta, Nebbia urbana, Reti e mobilità, Sicura per tutti**.
The other four were preserved. All 10 have five gallery swatches that reflect
the actual water, green, built, accent and road renderer fills; the old fifth
swatch did not correspond to a map role.

Three legacy Map Makeover presets (*Adriatic Natural, Nordic Quiet, Earth
Editorial*) have distinct colour recipes. Their three stable IDs remain
unchanged. All six HEX-seeded matching profiles (*Coastal, Earth, Nordic,
Warm, Soft, Crisp*) now use different recipes for six real map roles;
**the selected locked HEX is never modified**. Across five sample HEX values
and three locked-role choices, no two generated palettes score <=0.055 on the
role-weighted Oklab indicator.

Derived high-contrast variants now display their actual updated swatches and
keep the existing outline contrast logic. This is not a colour-vision
certification; verify styles in QGIS, including pale boundaries, at publication
size and under colour-vision simulations when relevant.

## Safety and compatibility

All edits affect bundled aesthetic basemaps or optional generated proposals.
User-created/imported palettes and verified remote catalogues are not rewritten;
normative thematic scales, scientific measurements, renderer classifications,
feature values and Layer Doctor routines remain unchanged. The only paths that
can apply a map palette still require the existing user action. A verified
remote catalog may supersede a bundled palette with the same ID under the
plugin's pre-existing precedence rules.

Automated QA: `python -m pytest tests/test_existing_palettes.py tests/test_pure.py`
from the repository root. `scripts/design_original_palettes.py` holds the six
regraded palettes and validates all ten (roads 3:1, touching roles distinct also
under simulated protan/deutan/tritan vision). Nebbia urbana and Reti e mobilità
needed a small green nudge (#A4C2B8, #D6E3A5) to pass the tritan check. QGIS desktop visual
verification is still required.
