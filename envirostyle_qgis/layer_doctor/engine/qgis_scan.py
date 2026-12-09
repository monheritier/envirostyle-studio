"""Read-only QGIS adapter for Layer Doctor v1.0.3.

All providers are accessed through read APIs. No editing sessions, writes,
geometry replacement, layer addition/removal or processing fixes are used.
All detections are *candidates* until confirmed by an expert.
"""
import hashlib
import os
from collections import defaultdict
from math import floor

from qgis.core import (
    NULL, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry,
    QgsPointXY, QgsProject, QgsRasterLayer, QgsRectangle, QgsVectorLayer,
)

from .geometry_math import Endpoint, near_points, propose_gaps
from .models import Issue, ScanSettings
from .raster_math import enclosed_nodata


def _problem(layer, rule, severity, title, explanation, guidance,
             feature_ids=(), geometry=None, preview=None, evidence=None):
    return Issue(
        rule=rule, severity=severity, title=title,
        layer_id=layer.id(), layer_name=layer.name(),
        explanation=explanation, guidance=guidance,
        feature_ids=tuple(feature_ids), evidence=evidence or {},
        geometry=geometry, preview=preview, crs=layer.crs(),
    )


def _is_null(value):
    if value is None:
        return True
    try:
        if value == NULL:
            return True
    except (TypeError, ValueError):
        pass
    if hasattr(value, "isNull"):
        try:
            return bool(value.isNull())
        except (TypeError, AttributeError):
            pass
    return False


def _geometry_kind(geometry):
    try:
        return int(geometry.type())
    except (ValueError, TypeError):
        return -1


def _metric_transform(layer):
    """Return a source -> local UTM transform for short-range QC, or None.

    This is deliberately unavailable for very broad datasets and polar regions.
    No degree-as-metre shortcut is used.
    """
    crs = layer.crs()
    if not crs.isValid():
        return None
    try:
        project = QgsProject.instance()
        wgs = QgsCoordinateReferenceSystem("EPSG:4326")
        to_wgs = QgsCoordinateTransform(crs, wgs, project.transformContext())
        extent = layer.extent()
        bounds = [
            to_wgs.transform(QgsPointXY(extent.xMinimum(), extent.yMinimum())),
            to_wgs.transform(QgsPointXY(extent.xMaximum(), extent.yMaximum())),
        ]
        if abs(bounds[1].x() - bounds[0].x()) > 8 or abs(bounds[1].y() - bounds[0].y()) > 12:
            return None
        center = to_wgs.transform(QgsPointXY(extent.center()))
        lat, lon = center.y(), center.x()
        if not (-80 <= lat <= 84 and -180 <= lon <= 180):
            return None
        zone = max(1, min(60, floor((lon + 180.0) / 6.0) + 1))
        epsg = 32600 + zone if lat >= 0 else 32700 + zone
        metric = QgsCoordinateReferenceSystem("EPSG:{}".format(epsg))
        if not metric.isValid():
            return None
        return QgsCoordinateTransform(crs, metric, project.transformContext())
    except (RuntimeError, ValueError, OverflowError):
        return None


def _line_parts(geometry):
    try:
        lines = geometry.asMultiPolyline() if geometry.isMultipart() else [geometry.asPolyline()]
        return [part for part in lines if len(part) >= 2]
    except (TypeError, RuntimeError):
        return []


def _line_endpoints(feature_id, part_num, points, to_metric):
    output = []
    for is_start, point, neighbor in (
        (True, points[0], points[1]), (False, points[-1], points[-2]),
    ):
        p = to_metric.transform(QgsPointXY(point))
        n = to_metric.transform(QgsPointXY(neighbor))
        output.append(Endpoint(
            feature_id=feature_id, part=part_num, is_start=is_start,
            x=p.x(), y=p.y(), interior_dx=n.x() - p.x(),
            interior_dy=n.y() - p.y(), source_x=point.x(), source_y=point.y(),
        ))
    return output


def _gap_issue(layer, candidate):
    a, b = candidate.first, candidate.second
    line = QgsGeometry.fromPolylineXY([
        QgsPointXY(a.source_x, a.source_y), QgsPointXY(b.source_x, b.source_y)
    ])
    return _problem(
        layer, "LINE_TERMINAL_GAP", "warning", "Possible disconnected line ends",
        "Two outward-facing terminals are {:.2f} m apart. This may indicate an "
        "incomplete road, river or network; legitimate termini are also possible.".format(candidate.distance),
        "Inspect the highlighted endpoints and authoritative reference data. "
        "If they must connect, use QGIS vertex/snapping tools manually with an "
        "appropriate tolerance. The dashed segment is only an illustration.",
        (a.feature_id, b.feature_id), geometry=line, preview=line,
        evidence={"distance_m": candidate.distance, "alignment_heuristic": candidate.alignment},
    )


