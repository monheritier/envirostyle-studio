"""Colour individual polygons so that neighbours stay distinguishable.

Successor of the classic "colour a map so neighbours differ" problem, with
three differences:

* colours come from a palette and are compared in Oklab, under typical
  vision AND approximate protan/deutan/tritan simulation (worst case);
* the pool of k colours is chosen to maximise the minimum pairwise
  worst-case distance (greedy max-min dispersion);
* the result is always reported honestly: same-colour neighbours
  (conflicts), the weakest neighbouring pair, colours used.

Algorithm: DSatur with a lazy heap (O(E log V)), choosing for each node the
colour that maximises the minimum distance to already-coloured neighbours,
then local improvement passes on the weakest edges. Pure Python, no QGIS.
"""
from __future__ import annotations

import heapq
from itertools import combinations

from .adjacency import _pair, expand_candidates
from .matching import clean_hex, to_oklch


def choose_pool(candidates, k, *, background=None, min_lightness=0.0):
    """Pick k colours maximising the minimum worst-case pairwise distance."""
    cands = [clean_hex(c) for c in dict.fromkeys(candidates)]
    cands = [c for c in cands if to_oklch(c)[0] >= min_lightness] or cands
    if len(cands) <= k:
        return cands
    # start from the most "central-lightness" colour for stable results
    start = max(cands, key=lambda c: (min((_pair(c, o)[0] for o in cands if o != c), default=0), c))
    pool = [start]
    while len(pool) < k:
        best = max((c for c in cands if c not in pool),
                   key=lambda c: (min(_pair(c, p)[0] for p in pool), c))
        pool.append(best)
    return pool


INTENSITY = {'tenue': 0.62, 'medio': 0.48, 'deciso': 0.34}


def pool_from_palette(entry, k=6, *, include_water=False, intensity='tenue'):
    """Pool of k colours from a vocabulary entry.

    ``intensity`` sets the lightness floor: 'tenue' keeps a quiet basemap,
    'deciso' allows darker tones and therefore larger colour distances.
    """
    floor = INTENSITY.get(intensity, INTENSITY['tenue'])
    roles = entry['map_roles']
    seeds = [s['hex'] for s in entry.get('swatches', [])] + \
        [v for r, v in roles.items() if r not in ('background', 'roads') and (include_water or r != 'water')]
    if not include_water and 'water' in roles:
        seeds = [s for s in seeds if clean_hex(s) != clean_hex(roles['water'])]
    avoid = () if include_water else [roles['water']]
    steps = (0.0, 0.08, -0.08, 0.14, -0.16, 0.20, -0.24, -0.32)
    cands = expand_candidates(seeds, minimum=max(16, 4 * k), background=roles.get('background'),
                              min_lightness=floor, avoid=avoid, steps=steps)
    if len(cands) < k:
        cands = expand_candidates(seeds, minimum=max(16, 4 * k), background=roles.get('background'),
                                  min_lightness=max(0.25, floor - 0.15), avoid=avoid, steps=steps)
    if not include_water and 'water' in roles:
        # polygons must not read as water: drop saturated tones in the water hue band
        from .adjacency import drop_water_like
        cands = drop_water_like(cands, roles['water'], keep_min=k)
    return choose_pool(cands, k)


def _matrix(pool):
    n = len(pool)
    m = [[0.0] * n for _ in range(n)]
    for i, j in combinations(range(n), 2):
        m[i][j] = m[j][i] = _pair(pool[i], pool[j])[0]
    return m


