"""Conversational cartography with our own model (pure Python, no LLM, nothing online).

A written request such as

    "Rendi più leggibile la mappa per un report sanitario, lasciando intatte le classi di rischio"

is split into clauses; the Assistant's intent model says what each clause asks
and small lexicons find what it is about (a role, a layer of this map, a goal,
a palette). Each clause becomes at most one *allowed operation* from a closed
list: change goal or palette, readability fixes, accessible version, make a
role stand out or step back, warmer / cooler / muted / vivid / lighter / darker
colours, leave out, protect or include a layer. Nothing else can come out of a
request: no code, no data edits, no class or value changes.

The operations are shown to the user ("I understood: ...") and tried on the
preview only; Apply stays the user's decision. A layer whose colours may carry
values is never included by a request: the user ticks it in the list.
"""
from __future__ import annotations

import math
import re

from ..high_contrast import darken_to_contrast
from ..matching import _make_oklch, _oklab, clean_hex, contrast_ratio, to_oklch
from .features import tokens

# clause boundaries: punctuation, "and/but/then", and constraint openers ("leaving ... intact")
_BOUNDARY = re.compile(
    r'[,;.!?]+|\b(?:e|ed|ma|poi|and|but|then|und|aber|dann|et|mais|puis|y|pero|luego|mas|depois)\b|'
    r'(?=\b(?:lasciando|senza|mantenendo|tenendo|leaving|without|keeping|ohne|lass|sans|en\s+gardant|'
    r'en\s+laissant|sin|dejando|manteniendo|sem|deixando|mantendo)\b)', re.I)

ROLE_STEMS = {
    'water': ('acqua', 'acque', 'fium', 'lagh', 'idrog', 'idric', 'canal', 'water', 'river', 'lake', 'stream',
              'wasser', 'fluss', 'fluess', 'gewaess', 'riviere', 'fleuve', 'agua', 'aguas', 'lagos', 'embals', 'ribeir'),
    'green': ('verde', 'verdi', 'parch', 'parco', 'bosc', 'giardin', 'green', 'park', 'forest', 'wood', 'gruen',
              'wald', 'vert', 'parc', 'foret', 'parque', 'bosque', 'floresta', 'jardin', 'jardim'),
    'built': ('edific', 'palazz', 'fabbric', 'costruz', 'build', 'house', 'gebaeud', 'haeuser', 'batiment', 'casas',
              'construc', 'construç'),
    'roads': ('strad', 'viabil', 'viari', 'road', 'street', 'strass', 'route', 'calle', 'carreter', 'camino',
              'estrad', 'rodov'),
    'accent': ('punti', 'punto', 'scuol', 'ospedal', 'farmac', 'point', 'school', 'hospital', 'punkt', 'schul',
               'krankenh', 'ecole', 'hopita', 'escuel', 'ponto', 'pontos', 'escola'),
    'labels': ('etichet', 'label', 'beschrift', 'etiquet', 'rotul', 'scritt', 'testi'),
}
ROLE_EXACT = {'water': ('mare', 'sea', 'see', 'eau', 'lac', 'mer', 'rio', 'rios', 'mar', 'lago', 'laghi'),
              'roads': ('via', 'vie', 'rue', 'rua', 'ruas', 'rues'),
              'accent': ('poi',), 'labels': ('nomi', 'names', 'noms', 'nombres', 'nomes')}
GOAL_STEMS = {
    'healthcare': ('sanit', 'salut', 'epidem', 'medic', 'health', 'gesundh', 'sante', 'salud', 'saude', 'clinic'),
    'environment': ('ambient', 'ecolog', 'natur', 'environ', 'umwelt', 'enviro'),
    'mobility': ('mobil', 'traffic', 'traspor', 'transport', 'verkehr', 'movilid', 'transit'),
    'urban_planning': ('urbanis', 'pianific', 'urban', 'stadtplan', 'staedteb', 'planif', 'planea', 'planeam'),
    'generic': ('generic', 'allgemein', 'generiq'),
}
# style constraints that do not need the model: "keep the greens green", "do not categorise"
NEGATIONS = {'non', 'no', 'senza', 'not', 'dont', 'without', 'nicht', 'kein', 'keine', 'ohne', 'ne', 'pas', 'sans',
             'sin', 'nao', 'sem', 'mai', 'never', 'nie', 'jamais', 'nunca'}
