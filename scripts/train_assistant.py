"""Train the EnviroStyle Assistant base model (pure Python, deterministic).

Training examples are generated from labelled lexicons written for this
project: layer names in Italian, English, German, French, Spanish and
Portuguese, OSM / Overture / national-dataset conventions, typical fields and
geometries. From version 2 it also learns from real names:

- data/training/opendata.jsonl: open-licence dataset titles from data.europa.eu
  (scripts/harvest_open_data.py), labelled by the theme that found them;
- data/training/private/progetti.csv: your own projects and users' contribution
  files, reviewed by you (scripts/harvest_projects.py). Never committed.

The model is judged on real names it never saw. A new version is written only if
it is at least as good as the previous one on the names labelled by hand (gold.jsonl, 'final'),
and is right at least 95% of the time, when confident enough to act, on whole
catalogues held out from training (use --force to write anyway). Up to version 5
the second test decided alone: its automatic labels are wrong more often than the
model is ("Baudenkmale des Landkreis Ludwigslust-Parchim" was filed under parks).

    python scripts/train_assistant.py            # train, evaluate, write models/ and the manifest
"""
import csv
import hashlib
import json
import random
from concurrent.futures import ProcessPoolExecutor
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'envirostyle_qgis'))
from envirostyle.assistant.assistant import FORMAT, NATURE_CLASSES, PART_CLASSES, ROLE_CLASSES, ROLE_TO_MAKEOVER  # noqa: E402
from envirostyle.assistant.features import layer_features, map_features, nature_features, tokens  # noqa: E402
from envirostyle.assistant.request_words import concept_only, request_features, settle  # noqa: E402
from envirostyle.assistant.assistant import INTENT_CLASSES  # noqa: E402
from envirostyle.assistant.linear import SoftmaxModel  # noqa: E402
from envirostyle.assistant.role_words import MEASURES, PART_ROLE, PARTS, norm, themes  # noqa: E402
from clean_labels import believed_part, believed_role  # noqa: E402
from product_layers import FIELDS, SINGULAR, rows  # noqa: E402
from envirostyle.map_goals import GOAL_IDS  # noqa: E402

VERSION = 8
CREATED = '2026-12-30'   # bump with VERSION: the file must be byte-for-byte reproducible
OUT = ROOT / 'models' / f'envirostyle-assistant-{VERSION}.json'
MANIFEST = ROOT / 'envirostyle_qgis' / 'envirostyle' / 'assistant' / 'manifest.py'
# the file in the repository itself: no separate release. Never delete a published version from models/
URL = f'https://raw.githubusercontent.com/monheritier/envirostyle-studio/main/models/envirostyle-assistant-{VERSION}.json'

REAL = ROOT / 'data' / 'training' / 'opendata.jsonl'
PRIVATE = ROOT / 'data' / 'training' / 'private' / 'progetti.csv'
PHRASES_SENT = PRIVATE.with_name('richieste.csv')        # phrases sent by users with what they meant
SAME_SERIES = 3          # titles of one catalogue that begin with the same four words
PRODUCT_COPIES = 12
LESSON_WEIGHT = 8        # a label written by a person counts more than one guessed from a search
UNNAMED = 1500           # titles that name no theme: the model must be able to say "none of these"
ROLE_TEMPERATURE = 1.75
# chosen on a validation split of whole training catalogues (test catalogues untouched), 2026-12-22:
# 17 settings tried; 8 epochs, lr .35, l2 1e-4 beat the old 12 / .25 / 1e-6 (88.3% vs 86.9%)
ROLE_TRAINING = {'epochs': 3, 'lr': .1, 'l2': 1e-4, 'prune': 6e-3}
# lowest confidence at which the role answers were still >= 95% right on that validation split
ROLE_THRESHOLD = .65
MIN_CONFIDENT_PRECISION = .95
MIN_INTENT_HELDOUT = .75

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


