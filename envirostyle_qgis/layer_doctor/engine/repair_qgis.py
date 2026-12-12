"""One-click layer repair for QGIS: analyse, back up, fix, save, undo.

analyse_layer() is read-only and returns a RepairPlan:
- missing attribute values reconstructed by reconstruct.plan_fills();
- invalid geometries made valid (same geometry type kept);
- disconnected line ends within the tolerance snapped together;
- zero-length lines and exact duplicates (same geometry AND attributes) removed.

apply_plan() first writes a GeoPackage backup of the whole layer (a new file,
never overwriting another), then applies every change in one edit command and
saves. undo_repair() puts back what was changed (values, geometries, removed
features) and saves again, but never over a value or geometry the user edited
after the repair: those are left as they are and counted as conflicts.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from qgis.core import (
    Qgis, QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
    QgsDistanceArea, QgsFeature, QgsFields, QgsGeometry, QgsMapLayerStyle, QgsPointXY,
    QgsProject, QgsProviderRegistry, QgsSpatialIndex, QgsVectorFileWriter,
    QgsVectorLayer, QgsWkbTypes,
)

from .geometry_math import Endpoint, propose_gaps
from .qgis_scan import _metric_transform
from .reconstruct import FieldInfo, Record, is_missing, optional_fields, plan_fills, summarize

MAX_FEATURES = 50000
NEIGHBOURS_NEAREST = 6


class RepairError(Exception):
    """The layer cannot be repaired safely.

    ``record`` is set only when a save failed half-way: part of the changes is in
    the data source, and the record can still undo it.
    """

    def __init__(self, message, record=None):
        super().__init__(message)
        self.record = record


@dataclass
class GeometryFix:
    fid: int
    kind: str          # 'invalid' | 'gap'
    geometry: Any      # new QgsGeometry
    reason: str


@dataclass
class Removal:
    fid: int
    kind: str          # 'zero_length' | 'duplicate'
    reason: str


@dataclass
class RepairPlan:
    layer_id: str
    layer_name: str
    fills: list = field(default_factory=list)
    unresolved: list = field(default_factory=list)
    optional: list = field(default_factory=list)     # optional attributes, left as they are
    geometry_fixes: List[GeometryFix] = field(default_factory=list)
    removals: List[Removal] = field(default_factory=list)
    empty_geometries: List[int] = field(default_factory=list)
    unfixable_geometries: List[int] = field(default_factory=list)
    feature_count: int = 0

    @property
    def summary(self):
        out = summarize(self.fills, self.unresolved)
        out.update({
            'geometry_invalid': sum(g.kind == 'invalid' for g in self.geometry_fixes),
            'geometry_gaps': sum(g.kind == 'gap' for g in self.geometry_fixes),
            'removals': len(self.removals),
            'empty_geometries': len(self.empty_geometries),
            'unfixable_geometries': len(self.unfixable_geometries),
        })
        return out

    def has_changes(self, include_low=True):
        fills = self.fills if include_low else [f for f in self.fills if f.confidence != 'low']
        return bool(fills or self.geometry_fixes or self.removals)


@dataclass
class RepairRecord:
    """Everything needed to put the layer back exactly as it was."""
    layer_id: str
    backup_path: str
    old_values: Dict[tuple, Any] = field(default_factory=dict)      # (fid, index) -> value
    old_geometries: Dict[int, Any] = field(default_factory=dict)    # fid -> QgsGeometry
    removed: List[Any] = field(default_factory=list)                # QgsFeature copies
    new_values: Dict[tuple, Any] = field(default_factory=dict)      # what the repair wrote
    new_geometries: Dict[int, Any] = field(default_factory=dict)
    changed_values: int = 0
    changed_geometries: int = 0
    conflicts: int = 0          # set by undo_repair: user edits left untouched


# ------------------------------------------------------------------ helpers
def _is_null(value):
    if value is None:
        return True
    try:
        from qgis.core import NULL
        if value == NULL:
            return True
    except (TypeError, ValueError, ImportError):
        pass
    if hasattr(value, 'isNull'):
        try:
            return bool(value.isNull())
        except (TypeError, AttributeError):
            pass
    return False


def _plain(value):
    """QVariant/NULL -> None; everything else unchanged."""
    return None if _is_null(value) else value


def _field_infos(layer):
    """Editable, real (not virtual/joined, not primary-key) fields."""
    fields = layer.fields()
    pks = set(layer.primaryKeyAttributes() or [])
    real = _real_origins()
    infos = {}
    for index, fld in enumerate(fields):
        if fields.fieldOrigin(index) not in real:
            continue    # virtual (expression) or joined field: not stored in this layer
        if index in pks or fld.name().casefold() == 'fid':
            continue
        infos[index] = FieldInfo(fld.name(), numeric=fld.isNumeric(),
                                 integer=fld.isNumeric() and fld.precision() == 0
                                 and fld.typeName().casefold().startswith(('int', 'integer', 'long', 'short', 'smallint', 'bigint')))
    return infos


def _real_origins():
    """Provider/edit field origins across QGIS 3.34 .. 4.x enum layouts."""
    found = []
    for holder in (getattr(Qgis, 'FieldOrigin', None), getattr(QgsFields, 'FieldOrigin', None), QgsFields):
        if holder is None:
            continue
        for name in ('Provider', 'Edit', 'OriginProvider', 'OriginEdit'):
            value = getattr(holder, name, None)
            if value is not None and value not in found:
                found.append(value)
    return found


def _distance_area(layer):
    da = QgsDistanceArea()
    da.setSourceCrs(layer.crs(), QgsProject.instance().transformContext())
    ellipsoid = QgsProject.instance().ellipsoid()
    da.setEllipsoid(ellipsoid if ellipsoid and ellipsoid.upper() != 'NONE' else 'EPSG:7030')
    return da


def _metrics(geometry, kind, da, to_wgs):
    out = {}
    if geometry is None or geometry.isNull() or geometry.isEmpty():
        return out
    try:
        if kind == Qgis.GeometryType.Polygon:
            out['area'] = da.measureArea(geometry)
            out['perimeter'] = da.measurePerimeter(geometry)
            out['area_planar'] = geometry.area()
        elif kind == Qgis.GeometryType.Line:
            out['length'] = da.measureLength(geometry)
            out['length_planar'] = geometry.length()
        centre = geometry.pointOnSurface() if kind == Qgis.GeometryType.Polygon else geometry.centroid()
        if not centre.isNull():
            p = centre.asPoint()
            out['x'], out['y'] = p.x(), p.y()
            if to_wgs is not None:
                w = to_wgs.transform(QgsPointXY(p))
                out['lon'], out['lat'] = w.x(), w.y()
    except (RuntimeError, ValueError, TypeError):
        pass
    return {k: float(v) for k, v in out.items() if v == v}


def _coerce(geometry, layer):
    """makeValid result -> the layer's geometry type, or None."""
    target = layer.wkbType()
    gtype = QgsWkbTypes.geometryType(target)
    fixed = geometry.makeValid()
    if fixed.isNull() or fixed.isEmpty():
        return None
    if fixed.type() != gtype or QgsWkbTypes.isMultiType(fixed.wkbType()) != QgsWkbTypes.isMultiType(target):
        parts = [g for g in fixed.coerceToType(target) if not g.isNull() and not g.isEmpty()]
        if not parts:
            return None
        if len(parts) == 1:
            fixed = parts[0]
        elif QgsWkbTypes.isMultiType(target):
            fixed = QgsGeometry.collectGeometry(parts)
            fixed = fixed.coerceToType(target)[0] if fixed.wkbType() != target else fixed
        else:   # single-part layer: keep the dominant part
            measure = (lambda g: g.area()) if gtype == Qgis.GeometryType.Polygon else (lambda g: g.length())
            fixed = max(parts, key=measure)
    if not fixed.isGeosValid():
        return None
    return fixed