def color_graph(nodes, edges, pool, *, passes=6):
    """Assign an index into ``pool`` to every node.

    ``edges``: iterable of (a, b) node pairs (undirected). Returns dict with
    ``assignment`` {node: index}, ``colors`` {node: HEX}, and a ``report``.
    """
    pool = [clean_hex(c) for c in pool]
    k = len(pool)
    if k < 2:
        raise ValueError('Servono almeno 2 colori.')
    nodes = list(dict.fromkeys(nodes))
    neigh = {n: set() for n in nodes}
    for a, b in edges:
        if a == b or a not in neigh or b not in neigh:
            continue
        neigh[a].add(b)
        neigh[b].add(a)
    dist = _matrix(pool)
    assign = {}
    sat = {n: set() for n in nodes}
    heap = [(0, -len(neigh[n]), i, n) for i, n in enumerate(nodes)]
    heapq.heapify(heap)
    order_index = {n: i for i, n in enumerate(nodes)}
    usage = [0] * k

    def best_color(node):
        best, best_key = 0, None
        for c in range(k):
            near = [dist[c][assign[m]] if assign[m] != c else -1.0 for m in neigh[node] if m in assign]
            worst = min(near) if near else 9.0
            key = (worst, -usage[c], -c)   # then balance colour usage
            if best_key is None or key > best_key:
                best, best_key = c, key
        return best

    while heap:
        negsat, _, _, node = heapq.heappop(heap)
        if node in assign or -negsat != len(sat[node]):
            continue  # stale heap entry
        c = best_color(node)
        assign[node] = c
        usage[c] += 1
        for m in neigh[node]:
            if m not in assign and c not in sat[m]:
                sat[m].add(c)
                heapq.heappush(heap, (-len(sat[m]), -len(neigh[m]), order_index[m], m))

    def n_conflicts(a):
        return sum(1 for n in nodes for m in neigh[n] if a[n] == a[m]) // 2

    if n_conflicts(assign):
        alt = kempe_color(nodes, neigh, k, dist)
        if n_conflicts(alt) < n_conflicts(assign):
            assign.clear()
            assign.update(alt)
    if any(assign[n] == assign[m] for n in nodes for m in neigh[n]):
        repair_conflicts(assign, neigh, k, order_index, time_limit=4.0)
        usage = [sum(1 for v in assign.values() if v == c) for c in range(k)]

    def local_worst(node, c):
        return min((dist[c][assign[m]] if assign[m] != c else -1.0 for m in neigh[node]), default=9.0)

    # local improvement: revisit nodes on the weakest edges
    for _ in range(passes):
        weak = sorted({n for n in nodes for m in neigh[n]
                       if (dist[assign[n]][assign[m]] if assign[n] != assign[m] else -1.0) < 0.06},
                      key=lambda n: order_index[n])
        if not weak:
            break
        changed = 0
        for node in weak:
            cur = assign[node]
            cur_w = local_worst(node, cur)
            best_c, best_w = cur, cur_w
            for c in range(k):
                if c != cur:
                    w = local_worst(node, c)
                    if w > best_w + 1e-9:
                        best_c, best_w = c, w
            if best_c != cur:
                usage[cur] -= 1
                usage[best_c] += 1
                assign[node] = best_c
                changed += 1
        if not changed:
            break
    return {'assignment': assign, 'colors': {n: pool[c] for n, c in assign.items()},
            'pool': pool, 'report': report(assign, neigh, pool, dist)}


def _component(start, a, b, assign, neigh):
    """Nodes reachable from ``start`` using only colours a and b."""
    seen = {start}
    stack = [start]
    while stack:
        n = stack.pop()
        for m in neigh[n]:
            if m not in seen and assign.get(m) in (a, b):
                seen.add(m)
                stack.append(m)
    return seen


def smallest_last_order(nodes, neigh):
    """Degeneracy ordering (bucket queue, O(V + E)); colour in reverse."""
    deg = {n: len(neigh[n]) for n in nodes}
    maxd = max(deg.values(), default=0)
    buckets = [set() for _ in range(maxd + 1)]
    for n in nodes:
        buckets[deg[n]].add(n)
    removed, order, d = set(), [], 0
    for _ in range(len(nodes)):
        d = max(0, d - 1)
        while not buckets[d]:
            d += 1
        n = min(buckets[d], key=repr) if len(buckets[d]) < 8 else buckets[d].pop()
        buckets[d].discard(n)
        removed.add(n)
        order.append(n)
        for m in neigh[n]:
            if m not in removed:
                buckets[deg[m]].discard(m)
                deg[m] -= 1
                buckets[deg[m]].add(m)
    return order[::-1]


def kempe_color(nodes, neigh, k, dist):
    """Colour in smallest-last order; when a node sees all k colours, free
    one with a Kempe-chain interchange (classic planar-map technique)."""
    assign = {}
    for v in smallest_last_order(nodes, neigh):
        used = {assign[m] for m in neigh[v] if m in assign}
        free = [c for c in range(k) if c not in used]
        if free:
            coloured = [assign[m] for m in neigh[v] if m in assign]
            assign[v] = max(free, key=lambda c: (min((dist[c][x] for x in coloured), default=9.0), -c))
            continue
        placed = False
        for a in range(k):
            for b in range(a + 1, k):
                for x, y in ((a, b), (b, a)):
                    nx = [m for m in neigh[v] if assign.get(m) == x]
                    ny = {m for m in neigh[v] if assign.get(m) == y}
                    comp = set()
                    for u in nx:
                        if u not in comp:
                            comp |= _component(u, x, y, assign, neigh)
                        if comp & ny:
                            break
                    if comp & ny:
                        continue
                    for n in comp:
                        assign[n] = y if assign[n] == x else x
                    assign[v] = x
                    placed = True
                    break
                if placed:
                    break
            if placed:
                break
        if not placed:   # non-planar corner case: least conflicting colour
            assign[v] = min(range(k), key=lambda c: sum(1 for m in neigh[v] if assign.get(m) == c))
    return assign


