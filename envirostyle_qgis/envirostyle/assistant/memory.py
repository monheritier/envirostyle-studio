"""Design Memory: what the Assistant learned about the user's taste, in plain words (pure Python).

The weights of the local model are opaque; this memory is not. It keeps a few
readable counts per map goal (palettes kept or undone, how saturated the water
was, how marked the roads, whether the accessible version was on, which layer
roles were left out) and turns them into statements such as

    "For environmental maps you prefer muted water and discreet roads."

Each statement can be switched off (it stops influencing the proposals) or
forgotten (its counts are deleted). The memory is advice for ranking palettes
and for the starting state of the window: it never overrides a safety rule.
"""
from __future__ import annotations

from ..matching import contrast_ratio, to_oklch

MIN_EVENTS = 3        # numeric preferences need at least this many applied proposals

TEXTS = {
    'favourite': 'Per le mappe «{goal}» scegli spesso «{palette}» ({n} volte).',
    'rejected': 'Per le mappe «{goal}» hai annullato «{palette}» {n} volte: la propongo meno.',
    'water_muted': 'Per le mappe «{goal}» preferisci acqua poco satura.',
    'water_vivid': 'Per le mappe «{goal}» preferisci acqua vivace.',
    'roads_marked': 'Per le mappe «{goal}» preferisci strade marcate.',
    'roads_quiet': 'Per le mappe «{goal}» preferisci strade discrete.',
    'accessible': 'Per le mappe «{goal}» attivi quasi sempre la versione accessibile: parte già attiva.',
    'excluded': 'Per le mappe «{goal}» di solito lasci fuori i layer «{role}».',
    'plate': 'Negli atlanti «{goal}» di solito togli la tavola «{plate}».',
}
PLATES = {'cover': 'Copertina', 'map': 'Mappa e legenda', 'theme': 'Tema', 'zoom': 'Zoom', 'layers': 'Gli strati della mappa',
          'compare': 'Layer affiancati', 'time': 'Cubo spazio-tempo', 'numbers': 'Numeri, fonti e metodo'}
# what the memory did to a proposal, said to the user while the proposal is on screen
INFLUENCE_TEXTS = {
    'favourite': 'Ho messo «{palette}» in cima perché per le mappe «{goal}» la scegli spesso ({n} volte).',
    'water_muted': 'Ho preferito un’acqua poco satura: nelle tue ultime mappe «{goal}» l’hai scelta così.',
    'water_vivid': 'Ho preferito un’acqua vivace: nelle tue ultime mappe «{goal}» l’hai scelta così.',
    'roads_marked': 'Ho preferito strade più marcate: nelle tue ultime mappe «{goal}» le hai scelte così.',
    'roads_quiet': 'Ho preferito strade più discrete: nelle tue ultime mappe «{goal}» le hai scelte così.',
    'accessible': 'Ho acceso la versione accessibile: per le mappe «{goal}» la usi quasi sempre.',
}


def empty():
    return {'goals': {}, 'off': []}


def clean(memory):
    """A memory read from disk: unknown or damaged parts are dropped."""
    if not isinstance(memory, dict):
        return empty()
    goals = memory.get('goals') if isinstance(memory.get('goals'), dict) else {}
    off = [str(x) for x in memory.get('off', ()) if isinstance(x, str)]
    return {'goals': {str(k): v for k, v in goals.items() if isinstance(v, dict)}, 'off': off}


def _goal(memory, goal):
    return memory['goals'].setdefault(goal or 'generic', {})


def _add(bucket, key, value):
    total, n = bucket.get(key, (0.0, 0))
    bucket[key] = (round(total + value, 4), n + 1)


def palette_traits(preset):
    colors = preset['colors']
    out = {}
    if colors.get('water'):
        out['water_c'] = to_oklch(colors['water'])[1]
    if colors.get('roads') and colors.get('background'):
        out['roads_contrast'] = contrast_ratio(colors['roads'], colors['background'])
    return out


