"""Smart Automation (1.1): understand a map and plan its makeover, QGIS-free.

Pipeline: scan -> understand -> plan -> preview -> apply -> verify -> export.
This module covers *understand* and *plan*: deterministic, offline, no side
effects. It reuses the existing engines (makeover_layer_plan, map goals,
data nature) and never invents classes, thresholds or colours for values.

Every layer gets one status:
  proposed      a style is proposed and preselected
  needs_review  a style is possible but rests on a guess (preselected only
                when the guess is visual; when colours may encode values the
                layer is optional: included only by the user's own tick)
  protected     colours encode values or a standard: left exactly as they are
  skipped       hidden, invalid, unsupported or not recolourable
"""
from __future__ import annotations

from collections import Counter

from .makeover import makeover_layer_plan
from .map_goals import goal_presets, suggest_goal

PROPOSED, NEEDS_REVIEW, PROTECTED, SKIPPED = 'proposed', 'needs_review', 'protected', 'skipped'
STATUSES = (PROPOSED, NEEDS_REVIEW, PROTECTED, SKIPPED)

# Italian source texts, translated by the plugin's tr()
STATUS_LABELS = {
    PROPOSED: 'Proposto', NEEDS_REVIEW: 'Da rivedere',
    PROTECTED: 'Protetto', SKIPPED: 'Escluso',
}
ROLE_LABELS = {
    'water': 'acqua', 'green': 'verde', 'built': 'edificato', 'roads': 'strade',
    'accent': 'accento', 'classified': 'categorie', 'raster': 'raster',
}
REASONS = {
    'hidden': 'Layer nascosto: non viene toccato.',
    'invalid': 'Layer non valido: non viene toccato.',
    'crs': 'CRS non valido: nessuno stile automatico.',
    'unsupported': 'Tipo di layer o renderer non ricolorabile senza cambiarne il significato.',
    'quantitative': 'I colori rappresentano valori (classi, soglie, rampe): protetto.',
    'uncertain': 'Non è chiaro se i colori rappresentano valori: escluso finché non lo includi tu.',
    'data_defined': 'Simbologia guidata dai dati: protetta.',
    'role_guess': 'Ruolo dedotto dalla geometria ({role}): verifica il risultato.',
    'recognised': 'Riconosciuto come {role}: nuovo stile proposto.',
    'qualitative': 'Categorie qualitative: cambiano solo i colori, classi ed etichette restano.',
    'raster_ramp': 'Rampa raster: cambia la resa cromatica, valori e intervalli restano.',
    'assistant_role': 'L’assistente lo riconosce come {role} ({p}).',
    'assistant_exclude': 'Di solito escludi layer come questo: lasciato fuori, spuntalo per includerlo.',
}


def _reason(key, **params):
    return (REASONS[key], params)


def classify_layer(descriptor, nature=None):
    """Status of one layer from describe_layer() output and its data nature.

    ``nature`` is data_nature.classify()['nature'] ('qualitative',
    'quantitative', 'uncertain') for classified and raster layers; None when
    it was not read, which counts as uncertain for those layers.
    """
    plan = makeover_layer_plan(descriptor)
    entry = {'id': plan['id'], 'name': plan['name'], 'role': plan['role'],
             'mode': plan['mode'], 'status': SKIPPED, 'include': False, 'optional': False,
             'geometry': descriptor.get('geometry')}
    if not descriptor.get('visible', True):
        return {**entry, 'reason': _reason('hidden')}
    if not descriptor.get('valid', True):
        return {**entry, 'reason': _reason('invalid')}
    if not plan['eligible']:
        renderer = descriptor.get('renderer')
        if renderer == 'protected':
            return {**entry, 'status': PROTECTED, 'reason': _reason('data_defined')}
        if not descriptor.get('crs_valid', True):
            return {**entry, 'reason': _reason('crs')}
        return {**entry, 'reason': _reason('unsupported')}
    mode = plan['mode']
    if mode == 'thematic_colors' or mode.startswith('raster_'):
        value = nature or 'uncertain'
        if value == 'quantitative' or mode in ('raster_pseudocolor', 'raster_gray') and value != 'qualitative':
            return {**entry, 'status': PROTECTED, 'reason': _reason('quantitative')}
        if value != 'qualitative':
            return {**entry, 'status': NEEDS_REVIEW, 'optional': True, 'reason': _reason('uncertain')}
        key = 'qualitative' if mode == 'thematic_colors' else 'raster_ramp'
        return {**entry, 'status': PROPOSED, 'include': True, 'reason': _reason(key)}
    if mode == 'generic':
        # a visual guess only: preselected, flagged, undoable
        return {**entry, 'status': NEEDS_REVIEW, 'include': True,
                'reason': _reason('role_guess', role=ROLE_LABELS.get(plan['role'], plan['role']))}
    return {**entry, 'status': PROPOSED, 'include': True,
            'reason': _reason('recognised', role=ROLE_LABELS.get(plan['role'], plan['role']))}