# hand-written maps as real projects name their layers, one goal each: never used for training.
# The test runs end to end: the role model reads the names, the goal model decides.
HELD_OUT_MAPS = [
    ('urban_planning', [('PRG_zonizzazione', 'polygon'), ('Edifici_CTR_5000', 'polygon'), ('grafo_stradale', 'line'), ('limiti_comunali', 'polygon')]),
    ('urban_planning', [('Bebauungsplan Flächen', 'polygon'), ('Gebäude ALKIS', 'polygon'), ('Straßen', 'line')]),
    ('urban_planning', [('PLU zonage', 'polygon'), ('bati_indifferencie', 'polygon'), ('troncon_de_route', 'line'), ('parcelles', 'polygon')]),
    ('urban_planning', [('building footprints', 'polygon'), ('land parcels', 'polygon'), ('street centrelines', 'line')]),
    ('urban_planning', [('edificios catastro', 'polygon'), ('calles', 'line'), ('barrios', 'polygon')]),
    ('urban_planning', [('lotti edificabili', 'polygon'), ('fabbricati', 'polygon'), ('viabilita', 'line'), ('quartieri', 'polygon')]),
    ('urban_planning', [('edificado', 'polygon'), ('arruamentos', 'line'), ('freguesias', 'polygon')]),
    ('urban_planning', [('Gebäude LoD1', 'polygon'), ('Baublöcke', 'polygon'), ('Straßenachsen', 'line'), ('Stadtbezirke', 'polygon')]),
    ('environment', [('reticolo_idrografico', 'line'), ('laghi', 'polygon'), ('boschi', 'polygon'), ('aree_protette_natura2000', 'polygon')]),
    ('environment', [('Fließgewässer', 'line'), ('Wald', 'polygon'), ('Seen', 'polygon')]),
    ('environment', [('cours_d_eau', 'line'), ('plans_d_eau', 'polygon'), ('forets', 'polygon'), ('prairies', 'polygon')]),
    ('environment', [('rivers', 'line'), ('woodland', 'polygon'), ('wetlands', 'polygon'), ('lakes', 'polygon')]),
    ('environment', [('rios', 'line'), ('embalses', 'polygon'), ('bosques', 'polygon')]),
    ('environment', [('corsi_d_acqua', 'line'), ('vegetazione', 'polygon'), ('parchi', 'polygon'), ('canali', 'line')]),
    ('environment', [('linhas de agua', 'line'), ('florestas', 'polygon'), ('albufeiras', 'polygon')]),
    ('environment', [('hydrographie', 'line'), ('espaces verts', 'polygon'), ('zones humides', 'polygon')]),
    ('healthcare', [('ospedali', 'point'), ('farmacie', 'point'), ('distretti_sanitari', 'polygon')]),
    ('healthcare', [('Krankenhäuser', 'point'), ('Apotheken', 'point'), ('Arztpraxen', 'point'), ('Landkreise', 'polygon')]),
    ('healthcare', [('hopitaux', 'point'), ('pharmacies', 'point'), ('communes', 'polygon')]),
    ('healthcare', [('hospitals', 'point'), ('GP surgeries', 'point'), ('pharmacies', 'point'), ('health districts', 'polygon')]),
    ('healthcare', [('hospitales', 'point'), ('centros de salud', 'point'), ('farmacias', 'point')]),
    ('healthcare', [('ambulatori', 'point'), ('ospedali', 'point'), ('comuni', 'polygon'), ('strade', 'line')]),
    ('healthcare', [('hospitais', 'point'), ('farmacias', 'point'), ('concelhos', 'polygon')]),
    ('healthcare', [('Pflegeheime', 'point'), ('Krankenhäuser', 'point'), ('Gemeindegrenzen', 'polygon')]),
    ('mobility', [('linee_bus', 'line'), ('fermate_bus', 'point'), ('ferrovie', 'line'), ('strade', 'line')]),
    ('mobility', [('Straßenbahn', 'line'), ('Haltestellen', 'point'), ('Bahnstrecken', 'line'), ('Radwege', 'line')]),
    ('mobility', [('lignes_tramway', 'line'), ('arrets_bus', 'point'), ('voies_ferrees', 'line')]),
    ('mobility', [('railways', 'line'), ('bus stops', 'point'), ('cycle lanes', 'line'), ('roads', 'line')]),
    ('mobility', [('red ferroviaria', 'line'), ('paradas de autobus', 'point'), ('carreteras', 'line')]),
    ('mobility', [('piste_ciclabili', 'line'), ('stazioni_ferroviarie', 'point'), ('rete_ferroviaria', 'line'), ('grafo_stradale', 'line')]),
    ('mobility', [('rede ferroviaria', 'line'), ('paragens', 'point'), ('estradas', 'line')]),
    ('mobility', [('U-Bahn Linien', 'line'), ('S-Bahn Stationen', 'point'), ('Hauptstraßen', 'line')]),
    ('generic', [('tavola_3', 'polygon'), ('elaborato_finale', 'point')]),
    ('generic', [('prova_2', 'polygon'), ('bozza', 'line')]),
    ('generic', [('Entwurf', 'polygon'), ('Ergebnis_v2', 'point')]),
    ('generic', [('couche_sans_titre', 'polygon'), ('resultat_final', 'point')]),
    ('generic', [('capa_1', 'polygon'), ('puntos', 'point')]),
    ('generic', [('Untitled', 'line'), ('draft_v2', 'polygon')]),
    ('generic', [('intersezione', 'polygon'), ('centroidi', 'point'), ('sketch', 'line')]),
    ('generic', [('unnamed', 'point'), ('camada_nova', 'polygon')]),
]


