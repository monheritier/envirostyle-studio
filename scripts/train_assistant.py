"""Train the EnviroStyle Assistant base model (pure Python, deterministic).

Training examples are generated from labelled lexicons written for this
project: layer names in Italian, English, German, French, Spanish and
Portuguese, OSM / Overture / national-dataset conventions, typical fields and
geometries. From version 2 it also learns from real names:

- data/training/opendata.jsonl: open-licence dataset titles from data.europa.eu
  (scripts/harvest_open_data.py), labelled by the theme that found them;
- data/training/private/progetti.csv: your own projects and users' contribution
  files, reviewed by you (scripts/harvest_projects.py). Never committed.

The model is judged on real names it never saw: whole catalogues are held out,
so a portal's naming habits cannot leak from training into the test. A new
version is written only if it beats the previous one there and is right at
least 95% of the time when it is confident enough to act (use --force to
write anyway).

    python scripts/train_assistant.py            # train, evaluate, write models/ and the manifest
"""
import csv
import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'envirostyle_qgis'))
from envirostyle.assistant.assistant import FORMAT, NATURE_CLASSES, ROLE_CLASSES, ROLE_CONFIDENCE  # noqa: E402
from envirostyle.assistant.features import layer_features, map_features, nature_features  # noqa: E402
from envirostyle.assistant.linear import SoftmaxModel  # noqa: E402
from envirostyle.map_goals import GOAL_IDS  # noqa: E402

VERSION = 2
CREATED = '2026-12-20'   # bump with VERSION: the file must be byte-for-byte reproducible
OUT = ROOT / 'models' / f'envirostyle-assistant-{VERSION}.json'
MANIFEST = ROOT / 'envirostyle_qgis' / 'envirostyle' / 'assistant' / 'manifest.py'
URL = ('https://github.com/monheritier/envirostyle-studio/releases/download/'
       f'assistant-v{VERSION}/envirostyle-assistant-{VERSION}.json')

REAL = ROOT / 'data' / 'training' / 'opendata.jsonl'
PRIVATE = ROOT / 'data' / 'training' / 'private' / 'progetti.csv'
REAL_WEIGHT = 3          # each real example counts as three synthetic ones
MIN_CONFIDENT_PRECISION = .95

