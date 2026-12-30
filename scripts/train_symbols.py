"""The "which sign" task of the Assistant: from the name of a layer to the right sign of Symbol Studio.

A class is a concept ("landslide"), the geometry of the layer chooses the sign. It learns from the names written by hand
in six languages (symbol_names.py) and from real open-data titles (harvest_symbols.py), and is judged on real titles of
catalogues it never saw, labelled by hand (data/training/gold_symbols.jsonl).

    python scripts/train_symbols.py              # train this task alone and print the report on the 'dev' titles
    python scripts/train_symbols.py --sample     # draw the titles to label by hand, without any prediction
"""
import json
import math
import random
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'envirostyle_qgis'), str(Path(__file__).resolve().parent), str(ROOT)]
from envirostyle.assistant.assistant import read_layer  # noqa: E402
from envirostyle.assistant.features import tokens  # noqa: E402
from envirostyle.assistant.linear import SoftmaxModel  # noqa: E402
from envirostyle.assistant.role_words import themes  # noqa: E402
from symbol_names import CLASSES, CONCEPTS, NONE, WITHOUT, label_of, products, singulars  # noqa: E402

TITLES = ROOT / 'data' / 'training' / 'symbols.jsonl'
GOLD = ROOT / 'data' / 'training' / 'gold_symbols.jsonl'
VARIANTS = 7             # ways of writing each name of the lists
PER_SERIES = 3
PER_CLASS = 150          # real titles of one concept: a thousand schools must not drown forty seagrass meadows
SETTINGS = {'epochs': 4, 'lr': .3, 'l2': 1e-5, 'prune': .2}
THRESHOLD = .60
FIELDS = ['id', 'fid', 'name', 'nome', 'tipo', 'type', 'note', 'data', 'descr', 'codice', 'Shape_Area', 'Shape_Leng', 'fonte', 'source']
SIGNS = {concept: ids for concept, (ids, _names) in CONCEPTS.items()}


def features(name, geometry=None, fields=()):
    out = read_layer({'name': name, 'geometry': geometry, 'kind': 'vector', 'renderer': 'single', 'fields': list(fields)})
    # the geometry only chooses among the signs, afterwards; the rest says nothing about the subject
    return {k: v for k, v in out.items() if not k.startswith(('g:', 'k:', 'r:'))}


def written(rnd):
    from train_assistant import name_variants
    out = []
    for concept, (_ids, names) in CONCEPTS.items():
        for place, name in enumerate(names.split('|')):
            out += [(features(one), concept) for one in singulars(name, place)[:2] if place < 6]
            for i in range(VARIANTS):
                out.append((features(name if i == 0 else name_variants(rnd, name), fields=rnd.sample(FIELDS, rnd.randint(0, 4)) if i > 1 else ()), concept))
    for name in WITHOUT.split('|'):
        for i in range(3):
            out.append((features(name if i == 0 else name_variants(rnd, name)), NONE))
    for name, _geometry, concept in products():
        out += [(features(name), concept), (features(name_variants(rnd, name)), concept)]
    return out


def titles():
    """Real titles of the catalogues used for training: (features, concept)."""
    from train_assistant import REAL
    gold = [json.loads(line) for line in GOLD.open(encoding='utf-8')] if GOLD.exists() else []
    ids, known = {g['id'] for g in gold}, {series_of(g['text']) for g in gold}
    series, per_class, out, silent = {}, {}, [], []
    rows = [json.loads(line) for path in (TITLES, REAL) if path.exists() for line in path.open(encoding='utf-8')]
    rows.sort(key=lambda r: str(hash_of(r['id'] + r['text'])))
    seen = set()
    for row in rows:
        if row['id'] in seen or row['id'] in ids or aside(row) or series_of(row['text']) in known:
            continue
        seen.add(row['id'])
        for name in [row['text'], *(row.get('files') or ())[:1]]:
            start = (row['catalog'], ' '.join(tokens(name)[:3]))
            series[start] = series.get(start, 0) + 1
            if series[start] > PER_SERIES:
                continue
            concept = label_of(name)
            if concept is None:
                if not themes(name) and not rule_concepts(name):
                    silent.append((features(name), NONE))
                continue
            per_class[concept] = per_class.get(concept, 0) + 1
            if per_class[concept] <= (PER_CLASS * 4 if concept == NONE else PER_CLASS):
                out.append((features(name), concept))
    return out + silent[:1500]


def hash_of(text):
    import hashlib
    return hashlib.sha1(text.encode('utf-8')).hexdigest()   # nosec B324: a stable order, not security


def train(examples, rnd, epochs, lr, l2, prune):
    """The softmax of linear.py with its 160 classes as rows of numbers: a minute instead of eight.

    Only sums, products and math.exp: the same file on every computer."""
    index, names = {c: i for i, c in enumerate(CLASSES)}, {}
    data = [([names.setdefault(f, len(names)) for f in feats], np.array(list(feats.values()))[:, None], index[label]) for feats, label in examples]
    weights, bias = np.zeros((len(names), len(CLASSES))), np.zeros(len(CLASSES))
    for epoch in range(epochs):
        rnd.shuffle(data)
        rate = lr / (1 + epoch * .5)
        for which, values, right in data:
            rows = weights[which]
            z = bias + (rows * values).sum(axis=0)
            p = np.array([math.exp(a) for a in (z - z.max()).tolist()])
            grad = p / math.fsum(p.tolist())
            grad[right] -= 1
            told = np.abs(grad) >= 2e-3               # the classes that already know they are wrong are left alone
            bias -= rate * grad * told
            weights[which] = rows - rate * (grad * values + l2 * rows) * told
    model = SoftmaxModel(CLASSES, {f: {CLASSES[c]: float(weights[i][c]) for c in np.flatnonzero(weights[i])} for f, i in names.items()},
                         dict(zip(CLASSES, bias.tolist())))
    model.prune(threshold=prune, digits=1)
    return model


