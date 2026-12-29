"""What the user says is wrong with a site analysis, turned into corrections (pure Python, offline).

"the tracks are cycle paths", "leave the parks out", "high density from 40 %", "the water darker": each
sentence becomes one of a few corrections, tried on the preview only. When one half of the sentence is
missing (which layer? what is it?) the answer is a question with the possible choices, never a guess.
"""
from __future__ import annotations

import re

from ..site_analysis import AGES, ANALYSES, HOME, KINDS, subject, tuned, use_of
from .ask import colour_of
from .features import tokens
from .request_words import request_concepts, settle
from .role_words import PARTS, norm, themes

# "X is Y", "treat X as Y", "X -> Y": what comes before is the layer, what comes after is what it is
IS = re.compile(r"\s*(?:->|→|=|:)\s*|(?:^|(?<=\s))(?:è|e'|sono|sarebber?o?|erano|era|is|are|was|were|isn.?t|aren.?t|ist|sind|est|sont|es|son|é|são)(?=\s)|"
                r"(?:^|(?<=\s))(?:c.est)(?=\s)|(?<=\s)(?:come|as|als|comme|como)(?=\s)", re.I)
PIECES = re.compile(r"[;!?\n]+|,(?!\s*\d)|\.(?!\d)|(?:^|\s)(?:ma|però|invece|anzi|bensì|but|rather|instead|sondern|aber|vielmehr|mais|plutôt|sino|pero|mas|antes)(?=\s)", re.I)
NOT = re.compile(r"\b(?:non|not|isn.?t|aren.?t|nicht|kein\w*|pas|no|não|nao)\b", re.I)
CAR = re.compile(r'\b(?:carrabil|automob|auto\b|macchin|veicol|car\b|cars\b|driv|vehicl|motor|befahrbar|autos?\b|kfz|carross|voiture|rodad|coche|carro)')
KIND_WORDS = (('housing', re.compile(r'\b(?:abitazion|alloggi|residenzial|housing|homes?\b|wohn|logement|viviend|habitac)')),
              ('built', re.compile(r'\b(?:cas[ae]\b|casas\b|maisons?\b|hauser\b|houses?\b)')))
LEVELS = {'high': re.compile(r'\b(?:alt[aeio]|high|hoch|hohe|elevee?|haute|alta)\b'), 'medium': re.compile(r'\b(?:medi[ao]|media|medium|mittel\w*|moyenne?)\b'),
          'low': re.compile(r'\b(?:bass[ao]|low|niedrig\w*|gering\w*|faible|baja|baixa)\b')}
DARK = re.compile(r'\b(?:scur|dark|dunk|fonc|sombre|oscur|escur)')
LIGHT = re.compile(r'\b(?:chiar|pallid|light|pale|hell|clair|claro|clara|clar)')
BIG = re.compile(r'\b(?:spess|grand|gross|evident|visibil|thick|big|bold|visible|dick|sichtbar|epais|gros|grues|anch|largh|wide|grande|espess|larg)')
SMALL = re.compile(r'\b(?:sottil|piccol|thin|small|fine\b|dunn|klein|mince|petit|fin[oa]s?\b|delgad|pequen)')
HARDLY = re.compile(r"\b(?:non si ved|non ved|poco visib|si vede poco|si vedono poco|can ?t see|cannot see|not visible|hard to see|nicht sicht|kaum|on ne voit|peu visib|no se ve|apenas|nao se ve|mal se v)")
TOO = re.compile(r'\b(?:tropp|too\b|zu\b|trop\b|demasiad|demais)')
LESS = re.compile(r'\b(?:meno|less|weniger|moins|menos)\b')
FORGOT = re.compile(r"\b(?:manca|mancano|dimenticat|missing|forgot|fehlt|fehlen|vergessen|manque|oublie|falta|faltan|faltam|olvidad|esquec)")
OUT = re.compile(r'\b(?:retir|enlev|rimuov|elimin|nascond|quita|tira\b|tirar|hide|remove|masque|ocult|esconde|entfern|weglass)')
UNRELATED = re.compile(r"\b(?:non c ?entra|non c ?entrano|non serve|non servono|nothing to do|does not belong|do not belong|not needed|gehort nicht|gehoren nicht|n ?a rien a voir|no tiene que ver|no tienen que ver|nao tem nada)")
STOP = {'layer', 'livello', 'strato', 'shape', 'mappa', 'della', 'delle', 'degli', 'dati', 'questo', 'questa', 'quel', 'quello', 'this', 'that', 'dieser'}
FITS = {'density': 'built', 'age': 'built', 'green_blue': {'polygon': 'green', 'line': 'water', 'point': 'trees'},
        'mobility': {'line': 'car', 'point': 'barrier'}, 'potential': 'reuse'}