# role -> (name words, geometries, typical fields)
ROLES = {
    'water': (['fiume', 'fiumi', 'lago', 'laghi', 'canale', 'canali', 'corsi acqua', 'reticolo idrografico', 'idrografia',
               'specchi acqua', 'mare', 'torrente', 'river', 'rivers', 'lake', 'lakes', 'water', 'waterbody', 'waterway',
               'waterways', 'stream', 'streams', 'canal', 'reservoir', 'coastline sea', 'gewaesser', 'fluss', 'fluesse',
               'see', 'seen', 'bach', 'fliessgewaesser', 'wasserlaeufe', 'watercourses', 'corsi d acqua', 'riviere', 'rivieres', 'lac', 'eau', 'cours eau', 'plan eau', 'hydrographie',
               'rio', 'rios', 'agua', 'embalse', 'lagos', 'hidrografia', 'massa agua', 'ribeira', 'albufeira',
               'water polygons', 'natural water', 'hydro', 'idro'],
              ['polygon', 'line'], ['name', 'nome', 'waterway', 'natural', 'water', 'width', 'tipo', 'regime', 'bacino']),
    'green': (['parco', 'parchi', 'verde', 'verde pubblico', 'aree verdi', 'bosco', 'boschi', 'prato', 'prati', 'giardini',
               'giardino', 'vegetazione', 'park', 'parks', 'green', 'green space', 'greenspace', 'forest', 'forests',
               'wood', 'woods', 'grass', 'meadow', 'garden', 'gardens', 'vegetation', 'landuse grass', 'leisure park',
               'wald', 'waelder', 'gruenflaeche', 'gruenflaechen', 'wiese', 'garten', 'parc', 'parcs', 'foret', 'bois',
               'espace vert', 'espaces verts', 'jardin', 'parque', 'parques', 'bosque', 'zonas verdes', 'jardines',
               'espaco verde', 'jardim', 'floresta', 'mata', 'natural wood'],
              ['polygon'], ['name', 'nome', 'leisure', 'landuse', 'natural', 'area', 'superficie', 'tipo']),
    'built': (['edifici', 'edificio', 'fabbricati', 'fabbricato', 'edificato', 'costruito', 'catasto fabbricati',
               'unita volumetriche', 'buildings', 'building', 'footprints', 'building footprints', 'houses',
               'structures', 'built up', 'gebaeude', 'hausumringe', 'bauwerke', 'batiments', 'batiment', 'bati',
               'constructions', 'edificios', 'edificaciones', 'construcciones', 'edificado', 'predios', 'construcoes',
               'osm buildings', 'ms buildings', 'overture buildings', 'blocks', 'isolati'],
              ['polygon'], ['height', 'altezza', 'piani', 'floors', 'levels', 'building', 'uso', 'use', 'anno',
                            'year', 'area', 'class', 'hoehe', 'hauteur']),
    'roads': (['strade', 'strada', 'viabilita', 'grafo stradale', 'rete stradale', 'vie', 'assi stradali',
               'roads', 'road', 'streets', 'street', 'highways', 'highway', 'road network', 'osm roads',
               'transport lines', 'motorways', 'strassen', 'strasse', 'strassennetz', 'wege', 'routes', 'route',
               'voirie', 'troncons routiers', 'rues', 'carreteras', 'calles', 'vias', 'red viaria', 'viario',
               'estradas', 'ruas', 'rede viaria', 'segments transportation', 'arterie'],
              ['line'], ['highway', 'tipo', 'type', 'class', 'classe', 'name', 'nome', 'lanes', 'oneway', 'maxspeed',
                         'surface', 'ref', 'categoria', 'fclass']),
    'rail': (['ferrovie', 'ferrovia', 'linee ferroviarie', 'binari', 'tram', 'tranvie', 'metro', 'metropolitana',
              'railways', 'railway', 'rail', 'railroads', 'tracks', 'subway', 'light rail', 'bahn', 'eisenbahn',
              'gleise', 'strassenbahn', 'u bahn', 's bahn', 'voies ferrees', 'chemin de fer', 'ferroviaire',
              'ferrocarril', 'ferrocarriles', 'vias ferreas', 'tranvia', 'ferrovia linhas', 'caminho de ferro',
              'comboio'],
             ['line'], ['railway', 'name', 'nome', 'gauge', 'electrified', 'usage', 'service', 'operator']),
    'poi': (['scuole', 'scuola', 'ospedali', 'ospedale', 'farmacie', 'fermate', 'fermate bus', 'punti interesse',
             'servizi', 'negozi', 'musei', 'chiese', 'schools', 'school', 'hospitals', 'hospital', 'pharmacies',
             'bus stops', 'stops', 'poi', 'pois', 'points of interest', 'amenities', 'shops', 'museums', 'stations',
             'schulen', 'krankenhaeuser', 'haltestellen', 'ecoles', 'hopitaux', 'arrets', 'commerces', 'escuelas',
             'hospitales', 'paradas', 'escolas', 'hospitais', 'paragens', 'sensori', 'stazioni monitoraggio',
             'monitoring stations', 'sensors', 'alberi', 'trees', 'places'],
            ['point'], ['name', 'nome', 'amenity', 'shop', 'tipo', 'type', 'indirizzo', 'address', 'phone', 'opening hours']),
    'boundary': (['confini', 'confine', 'comuni', 'limiti amministrativi', 'limiti comunali', 'province', 'regioni',
                  'circoscrizioni', 'boundaries', 'boundary', 'admin', 'administrative', 'municipalities', 'districts',
                  'counties', 'borders', 'grenzen', 'gemeinden', 'verwaltungsgrenzen', 'limites', 'communes',
                  'limites administratives', 'municipios', 'limites municipales', 'concelhos', 'freguesias',
                  'gadm', 'admin boundaries', 'istat limiti'],
                 ['polygon', 'line'], ['name', 'nome', 'admin level', 'pro com', 'cod istat', 'code', 'population',
                                       'iso', 'gid', 'nuts']),
    'other': (['layer', 'export', 'dati', 'data', 'output', 'risultato', 'result', 'temp', 'test', 'sheet',
               'tabella', 'table', 'nuovo', 'new', 'copy', 'copia', 'join', 'buffer', 'intersect', 'selezione',
               'selection', 'punti', 'points', 'lines', 'polygons', 'shape', 'grid', 'griglia', 'esagoni', 'hexagons',
               'clip', 'merged', 'dissolve', 'misure', 'campioni', 'samples', 'survey', 'rilievo'],
              ['point', 'line', 'polygon'], ['id', 'fid', 'value', 'valore', 'note', 'data', 'date', 'x', 'y',
                                             'count', 'codice', 'attr']),
}
PREFIXES = ['', '', '', 'osm ', 'ctr ', 'db ', 'it ', 'roma ', 'milano ', 'wien ', 'paris ', 'madrid ', 'lisboa ',
            'berlin ', 'layer ', 'v ', 'tbl ', 'gis ', 'dbt ']
