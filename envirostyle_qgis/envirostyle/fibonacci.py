"""Fibonacci Palette: categorical colours spread by the golden angle, checked in Oklch.

H_n = (H_0 + n * 137.508°) mod 360. The golden angle spreads hues evenly but
does not by itself make colours distinguishable or accessible, so lightness
alternates in three steps and every pair is checked in normal and simulated
colour vision (protan, deutan, tritan); a close pair gets its lightness moved.

For categories only: ordered, quantitative data need a sequential scale.
"""
from __future__ import annotations

from itertools import combinations

from .harmony_builder import GOLDEN_ANGLE
from .matching import clean_hex, distance, to_oklch, _make_oklch

COUNTS = (5, 8, 13)
VARIANTS = {
    # chroma, lightness steps (alternated so neighbours in hue differ in lightness too)
    'standard': (.13, (.62, .74, .84)),
    'matcha': (.065, (.66, .77, .86)),    # low saturation, the plugin's calm style
}
MIN_DISTANCE = .045      # Oklab, normal vision (as audit_palette)
MIN_CVD_DISTANCE = .036  # Oklab, simulated colour vision (as audit_palette)


def golden_hue(h0, n):
    return (h0 + n * GOLDEN_ANGLE) % 360.0


def golden_color(seed, n, variant='standard'):
    """The n-th colour of the progressive generator (no class count needed)."""
    if variant not in VARIANTS:
        raise ValueError(f'Variante non riconosciuta: {variant}')
    chroma, steps = VARIANTS[variant]
    h0 = to_oklch(clean_hex(seed))[2]
    return _make_oklch(steps[n % len(steps)], chroma, golden_hue(h0, n))


def _worst(a, b):
    from .accessibility import _simulated_rgb
    cvd = min(distance(_simulated_rgb(a, d), _simulated_rgb(b, d)) for d in ('protan', 'deutan', 'tritan'))
    return distance(a, b), cvd


def _close(a, b):
    normal, cvd = _worst(a, b)
    return normal < MIN_DISTANCE or cvd < MIN_CVD_DISTANCE


def fibonacci_palette(seed, count=8, variant='standard'):
    """``count`` categorical colours (5, 8 or 13) from a seed HEX, optimised for distinctness.

    Returns {'colors', 'min_distance', 'min_cvd_distance', 'adjusted', 'warnings'}.
    The first colour keeps the seed's hue; colours only change in lightness when optimised.
    """
    if count not in COUNTS:
        raise ValueError('Numero di colori: 5, 8 o 13.')
    colors = [golden_color(seed, n, variant) for n in range(count)]
    adjusted = 0
    for j in range(1, count):
        tries = 0
        while any(_close(colors[i], colors[j]) for i in range(j)) and tries < 8:
            l, c, h = to_oklch(colors[j])
            shift = .05 * (tries // 2 + 1) * (1 if tries % 2 == 0 else -1)
            colors[j] = _make_oklch(min(.92, max(.40, l + shift)), c, h)
            tries += 1
        adjusted += bool(tries)
    pairs = [_worst(a, b) for a, b in combinations(colors, 2)]
    min_normal = min(p[0] for p in pairs)
    min_cvd = min(p[1] for p in pairs)
    warnings = []
    if min_normal < MIN_DISTANCE or min_cvd < MIN_CVD_DISTANCE:
        warnings.append('Alcune coppie restano vicine: aggiungi etichette, contorni o pattern.')
    if count == 13:
        warnings.append('13 categorie sono molte per il solo colore: valuta di raggrupparle.')
    return {'colors': colors, 'min_distance': round(min_normal, 3), 'min_cvd_distance': round(min_cvd, 3),
            'adjusted': adjusted, 'warnings': warnings}
