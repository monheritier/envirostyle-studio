"""Collect real dataset titles from data.europa.eu as weakly labelled training examples.

Only metadata is read (titles, language, licence, catalogue): never data files.
A title is kept when it is in its original language (machine translations are
dropped), is in one of the plugin's six languages, carries an open licence, and
was found by the queries of exactly one label. Each row records its source so the
set can be audited and credited (data/training/SOURCES.md).

    python scripts/harvest_open_data.py            # adds to data/training/opendata.jsonl

Rows already in the file stay as they are, so the test of an older model can be repeated. From version 5
a row also keeps the names of the files and web layers of the dataset ("shp_3857_pisteciclabili"): that is
how layers are called in a QGIS project.
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

API = 'https://data.europa.eu/api/hub/search/search'
OUT = Path(__file__).resolve().parents[1] / 'data' / 'training' / 'opendata.jsonl'
LANGS = ('it', 'en', 'de', 'fr', 'es', 'pt')
PAGES = 4            # 4 x 100 results per query
TOGETHER = 3         # queries at the same time: a public service, kept light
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
# second round (version 5): more words per theme, and what a layer is when it is none of them
MORE_ROLE_QUERIES = {
    'water': ['fiumi', 'canali', 'bacini idrografici', 'zone umide', 'sorgenti', 'aste fluviali', 'waterbodies', 'canals',
              'wetlands', 'river catchments', 'streams', 'Flüsse', 'Seeflächen', 'Einzugsgebiete', 'Wasserflächen', 'Bäche',
              'Oberflächengewässer', 'plans d\'eau et étangs', 'rivières', 'zones humides', 'réseau hydrographique',
              'bassins versants', 'lacs', 'masas de agua', 'lagos', 'cuencas hidrográficas', 'humedales', 'red hidrográfica',
              'linhas de água', 'massas de água', 'bacias hidrográficas'],
    'green': ['giardini', 'parchi e giardini', 'foreste', 'vegetazione', 'aree verdi comunali', 'habitat naturali', 'forests',
              'public parks', 'gardens', 'tree canopy', 'grassland', 'Parkanlagen', 'Waldflächen', 'Biotope', 'Grünanlagen',
              'Kleingärten', 'Naturschutzgebiete', 'parcs et jardins', 'boisements', 'végétation', 'prairies', 'massifs forestiers',
              'jardines', 'parques y jardines', 'masas forestales', 'vegetación', 'jardins', 'parques urbanos', 'mata nacional'],
    'built': ['edifici comunali', 'unità volumetriche', 'edifici storici', 'patrimonio immobiliare', 'carta tecnica edifici',
              'building outlines', 'listed buildings', 'housing blocks', '3D buildings', 'Gebäudemodell', 'Baudenkmäler',
              'Gebäudegrundrisse', 'Gebäudebestand', 'bâtiments publics', 'immeubles', 'bâti cadastral', 'bâtiments 3D',
              'edificaciones', 'edificios públicos', 'parcelario edificado', 'edificado', 'edifícios municipais'],
    'roads': ['viabilità', 'toponomastica stradale', 'archi stradali', 'strade provinciali', 'streets', 'highways',
              'road centreline', 'street segments', 'Straßenverzeichnis', 'Verkehrswege', 'Bundesstraßen', 'Kreisstraßen',
              'voirie', 'tronçons de route', 'filaire de voirie', 'rues', 'autoroutes', 'callejero', 'red viaria', 'viales',
              'rede rodoviária', 'eixos de via', 'arruamentos'],
    'rail': ['linee metropolitane', 'stazioni ferroviarie', 'binari', 'tram', 'metro lines', 'light rail', 'rail tracks',
             'U-Bahn', 'S-Bahn', 'Gleise', 'Bahnstrecken', 'Straßenbahn', 'Stadtbahn', 'lignes de métro', 'lignes ferroviaires',
             'réseau tramway', 'gares ferroviaires', 'líneas de metro', 'líneas ferroviarias', 'tranvía', 'cercanías',
             'linhas de metro', 'linha férrea'],
    'poi': ['musei', 'biblioteche', 'defibrillatori', 'impianti sportivi', 'parcheggi', 'fontane', 'colonnine di ricarica',
            'museums', 'libraries', 'playgrounds', 'parking', 'defibrillators', 'charging stations', 'public toilets',
            'Kindertagesstätten', 'Apotheken', 'Bibliotheken', 'Spielplätze', 'Parkplätze', 'Ladestationen', 'Museen',
            'équipements publics', 'bibliothèques', 'musées', 'aires de jeux', 'bornes de recharge', 'défibrillateurs',
            'équipements sportifs', 'museos', 'bibliotecas', 'aparcamientos', 'centros de salud', 'museus', 'parques infantis'],
    'boundary': ['quartieri', 'circoscrizioni', 'sezioni di censimento', 'province e regioni', 'zone statistiche', 'districts',
                 'neighbourhoods', 'census tracts', 'electoral wards', 'municipalities', 'Stadtteile', 'Stadtbezirke', 'Ortsteile',
                 'Landkreise', 'Wahlbezirke', 'quartiers', 'arrondissements', 'contours des communes', 'cantons', 'IRIS',
                 'barrios', 'distritos', 'secciones censales', 'términos municipales', 'bairros', 'concelhos', 'distritos administrativos'],
    'other': ['geologia', 'litologia', 'sismica', 'suoli', 'ortofoto', 'modello digitale del terreno', 'rete fognaria', 'acquedotto',
              'illuminazione pubblica', 'elettrodotti', 'stazioni di monitoraggio', 'particelle catastali', 'curve di livello',
              'geology', 'soil', 'orthophoto', 'digital elevation model', 'boreholes', 'sewer network', 'power lines', 'contours',
              'land parcels', 'archaeological sites', 'mining', 'Geologie', 'Bodenkarte', 'Orthophoto', 'Geländemodell',
              'Bohrungen', 'Flurstücke', 'Höhenlinien', 'Stromnetz', 'Windkraftanlagen', 'géologie', 'pédologie', 'orthophotographie',
              'modèle numérique de terrain', 'parcelles cadastrales', 'réseau d\'assainissement', 'courbes de niveau', 'éoliennes',
              'geología', 'suelos', 'ortofotografía', 'modelo digital del terreno', 'parcelas catastrales', 'saneamiento',
              'curvas de nivel', 'geologia Portugal', 'solos', 'ortofotomapas', 'rede de saneamento'],
}
# what a layer is for the site analyses ("Analisi")
PART_QUERIES = {
    'trees': ['alberi', 'alberi monumentali', 'censimento del verde alberi', 'trees', 'street trees', 'tree inventory',
              'Baumkataster', 'Bäume', 'Straßenbäume', 'Naturdenkmale Bäume', 'arbres', 'arbres d\'alignement',
              'arbres remarquables', 'arbolado', 'árboles', 'arbolado urbano', 'árvores', 'arvoredo urbano'],
    'cycle': ['piste ciclabili', 'percorsi ciclabili', 'rete ciclabile', 'cycle routes', 'bike lanes', 'cycle network', 'Radwege',
              'Radverkehrsnetz', 'Radrouten', 'aménagements cyclables', 'pistes cyclables', 'itinéraires cyclables',
              'carril bici', 'vías ciclistas', 'ciclovias', 'rede ciclável'],
    'foot': ['aree pedonali', 'sentieri', 'percorsi pedonali', 'marciapiedi', 'footpaths', 'walking routes', 'pedestrian zones',
             'pavements', 'Fußwege', 'Wanderwege', 'Fußgängerzonen', 'Gehwege', 'sentiers de randonnée', 'zones piétonnes',
             'trottoirs', 'cheminements piétons', 'senderos', 'zonas peatonales', 'aceras', 'percursos pedestres', 'zonas pedonais'],
    'barrier': ['barriere architettoniche', 'accessibilità disabili percorsi', 'PEBA', 'obstacles to accessibility',
                'step free access', 'Barrierefreiheit', 'barrierefrei', 'accessibilité voirie PMR', 'obstacles accessibilité',
                'barreras arquitectónicas', 'accesibilidad', 'barreiras arquitetónicas', 'barriere stradali', 'crash barriers'],
    'potential': ['aree dismesse', 'aree di trasformazione', 'ambiti di trasformazione', 'rigenerazione urbana', 'brownfield land',
                  'brownfield register', 'vacant land', 'development sites', 'opportunity areas', 'Brachflächen', 'Baulücken',
                  'Entwicklungsflächen', 'Baulandpotenzial', 'friches', 'friches industrielles', 'potentiel foncier',
                  'zones à urbaniser', 'solares vacíos', 'suelo urbanizable', 'áreas de regeneración urbana', 'áreas de reabilitação urbana'],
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
RESTRICTED = re.compile(r'(?<![a-z])(nc|nd)(?![a-z])|by-?(?:nc|nd)', re.I)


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


FILE_NAME = re.compile(r'/([^/?#]+)\.(?:zip|shp|geojson|json|gpkg|kml|kmz|gml|csv|tab|dwg|dxf|7z)(?:$|[?#])', re.I)
LAYER_NAME = re.compile(r'(?:typenames?|layers?)=(?:[^:&=]+:)?([^&=,]+)', re.I)
NOT_A_NAME = re.compile(r'^(?:download|getfeature|metadata|data|dataset|export|file|query|rows|index|items|wfs|wms|[\d\W_]+'
                        r'|[0-9a-f]{8}-?[0-9a-f-]{8,})$', re.I)


def file_names(item):
    """Names of the files and web layers of a dataset, as they reach a GIS project (three at most)."""
    out = []
    for dist in item.get('distributions') or []:
        for key in ('download_url', 'access_url'):
            urls = dist.get(key) or []
            for url in [urls] if isinstance(urls, str) else urls:
                url = urllib.parse.unquote_plus(str(url))
                for found in (FILE_NAME.search(url), LAYER_NAME.search(url)):
                    name = found.group(1).strip()[:80] if found else ''
                    if len(name) > 3 and not NOT_A_NAME.match(name) and name not in out:
                        out.append(name)
    return out[:3]


def pages_of(term):
    out = []
    for page in range(PAGES):
        try:
            items = fetch(term, page)
        except (OSError, ValueError, KeyError) as exc:
            print('  skipped', term, page, exc, file=sys.stderr)
            break
        out += items
        time.sleep(0.4)
        if len(items) < 100:
            break
    return out


def harvest(task, queries, seen):
    pairs = [(label, term) for label, terms in queries.items() for term in terms]
    with ThreadPoolExecutor(TOGETHER) as pool:
        for (label, term), items in zip(pairs, pool.map(pages_of, [t for _l, t in pairs])):
            for item in items:
                lang, title = original_title(item)
                licence = open_licence(item)
                if lang not in LANGS or not title or not licence:
                    continue
                key = (task, item['id'])
                row = seen.setdefault(key, {
                    'task': task, 'text': ' '.join(title.split())[:160], 'lang': lang,
                    'labels': set(), 'id': item['id'],
                    'catalog': (item.get('catalog') or {}).get('id', ''), 'license': licence,
                    'files': file_names(item)})
                if 'labels' in row:
                    row['labels'].add(label)
                else:
                    row.setdefault('files', file_names(item))
            print(f'{task:6} {label:12} {term!r:28} total {len(seen)}', flush=True)


def main():
    kept = [json.loads(line) for line in OUT.open(encoding='utf-8')] if OUT.exists() else []
    seen = {(row['task'], row['id']): row for row in kept}      # no 'labels': their label stays
    if not kept:
        harvest('role', ROLE_QUERIES, seen)
        harvest('nature', NATURE_QUERIES, seen)
    harvest('role', MORE_ROLE_QUERIES, seen)
    harvest('part', PART_QUERIES, seen)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for row in seen.values():
        if 'labels' in row:
            if len(row['labels']) != 1:      # found by two labels: ambiguous, drop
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