SUFFIXES = ['', '', '', ' 2023', ' 2024', ' v2', ' clip', ' 4326', ' 32633', ' polygon', ' line', ' wgs84',
            ' finale', ' final', ' copy', ' area', ' rete', ' layer']

# data nature: names, class fields, class values
QUANT = (['rischio idraulico', 'pericolosita frane', 'hazard', 'flood risk', 'risk', 'temperatura', 'temperature',
          'densita popolazione', 'population density', 'concentrazione no2', 'pm10', 'rumore', 'noise', 'reddito',
          'income', 'altimetria', 'elevation', 'pendenza', 'slope', 'precipitazioni', 'rainfall', 'vulnerabilita',
          'vulnerability', 'suscettibilita', 'indice', 'index', 'gefahr', 'risque', 'riesgo', 'risco', 'classi pai'],
         ['classe', 'class', 'livello', 'level', 'valore', 'value', 'indice', 'fascia', 'gridcode', 'dn'],
         [['R1', 'R2', 'R3', 'R4'], ['P1', 'P2', 'P3'], ['alta', 'media', 'bassa'], ['high', 'medium', 'low'],
          ['0-10', '10-20', '20-50', '>50'], ['1', '2', '3', '4', '5'], ['molto alta', 'alta', 'moderata', 'bassa'],
          ['H1', 'H2', 'H3'], ['< 5', '5 - 15', '15 - 30', '> 30']])
QUAL = (['quartieri', 'neighbourhoods', 'municipi', 'comuni', 'zone urbanistiche', 'districts', 'particelle',
         'parcels', 'uso suolo', 'land use', 'corine land cover', 'zonizzazione prg', 'zoning', 'bezirke', 'quartiers',
         'barrios', 'bairros', 'tipologia edilizia', 'geologia', 'geology', 'aree protette', 'protected areas'],
        ['nome', 'name', 'uso', 'use', 'tipo', 'type', 'zona', 'zone', 'descrizione', 'categoria', 'landuse'],
        [['residenziale', 'commerciale', 'parco', 'industriale'], ['Quartiere 01', 'Quartiere 02', 'Quartiere 03'],
         ['residential', 'commercial', 'industrial', 'park'], ['zona A', 'zona B', 'zona C', 'zona D'],
         ['Centro', 'Nord', 'Sud', 'Est', 'Ovest'], ['bosco', 'seminativo', 'urbano', 'acqua'],
         ['calcare', 'argilla', 'arenaria'], ['Riserva', 'Parco nazionale', 'SIC', 'ZPS']])

