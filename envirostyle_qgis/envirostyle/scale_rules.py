"""Zoom-dependent visibility: which layers to show down to which scale.

Pure Python, no QGIS. A rule is the largest scale denominator at which a layer
is still drawn ("visible up to 1:25 000"); None means always visible. The
same rule feeds QGIS (layer scale visibility), GeoServer (SLD scale
denominators) and web maps (zoom levels), so it is written once.
"""
import math

from .core import detect_role, normalize

# The choices offered in the Studio, from the most detailed.
SCALE_STEPS = (5000, 10000, 25000, 50000, 100000, 250000, 500000, 1000000)

# Whole words in the layer name, checked in this order; first match wins.
_BY_NAME = (
    (('civico', 'civici', 'address', 'addresses', 'indirizzi', 'numeri civici', 'housenumber'), 10000),
    (('edificio', 'edifici', 'building', 'buildings', 'fabbricati', 'fabbricato', 'gebaude', 'batiments',
      'edificios', 'edificacoes'), 25000),
    (('sentiero', 'sentieri', 'footpath', 'footpaths', 'path', 'paths', 'pedonale', 'pedonali',
      'ciclabile', 'ciclabili', 'cycleway', 'cycleways'), 25000),
    (('alberi', 'albero', 'alberature', 'tree', 'trees', 'arbres', 'arboles', 'baume'), 10000),
    (('strade secondarie', 'secondary roads', 'minor roads', 'local roads', 'strade locali',
      'residential roads', 'vie', 'streets'), 50000),
    (('ferrovia', 'ferrovie', 'rail', 'railway', 'railways', 'tram', 'metro', 'subway'), 250000),
    (('confine', 'confini', 'boundary', 'boundaries', 'limiti', 'limite', 'comune', 'comuni',
      'provincia', 'province', 'regione', 'regioni', 'district', 'districts', 'quartiere', 'quartieri',
      'municipality', 'municipalities', 'admin', 'administrative', 'bezirke', 'circoscrizioni'), None),
    # monitoring networks and sites are usually what the map is about
    (('stazione', 'stazioni', 'station', 'stations', 'monitoraggio', 'monitoring', 'centralina', 'centraline',
      'sensore', 'sensori', 'sensor', 'sensors', 'pozzi', 'wells', 'scarichi', 'discharges'), None),
    (('autostrada', 'autostrade', 'motorway', 'motorways', 'highway', 'highways',
      'strade principali', 'main roads', 'primary roads'), None),
)

# By semantic role, when the name has no stronger hint.
_BY_ROLE = {
    'base_buildings': 25000, 'residential': 25000, 'commercial': 25000, 'industrial': 50000,
    'rail_infrastructure': 250000,
    'parks': 100000, 'open_space': 100000, 'sports_grounds': 50000,
    'water': None,
}


def _has_word(norm, words):
    padded = f' {norm} '
    return any(f' {normalize(w)} ' in padded for w in words)


def suggest_max_scale(layer_name, geometry=None):
    """Suggested largest scale denominator for a layer, or None for always visible.

    geometry: 'point', 'line', 'polygon' or None. Unknown layers stay always
    visible, except points, which crowd the map when zoomed out.
    """
    norm = normalize(layer_name or '')
    for words, scale in _BY_NAME:
        if _has_word(norm, words):
            return scale
    role = detect_role(norm, partial=True)
    if role in _BY_ROLE:
        return _BY_ROLE[role]
    if _has_word(norm, ('strada', 'strade', 'road', 'roads', 'viabilita', 'street')):
        return 100000
    if geometry == 'point':
        return 25000
    return None


# QGIS and SLD exclude the limit itself, and a map drawn "at 1:25 000" is
# often a hair smaller once its size is rounded to pixels. 1% more keeps the
# layer at its own scale, at any resolution.
STORED_MARGIN = 1.01


def stored_scale(max_scale):
    """The value written to QGIS (and SLD) for "visible down to 1:max_scale"."""
    return int(round(max_scale * STORED_MARGIN)) if max_scale else None


def rule_from_stored(value):
    """Inverse of stored_scale; a value set by hand in QGIS is kept as it is."""
    if not value or value <= 0:
        return None
    value = int(round(value))
    step = next((s for s in SCALE_STEPS if abs(value - s * STORED_MARGIN) <= 1), None)
    return step or value


def describe(max_scale):
    """'1:25 000' with a thin space, readable in every language; None -> None."""
    if not max_scale:
        return None
    return '1:' + format(int(max_scale), ',').replace(',', ' ')


def nearest_step(max_scale):
    """The SCALE_STEPS entry closest to a scale from the project (log distance)."""
    if not max_scale:
        return None
    return min(SCALE_STEPS, key=lambda s: abs(math.log(s) - math.log(max_scale)))


def zoom_for_scale(scale, latitude=0.0, tile_size=256, dpi=90.7):
    """Web Mercator zoom level shown at a scale (OGC 0.28 mm pixel by default).

    Used to turn a QGIS/GeoServer scale rule into minzoom for Leaflet,
    OpenLayers and MapLibre. Returns a float; callers round it to their needs.
    """
    meters_per_pixel = scale * 0.0254 / dpi
    world = 2 * math.pi * 6378137 * math.cos(math.radians(latitude))
    return max(0.0, math.log2(world / (tile_size * meters_per_pixel)))
