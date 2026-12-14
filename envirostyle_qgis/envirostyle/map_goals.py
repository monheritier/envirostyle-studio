"""Smart Map Makeover: start from the map's goal, explain every proposal.

QGIS-independent and deterministic. A goal picks palettes from the matching
sectors and decides which basemap roles come forward and which step back.
Nothing here touches classes, thresholds, quantitative ramps or normative
colours: the plugin applies proposals only to basemap roles, and renderers
with a classification keep their values.

Texts are Italian source strings, returned as (template, params) so the UI
translates the template with tr() before formatting.
"""
from __future__ import annotations

from .makeover import design_entry_preset, makeover_presets
from .matching import clean_hex, to_oklch, _make_oklch
from .vocabulary import list_design_palettes

GOALS = (
    {'id': 'generic', 'label': 'Generico',
     'description': 'Tre stili di base equilibrati, per qualsiasi mappa.',
     'sectors': (), 'context': (),
     'strong': (), 'quiet': (), 'essential': ('water', 'roads')},
    {'id': 'urban_planning', 'label': 'Pianificazione urbana',
     'description': 'Edificato e strade leggibili, acque in secondo piano.',
     'sectors': ('urban_planning', 'land_use', 'architecture', 'civic_services'),
     'context': ('urban', 'population'),
     'strong': ('built', 'roads'), 'quiet': ('water',), 'essential': ('built', 'roads')},
    {'id': 'environment', 'label': 'Ambiente',
     'description': 'Verde e acque in primo piano, edificato e strade discreti.',
     'sectors': ('environment', 'water_resources', 'landscape', 'agriculture'),
     'context': ('water', 'nature', 'climate', 'hazard'),
     'strong': ('green', 'water'), 'quiet': ('built', 'roads'), 'essential': ('water', 'green')},
    {'id': 'healthcare', 'label': 'Sanità',
     'description': 'Base calma e un solo accento per i servizi e le strutture.',
     'sectors': ('civic_services', 'demographics'),
     'context': ('public_health', 'population'),
     'strong': ('accent',), 'quiet': ('water', 'green', 'built', 'roads'), 'essential': ('accent',)},
    {'id': 'mobility', 'label': 'Mobilità',
     'description': 'Reti stradali e fermate in evidenza, aree in secondo piano.',
     'sectors': ('infrastructure', 'urban_planning'),
     'context': ('transport',),
     'strong': ('roads', 'accent'), 'quiet': ('green', 'built'), 'essential': ('roads',)},
)
GOAL_IDS = tuple(g['id'] for g in GOALS)

ROLE_LABELS = {'water': 'acque', 'green': 'verde', 'built': 'edificato',
               'roads': 'strade', 'accent': 'accento', 'background': 'sfondo'}
SECTOR_LABELS = {
    'urban_planning': 'pianificazione urbana', 'land_use': 'uso del suolo',
    'architecture': 'architettura', 'civic_services': 'servizi pubblici',
    'environment': 'ambiente', 'water_resources': 'risorse idriche',
    'landscape': 'paesaggio', 'agriculture': 'agricoltura',
    'demographics': 'demografia', 'infrastructure': 'infrastrutture',
    'tourism': 'turismo', 'heritage': 'patrimonio', 'culture': 'cultura',
    'cartographic_art': 'arte cartografica',
}
# analyze_context sectors, as named in the "why" panel
CONTEXT_LABELS = {
    'water': 'acque', 'nature': 'natura', 'urban': 'città', 'transport': 'trasporti',
    'public_health': 'sanità', 'hazard': 'rischi', 'climate': 'clima',
    'population': 'popolazione', 'heritage': 'patrimonio',
}
PROTECTED_NOTE = 'Non cambia: classi, soglie, rampe quantitative e colori normativi.'

# a quiet role loses some chroma and moves towards the background
_QUIET_CHROMA = .72
_QUIET_LIGHTNESS = .25


def goal(goal_id):
    for item in GOALS:
        if item['id'] == goal_id:
            return item
    raise ValueError(f'Obiettivo della mappa non riconosciuto: {goal_id}')


def suggest_goal(context_sectors):
    """The goal that best matches the project's layers.

    ``context_sectors`` holds one analyze_context sector per layer, so a goal
    backed by more layers wins; a tie keeps the order of GOALS.
    """
    from collections import Counter
    found = Counter(context_sectors or ())
    best, best_score = 'generic', 0
    for item in GOALS[1:]:
        score = sum(found[s] for s in item['context'])
        if score > best_score:
            best, best_score = item['id'], score
    return best


