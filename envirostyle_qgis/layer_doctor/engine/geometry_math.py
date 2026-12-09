"""Pure-Python, deterministic geometry heuristics (no Qt/QGIS dependency)."""
from dataclasses import dataclass
from math import floor, hypot


@dataclass(frozen=True)
class Endpoint:
    feature_id: int
    part: int
    is_start: bool
    x: float
    y: float
    interior_dx: float
    interior_dy: float
    source_x: float
    source_y: float


@dataclass(frozen=True)
class Candidate:
    first: Endpoint
    second: Endpoint
    distance: float
    alignment: float


def _unit(dx, dy):
    norm = hypot(dx, dy)
    return (dx / norm, dy / norm) if norm > 1e-12 else (0.0, 0.0)


def propose_gaps(endpoints, max_distance, min_distance=0.02, min_alignment=0.35, limit=80):
    """Candidate terminal-to-terminal gaps, not proof of missing road/river segments.

    Endpoints are metric-planar (e.g. locally projected UTM), with vectors pointing
    from the endpoint into its own feature. Only outward-facing terminal pairs
    are considered. Spatial hashing prevents an O(n^2) search.
    """
    if max_distance <= min_distance or limit <= 0:
        return []
    cells = {}
    result = []
    for i, a in enumerate(endpoints):
        cx, cy = floor(a.x / max_distance), floor(a.y / max_distance)
        for gx in (cx - 1, cx, cx + 1):
            for gy in (cy - 1, cy, cy + 1):
                for j in cells.get((gx, gy), []):
                    b = endpoints[j]
                    if a.feature_id == b.feature_id:
                        continue
                    dx, dy = b.x - a.x, b.y - a.y
                    distance = hypot(dx, dy)
                    if not (min_distance < distance <= max_distance):
                        continue
                    gap_x, gap_y = dx / distance, dy / distance
                    a_in_x, a_in_y = _unit(a.interior_dx, a.interior_dy)
                    b_in_x, b_in_y = _unit(b.interior_dx, b.interior_dy)
                    if (a_in_x, a_in_y) == (0.0, 0.0) or (b_in_x, b_in_y) == (0.0, 0.0):
                        continue
                    # Endpoint outward points opposite the direction toward its own interior.
                    toward_b = -a_in_x * gap_x - a_in_y * gap_y
                    toward_a = b_in_x * gap_x + b_in_y * gap_y
                    if min(toward_a, toward_b) < min_alignment:
                        continue
                    result.append(Candidate(b, a, round(distance, 4), round(min(toward_a, toward_b), 3)))
        cells.setdefault((cx, cy), []).append(i)
    result.sort(key=lambda c: (-c.alignment, c.distance, c.first.feature_id, c.second.feature_id))
    # Keep one best pairing per terminal in this first release to prevent floods.
    output, used = [], set()
    for candidate in result:
        k1 = (candidate.first.feature_id, candidate.first.part, candidate.first.is_start)
        k2 = (candidate.second.feature_id, candidate.second.part, candidate.second.is_start)
        if k1 in used or k2 in used:
            continue
        used.update((k1, k2))
        output.append(candidate)
        if len(output) >= limit:
            break
    return output


def near_points(points, radius, limit=80):
    """Return pairs of (feature_id, x, y) inside radius, excluding same feature."""
    if radius <= 0 or limit <= 0:
        return []
    cells, result = {}, []
    for i, (fid, x, y) in enumerate(points):
        cx, cy = floor(x / radius), floor(y / radius)
        for gx in (cx - 1, cx, cx + 1):
            for gy in (cy - 1, cy, cy + 1):
                for j in cells.get((gx, gy), []):
                    pfid, px, py = points[j]
                    if fid == pfid:
                        continue
                    d = hypot(x - px, y - py)
                    if d <= radius:
                        result.append((pfid, fid, round(d, 4)))
                        if len(result) >= limit:
                            return result
        cells.setdefault((cx, cy), []).append(i)
    return result