def record(memory, goal, preset, *, accessible=False, excluded_roles=(), kept_roles=(), rejected=False):
    """One applied proposal (or, with rejected=True, one the user undid)."""
    g = _goal(memory, goal)
    palettes = g.setdefault('palettes', {})
    chosen, undone = palettes.get(preset['name'], (0, 0))
    palettes[preset['name']] = (chosen, undone + 1) if rejected else (chosen + 1, undone)
    if rejected:
        return memory
    for key, value in palette_traits(preset).items():
        _add(g, key, value)
    _add(g, 'accessible', 1.0 if accessible else 0.0)
    roles = g.setdefault('roles', {})
    for role in excluded_roles:
        out, kept = roles.get(role, (0, 0))
        roles[role] = (out + 1, kept)
    for role in kept_roles:
        out, kept = roles.get(role, (0, 0))
        roles[role] = (out, kept + 1)
    return memory


def _mean(g, key):
    total, n = g.get(key, (0.0, 0))
    return (total / n, n) if n else (None, 0)


def statements(memory):
    """Readable preferences: [{'id', 'goal', 'kind', 'text', 'params', 'on'}]."""
    out = []
    off = set(memory.get('off', ()))
    for goal, g in sorted(memory.get('goals', {}).items()):
        def add(kind, key, **params):
            sid = f'{goal}:{kind}:{key}'
            out.append({'id': sid, 'goal': goal, 'kind': kind, 'text': TEXTS[kind],
                        'params': params, 'on': sid not in off})
        for name, (chosen, undone) in sorted(g.get('palettes', {}).items(), key=lambda kv: -kv[1][0]):
            if chosen >= 2 and chosen > undone:
                add('favourite', name, palette=name, n=chosen)
            if undone >= 2:
                add('rejected', name, palette=name, n=undone)
        water, n = _mean(g, 'water_c')
        if n >= MIN_EVENTS and water is not None:
            if water < .06:
                add('water_muted', 'water')
            elif water > .095:
                add('water_vivid', 'water')
        roads, n = _mean(g, 'roads_contrast')
        if n >= MIN_EVENTS and roads is not None:
            if roads >= 4.5:
                add('roads_marked', 'roads')
            elif roads < 2.6:
                add('roads_quiet', 'roads')
        acc, n = _mean(g, 'accessible')
        if n >= MIN_EVENTS and acc is not None and acc >= .6:
            add('accessible', 'accessible')
        for role, (excluded, kept) in sorted(g.get('roles', {}).items()):
            if excluded >= 2 and excluded > kept:
                add('excluded', role, role=role)
        for plate, (taken, kept) in sorted(g.get('plates', {}).items()):
            if taken >= 2 and taken > kept:
                add('plate', plate, plate=PLATES.get(plate, plate))
    return out


def record_atlas(memory, goal, taken, brought_back):
    """One saved atlas: the kinds of plate the user took out of the proposal, and the ones brought back."""
    plates = _goal(memory, goal).setdefault('plates', {})
    for kinds, place in ((taken, 0), (brought_back, 1)):
        for kind in kinds:
            counts = list(plates.get(kind, (0, 0)))
            counts[place] += 1
            plates[kind] = tuple(counts)
    return memory


def avoided_plates(memory, goal):
    return {s['id'].split(':', 2)[2] for s in statements(memory) if s['kind'] == 'plate' and s['on'] and s['goal'] == goal}


def describe(statement, tr=lambda s: s, goal_label=None, role_label=None):
    params = dict(statement['params'])
    params['goal'] = goal_label(statement['goal']) if goal_label else statement['goal']
    if 'plate' in params:
        params['plate'] = tr(params['plate'])
    if 'role' in params and role_label:
        params['role'] = role_label(params['role'])
    return tr(statement['text']).format(**params)


def set_on(memory, statement_id, on):
    off = set(memory.get('off', ()))
    (off.discard if on else off.add)(statement_id)
    memory['off'] = sorted(off)
    return memory


