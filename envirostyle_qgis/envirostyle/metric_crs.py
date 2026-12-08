"""Pure-Python helper for display-only QGIS buffer CRS planning.

The geometry generator must return geometry in the original layer CRS.
UTM is selected at the center of the *layer extent*, not guessed from a name.
"""
import math
import re


_AUTH = re.compile(r'^EPSG:[0-9]{3,6}$', flags=re.IGNORECASE)


def utm_for_location(lon, lat):
    """Choose local WGS84 UTM EPSG, with Norway and Svalbard exceptions."""
    lon = float(lon)
    lat = float(lat)
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise ValueError('The extent center has invalid coordinates.')
    if lon < -180 or lon > 180 or lat < -80 or lat >= 84:
        raise ValueError('Automatic metric buffer supports UTM latitudes (-80 to 84 degrees).')
    zone = min(60, max(1, int(math.floor((lon + 180) / 6)) + 1))
    if 56 <= lat < 64 and 3 <= lon < 12:
        zone = 32
    if 72 <= lat < 84 and 0 <= lon < 42:
        if lon < 9:
            zone = 31
        elif lon < 21:
            zone = 33
        elif lon < 33:
            zone = 35
        else:
            zone = 37
    return 'EPSG:{}'.format((32600 if lat >= 0 else 32700) + zone)


def metric_buffer_expression(source_crs, metric_crs, half_width_m, *, segments=8):
    """Return a QGIS geometry generator expression in *source* coordinates.

    If the two CRSs differ, calculate the buffer in metres in metric_crs
    and transform back into source_crs before the geometry generator returns it.
    Only EPSG identifiers are permitted; arbitrary expressions are rejected.
    """
    source_crs = str(source_crs or '').upper()
    metric_crs = str(metric_crs or '').upper()
    for auth_id in (source_crs, metric_crs):
        if not _AUTH.fullmatch(auth_id):
            raise ValueError('Automatic CRS handling requires an EPSG-identified layer CRS.')
    half_width_m = float(half_width_m)
    if not (math.isfinite(half_width_m) and 0 < half_width_m <= 5000):
        raise ValueError('Water line half-width must be > 0 and <= 5000 metres.')
    if not isinstance(segments, int) or not 1 <= segments <= 32:
        raise ValueError('Invalid buffer segment count.')
    d = f'{half_width_m:.3f}'
    if source_crs == metric_crs:
        return f'buffer($geometry, {d}, {segments})'
    return (
        f"transform(buffer(transform($geometry, '{source_crs}', '{metric_crs}'), "
        f"{d}, {segments}), '{metric_crs}', '{source_crs}')"
    )