def train_symbol():
    rnd = random.Random(20261229)
    return train(written(rnd) + titles(), rnd, **SETTINGS)


def answer(model, name, geometry=None):
    """(concept, probability): among the concepts that have a sign for this geometry, when it is known."""
    z = model.scores(features(name, geometry))
    p = model.softmax({c: v for c, v in z.items() if c == NONE or geometry is None or geometry in SIGNS[c]})
    best = max(p, key=p.get)
    return best, p[best]


def report(model, split, threshold=THRESHOLD, show=False):
    """Against hand labels. The plugin asks the word lists first and the model where they are silent: 'together' is what a user gets."""
    rows = [g for g in map(json.loads, GOLD.open(encoding='utf-8')) if g['split'] == split]
    named = [g for g in rows if NONE not in g['labels']]
    said = {'lists': [], 'model': [], 'together': []}
    for g in rows:
        concept, p = answer(model, g['text'])
        model_says = {concept} if concept != NONE and p >= threshold else set()
        lists_say = rule_concepts(g['text'])
        said['lists'].append(lists_say)
        said['model'].append(model_says)
        said['together'].append(lists_say or model_says)
        if show and not (lists_say or model_says or {NONE}) & set(g['labels']):
            print(f"  {g['text'][:80]!r}: lists {sorted(lists_say)}, model {concept} {p:.2f}, by hand {g['labels']}")
    out = {'examples': len(rows), 'named': len(named)}
    for who, answers in said.items():
        spoken = sum(map(bool, answers))
        right = sum(bool(a & set(g['labels'])) for a, g in zip(answers, rows))
        found = sum(bool(a & set(g['labels'])) for a, g in zip(answers, rows) if NONE not in g['labels'])
        out[who] = {'found': round(found / len(named), 3), 'right_when_speaking': round(right / max(1, spoken), 3),
                    'accuracy': round(sum(bool((a or {NONE}) & set(g['labels'])) for a, g in zip(answers, rows)) / len(rows), 3)}
    return out


def rule_concepts(text):
    """What the word lists of Symbol Studio alone say, whatever the geometry."""
    from envirostyle_qgis.symbol_studio_core import recommend_symbol
    said = {(kind, r['id']) for kind in ('point', 'line', 'polygon') for r in [recommend_symbol(kind, text)] if r['confidence'] == 'context'}
    return {concept for concept, ids in SIGNS.items() if said & set(ids.items())}


# the catalogues kept aside for the other tasks are nearly all German: the exam of this one is in six languages
ASIDE = ('rndt', 'idee', 'codsi', 'data-gov-be', 'geoportal-lu', 'geoportal-ie', 'la-plateforme-de-donnees-luxembourgeoise')
WANTED = {'it': 80, 'es': 70, 'de': 70, 'fr': 60, 'en': 60, 'pt': 50}


def series_of(text):
    return ' '.join(tokens(text)[:4])


def aside(row):
    """Never learned from. Portugal has one catalogue only: there one series of titles in five is kept aside."""
    from train_assistant import held_out, test_row
    if row['catalog'] == 'dados-gov-pt':
        return held_out(series_of(row['text']))
    return row['catalog'] in ASIDE or test_row(row)


def sample():
    """Titles kept aside, taken in turn from the concepts searched, drawn before any model exists."""
    term_of = {n: c for c, (_i, names) in CONCEPTS.items() for n in names.split('|')}
    groups, begun = {}, set()
    for row in sorted((r for r in map(json.loads, TITLES.open(encoding='utf-8')) if aside(r)), key=lambda r: hash_of(r['id'])):
        if (row['lang'], series_of(row['text'])) not in begun:
            begun.add((row['lang'], series_of(row['text'])))
            groups.setdefault(row['lang'], {}).setdefault(term_of.get(row['found_by']), []).append(row)
    out = []
    for lang, count in WANTED.items():
        concepts = sorted(groups.get(lang, {}).values(), key=lambda g: hash_of(g[0]['id']))
        turns = [g[i] for i in range(max(map(len, concepts), default=0)) for g in concepts if i < len(g)]
        out += turns[:count]
    return out


if __name__ == '__main__':
    if '--sample' in sys.argv:
        for n, row in enumerate(sample()):
            print(json.dumps({'n': n, 'id': row['id'], 'lang': row['lang'], 'text': row['text']}, ensure_ascii=False))
    else:
        start = time.time()
        fitted = train_symbol()
        print(f'{time.time() - start:.0f} s,', len(json.dumps(fitted.to_dict())) // 1024, 'KB')
        for limit in (.4, .5, .6, .7):
            print(limit, report(fitted, 'dev', limit, show=limit == .4 and '--show' in sys.argv))
