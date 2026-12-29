"""What the user says, kept as lessons: "this layer is a cycle network", "by that phrase I meant warmer".

A lesson is a sentence one can read and forget, never a hidden change of numbers. The model on top of ours is built
again from the lessons each time, so forgetting one leaves no trace and a new version of the Assistant keeps them.

One correction holds for that name. A single word of it is learned only if our model never met it, or when a second
name with the same word is corrected the same way: one wrong layer called "strade" must not turn every road round.
"""
from __future__ import annotations

import re

from .features import layer_features, tokens
from .linear import SoftmaxModel
from .request_words import request_concepts, request_features
from .role_words import PARTS, norm, subject_name, themes

MAX_LESSONS = 300
SURE = .9
_EDITION = re.compile(r'\b(?:(?:19|20)\d\d|v\d+)\b')
# the meanings a request can be told to have: they need nothing but, at most, the subject already named
MEANINGS = ('warmer', 'cooler', 'muted', 'vivid', 'lighter', 'darker', 'readability', 'accessible', 'emphasize', 'deemphasize')


def layer_name(desc):
    """The name without its year: "sentieri_2023" and "sentieri 2024" are one layer; "zona_7" and "zona_8" are not."""
    name = norm(desc.get('name') or '')
    return ' '.join(_EDITION.sub(' ', name).split()) or name


def key_of(lesson):
    if lesson.get('what') == 'request':
        return 'request:' + norm(lesson.get('text') or '')
    return f"layer:{lesson.get('geometry')}:{layer_name(lesson)}"


def clean(rows):
    """Lessons read from a file: only well formed ones, the last word on each name, no more than MAX_LESSONS."""
    out = {}
    for row in rows if isinstance(rows, (list, tuple)) else ():
        if not isinstance(row, dict):
            continue
        good = (isinstance(row.get('text'), str) and row.get('intent') in MEANINGS if row.get('what') == 'request' else
                row.get('what') == 'layer' and isinstance(row.get('name'), str) and (row.get('role') or row.get('part')))
        if good:
            key = key_of(row)
            out.pop(key, None)
            out[key] = dict(row)
    return list(out.values())[-MAX_LESSONS:]


def layer_lesson(desc, role=None, part=None, kind=None):
    """Names and geometry only: no value, coordinate or path."""
    return {'what': 'layer', 'name': str(desc.get('name') or '')[:160], 'geometry': desc.get('geometry'),
            'fields': [str(f)[:60] for f in (desc.get('fields') or ())][:12], 'role': role, 'part': part, 'kind': kind}


def request_lesson(text, intent):
    return {'what': 'request', 'text': ' '.join(str(text).split())[:200], 'intent': intent}


def marks(lesson_or_desc):
    """The feature only this name has."""
    return {'x:' + key_of(lesson_or_desc): 1.0}


def _words(lesson):
    """The words of a name that say what it is about, or, when none does, all of them."""
    if lesson['what'] == 'request':
        return [w for w in tokens(lesson['text'], 40) if len(w) > 3 and not request_concepts(w)]
    words = [w for w in tokens(subject_name(lesson['name'], lesson.get('geometry'))) if len(w) > 2]
    return [w for w in words if themes(w) or themes(w, PARTS)] or words


def _teach(model, base, features, hints, label):
    """Move only the hints, and only until the answer is the one that was given."""
    start = base.scores(features)
    for _step in range(200):
        z = dict(start)
        for cls, value in model.scores(hints).items():
            z[cls] = z.get(cls, 0.0) + value
        p = model.softmax({cls: z.get(cls, 0.0) for cls in model.classes})
        if p[label] >= SURE:
            return
        for cls in model.classes:
            step = .8 * ((cls == label) - p[cls])
            for name, value in hints.items():
                row = model.weights.setdefault(name, {})
                row[cls] = row.get(cls, 0.0) + step * value


def build(lessons, bases):
    """{'role' | 'part' | 'intent': small model on top of ours}. bases: our models, by task."""
    out = {}
    for task, base in bases.items():
        rows = [(r, r.get(task)) for r in lessons if r.get(task) in base.classes and (r['what'] == 'request') == (task == 'intent')]
        if not rows:
            continue
        model = out[task] = SoftmaxModel(base.classes)
        prefix = 'w:' if task == 'intent' else 'n:'
        met = {}
        for row, label in rows:
            for word in set(_words(row)):
                met.setdefault((word, label), set()).add(key_of(row))
        for row, label in rows:
            features = (request_features(row['text']) if task == 'intent' else
                        layer_features({**row, 'name': subject_name(row['name'], row.get('geometry'))}))
            words = {prefix + w: 1.0 for w in _words(row) if prefix + w not in base.weights or len(met[w, label]) > 1}
            if words:                       # a word worth learning must be enough by itself, in other names too
                _teach(model, base, features, words, label)
            _teach(model, base, features, {**words, **marks(row)}, label)
    return out