def kind_of(text):
    """What a layer is said to be, as a key of KINDS, or None."""
    text = re.sub(r'(?i)parchegg\w*', 'parking', str(text))        # a car park is not a park
    t = norm(text)
    part = themes(text, PARTS)
    if 'potential' in part:
        return use_of(t) or 'reuse'
    for key in ('cycle', 'foot', 'trees', 'barrier'):
        if key in part:
            return key
    if CAR.search(t) and 'poi' not in themes(text):
        return 'car'
    for key, words in KIND_WORDS:
        if words.search(t):
            return key
    found = themes(text)
    for theme in ('water', 'green', 'built', 'rail', 'poi', 'roads', 'boundary'):
        if theme in found:
            return 'car' if theme == 'roads' else theme
    return None


def kind_now(row):
    """What the layer counts as at the moment."""
    part = subject(row)
    if part.get('potential') and row.get('potential_name'):
        return (row.get('potential') or {}).get('class') or 'reuse'
    for key in ('green_blue', 'mobility'):
        if part.get(key) in KINDS:
            return part[key]
    return 'car' if row['theme'] == 'roads' else row['theme']


def layers_in(text, rows):
    """The layers a piece of a sentence names: the whole name, then the words of the name, then what they are."""
    t = f' {norm(text)} '
    whole = [row for row in rows if norm(row['name']) and f" {norm(row['name'])} " in t]
    if whole:
        return whole
    words = {w[:5] for w in tokens(text, 40) if len(w) >= 4 and w not in STOP}
    scored = []
    for row in rows:
        name = {w[:5] for w in tokens(row['name'], 20) if len(w) >= 4 and w not in STOP}
        if name & words:
            scored.append((len(name & words) / len(name), row))
    if scored:
        best = max(score for score, _row in scored)
        return [row for score, row in scored if score == best]
    kind = kind_of(text)
    return [row for row in rows if kind is not None and kind_now(row) == kind]


def _numbers(text):
    return [int(float(n.replace(',', '.'))) for n in re.findall(r'(?<![\w.,])\d+(?:[.,]\d+)?', text)]


def _limits(key, text, fixes):
    """New limits of the classes, or None."""
    numbers, t = _numbers(text), norm(text)
    now = tuned(key, fixes)['limits']
    if key == 'density':
        numbers = [n for n in numbers if 0 < n < 100]
        said = [level for level, words in LEVELS.items() if words.search(t)]
        if not numbers or (not said and len(numbers) != 2 and '%' not in text):
            return None
        high, medium = now[0][0], now[1][0]
        if len(numbers) >= 2:
            medium, high = min(numbers[:2]), max(numbers[:2])
        elif 'high' in said or not said:
            high = numbers[0]
        else:
            medium = numbers[0]
        return ((high, 'high'), (medium, 'medium'), (0, 'low')) if 0 < medium < high < 100 else 'refused'
    years = sorted({n for n in numbers if 1000 <= n <= 2040}, reverse=True)
    if not years:
        return None
    starts = [start for start, _cls in now[:-1]]
    if len(years) == 3:
        starts = years
    else:
        for year in years:
            at = min(range(3), key=lambda i: abs(starts[i] - year))
            starts[at] = year
    if not starts[0] > starts[1] > starts[2]:
        return 'refused'
    return tuple(zip(starts + [0], (cls for _start, cls in AGES)))


