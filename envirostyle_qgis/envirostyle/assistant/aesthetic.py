"""Aesthetic score, accessibility advice and an accessible variant for a proposal.

Deterministic colour science (contrast, simulated colour vision, Oklch
balance): the Assistant adds the user's learned taste on top of this score,
it never replaces the checks. Advice is a preflight, not a certification.
"""
from __future__ import annotations

from ..adjacency import audit_pairs
from ..matching import contrast_ratio, to_oklch

TOUCHING = {('water', 'green'): 1, ('water', 'built'): 1, ('green', 'built'): 1,
            ('built', 'accent'): 1, ('green', 'accent'): 1, ('water', 'accent'): 1}
LINES = ('roads', 'water', 'accent')     # roles that become lines or small symbols

ROLE_NAMES = {'water': 'acqua', 'green': 'verde', 'built': 'edificato', 'roads': 'strade',
              'accent': 'accento', 'background': 'sfondo'}
TIPS = {
    'line_contrast': '{role}: contrasto {r}:1 sullo sfondo, sotto 3:1 si legge male.',
    'confusion': '{a} e {b} si confondono con {vision}: aggiungi contorni o usa la versione accessibile.',
    'loud_background': 'Sfondo molto colorato: un fondo più neutro fa risaltare i dati.',
    'ok': 'Contrasti e visione dei colori nella norma.',
}
VISIONS = {'normal': 'visione tipica', 'protan': 'protanopia', 'deutan': 'deuteranopia', 'tritan': 'tritanopia'}


def _clamp(x):
    return max(0.0, min(1.0, x))


def aesthetic_score(colors, goal_strong=()):
    """0..1. Legible lines, distinct surfaces, calm background, emphasis where the goal wants it."""
    bg = colors['background']
    lines = sum(_clamp((contrast_ratio(colors[r], bg) - 1.5) / 3.0) for r in LINES if r in colors) / len(LINES)
    worst = min(row['worst_distance'] for row in audit_pairs(colors, TOUCHING))
    distinct = _clamp(worst / 0.10)
    _, bg_chroma, _ = to_oklch(bg)
    calm = _clamp(1 - bg_chroma / 0.05)
    chromas = [to_oklch(colors[r])[1] for r in ('water', 'green', 'built', 'accent') if r in colors]
    harmony = _clamp(1 - abs(sum(chromas) / len(chromas) - 0.07) / 0.07)
    emphasis = 1.0
    if goal_strong:
        emphasis = sum(_clamp((contrast_ratio(colors[r], bg) - 1.2) / 2.5) for r in goal_strong if r in colors) \
                   / max(1, len(goal_strong))
    return round(.30 * lines + .30 * distinct + .15 * calm + .10 * harmony + .15 * emphasis, 4)


def accessibility_tips(colors, line_roles=('roads', 'accent')):
    """[(template, params)]: what to fix, in the plugin's translatable form.

    line_roles: roles drawn as lines or symbols in this map (water only when
    the map has rivers as lines: a water fill needs no 3:1)."""
    bg = colors['background']
    tips = []
    for role in line_roles:
        if role in colors:
            ratio = contrast_ratio(colors[role], bg)
            if ratio < 3.0:
                tips.append((TIPS['line_contrast'], {'role': ROLE_NAMES[role], 'r': f'{ratio:.1f}'}))
    for row in audit_pairs(colors, TOUCHING):
        if row['worst_distance'] < 0.04:
            tips.append((TIPS['confusion'], {'a': ROLE_NAMES[row['a']], 'b': ROLE_NAMES[row['b']],
                                             'vision': VISIONS.get(row['worst_vision'], row['worst_vision'])}))
    if to_oklch(bg)[1] > 0.04:
        tips.append((TIPS['loud_background'], {}))
    return tips or [(TIPS['ok'], {})]


def accessible_variant(preset, line_roles=('roads', 'accent')):
    """The same proposal with lines and accents raised to 3:1 (lightness only, hues kept)."""
    from copy import deepcopy
    from ..accessibility import enhance_essential_contrast
    out = deepcopy(preset)
    fixed = enhance_essential_contrast(out['colors'], background=out['colors'].get('background'),
                                       locked=[], essential_roles=tuple(line_roles))
    out['colors'] = fixed['colors']
    out.pop('swatches', None)
    out['name'] = preset['name']
    out['accessible'] = True
    return out
