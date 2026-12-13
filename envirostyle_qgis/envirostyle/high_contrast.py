"""High-contrast variants of design palettes (pure Python, no QGIS).

Pastel basemap fills are, by design, close to the background: that is what
keeps a basemap quiet. Darkening every fill to 3:1 would ruin the map, so the
cartographic answer used here is the one WCAG 1.4.11 itself allows: give each
essential area a *boundary* (outline) that reaches 3:1 against the background
and against its own fill, and darken line features (roads) directly.

This produces a measurable improvement, not a certification.
"""
from __future__ import annotations

from copy import deepcopy

from .matching import clean_hex, contrast_ratio, to_oklch, _make_oklch

AREA_ROLES = ('water', 'green', 'built', 'accent')
LINE_ROLES = ('roads',)
TARGET = 3.0


def darken_to_contrast(color, against, *, minimum=TARGET, keep_hue=True):
    """Move Oklch lightness (same hue) until contrast >= minimum vs every
    colour in ``against``. Returns the original colour if already compliant.

    On light backgrounds the colour is darkened; on dark backgrounds (night
    themes) it is lightened, so outlines and roads stay readable.
    """
    color = clean_hex(color)
    against = [clean_hex(c) for c in (against if isinstance(against, (list, tuple)) else [against])]
    if all(contrast_ratio(color, c) >= minimum for c in against):
        return color
    l, c, h = to_oklch(color)
    dark_ground = to_oklch(against[0])[0] < .5
    for direction in ((1, -1) if dark_ground else (-1, 1)):
        for step in range(1, 101):
            ll = l + direction * step / 100
            if ll <= 0 or ll >= 1:
                break
            # keep some chroma so the outline still reads as "the same family"
            candidate = _make_oklch(ll, min(c * 1.1, .16) if keep_hue else 0, h)
            if all(contrast_ratio(candidate, x) >= minimum + .05 for x in against):
                return candidate
    return '#FFFFFF' if dark_ground else '#000000'


def outline_for(fill, background, minimum=TARGET):
    """Outline colour in the fill's hue, >= minimum vs background AND fill."""
    return darken_to_contrast(fill, [background, fill], minimum=minimum)


def high_contrast_roles(roles, minimum=TARGET):
    """Return (fills, outlines) for a role->HEX mapping."""
    roles = {k: clean_hex(v) for k, v in roles.items()}
    bg = roles.get('background', '#FFFFFF')
    fills = dict(roles)
    outlines = {}
    for role in AREA_ROLES:
        # a fill that already reaches the target is its own boundary
        if role in roles and contrast_ratio(roles[role], bg) < minimum:
            outlines[role] = outline_for(roles[role], bg, minimum)
    for role in LINE_ROLES:
        if role in roles:
            fills[role] = darken_to_contrast(roles[role], bg, minimum=minimum)
    return fills, outlines


def high_contrast_variant(entry, minimum=TARGET):
    """Return a new vocabulary entry '<id>_hc' with outlines and darker roads."""
    entry = deepcopy(entry)
    original_id = entry['id']
    fills, outlines = high_contrast_roles(entry['map_roles'], minimum)
    entry['id'] = f"{original_id[:61]}_hc"
    entry['name'] = f"{entry['name']} · Alto contrasto"
    entry['short'] = f"{entry.get('short', entry['name'])} HC"
    entry['map_roles'] = fills
    entry['outlines'] = outlines
    # Show the five actual renderer fills in every high-contrast variant.
    # The base entry (including photo/user-sampled swatches) stays unchanged.
    ordered_roles = ('water', 'green', 'built', 'accent', 'roads')
    if all(role in fills for role in ordered_roles):
        entry['swatches'] = [{'hex': fills[role], 'order': i}
                              for i, role in enumerate(ordered_roles, 1)]
    entry['variant_of'] = original_id
    entry['variant'] = 'high_contrast'
    entry['accessibility_note'] = (
        'Variante con contorni >= 3:1 rispetto a sfondo e riempimento e strade scurite. '
        'Migliora la leggibilita dei bordi; non certifica la mappa finale.')
    return entry


def report(roles, outlines=None):
    """Small table used by tests and the palette editor."""
    roles = {k: clean_hex(v) for k, v in roles.items()}
    bg = roles.get('background', '#FFFFFF')
    rows = []
    for role, hx in roles.items():
        if role == 'background':
            continue
        out = (outlines or {}).get(role)
        rows.append({
            'role': role, 'fill': hx,
            'fill_vs_background': round(contrast_ratio(hx, bg), 2),
            'outline': out,
            'outline_vs_background': round(contrast_ratio(out, bg), 2) if out else None,
            'outline_vs_fill': round(contrast_ratio(out, hx), 2) if out else None,
        })
    return rows
