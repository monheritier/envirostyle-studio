"""Layer Doctor as a section of the EnviroStyle Studio window.

Analyse the selected layer, then one click on the Studio's main button
("Ripara layer") backs it up, rebuilds missing values, repairs geometries and
saves. "Annulla riparazione" puts everything back.
"""
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QDoubleSpinBox, QHBoxLayout,
    QHeaderView, QLabel, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)
from qgis.core import (
    Qgis, QgsCoordinateTransform, QgsGeometry, QgsProject, QgsVectorLayer, QgsWkbTypes,
)
from qgis.gui import QgsRubberBand

from ..engine.repair_qgis import (
    RepairError, analyse_layer, apply_plan, can_edit_in_place, make_editable_copy, undo_repair,
)
from ..localization import label

MAX_TABLE_ROWS = 600
_NOTE_RULES = ('MISSING_CRS', 'POLYGON_ENCLOSED_GAP', 'NEARBY_POINTS', 'BROKEN_LAYER', 'EMPTY_LAYER')
_CONF_COLOR = {'high': '#3f8f5f', 'medium': '#b8892e', 'low': '#c4554a'}


def _confidence(code):
    return {'high': label('Alta', 'High'), 'medium': label('Media', 'Medium'),
            'low': label('Bassa', 'Low')}.get(code, code)


def _metric_name(metric):
    return {'area': label('area', 'area'), 'area_planar': label('area (piana)', 'planar area'),
            'perimeter': label('perimetro', 'perimeter'), 'length': label('lunghezza', 'length'),
            'length_planar': label('lunghezza (piana)', 'planar length'),
            'x': 'X', 'y': 'Y', 'lon': label('longitudine', 'longitude'),
            'lat': label('latitudine', 'latitude')}.get(metric, metric)


def describe_reason(reason):
    """Turn a machine reason code into a short sentence."""
    parts = reason.split(':')
    kind = parts[0]
    if kind == 'geometry':
        return label('{} × {} (coerente su {} righe)', '{} × {} (consistent on {} rows)').format(
            _metric_name(parts[1]), parts[2], parts[3])
    if kind == 'geometry-name':
        return label('calcolato dalla {} (nome del campo)', 'computed from {} (field name)').format(
            _metric_name(parts[1]))
    if kind == 'dependency':
        return label('da «{}» (stessa coppia in {} righe)', 'from “{}” (same pair in {} rows)').format(
            parts[1], parts[2])
    if kind == 'sequence':
        return label('numerazione progressiva', 'next number in sequence')
    if kind == 'neighbours-mode':
        return label('valore più frequente tra i vicini ({})', 'most frequent among neighbours ({})').format(parts[1])
    if kind == 'neighbours-idw':
        return label('media pesata di {} vicini', 'distance-weighted mean of {} neighbours').format(parts[1])
    return reason