# second blind test, written on 2026-12-28 before the goal examples of version 5: never used for training or tuning
HELD_OUT_MAPS_2 = [
    ('urban_planning', [('zone_omogenee_prg', 'polygon'), ('vincoli_paesaggistici', 'polygon'), ('particelle', 'polygon')]),
    ('urban_planning', [('Nutzungszonen', 'polygon'), ('Flurstücke', 'polygon'), ('Hausumringe', 'polygon')]),
    ('urban_planning', [('secteurs_plu', 'polygon'), ('emprises_reservees', 'polygon'), ('batiments', 'polygon')]),
    ('urban_planning', [('development sites', 'polygon'), ('listed buildings', 'point'), ('conservation areas', 'polygon')]),
    ('urban_planning', [('suelo urbanizable', 'polygon'), ('manzanas', 'polygon'), ('edificios', 'polygon'), ('viario', 'line')]),
    ('urban_planning', [('areas_de_reabilitacao', 'polygon'), ('lotes', 'polygon'), ('edificado', 'polygon')]),
    ('urban_planning', [('buildings_osm', 'polygon'), ('landuse_osm', 'polygon'), ('roads_osm', 'line'), ('water_osm', 'polygon')]),
    ('environment', [('siti_natura_2000', 'polygon'), ('habitat', 'polygon'), ('corridoi_ecologici', 'polygon')]),
    ('environment', [('Naturschutzgebiete', 'polygon'), ('Moore', 'polygon'), ('Bäche', 'line')]),
    ('environment', [('zones_humides', 'polygon'), ('haies', 'line'), ('mares', 'point')]),
    ('environment', [('catchments', 'polygon'), ('peatland', 'polygon'), ('river quality', 'line')]),
    ('environment', [('humedales', 'polygon'), ('masas forestales', 'polygon'), ('cauces', 'line')]),
    ('environment', [('montado', 'polygon'), ('ribeiras', 'line'), ('zonas de proteção especial', 'polygon')]),
    ('environment', [('uso_suolo_agricolo', 'polygon'), ('bacini', 'polygon'), ('sorgenti', 'point')]),
    ('healthcare', [('pronto_soccorso', 'point'), ('guardia_medica', 'point'), ('comuni_asl', 'polygon')]),
    ('healthcare', [('Rettungswachen', 'point'), ('Kliniken', 'point')]),
    ('healthcare', [('ehpad', 'point'), ('maisons_de_sante', 'point'), ('cantons', 'polygon')]),
    ('healthcare', [('care homes', 'point'), ('dentists', 'point'), ('covid cases by ward', 'polygon')]),
    ('healthcare', [('consultorios', 'point'), ('ambulancias', 'point'), ('areas de salud', 'polygon')]),
    ('healthcare', [('unidades de saude', 'point'), ('hospitais', 'point'), ('estradas', 'line')]),
    ('healthcare', [('defibrillatori', 'point'), ('rsa', 'point'), ('popolazione_over65', 'polygon')]),
    ('mobility', [('ztl', 'polygon'), ('parcheggi', 'point'), ('percorsi_bus', 'line')]),
    ('mobility', [('Radnetz', 'line'), ('Bushaltestellen', 'point'), ('Verkehrszählung', 'point')]),
    ('mobility', [('pistes_cyclables', 'line'), ('stations_velib', 'point'), ('metro', 'line')]),
    ('mobility', [('traffic counts', 'point'), ('bike share docks', 'point'), ('subway lines', 'line')]),
    ('mobility', [('carril_bici', 'line'), ('estaciones de metro', 'point'), ('calles', 'line')]),
    ('mobility', [('ciclovias', 'line'), ('linhas de autocarro', 'line'), ('estacionamento', 'point')]),
    ('mobility', [('gtfs_stops', 'point'), ('gtfs_shapes', 'line')]),
    ('generic', [('layer_1', 'polygon'), ('layer_2', 'line')]), ('generic', [('test', 'point'), ('output', 'polygon')]),
    ('generic', [('griglia_1km', 'polygon'), ('punti_rilievo', 'point')]), ('generic', [('Unbenannt', 'polygon')]),
    ('generic', [('merged_dissolved', 'polygon'), ('buffer_500', 'polygon'), ('join', 'polygon')]),
    ('generic', [('foglio1', 'point')]), ('generic', [('selection_copy', 'line'), ('new_scratch_layer', 'polygon')]),
]


def goal_heldout(role_model, maps=None):
    out = []
    for goal_id, layers in maps or HELD_OUT_MAPS:
        descs = [{'name': n, 'geometry': g, 'kind': 'vector', 'renderer': 'single', 'fields': []} for n, g in layers]
        roles = []
        for desc in descs:
            p = role_model.proba(layer_features(desc))
            cls = max(p, key=p.get)
            roles.append(ROLE_TO_MAKEOVER.get(cls) if p[cls] >= ROLE_THRESHOLD else None)
        out.append((map_features(descs, roles), goal_id))
    return out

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


VALUES = {
    'green': ['grass', 'forest', 'wood', 'park', 'meadow', 'garden', 'scrub', 'heath', 'orchard', 'vineyard', 'recreation ground',
              'nature reserve', 'parco', 'giardino', 'giardini pubblici', 'bosco', 'prato', 'verde pubblico', 'parco urbano',
              'area verde', 'aiuola', 'frutteto', 'vigneto', 'macchia', 'wald', 'wiese', 'garten', 'parc', 'jardin', 'foret',
              'bois', 'prairie', 'parque', 'bosque', 'jardín', 'jardim', 'floresta', 'mata', 'zona verde', 'verde attrezzato'],
    'water': ['water', 'river', 'lake', 'stream', 'canal', 'reservoir', 'pond', 'wetland', 'lago', 'fiume', 'torrente', 'canale',
              'stagno', 'palude', 'bacino', 'acque interne', 'wasser', 'fluss', 'see', 'bach', 'lac', 'riviere', 'eau', 'rio',
              'agua', 'embalse', 'lagoa', 'ribeira'],
    'built': ['residential', 'house', 'apartments', 'commercial', 'industrial', 'retail', 'office', 'yes', 'church', 'garage',
              'edificio', 'abitazione', 'capannone', 'fabbricato', 'residenziale', 'commerciale', 'industriale', 'wohnhaus',
              'gebaeude', 'batiment', 'maison', 'edificio residencial', 'casa'],
    'roads': ['motorway', 'primary', 'secondary', 'tertiary', 'residential', 'service', 'footway', 'cycleway', 'path', 'track',
              'autostrada', 'strada statale', 'strada comunale', 'viale', 'via', 'sentiero', 'strasse', 'route', 'calle',
              'carretera', 'estrada'],
}


NAMELESS = ('layer', 'nuovo layer', 'new layer', 'scratch layer', 'layer temporaneo', 'temporary layer', 'senza titolo', 'untitled', 'background',
            'sfondo', 'hintergrund', 'fond', 'fondo', 'fundo', 'output', 'reprojected', 'riproiettato', 'sin titulo', 'sans titre', 'unbenannt',
            'export', 'joined layer', 'extracted', 'estratto', 'foglio', 'sheet', 'csv', 'points', 'punti', 'puntos', 'punkte', 'pontos')