def _polygon_holes(layer, features, settings):
    if not features or len(features) > 400:
        return []
    to_metric = _metric_transform(layer)
    if to_metric is None:
        return []
    try:
        union = QgsGeometry.unaryUnion(features)
        if union.isNull() or union.isEmpty():
            return []
        polygon_parts = union.asMultiPolygon() if union.isMultipart() else [union.asPolygon()]
        found = []
        for polygon in polygon_parts:
            for ring in polygon[1:]:
                hole = QgsGeometry.fromPolygonXY([ring])
                projected = QgsGeometry(hole)
                projected.transform(to_metric)
                area = projected.area()
                if 0 < area <= settings.max_polygon_hole_m2:
                    found.append(_problem(
                        layer, "POLYGON_ENCLOSED_GAP", "info", "Possible enclosed polygon gap",
                        "An enclosed space of {:.1f} m2 appears inside the union of the "
                        "sampled polygons. It may be intentional (water, courtyard, exclusion).".format(area),
                        "Inspect land-use context and coverage requirements. If the area "
                        "must be covered, edit manually in a copy of the source dataset.",
                        geometry=hole, preview=hole, evidence={"area_m2": round(area, 1)},
                    ))
                if len(found) >= settings.max_issues_per_rule:
                    return found
        return found
    except (RuntimeError, TypeError, ValueError):
        return []


