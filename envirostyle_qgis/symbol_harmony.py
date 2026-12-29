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
    # geology in the ink of the map; landslides and burnt ground keep their earth and red; the civil protection colours are a standard
    'fault': 'neutral', 'normal_fault': 'neutral', 'thrust': 'neutral', 'dextral_fault': 'neutral', 'sinistral_fault': 'neutral',
    'inferred_fault': 'neutral', 'section_trace': 'neutral', 'scarp': 'neutral', 'levee': 'neutral', 'evacuation': 'neutral',
    'bedding': 'neutral', 'borehole': 'neutral', 'landslide_point': 'neutral', 'flow': 'water', 'flood_area': 'water',
    'landslide_area': 'ground', 'burnt_area': 'ground', 'assembly_point': 'standard', 'camp': 'standard', 'staging_point': 'standard',
    'gate': 'standard', 'hydrant': 'standard', 'assembly_zone': 'standard', 'staging_zone': 'standard', 'camp_zone': 'standard',
    # crops keep their hue at the lightness of the palette's green: straw, olive, vine, water
    'arable': 'crop', 'vineyard': 'crop', 'olive_grove': 'crop', 'orchard': 'crop', 'rice_field': 'crop', 'pasture': 'crop',
    'greenhouse': 'crop', 'irrigated_area': 'crop', 'hedgerow': 'green', 'dry_wall': 'neutral', 'canal': 'standard',
    'farm': 'green', 'livestock': 'green', 'beehive': 'green',
    'arch_site': 'accent', 'arch_find': 'accent', 'burial': 'accent', 'ancient_settlement': 'accent', 'megalith': 'accent', 'ancient_fort': 'accent',
    'old_wall': 'neutral', 'hypothesis': 'neutral', 'ancient_road': 'neutral', 'dig_cut': 'neutral', 'dig_limit': 'neutral',
    'dig_area': 'accent', 'arch_area': 'ground', 'sherd_area': 'ground', 'masonry': 'ground', 'burial_area': 'ground',
    'fauna_sighting': 'green', 'flora_station': 'accent', 'nest': 'accent', 'invasive': 'accent', 'wildlife_crossing': 'green', 'camera_trap': 'green',
    'eco_corridor': 'green', 'fauna_barrier': 'neutral', 'transect': 'neutral', 'core_area': 'standard', 'buffer_zone': 'ground',
    'stepping_stone': 'ground', 'habitat_area': 'ground', 'dune': 'ground',
    # sea marks have the colours of the buoyage system on any paper
    'buoy_port': 'standard', 'buoy_starboard': 'standard', 'buoy_north': 'standard',
    'buoy_east': 'standard', 'buoy_south': 'standard', 'buoy_west': 'standard',
    'buoy_danger': 'standard', 'buoy_safe': 'standard', 'buoy_special': 'standard',
    'mooring': 'water', 'cetacean': 'water', 'sea_turtle': 'water', 'isobath': 'neutral', 'sea_cable': 'neutral', 'sea_pipe': 'neutral',
    'shore_erosion': 'neutral', 'shore_advance': 'neutral', 'breakwater': 'neutral', 'sea_lane': 'neutral', 'seagrass': 'ground', 'coral': 'ground',
    'sand_bottom': 'ground', 'mud_bottom': 'ground', 'gravel_bottom': 'ground', 'rock_bottom': 'ground', 'aquaculture': 'ground', 'no_anchor': 'ground',
    # town planning and tourism
    'building_site': 'accent', 'stage': 'accent', 'winery': 'accent', 'photo_point': 'accent', 'stargazing': 'accent',
    'trailhead': 'green', 'green_link': 'green',
    'spa': 'water', 'canoe_launch': 'water', 'canoe_route': 'water',
    'cable_station': 'railway',
    'plan_limit': 'neutral', 'building_line': 'neutral', 'building_limit': 'neutral', 'planned_road': 'neutral', 'view_axis': 'neutral',
    'active_front': 'neutral', 'walking_route': 'neutral', 'horse_trail': 'neutral', 'wine_route': 'neutral', 'via_ferrata': 'neutral',
    'nordic_ski': 'neutral', 'cableway': 'neutral',
    'scenic_road': 'standard', 'ski_run': 'standard', 'implementing_plan': 'standard',
    'historic_centre': 'ground', 'public_services': 'ground', 'productive_area': 'ground', 'commercial_area': 'ground', 'regeneration': 'ground',
    'landscape_constraint': 'ground', 'no_build': 'ground', 'respect_area': 'ground', 'ski_area': 'ground', 'beach_concession': 'ground',
    'campsite_area': 'ground', 'tourist_district': 'ground',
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
    quiet = {'color': clean_hex(darken_to_contrast(spec['color'], background, minimum=1.8 if spec.get('id') in ('contour', 'power_line', 'isobath') else 4)).upper()}
    if spec.get('shape') == 'icon_bedding':
        quiet['outline_color'] = background       # a halo of the paper, not a plate
    return quiet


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
    if role == 'ground' and roles.get('background') and not copy.get('native_xml'):
        background = clean_hex(roles['background'])
        if to_oklch(background)[0] >= 0.5:
            return copy, role, False
        _light, chroma, hue = to_oklch(copy['outline_color'])       # on a dark map, the same earth in the dark
        copy.update(color=_make_oklch(.36, chroma * .6, hue).upper(),
                    outline_color=clean_hex(darken_to_contrast(copy['outline_color'], background, minimum=4)).upper())
        return copy, role, True
    if role == 'crop' and roles.get('background') and roles.get('green') and not copy.get('native_xml'):
        light, chroma, _hue = to_oklch(clean_hex(roles['green']))
        fill = _make_oklch(light, min(.09, max(.04, chroma)), to_oklch(copy['color'])[2])
        copy.update(color=fill.upper(), outline_color=clean_hex(darken_to_contrast(copy['outline_color'], fill, minimum=3)).upper())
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