def _classes_in(key, text, coloured=False):
    """The classes of the open analysis a sentence names."""
    t, found = norm(text), []
    names = [cls for cls, _label, _c in ANALYSES[key]['classes']]
    if key == 'density':
        found = [cls for cls, words in LEVELS.items() if words.search(t)]
    elif key == 'age':
        years = _numbers(text)
        found = [cls for cls in names if years and cls == f'y{years[0]}']
    else:
        words = [w for w in t.split() if not (coloured and colour_of(w))]
        for piece in (' '.join(words[:i]) for i in range(1, len(words) + 1)):       # the first subject named is the one meant
            kind = kind_of(piece)
            if kind in names:
                found = [kind_of(' '.join(words))] if kind_of(' '.join(words)) in names else [kind]
                break
    return found


def understand(text, rows, key, fixes=None, fields=None, intent=None):
    """{'ops': [...], 'ask': {...} or None} for what was written while the analysis ``key`` is open.

    ops: {'op': 'is', 'id', 'name', 'kind'} · {'op': 'limits', 'key', 'limits'} · {'op': 'colour', 'key', 'cls', 'hex'} ·
    {'op': 'shade', 'key', 'cls' or None, 'way': -1/1} · {'op': 'size', 'key', 'way': -1/1} · {'op': 'year', 'id', 'name', 'field'}.
    ask: {'why': 'what' (layer known) | 'which' (what it is known) | 'shape' | 'limits' | 'lost', 'ids', 'kind'}.
    fields: {layer id: [field names]}; intent: predict_intent() of a request model."""
    fixes, fields = fixes or {}, fields or {}
    ops, ask, last = [], None, []
    pieces = [p.strip() for p in PIECES.split(str(text or '')[:400]) if p and p.strip()]
    for piece in pieces:
        t = norm(piece)
        # which column holds the year
        years = [(lid, name) for lid, names in fields.items() for name in names
                 if len(name) >= 3 and re.search(r'(?<!\w)' + re.escape(name.lower()) + r'(?!\w)', piece.lower())]
        if key == 'age' and years:
            row = next(r for r in rows if r['id'] == years[0][0])
            ops.append({'op': 'year', 'id': row['id'], 'name': row['name'], 'field': max((n for _l, n in years), key=len)})
            continue
        if key in ('density', 'age'):
            limits = _limits(key, piece, fixes)
            if limits == 'refused':
                ask = ask or {'why': 'limits', 'ids': [], 'kind': None}
                continue
            if limits:
                ops.append({'op': 'limits', 'key': key, 'limits': limits})
                continue
        # how it looks
        dark, light, big, small = (bool(words.search(t)) for words in (DARK, LIGHT, BIG, SMALL))
        turned = -1 if TOO.search(t) or LESS.search(t) else 1
        if HARDLY.search(t):
            ops.append({'op': 'size', 'key': key, 'way': 1})
            continue
        if dark != light:
            for cls in _classes_in(key, piece) or [None]:
                ops.append({'op': 'shade', 'key': key, 'cls': cls, 'way': (-1 if dark else 1) * turned})
            continue
        if big != small and not NOT.search(piece):
            ops.append({'op': 'size', 'key': key, 'way': (1 if big else -1) * turned})
            continue
        colours = [(w, colour_of(w)) for w in t.split() if colour_of(w)]
        # what a layer is
        cut = IS.search(piece)
        left, right = (piece[:cut.start()], piece[cut.end():]) if cut else ('', piece)
        denied = bool(NOT.search(left) or NOT.match(right.strip()) or (cut and NOT.search(cut.group())))
        named = layers_in(left, rows) if left.strip() else []
        said = kind_of(right)
        if colours and _classes_in(key, piece, coloured=True) and (not cut or len(right.split()) <= 2) and not denied:
            ops += [{'op': 'colour', 'key': key, 'cls': cls, 'hex': colours[-1][1]} for cls in _classes_in(key, piece, coloured=True)]
            continue
        if UNRELATED.search(t):
            found = layers_in(UNRELATED.sub(' ', t), rows)
            ops += [_is(row, 'other') for row in found]
            ask = ask or (None if found else {'why': 'which', 'ids': [r['id'] for r in rows], 'kind': 'other'})
            last = found or last
            continue
        if cut and denied:
            last = named or last
            if len(pieces) == 1 or piece is pieces[-1]:         # "it is not green": then what is it?
                ask = ask or {'why': 'what' if named else 'which', 'ids': [r['id'] for r in (named or rows)], 'kind': None}
            continue
        if cut and (named or last) and said:
            for row in named or last:
                if row['geometry'] in KINDS[said][0]:
                    ops.append(_is(row, said))
                else:
                    ask = ask or {'why': 'shape', 'ids': [row['id']], 'kind': said}
            last = named or last
            continue
        if cut and named and not said:
            ask = ask or {'why': 'what', 'ids': [r['id'] for r in named], 'kind': None}
            last = named
            continue
        if cut and said and left.strip() and not named and not last:
            ask = ask or {'why': 'which', 'ids': [r['id'] for r in rows if r['geometry'] in KINDS[said][0]], 'kind': said}
            continue
        # leave out, or bring in
        found = layers_in(piece, rows)
        concepts = {c for w in tokens(piece, 40) for c in request_concepts(w)}
        wish = 'include' if FORGOT.search(t) or 'also' in concepts else 'exclude' if 'leave' in concepts or OUT.search(t) else None
        if wish is None and intent is not None and found:
            guess, _p = intent(piece)
            wish = guess if guess in ('include', 'exclude') else None
        if wish:
            wish = settle(piece, wish, 1.0)[0]
            for row in found:
                fit = FITS[key] if isinstance(FITS[key], str) else FITS[key].get(row['geometry'])
                if wish == 'exclude':
                    ops.append(_is(row, 'other'))
                elif fit and row['geometry'] in KINDS[fit][0]:
                    now = kind_now(row)
                    ops.append(_is(row, now if HOME.get(now) == HOME[fit] else fit))
                else:
                    ask = ask or {'why': 'shape', 'ids': [row['id']], 'kind': fit}
            if not found:
                ask = ask or {'why': 'which', 'ids': [r['id'] for r in rows], 'kind': 'other' if wish == 'exclude' else None}
            last = found or last
            continue
        if last and said and not found:             # "…, they are paths": the layer was named before
            ops += [_is(row, said) for row in last if row['geometry'] in KINDS[said][0]]
        elif found:
            ask = ask or {'why': 'what', 'ids': [r['id'] for r in found], 'kind': None}
            last = found
    if not ops and ask is None:
        ask = {'why': 'lost', 'ids': [r['id'] for r in rows], 'kind': None}
    return {'ops': ops, 'ask': None if ops and ask and ask['why'] == 'what' and len(pieces) > 1 else ask}