def _line_parts(geometry):
    try:
        lines = geometry.asMultiPolyline() if geometry.isMultipart() else [geometry.asPolyline()]
        return [part for part in lines]
    except (TypeError, RuntimeError, ValueError):
        return []


# ----------------------------------------------------------------- analysis
def analyse_layer(layer, line_gap_m=2.0, feedback=None) -> RepairPlan:
    if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
        raise RepairError('Select a valid vector layer.')
    total = layer.featureCount()
    if total > MAX_FEATURES:
        raise RepairError('Layer has {} features: the automatic repair works up to {}. '
                          'Filter or split the layer first.'.format(total, MAX_FEATURES))
    plan = RepairPlan(layer.id(), layer.name())
    kind = QgsWkbTypes.geometryType(layer.wkbType())
    spatial = kind in (Qgis.GeometryType.Point, Qgis.GeometryType.Line, Qgis.GeometryType.Polygon)
    infos = _field_infos(layer)
    da = _distance_area(layer) if spatial else None
    to_wgs = None
    if spatial and layer.crs().isValid():
        to_wgs = QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem('EPSG:4326'),
                                        QgsProject.instance().transformContext())
    pk_like = {i for i in range(layer.fields().count()) if i not in infos}
    features = {}
    working = {}
    seen = {}
    for feature in layer.getFeatures():
        fid = int(feature.id())
        features[fid] = QgsFeature(feature)
        geom = QgsGeometry(feature.geometry()) if spatial else None
        if spatial:
            if geom is None or geom.isNull() or geom.isEmpty():
                plan.empty_geometries.append(fid)
                geom = None
            else:
                if kind in (Qgis.GeometryType.Line, Qgis.GeometryType.Polygon) and not geom.isGeosValid():
                    fixed = _coerce(geom, layer)
                    if fixed is None:
                        plan.unfixable_geometries.append(fid)
                    else:
                        plan.geometry_fixes.append(GeometryFix(fid, 'invalid', fixed,
                                                               'makeValid'))
                        geom = fixed
                if kind == Qgis.GeometryType.Line and geom is not None and geom.length() <= 1e-12:
                    plan.removals.append(Removal(fid, 'zero_length', 'zero-length line'))
                    plan.geometry_fixes = [g for g in plan.geometry_fixes if g.fid != fid]
                    continue
        # Exact duplicate: identical geometry and identical real attributes.
        attrs = [a for i, a in enumerate(feature.attributes()) if i not in pk_like]
        wkb = bytes(geom.asWkb()) if geom is not None else b''
        sig = hashlib.blake2b(repr(attrs).encode('utf-8') + wkb, digest_size=16).digest()
        if sig in seen:
            plan.removals.append(Removal(fid, 'duplicate', 'duplicate of {}'.format(seen[sig])))
            plan.geometry_fixes = [g for g in plan.geometry_fixes if g.fid != fid]
            continue
        seen[sig] = fid
        working[fid] = geom

    # Snap disconnected line ends (on the repaired geometries).
    if kind == Qgis.GeometryType.Line and line_gap_m > 0:
        _plan_gaps(layer, working, plan, line_gap_m)

    # Records for attribute reconstruction.
    index = QgsSpatialIndex() if spatial else None
    centres = {}
    if spatial:
        for fid, geom in working.items():
            if geom is None:
                continue
            f = QgsFeature(fid)
            f.setGeometry(geom)
            index.addFeature(f)
            c = geom.pointOnSurface() if kind == Qgis.GeometryType.Polygon else geom.centroid()
            centres[fid] = c.asPoint() if not c.isNull() else None
    records = []
    for fid, geom in working.items():
        feature = features[fid]
        values = {info.name: _plain(feature.attributes()[i]) for i, info in infos.items()}
        rec = Record(fid, values)
        if spatial and geom is not None:
            rec.metrics = _metrics(geom, kind, da, to_wgs)
            if any(is_missing(v) for v in values.values()):
                rec.neighbours = _neighbours(fid, geom, kind, index, working, centres)
        records.append(rec)
    fills, unresolved = plan_fills(list(infos.values()), records)
    plan.optional = optional_fields(list(infos.values()), records)
    # Drop values the field type would reject.
    by_name = {info.name: i for i, info in infos.items()}
    accepted = []
    for fill in fills:
        fld = layer.fields()[by_name[fill.field]]
        try:
            ok = fld.convertCompatible(fill.value)
        except (TypeError, ValueError):
            ok = False
        if ok is False:
            unresolved.append((fill.fid, fill.field))
        else:
            accepted.append(fill)
    plan.fills = accepted
    plan.unresolved = sorted(unresolved)
    plan.feature_count = len(features)
    return plan


