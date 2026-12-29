"""EnviroStyle Map Critic: judges the map as it is drawn, not only its settings (pure Python).

The QGIS side renders the map at three scales (current view, zoomed out, zoomed
in) into small images and collects label boxes; this module looks at the pixels
and reports what a reader would notice:

* areas that touch and look almost the same, also for colour-blind readers;
* lines (roads, rivers, boundaries) that fade into the areas they cross;
* a map too dense when zoomed out;
* labels on a background they cannot be read on, or that find no room;
* a drawing order that hides lines or points under opaque areas.

Every finding names the layers, explains why and carries one correction that
only touches style (colour, label halo, text size, visibility scale, drawing
order): never classes, values, geometries or CRS. Corrections are previewed on
clones and applied with the rest of the proposal, so Undo takes them back too.

An image is (width, height, pixels) with pixels in BGRA byte order, as QImage
Format_ARGB32 stores them on little-endian machines.
"""
from __future__ import annotations

import math
from collections import Counter

from .accessibility import _simulated_rgb
from .high_contrast import darken_to_contrast
from .matching import _make_oklch, _oklab, clean_hex, contrast_ratio, to_oklch

AREA_MIN_SHARE = .015          # a colour must cover 1.5% of the view to count as an area
SIMILAR_AREAS = .035           # Oklab distance below which touching areas read as one
SAME_COLOUR = .008             # below this it is the same colour (anti-aliasing, not two areas)
LINE_MIN_CONTRAST = 3.0
LABEL_MIN_CONTRAST = 4.5
EDGE_STEP = .08                # Oklab jump that counts as an edge
CLUTTER_EDGES = .28            # share of edge pixels that makes a view too busy
UNPLACED_SHARE = .25
SEVERITY_ORDER = {'high': 0, 'medium': 1, 'low': 2}

TEXTS = {
    'area_similar': 'Le aree di «{a}» e «{b}» si toccano e sembrano dello stesso colore{cvd}.',
    'area_similar_cvd': ' per chi ha una visione dei colori {vision}',
    'line_faint': 'Le linee di «{layer}» si confondono con le aree che attraversano (contrasto {ratio}:1, ne serve almeno 3:1).',
    'clutter': 'Allontanando la vista la mappa diventa troppo fitta: «{layer}» copre la vista con {count} elementi.',
    'label_faint': 'Le etichette di «{layer}» si leggono male sul fondo (contrasto {ratio}:1, ne serve almeno 4,5:1).',
    'label_unplaced': 'Il {share} delle etichette di «{layer}» non trova posto e non viene mostrato.',
    'hidden_order': '«{over}» è disegnato sopra «{under}» e lo nasconde.',
    'balance_loud_dominant': 'Il colore dominante («{layer}», {share} della vista) è molto saturo: stanca l’occhio e toglie forza agli accenti.',
    'balance_heavy_accent': 'L’accento copre solo il {share} della vista ma attira il {weight} dell’attenzione: «{layer}» grida sul resto.',
}
FIX_TEXTS = {
    'area_fill': 'Schiarisci o scurisci «{layer}» quanto basta per separarlo.',
    'line_colour': 'Porta «{layer}» a {ratio}:1 cambiando solo la luminosità.',
    'scale_visibility': 'Mostra «{layer}» solo da 1:{scale} in su (avvicinando la vista).',
    'label_buffer': 'Aggiungi un alone chiaro alle etichette di «{layer}».',
    'label_size': 'Riduci del 15% il testo delle etichette di «{layer}».',
    'draw_order': 'Disegna punti e linee sopra le aree.',
    'balance_calm': 'Rendi «{layer}» meno saturo, con la stessa tinta e la stessa luminosità.',
}
VISIONS = {'protan': 'protanopica', 'deutan': 'deuteranopica', 'tritan': 'tritanopica'}


# ------------------------------------------------------------------ pixels
def _key(b, g, r):
    """5 bits per channel: enough to group a rendered area, blind to anti-aliasing noise."""
    return (r >> 3) << 10 | (g >> 3) << 5 | (b >> 3)


def _key_hex(key):
    r, g, b = (key >> 10 & 31) << 3 | 4, (key >> 5 & 31) << 3 | 4, (key & 31) << 3 | 4
    return f'#{r:02X}{g:02X}{b:02X}'