CATEGORY_STEMS = ('categor', 'kategor', 'classific', 'klassifi', 'suddivid', 'differenz', 'differenc')
SINGLE_STEMS = ('tintaunit', 'unico', 'unica', 'single', 'solo', 'one', 'einfarb', 'unique', 'unico')
SHADE_STEMS = ('gradaz', 'graduaz', 'sfumatur', 'tonalit', 'shade', 'gradation', 'gradient', 'tint', 'abstuf',
               'nuance', 'matiz', 'tonalid', 'degrad', 'toni', 'tone', 'farbton', 'grada')
STAY_STEMS = ('rest', 'riman', 'mantien', 'mantener', 'stay', 'remain', 'keep', 'bleib', 'behalt', 'permanec', 'mantem',
              'mantenh', 'conserv', 'resten')
NATURAL_HUE = {'green': 140, 'water': 235}
NATURAL_RANGE = {'green': (100, 180), 'water': (180, 280)}      # hue degrees a reader still calls green / blue
STOP = {'layer', 'livello', 'strato', 'shape', 'shp', 'gpkg', 'mappa', 'map', 'karte', 'carte', 'mapa', 'della', 'delle',
        'degli', 'dati', 'data', 'the', 'del', 'les', 'des', 'der', 'die', 'das', 'los', 'las', 'dos', 'das', 'classi',
        'classes', 'klassen', 'clases', 'tutto', 'tutti', 'tutte', 'all', 'alle', 'tous', 'todos', 'todas'}

TEXTS = {
    'goal': 'Obiettivo della mappa: {goal}.',
    'palette': 'Usa la palette «{palette}».',
    'readability': 'Rendi la mappa più leggibile: versione accessibile e correzioni importanti del Map Critic.',
    'accessible': 'Attiva la versione accessibile (strade e simboli almeno a 3:1).',
    'emphasize': 'Metti in risalto: {role}.',
    'deemphasize': 'Rendi più discreto: {role}.',
    'labels_up': 'Etichette più leggibili (alone chiaro dove servono).',
    'warmer': 'Colori più caldi.', 'cooler': 'Colori più freddi.', 'muted': 'Colori più tenui.',
    'vivid': 'Colori più vivaci.', 'lighter': 'Colori più chiari.', 'darker': 'Colori più scuri.',
    'exclude': 'Lascia fuori: {layers}.',
    'protect': 'Non toccare: {layers}.',
    'protect_classes': 'Le classi e i valori restano intatti: è sempre garantito.',
    'include': 'Includi: {layers}.',
    'include_blocked': '«{layers}» potrebbe rappresentare valori: se i suoi colori non hanno significato, spuntalo tu nella lista.',
    'keep_hue': 'Il {role} resta del suo colore: solo gradazioni dello stesso colore, non altri colori della palette.',
    'flat': 'Stile non categorizzato per: {role} (nessuna categoria per valore, un colore per layer).',
    'unknown': 'Non ho capito «{clause}»: prova a dirlo in un altro modo.',
    'missing_target': 'Non ho capito a cosa si riferisce «{clause}»: nomina un layer o un tipo (acqua, verde, edifici, strade).',
}
ROLE_NAMES = {'water': 'acqua', 'green': 'verde', 'built': 'edificato', 'roads': 'strade', 'accent': 'punti di interesse',
              'labels': 'etichette'}
MOODS = ('warmer', 'cooler', 'muted', 'vivid', 'lighter', 'darker')
MOOD_LABELS = {'keep_hue': 'colore mantenuto', 'warmer': 'più calda', 'cooler': 'più fredda', 'muted': 'più tenue', 'vivid': 'più vivace',
               'lighter': 'più chiara', 'darker': 'più scura', 'emphasize': 'in risalto', 'deemphasize': 'più discreta'}


def split_clauses(text):
    parts = [p.strip() for p in _BOUNDARY.split(str(text or '')) if p and p.strip()]
    return [p for p in parts if tokens(p)]


def _has(words, stems, exact=()):
    return any(w in exact or any(w.startswith(s) for s in stems) for w in words)


def find_roles(words):
    return [role for role, stems in ROLE_STEMS.items() if _has(words, stems, ROLE_EXACT.get(role, ()))]


def find_goal(words):
    for goal, stems in GOAL_STEMS.items():
        if _has(words, stems):
            return goal
    return None


