import importlib.util
import json
from pathlib import Path
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODPATH = ROOT / 'envirostyle_qgis'
spec = importlib.util.spec_from_file_location('symbol_studio_core', MODPATH / 'symbol_studio_core.py')
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)


def test_catalog_has_all_shapes_and_distinct_ids():
    styles = [core.normalize(s) for s in core.BUILTIN]
    assert {s['kind'] for s in styles} == set(core.KINDS)
    assert len({s['id'] for s in styles}) == len(styles)
    assert len(styles) >= 12


def test_builtin_names_and_categories_have_english_translations():
    catalog = importlib.util.spec_from_file_location('catalog', MODPATH / 'i18n_catalog.py')
    cat = importlib.util.module_from_spec(catalog)
    catalog.loader.exec_module(cat)
    words = (MODPATH / 'i18n_langs' / 'ui_words.py').read_text(encoding='utf-8')
    for s in core.BUILTIN:
        assert s['name'] in cat.EN or s['name'] in words, s['name']
        assert s['category'] in cat.EN or f"('{s['category']}'," in words, s['category']
    road = next(s for s in core.BUILTIN if s['id'] == 'road')
    assert core.builtin_display_name(road, cat.EN.get) == 'Main road'
    mine = dict(road, name='Strada del mio ente')      # the user's own name is never translated
    assert core.builtin_display_name(mine, cat.EN.get) == 'Strada del mio ente'


@pytest.mark.parametrize('bad', [
    {'kind': 'raster'}, {'kind': 'line', 'id': '../escaped'},
    {'kind': 'point', 'id': 'bad:one'}, {'kind': 'line', 'color': '#GGGGGG'},
    {'kind': 'point', 'size': float('nan')}, {'kind': 'line', 'width': True},
    {'kind': 'polygon', 'fill_style': '__import__'},
    {'kind': 'point', 'native_xml': '<!DOCTYPE svg><symbol />'},
    {'kind': 'point', 'evil': 'run'},
])
def test_rejects_bad_symbol(bad):
    entry = dict(core.BUILTIN[0])
    entry.update(bad)
    with pytest.raises(ValueError):
        core.normalize(entry)


def test_atomic_library_roundtrip(tmp_path):
    library = tmp_path / 'qgis' / 'envirostyle' / 'symbols.json'
    assert core.read_library(library) == []
    assert core.save_library(library, [core.BUILTIN[0]]) == 1
    assert core.read_library(library)[0]['name'] == core.BUILTIN[0]['name']
    assert not list(library.parent.glob('*.tmp'))
    assert core.save_library(library, []) == 0
    assert core.read_library(library) == []


def test_roundtrip_pack_without_external_files(tmp_path):
    p = tmp_path / 'my.envirostylepack'
    original = list(core.BUILTIN[:3])
    m = core.write_pack(p, 'My GIS', 'GIS designer', 'CC-BY-4.0', original)
    result, restored = core.read_pack(p)
    assert m == result
    assert restored == [core.normalize(x) for x in original]
    with zipfile.ZipFile(p) as z:
        assert set(z.namelist()) == {'symbols.json', 'manifest.json'}


def test_rejects_zip_traversal(tmp_path):
    p = tmp_path / 'attack.zip'
    with zipfile.ZipFile(p, 'w') as z:
        z.writestr('../evil.py', 'print(42)')
        z.writestr('manifest.json', '{}')
        z.writestr('symbols.json', '[]')
    with pytest.raises(ValueError):
        core.read_pack(p)


