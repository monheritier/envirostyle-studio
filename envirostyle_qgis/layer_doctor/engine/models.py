"""In-memory diagnostic models. Geometry is transient and never persisted."""
from dataclasses import dataclass, field
from typing import Any, Optional, Tuple


@dataclass
class Issue:
    rule: str
    severity: str
    title: str
    layer_id: str
    layer_name: str
    explanation: str
    guidance: str
    feature_ids: Tuple[int, ...] = ()
    evidence: dict = field(default_factory=dict)
    geometry: Optional[Any] = None
    preview: Optional[Any] = None
    crs: Optional[Any] = None


@dataclass
class ScanSettings:
    line_gap_m: float = 2.0
    point_duplicate_m: float = 0.20
    max_polygon_hole_m2: float = 10000.0
    max_features_per_layer: int = 2000
    max_issues_per_rule: int = 80
    raster_sample_size: int = 96