def find_layers(words, layers):
    """Map layers named in the clause: shared words of 4+ letters (stems), best first."""
    found = []
    stems = {w[:5] for w in words if len(w) >= 4 and w not in STOP}
    for layer in layers:
        name = {w[:5] for w in tokens(layer['name'], 20) if len(w) >= 4 and w not in STOP}
        if name and stems & name:
            found.append((len(stems & name) / len(name), layer))
    found.sort(key=lambda x: -x[0])
    return [layer for _score, layer in found]


def find_palette(words, palettes):
    best = None
    for name in palettes:
        ptoks = [w for w in tokens(name) if len(w) >= 3]
        if ptoks and all(any(w.startswith(p[:5]) for w in words) for p in ptoks):
            if best is None or len(name) > len(best):
                best = name
    return best


def style_constraints(words):
    """('flat', 'keep_hue') flags found in a clause, whatever the intent model says."""
    negated = any(w in NEGATIONS for w in words)
    categories = _has(words, CATEGORY_STEMS)
    flat = (categories and negated) or _has(words, ('tintaunit',)) or \
        (negated and _has(words, ('categor', 'kategor')) ) or \
        (_has(words, SINGLE_STEMS[1:3] + SINGLE_STEMS[6:8]) and _has(words, ('color', 'colour', 'farbe', 'couleur')))
    keep = _has(words, SHADE_STEMS) or (_has(words, STAY_STEMS) and _has(words, ('verd', 'green', 'gruen', 'vert', 'blu', 'blue', 'blau', 'bleu', 'azul', 'azzurr')))
    return flat, keep


def is_exact_grey(color):
    """R = G = B: a grey somebody chose (Grigio bugiardo, black and white), not a water that came out orange."""
    color = clean_hex(color)
    return color[1:3] == color[3:5] == color[5:7]


def natural_hex(role, color):
    """One colour of a green or water role, moved back into its colour family when the palette gave it another."""
    target = NATURAL_HUE.get(role)
    if target is None or is_exact_grey(color):
        return color
    l, c, h = to_oklch(clean_hex(color))
    low, high = NATURAL_RANGE[role]
    if low <= h <= high and c > .02:
        return color
    return _make_oklch(max(.3, min(.9, l)), max(.06, min(.16, c)), target)


def keep_hue_variant(preset, role, label=True):
    """The palette with ``role`` back in its natural colour family (greens green, waters blue), same lightness."""
    target = NATURAL_HUE.get(role)
    colors = {k: clean_hex(v) for k, v in preset['colors'].items() if isinstance(v, str) and v.startswith('#')}
    if target is None or role not in colors or is_exact_grey(colors[role]):
        return None
    l, c, h = to_oklch(colors[role])
    low, high = NATURAL_RANGE[role]
    if low <= h <= high and c > .02:
        return None            # already in its family
    colors[role] = _make_oklch(max(.3, min(.9, l)), max(.06, min(.16, c)), target)
    if not _readable(_fix_roads(colors), preset['colors']):
        return None
    if not label:                  # automatic correction: same palette, only the role colour moved
        out = dict(preset)
        out['colors'] = {**preset['colors'], role: colors[role]}
        out['natural_adjusted'] = list(preset.get('natural_adjusted', ())) + [role]
        return out
    return _finish(preset, colors, MOOD_LABELS['keep_hue'])


def _op(op, template, confidence=1.0, on=True, **params):
    return {'op': op, 'text': TEXTS[template], 'params': params, 'confidence': round(confidence, 2), 'on': on, **params}