def _is(row, kind):
    return {'op': 'is', 'id': row['id'], 'name': row['name'], 'kind': kind}


def choices(row):
    """What this layer could be, given its shape: for the question "what is it?"."""
    return [kind for kind in HOME if row['geometry'] in KINDS[kind][0]] + ['other']


def shade(colour, way):
    from ..matching import _make_oklch, to_oklch
    l, c, h = to_oklch(colour)
    return _make_oklch(max(.22, min(.93, l + .1 * way)), c, h)


def adjust(fixes, ops):
    """The corrections after some more ``ops``; the old ones are not touched (each step can be taken back)."""
    out = {name: dict(fixes.get(name, {})) for name in ('layers', 'year', 'limits', 'colours', 'size')}
    for op in ops:
        kind = op['op']
        if kind == 'is':
            out['layers'][op['id']] = op['kind']
        elif kind == 'year':
            out['year'][op['id']] = op['field']
        elif kind == 'limits':
            out['limits'][op['key']] = op['limits']
        elif kind == 'size':
            out['size'][op['key']] = max(.5, min(2.6, out['size'].get(op['key'], 1.0) * (1.4 if op['way'] > 0 else 1 / 1.4)))
        else:
            now = {cls: colour for cls, _label, colour in tuned(op['key'], out)['classes']}
            mine = dict(out['colours'].get(op['key'], {}))
            if kind == 'colour':
                mine[op['cls']] = op['hex']
            else:
                for cls in [op['cls']] if op['cls'] else now:
                    mine[cls] = shade(now[cls], op['way'])
            out['colours'][op['key']] = mine
    return out