def forget(memory, statement_id):
    """Delete the counts behind one statement."""
    goal, kind, key = statement_id.split(':', 2)
    g = memory['goals'].get(goal)
    if g is None:
        return memory
    if kind in ('favourite', 'rejected'):
        g.get('palettes', {}).pop(key, None)
    elif kind.startswith('water'):
        g.pop('water_c', None)
    elif kind.startswith('roads'):
        g.pop('roads_contrast', None)
    elif kind == 'accessible':
        g.pop('accessible', None)
    elif kind == 'excluded':
        g.get('roles', {}).pop(key, None)
    elif kind == 'plate':
        g.get('plates', {}).pop(key, None)
    memory['off'] = [x for x in memory.get('off', ()) if x != statement_id]
    return memory


def _active(memory, goal, kind):
    return any(s['goal'] == goal and s['kind'] == kind and s['on'] for s in statements(memory))


def score(memory, preset, goal):
    """-1..1: how well a palette matches the remembered taste for this goal (0 = no opinion)."""
    g = memory.get('goals', {}).get(goal or 'generic')
    if not g:
        return 0.0
    value = 0.0
    off = set(memory.get('off', ()))
    chosen, undone = g.get('palettes', {}).get(preset['name'], (0, 0))
    if chosen and f'{goal}:favourite:{preset["name"]}' not in off:
        value += min(.6, .2 * chosen)
    if undone and f'{goal}:rejected:{preset["name"]}' not in off:
        value -= min(.8, .3 * undone)
    traits = palette_traits(preset)
    water, n = _mean(g, 'water_c')
    if n >= MIN_EVENTS and 'water_c' in traits and (_active(memory, goal, 'water_muted') or _active(memory, goal, 'water_vivid')):
        value += .3 * max(-1.0, 1 - abs(traits['water_c'] - water) / .03)
    roads, n = _mean(g, 'roads_contrast')
    if n >= MIN_EVENTS and 'roads_contrast' in traits and (_active(memory, goal, 'roads_marked') or _active(memory, goal, 'roads_quiet')):
        value += .3 * max(-1.0, 1 - abs(traits['roads_contrast'] - roads) / 1.5)
    return max(-1.0, min(1.0, value))


def wants_accessible(memory, goal):
    return _active(memory, goal or 'generic', 'accessible')


def masked(memory, ignore=()):
    """The same memory with some statements switched off for one map; nothing is deleted or saved."""
    ignore = set(ignore)
    if not ignore:
        return memory
    return {'goals': memory.get('goals', {}), 'off': sorted(set(memory.get('off', ())) | ignore)}


def influences(memory, preset, goal, accessible=False):
    """The statements that shaped this proposal, ignored ones included (marked ``ignored`` by the caller).

    Only statements that really push towards the palette are listed: a remembered
    palette, water or roads close to the remembered taste, the accessible default."""
    goal = goal or 'generic'
    g = memory.get('goals', {}).get(goal)
    if not g:
        return []
    traits = palette_traits(preset)
    water, _n = _mean(g, 'water_c')
    roads, _n = _mean(g, 'roads_contrast')
    out = []
    for s in statements(memory):
        if s['goal'] != goal or not s['on'] or s['kind'] not in INFLUENCE_TEXTS:
            continue
        kind = s['kind']
        if kind == 'favourite':
            hit = s['params']['palette'] == preset['name']
        elif kind.startswith('water'):
            hit = water is not None and 'water_c' in traits and abs(traits['water_c'] - water) < .03
        elif kind.startswith('roads'):
            hit = roads is not None and 'roads_contrast' in traits and abs(traits['roads_contrast'] - roads) < 1.5
        else:
            hit = accessible
        if hit:
            out.append(s)
    return out


def describe_influence(statement, tr=lambda s: s, goal_label=None):
    params = dict(statement['params'])
    params['goal'] = goal_label(statement['goal']) if goal_label else statement['goal']
    return tr(INFLUENCE_TEXTS[statement['kind']]).format(**params)