def interpret(text, assistant, layers=(), palettes=()):
    """Allowed operations for a written request.

    layers: [{'id', 'name', 'role', 'include', 'optional', 'protected'}] from the Smart plan;
    palettes: names offered in the window."""
    ops = []
    previous_roles = []
    clauses = split_clauses(text)
    constrained = any(any(style_constraints(tokens(c, 40))) for c in clauses)
    for clause in clauses:
        words = tokens(clause, 40)
        intent, p = assistant.predict_intent(clause)
        roles = find_roles(words)
        goal = find_goal(words)
        named = find_layers(words, layers)
        palette = find_palette(words, palettes)
        if goal and intent != 'goal':
            ops.append(_op('goal', 'goal', p, goal=goal))
        flat, keep = style_constraints(words)
        if flat or keep:
            targets = [r for r in roles if r != 'labels']
            if not targets and named:
                targets = sorted({lyr['role'] for lyr in named if lyr.get('role') in ROLE_NAMES})
            targets = targets or previous_roles      # "...non categorizzarli": the clause before says what
            if not targets:
                ops.append(_op('unknown', 'missing_target', p, clause=clause))
            for role in targets:
                if keep:
                    ops.append(_op('keep_hue', 'keep_hue', 1.0, role=role))
                if flat:
                    ops.append(_op('flat', 'flat', 1.0, role=role))
            previous_roles = targets or previous_roles
            continue
        previous_roles = [r for r in roles if r != 'labels'] or previous_roles
        if intent == 'goal':
            ops.append(_op('goal', 'goal', p, goal=goal) if goal else _op('unknown', 'unknown', p, clause=clause))
        elif intent == 'palette':
            ops.append(_op('palette', 'palette', p, palette=palette) if palette else _op('unknown', 'unknown', p, clause=clause))
        elif intent in ('readability', 'accessible'):
            ops.append(_op(intent, intent, p))
        elif intent in ('emphasize', 'deemphasize'):
            if 'labels' in roles and intent == 'emphasize':
                ops.append(_op('labels_up', 'labels_up', p))
            targets = [r for r in roles if r != 'labels']
            if not targets and named:
                targets = sorted({lyr['role'] for lyr in named if lyr.get('role') in ROLE_NAMES})
            for role in targets:
                ops.append(_op(intent, intent, p, role=role))
            if not targets and 'labels' not in roles:
                ops.append(_op('unknown', 'missing_target', p, clause=clause))
        elif intent in MOODS:
            ops.append(_op(intent, intent, p))
        elif intent in ('exclude', 'protect', 'include'):
            targets = named or [lyr for lyr in layers if lyr.get('role') in roles and roles]
            if not targets:
                if intent == 'protect':      # "leaving the classes intact": already a hard rule
                    ops.append(_op('note', 'protect_classes', p))
                else:
                    ops.append(_op('unknown', 'missing_target', p, clause=clause))
                continue
            if intent == 'include':
                allowed = [lyr for lyr in targets if lyr.get('include')]
                blocked = [lyr for lyr in targets if not lyr.get('include')]
                if allowed:
                    ops.append(_op('include', 'include', p, ids=[lyr['id'] for lyr in allowed],
                                   layers=', '.join(lyr['name'] for lyr in allowed)))
                if blocked:
                    ops.append(_op('note', 'include_blocked', p, on=False,
                                   layers=', '.join(lyr['name'] for lyr in blocked)))
            else:
                ops.append(_op(intent, intent, p, ids=[lyr['id'] for lyr in targets],
                               layers=', '.join(lyr['name'] for lyr in targets)))
                if intent == 'protect':
                    ops.append(_op('note', 'protect_classes', p))
        elif not goal:
            subject_only = constrained and (roles or named or len(words) <= 3)   # "i parchi" of "i parchi restano verdi"
            if not subject_only:
                ops.append(_op('unknown', 'unknown', p, clause=clause))
    return _dedupe(ops)


def _dedupe(ops):
    seen, out = set(), []
    for op in ops:
        key = (op['op'], op.get('goal'), op.get('role'), op.get('palette'), tuple(op.get('ids', ())), op['text'])
        if key not in seen:
            seen.add(key)
            out.append(op)
    return out


def describe(op, tr=lambda s: s, goal_label=None, role_label=None):
    params = dict(op['params'])
    if 'goal' in params and goal_label:
        params['goal'] = goal_label(params['goal'])
    if 'role' in params:
        params['role'] = role_label(params['role']) if role_label else ROLE_NAMES.get(params['role'], params['role'])
    return tr(op['text']).format(**params)


# ------------------------------------------------------------------ colour operations (pure)
_AREAS = ('water', 'green', 'built', 'accent')
_TOUCHING = (('water', 'green'), ('water', 'built'), ('green', 'built'))


def _rotate_towards(h, target, step):
    diff = (target - h + 540) % 360 - 180
    return (h + max(-step, min(step, diff))) % 360


WARM_TARGETS = {'water': 195, 'green': 110, 'built': 70, 'accent': 45, 'background': 75}
COOL_TARGETS = {'water': 245, 'green': 165, 'built': 250, 'accent': 280, 'background': 240}