def _vector_issues(layer, settings):
    issues = []
    kind = int(layer.geometryType())
    to_metric = _metric_transform(layer) if kind in (0, 1) else None
    endpoints, candidate_points, point_sources, polygon_geoms = [], [], {}, []
    signatures, null_counts, required_fields, row_signatures = {}, defaultdict(int), set(), {}
    required_null_fids = defaultdict(list)
    fields = list(layer.fields())
    for i, field in enumerate(fields):
        # QGIS automatically exposes constraints, but the enum container
        # differs across some versions. Fall back to an informational count.
        try:
            from qgis.core import QgsFieldConstraints
            not_null = getattr(QgsFieldConstraints, 'ConstraintNotNull', None)
            if not_null is None:
                not_null = QgsFieldConstraints.Constraint.ConstraintNotNull
            if field.constraints().constraints() & not_null:
                required_fields.add(i)
        except (AttributeError, TypeError):
            continue
    scanned, null_geometries = 0, 0
    invalid_count, duplicate_count = 0, 0
    for feature in layer.getFeatures():
        if scanned >= settings.max_features_per_layer:
            break
        scanned += 1
        fid = int(feature.id())
        attributes = feature.attributes()
        for i, val in enumerate(attributes):
            if _is_null(val):
                null_counts[i] += 1
                if i in required_fields and len(required_null_fids[i]) < 8:
                    required_null_fids[i].append(fid)
        if len(attributes) <= 16:
            # Attribute-only signatures are *potential* duplicate rows.
            signature = hashlib.blake2b(repr(attributes).encode("utf-8"), digest_size=12).digest()
            if signature in row_signatures and len(row_signatures) < settings.max_features_per_layer:
                if len([v for v in issues if v.rule == "DUPLICATE_ROW"]) < 5:
                    issues.append(_problem(
                        layer, "DUPLICATE_ROW", "info", "Identical attribute values",
                        "Two features have the same attribute values. Geometries may differ.",
                        "Compare their business identifiers before treating them as duplicate records.",
                        (row_signatures[signature], fid),
                    ))
            else:
                row_signatures[signature] = fid
        if kind == 4:  # NullGeometry / non-spatial attribute table
            continue
        geometry = feature.geometry()
        if geometry.isNull() or geometry.isEmpty():
            null_geometries += 1
            if null_geometries <= 5:
                issues.append(_problem(
                    layer, "EMPTY_GEOMETRY", "warning", "Empty or missing geometry",
                    "A feature has no usable spatial geometry.",
                    "Open its attributes and verify whether a spatial location is expected.", (fid,),
                ))
            continue
        if kind in (1, 2):
            try:
                if not geometry.isGeosValid() and invalid_count < settings.max_issues_per_rule:
                    invalid_count += 1
                    issues.append(_problem(
                        layer, "INVALID_GEOMETRY", "warning", "Invalid geometry",
                        "The geometry fails the GEOS validity check.",
                        "Run QGIS Check Validity on this feature. Inspect and repair manually in a copy.",
                        (fid,), geometry=QgsGeometry(geometry),
                    ))
            except (RuntimeError, TypeError):
                pass
        try:
            signature = hashlib.blake2b(bytes(geometry.asWkb()), digest_size=16).digest()
            if signature in signatures and duplicate_count < settings.max_issues_per_rule:
                duplicate_count += 1
                issues.append(_problem(
                    layer, "EXACT_DUPLICATE_GEOMETRY", "info", "Identical stored geometry",
                    "Two records have byte-identical geometry, which may be intentional.",
                    "Compare attributes and feature identifiers before removing any duplicate.",
                    (signatures[signature], fid), geometry=QgsGeometry(geometry),
                ))
            else:
                signatures[signature] = fid
        except (TypeError, RuntimeError, ValueError):
            pass
        if kind == 1:
            try:
                if geometry.length() <= 0.000000000001:
                    issues.append(_problem(
                        layer, "ZERO_LENGTH_LINE", "warning", "Zero-length line",
                        "The line has no measurable length in its source coordinate space.",
                        "Inspect vertices; correct the geometry manually if the feature is needed.",
                        (fid,), geometry=QgsGeometry(geometry),
                    ))
                if to_metric is not None:
                    for part_num, part in enumerate(_line_parts(geometry)):
                        endpoints.extend(_line_endpoints(fid, part_num, part, to_metric))
            except (RuntimeError, ValueError, TypeError):
                pass
        elif kind == 0 and to_metric is not None:
            try:
                parts = geometry.asMultiPoint() if geometry.isMultipart() else [geometry.asPoint()]
                for p in parts:
                    metric = to_metric.transform(QgsPointXY(p))
                    candidate_points.append((fid, metric.x(), metric.y()))
                    point_sources.setdefault(fid, QgsPointXY(p))
            except (RuntimeError, ValueError, TypeError):
                pass
        elif kind == 2 and len(polygon_geoms) < 401:
            try:
                if geometry.isGeosValid():
                    polygon_geoms.append(QgsGeometry(geometry))
            except (RuntimeError, TypeError):
                pass
    if scanned == 0:
        issues.append(_problem(
            layer, "EMPTY_LAYER", "info", "Layer has no features",
            "No features were returned by the provider for this layer.",
            "Check whether an empty dataset is expected or an active filter is hiding records.",
        ))
    total = int(layer.featureCount())
    if total > scanned or (total < 0 and scanned >= settings.max_features_per_layer):
        issues.append(_problem(
            layer, "PARTIAL_SCAN", "info", "Partial feature scan",
            "Checked {} features (maximum {}); the full dataset was not validated.".format(
                scanned, settings.max_features_per_layer),
            "Increase the feature limit or inspect a filtered subset to check more records.",
            evidence={"sampled_features": scanned, "reported_feature_count": total},
        ))
    # Report required missing values once per FIELD, not once per feature.
    # Optional NULLs are not errors. Group them into ONE optional review row
    # per layer to avoid flooding the issue list (e.g. 35 mostly empty columns).
    for i in sorted(required_fields):
        count = null_counts.get(i, 0)
        if count:
            issues.append(_problem(
                layer, "REQUIRED_FIELD_NULL", "warning", "Required field contains nulls",
                "Required field '{}' contains {}/{} null values in the sample.".format(
                    fields[i].name(), count, scanned),
                "Verify the correct source values and review the field in the QGIS attribute table."
                " Any proposed change requires a separate user confirmation.",
                tuple(required_null_fids[i]),
                evidence={"field": fields[i].name(), "nulls": count, "sampled": scanned},
            ))
    optional = [
        {"field": fields[i].name(), "nulls": count, "sampled": scanned,
         "percentage": round(100.0 * count / scanned, 1)}
        for i, count in sorted(null_counts.items())
        if scanned and i not in required_fields and count / scanned >= 0.5
    ]
    if optional:
        issues.append(_problem(
            layer, "OPTIONAL_FIELDS_MISSING", "info", "Optional fields with missing values",
            "{} optional fields have missing values in the sampled records."
            " Empty optional fields can be perfectly valid.".format(len(optional)),
            "Inspect the fields before deciding whether any value needs correction."
            " Layer Doctor will never invent values or fill fields without confirmation.",
            evidence={"fields": optional, "sampled": scanned,
                      "partial": total > scanned or (total < 0 and scanned >= settings.max_features_per_layer)},
        ))
    if kind == 1:
        if to_metric is None:
            issues.append(_problem(
                layer, "DISTANCE_CHECK_SKIPPED", "info", "Metric distance check unavailable",
                "No usable local metric projection was found (missing CRS, polar or very broad extent).",
                "Use a valid local CRS and a geographically restricted layer for gap detection.",
            ))
        else:
            for candidate in propose_gaps(
                endpoints, settings.line_gap_m, limit=settings.max_issues_per_rule,
            ):
                issues.append(_gap_issue(layer, candidate))
    elif kind == 0 and to_metric is not None:
        for left, right, dist in near_points(
            candidate_points, settings.point_duplicate_m, limit=settings.max_issues_per_rule,
        ):
            p = point_sources.get(right)
            if p is None:
                continue
            issues.append(_problem(
                layer, "NEARBY_POINTS", "info", "Possible duplicate points",
                "Two features are {:.2f} m apart. Co-location may be intentional.".format(dist),
                "Compare IDs, dates and measurement attributes before considering a merge.",
                (left, right), geometry=QgsGeometry.fromPointXY(p),
                evidence={"distance_m": dist},
            ))
    elif kind == 2:
        if len(polygon_geoms) <= 400 and (total < 0 or total <= scanned):
            issues.extend(_polygon_holes(layer, polygon_geoms, settings))
        else:
            issues.append(_problem(
                layer, "GAP_CHECK_SKIPPED", "info", "Polygon gap check limited",
                "Whole-coverage gap analysis requires at most 400 polygons in this release.",
                "Filter the layer to a smaller local area and repeat. Small polygon holes can be legitimate.",
            ))
    return issues


