"""Deterministic, QGIS-independent planning for project-wide cartographic makeovers.

Every proposal is a *design suggestion*. Scientific/thematic renderers are never
eligible for an automatic visual makeover. GIS application lives in the plugin.
"""

from __future__ import annotations

from copy import deepcopy
import re

from .core import normalize, suggest_style
from .matching import clean_hex, match_palettes, to_oklch, _make_oklch
from .vocabulary import list_design_palettes, list_palette_collections

# Every preset uses one fixed, designed palette. A user-supplied HEX locks one
# of the three primary semantic roles and regenerates *all three* proposals.
PRESETS = (
    {
        'id': 'adriatic', 'name': 'Adriatic Natural',
        'subtitle': 'Acque valorizzate, verde morbido e contesto neutro',
        'theme': 'muted_earth', 'water_scheme': 'adriatic',
        'colors': {
            'water': '#367F98', 'green': '#B5CFB1', 'built': '#E2DDD2',
            'accent': '#C98776', 'background': '#F6F5EE', 'roads': '#C7C4BD',
        },
    },
    {
        'id': 'nordic', 'name': 'Nordic Quiet',
        'subtitle': 'Blu ardesia e verde chiaro, estetica minimale',
        'theme': 'quiet_context', 'water_scheme': 'atlas',
        'colors': {
            'water': '#679FB7', 'green': '#C9DDD0', 'built': '#D1E0EA',
            'accent': '#6384A4', 'background': '#F2F9FC', 'roads': '#8297A5',
        },
    },
    {
        'id': 'earth', 'name': 'Earth Editorial',
        'subtitle': 'Toni caldi naturali, acqua verde petrolio',
        'theme': 'muted_earth', 'water_scheme': 'estuary',
        'colors': {
            'water': '#397879', 'green': '#A8B47A', 'built': '#DCC5A9',
            'accent': '#AE7550', 'background': '#F8EBDD', 'roads': '#927D69',
        },
    },
)

# Additional roles not covered by the original semantic engine.
_TRANSPORT = re.compile(r'\b(?:road|roads|street|streets|highway|motorway|'
                        r'strade|strada|vie|viabilita|autostrada|transport|'
                        r'ferrovia|ferrovie|rail|railway|railroads)\b')
# railways keep the transport role but get their own, quieter symbol
_RAIL = re.compile(r'\b(?:ferrovi\w*|binari\w*|rail\w*|railroads?|bahn\w*|u bahn|s bahn|tram\w*|'
                   r'metro\w*|subway|treni?|train\w*|chemin de fer|ferrocarril\w*)\b')


def is_rail(name):
    """True for a railway, tram or metro layer name."""
    return bool(_RAIL.search(normalize(str(name or '')).replace('_', ' ').replace('-', ' ')))


def makeover_presets(seed=None, locked_role='water', collection='original', page=0, sector=None):
    """Return 3 complete, independently copyable visual style proposals.

    Without a seed, colors match curated cartographic presets. With a seed,
    matching uses Oklch candidate palettes and retains the locked HEX exactly.
    """
    if page < 0:
        raise ValueError('Pagina del catalogo non valida.')
    if collection not in list_palette_collections():
        raise ValueError(f'Collezione non riconosciuta: {collection}')
    if collection == 'original':
        result = deepcopy(list(PRESETS))
        if seed is None or str(seed).strip() == '':
            return result
        seed = clean_hex(seed)
        choices = {match['id']: match for match in match_palettes(seed, locked_role)}
        keys = ('coastal', 'nordic', 'earth')
        for preset, key in zip(result, keys):
            card = choices[key]
            preset['colors'].update(card['colors'])
            # Preserve the matcher's dedicated road colour. Reusing the
            # building fill hid important differences between map styles.
            preset['warnings'] = list(card['warnings'])
            preset['locked_role'] = locked_role
            preset['locked_hex'] = seed
        # the same colour as Main of a golden-angle harmony: a whole family instead of a match
        from .harmony_builder import proposal
        tuned = proposal(seed)
        tuned['warnings'] = ['Il colore HEX è il Principale dell’armonia, non il colore di un ruolo.']
        result.insert(1, tuned)
        return result
    entries = list_design_palettes(collection, sector=sector)
    entries = entries[page*3:(page+1)*3]
    if seed is not None and str(seed).strip() and locked_role not in ('water', 'green', 'built'):
        raise ValueError('Il colore bloccato deve appartenere ad acqua, verde o edifici.')
    return [design_entry_preset(entry, seed, locked_role) for entry in entries]


