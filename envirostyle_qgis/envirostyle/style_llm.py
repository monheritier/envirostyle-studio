"""Ad hoc category styles for themes nobody wrote rules for, with an optional local LLM.

Explicitly user-triggered; only the layer name, the field name and up to 40
category values are sent, to Ollama on 127.0.0.1 (``post`` is the QGIS network
transport). The model only *interprets*: for each value it names a colour
family (water, vegetation, danger...), an order when the values are levels, and
whether the state is uncertain. Colours, widths and legend texts are then built
here, deterministically, with the same aesthetic rules as the curated themes and
the active palette. The legend always shows the real values of the data, never
text written by the model.
"""
from __future__ import annotations

import json

from .matching import _make_oklch, clean_hex, to_oklch

MAX_VALUES = 40
# colour family -> (lightness, chroma, hue) of its central tone
FAMILIES = {
    'water': (0.62, 0.11, 238), 'vegetation': (0.62, 0.12, 142), 'agriculture': (0.86, 0.11, 100),
    'urban': (0.62, 0.10, 35), 'industry': (0.58, 0.09, 305), 'danger': (0.54, 0.17, 27),
    'warning': (0.78, 0.15, 68), 'safe': (0.70, 0.12, 150), 'energy': (0.80, 0.15, 85),
    'earth': (0.62, 0.08, 60), 'protected': (0.58, 0.10, 165), 'infrastructure': (0.55, 0.03, 260),
    'culture': (0.56, 0.10, 350), 'air': (0.72, 0.08, 215), 'neutral': (0.74, 0.01, 80),
    'scale': (0.52, 0.10, 268),   # an ordered scale with no particular meaning: a calm blue-violet ramp
}
_SCHEMA = {
    'type': 'object',
    'properties': {
        'theme': {'type': 'string'},
        'ordered': {'type': 'boolean'},
        'classes': {'type': 'array', 'items': {
            'type': 'object',
            'properties': {
                'value': {'type': 'string'},
                'family': {'type': 'string', 'enum': sorted(FAMILIES)},
                'rank': {'type': 'integer'},
                'uncertain': {'type': 'boolean'},
            },
            'required': ['value', 'family', 'rank', 'uncertain'], 'additionalProperties': False}},
    },
    'required': ['theme', 'ordered', 'classes'], 'additionalProperties': False,
}


def prompt_for(layer_name, field, values):
    sample = [str(v)[:60] for v in list(values)[:MAX_VALUES]]
    return ('You help a GIS cartographer colour a categorized map. For EACH value below give: '
            '"family", the colour family that fits its meaning (' + ', '.join(sorted(FAMILIES)) + '); '
            '"rank", its position when the values are levels of one scale (0 = lowest, least severe) and 0 '
            'otherwise; "uncertain" true only for states like potential, suspected, under review, unknown. '
            'Set "ordered" true only when the values are levels of one scale. "theme": what the map shows, in '
            'at most six words. Copy each value exactly. Do NOT invent values, thresholds or legal meanings. '
            'Respond only JSON.\n'
            'Layer: ' + str(layer_name)[:120] + '\nField: ' + str(field)[:60] + '\nValues: ' +
            json.dumps(sample, ensure_ascii=False))


def ask_local_llm(layer_name, field, values, *, post, model='llama3.2:3b', timeout=25):
    """The model's raw interpretation (validated by validate()). Raises when Ollama is not reachable."""
    if post is None:
        raise RuntimeError('No HTTP transport: call through the QGIS plugin.')
    if not model or len(model) > 70 or not all(c.isalnum() or c in '.-:_/' for c in model):
        raise ValueError('Invalid local model name.')
    payload = post('http://127.0.0.1:11434/api/generate',
                   {'model': model, 'stream': False, 'format': _SCHEMA,
                    'prompt': prompt_for(layer_name, field, values)}, timeout)
    return validate(json.loads(payload.get('response', '{}')), values)


