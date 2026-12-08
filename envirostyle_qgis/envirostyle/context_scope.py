"""Conservative cartographic scope: prompts affect only matching GIS roles.

This module deliberately has NO QGIS or Qt dependencies. It does not infer a
scientific classification, and it does not change a layer's data or geometry.
"""

from .core import detect_role, normalize, suggest_style

WATER = 'water'
GREEN = 'green'
BUILT = 'built'
ROADS = 'roads'
SITE = 'site'

# Normalise source classifications to a small set of palette roles.
_ROLE_GROUPS = {
    'water': WATER,
    'open_space': GREEN, 'parks': GREEN, 'sports_grounds': GREEN,
    'green': GREEN,
    'base_buildings': BUILT, 'residential': BUILT, 'residential_light': BUILT,
    'residential_low': BUILT, 'residential_mid': BUILT,
    'high_density_mixed': BUILT, 'commercial': BUILT,
    'office_commercial': BUILT, 'commercial_public': BUILT,
    'civic_education': BUILT, 'civic_institutions': BUILT,
    'industrial': BUILT, 'built': BUILT,
    'rail_infrastructure': ROADS, 'roads': ROADS,
    'site': SITE,
}

_TRANSPORT = ('viabilita', 'strada', 'strade', 'street', 'road', 'roads', 'autostrada',
              'ferrovia', 'railway', 'tram', 'transit', 'transport')


def semantic_role(value):
    """Return water/green/built/roads/site or None for an unambiguous hint."""
    norm = normalize(value or '')
    if not norm:
        return None
    if any(f' {item} ' in f' {norm} ' for item in _TRANSPORT):
        return ROADS
    return _ROLE_GROUPS.get(detect_role(norm, partial=True))


def roles_from_prompt(text):
    """An empty/unrecognized prompt means the whole map (None).

    If a prompt explicitly names water or buildings, do NOT silently recolor
    unrelated layers. Multiple recognized roles are allowed, e.g. 'fiumi e parchi'.
    """
    norm = normalize(text or '')
    if not norm:
        return None
    if any(phrase in norm for phrase in ('tutta la mappa','intero progetto','whole map',
                                       'all layers','tutti i layer','complete map')):
        return None
    roles = set()
    tokens = norm.split()
    for i in range(len(tokens)):
        # A long phrase can contain two roles ('fiumi e parchi'). Prefer
        # token-level matches, then recognised compounds ('aree verdi').
        for span in (1,2,3,4):
            value = ' '.join(tokens[i:i+span])
            role = semantic_role(value)
            if role:
                roles.add(role)
                break
    return frozenset(roles) if roles else None


def layer_matches_scope(descriptor, scopes, override_role=None):
    """Fail closed when an explicit prompt doesn't match a recognized role.

    The optional user-provided override may explicitly scope a generic layer.
    Categories and raster intervals still require the QGIS adapter safeguards.
    """
    if scopes is None:
        return True
    if override_role and override_role != 'auto':
        return override_role in scopes
    name = str(descriptor.get('name') or '')
    role = semantic_role(name)
    if role is None and descriptor.get('kind') == 'vector':
        guess = suggest_style(name, descriptor.get('fields') or ())
        role = _ROLE_GROUPS.get(guess.get('role'))
    return role in scopes


def allowed_auto_styles(role, geometry=None):
    """Styles offered by Auto Style; irrelevant workflows are not shown."""
    role = _ROLE_GROUPS.get(role, role)
    if role == WATER:
        return ('auto', 'water_flat') if geometry == 'point' else ('auto','water_gradient','water_flat')
    if role == GREEN:
        return ('auto','greenspace')
    if role == BUILT:
        return ('auto','buildings')
    if role == ROADS:
        return ('auto','transport') if geometry == 'line' else ('auto',)
    if role == SITE:
        return ('auto','site')
    if geometry == 'line':
        return ('auto','water_flat','transport')
    if geometry == 'point':
        return ('auto','site')
    if geometry == 'polygon':
        return ('auto','buildings','greenspace','categorized')
    return ('auto',)


def focus_label(scopes):
    if not scopes:
        return 'Intero progetto'
    translations = {WATER:'Acque', BUILT:'Edifici', GREEN:'Aree verdi',
                    ROADS:'Viabilita', SITE:'Area studio'}
    return ' + '.join(translations[x] for x in sorted(scopes))
