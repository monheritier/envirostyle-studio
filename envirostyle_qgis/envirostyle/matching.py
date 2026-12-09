"""Deterministic, dependency-free color matching for cartographic styling.

Uses the Oklab/Oklch coordinate transforms. No Internet connection, generative
model or learned preference data is required. The locked HEX is never altered.

This is an aesthetic proposal engine, NOT a scientific color scale validator.
"""

from __future__ import annotations

import math
import re

_HEX = re.compile(r'^#[0-9A-Fa-f]{6}$')
_ROLE = {'water', 'green', 'built'}


def clean_hex(value: str) -> str:
    value = str(value).strip().upper()
    if not value.startswith('#'):
        value = '#' + value
    if not _HEX.fullmatch(value):
        raise ValueError('Enter an HEX colour with six digits, for example #4C9DB5.')
    return value


def _rgb(hex_code):
    return [int(hex_code[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def _to_linear(v):
    return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4


def _to_srgb(v):
    return 12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055


def _oklab(hex_code):
    r, g, b = map(_to_linear, _rgb(clean_hex(hex_code)))
    ll = (0.4122214708*r + 0.5363325363*g + 0.0514459929*b) ** (1/3)
    mm = (0.2119034982*r + 0.6806995451*g + 0.1073969566*b) ** (1/3)
    ss = (0.0883024619*r + 0.2817188376*g + 0.6299787005*b) ** (1/3)
    return (
        0.2104542553*ll + 0.7936177850*mm - 0.0040720468*ss,
        1.9779984951*ll - 2.4285922050*mm + 0.4505937099*ss,
        0.0259040371*ll + 0.7827717662*mm - 0.8086757660*ss,
    )


def to_oklch(hex_code):
    L, a, b = _oklab(hex_code)
    return (L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360)


def _linear_from_oklab(L, a, b):
    ll = (L + 0.3963377774*a + 0.2158037573*b) ** 3
    mm = (L - 0.1055613458*a - 0.0638541728*b) ** 3
    ss = (L - 0.0894841775*a - 1.2914855480*b) ** 3
    return (
        4.0767416621*ll - 3.3077115913*mm + 0.2309699292*ss,
        -1.2684380046*ll + 2.6097574011*mm - 0.3413193965*ss,
        -0.0041960863*ll - 0.7034186147*mm + 1.7076147010*ss,
    )


def _make_oklch(L, c, h):
    """Reduce chroma when outside sRGB gamut, avoiding channel clipping."""
    L = max(0.0, min(1.0, float(L)))
    angle = math.radians(h % 360)
    for _ in range(32):
        rgb = _linear_from_oklab(L, c*math.cos(angle), c*math.sin(angle))
        if all(-0.000001 <= v <= 1.000001 for v in rgb):
            v = [max(0, min(255, round(255 * _to_srgb(max(0.0, min(1.0, n)))))) for n in rgb]
            return '#' + ''.join(f'{x:02X}' for x in v)
        c *= .90
    grey = round(L*255)
    return '#' + f'{grey:02X}'*3


def distance(hex_a, hex_b):
    """Euclidean Oklab distance (rough relative perceptual distance)."""
    aa = _oklab(hex_a)
    bb = _oklab(hex_b)
    return math.sqrt(sum((a-b)**2 for a, b in zip(aa, bb)))


def contrast_ratio(hex_a, hex_b):
    def lum(h):
        r,g,b = map(_to_linear, _rgb(clean_hex(h)))
        return .2126*r + .7152*g + .0722*b
    a, b = sorted((lum(hex_a), lum(hex_b)))
    return (b + .05)/(a + .05)


PROFILES = (
    ('coastal', 'Coastal Calm', 'Natural, cool, quiet', 0, 0.100, 0.86, 0.95),
    ('earth', 'Muted Earth', 'Organic and editorial', -13, 0.080, 0.84, 0.94),
    ('nordic', 'Nordic Atlas', 'Cool and clean', +17, 0.090, 0.88, 0.965),
    ('warm', 'Warm Editorial', 'Warm neutral background', -28, 0.105, 0.84, 0.94),
    ('soft', 'Soft Context', 'Gentle and understated', +9, 0.067, 0.89, 0.975),
    ('contrast', 'Crisp Focus', 'Emphasize important features', +22, 0.145, 0.79, 0.955),
)


def match_palettes(seed: str, target: str = 'water') -> list[dict]:
    """Generate six repeatable palette suggestions with a *locked* HEX.

    Other map roles are generated in Oklch with modest chroma. Roles:
    water, green, built, accent and background. Categories/measurements are not
    reclassified; the user must choose when to apply the styling.
    """
    seed = clean_hex(seed)
    if target not in _ROLE:
        raise ValueError('target must be one of: water, green, built')
    _, chroma, h = to_oklch(seed)
    if chroma < .012:
        h = {'water': 220.0, 'green': 140.0, 'built': 70.0}[target]
    nominal = {'water': 220.0, 'green': 145.0, 'built': 75.0}[target]
    deviation = ((h - nominal + 180) % 360) - 180
    # Keep companion roles recognizable (blue water, green vegetation) even
    # for unconventional anchor hues. The locked anchor itself is untouched.
    water_hue = (220.0 + max(-20.0, min(20.0, deviation*.35)))
    data = []
    for key, name, subtitle, rotation, c, pale, bg_l in PROFILES:
        water_h = water_hue + rotation
        # All generated colors are map-design suggestions, not scientifically
        # meaningful palettes for observations, thresholds or anomalies.
        roles = {
            'water': _make_oklch(.65 if key != 'contrast' else .52, c, water_h),
            'green': _make_oklch(.78 if key != 'contrast' else .69, c*.73, water_h-76),
            'built': _make_oklch(pale, .014 if key != 'warm' else .024, water_h-144),
            'accent': _make_oklch(.70 if key != 'contrast' else .61, c*.86, water_h+153),
            'background': _make_oklch(bg_l, .009, water_h-132),
        }
        roles[target] = seed  # critical guarantee, independent of gamut rounding
        # For chromatic seed background may be similar; flag, never silently change.
        warnings = []
        if chroma > .055 and abs(deviation) > 65:
            warnings.append('The locked colour is unusual for this map role; review its meaning.')
        if contrast_ratio(roles['water'], roles['background']) < 3:
            warnings.append('Thin water lines may be difficult to read on this background.')
        if distance(roles['water'], roles['green']) < .085:
            warnings.append('Water and vegetation are perceptually similar.')
        data.append({
            'id': key, 'name': name, 'subtitle': subtitle,
            'locked_hex': seed, 'locked_role': target,
            'colors': roles, 'warnings': warnings,
            'design_only': True,
        })
    return data
