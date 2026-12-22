"""Collect real dataset titles from data.europa.eu as weakly labelled training examples.

Only metadata is read (titles, language, licence, catalogue): never data files.
A title is kept when it is in its original language (machine translations are
dropped), is in one of the plugin's six languages, carries an open licence, and
was found by the queries of exactly one label. Each row records its source so the
set can be audited and credited (data/training/SOURCES.md).

    python scripts/harvest_open_data.py            # writes data/training/opendata.jsonl
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = 'https://data.europa.eu/api/hub/search/search'
OUT = Path(__file__).resolve().parents[1] / 'data' / 'training' / 'opendata.jsonl'
LANGS = ('it', 'en', 'de', 'fr', 'es', 'pt')
PAGES = 3            # 3 x 100 results per query
OPEN = ('CC_BY', 'CC0', 'CC-BY', 'IODL', 'DL-DE', 'DL_DE', 'ETALAB', 'LO-FR', 'OGL', 'ODC', 'PDDL',
        'creativecommons.org', 'opendatacommons', 'etalab', 'govdata.de/dl-de', 'dati.gov.it/iodl')

# label -> search terms (INSPIRE theme names first, then common layer words)
ROLE_QUERIES = {
    'water': ['idrografia', 'reticolo idrografico', 'corsi d\'acqua', 'laghi', 'hydrography', 'rivers',
              'watercourses', 'lakes', 'Gewässer', 'Fließgewässer', 'Seen', 'hydrographie', 'cours d\'eau',
              'plans d\'eau', 'hidrografía', 'ríos', 'embalses', 'hidrografia', 'rios', 'albufeiras'],
    'green': ['aree verdi', 'boschi', 'parchi urbani', 'verde pubblico', 'green spaces', 'woodland',
              'parks', 'Grünflächen', 'Wald', 'espaces verts', 'forêts', 'zonas verdes', 'bosques',
              'parques', 'espaços verdes', 'florestas'],
    'built': ['edifici', 'fabbricati', 'edificato', 'buildings', 'building footprints', 'Gebäude',
              'Hausumringe', 'bâtiments', 'bâti', 'edificios', 'construcciones', 'edifícios',
              'catasto fabbricati', 'Gebäudeumringe', 'emprise des bâtiments', 'huella de edificios'],
    'roads': ['grafo stradale', 'rete stradale', 'strade', 'road network', 'roads', 'Straßennetz',
              'Straßen', 'réseau routier', 'routes', 'red de carreteras', 'carreteras', 'viario',
              'rede viária', 'estradas'],
    'rail': ['ferrovie', 'rete ferroviaria', 'railways', 'railway network', 'Eisenbahn', 'Schienennetz',
             'voies ferrées', 'réseau ferré', 'ferrocarril', 'red ferroviaria', 'ferrovias',
             'rede ferroviária', 'linee tranviarie', 'Straßenbahnlinien', 'lignes de tramway',
             'líneas de tranvía', 'linhas de elétrico'],
    'poi': ['scuole', 'farmacie', 'ospedali', 'fermate autobus', 'schools', 'hospitals', 'pharmacies',
            'bus stops', 'Schulen', 'Krankenhäuser', 'Haltestellen', 'écoles', 'hôpitaux', 'pharmacies',
            'arrêts de bus', 'colegios', 'hospitales', 'farmacias', 'paradas de autobús', 'escolas',
            'hospitais', 'farmácias', 'paragens'],
    'boundary': ['limiti amministrativi', 'confini comunali', 'unità amministrative',
                 'administrative boundaries', 'administrative units', 'Verwaltungsgrenzen',
                 'Gemeindegrenzen', 'limites administratives', 'limites communales',
                 'límites administrativos', 'unidades administrativas', 'limites administrativos',
                 'freguesias'],
}
# data nature: measured values (quantitative) vs classes (qualitative)
NATURE_QUERIES = {
    'quantitative': ['qualità dell\'aria', 'rumore', 'precipitazioni', 'densità di popolazione',
                     'temperatura', 'air quality', 'noise levels', 'precipitation', 'population density',
                     'Luftqualität', 'Lärmkartierung', 'Niederschlag', 'Bevölkerungsdichte',
                     'qualité de l\'air', 'bruit', 'densité de population', 'calidad del aire',
                     'ruido', 'densidad de población', 'qualidade do ar', 'ruído', 'densidade populacional'],
    'qualitative': ['uso del suolo', 'copertura del suolo', 'carta geologica', 'aree protette',
                    'land use', 'land cover', 'geological map', 'protected sites', 'Flächennutzung',
                    'Bodenbedeckung', 'Schutzgebiete', 'occupation du sol', 'carte géologique',
                    'sites protégés', 'usos del suelo', 'cobertura del suelo', 'espacios protegidos',
                    'uso do solo', 'ocupação do solo', 'áreas protegidas'],
}


def fetch(query, page):
    url = API + '?' + urllib.parse.urlencode({'q': query, 'filter': 'dataset', 'limit': 100, 'page': page})
    req = urllib.request.Request(url)   # the portal refuses unknown agent strings
    with urllib.request.urlopen(req, timeout=60) as r:     # nosec B310: fixed https URL
        return json.load(r)['result']['results']


def original_title(item):
    titles = item.get('title') or {}
    details = (item.get('translation_meta') or {}).get('details') or {}
    for lang, meta in details.items():
        if meta.get('machine_translated') is False and lang in titles:
            return lang, titles[lang]
    originals = {m.get('original_language') for m in details.values()} - {None}
    if len(originals) == 1:
        lang = originals.pop()
        return lang, titles.get(lang)
    if len(titles) == 1:
        return next(iter(titles.items()))
    return None, None


# non-commercial (NC) and no-derivatives (ND) licences are left out: the plugin is sold alongside paid work
RESTRICTED = re.compile(r'(?<![a-z])(nc|nd)(?![a-z])', re.I)


def restricted(licence):
    return bool(RESTRICTED.search(str(licence).replace('by-', 'by ').replace('_', ' ')))


def open_licence(item):
    for dist in item.get('distributions') or []:
        lic = dist.get('license') or {}
        text = ' '.join(str(lic.get(k, '')) for k in ('id', 'resource', 'label'))
        if restricted(text):
            continue
        if any(tag.lower() in text.lower() for tag in OPEN):
            return lic.get('id') or lic.get('resource')
    return None


def harvest(task, queries, seen):
    for label, terms in queries.items():
        for term in terms:
            for page in range(PAGES):
                try:
                    items = fetch(term, page)
                except OSError as exc:
                    print('  skipped', term, page, exc, file=sys.stderr)
                    break
                for item in items:
                    lang, title = original_title(item)
                    licence = open_licence(item)
                    if lang not in LANGS or not title or not licence:
                        continue
                    key = (task, item['id'])
                    row = seen.setdefault(key, {
                        'task': task, 'text': ' '.join(title.split())[:160], 'lang': lang,
                        'labels': set(), 'id': item['id'],
                        'catalog': (item.get('catalog') or {}).get('id', ''), 'license': licence})
                    row['labels'].add(label)
                time.sleep(0.5)
            print(f'{task:6} {label:12} {term!r:28} total {len(seen)}')


def main():
    seen = {}
    harvest('role', ROLE_QUERIES, seen)
    harvest('nature', NATURE_QUERIES, seen)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for row in seen.values():
        if len(row['labels']) != 1:          # found by two labels: ambiguous, drop
            continue
        row['label'] = row.pop('labels').pop()
        rows.append(row)
    rows.sort(key=lambda r: (r['task'], r['label'], r['id']))
    with OUT.open('w', encoding='utf-8') as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + '\n')
    print('kept', len(rows), '->', OUT)


if __name__ == '__main__':
    main()