def counts(layers):
    found = Counter(row['status'] for row in layers)
    return {status: found.get(status, 0) for status in STATUSES}


def _assist_roles(layers, descriptors, assistant):
    """The Assistant decides a role only where the rules guessed from geometry."""
    from .assistant.assistant import EXCLUDE_CONFIDENCE
    fits = {'roads': ('line',), 'water': ('line', 'polygon'), 'green': ('polygon',),
            'built': ('polygon',), 'accent': ('point', 'line', 'polygon')}
    by_id = {d.get('id'): d for d in descriptors}
    for row in layers:
        desc = by_id.get(row['id'])
        if desc is None:
            continue
        if row['mode'] == 'generic' and row['status'] == NEEDS_REVIEW:
            role, p, _cls = assistant.predict_role(desc)
            if role and p >= assistant.threshold('role') and row['geometry'] in fits.get(role, ()):
                row.update(role=role, override_role=role, status=PROPOSED,
                           reason=_reason('assistant_role', role=ROLE_LABELS.get(role, role), p=f'{p:.0%}'))
        if row['include'] and assistant.predict_exclude(desc, row['role']) >= EXCLUDE_CONFIDENCE:
            row['assistant_exclude'] = True
            row['reason'] = _reason('assistant_exclude')


def rank_presets(presets, goal_id, assistant=None, ignore=()):
    """Best first: aesthetic score, plus the user's learned taste when the Assistant is on."""
    from .assistant.aesthetic import aesthetic_score
    from .map_goals import goal
    strong = goal(goal_id)['strong']
    def score(preset):
        value = aesthetic_score(preset['colors'], strong)
        if assistant is not None:
            value = .6 * value + .4 * assistant.palette_preference(preset, goal_id) + .25 * assistant.memory_score(preset, goal_id, ignore)
        return value
    return sorted(presets, key=score, reverse=True)


def line_roles(plan):
    """Roles drawn as lines or symbols in this map: those need 3:1 on the background."""
    roles = set()
    for row in plan['layers']:
        if row['include'] and row['geometry'] in ('line', 'point') and row['role'] in ('roads', 'water', 'accent'):
            roles.add(row['role'])
    return tuple(sorted(roles)) or ('roads',)


def build_plan(descriptors, natures=None, sectors=(), goal_id=None, ai_notes=None,
               assistant=None, extra_presets=(), ignore_memory=()):
    """The whole proposal: goal, palette and one status per layer.

    descriptors: describe_layer() dicts; natures: {layer_id: nature};
    sectors: analyze_context sectors, one per layer (for the goal).
    goal_id forces a goal (the user changed it); otherwise it is suggested.
    """
    natures = natures or {}
    layers = [classify_layer(d, natures.get(d.get('id'))) for d in descriptors]
    for row in layers:
        if ai_notes and row['id'] in ai_notes:
            row['ai'] = ai_notes[row['id']]
    goal_source = 'user' if goal_id else 'rules'
    chosen = goal_id
    if assistant is not None:
        _assist_roles(layers, descriptors, assistant)
        if chosen is None:
            roles = [row['role'] for row in layers]
            guess, p = assistant.predict_goal(descriptors, roles)
            if p >= assistant.threshold('goal'):
                chosen, goal_source = guess, 'assistant'
    chosen = chosen or suggest_goal(list(sectors))
    presets, _total = goal_presets(chosen)
    candidates = list(presets)
    if assistant is not None:
        candidates = rank_presets(candidates + list(extra_presets), chosen, assistant, ignore_memory)
    return {
        'goal': chosen, 'goal_suggested': goal_id is None, 'goal_source': goal_source,
        'preset': candidates[0], 'alternatives': [p for p in candidates[1:] if p in presets],
        'layers': layers, 'counts': counts(layers),
    }