def _neighbours(fid, geom, kind, index, working, centres):
    centre = centres.get(fid)
    found = []
    if kind in (Qgis.GeometryType.Polygon, Qgis.GeometryType.Line):
        box = geom.boundingBox()
        box.grow(max(box.width(), box.height()) * 0.001 + 1e-9)
        for other in index.intersects(box):
            if other == fid or working.get(other) is None:
                continue
            og = working[other]
            if geom.intersects(og):
                oc = centres.get(other)
                d = centre.distance(oc) if centre is not None and oc is not None else 1.0
                found.append((other, d))
    if not found and centre is not None:
        for other in index.nearestNeighbor(QgsPointXY(centre), NEIGHBOURS_NEAREST + 1):
            if other == fid or centres.get(other) is None:
                continue
            found.append((other, centre.distance(centres[other])))
        found = found[:NEIGHBOURS_NEAREST]
    return sorted(found, key=lambda x: x[1])


def _plan_gaps(layer, working, plan, line_gap_m):
    to_metric = _metric_transform(layer)
    if to_metric is None:
        return
    endpoints = []
    offsets = {}
    for fid, geom in working.items():
        if geom is None:
            continue
        offset = 0
        for part_num, part in enumerate(_line_parts(geom)):
            offsets[(fid, part_num)] = (offset, len(part))
            if len(part) >= 2:
                for is_start, point, neighbour in ((True, part[0], part[1]), (False, part[-1], part[-2])):
                    p = to_metric.transform(QgsPointXY(point))
                    n = to_metric.transform(QgsPointXY(neighbour))
                    endpoints.append(Endpoint(fid, part_num, is_start, p.x(), p.y(),
                                              n.x() - p.x(), n.y() - p.y(), point.x(), point.y()))
            offset += len(part)
    moved = set()
    changed = {}
    for cand in propose_gaps(endpoints, line_gap_m, limit=10000):
        a, b = cand.first, cand.second
        key_a, key_b = (a.feature_id, a.part, a.is_start), (b.feature_id, b.part, b.is_start)
        if key_a in moved or key_b in moved:
            continue
        # Move b's end onto a's end.
        start, count = offsets[(b.feature_id, b.part)]
        vertex = start if b.is_start else start + count - 1
        geom = changed.get(b.feature_id) or QgsGeometry(working[b.feature_id])
        if not geom.moveVertex(a.source_x, a.source_y, vertex):
            continue
        changed[b.feature_id] = geom
        moved.update((key_a, key_b))
    existing = {g.fid: g for g in plan.geometry_fixes}
    for fid, geom in changed.items():
        working[fid] = geom
        if fid in existing:
            existing[fid].geometry = geom
            existing[fid].reason += ' + snap'
        else:
            plan.geometry_fixes.append(GeometryFix(fid, 'gap', geom, 'snap ≤ {:g} m'.format(line_gap_m)))


