"""Pure-Python bridge between EnviroStyle palette roles and symbol presets.

Only simple EnviroStyle symbols can be recolored losslessly. Native multi-layer
QGIS symbols are deliberately left untouched so no embedded effects are lost.
"""
from __future__ import annotations

from .envirostyle.high_contrast import darken_to_contrast, outline_for
from .envirostyle.matching import _make_oklch, clean_hex, to_oklch

ROLE_BY_ID = {
    'monitoring': 'accent', 'hospital': 'accent', 'tree': 'green',
    'infrastructure': 'built', 'watercourse': 'water', 'road': 'roads',
    'trail': 'green', 'boundary': 'accent', 'vegetation': 'green',
    'residential': 'built', 'risk': 'accent', 'protected': 'green',
    'barrier': 'accent', 'car_street': 'roads', 'pedestrian': 'green', 'cycleway': 'accent',
    'future_park': 'green', 'future_housing': 'built',
    'school': 'accent', 'parking': 'accent', 'stop': 'accent', 'monument': 'accent', 'spring_well': 'water',
    'motorway': 'roads', 'trunk_road': 'roads', 'secondary_road': 'roads', 'local_road': 'roads', 'dirt_road': 'roads',
    'tram': 'accent', 'metro': 'accent', 'bus_line': 'accent', 'ferry': 'water', 'water_network': 'water',
    'lake': 'water', 'farmland': 'green',
    # not a palette role: the railway keeps its dark grey, so the white dashes stay readable
    'railway': 'railway', 'station': 'railway',
    # quiet by nature: see _quiet()
    'power_line': 'neutral', 'contour': 'neutral', 'parcel': 'neutral',
}
# drawn like the roads by type (road_classes.py), so a motorway is the same in both
ROAD_CLASS = {'motorway': 'motorway', 'trunk_road': 'trunk', 'secondary_road': 'secondary', 'local_road': 'local', 'dirt_road': 'track'}
ROLE_TERMS = (
    ('water', ('hydro', 'river', 'stream', 'fium', 'acqu', 'idr', 'lake', 'lag', 'canal')),
    ('roads', ('road', 'strad', 'highway', 'rail', 'viabil', 'trasport')),
    ('green', ('green', 'veget', 'tree', 'forest', 'bosch', 'park', 'alber', 'verde')),
    ('built', ('building', 'edific', 'urban', 'residen', 'infrastrutt')),
    ('accent', ('risk', 'rischio', 'hazard', 'fran', 'ospedal', 'hospital', 'health', 'sanit')),
)


def _quiet(spec, background):
    """Parcels are the paper with a thin border; contours and power lines keep their colour, only readable on this paper."""
    if spec['kind'] == 'polygon':
        return {'color': background, 'outline_color': clean_hex(outline_for(background, background)).upper()}
    return {'color': clean_hex(darken_to_contrast(spec['color'], background, minimum=1.8)).upper()}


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
    if role == 'neutral' and roles.get('background') and not copy.get('native_xml'):
        copy.update(_quiet(copy, clean_hex(roles['background']).upper()))
        return copy, role, True
    if copy.get('native_xml') or role not in roles or not roles.get('background'):
        return copy, role, False
    if copy.get('id') in ROAD_CLASS:
        from .envirostyle.road_classes import road_styles
        style = road_styles(roles)[ROAD_CLASS[copy['id']]]
        copy.update(color=style['fill'].upper(), outline_color=(style['casing'] or copy['outline_color']).upper())
        return copy, role, True
    base = clean_hex(roles[role])
    if copy.get('id') == 'farmland':        # straw, as light as the green of the palette: a field is not a wood
        light, chroma, _hue = to_oklch(base)
        base = _make_oklch(light, max(.05, chroma), 98)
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
        copy['outline_color'] = '#FFFFFF' if str(copy.get('shape')).startswith('icon_') else clean_hex(outline).upper()
    copy['color'] = base.upper()
    return copy, role, True
