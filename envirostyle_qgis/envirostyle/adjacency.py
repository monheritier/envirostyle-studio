"""Adjacency-aware colour checks and assignment (pure Python, no QGIS).

Colour pairs only matter where they actually meet on the map. Given an
adjacency graph between categories (or layers/roles), this module:

* ``audit_pairs``      checks only pairs that really touch, under normal vision
                        and approximate protan/deutan/tritan simulation;
* ``assign_colors``    assigns colours from a candidate pool so that adjacent
                        categories are as distinguishable as possible for the
                        *worst* of the four vision types (a deterministic
                        DSatur-style greedy pass followed by local search).

Edges are ``{(a, b): weight}`` where weight is e.g. shared boundary length.
Distances are Oklab Euclidean distances: ~0.02 is barely noticeable,
<0.04 is critical for adjacent areas, >=0.08 is comfortable.
"""
from __future__ import annotations

from functools import lru_cache
import math

from .matching import clean_hex, contrast_ratio, distance, to_oklch, _make_oklch
from .accessibility import _simulated_rgb

VISIONS = ('normal', 'protan', 'deutan', 'tritan')
CRITICAL = 0.04
COMFORTABLE = 0.08


@lru_cache(maxsize=8192)
def _sim(hex_code, vision):
    return hex_code if vision == 'normal' else _simulated_rgb(hex_code, vision)


@lru_cache(maxsize=65536)
def _pair(a, b):
    """(worst distance, vision that produces it, per-vision dict)."""
    values = {v: distance(_sim(a, v), _sim(b, v)) for v in VISIONS}
    vision = min(values, key=values.get)
    return values[vision], vision, values


def worst_distance(a, b):
    return _pair(clean_hex(a), clean_hex(b))[0]


def normalize_edges(edges):
    """Undirected, self-loop free, summed weights; keys sorted (a, b)."""
    out = {}
    for (a, b), w in dict(edges).items():
        if a == b:
            continue
        key = tuple(sorted((str(a), str(b))))
        out[key] = out.get(key, 0.0) + float(w or 0.0)
    return out


def audit_pairs(colors, edges, *, critical=CRITICAL, comfortable=COMFORTABLE):
    """Check colour separability on *real* adjacencies only.

    ``colors``: {category: HEX}. Returns a list sorted from worst to best.
    Status: 'critical' (< critical), 'review' (< comfortable), 'ok'.
    """
    colors = {str(k): clean_hex(v) for k, v in colors.items()}
    rows = []
    total = sum(normalize_edges(edges).values()) or 1.0
    for (a, b), w in normalize_edges(edges).items():
        if a not in colors or b not in colors:
            continue
        d, vision, per = _pair(colors[a], colors[b])
        status = 'critical' if d < critical else 'review' if d < comfortable else 'ok'
        rows.append({'a': a, 'b': b, 'color_a': colors[a], 'color_b': colors[b],
                     'weight': w, 'share': w / total, 'worst_distance': round(d, 4),
                     'worst_vision': vision,
                     'per_vision': {k: round(v, 4) for k, v in per.items()},
                     'contrast': round(contrast_ratio(colors[a], colors[b]), 2),
                     'status': status})
    rows.sort(key=lambda r: (r['worst_distance'], -r['weight']))
    return rows


def summary(rows):
    counts = {s: sum(r['status'] == s for r in rows) for s in ('critical', 'review', 'ok')}
    worst = rows[0]['worst_distance'] if rows else None
    return {'pairs': len(rows), **counts, 'worst_distance': worst}


def expand_candidates(seeds, *, minimum=12, steps=(0.0, 0.08, -0.08, 0.14, -0.16, 0.20),
                      min_gap=0.035, background=None, min_lightness=0.0, avoid=()):
    """Build a candidate pool from palette colours plus lightness variations.

    Hue families from the palette are kept; extra candidates only change
    Oklch lightness (and slightly chroma), so the result still "belongs" to
    the palette. Candidates too close to the background are dropped.
    """
    seeds = [clean_hex(s) for s in seeds if s]
    pool = []

    avoid = [clean_hex(a) for a in avoid if a]

    def add(color):
        if background and distance(color, background) < min_gap:
            return
        if to_oklch(color)[0] < min_lightness:
            return
        if any(distance(color, a) < 0.09 for a in avoid):
            return
        if all(distance(color, p) >= min_gap for p in pool):
            pool.append(color)

    for s in seeds:
        add(s)
    for step in steps[1:]:
        if len(pool) >= max(minimum, len(seeds)) and step != steps[1]:
            break
        for s in seeds:
            l, c, h = to_oklch(s)
            add(_make_oklch(max(.25, min(.97, l + step)), c * (1.1 if step < 0 else .9), h))
    return pool