# ----------------------------------------------------------------- apply / undo
def unique_path(folder, stem, suffix='.gpkg'):
    """A path in ``folder`` that does not exist yet: stem, stem_2, stem_3...

    Backups and copies are never written over an existing file.
    """
    folder = Path(folder)
    target = folder / '{}{}'.format(stem, suffix)
    n = 2
    while target.exists() or target.with_name(target.name + '-wal').exists():
        target = folder / '{}_{}{}'.format(stem, n, suffix)
        n += 1
    return target


def backup_dir():
    path = Path(QgsApplication.qgisSettingsDirPath()) / 'envirostyle' / 'layer_doctor_backups'
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_copy(layer, target: Path, name=None):
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName = 'GPKG'
    options.fileEncoding = 'UTF-8'
    options.layerName = name or re.sub(r'[^\w-]+', '_', layer.name())[:60] or 'layer'
    if Path(target).exists():
        raise RepairError('Refusing to overwrite an existing file: {}'.format(target))
    result = QgsVectorFileWriter.writeAsVectorFormatV3(
        layer, str(target), QgsProject.instance().transformContext(), options)
    error = result[0]
    if error != QgsVectorFileWriter.WriterError.NoError:
        raise RepairError('Backup failed: {}'.format(result[1] if len(result) > 1 else error))
    return target, options.layerName


