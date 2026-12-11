"""Palette Harmony Builder: a whole palette from one Main colour, by colour roles.

The recipe designers use with HSB pickers (Main; Accent = Main hue rotated by
the golden angle 137.5°; Light = same hue, low saturation, high brightness;
Dark = same hue, low brightness), made smarter for maps:

- it works in Oklch, so Light and Dark have the same *perceived* lightness
  whatever the hue (a yellow and a blue at HSB B=70% do not look equally light);
- contrast is guaranteed: Dark on Light reads as text (>= 7:1), the Accent
  stands out from Light (>= 3:1);
- the four colours become map roles: background, water, green, built, accent and
  roads. Water stays blue and green stays green, only tuned towards the Main hue,
  so the map keeps its meaning while every colour belongs to the same family.

Pure Python, no QGIS.
"""
from __future__ import annotations

import colorsys

from .matching import _make_oklch, clean_hex, contrast_ratio, to_oklch

GOLDEN_ANGLE = 137.507764
# areas that usually touch on a basemap (as in the palette editor), with their weight
TYPICAL_PAIRS = {('water', 'green'): 3, ('water', 'built'): 2, ('green', 'built'): 3,
                 ('built', 'accent'): 2, ('green', 'accent'): 1, ('water', 'accent'): 1}


def _hue_mix(a, b, t):
    """Hue between a and b (degrees) along the shortest arc; t=0 -> a, t=1 -> b."""
    d = ((b - a + 180) % 360) - 180
    return (a + d * t) % 360


def hsb(hex_code):
    """(H°, S%, B%) as shown by the usual HSB pickers."""
    r, g, b = (int(clean_hex(hex_code)[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    return round(h * 360, 1), round(s * 100), round(v * 100)


def _darken_until(hex_code, other, target, step=-0.02):
    L, C, H = to_oklch(hex_code)
    colour = hex_code
    for _ in range(40):
        if contrast_ratio(colour, other) >= target:
            break
        L = max(0.05, min(0.99, L + step))
        colour = _make_oklch(L, C, H)
    return colour


def harmony(main, *, accent_side=-1):
    """{'main', 'accent', 'light', 'dark'} from the Main colour.

    accent_side -1 rotates the hue by -137.5° (as in the classic recipe), +1 the
    other way round: both are golden-angle partners, pick the one you prefer."""
    main = clean_hex(main)
    L, C, H = to_oklch(main)
    C = max(C, 0.03)          # a grey Main still gets a hint of hue
    # the golden-angle rotation is done on the HSB wheel, as designers read it (175° -> 37.5°)...
    hh, ss, bb = hsb(main)
    r, g, b = colorsys.hsv_to_rgb(((hh + accent_side * GOLDEN_ANGLE) % 360) / 360, max(ss, 45) / 100,
                                  max(bb, 60) / 100)
    accent_h = to_oklch('#%02X%02X%02X' % (round(r * 255), round(g * 255), round(b * 255)))[2]
    # ...then the accent becomes a sibling of Main in Oklch: similar weight, a touch more vivid, never neon
    accent = _make_oklch(min(0.80, max(0.62, L + 0.04)), min(0.17, max(0.12, C * 1.05)), accent_h)
    light = _make_oklch(0.93, min(0.045, C * 0.35), H)
    dark = _make_oklch(0.33, min(0.09, C * 0.65), H)
    dark = _darken_until(dark, light, 7.0)
    if contrast_ratio(accent, light) < 3.0:
        accent = _darken_until(accent, light, 3.0)
    return {'main': main, 'accent': accent, 'light': light, 'dark': dark}


def map_roles(h):
    """Map roles (background, water, green, built, accent, roads) from a harmony."""
    _L, C, H = to_oklch(h['main'])
    light_L, _lc, light_h = to_oklch(h['light'])
    tint = min(1.0, max(0.25, C / 0.15))          # vivid Main -> stronger family feel
    background = _make_oklch(0.975, 0.010, light_h)
    # water and green keep their meaning; the closer Main is to them, the more of Main they take
    water_h = _hue_mix(228, H, 0.55 if 170 <= H <= 270 else 0.15 * tint)
    green_h = _hue_mix(138, H, 0.55 if 95 <= H <= 175 else 0.12 * tint)
    roads = _make_oklch(0.72, 0.020, H)
    # areas that usually touch must stay apart, also for colour-blind readers. Lightness is what
    # survives every colour-vision deficiency, so water steps darker, built lighter, green sits
    # between them; chroma rises only a little (a basemap, not a poster)
    from .adjacency import audit_pairs
    water_L, water_c, green_L, green_c, built_L = 0.80, 0.060, 0.88, 0.055, 0.905
    for _ in range(16):
        roles = {'background': background, 'water': _make_oklch(water_L, water_c, water_h),
                 'green': _make_oklch(green_L, green_c, green_h), 'built': _make_oklch(built_L, 0.012, light_h),
                 'accent': h['accent'], 'roads': roads}
        bad = {(row['a'], row['b']) for row in audit_pairs(roles, TYPICAL_PAIRS) if row['status'] != 'ok'}
        if not bad:
            break
        touched = {role for pair in bad for role in pair}
        if 'water' in touched:
            water_L, water_c = max(0.64, water_L - 0.02), min(0.085, water_c + 0.004)
        if 'built' in touched:
            built_L = min(0.945, built_L + 0.008)
        if {('green', 'built'), ('built', 'green')} & bad:
            green_L = max(0.78, green_L - 0.015)
        if 'green' in touched:
            green_c = min(0.085, green_c + 0.005)
    return roles


def proposal(main, *, pid='harmony', name='Golden Harmony',
             subtitle='Il tuo colore come Principale, accento ad angolo aureo (137,5°), contrasti garantiti'):
    """A map-style proposal (the shape of makeover presets) built from one colour."""
    h = harmony(main)
    return {'id': pid, 'name': name, 'subtitle': subtitle, 'theme': 'muted_earth', 'water_scheme': 'adriatic',
            'colors': map_roles(h), 'swatches': [h['main'], h['accent'], h['light'], h['dark']],
            'harmony': h, 'warnings': []}


def most_vivid(colours):
    """The colour with the highest Oklch chroma: the natural Main of a set of swatches."""
    return max((clean_hex(c) for c in colours), key=lambda c: (to_oklch(c)[1], c))


def checks(h, roles=None):
    """[(code, ok, ratio)] for the promises of the builder."""
    out = [('dark_on_light', contrast_ratio(h['dark'], h['light']) >= 7.0,
            round(contrast_ratio(h['dark'], h['light']), 2)),
           ('accent_on_light', contrast_ratio(h['accent'], h['light']) >= 3.0,
            round(contrast_ratio(h['accent'], h['light']), 2))]
    if roles:
        out.append(('accent_on_background', contrast_ratio(roles['accent'], roles['background']) >= 3.0,
                    round(contrast_ratio(roles['accent'], roles['background']), 2)))
    return out