def semantic_fixed(categories, roles):
    """Pin recognisable categories to their palette role (first match only).

    Water categories get the water colour and green spaces the green colour,
    so a recolouring never paints a park blue or a river brown.
    """
    from .core import detect_role
    family = {'water': 'water', 'parks': 'green', 'open_space': 'green',
              'sports_grounds': 'green'}
    fixed, used = {}, set()
    for cat in categories:
        role = family.get(detect_role(str(cat), partial=True))
        if role and role in roles and role not in used:
            fixed[str(cat)] = clean_hex(roles[role])
            used.add(role)
    return fixed


def _score(assign, edges):
    """(min worst distance over edges, weighted mean of log distance)."""
    if not edges:
        return (math.inf, 0.0)
    mins = math.inf
    acc = 0.0
    wsum = 0.0
    for (a, b), w in edges.items():
        d = _pair(assign[a], assign[b])[0]
        mins = min(mins, d)
        ww = w if w > 0 else 1e-6
        acc += ww * math.log(d + 1e-4)
        wsum += ww
    return (round(mins, 6), acc / wsum)


def assign_colors(categories, edges, candidates, *, fixed=None, iterations=400):
    """Assign one colour per category maximising worst-case separability.

    ``fixed`` maps categories whose colour must not change (e.g. semantic
    roles such as water). Colours may be reused only between categories that
    never touch, and only when the pool is smaller than the category count.
    Deterministic: same input -> same output.
    """
    cats = [str(c) for c in dict.fromkeys(categories)]
    edges = {k: v for k, v in normalize_edges(edges).items() if k[0] in cats and k[1] in cats}
    fixed = {str(k): clean_hex(v) for k, v in (fixed or {}).items() if str(k) in cats}
    pool = [clean_hex(c) for c in dict.fromkeys(candidates)]
    if not pool and len(fixed) < len(cats):
        raise ValueError('Serve almeno un colore candidato.')
    neigh = {c: {} for c in cats}
    for (a, b), w in edges.items():
        neigh[a][b] = w
        neigh[b][a] = w
    assign = dict(fixed)
    order = sorted((c for c in cats if c not in fixed),
                   key=lambda c: (-sum(neigh[c].values()), -len(neigh[c]), c))
    while order:
        # DSatur: next is the category with most already-coloured neighbours
        order.sort(key=lambda c: (-sum(1 for n in neigh[c] if n in assign),
                                  -sum(neigh[c].values()), c))
        cat = order.pop(0)
        used = set(assign.values())
        best, best_key = None, None
        for color in pool:
            near = [_pair(color, assign[n])[0] for n in neigh[cat] if n in assign]
            worst = min(near) if near else 1.0
            # prefer unused colours while the pool lasts, then the best worst-case
            key = (color not in used or len(used) >= len(pool), worst)
            if best_key is None or key > best_key:
                best, best_key = color, key
        assign[cat] = best
    # local search: try recolouring the endpoints of the weakest edge
    score = _score(assign, edges)
    free = [c for c in cats if c not in fixed]
    for _ in range(iterations if edges and free else 0):
        weakest = min(edges, key=lambda e: (_pair(assign[e[0]], assign[e[1]])[0], -edges[e]))
        improved = False
        for cat in (c for c in weakest if c in free):
            for color in pool:
                if color == assign[cat]:
                    continue
                trial = dict(assign)
                trial[cat] = color
                swap = next((o for o in free if o != cat and assign[o] == color), None)
                if swap is not None:
                    trial[swap] = assign[cat]
                s = _score(trial, edges)
                if s > score:
                    assign, score, improved = trial, s, True
                    break
            if improved:
                break
        if not improved:
            break
    rows = audit_pairs(assign, edges)
    return {'colors': assign, 'audit': rows, 'summary': summary(rows),
            'pool_size': len(pool), 'fixed': sorted(fixed)}


def drop_water_like(colors, water_hex, *, keep_min=0, band=40, chroma=0.035):
    """Remove saturated tones in the water hue band (so land never reads as
    water). Returns the input unchanged if fewer than ``keep_min`` remain."""
    if not water_hex:
        return list(colors)
    _, _, wh = to_oklch(water_hex)

    def water_like(c):
        _, ch, h = to_oklch(c)
        return ch > chroma and abs(((h - wh) + 180) % 360 - 180) < band
    kept = [c for c in colors if not water_like(c)]
    return kept if len(kept) >= keep_min else list(colors)