def validate(answer, values):
    """Keep only what can be trusted: real values, known families, sane ranks.

    Returns {'theme', 'ordered', 'classes': {value: {'family', 'rank', 'uncertain'}}}.
    Values the model skipped or mangled are simply absent (drawn neutral)."""
    by_text = {str(v): v for v in values}
    out = {}
    for item in (answer or {}).get('classes') or []:
        if not isinstance(item, dict):
            continue
        value = by_text.get(str(item.get('value', '')))
        if value is None or str(value) in out:
            continue
        family = item.get('family') if item.get('family') in FAMILIES else 'neutral'
        try:
            rank = max(0, min(50, int(item.get('rank', 0))))
        except (TypeError, ValueError):
            rank = 0
        out[str(value)] = {'family': family, 'rank': rank, 'uncertain': bool(item.get('uncertain'))}
    ordered = bool((answer or {}).get('ordered')) and len({c['rank'] for c in out.values()}) >= 2
    theme = ' '.join(str((answer or {}).get('theme', '')).split())[:60]
    return {'theme': theme, 'ordered': ordered, 'classes': out}


def _mood(roles):
    try:
        _l, c, _h = to_oklch(clean_hex((roles or {}).get('accent') or '#C8644E'))
    except ValueError:
        return 1.0
    return max(0.8, min(1.08, c / 0.12)) if c > 0.02 else 0.85


def grey_cover(interpretation, roles):
    """Land cover on a palette of greys (its water is an exact grey, R = G = B): the classes stay grey too."""
    water = clean_hex((roles or {}).get('water') or '#4C9BC1')
    families = {c['family'] for c in (interpretation.get('classes') or {}).values()}
    return water[1:3] == water[3:5] == water[5:7] and bool(families) and families <= {'water', 'vegetation', 'agriculture', 'earth', 'neutral'}


def spare_greys(count):
    """Warm greys for the values nobody understood in a grey land cover."""
    return [_make_oklch((.84, .74, .90, .68, .79)[i % 5] - .015 * (i // 5), .012, 65) for i in range(count)]


def styles(interpretation, values, roles=None, areas=False):
    """{str(value): {'fill', 'stroke', 'dash'}} from a validated interpretation.

    areas: polygons fill large surfaces, so nominal colours are lighter and calmer there
    (lines and points keep the full tone they need to stand out)."""
    mood = _mood(roles)
    classes = interpretation.get('classes') or {}
    out = {}
    if interpretation.get('ordered'):
        # one ramp along the scale, in the hue of the most frequent family (warm for danger/warning)
        families = [c['family'] for c in classes.values()]
        family = max(set(families), key=families.count) if families else 'warning'
        ranks = sorted({c['rank'] for c in classes.values()})
        position = {r: i / max(1, len(ranks) - 1) for i, r in enumerate(ranks)}
        warm = family in ('danger', 'warning', 'urban', 'energy', 'earth')
        _L, C, H = FAMILIES[family]
        for text, info in classes.items():
            t = position[info['rank']]
            if warm:
                L, c, h = 0.93 - 0.46 * t, 0.075 + 0.105 * t, 95 - 72 * t
            else:
                L, c, h = 0.92 - 0.44 * t, 0.04 + C * t, H
            out[text] = _entry(L, c * mood, h, info['uncertain'])
        return out
    # nominal: each family keeps its hue; several values of one family step in lightness
    # on a palette of greys, land cover stays grey too: water exact, plants with a tip of green
    grey = grey_cover(interpretation, roles)
    seen = {}
    for value in values:
        info = classes.get(str(value))
        if info is None:
            continue
        L, C, H = FAMILIES[info['family']]
        n = seen.get(info['family'], 0)
        seen[info['family']] = n + 1
        step = (0, 0.10, -0.09, 0.18, -0.16, 0.05, -0.04)[n % 7]
        if areas:
            L, C, step = max(L, 0.77), C * 0.72, step * 0.6
        if grey:
            C = 0 if info['family'] == 'water' else min(C, 0.022)
        out[str(value)] = _entry(min(0.93, max(0.38, L + step)), C * mood, (H + 9 * (n // 7)) % 360,
                                 info['uncertain'])
    return out


def _entry(L, C, H, dash):
    fill = _make_oklch(L, C, H)
    return {'fill': fill, 'stroke': _make_oklch(max(0.2, L - 0.22), min(0.14, C * 0.9), H), 'dash': bool(dash)}
