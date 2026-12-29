"""Pure-Python bridge between EnviroStyle palette roles and symbol presets.

Only simple EnviroStyle symbols can be recolored losslessly. Native multi-layer
QGIS symbols are deliberately left untouched so no embedded effects are lost.
"""
from __future__ import annotations

from .envirostyle.high_contrast import darken_to_contrast, outline_for
from .envirostyle.matching import clean_hex

ROLE_BY_ID = {
    'monitoring': 'accent', 'hospital': 'accent', 'tree': 'green',
    'infrastructure': 'built', 'watercourse': 'water', 'road': 'roads',
    'trail': 'green', 'boundary': 'accent', 'vegetation': 'green',
    'residential': 'built', 'risk': 'accent', 'protected': 'green',
    'barrier': 'accent', 'car_street': 'roads', 'pedestrian': 'green', 'cycleway': 'accent',
    'future_park': 'green', 'future_housing': 'built',
    # not a palette role: the railway keeps its dark grey, so the white dashes stay readable
    'railway': 'railway',
}
ROLE_TERMS = (
    ('water', ('hydro', 'river', 'stream', 'fium', 'acqu', 'idr', 'lake', 'lag', 'canal')),
    ('roads', ('road', 'strad', 'highway', 'rail', 'viabil', 'trasport')),
    ('green', ('green', 'veget', 'tree', 'forest', 'bosch', 'park', 'alber', 'verde')),
    ('built', ('building', 'edific', 'urban', 'residen', 'infrastrutt')),
    ('accent', ('risk', 'rischio', 'hazard', 'fran', 'ospedal', 'hospital', 'health', 'sanit')),
)


def symbol_role(spec):
    """Use explicit builtin intent first, fall back to weak textual clues."""
    identifier = str(spec.get('id', '')).casefold()
    if identifier in ROLE_BY_ID:
        return ROLE_BY_ID[identifier]
    text = ' '.join((str(spec.get('name', '')), str(spec.get('category', '')))).casefold()
    for role, clues in ROLE_TERMS:
        if any(term in text for term in clues):
            return role
    return {'line':'roads', 'point':'accent', 'polygon':'built'}.get(spec.get('kind'), 'accent')


def harmonize_symbol_spec(spec, palette):
    """Return (new_spec, role, changed), never mutate the original.

    Palette is the *effective* palette currently shown in Palette Studio.
    Native QGIS symbol XML is protected from lossy transformations.
    """
    copy = dict(spec)
    role = symbol_role(copy)
    roles = palette.get('map_roles') or {}
    if copy.get('native_xml') or role not in roles or not roles.get('background'):
        return copy, role, False
    base = clean_hex(roles[role])
    background = clean_hex(roles['background'])
    outline = (palette.get('outlines') or {}).get(role)
    kind = copy.get('kind')
    if kind == 'line':
        base = darken_to_contrast(base, background, minimum=3.0)
    elif kind == 'point':
        base = darken_to_contrast(base, background, minimum=3.0)
    if kind != 'line':
        # Default symbols receive an outline related to the current palette;
        # existing shapes, sizes, line patterns and fill patterns stay intact.
        outline = outline or outline_for(base, background)
        copy['outline_color'] = clean_hex(outline).upper()
    copy['color'] = base.upper()
    return copy, role, True