class _Lab:
    """Oklab of a quantised colour, computed once."""

    def __init__(self):
        self.cache = {}

    def __call__(self, key):
        lab = self.cache.get(key)
        if lab is None:
            lab = self.cache[key] = _oklab(_key_hex(key))
        return lab


def _dist(a, b):
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def scan_image(image, lab=None):
    """Colour areas, the borders between them and the share of edge pixels."""
    width, height, px = image
    lab = lab or _Lab()
    keys = [-1 if a < 128 else (r >> 3) << 10 | (g >> 3) << 5 | (b >> 3)   # transparent: canvas background
            for b, g, r, a in zip(px[0::4], px[1::4], px[2::4], px[3::4])]
    counts = Counter(keys)
    borders, edges, pairs = {}, 0, 0
    jump = {}

    def compare(first, second):
        """Neighbouring pixel pairs: equal ones are skipped without a lookup."""
        nonlocal edges, pairs
        pairs += len(first)
        for k, n in zip(first, second):
            if n == k:
                continue
            pair = (k, n) if k < n else (n, k)
            borders[pair] = borders.get(pair, 0) + 1
            if pair not in jump:
                jump[pair] = -1 in pair or _dist(lab(pair[0]), lab(pair[1])) >= EDGE_STEP
            edges += jump[pair]

    for y in range(height):
        row = keys[y * width:(y + 1) * width]
        compare(row[:-1], row[1:])
        if y + 1 < height:
            compare(row, keys[(y + 1) * width:(y + 2) * width])
    total = max(1, width * height)
    return {'counts': counts, 'borders': borders, 'edge_share': edges / max(1, pairs), 'total': total, 'lab': lab}


def _areas(scan, background):
    """The colours that cover enough of the view to be areas, biggest first."""
    out = []
    for key, n in sorted(scan['counts'].items(), key=lambda kv: -kv[1]):
        if n / scan['total'] < AREA_MIN_SHARE:
            break
        out.append((key, n / scan['total'], background if key == -1 else _key_hex(key)))
    return out


# ------------------------------------------------------------------ matching pixels to layers
def _nearest_layer(color, layers, max_distance=.045):
    lab = _oklab(color)
    best, best_d = None, max_distance
    for layer in layers:
        fill = layer.get('fill')
        if not fill or layer.get('geometry') != 'polygon':
            continue
        d = _dist(lab, _oklab(fill))
        if d < best_d:
            best, best_d = layer, d
    return best


def _cvd_distance(a, b):
    worst, vision = _dist(_oklab(a), _oklab(b)), None
    for kind in VISIONS:
        d = _dist(_oklab(_simulated_rgb(a, kind)), _oklab(_simulated_rgb(b, kind)))
        if d < worst:
            worst, vision = d, kind
    return worst, vision


def _separate(color, other, background):
    """Same hue, lightness moved away from ``other`` until the two read apart (also in CVD)."""
    l, c, h = to_oklch(color)
    lo = to_oklch(other)[0]
    direction = 1 if l >= lo else -1
    for step in range(1, 30):
        candidate = _make_oklch(max(.05, min(.98, l + direction * step * .01)), c, h)
        if _cvd_distance(candidate, other)[0] >= SIMILAR_AREAS + .01 and candidate != clean_hex(background):
            return candidate
    return _make_oklch(max(.05, min(.98, l - direction * .12)), c, h)


# ------------------------------------------------------------------ checks
def _finding(check, severity, layers, params, fix, fix_params):
    return {'check': check, 'severity': severity, 'layers': list(layers), 'text': TEXTS[check],
            'params': params, 'fix': fix, 'fix_text': FIX_TEXTS[fix['type']], 'fix_params': fix_params}


