"""Pure Python class colour planning. NEVER changes data, breaks or labels."""
from __future__ import annotations
from .matching import clean_hex, to_oklch, _make_oklch


def class_colors(preset: dict, count: int, *, kind='categorized', divergent=False):
    if not isinstance(count, int) or count < 1 or count > 32:
        raise ValueError('Only 1 to 32 classes supported; review larger categorical legends.')
    colors = preset.get('colors', preset)
    if not colors or not isinstance(colors, dict):
        raise ValueError('Preset must contain colors.')
    anchor = clean_hex(colors.get('accent') or colors.get('water') or '#4A7E90')
    _, chroma, hue = to_oklch(anchor)
    if kind == 'graduated':
        if divergent:
            # Cool -> light neutral -> warm; this only changes class colors,
            # does NOT claim that 0 is an exact class boundary or center.
            result = []
            for i in range(count):
                t = i / max(1, count - 1)
                if t < .5:
                    result.append(_make_oklch(.53 + .43 * t, .11 * (1-2*t)+.012, 235))
                else:
                    result.append(_make_oklch(.96 - .42 * (t-.5), .012 + .12 * (2*t-1), 38))
            return result
        # Monotone lightness and single hue; lower values are paler.
        hue = to_oklch(clean_hex(colors.get('water') or anchor))[2]
        return [_make_oklch(.88 - .42*(i/max(1,count-1)), max(.045, chroma*.72), hue)
                for i in range(count)]
    if kind != 'categorized':
        raise ValueError('Renderer must be categorized or graduated.')
    # categorical hue-wheel with alternating luminance; not a numeric ramp
    return [_make_oklch(.64 + (.08 if i % 2 else -.05), .095, (hue + 137.507764*i) % 360)
            for i in range(count)]


def check_invariants(before, after):
    """Guard boundary values, labels and class order of thematic renderers."""
    if len(before) != len(after):
        raise ValueError('Class count changed while changing colors.')
    for i, (old, new) in enumerate(zip(before, after)):
        if old != new:
            raise ValueError(f'Class definition changed at index {i}: cancel recoloring.')
    return True


def numeric_break_colors(preset: dict, values):
    """Return colours anchored to numeric values, with zero neutral if crossed.

    This is a colour-only operation, never changes class breaks or labels.
    `values` should represent the existing stop value or class midpoint.
    """
    from math import isfinite
    numbers=[float(x) for x in values]
    if not numbers or not all(isfinite(x) for x in numbers):
        raise ValueError('Numeric classification values must be finite.')
    if len(numbers)==1:
        return class_colors(preset,1,kind='graduated')
    if min(numbers) >= 0 or max(numbers) <= 0:
        # A monotone sequential ramp is appropriate without a zero crossing.
        indices=sorted(range(len(numbers)),key=lambda i:numbers[i])
        sorted_colors=(class_colors(preset,len(numbers),kind='graduated') if len(numbers)<=32
                       else _numeric_continuous_colors(preset,len(numbers)))
        result=['']*len(numbers)
        for rank,idx in enumerate(indices):result[idx]=sorted_colors[rank]
        return result
    # Diverging: 0 remains at the colour-neutral midpoint even when data
    # breaks are asymmetrically distributed. Blue/neutral/orange anchors.
    from .matching import to_oklch, _make_oklch
    cold, neutral, warm = class_colors(preset,3,kind='graduated',divergent=True)
    anchors=[to_oklch(c) for c in (cold,neutral,warm)]
    def interpolate(a,b,t):
        dh=((b[2]-a[2]+180)%360)-180
        return _make_oklch(a[0]*(1-t)+b[0]*t,a[1]*(1-t)+b[1]*t,(a[2]+dh*t)%360)
    low=min(numbers);high=max(numbers)
    return [interpolate(anchors[0],anchors[1], max(0,min(1,(v-low)/-low)))
            if v<0 else interpolate(anchors[1],anchors[2], max(0,min(1,v/high)))
            for v in numbers]


def _numeric_continuous_colors(preset,count):
    from .matching import to_oklch,_make_oklch
    anchor=clean_hex(preset.get('colors',preset).get('water','#367F98'))
    _,c,h=to_oklch(anchor)
    return [_make_oklch(.88-.45*i/max(1,count-1),max(.04,c*.8),h)
            for i in range(count)]