# goal from the map's role mix (base prior; local learning adapts it to each user)
GOAL_RULES = {
    'urban_planning': {'built': 3, 'roads': 2, 'boundary': 1},
    'environment': {'water': 3, 'green': 3},
    'healthcare': {'poi': 3, 'boundary': 1},
    'mobility': {'roads': 3, 'rail': 3, 'poi': 1},
    'generic': {},
}

# hand-written, real-world-style names: never used for training
HELD_OUT = [
    ('Fiumi_principali_Lazio', 'line', 'water'), ('waterways_osm_italy', 'line', 'water'),
    ('Lago di Garda', 'polygon', 'water'), ('Gewässernetz Bayern', 'line', 'water'),
    ('hydrographie_surfacique', 'polygon', 'water'), ('Embalses España', 'polygon', 'water'),
    ('Parchi urbani Milano', 'polygon', 'green'), ('Wälder Österreich', 'polygon', 'green'),
    ('espaces_verts_paris', 'polygon', 'green'), ('Zonas verdes Madrid', 'polygon', 'green'),
    ('Edifici_CTR_5000', 'polygon', 'built'), ('gis_osm_buildings_a_free_1', 'polygon', 'built'),
    ('Gebäude LoD1', 'polygon', 'built'), ('BDTOPO batiment', 'polygon', 'built'),
    ('Grafo_stradale_TomTom', 'line', 'roads'), ('gis_osm_roads_free_1', 'line', 'roads'),
    ('Straßennetz Wien', 'line', 'roads'), ('Red viaria Valencia', 'line', 'roads'),
    ('Linee_tram_Torino', 'line', 'rail'), ('gis_osm_railways_free_1', 'line', 'rail'),
    ('U-Bahn Linien', 'line', 'rail'), ('Ospedali Lombardia', 'point', 'poi'),
    ('gis_osm_pois_free_1', 'point', 'poi'), ('Écoles primaires', 'point', 'poi'),
    ('Limiti_comunali_ISTAT', 'polygon', 'boundary'), ('Gemeindegrenzen', 'polygon', 'boundary'),
    ('output_buffer_200m', 'polygon', 'other'), ('Layer1', 'point', 'other'),
    ('strade', 'line', 'roads'), ('fiume', 'polygon', 'water'), ('quartieri', 'polygon', 'boundary'),
]


def name_variants(rnd, word):
    name = rnd.choice(PREFIXES) + word + rnd.choice(SUFFIXES)
    style = rnd.random()
    if style < .3:
        name = name.replace(' ', '_')
    elif style < .45:
        name = name.title().replace(' ', '')
    elif style < .6:
        name = name.upper().replace(' ', '_')
    elif style < .7:
        name = name.replace(' ', '-')
    return name


def role_examples(rnd, n_per_word=6):
    out = []
    for role, (words, geoms, fields) in ROLES.items():
        for word in words:
            for _ in range(n_per_word):
                k = rnd.randint(0, min(6, len(fields)))
                desc = {'name': name_variants(rnd, word), 'geometry': rnd.choice(geoms), 'kind': 'vector',
                        'renderer': rnd.choice(['single', 'single', 'single', 'categorized']),
                        'fields': rnd.sample(fields, k)}
                out.append((layer_features(desc), role))
    # fields alone: an anonymous name with telling fields
    for role, (_words, geoms, fields) in ROLES.items():
        if role == 'other':
            continue
        for _ in range(40):
            desc = {'name': rnd.choice(['layer', 'export', 'dati', 'data', 'shape']) + str(rnd.randint(1, 99)),
                    'geometry': rnd.choice(geoms), 'kind': 'vector', 'renderer': 'single',
                    'fields': rnd.sample(fields, min(len(fields), rnd.randint(3, 6)))}
            out.append((layer_features(desc), role))
    return out