def _raster_issues(layer, settings):
    issues = []
    provider = layer.dataProvider()
    if provider is None or layer.bandCount() < 1:
        return [_problem(layer, "RASTER_NO_BANDS", "warning", "Raster has no readable bands",
                         "No usable pixel band could be inspected.",
                         "Check the raster source and provider settings.")]
    path = layer.source().split("|")[0]
    is_local = layer.providerType().lower() == "gdal" and os.path.isfile(path)
    if not is_local:
        issues.append(_problem(
            layer, "RASTER_SAMPLE_SKIPPED", "info", "Pixel scan skipped for remote/virtual raster",
            "Only local GDAL-backed files are sampled in this development preview.",
            "Inspect the source directly if you need raster NoData analysis.",
        ))
        return issues
    try:
        extent = layer.extent()
        side = settings.raster_sample_size
        block = provider.block(1, extent, side, side)
        if block is None or not block.isValid():
            raise RuntimeError("Invalid raster overview")
        mask = [[bool(block.isNoData(r, c)) for c in range(side)] for r in range(side)]
        for r0, c0, r1, c1, count in enclosed_nodata(mask, limit=settings.max_issues_per_rule):
            xmin = extent.xMinimum() + (c0 / side) * extent.width()
            xmax = extent.xMinimum() + ((c1 + 1) / side) * extent.width()
            ymin = extent.yMaximum() - ((r1 + 1) / side) * extent.height()
            ymax = extent.yMaximum() - (r0 / side) * extent.height()
            geom = QgsGeometry.fromRect(QgsRectangle(xmin, ymin, xmax, ymax))
            issues.append(_problem(
                layer, "RASTER_INTERNAL_NODATA", "info", "Possible internal NoData region",
                "A {}-cell enclosed NoData patch was found in the {}x{} preview grid, "
                "not at original pixel resolution.".format(count, side, side),
                "Inspect the original raster, mask and acquisition coverage. Do not interpolate automatically.",
                geometry=geom, preview=geom,
                evidence={"overview_cells": count, "sampling_grid": side},
            ))
    except (RuntimeError, TypeError, ValueError) as exc:
        issues.append(_problem(
            layer, "RASTER_READ_FAILED", "info", "Raster sampling not available",
            "The raster overview could not be read: {}".format(str(exc)[:180]),
            "Check provider support; other layers can still be scanned.",
        ))
    return issues


def scan_layer(layer, settings=None):
    """Scan a single QgsMapLayer without changing QGIS project or layer data."""
    settings = settings or ScanSettings()
    if not layer.isValid():
        return [_problem(layer, "BROKEN_LAYER", "warning", "Layer source is unavailable",
                         "QGIS cannot read this layer with its current source settings.",
                         "Locate the original file/service and repair the source path manually.")]
    issues = []
    # Attribute-only tables have no spatial CRS by design. Do not flag as bad data.
    is_attribute_table = isinstance(layer, QgsVectorLayer) and int(layer.geometryType()) == 4
    if not is_attribute_table and not layer.crs().isValid():
        issues.append(_problem(
            layer, "MISSING_CRS", "warning", "Missing or invalid CRS",
            "This layer has no valid coordinate reference system.",
            "Identify its original CRS from authoritative metadata. Do not assign one by guessing.",
        ))
    if isinstance(layer, QgsVectorLayer):
        issues.extend(_vector_issues(layer, settings))
    elif isinstance(layer, QgsRasterLayer):
        issues.extend(_raster_issues(layer, settings))
    else:
        issues.append(_problem(
            layer, "UNSUPPORTED_LAYER_TYPE", "info", "Specialized check not yet available",
            "This layer type currently receives only project-level source and CRS validation.",
            "Use the corresponding QGIS validation tools until Layer Doctor supports this provider.",
        ))
    return issues