def test_rejects_oversized_zipbomb_metadata(tmp_path):
    p = tmp_path / 'large.zip'
    with zipfile.ZipFile(p, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('manifest.json', '{}')
        z.writestr('symbols.json', 'a' * (core.MAX_PACK_BYTES + 1))
    with pytest.raises(ValueError):
        core.read_pack(p)


def test_rejects_malformed_manifest(tmp_path):
    p = tmp_path / 'invalid.zip'
    with zipfile.ZipFile(p, 'w') as z:
        z.writestr('manifest.json', json.dumps({'format': 'fake'}))
        z.writestr('symbols.json', json.dumps([core.BUILTIN[0]]))
    with pytest.raises(ValueError):
        core.read_pack(p)


def test_prevents_duplicate_symbol_id():
    with pytest.raises(ValueError):
        core.validate_collection([core.BUILTIN[0]] * 2)


def test_merges_and_renames_imports():
    imported = core.unique_ids([core.BUILTIN[0], core.BUILTIN[0]], [core.BUILTIN[0]])
    assert len({s['id'] for s in imported}) == 3
    assert imported[0]['id'] == core.BUILTIN[0]['id']
    assert imported[1]['id'].startswith('monitoring-')


def test_bad_library_is_not_empty_library(tmp_path):
    library = tmp_path / 'bad.json'
    library.write_text('broken', encoding='utf-8')
    with pytest.raises(ValueError):
        core.read_library(library)


def test_no_zip_path_untrusted_writer(tmp_path):
    with pytest.raises(ValueError):
        core.write_pack(tmp_path / 'pack.py', 'a', 'b', 'CC0-1.0', [core.BUILTIN[0]])


def test_version_integrated_to_original_menu_and_preview():
    root = ROOT / 'envirostyle_qgis'
    studio = (root / 'studio.py').read_text(encoding='utf-8')
    menu = (root / 'studio_palette.py').read_text(encoding='utf-8')
    assert 'self._build_symbol_tab()' in studio
    assert 'return self._symbol_apply()' in studio
    assert 'result = self._symbol_preview(self._clone)' in studio
    assert 'self._sync_symbol_tab()' in studio
    nav = (root / 'navigation.py').read_text(encoding='utf-8')
    assert "('symbols', 'Simboli'" in nav and "('quality', 'Qualità dati'" in nav    # sections, not menu entries
    assert "menu.addMenu(tr('Simbologia'))" not in menu
    assert 'self._build_palette_tab()' in studio
    assert 'self._build_doctor_tab()' in studio
    assert (root / 'layer_doctor' / 'ui' / 'panel.py').is_file()
    assert not (root / 'layer_doctor' / 'ui' / 'dock.py').exists()   # no side panel


def test_library_update_not_touch_original(tmp_path):
    root = tmp_path / 'library.json'
    core.save_library(root, [core.BUILTIN[0]])
    original = root.read_bytes()
    with pytest.raises(ValueError):
        core.save_library(root, [{'id': 'bad!'}])
    assert root.read_bytes() == original

@pytest.mark.parametrize('kind,name,expected', [
    ('line', 'Fiumi principali', 'watercourse'),
    ('line', 'Rete stradale', 'road'),
    ('line', 'rail', 'railway'), ('line', 'Ferrovie RFI', 'railway'), ('line', 'Linee tram', 'tram'),
    ('line', 'Sentieri escursionistici', 'trail'),
    ('point', 'Ospedali', 'hospital'),
    ('point', 'Stazioni ARPA', 'monitoring'),
    ('polygon', 'Aree a rischio frana', 'risk'),
    ('polygon', 'Copertura forestale', 'vegetation'),
    ('polygon', 'Edifici comunali', 'residential'),
    ('line', 'unknown_line', 'boundary'),
    ('line', 'Autostrade', 'motorway'), ('line', 'Autobahnen 2024', 'motorway'), ('line', 'Strade statali', 'trunk_road'),
    ('line', 'Strade provinciali', 'secondary_road'), ('line', 'Strade comunali', 'local_road'), ('line', 'Strade metropolitane', 'road'),
    ('line', 'Confini provinciali', 'boundary'), ('line', 'Confini comunali', 'boundary'), ('line', 'linee_bus_2024', 'bus_line'),
    ('line', 'Straßenbahn', 'tram'), ('line', 'Metro', 'metro'), ('line', 'Curve di livello', 'contour'), ('line', 'Fognature', 'water_network'),
    ('point', 'Fermate autobus', 'stop'), ('point', 'Stazioni ferroviarie', 'station'), ('point', 'Scuole primarie', 'school'),
    ('point', 'Fermate non accessibili', 'barrier'), ('polygon', 'Laghi', 'lake'), ('polygon', 'Villaggio turistico', 'vegetation'),
    ('line', 'Faglie', 'fault'), ('line', 'faglie_dirette', 'normal_fault'), ('line', 'Sovrascorrimenti', 'thrust'),
    ('line', 'Tracce_sezione', 'section_trace'), ('line', 'Orli di scarpata', 'scarp'), ('line', 'Argini', 'levee'), ('line', 'Vie di fuga', 'evacuation'),
    ('line', 'Strade arginali', 'road'), ('line', 'Default lines', 'boundary'),
    ('point', 'Giaciture', 'bedding'), ('point', 'Sondaggi', 'borehole'), ('point', 'Boreholes', 'borehole'), ('point', 'Aree di attesa', 'assembly_point'),
    ('point', 'Idranti', 'hydrant'), ('polygon', 'Frane', 'landslide_area'), ('polygon', 'Aree allagabili', 'flood_area'),
    ('polygon', 'Pericolosità frana', 'risk'), ('polygon', 'Aree percorse dal fuoco 2023', 'burnt_area'), ('polygon', 'Rischio incendi', 'risk'),
    ('polygon', 'Aree di ammassamento', 'staging_zone'), ('polygon', 'Francia', 'risk'),
    ('polygon', 'Vigneti DOC', 'vineyard'), ('polygon', 'Olive groves', 'olive_grove'), ('polygon', 'Seminativi', 'arable'), ('polygon', 'Pascoli', 'pasture'),
    ('polygon', 'Aree irrigue', 'irrigated_area'), ('polygon', 'Serra de Estrela', 'vegetation'), ('line', 'Siepi e filari', 'hedgerow'),
    ('line', 'Muretti a secco', 'dry_wall'), ('point', 'Aziende agricole', 'farm'), ('point', 'Allevamenti', 'livestock'), ('point', 'Apiari', 'beehive'),
    ('point', 'Siti archeologici', 'arch_site'), ('point', 'Necropoli', 'burial'), ('point', 'Musei', 'monument'), ('line', 'Limite_di_scavo', 'dig_limit'),
    ('line', 'Strade romane', 'ancient_road'), ('line', 'US negative', 'dig_cut'), ('polygon', 'Saggi di scavo', 'dig_area'),
    ('polygon', 'Aree archeologiche', 'arch_area'), ('polygon', 'Rischio archeologico', 'risk'), ('polygon', 'Frammenti fittili', 'sherd_area'),
    ('point', 'Osservazioni di fauna', 'fauna_sighting'), ('point', 'Ecodotti', 'wildlife_crossing'), ('point', "Nidi d'infanzia", 'monitoring'), ('point', 'Asili nido', 'school'),
    ('point', 'Specie alloctone', 'invasive'), ('point', 'Boe di ormeggio', 'mooring'), ('point', 'Buoys', 'buoy_special'), ('point', 'Nidi di Caretta', 'sea_turtle'),
    ('line', 'Corridoi ecologici', 'eco_corridor'), ('line', 'Isobate 10 m', 'isobath'), ('line', 'Cavi sottomarini', 'sea_cable'), ('line', 'Erosione costiera', 'shore_erosion'),
    ('line', 'Corridoi autobus', 'bus_line'), ('polygon', 'Praterie di Posidonia', 'seagrass'), ('polygon', 'Habitat 92-43-CEE', 'habitat_area'),
    ('polygon', 'Buffer zone Unesco', 'buffer_zone'), ('polygon', 'Buffer 100 m', 'vegetation'), ('polygon', 'Divieto di ancoraggio', 'no_anchor'), ('polygon', 'Dune', 'dune'),
    ('point', 'Coni visivi', 'photo_point'), ('point', 'Cantieri', 'building_site'), ('point', 'Terme', 'spa'), ('point', 'Termini di confine', 'monitoring'),
    ('point', 'Cantine', 'winery'), ('point', 'Punti di degustazione', 'winery'), ('point', 'Stazioni ferroviarie', 'station'), ('point', 'Stazioni funivia', 'cable_station'),
    ('line', 'Strade di progetto', 'planned_road'), ('line', 'Baulinie', 'building_line'), ('line', 'Strade del vino', 'wine_route'), ('line', 'Strade', 'road'),
    ('line', 'Via Francigena', 'walking_route'), ('line', 'Piste ciclabili', 'cycleway'), ('line', 'Piste da sci', 'ski_run'), ('line', 'Seggiovie', 'cableway'),
    ('polygon', 'Centri storici', 'historic_centre'), ('polygon', 'Vincoli paesaggistici', 'landscape_constraint'), ('polygon', 'Piani attuativi', 'implementing_plan'),
    ('polygon', 'Aree industriali', 'productive_area'), ('polygon', 'Skigebiet', 'ski_area'), ('polygon', 'Campeggi', 'campsite_area'),
    ('polygon', 'Catasto 2024', 'parcel'), ('polygon', 'Rifiuti - Discariche - Catasto', 'vegetation'),
    ('point', 'BusStops', 'stop'), ('point', 'subwayStations', 'station'), ('point', 'River gauges', 'monitoring'), ('line', 'streets', 'road'), ('line', 'DepthContours', 'isobath'),
    ('polygon', 'Park', 'vegetation'), ('polygon', 'National parks', 'protected'),
    ('polygon', 'Particelle catastali', 'parcel'), ('polygon', 'Aree agricole', 'farmland'), ('polygon', 'Risk parcels', 'risk'),
])
def test_heuristic_is_geometry_aware(kind, name, expected):
    assert core.recommend_symbol_id(kind, name) == expected


@pytest.mark.parametrize('fields,expected', [
    (('id', 'immersione', 'inclinazione'), ('immersione', 0, 'inclinazione')), (('DIP_DIR', 'DIP'), ('DIP_DIR', 0, 'DIP')),
    (('strike', 'dip'), ('strike', 90, 'dip')), (('azimut', 'quota'), (None, 0, None)),
])
def test_bedding_turns_only_with_a_field_whose_name_is_clear(fields, expected):
    assert core.bedding_fields(fields) == expected