def kempe_repair(assign, neigh, k, order_index, rounds=4):
    """Resolve same-colour neighbours with Kempe-chain interchanges.

    For a conflicting node v, if some colour is free among its neighbours it
    takes it; otherwise for a colour pair (a, b) the (a,b)-components holding
    v's a-neighbours are swapped when they reach none of v's b-neighbours,
    which frees colour a for v. This is the classic planar-map technique.
    """
    for _ in range(rounds):
        bad = sorted({n for n in assign for m in neigh[n] if assign[n] == assign[m]},
                     key=order_index.get)
        if not bad:
            return 0
        for v in bad:
            if not any(assign[v] == assign[m] for m in neigh[v]):
                continue
            used = {assign[m] for m in neigh[v]}
            free = [c for c in range(k) if c not in used]
            if free:
                assign[v] = free[0]
                continue
            done = False
            for a in range(k):
                for b in range(k):
                    if a == b:
                        continue
                    na = [m for m in neigh[v] if assign[m] == a]
                    nb = {m for m in neigh[v] if assign[m] == b}
                    comp = set()
                    for u in na:
                        if u not in comp:
                            comp |= _component(u, a, b, assign, neigh)
                    if comp & nb or v in comp:
                        continue
                    for n in comp:
                        assign[n] = b if assign[n] == a else a
                    assign[v] = a
                    done = True
                    break
                if done:
                    break
    return sum(1 for n in assign for m in neigh[n] if assign[n] == assign[m]) // 2


class _Xorshift:
    """Tiny deterministic generator for tie-breaking (reproducible results;
    no security role, so the stdlib ``random`` module is not needed)."""

    def __init__(self, seed):
        self.state = (int(seed) * 2654435761 + 1) & 0xFFFFFFFF or 1

    def _next(self):
        x = self.state
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        self.state = x
        return x

    def random(self):
        return self._next() / 0x100000000

    def randrange(self, n):
        return self._next() % n

    def randint(self, a, b):
        return a + self._next() % (b - a + 1)

    def choice(self, seq):
        return seq[self._next() % len(seq)]


def repair_conflicts(assign, neigh, k, order_index, *, max_iter=None, seed=7, time_limit=None):
    """Tabucol: min-conflicts tabu search. Modifies ``assign`` in place.

    Used only when the greedy pass leaves same-colour neighbours (typically
    with very few colours, e.g. 4 on dense planar maps). Deterministic.
    """
    rnd = _Xorshift(seed)
    nodes = list(assign)
    max_iter = max_iter or max(20000, 40 * len(nodes))
    gamma = {n: [0] * k for n in nodes}
    for n in nodes:
        for m in neigh[n]:
            gamma[n][assign[m]] += 1
    conflicting = {n for n in nodes if gamma[n][assign[n]] > 0}
    f = sum(gamma[n][assign[n]] for n in nodes) // 2
    best_f, best = f, dict(assign)
    tabu = {}
    import time
    deadline = time.monotonic() + time_limit if time_limit else None
    for it in range(max_iter):
        if f == 0 or (deadline and it % 64 == 0 and time.monotonic() > deadline):
            break
        move, move_delta = None, None
        for n in sorted(conflicting, key=order_index.get):
            cur = assign[n]
            for c in range(k):
                if c == cur:
                    continue
                delta = gamma[n][c] - gamma[n][cur]
                if tabu.get((n, c), -1) > it and f + delta >= best_f:
                    continue  # tabu, unless it beats the best (aspiration)
                if move_delta is None or delta < move_delta or (delta == move_delta and rnd.random() < .3):
                    move, move_delta = (n, c), delta
        if move is None:
            n = rnd.choice(sorted(conflicting, key=order_index.get))
            move, move_delta = (n, rnd.randrange(k)), 0
        n, c = move
        old = assign[n]
        if c == old:
            continue
        assign[n] = c
        f += move_delta
        tabu[(n, old)] = it + int(0.6 * len(conflicting)) + rnd.randint(1, 10)
        for m in neigh[n]:
            gamma[m][old] -= 1
            gamma[m][c] += 1
            if gamma[m][assign[m]] > 0:
                conflicting.add(m)
            else:
                conflicting.discard(m)
        if gamma[n][c] > 0:
            conflicting.add(n)
        else:
            conflicting.discard(n)
        if f < best_f:
            best_f, best = f, dict(assign)
    if best_f < f:
        assign.update(best)
    return best_f


def report(assign, neigh, pool, dist=None):
    dist = dist or _matrix(pool)
    conflicts = 0
    worst = None
    worst_pair = None
    edges = 0
    seen = set()
    for n, ms in neigh.items():
        for m in ms:
            key = (n, m) if repr(n) < repr(m) else (m, n)
            if key in seen:
                continue
            seen.add(key)
            edges += 1
            a, b = assign[n], assign[m]
            if a == b:
                conflicts += 1
                d = 0.0
            else:
                d = dist[a][b]
            if worst is None or d < worst:
                worst, worst_pair = d, key
    used = sorted(set(assign.values()))
    counts = {pool[c]: sum(1 for v in assign.values() if v == c) for c in used}
    pool_min = min((dist[i][j] for i, j in combinations(range(len(pool)), 2)), default=None)
    return {'nodes': len(assign), 'edges': edges, 'conflicts': conflicts,
            'worst_distance': round(worst, 4) if worst is not None else None,
            'worst_pair': worst_pair, 'colors_used': len(used), 'counts': counts,
            'pool_min_distance': round(pool_min, 4) if pool_min is not None else None,
            'max_degree': max((len(v) for v in neigh.values()), default=0)}