def nature_examples(rnd, n=500):
    out = []
    for label, (names, cfields, value_sets) in (('quantitative', QUANT), ('qualitative', QUAL)):
        for _ in range(n):
            facts = {'name': name_variants(rnd, rnd.choice(names)), 'geometry': 'polygon',
                     'renderer': rnd.choice(['categorized', 'categorized', 'graduated' if label == 'quantitative'
                                             else 'categorized', 'rule_based']),
                     'class_field': rnd.choice(cfields), 'values': list(rnd.choice(value_sets)),
                     'fields': rnd.sample(cfields, 2)}
            out.append((nature_features(facts), label))
    return out


def goal_examples(rnd, n=1500):
    out = []
    roles_all = [r for r in ROLES if r != 'other']
    for _ in range(n):
        roles = [rnd.choice(roles_all) for _ in range(rnd.randint(2, 7))]
        descs = [{'name': rnd.choice(ROLES[r][0])} for r in roles]
        scores = {g: sum(w * roles.count(r) for r, w in rule.items()) / len(roles) for g, rule in GOAL_RULES.items()}
        best = max(scores, key=scores.get)
        label = best if scores[best] >= 1.2 else 'generic'
        out.append((map_features(descs, roles), label))
    return out


def title_features(text):
    """A dataset title has no geometry, renderer or fields: only name features."""
    return {k: v for k, v in layer_features({'name': text}).items() if not k.startswith(('g:', 'k:', 'r:'))}


def held_out(key):
    return int(hashlib.sha1(key.encode('utf-8')).hexdigest(), 16) % 5 == 0   # nosec B324: split, not security


def real_examples():
    """(train, test) lists of (features, label, text) for the role and nature tasks."""
    sets = {'role': ([], []), 'nature': ([], [])}
    if REAL.exists():
        for line in REAL.open(encoding='utf-8'):
            row = json.loads(line)
            split = sets[row['task']][held_out(row['catalog'] or row['id'])]
            split.append((title_features(row['text']), row['label'], row['text']))
            if row['task'] == 'nature' and row['label'] == 'quantitative':   # measured values: not a basemap role
                sets['role'][held_out(row['catalog'] or row['id'])].append(
                    (title_features(row['text']), 'other', row['text']))
    if PRIVATE.exists():
        with PRIVATE.open(encoding='utf-8', newline='') as fh:
            for row in csv.DictReader(fh):
                label = (row['label'] or row['suggested']).strip()
                if label not in ROLE_CLASSES:
                    continue
                desc = {'name': row['name'], 'geometry': row['geometry'], 'kind': row['kind'],
                        'renderer': row['renderer'], 'fields': [f for f in row['fields'].split('|') if f]}
                sets['role'][held_out(row['name'])].append((layer_features(desc), label, row['name']))
    return sets


def report(model, examples, threshold=ROLE_CONFIDENCE):
    """accuracy, precision when confident, coverage (share of confident answers), per-class recall."""
    hits = confident = confident_hits = 0
    per = {}
    for features, label, _text in examples:
        p = model.proba(features)
        guess = max(p, key=p.get)
        hits += guess == label
        if p[guess] >= threshold:
            confident += 1
            confident_hits += guess == label
        seen, ok = per.get(label, (0, 0))
        per[label] = (seen + 1, ok + (guess == label))
    n = max(1, len(examples))
    return {'accuracy': round(hits / n, 3), 'confident_precision': round(confident_hits / max(1, confident), 3),
            'coverage': round(confident / n, 3), 'examples': len(examples),
            'recall': {k: round(ok / seen, 2) for k, (seen, ok) in sorted(per.items())}}


def train(classes, examples, rnd, epochs=12, lr=.25):
    model = SoftmaxModel(classes)
    data = list(examples)
    for epoch in range(epochs):
        rnd.shuffle(data)
        rate = lr / (1 + epoch * .4)
        for features, label in data:
            model.update(features, label, lr=rate, l2=1e-6)
    model.prune(threshold=2e-3, digits=3)
    return model