def check_areas(scan, layers, background):
    out, seen = [], set()
    areas = _areas(scan, background)
    for i, (ka, sa, ca) in enumerate(areas):
        for kb, sb, cb in areas[i + 1:]:
            pair = (ka, kb) if ka < kb else (kb, ka)
            touching = scan['borders'].get(pair, 0)
            if touching < 12:
                continue
            plain = _dist(_oklab(ca), _oklab(cb))
            if plain < SAME_COLOUR:
                continue
            worst, vision = _cvd_distance(ca, cb)
            if worst >= SIMILAR_AREAS:
                continue
            la, lb = _nearest_layer(ca, layers), _nearest_layer(cb, layers)
            if la is None or lb is None or la['id'] == lb['id']:
                continue
            key = tuple(sorted((la['id'], lb['id'])))
            if key in seen:
                continue
            seen.add(key)
            small, big = (la, lb) if sa <= sb else (lb, la)   # recolour the smaller area
            new = _separate(small['fill'], big['fill'], background)
            cvd = '' if plain < SIMILAR_AREAS else 'cvd'
            out.append(_finding('area_similar', 'high' if plain < SIMILAR_AREAS else 'medium', key,
                                {'a': la['name'], 'b': lb['name'], 'cvd': cvd, 'vision': VISIONS.get(vision, '')},
                                {'type': 'area_fill', 'layer': small['id'], 'color': new},
                                {'layer': small['name']}))
    return out


def check_lines(scan, layers, background):
    out = []
    areas = [(color, share) for _k, share, color in _areas(scan, background) if share >= .08][:4]
    for layer in layers:
        stroke = layer.get('stroke')
        if layer.get('geometry') != 'line' or not stroke or layer.get('renderer') != 'single':
            continue
        against = [c for c, _ in areas] or [background]
        ratio = min(contrast_ratio(stroke, c) for c in against)
        if ratio >= LINE_MIN_CONTRAST:
            continue
        new = darken_to_contrast(stroke, against, minimum=LINE_MIN_CONTRAST)
        out.append(_finding('line_faint', 'high', [layer['id']], {'layer': layer['name'], 'ratio': f'{ratio:.1f}'},
                            {'type': 'line_colour', 'layer': layer['id'], 'color': new},
                            {'layer': layer['name'], 'ratio': '3'}))
    return out


def check_clutter(scan_out, scan_now, layers, scale):
    if scan_out is None or scan_out['edge_share'] < CLUTTER_EDGES:
        return []
    if scan_now is not None and scan_out['edge_share'] < scan_now['edge_share'] * 1.3:
        return []   # as busy as the current view: a dense map by nature, not a scale problem
    candidates = [lyr for lyr in layers if lyr.get('geometry') in ('point', 'line') and lyr.get('count_out', 0) > 200
                  and not lyr.get('scale_limited')]
    if not candidates:
        return []
    layer = max(candidates, key=lambda lyr: lyr['count_out'])
    limit = int(round(max(scale, 1) * 2, -2) or 1000)
    return [_finding('clutter', 'medium', [layer['id']], {'layer': layer['name'], 'count': layer['count_out']},
                     {'type': 'scale_visibility', 'layer': layer['id'], 'min_scale': limit},
                     {'layer': layer['name'], 'scale': f'{limit:,}'.replace(',', '.')})]