def can_edit_in_place(layer):
    """False for read-only sources (WFS, CSV, locked files): repair a copy instead."""
    return bool(layer.supportsEditing()) and not layer.readOnly()


def copy_folder(layer):
    """Next to the original file when that folder is writable, else the profile."""
    import os
    if layer.providerType() == 'ogr':
        parts = QgsProviderRegistry.instance().decodeUri('ogr', layer.source())
        src = Path(parts.get('path') or '')
        if src.is_file() and not str(src).startswith('/vsi') and os.access(src.parent, os.W_OK):
            return src.parent
    folder = backup_dir().parent / 'repaired'
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def make_editable_copy(layer, folder=None):
    """For read-only sources: write a GeoPackage copy with the same style.

    The copy is NOT added to the project: see replace_in_project / add_beside.
    """
    folder = Path(folder) if folder else copy_folder(layer)
    safe = re.sub(r'[^\w-]+', '_', layer.name())[:60] or 'layer'
    target = unique_path(folder, '{}_riparato'.format(safe))
    path, name = write_copy(layer, target, safe)
    copy = QgsVectorLayer('{}|layername={}'.format(path, name), layer.name(), 'ogr')
    if not copy.isValid():
        raise RepairError('The repaired copy could not be opened.')
    style = QgsMapLayerStyle()
    style.readFromLayer(layer)           # symbols, labels, scale ranges, everything
    style.writeToLayer(copy)
    copy.setCrs(layer.crs())
    return copy


@dataclass
class SwapRecord:
    """How to put the original layer back where it was.

    ``layer`` is the original layer object itself, taken out of the project but
    kept alive: a temporary (memory) layer has no file to reopen, so dropping it
    would lose its features. Reopening from ``source`` is only a fallback for
    file-based layers.
    """
    original_id: str
    copy_id: str
    source: str
    provider: str
    name: str
    style: Any
    visible: bool
    layer: Any = None


def is_temporary(layer):
    """True when the layer's data live only in memory (nothing to reopen)."""
    return layer is not None and layer.providerType() == 'memory'


def has_unsaved_edits(layer):
    return layer is not None and layer.isEditable() and layer.isModified()


def _alive(obj):
    if obj is None:
        return False
    try:
        from qgis.PyQt import sip
        return not sip.isdeleted(obj)
    except ImportError:
        return True


def _tree_slot(layer_id):
    root = QgsProject.instance().layerTreeRoot()
    node = root.findLayer(layer_id)
    if node is None:
        return root, 0, True
    parent = node.parent()
    return parent, parent.children().index(node), node.itemVisibilityChecked()


def _put_in_tree(layer, parent, index, visible):
    QgsProject.instance().addMapLayer(layer, False)
    node = parent.insertLayer(index, layer)
    node.setItemVisibilityChecked(visible)
    return node


def add_beside(original, copy):
    """Add the copy just above the original; the original stays."""
    parent, index, visible = _tree_slot(original.id())
    copy.setName(original.name() + ' (riparato)')
    _put_in_tree(copy, parent, index, visible)
    return copy


def replace_in_project(original, copy) -> SwapRecord:
    """Put the copy where the original is (same name, style, position, visibility)
    and take the original out of the project. Its file is never touched."""
    parent, index, visible = _tree_slot(original.id())
    style = QgsMapLayerStyle()
    style.readFromLayer(original)
    if has_unsaved_edits(original):
        raise RepairError('The layer has unsaved edits. Save or discard them in QGIS first.')
    record = SwapRecord(original.id(), copy.id(), original.source(), original.providerType(),
                        original.name(), style, visible)
    copy.setName(original.name())
    _put_in_tree(copy, parent, index, visible)
    # take, not remove: the original stays alive (and keeps its id) for undo.
    record.layer = QgsProject.instance().takeMapLayer(original)
    return record


