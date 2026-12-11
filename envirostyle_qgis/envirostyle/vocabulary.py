"""EnviroStyle vocabulary: bundled, sector-aware, extensible, stdlib-only.

External palette packs live in the user's home directory, not inside the
installed QGIS plugin. Updating colours therefore never requires a reinstall.
"""
from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import json
import os
import re
import tempfile

HEX = re.compile(r'^#[0-9A-Fa-f]{6}$')
ID = re.compile(r'^[a-z][a-z0-9_]{2,64}$')
ROLES = ('water', 'green', 'built', 'accent', 'background', 'roads')


def user_palette_path():
    """Storage location for user imports; overridable during tests."""
    return Path(os.environ.get('ENVIROSTYLE_USER_VOCABULARY',
        str(Path.home() / '.envirostyle' / 'palette_packs.json')))


def _validate_entry(entry):
    if not isinstance(entry, dict) or not ID.fullmatch(str(entry.get('id', ''))):
        raise ValueError('Ogni palette richiede un ID stabile (lettere minuscole e underscore).')
    if not str(entry.get('name', '')).strip():
        raise ValueError('La palette richiede un nome.')
    swatches = entry.get('swatches', [])
    if not isinstance(swatches, list) or len(swatches) != 5 or any(
            not isinstance(s, dict) or not HEX.fullmatch(str(s.get('hex', '')))
            for s in swatches):
        raise ValueError('Ogni palette richiede cinque codici HEX #RRGGBB validi.')
    roles = entry.get('map_roles', {})
    if not isinstance(roles, dict) or any(not HEX.fullmatch(str(roles.get(r, ''))) for r in ROLES):
        raise ValueError('Una palette deve definire acqua, verde, edifici, accenti, sfondo e strade.')
    if not ID.fullmatch(str(entry.get('group', ''))):
        raise ValueError('Ogni palette deve indicare un gruppo valido.')
    if entry.get('classification') != 'basemap_design_only':
        raise ValueError('L’importazione automatica accetta solo palette basemap_design_only.')
    outlines = entry.get('outlines', {})
    if not isinstance(outlines, dict) or any(not HEX.fullmatch(str(v)) for v in outlines.values()):
        raise ValueError('I contorni (outlines) devono essere codici HEX #RRGGBB.')
    harmony = entry.get('harmony', {})
    if not isinstance(harmony, dict) or any(k not in ('main', 'accent', 'light', 'dark') or
                                            not HEX.fullmatch(str(v)) for k, v in harmony.items()):
        raise ValueError('I colori di armonia (main, accent, light, dark) devono essere codici HEX #RRGGBB.')
    sectors = entry.get('sectors', [])
    if not isinstance(sectors, list) or not sectors or any(not isinstance(s, str) or not s for s in sectors):
        raise ValueError('Ogni palette richiede almeno un settore di utilizzo.')
    return entry


def _read_extra():
    path = user_palette_path()
    if not path.is_file():
        return {'collections': {}, 'palettes': []}
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('Il file delle palette personalizzate non è un JSON valido.')
    return data


@lru_cache(maxsize=1)
def vocabulary():
    """Merge bundled defaults, verified official cache and private user imports.

    No network request is performed here. Personal imports are never exported.
    """
    base = json.loads(Path(__file__).with_name('vocabulary.json').read_text(encoding='utf-8'))
    # Verified official updates override matching bundled IDs; user palettes
    # remain private and cannot silently replace an official palette.
    from .cloud_catalog import get_official_state
    state = get_official_state()
    if state['valid']:
        official = state['catalog']
        by_id = {p['id']: i for i, p in enumerate(base['palettes'])}
        for entry in official['palettes']:
            if entry['id'] in by_id:
                base['palettes'][by_id[entry['id']]] = deepcopy(entry)
            else:
                by_id[entry['id']] = len(base['palettes'])
                base['palettes'].append(deepcopy(entry))
        for key, group in official['collections'].items():
            base['collections'][key] = deepcopy(group)
    extra = _read_extra()
    if not extra.get('palettes'):
        return _with_high_contrast(base)
    ids = {p['id'] for p in base['palettes']}
    for key, group in extra.get('collections', {}).items():
        if key in base['collections']:
            existing_ids = base['collections'][key]['ids']
            for i in group.get('ids', []):
                if i not in existing_ids:
                    existing_ids.append(i)
        else:
            base['collections'][key] = deepcopy(group)
    for palette in extra['palettes']:
        _validate_entry(palette)
        if palette['id'] not in ids:
            base['palettes'].append(deepcopy(palette))
            ids.add(palette['id'])
        else:
            # user edits of their own palettes replace the previous version
            for i, existing in enumerate(base['palettes']):
                if existing['id'] == palette['id'] and existing.get('user_authored'):
                    base['palettes'][i] = deepcopy(palette)
    return _with_high_contrast(base)


HIGH_CONTRAST_COLLECTION = 'high_contrast'


def _with_high_contrast(base):
    """Add an automatically generated '<id>_hc' variant for every palette."""
    from .high_contrast import high_contrast_variant
    ids = {p['id'] for p in base['palettes']}
    variants = []
    for entry in list(base['palettes']):
        if entry.get('variant') == 'high_contrast':
            continue
        hc = high_contrast_variant(entry)
        if hc['id'] not in ids:
            variants.append(hc)
            ids.add(hc['id'])
    base['palettes'].extend(variants)
    group = base['collections'].setdefault(HIGH_CONTRAST_COLLECTION, {
        'name': 'Alto contrasto · contorni 3:1',
        'description': 'Varianti generate: contorni >= 3:1 su sfondo e riempimento, strade scurite.',
        'ids': []})
    for v in variants:
        if v['id'] not in group['ids']:
            group['ids'].append(v['id'])
    base['total_palettes'] = len(base['palettes'])
    return base


