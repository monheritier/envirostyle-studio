"""Road hierarchy: recognise the type of each road and give it a cartographic style.

Pure Python (no QGIS). Understands OpenStreetMap / Geofabrik / Overture values
(motorway, trunk, primary...) and Italian ones (autostrada, statale, provinciale,
comunale, strada storica, sterrata, ciclabile, sentiero...).

Styles follow the classic road-map hierarchy: dark casings drawn under every
fill, warm colours that cool down and lighten as the road gets smaller, quiet
dashed lines for tracks, cycleways and paths, and a paved look (fine dots on
sand) for historic streets. Colours are derived from the active palette, so the
roads stay in tune with the rest of the map.
"""
from __future__ import annotations

from collections import Counter

from .matching import _make_oklch, clean_hex, to_oklch

# (key, Italian legend label), from the most to the least important
CLASSES = (
    ('motorway', 'Autostrada'),
    ('trunk', 'Strada statale / superstrada'),
    ('primary', 'Strada principale / regionale'),
    ('secondary', 'Strada provinciale'),
    ('tertiary', 'Strada comunale / di quartiere'),
    ('local', 'Strada locale'),
    ('historic', 'Strada storica / lastricata'),
    ('pedestrian', 'Zona pedonale'),
    ('service', 'Strada di servizio'),
    ('track', 'Strada sterrata / interpoderale'),
    ('cycleway', 'Pista ciclabile'),
    ('path', 'Sentiero / percorso pedonale'),
    ('other', 'Altre strade'),
)
LABELS = dict(CLASSES)
ORDER = [key for key, _label in CLASSES]

_EXACT = {
    'motorway': 'motorway', 'motorway_link': 'motorway', 'autostrada': 'motorway', 'autostrade': 'motorway',
    'trunk': 'trunk', 'trunk_link': 'trunk', 'expressway': 'trunk',
    'primary': 'primary', 'primary_link': 'primary',
    'secondary': 'secondary', 'secondary_link': 'secondary',
    'tertiary': 'tertiary', 'tertiary_link': 'tertiary',
    'residential': 'local', 'unclassified': 'local', 'living_street': 'local', 'road': 'local',
    'street': 'local', 'minor': 'local',
    'pedestrian': 'pedestrian', 'footway_area': 'pedestrian',
    'service': 'service', 'services': 'service', 'driveway': 'service', 'parking_aisle': 'service',
    'track': 'track', 'unpaved': 'track',
    'cycleway': 'cycleway', 'cycle': 'cycleway', 'bike': 'cycleway',
    'path': 'path', 'footway': 'path', 'footpath': 'path', 'steps': 'path', 'bridleway': 'path',
    'sidewalk': 'path', 'crosswalk': 'path', 'trail': 'path',
}
# Italian (and a few generic) words, checked in this order
_WORDS = (
    ('historic', ('storic', 'romana', 'romano', 'consolar', 'basolat', 'acciottol', 'lastricat', 'tratturo',
                  'historic', 'antica via', 'via antica')),
    ('motorway', ('autostrad', 'motorway', 'raccordo autostr')),
    ('trunk', ('statale', 'superstrad', 'tangenzial', 'extraurbana princ', 'trunk', 'expressway')),
    ('primary', ('regional', 'principal', 'primar', 'arteria')),
    ('secondary', ('provincial', 'secondar')),
    ('tertiary', ('comunal', 'quartiere', 'scorrimento', 'terziar', 'tertiar')),
    ('pedestrian', ('pedonal', 'pedestrian', 'ztl')),
    ('service', ('serviz', 'accesso', 'parchegg', 'service')),
    ('track', ('sterrat', 'interpoder', 'vicinal', 'campestr', 'forestal', 'carrareccia', 'track', 'bianca')),
    ('cycleway', ('ciclab', 'ciclopedonal', 'cycle', 'bici')),
    ('path', ('sentier', 'mulattier', 'scalinat', 'escursion', 'footway', 'path', 'steps')),
    ('local', ('local', 'residenz', 'urbana', 'vicolo', 'privat', 'residential', 'unclassified')),
)
# surfaces of old paved streets (OSM / Overture and Italian)
HISTORIC_SURFACES = ('sett', 'cobblestone', 'unhewn_cobblestone', 'paving_stones', 'cobblestone:flattened',
                     'basolato', 'acciottolato', 'lastricato', 'porfido', 'sampietrini')
# classes that a historic surface turns into 'historic'
HISTORIC_ELIGIBLE = ('local', 'pedestrian', 'tertiary', 'service', 'other')