def layer_options(plan, excluded=(), included=(), flat_roles=()):
    """build_map_preview layer_options: preselected layers minus the user's
    exclusions, plus the optional layers the user ticked.

    Protected layers (colours that encode values) can never be included.
    """
    excluded, included = set(excluded), set(included)
    options = {}
    for row in plan['layers']:
        opt = {'enabled': (bool(row['include']) and row['id'] not in excluded)
               or (row.get('optional', False) and row['id'] in included)}
        if row.get('override_role'):
            opt['role'] = row['override_role']
        elif row.get('role') in flat_roles:     # "do not categorise": a single role colour, no automatic classes
            opt['role'] = row['role']
        options[row['id']] = opt
    return options


def selected_ids(plan, excluded=(), included=()):
    return [lid for lid, opt in layer_options(plan, excluded, included).items() if opt['enabled']]


def confirmed_ids(plan, included=()):
    """Optional layers the user ticked: their colours are confirmed not to encode values."""
    included = set(included)
    return {row['id'] for row in plan['layers'] if row.get('optional') and row['id'] in included}


# ------------------------------------------------------------------ the Assistant's data-nature advice
AI_NOTES = {
    'qualitative': 'Assistente: probabilmente nessun valore nei colori. Spunta il layer se sei d’accordo.',
    'quantitative': 'Assistente: i colori potrebbero rappresentare valori, quindi non cambiano senza la tua conferma.',
    'uncertain': 'Assistente: non sa dirlo, quindi decidi tu.',
}


def merge_ai(rule_verdicts, ai_verdicts):
    """Combine the offline rules with optional local-AI answers.

    The AI may only add caution (data_nature.merge_with_llm): it can make a
    layer protected, never recolourable. A "probably qualitative" answer is
    shown as a hint; the user still has to tick the layer.
    Returns (natures, notes): {id: nature}, {id: (template, {})}.
    """
    from .data_nature import merge_with_llm
    natures, notes = {}, {}
    for lid, verdict in rule_verdicts.items():
        answer = (ai_verdicts or {}).get(lid)
        merged = merge_with_llm(verdict, answer) if answer else verdict
        natures[lid] = merged['nature']
        if answer and verdict['nature'] != 'quantitative':
            notes[lid] = (AI_NOTES.get(answer['nature'], AI_NOTES['uncertain']), {})
    return natures, notes


def describe_reason(reason, translate=lambda text: text):
    template, params = reason
    params = {k: translate(v) if isinstance(v, str) else v for k, v in params.items()}
    return translate(template).format(**params)


def summary_line(plan, translate=lambda text: text):
    c = plan['counts']
    total = sum(c.values())
    return translate('{n} layer analizzati: {p} modificabili, {r} da verificare, {k} protetti, {s} esclusi').format(
        n=total, p=c[PROPOSED], r=c[NEEDS_REVIEW], k=c[PROTECTED], s=c[SKIPPED])


def protected_note(plan, translate=lambda text: text):
    """Why layers are protected or left alone, one sentence per distinct reason ('' when none)."""
    seen = []
    for row in plan['layers']:
        if row['status'] in (PROTECTED, NEEDS_REVIEW) and row['reason'] is not None:
            text = describe_reason(row['reason'], translate)
            if text not in seen:
                seen.append(text)
    return ' '.join(seen[:3])