def save_user_palette(entry, collection='mie_palette', collection_name='Le mie palette'):
    """Create or update one user-authored palette (used by the palette editor).

    Stored only in the user's home folder, never inside the plugin.
    """
    entry = deepcopy(entry)
    entry.setdefault('group', collection)
    entry.setdefault('classification', 'basemap_design_only')
    entry.setdefault('sectors', ['custom'])
    entry.setdefault('provenance', 'user_authored')
    entry['user_authored'] = True
    entry.pop('variant', None)
    entry.pop('variant_of', None)
    _validate_entry(entry)
    official = {p['id'] for p in json.loads(Path(__file__).with_name('vocabulary.json')
                .read_text(encoding='utf-8'))['palettes']}
    if entry['id'] in official or entry['id'].endswith('_hc'):
        raise ValueError('Scegli un ID nuovo: non si sovrascrivono palette ufficiali o varianti.')
    current = _read_extra()
    current.setdefault('palettes', [])
    current.setdefault('collections', {})
    current['palettes'] = [p for p in current['palettes'] if p.get('id') != entry['id']]
    current['palettes'].append(entry)
    group = current['collections'].setdefault(entry['group'],
        {'name': collection_name, 'ids': [], 'description': 'Palette create con l’editor.'})
    if entry['id'] not in group['ids']:
        group['ids'].append(entry['id'])
    path = user_palette_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                     delete=False, suffix='.json') as f:
        json.dump(current, f, ensure_ascii=False, indent=2)
        temp_name = f.name
    os.replace(temp_name, path)
    vocabulary.cache_clear()
    return get_design_palette(entry['id'])


def list_palette_collections():
    return {key: value['name'] for key, value in vocabulary()['collections'].items()}


def list_design_palettes(collection=None, sector=None):
    """Deep-copy palette entries, optionally filtering by collection and sector."""
    entries = vocabulary()['palettes']
    if collection is not None:
        if collection not in vocabulary()['collections']:
            raise ValueError(f'Collezione sconosciuta: {collection}')
        identifiers = set(vocabulary()['collections'][collection]['ids'])
        entries = [p for p in entries if p['id'] in identifiers]
    if sector and sector != 'all':
        entries = [p for p in entries if sector in p.get('sectors', [])]
    return deepcopy(entries)


def list_sectors():
    return sorted({sector for p in vocabulary()['palettes'] for sector in p.get('sectors', [])})


def get_design_palette(palette_id):
    for entry in vocabulary()['palettes']:
        if entry['id'] == palette_id:
            return deepcopy(entry)
    raise ValueError(f'Palette sconosciuta: {palette_id}')


def import_palette_pack(filename):
    """Validate + merge a JSON palette pack into user storage atomically.

    Never writes to the plugin's install directory. No code execution.
    Reimporting the same pack is idempotent and reports zero additions.
    """
    source = Path(filename)
    if source.stat().st_size > 4_000_000:
        raise ValueError('Il pacchetto JSON supera il limite di 4 MB.')
    pack = json.loads(source.read_text(encoding='utf-8'))
    if not isinstance(pack, dict):
        raise ValueError('Pacchetto JSON non valido.')
    collections = pack.get('collections', {})
    entries = pack.get('palettes', [])
    if not isinstance(collections, dict) or not isinstance(entries, list):
        raise ValueError('Sono richiesti collections (object) e palettes (array).')
    if len(entries) > 500:
        raise ValueError('Importare massimo 500 palette alla volta.')
    for key, group in collections.items():
        if not ID.fullmatch(str(key)) or not isinstance(group, dict) or not group.get('name'):
            raise ValueError(f'Gruppo non valido: {key}')
        if not isinstance(group.get('ids', []), list):
            raise ValueError('ids deve essere un array.')
    known = {p['id'] for p in vocabulary()['palettes']}
    pending = {}
    for entry in entries:
        _validate_entry(entry)
        if entry['group'] not in collections and entry['group'] not in vocabulary()['collections']:
            raise ValueError(f'Gruppo non dichiarato: {entry["group"]}')
        if entry['id'] not in known:
            pending[entry['id']] = entry
    if not pending:
        return {'added': 0, 'total': len(known), 'path': str(user_palette_path())}
    current = _read_extra()
    current.setdefault('palettes', [])
    current.setdefault('collections', {})
    for key, group in collections.items():
        if key not in current['collections']:
            current['collections'][key] = {'name': group['name'], 'ids': [],
                     'description': group.get('description', '')}
    for entry in pending.values():
        current['palettes'].append(entry)
        group = current['collections'].setdefault(entry['group'],
            {'name': collections.get(entry['group'], vocabulary()['collections'].get(entry['group'], {})).get('name', entry['group']), 'ids': [], 'description': ''})
        if entry['id'] not in group['ids']:
            group['ids'].append(entry['id'])
    path = user_palette_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                     delete=False, suffix='.json') as f:
        json.dump(current, f, ensure_ascii=False, indent=2)
        temp_name = f.name
    os.replace(temp_name, path)
    vocabulary.cache_clear()
    return {'added': len(pending), 'total': len(vocabulary()['palettes']), 'path': str(path)}