TYPE_FIELDS = ('fclass', 'highway', 'class', 'road_class', 'roadclass', 'road_type', 'type', 'tipo',
               'tipo_strada', 'tipologia', 'classe', 'classifica', 'categoria', 'cat', 'gerarchia', 'kind')
SURFACE_FIELDS = ('surface', 'superficie', 'pavimentazione', 'fondo')
TUNNEL_FIELDS = ('is_tunnel', 'tunnel', 'galleria', 'in_galleria')
# zoomed-out limit of each class (scale denominator); None: always drawn
VISIBLE_DOWN_TO = {'tertiary': 150000, 'local': 60000, 'historic': 60000, 'pedestrian': 60000,
                   'service': 25000, 'track': 50000, 'cycleway': 25000, 'path': 25000, 'other': 25000}
# line widths are designed for 1:10 000 and follow the scale within these limits
# (where no map scale is known, e.g. legend patches, the designed width is kept)
WIDTH_SCALE_EXPRESSION = 'min(2.2, max(0.35, (10000 / coalesce(@map_scale, 10000)) ^ {k}))'
MAJOR = ('motorway', 'trunk', 'primary', 'secondary')


def width_scale_expression(cls):
    """Main roads thin out more slowly than minor streets when zooming out."""
    return WIDTH_SCALE_EXPRESSION.format(k=0.45 if cls in MAJOR else 0.6)
RAIL_FIELDS = ('railway', 'ferrovia')
HISTORIC_FIELDS = ('historic', 'storico', 'storica')


def classify(value):
    """The road class of one value, or None when it says nothing about roads."""
    if value is None:
        return None
    text = str(value).strip().casefold()
    if not text or text in ('null', 'none') or 'sovrascorr' in text:      # a thrust fault, not a "strada di scorrimento"
        return None
    key = text.replace(' ', '_').replace('-', '_')
    if key in _EXACT:
        return _EXACT[key]
    if key.startswith('track_grade') or key.startswith('track'):
        return 'track'
    if key.endswith('_link') and key[:-5] in _EXACT:
        return _EXACT[key[:-5]]
    for cls, words in _WORDS:
        if any(word in text for word in words):
            return cls
    return None


def is_historic_surface(value):
    return value is not None and str(value).strip().casefold() in HISTORIC_SURFACES


def _filled(values):
    return [v for v in values if v is not None and str(v).strip() not in ('', 'NULL', 'None')]


def is_railway(samples):
    """Most features say what kind of railway they are (OpenStreetMap 'railway'): tracks, not roads."""
    return any(str(name).casefold() in RAIL_FIELDS and len(_filled(values)) > len(values) / 2
               for name, values in samples.items())


def _is_tag_list(value):
    """All the other tags in one text ('{"a":"b"}' or '"a"=>"b"'): words in it are not the type of the road."""
    text = str(value).lstrip()
    return text.startswith('{') or '=>' in text


def find_type_field(samples):
    """samples: {field name: [values]}. Return (field, share of recognised values) or (None, 0)."""
    best = (None, 0.0, -1)
    if is_railway(samples):
        return None, 0.0
    for name, values in samples.items():
        values = _filled(values)
        if not values or any(_is_tag_list(v) for v in values):
            continue
        times = Counter(str(v) for v in values)       # each different value is read once, however many features have it
        classes = {v: classify(v) for v in times}
        share = sum(n for v, n in times.items() if classes[v] is not None) / len(values)
        distinct = len(set(classes.values()) - {None})
        lowered = str(name).casefold()
        bonus = 1 if lowered in TYPE_FIELDS else 0
        if share >= 0.5 and (distinct >= 2 or bonus) and (share + 0.2 * bonus, distinct) > (best[1], best[2]):
            best = (name, share + 0.2 * bonus, distinct)
    return (best[0], min(1.0, best[1])) if best[0] else (None, 0.0)


def find_field(names, candidates):
    lowered = {str(n).casefold(): n for n in names}
    return next((lowered[c] for c in candidates if c in lowered), None)


# ------------------------------------------------------------------ styles
_DEFAULT_ROLES = {'background': '#F4F1EA', 'roads': '#7F7A71', 'accent': '#C8644E'}


def _l(hex_code):
    return to_oklch(hex_code)[0]