def value_examples(rnd, n=60):
    """Anonymous names whose table says what the layer is; mixed tables stay 'other'."""
    out = []
    geoms = {'green': ['polygon'], 'water': ['polygon', 'line'], 'built': ['polygon'], 'roads': ['line']}
    for role, pool in VALUES.items():
        for _ in range(n):
            picks = [rnd.choice(pool) for _ in range(rnd.randint(3, 12))]
            if rnd.random() < .15:
                other = rnd.choice([r for r in VALUES if r != role])
                picks += [rnd.choice(VALUES[other]) for _ in range(max(1, len(picks) // 5))]
            desc = {'name': rnd.choice(['layer', 'export', 'dati', 'data', 'shape', 'tavola']) + str(rnd.randint(1, 99)),
                    'geometry': rnd.choice(geoms[role]), 'kind': 'vector', 'renderer': 'single',
                    'fields': rnd.sample(['name', 'nome', 'landuse', 'fclass', 'tipo', 'osm_id', 'area'], rnd.randint(1, 4)),
                    'values': picks}
            out.append((layer_features(desc), role))
    for _ in range(4 * n):   # a name that says nothing, a table that says nothing: any geometry, no guess
        desc = {'name': name_variants(rnd, rnd.choice(NAMELESS) + str(rnd.choice(('', '', rnd.randint(1, 30))))),
                'geometry': rnd.choice(['point', 'point', 'line', 'polygon', None]), 'kind': 'vector', 'renderer': 'single',
                'fields': rnd.sample(['id', 'fid', 'note', 'x', 'y', 'value'], rnd.choice((0, 0, 0, 1, 2)))}
        out.append((layer_features(desc), 'other'))
    for _ in range(n):       # a land-use table that mixes everything: no single role
        picks = [rnd.choice(VALUES[rnd.choice(list(VALUES))]) for _ in range(rnd.randint(6, 14))]
        desc = {'name': 'uso_suolo' + str(rnd.randint(1, 9)), 'geometry': 'polygon', 'kind': 'vector',
                'renderer': 'single', 'fields': ['landuse', 'osm_id'], 'values': picks}
        out.append((layer_features(desc), 'other'))
    return out


def role_examples(rnd, n_per_word=6):
    out = value_examples(rnd)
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


def product_examples(rnd, n_per_name=PRODUCT_COPIES):
    """Layers of national and world products, by their real names, and one-word names in six languages."""
    out = []
    tested = {name for name, _g, _r in HELD_OUT}
    names = [row for row in rows() if row[0] not in tested] + [(word, rnd.choice(ROLES[role][1]), role) for role, words in SINGULAR.items() for word in words.split()]
    for name, geometry, role in names:
        for i in range(n_per_name):
            text = name if i % 2 == 0 else rnd.choice((name.lower(), name + rnd.choice(SUFFIXES).replace(' ', '_'), rnd.choice(PREFIXES).replace(' ', '_') + name))
            desc = {'name': text, 'geometry': geometry if rnd.random() < .85 else None, 'kind': 'raster' if geometry == 'raster' else 'vector',
                    'renderer': 'single', 'fields': rnd.sample(ROLES[role][2], rnd.choice((0, 0, 0, 1, 2)))}
            out.append((layer_features(desc), role))
    for role, tables in FIELDS.items():
        for table in tables.split('|'):
            fields = table.split(',')
            for _ in range(8 if n_per_name else 0):
                desc = {'name': name_variants(rnd, rnd.choice(NAMELESS) + str(rnd.choice(('', '', rnd.randint(1, 30))))),
                        'geometry': rnd.choice(ROLES[role][1]), 'kind': 'vector', 'renderer': 'single',
                        'fields': rnd.sample(fields, rnd.randint(max(1, len(fields) - 2), len(fields))) + rnd.sample(['id', 'fid', 'objectid', 'geom', 'shape_leng', 'layer', 'path'], rnd.randint(0, 3))}
                out.append((layer_features(desc), role))
    return out


def lessons():
    """Names labelled by hand because the previous version was unsure of them ('train' rows of gold.jsonl)."""
    return [(title_features(g['text']), g['labels'][0]) for g in gold_rows() if g['split'] == 'train']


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


# version 5: what the maps of each trade are made of, from the lists of the six languages
GOAL_POOLS = {
    'healthcare': 'ospedali|farmacie|ambulatori|case di riposo|presidi sanitari|medici di base|hospitals|pharmacies|clinics|nursing homes|doctors|health centres|disease incidence|vaccination sites'
                  '|Krankenhäuser|Apotheken|Ärzte|Pflegeheime|Gesundheitsämter|Rettungsdienst|hôpitaux|pharmacies|médecins|centres de santé|maisons de retraite|hospitales|farmacias|centros de salud|médicos'
                  '|hospitais|farmácias|centros de saúde|mortalità|epidemiologia|distretti sanitari',
    'mobility': 'fermate autobus|piste ciclabili|parcheggi|linee tram|stazioni|traffico|bus stops|cycle paths|car parks|traffic flow|train stations|bus routes|Haltestellen|Radwege|Parkplätze|Buslinien|Bahnhöfe'
                '|Verkehrsaufkommen|arrêts de bus|lignes de bus|pistes cyclables|parkings|gares|comptages routiers|paradas de bus|aparcamientos|líneas de metro|estaciones|vías ciclistas|paragens|linhas de metro'
                '|parques de estacionamento|isocrone|bike sharing|ferrovie|railways|Bahnlinien',
    'urban_planning': 'piano regolatore|zonizzazione|lotti|particelle catastali|edifici|fabbricati|isolati|aree dismesse|vincoli|zoning plan|parcels|building footprints|plots|heritage buildings|vacant land'
                      '|Bebauungspläne|Flurstücke|Gebäude|Baulücken|Flächennutzungsplan|zonage PLU|parcelles|bâtiments|friches|emplacements réservés|planeamiento|parcelas|edificios|solares|plano diretor municipal'
                      '|lotes|edificado|quartieri|uso del suolo urbano|land use',
    'environment': 'aree protette|boschi|zone umide|bacini idrografici|fiumi|laghi|habitat|riserve naturali|protected areas|woodland|wetlands|rivers|lakes|species records|soil erosion|Schutzgebiete|Wälder|Biotope'
                   '|Flüsse|Seen|Einzugsgebiete|sites naturels|forêts|zones humides|cours d’eau|étangs|espacios protegidos|bosques|ríos|humedales|áreas protegidas|florestas|rios|albufeiras|vegetazione|qualità delle acque',
    'generic': 'layer|export|dati|output|risultato|temp|prova|buffer|intersezione|griglia|punti|poligoni|selezione|copia|result|sketch|draft|grid|points|clip|dissolve|Ergebnis|Entwurf|Punkte|Raster|résultat|brouillon'
               '|sans titre|resultado|borrador|puntos|sin título|rascunho|pontos|sem título|sheet1|untitled|centroids|join|merge',
}
TESTED = {norm(row[0]) for maps in (HELD_OUT_MAPS, HELD_OUT_MAPS_2) for m in maps for row in m[1]}   # never learned
BACKGROUND = 'strade|comuni|confini|roads|boundaries|Straßen|Gemeinden|routes|communes|calles|municipios|estradas|concelhos|acqua|water|edifici|buildings|quartieri|districts'


def trade_examples(rnd, n=420):
    """Maps of a trade: most layers from its pool, a few from the basemap every map has."""
    out = []
    for goal, words in GOAL_POOLS.items():
        pool = [w for w in words.split('|') if norm(w) not in TESTED]
        for _ in range(n):
            names = rnd.sample(pool, rnd.choice((1, 2, 2, 3, 3, 4)))
            if goal != 'generic':
                names += rnd.sample(BACKGROUND.split('|'), rnd.choice((0, 0, 1, 1, 2)))
                names += rnd.sample(GOAL_POOLS['generic'].split('|'), rnd.choice((0, 0, 0, 1)))
            rnd.shuffle(names)
            descs = [{'name': name_variants(rnd, name)} for name in names]
            roles = [next((r for r in ROLE_CLASSES if r in themes(name)), None) if rnd.random() < .85 else None for name in names]
            out.append((map_features(descs, [ROLE_TO_MAKEOVER.get(r) for r in roles]), goal))
    return out


# what a layer is for the site analyses: name words, geometries
PARTS_LEXICON = {
    'trees': ('alberi|alberature|filari|alberi monumentali|trees|street trees|tree points|tree inventory|Bäume|Baumkataster|Baumbestand|arbres|arbres remarquables|árboles|arbolado|árvores|arvoredo', ['point', 'point', 'polygon']),
    'cycle': ('piste ciclabili|ciclovie|rete ciclabile|percorsi ciclabili|bike lanes|cycle paths|cycleways|bike network|Radwege|Radrouten|Radnetz|pistes cyclables|voies cyclables|carriles bici|vías ciclistas|ciclovias|cycleway', ['line']),
    'foot': ('percorsi pedonali|sentieri|marciapiedi|aree pedonali|rete pedonale|footpaths|footways|sidewalks|pedestrian network|walking routes|Fußwege|Gehwege|Wanderwege|Fußgängerzone|sentiers|trottoirs|chemins piétons|senderos|aceras|percursos pedonais|passeios|footway', ['line', 'line', 'polygon']),
    'barrier': ('barriere architettoniche|barriere|ostacoli|punti non accessibili|gradini|accessibility barriers|obstacles|inaccessible points|steps|Barrieren|Hindernisse|obstacles accessibilité|points non accessibles|barreras arquitectónicas|obstáculos|barreiras|barreiras arquitetónicas', ['point', 'point', 'line']),
    'potential': ('aree dismesse|aree di trasformazione|lotti liberi|aree potenziali|potenziale urbano|parco potenziale|brownfield sites|vacant land|development sites|potential housing|potential park|opportunity sites|Brachflächen|Baulücken|Entwicklungsflächen|Potenzialflächen|friches|friches urbaines|potentiel foncier|zones à urbaniser|solares|suelo vacante|áreas de oportunidad|terrenos vagos|áreas a reabilitar', ['polygon', 'polygon', 'point']),
}


def part_examples(rnd, n_per_word=10):
    out = []
    for part, (words, geoms) in PARTS_LEXICON.items():
        for word in words.split('|'):
            for _ in range(n_per_word):
                out.append((layer_features({'name': name_variants(rnd, word), 'geometry': rnd.choice(geoms), 'kind': 'vector', 'renderer': 'single',
                                            'fields': rnd.sample(['id', 'name', 'nome', 'tipo', 'type', 'note', 'data'], rnd.randint(0, 4))}), part))
    for role, (words, geoms, fields) in ROLES.items():        # everything else a map holds
        for word in words:
            if not themes(word, PARTS):
                for _ in range(2):
                    out.append((layer_features({'name': name_variants(rnd, word), 'geometry': rnd.choice(geoms), 'kind': 'vector', 'renderer': 'single',
                                                'fields': rnd.sample(fields, rnd.randint(0, min(5, len(fields))))}), 'none'))
    return out


def goal_examples(rnd, n=1500):
    out = []
    roles_all = [r for r in ROLES if r != 'other']
    for _ in range(n):
        roles = [rnd.choice(roles_all) for _ in range(rnd.randint(2, 7))]
        # real projects also hold layers with no theme (exports, buffers): many of them -> a generic map
        roles += ['other'] * rnd.choice((0, 0, 0, 1, 2, len(roles) * 3))
        descs = [{'name': rnd.choice(ROLES[r][0])} for r in roles]
        scores = {g: sum(w * roles.count(r) for r, w in rule.items()) / len(roles) for g, rule in GOAL_RULES.items()}
        best = max(scores, key=scores.get)
        label = best if scores[best] >= 1.2 else 'generic'
        # the plugin passes the Makeover's roles (accent, not poi; rail drawn as roads): train on those
        out.append((map_features(descs, [ROLE_TO_MAKEOVER.get(r) for r in roles]), label))
    return out


def title_features(text):
    """A dataset title has no geometry, renderer or fields: only name features."""
    return {k: v for k, v in layer_features({'name': text}).items() if not k.startswith(('g:', 'k:', 'r:'))}


def held_out(key):
    return int(hashlib.sha1(key.encode('utf-8')).hexdigest(), 16) % 5 == 0   # nosec B324: split, not security


def test_row(row):
    return held_out(row['catalog'] or row['id'])


def real_examples():
    """(train, test) lists of (features, label, text) for the role and nature tasks."""
    sets = {'role': ([], []), 'nature': ([], []), 'part': ([], []), 'file': ([], []), 'unnamed': []}
    seen = {}
    gold = gold_rows()                 # labelled by hand: neither they nor their series may be learned
    gold_ids = {g['id'] for g in gold}
    gold_series = {' '.join(tokens(g['text'])[:4]) for g in gold}
    if REAL.exists():
        for line in REAL.open(encoding='utf-8'):
            row = json.loads(line)
            believed = {'role': believed_role, 'part': believed_part}.get(row['task'], lambda _t, name: name)
            label = believed(row['text'], row['label'])
            if row['task'] == 'role' and not test_row(row) and row['id'] not in gold_ids:
                for name in [row['text'], *(row.get('files') or ())[:1]]:
                    start = (row['catalog'], ' '.join(tokens(name)[:2]))
                    if not themes(name) and start not in seen:
                        seen[start] = 1
                        sets['unnamed'].append((title_features(name), 'other'))
            if label is None:          # not a map layer, or no word supports the label: see clean_labels.py
                continue
            if row['id'] in gold_ids or ' '.join(tokens(row['text'])[:4]) in gold_series:
                continue
            series = (row['task'], row['catalog'], ' '.join(tokens(row['text'])[:4]))
            seen[series] = seen.get(series, 0) + 1
            if seen[series] > SAME_SERIES:       # "Train movements - Poland (2015)", (2016)...: one lesson, not fifty
                continue
            test = test_row(row)
            for name in dict.fromkeys(row.get('files') or ()):       # what the file is called, when the name says it
                told = believed(name, label) if row['task'] != 'nature' else None
                if told:
                    sets['file' if row['task'] == 'role' else 'part'][test].append((title_features(name), told, name))
            if row['task'] == 'part' and label in PART_ROLE and 'count' not in themes(row['text'], MEASURES):
                sets['role'][test].append((title_features(row['text']), PART_ROLE[label], row['text']))
            split = sets[row['task']][test]
            split.append((title_features(row['text']), label, row['text']))
            if row['task'] == 'nature' and row['label'] == 'quantitative':   # measured values: not a basemap role
                sets['role'][held_out(row['catalog'] or row['id'])].append(
                    (title_features(row['text']), 'other', row['text']))
    if PRIVATE.exists():
        with PRIVATE.open(encoding='utf-8', newline='') as fh:
            for row in csv.DictReader(fh):
                label = (row['label'] or row['suggested']).strip()
                desc = {'name': row['name'], 'geometry': row['geometry'], 'kind': row['kind'],
                        'renderer': row['renderer'], 'fields': [f for f in row['fields'].split('|') if f]}
                if row.get('part') in PART_CLASSES:         # said by a user in "Analisi"
                    sets['part'][held_out(row['name'])].append((layer_features(desc), row['part'], row['name']))
                if label in ROLE_CLASSES:
                    sets['role'][held_out(row['name'])].append((layer_features(desc), label, row['name']))
    return sets


def rules_role(text):
    """What the plugin's rules alone say about a name (no geometry: titles have none). None = not recognised."""
    from envirostyle.core import normalize, suggest_style
    from envirostyle.makeover import _TRANSPORT, is_rail
    if is_rail(text):
        return 'rail'
    role = suggest_style(text).get('role')
    if role == 'water':
        return 'water'
    if role in {'open_space', 'parks', 'sports_grounds'}:
        return 'green'
    if role in {'base_buildings', 'residential', 'residential_low', 'residential_mid', 'residential_light', 'industrial',
                'commercial', 'commercial_public', 'office_commercial', 'civic_institutions', 'civic_education',
                'high_density_mixed'}:
        return 'built'
    if role == 'site':
        return 'poi'
    if _TRANSPORT.search(normalize(text)):
        return 'roads'
    return None


def rules_report(examples):
    """The rules alone on the same test: right, wrong and silent, to compare with the Assistant."""
    right = wrong = silent = 0
    for _features, label, text in examples:
        guess = rules_role(text)
        if guess is None:
            silent += 1
        elif guess == label:
            right += 1
        else:
            wrong += 1
    n = max(1, len(examples))
    answered = max(1, right + wrong)
    return {'accuracy': round(right / n, 3), 'precision_when_answering': round(right / answered, 3),
            'coverage': round((right + wrong) / n, 3), 'examples': len(examples)}


def gold_rows():
    path = ROOT / 'data' / 'training' / 'gold.jsonl'
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()] if path.exists() else []


def gold_report(model):
    """Titles and file names labelled by hand, the 'final' ones (160 for version 5, 240 more for version 6): their errors are never looked at.
    A title that can be read in two ways accepts both."""
    out = {}
    for kind in ('title', 'file'):
        rows = [(model.proba(title_features(g['text'])), g['labels']) for g in gold_rows() if g['kind'] == kind and g['split'].startswith('final')]
        best = [(max(p, key=p.get), max(p.values()), labels) for p, labels in rows]
        theme = [b for b in best if 'other' not in b[2]]
        sure = [b for b in best if b[1] >= ROLE_THRESHOLD]
        out[kind] = {'examples': len(best), 'accuracy': round(sum(g in lab for g, _p, lab in best) / len(best), 3),
                     'themes': len(theme), 'themes_found': round(sum(g in lab for g, _p, lab in theme) / len(theme), 3),
                     'confident_precision': round(sum(g in lab for g, _p, lab in sure) / len(sure), 3),
                     'coverage': round(len(sure) / len(best), 3)}
    total = sum(row['examples'] for row in out.values())
    out['examples'] = total
    out['accuracy'] = round(sum(row['accuracy'] * row['examples'] for row in (out['title'], out['file'])) / total, 3)
    return out


def report(model, examples, threshold=ROLE_THRESHOLD):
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


def _typo(rnd, text):
    if len(text) < 6 or rnd.random() > .15:
        return text
    i = rnd.randrange(1, len(text) - 1)
    return text[:i] + text[i + 1:] if rnd.random() < .5 else text[:i - 1] + text[i] + text[i - 1] + text[i + 1:]


def intent_examples(rnd, per_phrase=6):
    """Requests in six languages from scripts/intent_phrases.py, slots filled, polite openers and typos added."""
    sys.path.insert(0, str(ROOT / 'scripts'))
    from intent_phrases import GOALS, LAYERS, OPENERS, PALETTES, PHRASES, ROLES
    from intent_grammar import phrases as grammar
    from intent_phrases_more import MORE, RECIPES
    out = []
    for intent, by_lang in PHRASES.items():
        for lang, phrases in by_lang.items():
            for phrase in phrases + MORE[intent][lang].split('|'):
                for _ in range(per_phrase):
                    text = phrase.format(role=rnd.choice(ROLES[lang]), goal=rnd.choice(GOALS[lang]),
                                         layer=rnd.choice(LAYERS), palette=rnd.choice(PALETTES))
                    if intent != 'unknown':
                        text = rnd.choice(OPENERS[lang]) + text
                    text = _typo(rnd, text if rnd.random() < .7 else text.lower())
                    out.append((request_features(text), intent))
    for phrase, intent in grammar(rnd, ROLES, PALETTES):
        out.append((request_features(_typo(rnd, phrase if rnd.random() < .7 else phrase.lower())), intent))
    if PHRASES_SENT.exists():
        with PHRASES_SENT.open(encoding='utf-8', newline='') as fh:
            out += [(request_features(row['text']), row['intent']) for row in csv.DictReader(fh) if row['intent'] in INTENT_CLASSES] * per_phrase
    # the concepts alone, in no language: words the phrases above do not contain
    for intent, recipes in RECIPES.items():
        for recipe in recipes.split():
            for n in range(12):
                found = set(recipe.split('+')) | set(rnd.sample(('map', 'colour', 'try', 'keep', 'more'), 1 if n % 4 == 3 else 0))
                out.append((concept_only(found), intent))
    return out


def intent_heldout():
    sys.path.insert(0, str(ROOT / 'scripts'))
    from intent_phrases import HELD_OUT_REQUESTS, HELD_OUT_REQUESTS_2, HELD_OUT_REQUESTS_3
    both = HELD_OUT_REQUESTS + HELD_OUT_REQUESTS_2 + HELD_OUT_REQUESTS_3
    return [(request_features(t), label) for t, label in both], both


def blind_requests(model):
    """The fourth test, opened on the finished model only: the figure to publish."""
    from intent_phrases import HELD_OUT_REQUESTS_4
    right = 0
    for text, label in HELD_OUT_REQUESTS_4:
        p = model.proba(request_features(text))
        best = max(p, key=p.get)
        right += settle(text, best, p[best])[0] == label
    return {'accuracy': round(right / len(HELD_OUT_REQUESTS_4), 3), 'examples': len(HELD_OUT_REQUESTS_4)}


def train(classes, examples, rnd, epochs=12, lr=.25, prune=2e-3, l2=1e-6):
    model = SoftmaxModel(classes)
    data = list(examples)
    for epoch in range(epochs):
        rnd.shuffle(data)
        rate = lr / (1 + epoch * .4)
        for features, label in data:
            model.update(features, label, lr=rate, l2=l2)
    model.prune(threshold=prune, digits=3)
    return model


def accuracy(model, examples):
    hits = 0
    for features, label in examples:
        p = model.proba(features)
        hits += max(p, key=p.get) == label
    return hits / max(1, len(examples))


def train_role():
    rnd, real = random.Random(20261220), real_examples()
    unnamed = real['unnamed']
    rnd.shuffle(unnamed)
    titles = [(f, label) for f, label, _ in real['role'][0] + real['file'][0]] + unnamed[:UNNAMED]
    model = train(ROLE_CLASSES, role_examples(rnd) + product_examples(rnd) + lessons() * LESSON_WEIGHT + titles, rnd, **ROLE_TRAINING)
    return cooled(model, ROLE_TEMPERATURE)


def cooled(model, temperature):
    """The same answers, with a probability that says how often they are right (measured on the 'dev' hand labels)."""
    model.weights = {name: {c: round(w / temperature, 3) for c, w in row.items()} for name, row in model.weights.items()}
    model.bias = {c: round(w / temperature, 3) for c, w in model.bias.items()}
    return model


def train_small():
    rnd, real = random.Random(20261222), real_examples()
    nature = train(NATURE_CLASSES, nature_examples(rnd) + [(f, label) for f, label, _ in real['nature'][0]] * 2, rnd)
    rnd = random.Random(20261223)
    goal = train(GOAL_IDS, goal_examples(rnd) + trade_examples(rnd), rnd, epochs=4, lr=.2)   # users teach the rest
    rnd = random.Random(20261228)
    plain = [(f, 'none') for f, _l, text in real['role'][0] if not themes(text, PARTS)]
    rnd.shuffle(plain)
    part = train(PART_CLASSES, part_examples(rnd) + [(f, label) for f, label, _ in real['part'][0]] + plain[:2500], rnd, epochs=4, lr=.2, prune=.01)
    return nature, goal, part


def train_intent():
    rnd = random.Random(20261221)
    return train(INTENT_CLASSES, intent_examples(rnd), rnd, epochs=5, lr=.3, prune=.05)


def main():
    sys.path.insert(0, str(ROOT / 'scripts'))
    import train_symbols
    real = real_examples()
    with ProcessPoolExecutor(4) as pool:          # tasks do not depend on each other: each has its own stream
        jobs = [pool.submit(job) for job in (train_role, train_small, train_intent, train_symbols.train_symbol)]
        role, (nature, goal, part), intent, symbol = (job.result() for job in jobs)
    iheld, iraw = intent_heldout()
    held = [(layer_features({'name': n, 'geometry': g, 'kind': 'vector', 'renderer': 'single', 'fields': []}), r)
            for n, g, r in HELD_OUT]
    metrics = {
        'role_heldout_accuracy': round(accuracy(role, held), 3),
        'role_heldout_examples': len(held),
        'nature_train_accuracy': round(accuracy(nature, nature_examples(random.Random(7), 100)), 3),
        'goal_train_accuracy': round(accuracy(goal, goal_examples(random.Random(7), 300)), 3),
        'goal_heldout_accuracy': round(accuracy(goal, goal_heldout(role)), 3),
        'goal_heldout_examples': len(HELD_OUT_MAPS),
        'goal_second_accuracy': round(accuracy(goal, goal_heldout(role, HELD_OUT_MAPS_2)), 3),
        'part_real_test': report(part, real['part'][1] + [(f, 'none', t) for f, _l, t in real['role'][1] if not themes(t, PARTS)], threshold=.6),
        'file_real_test': report(role, real['file'][1]),
        'role_gold_test': gold_report(role),
        'role_real_train_examples': len(real['role'][0]),
        'role_real_test': report(role, real['role'][1]),
        'rules_real_test': rules_report(real['role'][1]),
        'intent_heldout_accuracy': round(accuracy(intent, iheld), 3),
        'intent_heldout_examples': len(iheld),
        'intent_blind_test': blind_requests(intent),
        'symbol_blind_test': train_symbols.report(symbol, 'final'),
        'nature_real_test': report(nature, real['nature'][1], threshold=.6),
    }
    for (text, label), (f, _) in zip(iraw, iheld):
        p = intent.proba(f)
        guess = max(p, key=p.get)
        if guess != label:
            print(f'  request miss: {text!r} -> {guess} ({p[guess]:.0%}), expected {label}', file=sys.stderr)
    if metrics['intent_heldout_accuracy'] < MIN_INTENT_HELDOUT and '--force' not in sys.argv:
        sys.exit(f'Not written: requests understood {metrics["intent_heldout_accuracy"]} (needs {MIN_INTENT_HELDOUT}).')
    previous = ROOT / 'models' / f'envirostyle-assistant-{VERSION - 1}.json'
    if previous.exists() and real['role'][1]:
        old = SoftmaxModel.from_dict(json.loads(previous.read_text(encoding='utf-8'))['tasks']['role'])
        metrics['previous_role_real_test'] = report(old, real['role'][1])
        metrics['previous_role_gold_test'] = gold_report(old)
        test = metrics['role_real_test']
        better = metrics['role_gold_test']['accuracy'] >= metrics['previous_role_gold_test']['accuracy']
        precise = test['confident_precision'] >= MIN_CONFIDENT_PRECISION
        print(json.dumps({'new': test, 'previous': metrics['previous_role_real_test']}, indent=1))
        if not (better and precise) and '--force' not in sys.argv:
            sys.exit(f'Not written: at least as good as v{VERSION - 1}={better}, '
                     f'confident precision {test["confident_precision"]} (needs {MIN_CONFIDENT_PRECISION}).')
    for (n, g, r), (f, _) in zip(HELD_OUT, held):
        p = role.proba(f)
        guess = max(p, key=p.get)
        if guess != r:
            print(f'  miss: {n!r} -> {guess} ({p[guess]:.0%}), expected {r}', file=sys.stderr)
    data = {'format': FORMAT, 'version': VERSION, 'created': CREATED,
            'license': 'GPL-3.0-or-later',
            'trained_on': 'EnviroStyle labelled lexicons; open-licence dataset titles from data.europa.eu '
                          '(see data/training/SOURCES.md), labels cleaned by scripts/clean_labels.py; '
                          'maintainer-reviewed project layer names; tested on titles labelled by hand (data/training/gold.jsonl)',
            'thresholds': {'role': ROLE_THRESHOLD, 'symbol': train_symbols.THRESHOLD},
            'signs': train_symbols.SIGNS,
            'metrics': metrics, 'tasks': {'role': role.to_dict(), 'nature': nature.to_dict(), 'goal': goal.to_dict(),
                      'intent': intent.to_dict(), 'part': part.to_dict(), 'symbol': symbol.to_dict()}}
    OUT.parent.mkdir(exist_ok=True)
    blob = (json.dumps(data, ensure_ascii=False, separators=(',', ':'), sort_keys=True) + '\n').encode('utf-8')
    OUT.write_bytes(blob)
    sha = hashlib.sha256(blob).hexdigest()
    MANIFEST.write_text(
        '"""Generated by scripts/train_assistant.py: the Assistant model the plugin may download."""\n'
        f'VERSION = {VERSION}\nURL = {URL!r}\nSHA256 = {sha!r}  # pragma: allowlist secret\nSIZE = {len(blob)}\n'
        f'METRICS = {json.dumps(metrics)}\n', encoding='utf-8')
    print(json.dumps(metrics), f'{len(blob) / 1024:.0f} KB', sha[:12])


if __name__ == '__main__':
    main()
