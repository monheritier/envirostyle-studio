"""Reconstruct missing attribute values from evidence in the layer itself.

Pure Python (no QGIS imports) so every rule is unit-tested. The QGIS adapter
(repair_qgis.py) feeds plain records: attribute values, geometry metrics and
spatial neighbours.

Methods, from most to least reliable. Each filled value carries its method,
a confidence level and a human-readable reason:

1. geometry  - the field is a geometric measure: a constant ratio to area,
               length, perimeter or a coordinate on the rows that have it
               (or, when the column is empty, its name says so).
2. dependency - another field determines this one: every known code maps to
               exactly one value (e.g. cod_istat -> comune).
3. sequence  - unique identifiers (12, 13, ... or P-001, P-002 ...).
4. neighbours - the most frequent value (categories) or the inverse-distance
               mean (numbers) of touching / nearest features.

A value with no evidence is never invented: it stays empty and is listed.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from statistics import median
from typing import Any, Dict, List, Optional, Sequence, Tuple

HIGH, MEDIUM, LOW = 'high', 'medium', 'low'
CONFIDENCE_ORDER = {HIGH: 0, MEDIUM: 1, LOW: 2}

RATIO_TOLERANCE = 0.01      # 1 % relative difference counts as "same ratio"
RATIO_AGREEMENT = 0.9       # 90 % of known rows must agree
MIN_EVIDENCE = 3            # rows needed before a rule is trusted
OPTIONAL_SHARE = 0.5        # filled in fewer than half the features: an optional attribute
UNIQUE_SHARE = 0.9          # nearly all values different: names, codes, identifiers
OPTIONAL_MIN_ROWS = 10      # too few features to call a half-empty column optional
# OpenStreetMap and Overture exports: almost every attribute is a tag somebody may or may not have
# mapped (name, maxspeed, bridge, num_floors…), so only nearly complete columns count as required
OPEN_DATA_SHARE = 0.9
_OSM_MARKERS = {'osm_id', 'osm_type', 'osm_way_id', 'other_tags', '@id'}

_AREA = re.compile(r'(^|_)(area|sup|superf|superficie|shape_area|st_area|mq|m2|ha|ettari|km2)($|_)')
_LENGTH = re.compile(r'(^|_)(len|length|lungh|lunghezza|shape_leng|shape_length|st_length|km|ml)($|_)')
_PERIM = re.compile(r'(^|_)(perim|perimeter|perimetro)($|_)')
_X = re.compile(r'^(x|coord_x|x_coord|est|east|easting)$')
_Y = re.compile(r'^(y|coord_y|y_coord|nord|north|northing)$')
_LON = re.compile(r'^(lon|long|lng|longitude|longitudine)$')
_LAT = re.compile(r'^(lat|latitude|latitudine)$')
_ID = re.compile(r'(^|_)(id|fid|gid|oid|cod|codice|code|num|numero|nr|n|progr|progressivo)($|_)|id$')
_TEXT_ID = re.compile(r'^(\D*?)(\d+)$')
_CODE = re.compile(r'^(?=.*\d)[A-Za-z0-9_\-:./]{10,}$')   # hashes, GUIDs, cadastral keys


@dataclass
class FieldInfo:
    name: str
    numeric: bool = False
    integer: bool = False


@dataclass
class Record:
    fid: int
    values: Dict[str, Any]
    metrics: Dict[str, float] = field(default_factory=dict)
    # (neighbour fid, distance); touching features first, else nearest ones
    neighbours: List[Tuple[int, float]] = field(default_factory=list)


@dataclass
class Fill:
    fid: int
    field: str
    value: Any
    method: str
    confidence: str
    reason: str


def is_missing(value) -> bool:
    """NULL, None, NaN or blank text count as missing."""
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def _number(value) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(float(value)) else None
    try:
        out = float(str(value).replace(',', '.'))
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _decimals(values) -> int:
    best = 0
    for value in values:
        if isinstance(value, float):
            text = repr(value)
            if 'e' in text or 'E' in text:
                return 6
            if '.' in text:
                best = max(best, len(text.split('.', 1)[1].rstrip('0')))
    return min(best, 6)


def _shape(value, info: FieldInfo, decimals: int):
    if info.integer:
        return int(round(value))
    return round(float(value), decimals)


def _key(value):
    return value.strip().casefold() if isinstance(value, str) else value


# ---------------------------------------------------------------- 1. geometry
_NAME_RULES = (
    (_PERIM, 'perimeter'), (_AREA, 'area'), (_LENGTH, 'length'),
    (_LON, 'lon'), (_LAT, 'lat'), (_X, 'x'), (_Y, 'y'),
)


def _unit_factor(name, metric):
    name = name.casefold()
    if metric == 'area':
        if re.search(r'(^|_)(ha|ettari)($|_)', name):
            return 1e-4, 'ha'
        if re.search(r'(^|_)km2($|_)', name):
            return 1e-6, 'km²'
        return 1.0, 'm²'
    if metric in ('length', 'perimeter'):
        if re.search(r'(^|_)km($|_)', name):
            return 1e-3, 'km'
        return 1.0, 'm'
    return 1.0, ''


def _geometry_rule(info, records, missing):
    """Return (metric, factor, confidence, reason) or None."""
    if not info.numeric:
        return None
    metrics = sorted({m for r in records for m in r.metrics})
    best = None
    for metric in metrics:
        ratios = []
        for r in records:
            if r.fid in missing:
                continue
            value = _number(r.values.get(info.name))
            m = r.metrics.get(metric)
            if value is None or m is None or m == 0:
                continue
            ratios.append(value / m)
        if len(ratios) < MIN_EVIDENCE:
            continue
        mid = median(ratios)
        if mid == 0:
            continue
        agree = sum(abs(x / mid - 1.0) <= RATIO_TOLERANCE for x in ratios)
        share = agree / len(ratios)
        if share >= RATIO_AGREEMENT and (best is None or share > best[3]):
            best = (metric, mid, len(ratios), share)
    if best:
        metric, factor, n, _share = best
        return metric, factor, HIGH, 'geometry:{}:{:g}:{}'.format(metric, factor, n)
    known = sum(1 for r in records if r.fid not in missing
                and _number(r.values.get(info.name)) is not None)
    if known >= MIN_EVIDENCE:
        return None   # real values exist and do not follow the geometry
    name = info.name.casefold()
    for pattern, metric in _NAME_RULES:
        if pattern.search(name) and any(metric in r.metrics for r in records):
            factor, _unit = _unit_factor(name, metric)
            return metric, factor, MEDIUM, 'geometry-name:{}:{:g}'.format(metric, factor)
    return None


# -------------------------------------------------------------- 2. dependency
def _dependency_rule(target, fields, records, missing):
    """Find a field D whose values always map to one value of `target`."""
    best = None
    for other in fields:
        if other.name == target.name:
            continue
        mapping = defaultdict(set)
        support = Counter()
        original = {}
        for r in records:
            if r.fid in missing:
                continue
            d, t = r.values.get(other.name), r.values.get(target.name)
            if is_missing(d) or is_missing(t):
                continue
            mapping[_key(d)].add(_key(t))
            support[_key(d)] += 1
            original[(_key(d))] = t
        pairs = sum(support.values())
        if pairs < MIN_EVIDENCE or any(len(v) > 1 for v in mapping.values()):
            continue
        repeated = sum(1 for c in support.values() if c >= 2)
        if repeated == 0 or len(mapping) == pairs:
            continue    # a unique key maps trivially: no evidence of dependency
        if len(mapping) == 1:
            continue    # constant target: not a dependency, just one value
        usable = sum(1 for r in records if r.fid in missing
                     and not is_missing(r.values.get(other.name))
                     and _key(r.values.get(other.name)) in original)
        if not usable:
            continue
        score = (usable, repeated, pairs)
        if best is None or score > best[0]:
            best = (score, other.name, original, support)
    if best is None:
        return None
    _score, source, original, support = best
    return source, original, support


# --------------------------------------------------------------- 3. sequence
def _sequence_rule(info, records, missing):
    if not _ID.search(info.name.casefold()):
        return None
    known = [r.values.get(info.name) for r in records
             if r.fid not in missing and not is_missing(r.values.get(info.name))]
    keys = [_key(v) for v in known]
    if len(set(keys)) != len(keys):
        return None   # not unique: not an identifier
    if info.numeric:
        numbers = [_number(v) for v in known]
        if any(n is None or n != int(n) for n in numbers):
            return None
        start = int(max(numbers)) + 1 if numbers else 1
        conf = HIGH if len(numbers) >= MIN_EVIDENCE else MEDIUM
        return ('int', start, '', 0, conf)
    if not known:
        return None
    parts = [_TEXT_ID.match(str(v).strip()) for v in known]
    if not all(parts):
        return None
    prefixes = {p.group(1) for p in parts}
    if len(prefixes) != 1:
        return None
    width = max(len(p.group(2)) for p in parts)
    padded = all(len(p.group(2)) == width for p in parts)
    start = max(int(p.group(2)) for p in parts) + 1
    conf = HIGH if len(known) >= MIN_EVIDENCE else MEDIUM
    return ('text', start, prefixes.pop(), width if padded else 0, conf)


# ------------------------------------------------------------- 4. neighbours
def _categorical(info, records):
    if not info.numeric:
        return True
    values = {_key(r.values.get(info.name)) for r in records
              if not is_missing(r.values.get(info.name))}
    known = sum(1 for r in records if not is_missing(r.values.get(info.name)))
    return info.integer and len(values) <= max(12, 0.05 * known)


def _neighbour_value(info, record, current, categorical, decimals):
    found = []
    for fid, distance in record.neighbours:
        if fid == record.fid or fid not in current:
            continue
        value, inferred = current[fid]
        if is_missing(value):
            continue
        found.append((value, max(float(distance), 0.0), inferred))
    if not found:
        return None
    from_inferred = any(item[2] for item in found)
    if categorical:
        votes = Counter()
        sample = {}
        for value, distance, _inf in found:
            votes[_key(value)] += 1
            sample.setdefault(_key(value), value)
        top, count = votes.most_common(1)[0]
        tied = sum(1 for c in votes.values() if c == count) > 1
        share = count / len(found)
        conf = MEDIUM if len(found) >= 2 and share >= 2 / 3 and not tied else LOW
        if from_inferred:
            conf = LOW
        return (sample[top], conf,
                'neighbours-mode:{}/{}'.format(count, len(found)))
    numbers = [(_number(v), d) for v, d, _ in found if _number(v) is not None]
    if not numbers:
        return None
    zero = [n for n, d in numbers if d == 0]
    if zero:
        estimate = sum(zero) / len(zero)
    else:
        weights = [1.0 / (d * d) for _n, d in numbers]
        estimate = sum(n * w for (n, _d), w in zip(numbers, weights)) / sum(weights)
    plain = [n for n, _d in numbers]
    mean = sum(plain) / len(plain)
    spread = (math.sqrt(sum((n - mean) ** 2 for n in plain) / len(plain)) / abs(mean)
              if mean else float('inf'))
    conf = MEDIUM if len(plain) >= 3 and spread <= 0.25 and not from_inferred else LOW
    return (_shape(estimate, info, decimals), conf,
            'neighbours-idw:{}'.format(len(plain)))


# ------------------------------------------------- what is not worth filling
def filled_share(values) -> float:
    values = list(values)
    return sum(not is_missing(v) for v in values) / len(values) if values else 1.0


def open_data_schema(field_names) -> bool:
    """True for an OpenStreetMap or Overture export, recognised from its field names."""
    names = {str(n).casefold() for n in field_names}
    return bool(names & _OSM_MARKERS) or ({'subtype', 'class'} <= names and bool(names & {'source', 'sources'}))


def optional_share(field_names) -> float:
    """Below this filled share an attribute is optional."""
    return OPEN_DATA_SHARE if open_data_schema(field_names) else OPTIONAL_SHARE


def is_optional(values, share=OPTIONAL_SHARE) -> bool:
    """An attribute filled in fewer than half the features (or, in OSM/Overture data, not nearly
    all of them) is optional: tags, notes, secondary names. Its empty cells are not errors."""
    values = list(values)
    return len(values) >= OPTIONAL_MIN_ROWS and filled_share(values) < share


def _has_geometry_name(info, records):
    name = info.name.casefold()
    return info.numeric and any(pattern.search(name) and any(metric in r.metrics for r in records)
                                for pattern, metric in _NAME_RULES)


def optional_fields(fields: Sequence[FieldInfo], records: Sequence[Record]) -> List[str]:
    """Fields left alone: optional, and not an empty measure column the geometry can fill."""
    share = optional_share(info.name for info in fields)
    return [info.name for info in fields
            if is_optional((r.values.get(info.name) for r in records), share)
            and not _has_geometry_name(info, records)]


def identifier_like(info, records, missing=()) -> bool:
    """Names, codes and identifiers: copying a neighbour's value would be wrong."""
    known = [r.values.get(info.name) for r in records
             if r.fid not in missing and not is_missing(r.values.get(info.name))]
    if len(known) < MIN_EVIDENCE:
        return False
    if info.numeric:   # measures are never identifiers; integer codes only by name
        if not (info.integer and _ID.search(info.name.casefold())):
            return False
    if len({_key(v) for v in known}) / len(known) >= UNIQUE_SHARE:
        return True
    texts = [str(v).strip() for v in known if isinstance(v, str)]
    return bool(texts) and sum(bool(_CODE.match(t)) for t in texts) >= 0.8 * len(texts)