def check_labels(image, labels, layers):
    """labels: [{'layer', 'box': (x0, y0, x1, y1) in image pixels, 'color', 'unplaced'}]."""
    out = []
    names = {lyr['id']: lyr for lyr in layers}
    by_layer = {}
    for lab in labels:
        by_layer.setdefault(lab['layer'], []).append(lab)
    width, height, px = image
    view = memoryview(px)
    for lid, items in by_layer.items():
        layer = names.get(lid)
        if layer is None:
            continue
        placed = [x for x in items if not x.get('unplaced')]
        unplaced = len(items) - len(placed)
        if len(items) >= 8 and unplaced / len(items) > UNPLACED_SHARE:
            out.append(_finding('label_unplaced', 'medium', [lid],
                                {'layer': layer['name'], 'share': f'{unplaced / len(items):.0%}'},
                                {'type': 'label_size', 'layer': lid, 'factor': .85}, {'layer': layer['name']}))
        if layer.get('label_buffer'):
            continue
        faint, ratios = 0, []
        for lab in placed[:60]:
            text = clean_hex(lab['color'])
            tlab = _oklab(text)
            x0, y0, x1, y1 = (int(v) for v in lab['box'])
            x0, x1 = max(0, x0), min(width - 1, x1)
            y0, y1 = max(0, y0), min(height - 1, y1)
            if x1 <= x0 or y1 <= y0:
                continue
            samples = []
            for yy in range(y0, y1 + 1, max(1, (y1 - y0) // 4)):
                for xx in range(x0, x1 + 1, max(1, (x1 - x0) // 8)):
                    o = (yy * width + xx) * 4
                    color = f'#{view[o + 2]:02X}{view[o + 1]:02X}{view[o]:02X}'
                    if _dist(_oklab(color), tlab) > .12:      # skip the glyphs themselves
                        samples.append(color)
            if not samples:
                continue
            ratio = sorted(contrast_ratio(text, c) for c in samples)[len(samples) // 4]   # the hard quarter
            ratios.append(ratio)
            faint += ratio < LABEL_MIN_CONTRAST
        if ratios and faint / len(ratios) > .3:
            out.append(_finding('label_faint', 'high', [lid],
                                {'layer': layer['name'], 'ratio': f'{sorted(ratios)[len(ratios) // 2]:.1f}'},
                                {'type': 'label_buffer', 'layer': lid, 'color': '#FFFFFF', 'size': 1.0},
                                {'layer': layer['name']}))
    return out


def check_order(layers):
    """layers in drawing order, top first. An opaque area above lines or points hides them."""
    seen_area = None
    for layer in layers:
        geometry = layer.get('geometry')
        if geometry == 'polygon' and layer.get('opaque'):
            seen_area = seen_area or layer
        elif geometry in ('line', 'point') and seen_area is not None:
            order = sorted(layers, key=lambda lyr: ({'point': 0, 'line': 1, 'polygon': 2}.get(lyr.get('geometry'), 3)))
            return [_finding('hidden_order', 'high', [seen_area['id'], layer['id']],
                             {'over': seen_area['name'], 'under': layer['name']},
                             {'type': 'draw_order', 'order': [lyr['id'] for lyr in order]}, {})]
    return []


def check_balance(scan, layers, background, protected=()):
    """Map Colour Balance: dominant / secondary / accent shares and visual weight (see colour_balance.py)."""
    from .colour_balance import findings as balance_findings, measure
    total = scan['total']
    colours = [(background if key == -1 else _key_hex(key), n / total) for key, n in scan['counts'].items()]
    result = measure(colours)
    out = []
    for check, severity, layer, color, params in balance_findings(result, layers, protected):
        finding = _finding(check, severity, [layer['id']], params,
                           {'type': 'area_fill', 'layer': layer['id'], 'color': color}, {'layer': layer['name']})
        finding['fix_text'] = FIX_TEXTS['balance_calm']
        out.append(finding)
    return result, out


def critique(layers, renders, labels=(), background='#FFFFFF', scale=0, protected=()):
    """All findings, most serious first.

    layers: dicts in drawing order (top first) with id, name, geometry, renderer,
    fill, stroke, opaque, label_buffer, count_out, scale_limited.
    renders: {'current': image, 'out': image or None}; protected: layer ids whose colours never change."""
    lab = _Lab()
    now = scan_image(renders['current'], lab)
    out_scan = scan_image(renders['out'], lab) if renders.get('out') else None
    findings = (check_order(layers) + check_areas(now, layers, background) + check_lines(now, layers, background)
                + check_labels(renders['current'], list(labels), layers)
                + check_clutter(out_scan, now, layers, scale))
    balance, balance_out = check_balance(now, layers, background, protected)
    findings += [f for f in balance_out if not any(f['fix'].get('layer') == g['fix'].get('layer') for g in findings)]
    findings.sort(key=lambda f: SEVERITY_ORDER[f['severity']])
    seen = {}
    for finding in findings:     # the id names the problem, not its place in the list: it stays valid in another view
        key = f'{finding["check"]}-' + '|'.join(sorted(finding['layers']))
        seen[key] = seen.get(key, 0) + 1
        finding['id'] = key if seen[key] == 1 else f'{key}-{seen[key]}'
    return {'findings': findings, 'edge_share': round(now['edge_share'], 3),
            'edge_share_out': round(out_scan['edge_share'], 3) if out_scan else None, 'balance': balance}


def describe(finding, tr=lambda s: s):
    params = dict(finding['params'])
    if finding['check'] == 'area_similar':
        params['cvd'] = tr(TEXTS['area_similar_cvd']).format(vision=tr(params['vision'])) if params.get('cvd') else ''
    return tr(finding['text']).format(**params), tr(finding['fix_text']).format(**finding['fix_params'])
