"""Features the EnviroStyle Assistant reads: names, fields, geometry, renderer.

Only structure is used, never coordinates or attribute values, except up to
20 class values for the data-nature task. Character 3-grams let the model
recognise names it never saw (other languages, abbreviations, typos).
"""
from __future__ import annotations

import re
import unicodedata

from .role_words import GOALS, MEASURES, PARTS, themes

_SPLIT = re.compile(r'[^a-z0-9]+')
_CAMEL = re.compile(r'(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z]{2})')
_GERMAN = (('ä', 'ae'), ('ö', 'oe'), ('ü', 'ue'), ('Ä', 'Ae'), ('Ö', 'Oe'), ('Ü', 'Ue'), ('ß', 'ss'))


def tokens(text, limit=12):
    text = _CAMEL.sub(' ', str(text or ''))
    for src, dst in _GERMAN:   # Gewässer and Gewaesser must read the same
        text = text.replace(src, dst)
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode().lower()
    return [t for t in _SPLIT.split(text) if t and not t.isdigit()][:limit]


def _grams(token, n=3):
    padded = f'^{token}$'
    return {padded[i:i + n] for i in range(max(1, len(padded) - n + 1))}


def _add(out, key, value=1.0):
    out[key] = out.get(key, 0.0) + value


def layer_features(desc):
    """desc: describe_layer() dict (name, geometry, kind, renderer, fields)."""
    out = {}
    name_tokens = tokens(desc.get('name'))
    for tok in name_tokens:
        _add(out, 'n:' + tok)
        for g in _grams(tok):
            _add(out, 'c:' + g, .3)
        if len(tok) > 5:
            _add(out, 'p:' + tok[:5], .5)       # stem: ferrovia, ferroviario
        letters = tok.strip('0123456789')
        if len(letters) > 1 and letters != tok:  # Com01012024, VG250, gew01: the year or the sheet is not the subject
            _add(out, 'n:' + letters, .7)
    _themes(out, desc.get('name'), 't', 1.0)
    for field in (desc.get('fields') or ())[:40]:
        for tok in tokens(field, 4):
            _add(out, 'f:' + tok, .5)
            for g in _grams(tok):
                _add(out, 'fc:' + g, .1)
        _themes(out, field, 'ft', .5)
    for value in (desc.get('values') or ())[:30]:      # what the attribute table says the features are
        for tok in tokens(value, 3):
            _add(out, 'v:' + tok, .35)
        _themes(out, value, 'tv', .15)
    _add(out, 'g:' + str(desc.get('geometry') or 'other'))
    _add(out, 'k:' + str(desc.get('kind') or 'other'))
    _add(out, 'r:' + str(desc.get('renderer') or 'other'))
    _add(out, 'bias')
    return out


def _themes(out, text, key, weight):
    """The subjects a text names, from the lists in six languages: one more hint, not a verdict."""
    found = sorted(themes(text) | themes(text, MEASURES)) + sorted('part ' + p for p in themes(text, PARTS))
    for theme in found:
        _add(out, f'{key}:{theme}', weight)
    if key == 't':
        for i, a in enumerate(found):
            for b in found[i + 1:]:
                _add(out, f'tt:{a}+{b}', .5)
        if not found:
            _add(out, 't:none', .5)


def nature_features(facts):
    """facts: adjacency_qgis.layer_descriptor() dict (name, renderer, class_field, values)."""
    out = layer_features({'name': facts.get('name'), 'geometry': facts.get('geometry'),
                          'renderer': facts.get('renderer'), 'fields': facts.get('fields')})
    for tok in tokens(facts.get('class_field'), 4):
        _add(out, 'cf:' + tok)
    values = [str(v) for v in (facts.get('values') or [])][:20]
    numeric = sum(_is_number(v) for v in values)
    if values:
        _add(out, 'vnum', numeric / len(values))
        _add(out, 'vcount:' + ('few' if len(values) <= 5 else 'some' if len(values) <= 12 else 'many'))
    for v in values:
        for tok in tokens(v, 3):
            _add(out, 'v:' + tok, .4)
    return out


def map_features(descs, roles):
    """Whole-map features for the goal and palette tasks: which roles and words appear."""
    out = {'bias': 1.0}
    for desc, role in zip(descs, roles):
        if role:
            _add(out, 'role:' + role, .5)
        for tok in tokens(desc.get('name'), 6):
            _add(out, 'n:' + tok, .3)
        for goal in themes(desc.get('name'), GOALS):
            _add(out, 'gw:' + goal, 1.0)
    share = max(1, len(descs)) ** .5             # a map of twenty layers must not shout
    return {key: value if key == 'bias' else value / share for key, value in out.items()}


def _is_number(value):
    try:
        float(str(value).replace(',', '.'))
        return True
    except ValueError:
        return False


def text_features(text):
    """A written request: words, word pairs and character 3-grams (typos, inflections, six languages)."""
    out = {}
    words = tokens(text, 40)
    for i, word in enumerate(words):
        _add(out, 'w:' + word)
        if len(word) > 4:
            _add(out, 'p:' + word[:5], .5)     # stem: evidenzia/evidenziare, marked/marking
        for g in _grams(word):
            _add(out, 'tc:' + g, .15)
        if i:
            _add(out, 'b:' + words[i - 1] + '_' + word, .5)
    _add(out, 'bias')
    return out