def ranked_palettes(goal_id):
    """Vocabulary palettes for a goal, best sector match first (stable order).

    High-contrast variants follow all base palettes, so one page never shows
    a palette next to its own variant.
    """
    spec = goal(goal_id)
    weights = {sector: len(spec['sectors']) - i for i, sector in enumerate(spec['sectors'])}
    scored = []
    for order, entry in enumerate(list_design_palettes()):
        sectors = entry.get('sectors', [])
        score = sum(weights.get(s, 0) for s in sectors)
        if score:
            scored.append((bool(entry.get('variant_of')), -score, order, entry))
    scored.sort(key=lambda row: row[:3])
    return [row[-1] for row in scored]


def _quiet(color, background):
    l, c, h = to_oklch(color)
    bl = to_oklch(background)[0]
    return _make_oklch(l + (bl - l) * _QUIET_LIGHTNESS, c * _QUIET_CHROMA, h)


def _confusions(colors):
    """Role pairs that read alike, in normal or simulated colour vision (as audit_palette)."""
    from itertools import combinations
    from .accessibility import _simulated_rgb
    from .matching import distance
    pairs = [(r, c) for r, c in colors.items() if r not in ('background', 'roads')]
    found = set()
    for (r1, c1), (r2, c2) in combinations(pairs, 2):
        if distance(c1, c2) < .045 or any(
                distance(_simulated_rgb(c1, d), _simulated_rgb(c2, d)) < .036
                for d in ('protan', 'deutan', 'tritan')):
            found.add(frozenset((r1, r2)))
    return found


def apply_emphasis(colors, goal_id, *, locked=(), minimum=3.0):
    """Bring the goal's roles forward and calm the others; locked roles never change.

    Strong roles reach at least ``minimum`` contrast with the background by
    changing lightness only. A role is calmed only if that creates no new
    look-alike pair. Returns (colors, changes).
    """
    from .accessibility import enhance_essential_contrast
    spec = goal(goal_id)
    result = {k: clean_hex(v) for k, v in colors.items()}
    bg = result.get('background') or '#FFFFFF'
    locked = set(locked or ())
    changes = []
    for role in spec['quiet']:
        if role in result and role not in locked:
            calmer = _quiet(result[role], bg)
            # calming a role must never make two roles harder to tell apart
            if _confusions({**result, role: calmer}) - _confusions(result):
                continue
            if calmer != result[role]:
                changes.append({'role': role, 'kind': 'quiet', 'before': result[role], 'after': calmer})
                result[role] = calmer
    strong = [r for r in spec['strong'] if r in result]
    fixed = enhance_essential_contrast(result, background=bg, essential_roles=strong,
                                       locked=locked, minimum=minimum)
    for change in fixed['changes']:
        changes.append({'role': change['role'], 'kind': 'strong',
                        'before': change['before'], 'after': change['after']})
    return fixed['colors'], changes


def goal_presets(goal_id='generic', seed=None, locked_role='water', page=0):
    """Three proposals for the goal; ``page`` walks through further palettes.

    Returns (presets, total) where total counts every proposal for the goal.
    """
    spec = goal(goal_id)
    if page < 0:
        raise ValueError('Pagina del catalogo non valida.')
    if goal_id == 'generic':
        presets = makeover_presets(seed, locked_role, 'original')
        for preset in presets:
            preset['goal'] = goal_id
        return presets, len(presets)
    entries = ranked_palettes(goal_id)
    total = len(entries)
    seeded = seed is not None and str(seed).strip() != ''
    locked = [locked_role] if seeded else []
    result = []
    for entry in entries[page * 3:(page + 1) * 3]:
        preset = design_entry_preset(entry, seed if seeded else None, locked_role)
        preset['colors'], preset['emphasis'] = apply_emphasis(preset['colors'], goal_id, locked=locked)
        if preset['emphasis']:
            preset.pop('swatches', None)   # the cards then show the colours really applied
        preset['goal'] = goal_id
        preset['matched_sectors'] = [s for s in spec['sectors'] if s in entry.get('sectors', [])]
        result.append(preset)
    return result, total


def _entry(preset):
    vid = preset.get('vocabulary_id')
    if not vid:
        return None
    return next((p for p in list_design_palettes() if p['id'] == vid), None)