def restore_original(swap: SwapRecord):
    """Undo replace_in_project: the original comes back in place of the copy."""
    project = QgsProject.instance()
    copy = project.mapLayer(swap.copy_id)
    if has_unsaved_edits(copy):
        raise RepairError('The repaired copy has unsaved edits. Save or discard them in QGIS first, '
                          'so they are not lost when the original comes back.')
    if _alive(swap.layer) and swap.layer.isValid():
        layer = swap.layer          # the very same layer: features, id and style intact
    elif swap.provider == 'memory':
        raise RepairError('The original temporary layer is no longer available; '
                          'the repaired copy stays in the project.')
    else:
        layer = QgsVectorLayer(swap.source, swap.name, swap.provider)
        if not layer.isValid():
            raise RepairError('The original layer could not be reopened: ' + swap.source)
        swap.style.writeToLayer(layer)
    parent, index, visible = _tree_slot(swap.copy_id)
    _put_in_tree(layer, parent, index, swap.visible)
    if project.mapLayer(swap.copy_id) is not None:
        project.removeMapLayer(swap.copy_id)
    return layer


def _same_value(a, b):
    if _is_null(a) or _is_null(b):
        return _is_null(a) and _is_null(b)
    return a == b


def _same_geometry(a, b):
    if a is None or b is None:
        return a is None and b is None
    return QgsGeometry(a).asWkb() == QgsGeometry(b).asWkb()


def _saved_part(layer, record):
    """After a failed save: how many of the record's changes are in the data source."""
    saved = 0
    for (fid, index), new in record.new_values.items():
        feature = layer.getFeature(fid)
        if feature.isValid() and _same_value(feature.attributes()[index], new) \
                and not _same_value(new, record.old_values.get((fid, index))):
            saved += 1
    for fid, geom in record.new_geometries.items():
        feature = layer.getFeature(fid)
        if feature.isValid() and _same_geometry(feature.geometry(), geom):
            saved += 1
    for old in record.removed:
        still = layer.getFeature(old.id())
        if not (still.isValid() and _same_geometry(still.geometry(), old.geometry())):
            saved += 1
    return saved


def _commit_or_explain(layer, was_editing, record, what):
    """commitChanges(); on failure roll back the buffer and say what really happened.

    Providers without transactions (shapefile, many OGR formats) can write part
    of the changes before an error, so "nothing was saved" is checked, not assumed.
    """
    if layer.commitChanges():
        if was_editing:
            layer.startEditing()
        return
    errors = '; '.join(layer.commitErrors()[:3]) or 'unknown error'
    layer.rollBack()
    if was_editing:
        layer.startEditing()
    layer.reload()
    saved = _saved_part(layer, record)
    if saved:
        raise RepairError('{} was saved only in part ({} changes written): {}. Backup: {}'.format(
            what, saved, errors, record.backup_path), record=record)
    raise RepairError('{} could not be saved, nothing was changed: {}. Backup: {}'.format(
        what, errors, record.backup_path))


def apply_plan(layer, plan: RepairPlan, include_low=True) -> RepairRecord:
    """Back up, apply every change in ONE edit command and save."""
    if layer.id() != plan.layer_id:
        raise RepairError('The plan belongs to another layer. Analyse again.')
    if layer.isEditable() and layer.isModified():
        raise RepairError('The layer has unsaved edits. Save or discard them in QGIS first.')
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    safe = re.sub(r'[^\w-]+', '_', layer.name())[:60] or 'layer'
    backup, _name = write_copy(layer, unique_path(backup_dir(), '{}_{}'.format(safe, stamp)), safe)
    record = RepairRecord(layer.id(), str(backup))
    fills = plan.fills if include_low else [f for f in plan.fills if f.confidence != 'low']
    fields = layer.fields()
    was_editing = layer.isEditable()
    if not was_editing and not layer.startEditing():
        raise RepairError('The layer cannot be edited.')
    layer.beginEditCommand('Layer Doctor - automatic repair')
    try:
        for fix in plan.geometry_fixes:
            current = layer.getFeature(fix.fid)
            if not current.isValid():
                continue
            record.old_geometries[fix.fid] = QgsGeometry(current.geometry())
            if not layer.changeGeometry(fix.fid, QgsGeometry(fix.geometry)):
                raise RepairError('Cannot change the geometry of feature {}.'.format(fix.fid))
            record.new_geometries[fix.fid] = QgsGeometry(fix.geometry)
            record.changed_geometries += 1
        for fill in fills:
            index = fields.indexFromName(fill.field)
            current = layer.getFeature(fill.fid)
            if index < 0 or not current.isValid():
                continue
            old = current.attributes()[index]
            if not (_is_null(old) or is_missing(old)):
                continue   # changed since analysis: leave it alone
            record.old_values[(fill.fid, index)] = old
            if not layer.changeAttributeValue(fill.fid, index, fill.value, old, True):
                raise RepairError('Cannot write field "{}" on feature {}.'.format(fill.field, fill.fid))
            record.new_values[(fill.fid, index)] = fill.value
            record.changed_values += 1
        for removal in plan.removals:
            current = layer.getFeature(removal.fid)
            if not current.isValid():
                continue
            record.removed.append(QgsFeature(current))
            if not layer.deleteFeature(removal.fid):
                raise RepairError('Cannot remove feature {}.'.format(removal.fid))
        layer.endEditCommand()
    except Exception:
        layer.destroyEditCommand()
        if not was_editing:
            layer.rollBack()
        raise
    _commit_or_explain(layer, was_editing, record, 'The repair')
    layer.triggerRepaint()
    return record


