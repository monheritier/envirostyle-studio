"""Map Colour Balance: how the colours of the drawn map share the space and the eye (pure Python).

The Map Critic's pixel scan is grouped into colour families (colours that read as one),
biggest first: the largest family is the dominant colour, the second the secondary, all the
others together the accent. Their shares are compared with the closest classic proportion
(60/30/10, 70/20/10, 50/35/15), or with the one the user chose as the target.

Area is not everything: a small, saturated colour weighs more than its size. Visual weight
is area x (1 + saturation + contrast with the dominant), so the report says both how much
space each tier takes and how much attention it draws.

Corrections only touch the fill of single-colour areas (the same 'area_fill' correction as
the Map Critic, previewed and undone with the rest), never categorised or graduated layers,
whose colours carry meaning (normative classes, risk, measured values), and never a layer
the proposal protects.
"""
from __future__ import annotations

import math

from .matching import _make_oklch, _oklab, to_oklch

SCHEMES = {'60/30/10': (.60, .30, .10), '70/20/10': (.70, .20, .10), '50/35/15': (.50, .35, .15)}
MIN_SHARE = .005        # a colour below 0.5% of the view is detail, not part of the balance
FAMILY = .08            # Oklab distance under which two colours read as one family
LOUD_DOMINANT = .10     # chroma above which a dominant colour tires the eye
CALM_CHROMA = .06
HEAVY_ACCENT = .40      # share of the visual weight above which the accent shouts over the rest


def _dist(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def families(colours):
    """colours: [(hex, share)] -> [{'color', 'share', 'members'}], biggest first."""
    out = []
    for color, share in sorted(colours, key=lambda c: -c[1]):
        lab = _oklab(color)
        for fam in out:
            if _dist(lab, fam['lab']) < FAMILY:
                fam['share'] += share
                fam['members'].append(color)
                break
        else:
            out.append({'color': color, 'lab': lab, 'share': share, 'members': [color]})
    for fam in out:
        fam.pop('lab')
    return sorted(out, key=lambda f: -f['share'])


def _weight(color, share, dominant_l):
    lightness, chroma, _h = to_oklch(color)
    return share * (1 + 6 * chroma + 2 * abs(lightness - dominant_l))


def measure(colours):
    """Shares and visual weights of the dominant, secondary and accent tiers, and the closest scheme.

    colours: [(hex, share of the view)] as rendered; shares need not add up to 1."""
    fams = families([(c, s) for c, s in colours if s >= MIN_SHARE])
    total = sum(f['share'] for f in fams)
    if len(fams) < 2 or total <= 0:
        return None
    tiers = [fams[:1], fams[1:2], fams[2:]]
    dominant_l = to_oklch(fams[0]['color'])[0]
    shares = [sum(f['share'] for f in tier) / total for tier in tiers]
    weights = [sum(_weight(f['color'], f['share'], dominant_l) for f in tier) for tier in tiers]
    weight_total = sum(weights) or 1
    weights = [w / weight_total for w in weights]
    return against({'shares': [round(s, 3) for s in shares], 'weights': [round(w, 3) for w in weights],
                    'colors': [[f['color'] for f in tier] for tier in tiers]})


def against(result, scheme=None):
    """The same measure scored against ``scheme``, or against the closest classic one when None."""
    shares = result['shares']
    if scheme is None:
        scheme = min(SCHEMES, key=lambda name: sum(abs(a - t) for a, t in zip(shares, SCHEMES[name])))
    target = SCHEMES[scheme]
    gap = sum(abs(a - t) for a, t in zip(shares, target)) / 2
    return dict(result, scheme=scheme, target=list(target), score=round(100 * (1 - gap)))


def before_after(before, after, scheme=None):
    """Both maps scored against one proportion (the chosen one, else the closest to the new map); None if not measurable."""
    if not before or not after:
        return None
    after = against(after, scheme)
    before = against(before, after['scheme'])
    return {'scheme': after['scheme'],
            **{name: {k: r[k] for k in ('shares', 'weights', 'score')} for name, r in (('before', before), ('after', after))}}


def _single_fill_layer(color, layers, protected, max_distance=.045):
    """The single-colour area drawn in ``color``, if one may be recoloured."""
    lab = _oklab(color)
    best, best_d = None, max_distance
    for layer in layers:
        fill = layer.get('fill')
        if not fill or layer.get('geometry') != 'polygon' or layer.get('renderer') != 'single':
            continue
        if layer['id'] in protected:
            continue
        d = _dist(lab, _oklab(fill))
        if d < best_d:
            best, best_d = layer, d
    return best


def _calmer(color, chroma):
    lightness, c, hue = to_oklch(color)
    return _make_oklch(lightness, min(c, chroma), hue)


def findings(result, layers, protected=()):
    """Corrections for a balance that tires or misleads the eye: (check, severity, layer, new colour, params)."""
    if result is None:
        return []
    protected = set(protected)
    out = []
    dominant = result['colors'][0][0]
    layer = _single_fill_layer(dominant, layers, protected)
    if layer is not None and to_oklch(dominant)[1] > LOUD_DOMINANT:
        out.append(('balance_loud_dominant', 'medium', layer, _calmer(layer['fill'], CALM_CHROMA),
                    {'layer': layer['name'], 'share': f'{result["shares"][0]:.0%}'}))
    if result['weights'][2] > HEAVY_ACCENT and result['shares'][2] < result['weights'][2] / 2:
        for color in result['colors'][2]:
            layer = _single_fill_layer(color, layers, protected)
            if layer is not None:
                chroma = to_oklch(layer['fill'])[1]
                out.append(('balance_heavy_accent', 'low', layer, _calmer(layer['fill'], chroma * .6),
                            {'layer': layer['name'], 'share': f'{result["shares"][2]:.0%}',
                             'weight': f'{result["weights"][2]:.0%}'}))
                break
    return out