def _provenance(preset):
    if preset.get('source') == 'photo' or str(preset.get('id', '')).startswith('photo'):
        return ('Colori estratti da una tua foto, sul computer: nessun caricamento online.', {})
    if preset.get('semantic'):
        return ('Proposta generata dalla tua descrizione, con controlli cromatici.', {})
    entry = _entry(preset)
    if entry is None:
        return ('Stile curato EnviroStyle, colori di base pensati per la cartografia.', {})
    collection = next((key for key, value in _collections().items() if entry['id'] in value), '')
    if collection == 'envirostyle_aqua_2027':
        return ('Palette originale EnviroStyle ispirata al colore dell’anno 2027; '
                'HEX indicativi, non ufficiali.', {})
    if entry.get('rights_confirmed') and str(entry.get('provenance', '')).startswith('original'):
        return ('Palette originale EnviroStyle «{name}», generata con regole Oklch documentate.',
                {'name': entry['name']})
    return ('Palette «{name}» importata: provenienza indicata da chi l’ha fornita.', {'name': entry['name']})


def _collections():
    from .vocabulary import vocabulary
    return {key: set(value.get('ids', ())) for key, value in vocabulary()['collections'].items()}


def _join(items, labels, translate=lambda text: text):
    return ', '.join(translate(labels.get(x, x.replace('_', ' '))) for x in items)


def explain_proposal(preset, goal_id='generic', context_sectors=(), translate=None):
    """Why this proposal: a short list of (template, params) lines plus a status.

    ``translate`` (the UI's tr) is applied to the goal, role and sector names
    placed in the params; format_lines() translates the templates.

    status is 'ok' when every essential role reaches 3:1 and no colour-vision
    confusion is likely between roles, otherwise 'review'.
    """
    from .accessibility import audit_palette
    t = translate or (lambda text: text)
    spec = goal(goal_id)
    lines = []
    if goal_id == 'generic':
        lines.append(('Nessun obiettivo scelto: stili di base equilibrati per qualsiasi mappa.', {}))
    else:
        matched = preset.get('matched_sectors') or []
        lines.append(('Obiettivo «{goal}»: palette scelta per {sectors}.',
                      {'goal': t(spec['label']),
                       'sectors': _join(matched or spec['sectors'][:2], SECTOR_LABELS, t)}))
        strong = [r for r in spec['strong'] if r in preset.get('colors', {})]
        quiet = [r for r in spec['quiet'] if r in preset.get('colors', {})]
        if strong and quiet:
            lines.append(('In primo piano: {strong}. Più discreti: {quiet}.',
                          {'strong': _join(strong, ROLE_LABELS, t), 'quiet': _join(quiet, ROLE_LABELS, t)}))
        elif strong:
            lines.append(('In primo piano: {strong}.', {'strong': _join(strong, ROLE_LABELS, t)}))
    hits = set(context_sectors or ()).intersection(spec['context'])
    if hits:
        lines.append(('I layer del progetto confermano l’obiettivo ({found}).',
                      {'found': _join(sorted(hits), CONTEXT_LABELS, t)}))
    lines.append(_provenance(preset))
    colors = {k: v for k, v in preset.get('colors', {}).items() if v}
    status = 'review'
    try:
        essential = [r for r in spec['essential'] if r in colors]
        report = audit_palette(colors, background=colors.get('background'),
                               essential_roles=essential, outlines=preset.get('outlines') or None)
        contrast = [c for c in report['checks'] if c['code'].startswith('essential_')]
        passed = sum(c['status'] == 'pass' for c in contrast)
        cvd = [c for c in report['checks'] if c['code'].startswith('cvd_')]
        lines.append(('Contrasto con lo sfondo: {passed} di {total} elementi essenziali ad almeno 3:1.',
                      {'passed': passed, 'total': len(contrast)}))
        if cvd:
            pairs = sorted({' / '.join(t(ROLE_LABELS.get(p, p)) for p in c['code'].split('_')[2:4]) for c in cvd})
            lines.append(('Visione dei colori: da verificare {pairs}.', {'pairs': ', '.join(pairs[:3])}))
        else:
            lines.append(('Visione dei colori: nessuna confusione probabile tra i ruoli.', {}))
        status = 'ok' if passed == len(contrast) and not cvd else 'review'
    except ValueError:
        lines.append(('Contrasto non calcolabile: colori incompleti.', {}))
    lines.append((PROTECTED_NOTE, {}))
    return {'goal': goal_id, 'status': status, 'lines': lines}


def format_lines(explanation, translate=lambda text: text):
    """Plain text lines, each template passed through ``translate`` first."""
    return [translate(template).format(**params) for template, params in explanation['lines']]