def design_entry_preset(entry, seed=None, locked_role='water'):
    """One vocabulary palette as a makeover proposal; a seed HEX is kept exact."""
    roles = dict(entry['map_roles'])
    warnings = ['Palette editoriale, non adatta a rappresentare automaticamente scale scientifiche.']
    if seed is not None and str(seed).strip():
        locked = clean_hex(seed)
        # Preserve the curated palette, slightly harmonizing its other colors
        # towards the locked anchor in perceptual Oklch. The selected hex is exact.
        _, chroma, hue = to_oklch(locked)
        for role in ('water','green','built','accent'):
            if role != locked_role and role in roles:
                l,c,h = to_oklch(roles[role])
                # No huge hue jumps: blend by circular shortest-path distance.
                shift = ((hue - h + 180.0) % 360.0) - 180.0
                roles[role] = _make_oklch(l,c,(h+max(-24,min(24,shift*.11)))%360)
        roles[locked_role] = locked
        warnings.append('HEX bloccato dall’utente: verificare la semantica del layer.')
    outlines = {}
    if entry.get('outlines'):
        from .high_contrast import high_contrast_roles
        roles, outlines = high_contrast_roles(roles)
    return {'id':entry['id'],'name':entry['name'],'outlines':outlines,
          'subtitle':entry['use'],'theme':'muted_earth',
          'water_scheme':entry['water_scheme'],'colors':roles,
          'vocabulary_id':entry['id'],'swatches':[s['hex'] for s in entry['swatches']],
          'warnings':warnings,'design_only':True}


def _read_role(name, layer, geom):
    from .value_roles import infer_role
    return infer_role(name, layer.get('values') or (), geom)[0]


def makeover_layer_plan(layer):
    """Review a layer descriptor without mutating it or requiring QGIS.

    Layer keys: id, name, geometry, kind, renderer, fields, visible, valid.
    A recognized single-symbol VECTOR layer can be restyled. Every other layer
    is kept as context and left intact, including data-driven renderers.
    """
    name = str(layer.get('name') or '')
    lid = str(layer.get('id') or '')
    base = {'id': lid, 'name': name, 'eligible': False, 'mode': None,
            'role': None, 'reason': ''}
    if not layer.get('visible', True):
        base['reason'] = 'Layer nascosto'; return base
    if not layer.get('valid', True):
        base['reason'] = 'Layer non valido'; return base
    if layer.get('kind') == 'raster':
        r = layer.get('renderer')
        if r in ('raster_pseudocolor', 'raster_paletted', 'raster_gray'):
            base.update(eligible=True, mode=r, role='raster',
                        reason='Rampa o tabella valori mantenuta; cambia solo la resa cromatica')
        else:
            base['reason'] = 'Raster RGB, WMS o formato non ricolorabile senza modificare il significato'
        return base
    if layer.get('kind') != 'vector':
        base['reason'] = 'Servizio esterno o tipo layer non ricolorabile';return base
    if layer.get('renderer') in ('categorized','graduated','rule_based'):
        base.update(eligible=True, mode='thematic_colors', role='classified',
                    reason='Ricolorazione sicura: classi, etichette e filtri conservati')
        return base
    if layer.get('renderer') != 'single':
        base['reason'] = 'Renderer con proprietà dipendenti dai dati o non supportato'; return base
    geom = layer.get('geometry')
    if geom not in ('point', 'line', 'polygon'):
        base['reason'] = 'Geometria non supportata'; return base
    if not layer.get('crs_valid', True):
        base['reason'] = 'CRS non valido: non applico stili automatici'; return base
    fields = layer.get('fields') or ()
    from .assistant.role_words import subject_name
    name = subject_name(name, geom)      # "BRT Green" is a line called green, not a park
    suggestion = suggest_style(name, fields)
    role = suggestion.get('role')
    # A single-symbol land-use layer is still safe to restyle as one symbol;
    # never manufacture categories or a classification from its attributes.
    if role == 'water':
        mode = 'water_gradient' if geom in ('line','polygon') else 'water_flat'
        role = 'water'
    elif role in {'open_space','parks','sports_grounds'}:
        mode = 'greenspace';role = 'green'
    elif role in {'base_buildings','residential','residential_low','residential_mid',
                  'residential_light','industrial','commercial','commercial_public',
                  'office_commercial','civic_institutions','civic_education',
                  'high_density_mixed'}:
        mode = 'buildings';role = 'built'
    elif role == 'site':
        mode = 'site';role = 'accent'
    elif geom == 'line' and _TRANSPORT.search(normalize(name)):
        mode = 'transport';role = 'roads'
    elif _read_role(name, layer, geom) in ('green', 'water'):
        # the name said nothing, the attribute table did ("landuse = grass", a "nome" column of parks...)
        role = _read_role(name, layer, geom)
        mode = 'greenspace' if role == 'green' else ('water_gradient' if geom in ('line', 'polygon') else 'water_flat')
        base['reason'] = 'Ruolo letto dai valori della tabella attributi'
    else:
        # A complete makeover must include ordinary vector layers even if
        # filenames are arbitrary. A neutral, geometry-derived role is used;
        # the user can override it in the project layer inspector.
        mode = 'generic'
        role = ('roads' if geom == 'line' else
                'accent' if geom == 'point' else 'built')
        base['reason'] = 'Ruolo suggerito dalla geometria; verifica o personalizza'
    base.update(eligible=True, mode=mode, role=role,
                reason=base['reason'] or 'Stile semplice riconosciuto')
    return base


def plan_map_makeover(layers):
    """Plan an entire visible map. Deterministic output, no side effects."""
    reviewed = [makeover_layer_plan(layer) for layer in layers]
    return {
        'total_visible': sum(bool(lyr.get('visible', True)) for lyr in layers),
        'eligible': [x for x in reviewed if x['eligible']],
        'skipped': [x for x in reviewed if not x['eligible']],
        'total_stylable': sum(x['eligible'] for x in reviewed),
    }