class LayerDoctorMixin:
    def _build_quality_tab(self):
        self._quality_plan = None
        self._quality_record = None
        self._quality_band = None
        widget = QWidget()
        v = QVBoxLayout(widget)
        v.setContentsMargins(11, 12, 11, 10)
        v.setSpacing(9)
        title = QLabel('Layer Doctor')
        title.setObjectName('SectionLabel')
        v.addWidget(title)
        intro = QLabel(label(
            'Ricostruisce i valori mancanti e ripara le geometrie del layer selezionato. '
            'Prima di salvare crea sempre un backup.',
            'Rebuilds missing values and repairs the geometries of the selected layer. '
            'A backup is always written before saving.'))
        intro.setObjectName('Muted')
        intro.setWordWrap(True)
        v.addWidget(intro)
        row = QHBoxLayout()
        self.quality_run = QPushButton(label('Analizza layer', 'Analyse layer'))
        self.quality_run.setObjectName('PrimaryButton')
        self.quality_run.setMinimumHeight(38)
        row.addWidget(self.quality_run, 1)
        gap_label = QLabel(label('Ricollega linee entro', 'Reconnect lines within'))
        row.addWidget(gap_label)
        self.quality_gap = QDoubleSpinBox()
        self.quality_gap.setRange(0.0, 200.0)
        self.quality_gap.setDecimals(2)
        self.quality_gap.setSingleStep(0.5)
        self.quality_gap.setValue(2.0)
        self.quality_gap.setSuffix(' m')
        row.addWidget(self.quality_gap)
        v.addLayout(row)
        self.quality_summary = QLabel(label('Seleziona un layer e premi Analizza.',
                                            'Select a layer and press Analyse.'))
        self.quality_summary.setWordWrap(True)
        self.quality_summary.setTextFormat(Qt.TextFormat.RichText)
        v.addWidget(self.quality_summary)
        self.quality_low = QCheckBox(label('Includi stime a bassa affidabilità',
                                           'Include low-confidence estimates'))
        self.quality_low.setChecked(True)
        v.addWidget(self.quality_low)
        self.quality_table = QTableWidget(0, 5)
        self.quality_table.setHorizontalHeaderLabels([
            label('Elemento', 'Feature'), label('Campo', 'Field'), label('Nuovo valore', 'New value'),
            label('Affidabilità', 'Confidence'), label('Come', 'How')])
        self.quality_table.verticalHeader().setVisible(False)
        self.quality_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.quality_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.quality_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        header = self.quality_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        self.quality_table.setMinimumHeight(220)
        v.addWidget(self.quality_table, 1)
        self.quality_notes = QLabel('')
        self.quality_notes.setObjectName('Muted')
        self.quality_notes.setWordWrap(True)
        v.addWidget(self.quality_notes)
        footer = QLabel(label(
            '“Ripara layer” salva le correzioni dopo il backup. “Annulla riparazione” riporta tutto com’era.',
            '“Repair layer” saves the fixes after a backup. “Undo repair” puts everything back.'))
        footer.setObjectName('Muted')
        footer.setWordWrap(True)
        v.addWidget(footer)
        self._quality_widget = widget
        self.tabs.addTab(widget, 'Layer Doctor')
        self.quality_run.clicked.connect(self._quality_analyse)
        self.quality_low.toggled.connect(self._quality_refresh_view)
        self.quality_table.currentCellChanged.connect(self._quality_row_selected)

    # ------------------------------------------------------------ state
    def _quality_layer(self):
        layer = self.selected_layer()
        return layer if isinstance(layer, QgsVectorLayer) and layer.isValid() else None

    def _quality_layer_changed(self):
        plan = getattr(self, '_quality_plan', None)
        layer = self._quality_layer()
        if plan is not None and (layer is None or layer.id() != plan.layer_id):
            self._quality_plan = None
            self.quality_table.setRowCount(0)
            self.quality_notes.setText('')
            self.quality_summary.setText(label('Layer cambiato: premi Analizza.',
                                               'Layer changed: press Analyse.'))
        self._quality_clear_band()
        if self._tab_key() == 'quality':
            self._quality_sync_footer()

    def _quality_sync_footer(self):
        layer = self._quality_layer()
        plan = self._quality_plan
        ready = bool(plan and layer and plan.layer_id == layer.id()
                     and plan.has_changes(self.quality_low.isChecked()))
        self.apply_btn.setText(label('Ripara layer', 'Repair layer'))
        self.apply_btn.setToolTip(label('Backup, correzioni automatiche e salvataggio',
                                        'Backup, automatic fixes and save'))
        self.apply_btn.setEnabled(ready)
        rec = self._quality_record
        self.undo_btn.setText(label('Annulla riparazione', 'Undo repair'))
        self.undo_btn.setEnabled(bool(rec and layer and rec.layer_id == layer.id()))

    def _quality_leave(self):
        """Restore the Studio's own footer labels when leaving this section."""
        from ...i18n import tr
        self.undo_btn.setText(tr('Ripristina stile'))
        self.undo_btn.setEnabled(bool(self._last_applied or getattr(self, '_last_area', None)
                                      or getattr(self, '_last_map', False)))
        self._quality_clear_band()

    # ------------------------------------------------------------ analyse
    def _quality_analyse(self):
        layer = self._quality_layer()
        if layer is None:
            self.quality_summary.setText(label('Seleziona un layer vettoriale valido.',
                                               'Select a valid vector layer.'))
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self._quality_plan = analyse_layer(layer, line_gap_m=self.quality_gap.value())
            notes = self._quality_other_findings(layer)
        except RepairError as exc:
            self._quality_plan = None
            self.quality_summary.setText(str(exc))
            notes = []
        finally:
            QApplication.restoreOverrideCursor()
        self.quality_notes.setText(
            (label('Da verificare a mano (non modificati): ', 'To check by hand (not changed): ')
             + ' · '.join(notes)) if notes else '')
        self._quality_refresh_view()

    def _quality_other_findings(self, layer):
        from ..engine.models import ScanSettings
        from ..engine.qgis_scan import scan_layer
        from ..localization import issue_text
        try:
            issues = scan_layer(layer, ScanSettings(line_gap_m=self.quality_gap.value()))
        except Exception:   # notes are optional; never block the repair
            return []
        seen = []
        for issue in issues:
            if issue.rule in _NOTE_RULES:
                title = issue_text(issue)[0]
                if title not in seen:
                    seen.append(title)
        return seen[:5]

    def _quality_refresh_view(self, *_):
        plan = self._quality_plan
        table = self.quality_table
        table.setRowCount(0)
        if plan is None:
            self._quality_sync_footer()
            return
        include_low = self.quality_low.isChecked()
        s = plan.summary
        geo = s['geometry_invalid'] + s['geometry_gaps']
        parts = [label('<b>{}</b> valori ricostruibili', '<b>{}</b> values can be rebuilt').format(
            s['filled'] if include_low else s['filled'] - s['low'])]
        parts.append(label('(alta {} · media {} · bassa {})', '(high {} · medium {} · low {})').format(
            s['high'], s['medium'], s['low']))
        if geo:
            parts.append(label('· <b>{}</b> geometrie da riparare', '· <b>{}</b> geometries to repair').format(geo))
        if s['removals']:
            parts.append(label('· <b>{}</b> doppioni/linee nulle da togliere',
                               '· <b>{}</b> duplicates/zero lines to remove').format(s['removals']))
        lines = [' '.join(parts)]
        if s['unresolved']:
            lines.append(label('{} valori restano vuoti: nessun dato da cui ricostruirli.',
                               '{} values stay empty: no data to rebuild them from.').format(s['unresolved']))
        if s['empty_geometries'] or s['unfixable_geometries']:
            lines.append(label('{} elementi senza geometria o non riparabili.',
                               '{} features without geometry or not repairable.').format(
                s['empty_geometries'] + s['unfixable_geometries']))
        if not plan.has_changes(include_low) and not s['unresolved']:
            lines = [label('<b>Layer in ordine:</b> niente da riparare.', '<b>Layer is fine:</b> nothing to repair.')]
        self.quality_summary.setText('<br>'.join(lines))
        rows = []
        for fix in plan.geometry_fixes:
            rows.append((fix.fid, label('geometria', 'geometry'),
                         label('resa valida', 'made valid') if fix.kind == 'invalid'
                         else label('estremità ricollegata', 'end reconnected'),
                         'high', fix.reason))
        for rem in plan.removals:
            rows.append((rem.fid, label('elemento', 'feature'), label('rimosso', 'removed'), 'high',
                         label('doppione identico', 'identical duplicate') if rem.kind == 'duplicate'
                         else label('linea di lunghezza zero', 'zero-length line')))
        for fill in plan.fills:
            if fill.confidence == 'low' and not include_low:
                continue
            rows.append((fill.fid, fill.field, str(fill.value), fill.confidence, describe_reason(fill.reason)))
        for fid, fld in plan.unresolved:
            rows.append((fid, fld, label('— resta vuoto', '— stays empty'), '', label('nessuna base', 'no evidence')))
        table.setRowCount(min(len(rows), MAX_TABLE_ROWS))
        for r, (fid, fld, value, conf, how) in enumerate(rows[:MAX_TABLE_ROWS]):
            cells = (str(fid), fld, value, _confidence(conf) if conf else '', how)
            for c, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if c == 0:
                    item.setData(Qt.ItemDataRole.UserRole, fid)
                if c == 3 and conf in _CONF_COLOR:
                    item.setForeground(QColor(_CONF_COLOR[conf]))
                table.setItem(r, c, item)
        if len(rows) > MAX_TABLE_ROWS:
            self.quality_notes.setText(self.quality_notes.text() + ' ' + label(
                '(mostrate le prime {} righe)', '(first {} rows shown)').format(MAX_TABLE_ROWS))
        self._quality_sync_footer()

    # ------------------------------------------------------------ locate
    def _quality_clear_band(self):
        band = getattr(self, '_quality_band', None)
        if band is not None:
            try:
                self.preview.scene().removeItem(band)
            except RuntimeError:
                pass
        self._quality_band = None

    def _quality_row_selected(self, row, *_):
        self._quality_clear_band()
        item = self.quality_table.item(row, 0) if row >= 0 else None
        layer = self._quality_layer()
        if item is None or layer is None:
            return
        fid = item.data(Qt.ItemDataRole.UserRole)
        feature = layer.getFeature(int(fid))
        if not feature.isValid() or not feature.hasGeometry():
            return
        layer.selectByIds([int(fid)])
        geom = QgsGeometry(feature.geometry())
        target = self.preview.mapSettings().destinationCrs()
        if layer.crs().isValid() and target.isValid() and layer.crs() != target:
            geom.transform(QgsCoordinateTransform(layer.crs(), target, QgsProject.instance().transformContext()))
        rect = geom.boundingBox()
        if rect.width() == 0 and rect.height() == 0:
            rect.grow(max(self.preview.extent().width() * 0.05, 1e-6))
        else:
            rect.grow(max(rect.width(), rect.height()) * 0.8)
        self.preview.setExtent(rect)
        self.preview.refresh()
        gtype = QgsWkbTypes.geometryType(geom.wkbType())
        band = QgsRubberBand(self.preview, gtype)
        band.setToGeometry(geom, None)
        band.setColor(QColor('#c4554a'))
        band.setWidth(3)
        if gtype == Qgis.GeometryType.Polygon:
            band.setFillColor(QColor(196, 85, 74, 40))
        if gtype == Qgis.GeometryType.Point:
            band.setIconSize(14)
        self._quality_band = band

    # ------------------------------------------------------------ repair / undo
    def _quality_repair(self):
        layer = self._quality_layer()
        plan = self._quality_plan
        if layer is None or plan is None or plan.layer_id != layer.id():
            return
        include_low = self.quality_low.isChecked()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            target = layer
            if not can_edit_in_place(layer):
                # Read-only source: repair a GeoPackage copy added to the project.
                target = make_editable_copy(layer)
                plan = analyse_layer(target, line_gap_m=self.quality_gap.value())
            record = apply_plan(target, plan, include_low=include_low)
        except (RepairError, RuntimeError, ValueError, TypeError, OSError) as exc:
            QApplication.restoreOverrideCursor()
            self.status.setText(label('Riparazione non eseguita: ', 'Repair not done: ') + str(exc))
            self.iface.messageBar().pushMessage('Layer Doctor', str(exc), level=Qgis.MessageLevel.Warning,
                                                duration=8)
            return
        QApplication.restoreOverrideCursor()
        self._quality_record = record
        if target is not layer:
            self.refresh_layers()
            index = self.layer_choice.findData(target.id())
            if index >= 0:
                self.layer_choice.setCurrentIndex(index)
        message = label('{} riparato: {} valori, {} geometrie, {} rimossi. Backup: {}',
                        '{} repaired: {} values, {} geometries, {} removed. Backup: {}').format(
            target.name(), record.changed_values, record.changed_geometries, len(record.removed),
            record.backup_path)
        self.status.setText(message)
        self.iface.messageBar().pushMessage('Layer Doctor', message, level=Qgis.MessageLevel.Success, duration=8)
        self.iface.mapCanvas().refresh()
        self._clone = None          # rebuild the preview from the saved data
        self._quality_analyse()     # show what is left, if anything
        self._request_preview()

    def _quality_undo(self):
        record = self._quality_record
        if record is None:
            return
        layer = QgsProject.instance().mapLayer(record.layer_id)
        try:
            undo_repair(layer, record)
        except (RepairError, RuntimeError, ValueError, TypeError) as exc:
            self.status.setText(str(exc))
            return
        self._quality_record = None
        self.status.setText(label('Riparazione annullata: layer come prima. Il backup resta in ',
                                  'Repair undone: layer as before. The backup is kept in ') + record.backup_path)
        self.iface.mapCanvas().refresh()
        self._clone = None
        self._quality_analyse()
        self._request_preview()