def accuracy(model, examples):
    hits = 0
    for features, label in examples:
        p = model.proba(features)
        hits += max(p, key=p.get) == label
    return hits / max(1, len(examples))


def main():
    rnd = random.Random(20261220)
    real = real_examples()
    real_role = [(f, label) for f, label, _ in real['role'][0]] * REAL_WEIGHT
    real_nature = [(f, label) for f, label, _ in real['nature'][0]] * REAL_WEIGHT
    role = train(ROLE_CLASSES, role_examples(rnd) + real_role, rnd)
    nature = train(NATURE_CLASSES, nature_examples(rnd) + real_nature, rnd)
    goal = train(GOAL_IDS, goal_examples(rnd), rnd, epochs=3, lr=.1)   # a soft prior: users teach the rest
    held = [(layer_features({'name': n, 'geometry': g, 'kind': 'vector', 'renderer': 'single', 'fields': []}), r)
            for n, g, r in HELD_OUT]
    metrics = {
        'role_heldout_accuracy': round(accuracy(role, held), 3),
        'role_heldout_examples': len(held),
        'nature_train_accuracy': round(accuracy(nature, nature_examples(random.Random(7), 100)), 3),
        'goal_train_accuracy': round(accuracy(goal, goal_examples(random.Random(7), 300)), 3),
        'role_real_train_examples': len(real['role'][0]),
        'role_real_test': report(role, real['role'][1]),
        'nature_real_test': report(nature, real['nature'][1], threshold=.6),
    }
    previous = ROOT / 'models' / f'envirostyle-assistant-{VERSION - 1}.json'
    if previous.exists() and real['role'][1]:
        old = SoftmaxModel.from_dict(json.loads(previous.read_text(encoding='utf-8'))['tasks']['role'])
        metrics['previous_role_real_test'] = report(old, real['role'][1])
        test = metrics['role_real_test']
        better = test['accuracy'] > metrics['previous_role_real_test']['accuracy']
        precise = test['confident_precision'] >= MIN_CONFIDENT_PRECISION
        print(json.dumps({'new': test, 'previous': metrics['previous_role_real_test']}, indent=1))
        if not (better and precise) and '--force' not in sys.argv:
            sys.exit(f'Not written: better than v{VERSION - 1}={better}, '
                     f'confident precision {test["confident_precision"]} (needs {MIN_CONFIDENT_PRECISION}).')
    for (n, g, r), (f, _) in zip(HELD_OUT, held):
        p = role.proba(f)
        guess = max(p, key=p.get)
        if guess != r:
            print(f'  miss: {n!r} -> {guess} ({p[guess]:.0%}), expected {r}', file=sys.stderr)
    data = {'format': FORMAT, 'version': VERSION, 'created': CREATED,
            'license': 'GPL-3.0-or-later',
            'trained_on': 'EnviroStyle labelled lexicons; open-licence dataset titles from data.europa.eu '
                          '(see data/training/SOURCES.md); maintainer-reviewed project layer names',
            'metrics': metrics, 'tasks': {'role': role.to_dict(), 'nature': nature.to_dict(), 'goal': goal.to_dict()}}
    OUT.parent.mkdir(exist_ok=True)
    blob = (json.dumps(data, ensure_ascii=False, separators=(',', ':'), sort_keys=True) + '\n').encode('utf-8')
    OUT.write_bytes(blob)
    sha = hashlib.sha256(blob).hexdigest()
    MANIFEST.write_text(
        '"""Generated by scripts/train_assistant.py: the Assistant model the plugin may download."""\n'
        f'VERSION = {VERSION}\nURL = {URL!r}\nSHA256 = {sha!r}\nSIZE = {len(blob)}\n'
        f'METRICS = {json.dumps(metrics)}\n', encoding='utf-8')
    print(json.dumps(metrics), f'{len(blob) / 1024:.0f} KB', sha[:12])


if __name__ == '__main__':
    main()
