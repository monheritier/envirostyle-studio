"""Pure-Python, dependency-free EnviroStyle semantic rules and palettes.

No QGIS dependency: works in web apps, batch pipelines and notebooks.
No unknown category is assigned an invented land-use type.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import json
import re
import unicodedata


@lru_cache(maxsize=1)
def catalog():
    with Path(__file__).with_name('themes.json').open('r', encoding='utf-8') as f:
        return json.load(f)


def list_themes():
    return {key: data['label'] for key, data in catalog()['themes'].items()}


def get_theme(theme='quiet_context'):
    if theme not in catalog()['themes']:
        raise ValueError(f'Unknown theme: {theme}. Available: {list(list_themes())}')
    # independent deep copy: application code cannot mutate the internal catalog
    return json.loads(json.dumps(catalog()['themes'][theme]))


def get_reference_palette(name):
    palettes = catalog()['reference_palettes']
    if name not in palettes:
        raise ValueError(f'Unknown palette {name!r}; choose from {list(palettes)}')
    return tuple(palettes[name])


def list_water_palettes():
    """List available water palettes, including a recommended default."""
    return {key: data['label'] for key, data in catalog()['water_palettes'].items()}


def get_water_palette(name='adriatic'):
    """Return an independent copy of a named water gradient palette."""
    palettes = catalog()['water_palettes']
    if name not in palettes:
        raise ValueError(f'Unknown water palette: {name}. Available: {list(palettes)}')
    return dict(palettes[name])


def normalize(value):
    """Normalize bilingual category names, preserving numeric categories as text."""
    if value is None:
        return ''
    text = unicodedata.normalize('NFKD', str(value)).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'[^a-z0-9]+', ' ', text.lower()).strip()


# Exact aliases and phrases. Distinguish 'low rise' from generic 'residential'.
ALIASES = {
    'residential_low': ('residential low rise', 'low rise residential', 'low rise', 'residenziale basso', 'bassa densita', 'abitazioni basse'),
    'residential_mid': ('residential mid rise', 'mid rise residential', 'mid rise', 'media densita', 'residenziale medio'),
    'high_density_mixed': ('high density mixed use', 'high density', 'mixed use', 'alta densita', 'uso misto', 'mix use'),
    'residential_light': ('residential light', 'light residential', 'residenziale chiaro'),
    'residential': ('residential', 'residenziale', 'abitativo', 'abitazioni', 'housing', 'residenza'),
    'office_commercial': ('office commercial', 'office and commercial', 'office', 'offices', 'uffici', 'uffici commerciali'),
    'commercial_public': ('commercial public', 'commercial and public', 'commerciale pubblico', 'servizi pubblici'),
    'commercial': ('commercial', 'commerciale', 'negozi', 'retail', 'commercio'),
    'civic_education': ('civic education', 'civic and education', 'schools', 'school', 'scuola', 'scuole', 'istruzione', 'education'),
    'civic_institutions': ('civic institutions', 'civic', 'institutional', 'public service', 'istituzioni', 'istituzionale'),
    'sports_grounds': ('sports grounds', 'sports', 'sport', 'impianti sportivi', 'campi sportivi'),
    'parks': ('parks', 'park', 'parchi', 'parco', 'giardini', 'giardino'),
    'open_space': ('open space', 'open green space', 'green spaces', 'greenspace', 'verde', 'aree verdi', 'green', 'forest', 'vegetation', 'vegetazione'),
    'rail_infrastructure': ('rail infrastructure', 'railway', 'rail', 'ferrovia', 'ferroviario', 'binari', 'infrastruttura'),
    'industrial': ('industrial', 'industry', 'industriale', 'industria', 'fabbriche', 'factory'),
    'water': ('water', 'water bodies', 'water body', 'watercourse', 'stream', 'river', 'rivers', 'canal', 'lake', 'pond', 'hydrography', 'acqua', 'acque', 'fiume', 'fiumi', 'torrente', 'torrenti', 'canale', 'laghi', 'lago', 'corpi idrici', 'corsi acqua', 'corsi d acqua', 'reticolo idrografico'),
    'base_buildings': ('base buildings', 'buildings', 'building', 'edifici', 'edificio', 'fabbricati', 'fabbricato', 'footprints'),
    'site': ('site', 'project area', 'intervention area', 'study area', 'sito', 'area studio', 'area di intervento')
}

_ALIAS_TO_ROLE = {normalize(alias): role for role, aliases in ALIASES.items() for alias in aliases}
# Longer aliases first for fuzzy layer-name matches.
_SORTED_ALIASES = sorted(_ALIAS_TO_ROLE.items(), key=lambda pair: -len(pair[0]))

# Selected theme role -> palette role. Roles lacking a close semantic equivalent
# do NOT get a false category; they use neutral to signal 'not mapped'.
ROLE_TRANSLATIONS = {
    'warm_density': {
        'residential': 'residential_low', 'residential_light': 'residential_low',
        'residential_low': 'residential_low', 'residential_mid': 'residential_mid',
        'high_density_mixed': 'high_density_mixed',
        'office_commercial': 'commercial', 'commercial_public': 'commercial', 'commercial': 'commercial',
        'civic_education': 'civic_institutions', 'civic_institutions': 'civic_institutions',
        'open_space': 'open_space', 'parks': 'open_space', 'sports_grounds': 'open_space',
        'rail_infrastructure': 'industrial', 'industrial': 'industrial',
        'water': 'water', 'base_buildings': 'base_buildings', 'site': 'site',
    },
    'quiet_context': {
        'residential': 'residential', 'residential_light': 'residential',
        'residential_low': 'residential', 'residential_mid': 'residential',
        'high_density_mixed': 'residential',
        'commercial': 'office_commercial', 'commercial_public': 'office_commercial',
        'office_commercial': 'office_commercial',
        'civic_education': 'civic_education', 'civic_institutions': 'civic_education',
        'open_space': 'open_space', 'parks': 'open_space', 'sports_grounds': 'open_space',
        'industrial': 'base_buildings', 'rail_infrastructure': 'base_buildings',
        'water': 'water', 'base_buildings': 'base_buildings', 'site': 'site',
    },
    'muted_earth': {
        'residential': 'residential', 'residential_light': 'residential_light',
        'residential_low': 'residential_light', 'residential_mid': 'residential',
        'high_density_mixed': 'residential',
        'commercial': 'commercial_public', 'commercial_public': 'commercial_public',
        'office_commercial': 'commercial_public', 'civic_education': 'commercial_public',
        'civic_institutions': 'commercial_public',
        'open_space': 'parks', 'parks': 'parks', 'sports_grounds': 'sports_grounds',
        'rail_infrastructure': 'rail_infrastructure', 'industrial': 'industrial',
        'water': 'water', 'base_buildings': 'base_buildings', 'site': 'site',
    },
}

CATEGORY_FIELD_NAMES = {
    'landuse', 'land use', 'land cover', 'landcover', 'land use type',
    'uso suolo', 'usosuolo', 'uso del suolo', 'destinazione uso',
    'classe uso', 'categoria', 'category', 'type', 'tipo', 'classe', 'class',
    'tipologia', 'landuse type', 'zoning'
}


def detect_role(value, *, partial=False):
    """Return canonical semantic role or None, never a speculative label."""
    token = normalize(value)
    if not token:
        return None
    if token in _ALIAS_TO_ROLE:
        return _ALIAS_TO_ROLE[token]
    canonical = {normalize(k): k for k in ALIASES}
    if token in canonical:
        return canonical[token]
    if partial:
        # Whole-word matches; e.g., 'industrial_areas' or 'Fiume Ofanto'.
        bounded = f' {token} '
        for alias, role in _SORTED_ALIASES:
            if f' {alias} ' in bounded:
                return role
    return None


def resolve_style(value, theme='quiet_context', *, partial=False):
    theme_data = get_theme(theme)
    original_role = detect_role(value, partial=partial)
    if not original_role:
        return {'input': value, 'role': None, 'palette_role': None,
                'hex': theme_data['neutral'], 'recognized': False, 'family': 'neutral'}
    palette_role = ROLE_TRANSLATIONS[theme].get(original_role)
    colors = theme_data['colors']
    if not palette_role or palette_role not in colors:
        return {'input': value, 'role': original_role, 'palette_role': None,
                'hex': theme_data['neutral'], 'recognized': False, 'family': 'neutral'}
    return {'input': value, 'role': original_role, 'palette_role': palette_role,
            'hex': colors[palette_role], 'recognized': True,
            'family': theme_data['groups'].get(palette_role, 'neutral')}


def suggest_style(layer_name, field_names=()):
    """Recommend a style *plan* without inspecting values or reading GIS files."""
    role = detect_role(layer_name, partial=True)
    # A thematic layer name is a strong signal of categories.
    normalized_name = normalize(layer_name)
    thematic_hint = any(s in normalized_name for s in ('land use', 'landuse', 'uso suolo', 'zoning', 'land cover', 'landcover'))
    fields = list(field_names or ())
    category_field = next((name for name in fields if normalize(name) in CATEGORY_FIELD_NAMES), None)
    if thematic_hint and category_field:
        return {'mode': 'categorized', 'role': None, 'field': category_field,
                'confidence': 'medium', 'reason': 'Land-use dataset and category field identified.'}
    if role == 'water':
        return {'mode': 'water_gradient', 'role': role, 'field': None,
                'confidence': 'medium', 'reason': 'Water-related layer name; styling only, not water depth.'}
    if role:
        return {'mode': 'single', 'role': role, 'field': None,
                'confidence': 'medium', 'reason': 'Semantic hint found in layer name.'}
    if category_field:
        return {'mode': 'categorized', 'role': None, 'field': category_field,
                'confidence': 'low', 'reason': 'Category field identified; verify category meanings.'}
    return {'mode': 'unknown', 'role': None, 'field': None, 'confidence': 'none',
            'reason': 'No reliable semantic context: select a style manually.'}


def plan_categories(values, theme='quiet_context'):
    """Plan categorical QGIS styles without guessing what unknown field values mean."""
    entries = [resolve_style(v, theme) for v in values]
    families = {e['family'] for e in entries if e['recognized'] and e['family'] != 'neutral'}
    warnings = []
    unknown = [e['input'] for e in entries if not e['recognized']]
    if unknown:
        warnings.append(f'{len(unknown)} unmapped categories will use neutral grey; review the legend.')
    if len(families) > catalog()['design_rules']['max_visual_hue_families']:
        warnings.append('More than seven visually distinct hue families: consider merging related classes.')
    return {'theme': theme, 'entries': entries, 'unknown': unknown,
            'hue_families': len(families), 'warnings': warnings}