def _fix_roads(colors):
    if 'roads' in colors and 'background' in colors:
        colors['roads'] = darken_to_contrast(colors['roads'], [colors['background']], minimum=3.0)
    return colors


def _readable(colors, base):
    """Roads at least 3:1; touching surfaces at least as distinguishable for colour-blind readers
    as in the original palette (0.04 Oklab, or the original's own distance if it was already lower)."""
    from ..critic import _cvd_distance
    if contrast_ratio(colors['roads'], colors['background']) < 3:
        return False
    for a, b in _TOUCHING:
        if a in colors and b in colors:
            before = _cvd_distance(clean_hex(base[a]), clean_hex(base[b]))[0]
            if _cvd_distance(colors[a], colors[b])[0] < min(.04, before - .003):
                return False
    return True


def _shift(colors, role, dl=0.0, kc=1.0, hue_to=None, hue_step=0.0):
    l, c, h = to_oklch(colors[role])
    if hue_to is not None and c > .01:
        h = _rotate_towards(h, hue_to, hue_step)
    colors[role] = _make_oklch(max(.05, min(.985, l + dl)), max(0.0, min(.2, c * kc)), h)


def _finish(preset, colors, label):
    colors['roads'] = darken_to_contrast(colors['roads'], [colors['background']], minimum=3.0)
    out = dict(preset)
    out['colors'] = colors
    out['variant_of'] = preset.get('variant_of', preset['name'])
    out['mood_labels'] = list(preset.get('mood_labels', ())) + [label]
    out['name'] = f"{out['variant_of']} · {', '.join(out['mood_labels'])}"
    return out


def mood_variant(preset, mood, strength=1.0):
    """The same palette, warmer / cooler / muted / vivid / lighter / darker; halved if it would hurt legibility."""
    for factor in (strength, strength / 2):
        colors = {k: clean_hex(v) for k, v in preset['colors'].items() if isinstance(v, str) and v.startswith('#')}
        for role in _AREAS + ('background',):
            if role not in colors:
                continue
            bg = role == 'background'
            if mood == 'warmer':
                _shift(colors, role, kc=1 + .1 * factor, hue_to=WARM_TARGETS[role], hue_step=12 * factor * (.5 if bg else 1))
            elif mood == 'cooler':
                _shift(colors, role, kc=1 + .05 * factor, hue_to=COOL_TARGETS[role], hue_step=12 * factor * (.5 if bg else 1))
            elif mood == 'muted':
                _shift(colors, role, kc=1 - .32 * factor)
            elif mood == 'vivid':
                _shift(colors, role, kc=1 + .3 * factor)
            elif mood == 'lighter':
                _shift(colors, role, dl=(.008 if bg else .035) * factor)
            elif mood == 'darker':
                _shift(colors, role, dl=-(.02 if bg else .045) * factor)
        if 'roads' in colors and 'background' in colors and _readable(_fix_roads(colors), preset['colors']):
            return _finish(preset, colors, MOOD_LABELS[mood])
    return None


def emphasis_variant(preset, role, direction):
    """Make one role stand out (+1) or step back (-1), keeping roads >= 3:1 and surfaces apart."""
    for factor in (1.0, .5):
        colors = {k: clean_hex(v) for k, v in preset['colors'].items() if isinstance(v, str) and v.startswith('#')}
        if role not in colors:
            return None
        if role == 'roads':
            bg = colors['background']
            if direction > 0:
                colors['roads'] = darken_to_contrast(colors['roads'], [bg], minimum=3 + 1.5 * factor)
            else:
                l, c, h = to_oklch(colors['roads'])
                best = colors['roads']
                for step in range(1, 40):
                    candidate = _make_oklch(min(.95, l + step * .01), c * .85, h)
                    if contrast_ratio(candidate, bg) < 3.05 or step > 25 * factor:
                        break
                    best = candidate
                colors['roads'] = best
        elif direction > 0:
            _shift(colors, role, dl=-.05 * factor, kc=1 + .35 * factor)
        else:
            _shift(colors, role, dl=.04 * factor, kc=1 - .4 * factor)
        if _readable(_fix_roads(colors) if role != 'roads' else colors, preset['colors']):
            return _finish(preset, colors, MOOD_LABELS['emphasize' if direction > 0 else 'deemphasize'])
    return None


def distance(a, b):
    la, lb = _oklab(a), _oklab(b)
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(la, lb)))
