"""Aesthetic score of a proposal.

Deterministic colour science (contrast, simulated colour vision, Oklch
balance): the Assistant adds the user's learned taste on top of this score,
it never replaces the checks.
"""
from __future__ import annotations

from ..adjacency import audit_pairs
from ..matching import contrast_ratio, to_oklch

TOUCHING = {('water', 'green'): 1, ('water', 'built'): 1, ('green', 'built'): 1,
            ('built', 'accent'): 1, ('green', 'accent'): 1, ('water', 'accent'): 1}
LINES = ('roads', 'water', 'accent')     # roles that become lines or small symbols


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
