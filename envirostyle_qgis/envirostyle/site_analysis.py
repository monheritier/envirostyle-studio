"""Site analyses: one subject in colour over a map that goes quiet.

Pure Python (no QGIS). The Assistant says what each layer is about; from its reading this module works
out which analyses the open map can carry, in the order that suits the purpose of the map, and what is
missing for the others. Nothing is invented: an analysis without its data is not proposed.

Densities are the share of ground covered by buildings within a square of 150 m around each building,
with fixed limits, so that two maps can be compared.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict

CELL = 50                       # metres: a square of 3 x 3 cells around each building
DENSITY = ((50, 'high'), (30, 'medium'), (0, 'low'))        # % of ground covered, from
AGES = ((2020, 'y2020'), (1990, 'y1990'), (1950, 'y1950'), (0, 'before'))
MAX_BUILDINGS = 80000

QUIET = {'background': '#F4F3F1', 'ground': '#ECEAE6', 'line': '#CFCDCA', 'built': '#FCFCFB', 'built_line': '#BBB2AB',
         'green': '#E6E6E1', 'water': '#DFE2E3', 'roads': '#DCD9D5', 'rail': '#C4C0BB', 'poi': '#BBB2AB'}

# id: name, what it is for, classes (key, legend label, colour), roles for the drawn sample card
ANALYSES = {
    'density': {
        'name': 'Densità edificata', 'why': 'Dove si è già costruito molto e dove c’è ancora spazio.',
        'needs': 'un layer con gli edifici',
        'classes': (('high', 'Alta (oltre il 50 % del suolo)', '#AD5F57'), ('medium', 'Media (30–50 %)', '#DF8A80'),
                    ('low', 'Bassa (sotto il 30 %)', '#F3D3C2'))},
    'age': {
        'name': 'Età degli edifici', 'why': 'Gli strati storici, i vincoli possibili e cosa si può riusare o rinnovare.',
        'needs': 'un layer di edifici con l’anno di costruzione',
        'classes': (('y2020', 'Dal 2020', '#CEEA9F'), ('y1990', '1990–2019', '#6FA36C'), ('y1950', '1950–1989', '#F6E878'),
                    ('before', 'Prima del 1950', '#F0B4BF'), ('unknown', 'Anno non indicato', '#E4E1DD'))},
    'green_blue': {
        'name': 'Verde e acqua', 'why': 'L’accesso al verde, le connessioni ecologiche e il fresco d’estate.',
        'needs': 'un layer di parchi, alberi o acqua',
        'classes': (('trees', 'Alberi', '#5E7F5A'), ('green', 'Verde', '#A3CD9F'), ('water', 'Acqua', '#97CBCE'))},
    'mobility': {
        'name': 'Mobilità e connessioni', 'why': 'Come si arriva, dove mancano collegamenti e quali sono le barriere.',
        'needs': 'un layer di strade o percorsi',
        'classes': (('car', 'Strade carrabili', '#9BD5E4'), ('foot', 'Rete pedonale', '#4B78C2'), ('cycle', 'Rete ciclabile', '#EE8FA8'),
                    ('barrier', 'Non accessibile', '#6C0820'))},
    'potential': {
        'name': 'Potenziale urbano', 'why': 'Le aree poco usate che possono diventare parco, case o altro.',
        'needs': 'un layer con le aree da trasformare (per esempio «potenziale parco», «area dismessa»)',
        'classes': (('park', 'Possibile parco pubblico', '#B0C59C'), ('housing', 'Possibili abitazioni', '#A9ABC6'),
                    ('reuse', 'Area da riusare', '#E3B98A'))},
}
SAMPLE = {'density': ('built', 'high'), 'age': ('built', 'y1990'), 'green_blue': ('green', 'green'),
          'mobility': ('roads', 'foot'), 'potential': ('green', 'park')}
# what comes first for each purpose the Assistant recognises (map_goals.GOALS)
ORDER = {'generic': ('green_blue', 'mobility', 'density', 'age', 'potential'),
         'urban_planning': ('density', 'potential', 'age', 'mobility', 'green_blue'),
         'environment': ('green_blue', 'density', 'mobility', 'potential', 'age'),
         'mobility': ('mobility', 'density', 'green_blue', 'age', 'potential'),
         'healthcare': ('mobility', 'green_blue', 'density', 'age', 'potential')}

YEAR_NAMES = re.compile(r'(?:^|[^a-z])(?:anno|year|yoc|baujahr|annee|ano|epoca|epoch|built|start_date|costruzione|construction|constr)')
YEAR = re.compile(r'(?<!\d)(1[0-9]{3}|20[0-9]{2})(?!\d)')
CYCLE = re.compile(r'cicl|cycl|bike|bici|radweg|velo')
FOOT = re.compile(r'pedon|pedestr|foot|walk|sentier|marciap|fussweg|pieton|peaton')
TREES = re.compile(r'alber|tree|baum|arbre|arbol|arvore')
BARRIER = re.compile(r'barrier|ostacol|inaccess|non.?access|not.?access|obstac|hindern')
POTENTIAL = re.compile(r'potenzi|potenti|trasformaz|transform|dismess|brownfield|greenfield|vacant|underus|sottoutil|lott[io].liber|aree?.liber|'
                       r'riqualific|rigeneraz|regenerat|opportun')
USES = (('housing', re.compile(r'residen|abitaz|housing|allogg|wohn|logement|viviend')),
        ('park', re.compile(r'parc[oh]|park|verde|green(?!field)|giardin|garden')),
        ('reuse', re.compile(r'dismess|brownfield|greenfield|vacant|abbandon|abandon|derelict|riuso|reuse|underus|sottoutil|liber[oi]|landfill')))
UNUSED = re.compile(r'^(?:brownfield|greenfield|vacant|derelict|abandoned|dismess[oaei]|abbandonat[oaei]|area dismessa|lotto libero)$')


def plain(text):
    text = unicodedata.normalize('NFKD', str(text)[:300]).encode('ascii', 'ignore').decode()
    return re.sub(r'(?<=[a-z])(?=[A-Z])', '_', text).lower()


def year_of(value):
    """The first year written in a value ('1946-1960' is 1946), or None."""
    found = YEAR.search(str(value)) if value is not None else None
    return int(found.group(1)) if found else None


def age_class(year):
    return next(key for start, key in AGES if year >= start)


def year_field(samples, latest=2035):
    """The field with the year of construction: its name says so and most of its values are years."""
    best = (0, None)
    for name, values in samples.items():
        if not YEAR_NAMES.search(plain(name)):
            continue
        filled = [v for v in values if v is not None and str(v).strip() not in ('', 'NULL', '0')]
        years = [y for y in map(year_of, filled) if y and y <= latest]
        share = len(years) / len(filled) if filled else 0
        if len(years) >= max(1, len(values) * .1) and share >= .8 and share > best[0]:
            best = (share, name)
    return best[1]


def use_of(value):
    text = plain(value)
    return next((key for key, words in USES if words.search(text)), None)


def potential_of(name, samples, named=None):
    """{'field', 'values': {class: [values]}} or {'field': None, 'class'} of a layer of areas to transform, or None."""
    named = bool(POTENTIAL.search(plain(name))) if named is None else named      # the Assistant's word first
    for field, values in samples.items():
        filled = Counter(str(v) for v in values if v is not None and str(v).strip() not in ('', 'NULL'))
        if not filled or len(filled) > 60:
            continue
        found = defaultdict(list)
        for value in filled:
            if named:
                key = use_of(value)
            else:           # any land use table: only the values that say the place is unused
                key = 'reuse' if UNUSED.match(plain(value).strip()) else None
            if key:
                found[key].append(value)
        told = sum(filled[v] for group in found.values() for v in group)
        if found and (not named or told >= sum(filled.values()) / 2):
            return {'field': field, 'values': dict(found)}
    return {'field': None, 'class': use_of(name) or 'reuse'} if named else None


def subject(row):
    """The part a layer plays in the analyses: {analysis: class or True}. row: id, name, theme, geometry, year, potential, count."""
    theme, geometry, name = row['theme'], row['geometry'], plain(row['name'])
    said = row.get('part')                      # the Assistant's reading; the lists of words only without it

    def is_a(part, words):
        return bool(words.search(name)) if said is None else said == part
    out = {}
    if geometry == 'polygon' and row.get('potential'):
        out['potential'] = True
        if is_a('potential', POTENTIAL):
            return out                          # areas on paper: they are not the green or the houses of today
    if theme == 'built' and geometry == 'polygon':
        if 0 < row.get('count', 1) <= MAX_BUILDINGS:
            out['density'] = True
        if row.get('year'):
            out['age'] = True
    elif is_a('trees', TREES) and geometry == 'point':
        out['green_blue'] = 'trees'
    elif theme in ('green', 'water') and geometry in ('polygon', 'line'):
        out['green_blue'] = theme
    if is_a('barrier', BARRIER) and geometry in ('point', 'line'):
        out['mobility'] = 'barrier'
    elif geometry == 'line' and theme not in ('water', 'rail', 'boundary', 'green'):
        if is_a('cycle', CYCLE):
            out['mobility'] = 'cycle'
        elif is_a('foot', FOOT):
            out['mobility'] = 'foot'
        elif theme == 'roads':
            out['mobility'] = 'car'
    return out


def propose(rows, goal='generic'):
    """([analyses the map can carry], [the others]) in the order of the purpose of the map.

    Each one: {'id', 'layers': {layer id: class or True}, 'names': [layer names]}."""
    parts = {row['id']: subject(row) for row in rows}
    ready, missing = [], []
    for key in ORDER.get(goal, ORDER['generic']):
        layers = {lid: part[key] for lid, part in parts.items() if key in part}
        if key == 'mobility' and set(layers.values()) == {'barrier'}:
            layers = {}
        if layers:
            ready.append({'id': key, 'layers': layers, 'names': [r['name'] for r in rows if r['id'] in layers]})
        else:
            missing.append(key)
    return ready, missing


def coverage(buildings, cell=CELL):
    """{id: % of ground covered} from [(id, x, y, footprint m2)] in metres: buildings in the 3 x 3 cells around."""
    ground, at = defaultdict(float), {}
    for lid, x, y, area in buildings:
        at[lid] = (int(x // cell), int(y // cell))
        ground[at[lid]] += area
    whole, around = 9 * cell * cell, {}
    for col, row in set(at.values()):
        around[col, row] = sum(ground.get((col + i, row + j), 0) for i in (-1, 0, 1) for j in (-1, 0, 1))
    return {lid: min(100.0, 100 * around[place] / whole) for lid, place in at.items()}


def density_class(share, limits=None):
    return next(key for start, key in (limits or DENSITY) if share >= start)


def tuned(key, fixes=None):
    """An analysis with the corrections asked for: {'classes', 'limits', 'size'}. A changed limit has its own
    label, (text, values): translate the text, then put the values in (say())."""
    fixes = fixes or {}
    base = {'density': DENSITY, 'age': AGES}.get(key)
    asked = fixes.get('limits', {}).get(key)
    limits = tuple(asked) if asked else base
    colours = fixes.get('colours', {}).get(key, {})
    labels = {}
    if asked and key == 'density':
        high, medium = limits[0][0], limits[1][0]
        labels = {'high': ('Alta (oltre il {n} % del suolo)', {'n': high}), 'medium': ('Media ({a}–{b} %)', {'a': medium, 'b': high}),
                  'low': ('Bassa (sotto il {n} %)', {'n': medium})}
    elif asked:
        top = None
        for start, cls in limits:
            labels[cls] = ('Dal {n}', {'n': start}) if top is None else ('{a}–{b}', {'a': start, 'b': top - 1}) if start else (
                'Prima del {n}', {'n': top})
            top = start
    return {'classes': tuple((cls, labels.get(cls, label), colours.get(cls, colour_)) for cls, label, colour_ in ANALYSES[key]['classes']),
            'limits': limits, 'size': fixes.get('size', {}).get(key, 1.0)}


def say(label, tr=str):
    return tr(label) if isinstance(label, str) else tr(label[0]).format(**label[1])


# what a layer can be told to be: geometries it needs, theme, part
KINDS = {'built': (('polygon',), 'built', 'none'), 'green': (('polygon', 'line'), 'green', 'none'),
         'water': (('polygon', 'line'), 'water', 'none'), 'trees': (('point',), 'green', 'trees'),
         'car': (('line',), 'roads', 'none'), 'foot': (('line',), 'roads', 'foot'), 'cycle': (('line',), 'roads', 'cycle'),
         'barrier': (('point', 'line'), 'other', 'barrier'), 'park': (('polygon',), 'other', 'potential'),
         'housing': (('polygon',), 'other', 'potential'), 'reuse': (('polygon',), 'other', 'potential'),
         **{theme: (('point', 'line', 'polygon'), theme, 'none') for theme in ('rail', 'poi', 'boundary', 'other')}}
HOME = {'built': 'density', 'green': 'green_blue', 'water': 'green_blue', 'trees': 'green_blue', 'car': 'mobility', 'foot': 'mobility',
        'cycle': 'mobility', 'barrier': 'mobility', 'park': 'potential', 'housing': 'potential', 'reuse': 'potential'}


def told(row, kind):
    """The row of a layer after its owner said what it is ('other' leaves it out of the analyses)."""
    _shapes, theme, part = KINDS[kind]
    out = {**row, 'theme': theme, 'part': part, 'known': True, 'said': kind, 'potential': None, 'potential_name': False}
    if part == 'potential':
        named = row.get('potential') or {}
        out['potential'] = named if named.get('field') else {'field': None, 'class': kind}
        out['potential_name'] = True
    out['year'] = row.get('year') or row.get('year_found') if theme == 'built' else None
    return out


def corrected(rows, fixes):
    """The reading of the Assistant with what the user said on top."""
    said, years = fixes.get('layers', {}), fixes.get('year', {})
    out = [told(row, said[row['id']]) if said.get(row['id']) in KINDS else row for row in rows]
    return [{**row, 'year': years[row['id']]} if row['id'] in years and row['theme'] == 'built' else row for row in out]


def roles(key):
    """Six palette colours of an analysis, for its sample card and for the window."""
    out = {role: QUIET[role] for role in ('background', 'water', 'green', 'built', 'roads')}
    out['accent'] = ANALYSES[key]['classes'][0][2]
    role, cls = SAMPLE[key]
    out[role] = colour(key, cls)
    if key == 'green_blue':
        out['water'] = colour(key, 'water')
    return out


def colour(key, cls):
    return next(c for k, _label, c in ANALYSES[key]['classes'] if k == cls)