def road_styles(roles=None):
    """{class: style} for the given palette roles (map_roles of an EnviroStyle palette).

    A style: fill, casing (or None), width and casing_width in mm, dash (mm pattern or
    None), dots (colour of the paving dots, historic only), centre (motorway centre
    line), order (drawing order of the fill; casings are all drawn first)."""
    roles = dict(_DEFAULT_ROLES, **{k: v for k, v in (roles or {}).items() if v})
    bg = clean_hex(roles['background'])
    ink = clean_hex(roles['roads'])
    bg_l, bg_c, bg_h = to_oklch(bg)
    dark = bg_l < 0.5
    acc_l, acc_c, acc_h = to_oklch(clean_hex(roles['accent']))
    # quiet palettes give quieter roads; vivid ones a little more colour
    mood = max(0.65, min(1.15, acc_c / 0.12)) if acc_c > 0.02 else 0.8
    # the motorway takes the warm accent hue when the palette has one, else terracotta
    warm = acc_h if (acc_h <= 60 or acc_h >= 345) and acc_c > 0.05 else 28.0

    # a palette of greys (its water is an exact grey): the bigger the road, the darker the grey, and no colour
    water = clean_hex(roles.get('water') or '#4C9BC1')
    grey = water[1:3] == water[3:5] == water[5:7]
    ink_c, ink_h = to_oklch(ink)[1:]

    def tone(L, C, H):
        if grey:
            return _make_oklch(L, min(ink_c, 0.018), ink_h)
        return _make_oklch(L, C * mood, H)

    def casing(fill_hex, drop=0.30):
        L, C, H = to_oklch(fill_hex)
        return _make_oklch(max(0.18, L - drop), min(C * 0.8, 0.12), H)

    paper = _make_oklch(min(0.995, bg_l + 0.04), min(bg_c, 0.012), bg_h) if not dark else _make_oklch(0.42, 0.01, bg_h)
    minor_casing = _make_oklch(min(0.78, max(0.55, _l(ink) + 0.12)), min(to_oklch(ink)[1], 0.03), to_oklch(ink)[2]) \
        if not dark else _make_oklch(0.25, 0.01, bg_h)
    hierarchy = (   # class, lightness, chroma, hue, width, pass
        ('motorway', 0.68, 0.135, warm, 1.45, 7),
        ('trunk', 0.76, 0.13, warm + 22, 1.25, 6),
        ('primary', 0.84, 0.115, warm + 50, 1.10, 5),
        ('secondary', 0.92, 0.085, warm + 68, 0.95, 4),
    )
    if grey and not dark:
        hierarchy = [(row[0], L, *row[2:]) for row, L in zip(hierarchy, (0.50, 0.60, 0.71, 0.82))]
    styles = {}
    for cls, L, C, H, width, order in hierarchy:
        fill = tone(L if not dark else L - 0.25, C, H)
        styles[cls] = {'fill': fill, 'casing': casing(fill, 0.34 if cls == 'motorway' else 0.30),
                       'width': width, 'casing_width': width + 0.34, 'dash': None, 'dots': None,
                       'centre': None, 'order': order}
    styles['motorway']['centre'] = styles['motorway']['casing']
    for cls, width, order in (('tertiary', 0.82, 3), ('local', 0.62, 2), ('service', 0.36, 1)):
        styles[cls] = {'fill': paper, 'casing': minor_casing, 'width': width,
                       'casing_width': width + (0.3 if cls != 'service' else 0.22),
                       'dash': None, 'dots': None, 'centre': None, 'order': order}
    sand = tone(0.90 if not dark else 0.55, 0.045, 75)
    sepia = _make_oklch(0.52 if not dark else 0.80, 0.06 if not grey else min(ink_c, 0.018), 55 if not grey else ink_h)
    styles['historic'] = {'fill': sand, 'casing': sepia, 'width': 0.72, 'casing_width': 1.0,
                          'dash': None, 'dots': sepia, 'centre': None, 'order': 2}
    styles['pedestrian'] = {'fill': _make_oklch(min(0.97, bg_l), 0.015, bg_h) if not dark else _make_oklch(0.38, 0.01, bg_h),
                            'casing': minor_casing, 'width': 0.62, 'casing_width': 0.86,
                            'dash': None, 'dots': None, 'centre': None, 'order': 2}
    for cls, L, C, H, width, dash in (('track', 0.55, 0.07, 62, 0.42, (2.2, 1.0)),
                                      ('cycleway', 0.56, 0.10, 232, 0.36, (1.4, 0.8)),
                                      ('path', 0.52, 0.05, 115, 0.30, (0.7, 0.7))):
        styles[cls] = {'fill': tone(L if not dark else L + 0.2, C, H), 'casing': None, 'width': width,
                       'casing_width': 0, 'dash': dash, 'dots': None, 'centre': None, 'order': 1}
    styles['other'] = {'fill': minor_casing, 'casing': None, 'width': 0.3, 'casing_width': 0,
                       'dash': None, 'dots': None, 'centre': None, 'order': 1}
    return styles