# -------------------------------------------------------------------- driver
def plan_fills(fields: Sequence[FieldInfo], records: Sequence[Record], passes: int = 3):
    """Return (fills, unresolved) where unresolved is a list of (fid, field)."""
    by_fid = {r.fid: r for r in records}
    fills: List[Fill] = []
    unresolved: List[Tuple[int, str]] = []
    skip = set(optional_fields(fields, records))
    for info in fields:
        if info.name in skip:
            continue
        missing = {r.fid for r in records if is_missing(r.values.get(info.name))}
        if not missing:
            continue
        decimals = _decimals(r.values.get(info.name) for r in records if r.fid not in missing)
        todo = sorted(missing)
        done: Dict[int, Fill] = {}

        rule = _geometry_rule(info, records, missing)
        if rule:
            metric, factor, conf, reason = rule
            for fid in todo:
                m = by_fid[fid].metrics.get(metric)
                if m is not None and math.isfinite(m):
                    done[fid] = Fill(fid, info.name, _shape(m * factor, info, max(decimals, 2)
                                                             if not info.integer else 0),
                                     'geometry', conf, reason)
            todo = [f for f in todo if f not in done]

        if todo:
            dep = _dependency_rule(info, fields, records, missing)
            if dep:
                source, original, support = dep
                for fid in todo:
                    d = by_fid[fid].values.get(source)
                    if is_missing(d) or _key(d) not in original:
                        continue
                    n = support[_key(d)]
                    done[fid] = Fill(fid, info.name, original[_key(d)], 'dependency',
                                     HIGH if n >= 2 else MEDIUM,
                                     'dependency:{}:{}'.format(source, n))
                todo = [f for f in todo if f not in done]

        if todo:
            seq = _sequence_rule(info, records, missing)
            if seq:
                kind, start, prefix, width, conf = seq
                for offset, fid in enumerate(todo):
                    number = start + offset
                    value = number if kind == 'int' else '{}{}'.format(
                        prefix, str(number).zfill(width) if width else number)
                    done[fid] = Fill(fid, info.name, value, 'sequence', conf,
                                     'sequence:{}'.format(start))
                todo = []

        if todo and not identifier_like(info, records, missing):
            categorical = _categorical(info, records)
            current = {r.fid: (r.values.get(info.name), False) for r in records}
            for fid, fill in done.items():
                current[fid] = (fill.value, True)
            for _ in range(passes):
                progress = []
                for fid in todo:
                    got = _neighbour_value(info, by_fid[fid], current, categorical, decimals)
                    if got is None:
                        continue
                    value, conf, reason = got
                    done[fid] = Fill(fid, info.name, value, 'neighbours', conf, reason)
                    progress.append(fid)
                for fid in progress:
                    current[fid] = (done[fid].value, True)
                todo = [f for f in todo if f not in done]
                if not progress or not todo:
                    break

        fills.extend(done[f] for f in sorted(done))
        unresolved.extend((fid, info.name) for fid in todo)
    return fills, unresolved


def summarize(fills, unresolved):
    counts = Counter(f.confidence for f in fills)
    return {
        'filled': len(fills),
        HIGH: counts.get(HIGH, 0),
        MEDIUM: counts.get(MEDIUM, 0),
        LOW: counts.get(LOW, 0),
        'unresolved': len(unresolved),
        'by_method': dict(Counter(f.method for f in fills)),
    }