def undo_repair(layer, record: RepairRecord):
    """Put back old values, old geometries and removed features, then save.

    A value or geometry that is no longer the one the repair wrote was edited
    afterwards by the user: it is kept, and counted in ``record.conflicts``.
    Returns the number of such conflicts.
    """
    if layer is None or layer.id() != record.layer_id:
        raise RepairError('The repaired layer is no longer in the project. Backup: ' + record.backup_path)
    if layer.isEditable() and layer.isModified():
        raise RepairError('The layer has unsaved edits. Save or discard them in QGIS first.')
    was_editing = layer.isEditable()
    if not was_editing and not layer.startEditing():
        raise RepairError('The layer cannot be edited. Backup: ' + record.backup_path)
    conflicts = 0
    layer.beginEditCommand('Layer Doctor - undo repair')
    try:
        for (fid, index), old in record.old_values.items():
            current = layer.getFeature(fid)
            if not current.isValid():
                conflicts += 1      # feature deleted since: nothing to put back
                continue
            now = current.attributes()[index]
            if _same_value(now, old):
                continue            # already as before (e.g. that change was never saved)
            if (fid, index) in record.new_values and not _same_value(now, record.new_values[(fid, index)]):
                conflicts += 1      # edited after the repair: keep the user's value
                continue
            if not layer.changeAttributeValue(fid, index, old, now):
                raise RepairError('Cannot restore field {} on feature {}.'.format(index, fid))
        for fid, geom in record.old_geometries.items():
            current = layer.getFeature(fid)
            if not current.isValid():
                conflicts += 1
                continue
            if _same_geometry(current.geometry(), geom):
                continue
            if fid in record.new_geometries and not _same_geometry(current.geometry(),
                                                                   record.new_geometries[fid]):
                conflicts += 1
                continue
            if not layer.changeGeometry(fid, QgsGeometry(geom)):
                raise RepairError('Cannot restore the geometry of feature {}.'.format(fid))
        for feature in record.removed:
            still = layer.getFeature(feature.id())
            if still.isValid() and _same_geometry(still.geometry(), feature.geometry()):
                continue            # still there (the removal was not saved)
            restored = QgsFeature(layer.fields())
            restored.setGeometry(feature.geometry())
            restored.setAttributes(feature.attributes())
            if not layer.addFeature(restored):
                raise RepairError('Cannot add back a removed feature.')
        layer.endEditCommand()
    except Exception:
        layer.destroyEditCommand()
        if not was_editing:
            layer.rollBack()
        raise
    if not layer.commitChanges():
        errors = '; '.join(layer.commitErrors()[:3]) or 'unknown error'
        layer.rollBack()
        if was_editing:
            layer.startEditing()
        layer.reload()
        raise RepairError('Undo could not be saved: {}. The layer may be partly restored; '
                          'the full original is in the backup: {}'.format(errors, record.backup_path))
    if was_editing:
        layer.startEditing()
    layer.triggerRepaint()
    record.conflicts = conflicts
    return conflicts
