"""Shared, QGIS-free perceptual treatments for *aesthetic basemap* proposals.

Changing a golden-angle accent alone does not produce a perceptibly different
map. These three treatments change the actual role colours sent to QGIS:
water, green spaces, built-up areas, roads, accent and background. The same
recipe is used by day, year and photo inspirations. Never use these recipes
for measured, classified or normative thematic colours.

Every transform returns fresh dicts and never writes a layer or palette.
"""
from __future__ import annotations

from .high_contrast import darken_to_contrast, high_contrast_roles
from .matching import _make_oklch, clean_hex, contrast_ratio, to_oklch

ROLE_ORDER = ('background', 'water', 'green', 'built', 'accent', 'roads')
DISPLAY_ROLES = ('water', 'green', 'built', 'accent')

# (OKLCH lightness, chroma). Preserve each semantic role's hue.
# Large lightness and chroma gaps are intentional: they must remain visible
# on a dense QGIS city map, including when global HC outlines are enabled.
TREATMENTS = {
    'soft': {
        'background': (0.984, 0.008), 'water': (0.875, 0.038),
        'green': (0.912, 0.045), 'built': (0.946, 0.016),
        'accent': (0.735, 0.082), 'roads': (0.780, 0.018),
    },
    'vibrant': {
        'background': (0.964, 0.019), 'water': (0.665, 0.135),
        'green': (0.715, 0.140), 'built': (0.808, 0.070),
        'accent': (0.570, 0.185), 'roads': (0.475, 0.058),
    },
    'accessible': {
        'background': (0.995, 0.005), 'water': (0.510, 0.105),
        'green': (0.615, 0.110), 'built': (0.735, 0.030),
        'accent': (0.465, 0.155), 'roads': (0.330, 0.055),
    },
}


def treat_map_roles(roles: dict, mood: str) -> tuple[dict, dict]:
    """Return (new role fills, outlines) for a descriptive basemap mood.

    This is not a colour-vision deficiency certification. In Accessible mode
    we independently enforce at least 3:1 on important area fills, 4.5:1 on
    linework, and request boundaries where fills still need separation.
    """
    if mood not in TREATMENTS:
        raise ValueError(f'Unsupported map treatment: {mood}')
    if set(roles) != set(ROLE_ORDER):
        raise ValueError('The map treatment expects all six semantic roles.')
    spec = TREATMENTS[mood]
    result = {}
    for role in ROLE_ORDER:
        hue = to_oklch(clean_hex(roles[role]))[2]
        result[role] = _make_oklch(*spec[role], hue)
    outlines = {}
    if mood == 'accessible':
        background = result['background']
        for role in ('water', 'green', 'accent'):
            if contrast_ratio(result[role], background) < 3.1:
                result[role] = darken_to_contrast(result[role], background, minimum=3.1)
        result['roads'] = darken_to_contrast(result['roads'], background, minimum=4.5)
        result, outlines = high_contrast_roles(result)
    return result, outlines


def treat_preset(preset: dict, mood: str) -> dict:
    """Regrade an existing proposal, updating visible chips and real renderer roles.

    Its original main/harmony is left untouched for provenance and editing;
    only a user's explicit Apply action can put a proposal onto a QGIS map.
    """
    fills, outlines = treat_map_roles(preset['colors'], mood)
    result = dict(preset)
    result['colors'] = fills
    result['outlines'] = outlines
    result['swatches'] = [fills[r] for r in DISPLAY_ROLES]
    result['treatment'] = mood
    return result
