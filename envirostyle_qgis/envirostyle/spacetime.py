"""Space-time cube and exploded layers: time slices and axonometric geometry (pure Python).

Time runs upwards: the map lies at the bottom, each plate above it is a period. Periods are
whole years when the data span years, else months, else equal parts of the span.
"""
from __future__ import annotations

import math
import re
from datetime import date, datetime

MAX_SLICES = 6
TIME_WORDS = ('anno', 'year', 'data', 'date', 'annee', 'fecha', 'ano', 'jahr', 'datum', 'tempo', 'time', 'periodo', 'giorno',
              'timestamp', 'mese', 'month')
_ISO = re.compile(r'^\s*(\d{4})(?:[-/](\d{1,2})(?:[-/](\d{1,2}))?)?(?:[T ].*)?\s*$')


def is_time_name(name):
    words = re.split(r'[^a-z]+', str(name).lower())
    return any(w in TIME_WORDS for w in words)


def to_date(value):
    """A date from a date, a year (1500-2200) or ISO text; None when it is not one."""
    if hasattr(value, 'toPyDateTime'):
        value = value.toPyDateTime() if value.isValid() else None
    elif hasattr(value, 'toPyDate'):
        value = value.toPyDate() if value.isValid() else None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return date(int(value), 1, 1) if 1500 <= value <= 2200 and value == int(value) else None
    match = _ISO.match(str(value))
    if not match or not 1500 <= int(match[1]) <= 2200:
        return None
    try:
        return date(int(match[1]), int(match[2] or 1), int(match[3] or 1))
    except ValueError:
        return None


def time_slices(dates, max_slices=MAX_SLICES):
    """[(label, function(date) -> bool)], oldest first; [] when there are fewer than two moments."""
    dates = sorted(set(dates))
    if len(dates) < 2:
        return []

    def slices(units, unit_of, text):
        first, last = units[0], units[-1]
        if len(units) <= max_slices:
            ranges = [(u, u) for u in units]
        else:
            step = math.ceil((last - first + 1) / max_slices)
            ranges = [(a, min(last, a + step - 1)) for a in range(first, last + 1, step)]
        return [(text(a) if a == b else f'{text(a)} – {text(b)}', lambda d, a=a, b=b: a <= unit_of(d) <= b)
                for a, b in ranges]

    years = sorted({d.year for d in dates})
    if len(years) > 1:
        return slices(years, lambda d: d.year, str)
    months = sorted({d.month for d in dates})
    if len(months) > 1:
        return slices(months, lambda d: d.month, lambda m: f'{years[0]}-{m:02d}')
    return slices([d.toordinal() for d in dates], lambda d: d.toordinal(), lambda n: date.fromordinal(n).isoformat())


def stack_geometry(levels, width, height, ratio):
    """Plates of an axonometric stack inside width x height, bottom level first.

    ratio: map height / map width. Returns {'u', 'v': edge vectors, 'origins': [(x, y)]}: the point (a, b)
    of the map (0..1 from its top left corner) is at origin + a*u + b*v."""
    ratio = max(.35, min(2.2, ratio))
    cos, sin = .866, .36
    span_w, span_h = cos * (1 + ratio), sin * (1 + ratio)
    size = min(width / span_w, height / (span_h * (1 + .42 * (levels - 1))))
    depth = size * span_h
    gap = min(.85 * depth, (height - depth) / (levels - 1)) if levels > 1 else 0
    used_h = depth + gap * (levels - 1)
    u, v = (size * cos, size * sin), (-size * cos * ratio, size * sin * ratio)
    left = (width - size * span_w) / 2 + size * cos * ratio
    top = (height - used_h) / 2
    return {'u': u, 'v': v, 'origins': [(left, top + gap * (levels - 1 - i)) for i in range(levels)]}


def corners(geometry, level):
    """Top-left (far), top-right, bottom-right (near), bottom-left corners of a plate."""
    (x, y), (ux, uy), (vx, vy) = geometry['origins'][level], geometry['u'], geometry['v']
    return [(x, y), (x + ux, y + uy), (x + ux + vx, y + uy + vy), (x + vx, y + vy)]
