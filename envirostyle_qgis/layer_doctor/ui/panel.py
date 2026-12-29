"""Layer Doctor as a section of the EnviroStyle Studio window.

Analyse the selected layer, then one click on the Studio's main button
("Ripara layer") backs it up, rebuilds missing values, repairs geometries and
saves. "Annulla riparazione" puts everything back.
"""
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QDoubleSpinBox, QHBoxLayout,
    QHeaderView, QLabel, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)
from qgis.core import (
    Qgis, QgsCoordinateTransform, QgsGeometry, QgsPointXY, QgsProject, QgsRectangle,
    QgsVectorLayer, QgsWkbTypes,
)
from qgis.gui import QgsRubberBand

from ..engine.repair_qgis import (
    RepairError, add_beside, analyse_layer, apply_plan, can_edit_in_place, make_editable_copy,
    replace_in_project, restore_original, undo_repair,
)
from ..localization import label

MAX_TABLE_ROWS = 600
_NOTE_RULES = ('MISSING_CRS', 'POLYGON_ENCLOSED_GAP', 'NEARBY_POINTS', 'BROKEN_LAYER', 'EMPTY_LAYER')
_CONF_COLOR = {'high': '#3f8f5f', 'medium': '#b8892e', 'low': '#c4554a'}
_ALL_COLOR = QColor(232, 163, 61)       # every feature with a fix
_FOCUS_COLOR = QColor('#d6453d')        # the selected one
_MIN_SPAN_RATIO = 40                    # never zoom closer than layer size / 40
_CALLOUT_STYLE = ('QLabel {{ background: rgba(24, 28, 31, 235); color: #f2f4f5; '
                  'border-left: 4px solid {c}; border-radius: 4px; padding: 6px 9px; '
                  'font-size: 12px; }}')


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
        self._quality_all_band = None
        self._quality_callout = None
        self._quality_done = None
        self._quality_swap = None
        self._quality_focus = None
        self._quality_rows = []
        widget = QWidget()
        v = QVBoxLayout(widget)
        v.setContentsMargins(4, 8, 4, 6)
        v.setSpacing(8)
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
        v.addLayout(row)
        options = QWidget()          # both have a sensible value: shown only on request
        panel = QVBoxLayout(options)
        panel.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()          # tolerance on its own line: keeps the column narrow
        gap_label = QLabel(label('Ricollega linee entro', 'Reconnect lines within'))
        row.addWidget(gap_label)
        self.quality_gap = QDoubleSpinBox()
        self.quality_gap.setRange(0.0, 200.0)
        self.quality_gap.setDecimals(2)
        self.quality_gap.setSingleStep(0.5)
        self.quality_gap.setValue(2.0)
        self.quality_gap.setSuffix(' m')
        row.addWidget(self.quality_gap)
        row.addStretch(1)
        panel.addLayout(row)
        self.quality_summary = QLabel(label('Seleziona un layer e premi Analizza.',
                                            'Select a layer and press Analyse.'))
        self.quality_summary.setWordWrap(True)
        self.quality_summary.setTextFormat(Qt.TextFormat.RichText)
        v.addWidget(self.quality_summary)
        self.quality_low = QCheckBox(label('Includi stime a bassa affidabilità',
                                           'Include low-confidence estimates'))
        self.quality_low.setChecked(True)
        panel.addWidget(self.quality_low)
        from ...navigation import disclosure
        v.addWidget(disclosure(label('Opzioni', 'Options'), options, self))
        v.addWidget(options)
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
        self.quality_table.hide()            # an empty table says nothing: it comes with the first result
        self.quality_table.model().rowsInserted.connect(lambda *_: self.quality_table.show())
        v.addWidget(self.quality_table, 1)
        self.quality_notes = QLabel('')
        self.quality_notes.setObjectName('Muted')
        self.quality_notes.setWordWrap(True)
        v.addWidget(self.quality_notes)
        v.addStretch(0)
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
        done = getattr(self, '_quality_done', None)
        layer = self._quality_layer()
        owner = plan.layer_id if plan is not None else (done['layer_id'] if done else None)
        if owner is not None and (layer is None or layer.id() != owner):
            self._quality_plan = None
            self._quality_done = None
            self._quality_rows = []
            self.quality_table.setRowCount(0)
            self.quality_notes.setText('')
            self.quality_summary.setText(label('Layer cambiato: premi Analizza.',
                                               'Layer changed: press Analyse.'))
        self._quality_clear_band(everything=True)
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
        self._quality_clear_band(everything=True)

    # ------------------------------------------------------------ analyse
    def _quality_map_overview(self):
        """Whole map: how many problems each layer has (a quick read); repair one layer by picking it."""
        from ...layer_hints import problem_count, quick_quality
        from qgis.core import QgsProject, QgsVectorLayer
        rows = []
        for layer in QgsProject.instance().mapLayers().values():
            if isinstance(layer, QgsVectorLayer) and layer.isValid():
                try:
                    n = problem_count(quick_quality(layer))
                except Exception:   # noqa: BLE001 - one unreadable layer must not stop the overview
                    n = 0
                if n:
                    rows.append((n, layer.name()))
        rows.sort(reverse=True)
        self._quality_plan = None
        if rows:
            text = label('<b>Tutta la mappa</b>: {n} layer con problemi — ', '<b>Whole map</b>: {n} layers with problems — ').format(n=len(rows))
            text += ' · '.join(f'{name} ({count})' for count, name in rows[:8])
            text += label('. Scegli un layer dalla tendina per ripararlo.', '. Pick a layer in the drop-down to repair it.')
        else:
            text = label('<b>Tutta la mappa</b>: nessun problema rilevato nei layer.', '<b>Whole map</b>: no problems found in the layers.')
        self.quality_summary.setText(text)
        self.quality_notes.setText('')

    def _quality_analyse(self):
        if getattr(self, '_scope', 'layer') == 'map':
            self._quality_done = None
            self._quality_map_overview()
            return
        layer = self._quality_layer()
        self._quality_done = None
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

    @staticmethod
    def _quality_rows_for(plan, include_low):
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
        return rows

    def _quality_summary_text(self, plan, include_low):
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
        if plan.optional:
            names = ', '.join(plan.optional[:4]) + (' …' if len(plan.optional) > 4 else '')
            lines.append(label('{n} campi facoltativi lasciati come sono, perché compilati in meno di metà '
                               'degli elementi: {names}.',
                               '{n} optional fields left as they are, filled in fewer than half the '
                               'features: {names}.').format(n=len(plan.optional), names=names))
        if s['empty_geometries'] or s['unfixable_geometries']:
            lines.append(label('{} elementi senza geometria o non riparabili.',
                               '{} features without geometry or not repairable.').format(
                s['empty_geometries'] + s['unfixable_geometries']))
        if not plan.has_changes(include_low) and not s['unresolved']:
            return label('<b>Layer in ordine:</b> niente da riparare.', '<b>Layer is fine:</b> nothing to repair.')
        lines.append(label('Seleziona una riga per vederla sulla mappa. In arancio: tutti gli elementi da correggere.',
                           'Select a row to see it on the map. Orange: every feature to fix.'))
        return '<br>'.join(lines)

    def _quality_refresh_view(self, *_):
        plan = self._quality_plan
        done = self._quality_done
        table = self.quality_table
        self._quality_clear_band(everything=True)
        table.setRowCount(0)
        self._quality_rows = []
        header_value = label('Nuovo valore', 'New value')
        if done is not None:
            rec = done['record']
            rows = self._quality_rows_for(done['plan'], done['include_low'])
            self.quality_summary.setText('<br>'.join((
                label('<b>Riparazione eseguita</b> su «{}»: {} valori inseriti, {} geometrie riparate, {} elementi rimossi.',
                      '<b>Repair done</b> on “{}”: {} values set, {} geometries repaired, {} features removed.').format(
                    done['name'], rec.changed_values, rec.changed_geometries, len(rec.removed)),
                label('Seleziona una riga per vedere sulla mappa il dato inserito. In arancio: tutti gli elementi corretti.',
                      'Select a row to see the value on the map. Orange: every fixed feature.'),
                label('Premi Analizza per controllare di nuovo il layer.', 'Press Analyse to check the layer again.'))))
            header_value = label('Valore inserito', 'Value set')
        elif plan is not None:
            include_low = self.quality_low.isChecked()
            rows = self._quality_rows_for(plan, include_low)
            self.quality_summary.setText(self._quality_summary_text(plan, include_low))
        else:
            self._quality_sync_footer()
            return
        table.horizontalHeaderItem(2).setText(header_value)
        self._quality_rows = rows[:MAX_TABLE_ROWS]
        table.setRowCount(len(self._quality_rows))
        for r, (fid, fld, value, conf, how) in enumerate(self._quality_rows):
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
        self._quality_draw_all()
        self._quality_sync_footer()

    # ------------------------------------------------------------ locate
    def _quality_clear_band(self, everything=False):
        names = ('_quality_band', '_quality_all_band') if everything else ('_quality_band',)
        for name in names:
            band = getattr(self, name, None)
            if band is not None:
                try:
                    self.preview.scene().removeItem(band)
                except RuntimeError:
                    pass
            setattr(self, name, None)
        callout = getattr(self, '_quality_callout', None)
        if callout is not None:
            callout.hide()
        self._quality_focus = None

    def _quality_geometry(self, layer, fid):
        """Geometry of a row in the preview CRS; removed features come from the undo record."""
        geom = None
        feature = layer.getFeature(int(fid))
        if feature.isValid() and feature.hasGeometry():
            geom = QgsGeometry(feature.geometry())
        elif self._quality_done is not None:
            for old in self._quality_done['record'].removed:
                if old.id() == int(fid) and old.hasGeometry():
                    geom = QgsGeometry(old.geometry())
                    break
        if geom is None or geom.isEmpty():
            return None
        target = self.preview.mapSettings().destinationCrs()
        if layer.crs().isValid() and target.isValid() and layer.crs() != target:
            geom.transform(QgsCoordinateTransform(layer.crs(), target, QgsProject.instance().transformContext()))
        return geom

    def _quality_new_band(self, gtype, color, width, fill_alpha):
        band = QgsRubberBand(self.preview, gtype)
        band.setColor(color)
        band.setWidth(width)
        if gtype == Qgis.GeometryType.Polygon:
            band.setFillColor(QColor(color.red(), color.green(), color.blue(), fill_alpha))
        if gtype == Qgis.GeometryType.Point:
            band.setIconSize(12 + width * 2)
        return band

    def _quality_draw_all(self):
        """Outline every feature that has (or had) a fix, so changes are visible at a glance."""
        layer = self._quality_layer()
        if layer is None or not self._quality_rows:
            return
        band = None
        crs = self.preview.mapSettings().destinationCrs()
        for fid in dict.fromkeys(row[0] for row in self._quality_rows):
            geom = self._quality_geometry(layer, fid)
            if geom is None:
                continue
            if band is None:
                band = self._quality_new_band(QgsWkbTypes.geometryType(geom.wkbType()), _ALL_COLOR, 2, 45)
            band.addGeometry(geom, crs)
        self._quality_all_band = band

    def _quality_zoom_rect(self, geom, layer):
        rect = geom.boundingBox()
        bounds = self._preview_bounds(layer)
        min_span = max(bounds.width(), bounds.height()) / _MIN_SPAN_RATIO
        if min_span <= 0:
            min_span = max(self.preview.extent().width() * 0.05, 1e-6)
        w = max(rect.width() * 1.5, min_span)
        h = max(rect.height() * 1.5, min_span)
        aspect = max(1, self.preview.width()) / max(1, self.preview.height())
        if w / h < aspect:
            w = h * aspect
        else:
            h = w / aspect
        c = rect.center()
        return QgsRectangle(c.x() - w / 2, c.y() - h / 2, c.x() + w / 2, c.y() + h / 2)

    @staticmethod
    def _quality_anchor(geom):
        gtype = QgsWkbTypes.geometryType(geom.wkbType())
        if gtype == Qgis.GeometryType.Line:
            point = geom.interpolate(geom.length() / 2)
        elif gtype == Qgis.GeometryType.Polygon:
            point = geom.pointOnSurface()
        else:
            point = geom.centroid()
        if point is None or point.isEmpty():
            point = geom.centroid()
        return QgsPointXY(point.asPoint())

    def _quality_row_selected(self, row, *_):
        self._quality_clear_band()
        layer = self._quality_layer()
        if layer is None or not 0 <= row < len(self._quality_rows):
            return
        fid, fld, value, conf, how = self._quality_rows[row]
        geom = self._quality_geometry(layer, fid)
        if geom is None:
            return
        if layer.getFeature(int(fid)).isValid():
            layer.selectByIds([int(fid)])
        rect = self._quality_zoom_rect(geom, layer)
        self.preview.setExtent(rect)
        self.preview.refresh()
        band = self._quality_new_band(QgsWkbTypes.geometryType(geom.wkbType()), _FOCUS_COLOR, 3, 60)
        band.setToGeometry(geom, None)
        self._quality_band = band
        self._quality_focus = (rect, self._quality_anchor(geom))
        self._quality_show_callout(fid, fld, value, conf, how)
        try:
            self.preview.flashGeometries([geom])
        except (AttributeError, TypeError, RuntimeError):
            pass

    def _quality_keep_focus(self):
        """Called after the preview is rebuilt: stay on the selected fix."""
        focus = getattr(self, '_quality_focus', None)
        if focus is not None:
            self.preview.setExtent(focus[0])
            self._quality_place_callout()

    # ------------------------------------------------------------ callout
    def _quality_show_callout(self, fid, fld, value, conf, how):
        callout = self._quality_callout
        if callout is None:
            callout = QLabel(self.preview.viewport())
            callout.setTextFormat(Qt.TextFormat.RichText)
            callout.setWordWrap(True)
            callout.setMaximumWidth(300)
            callout.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.preview.extentsChanged.connect(self._quality_place_callout)
            self.preview.mapCanvasRefreshed.connect(self._quality_place_callout)
            self._quality_callout = callout
        color = _CONF_COLOR.get(conf, '#8a969c')
        callout.setStyleSheet(_CALLOUT_STYLE.format(c=color))
        detail = ' · '.join(x for x in (_confidence(conf) if conf else '', how) if x)
        callout.setText('<b>{}</b>: {}<br><span style="color:{}">#{}</span> '
                        '<span style="color:#b9c2c6">{}</span>'.format(
                            _html(fld), _html(value), color, fid, _html(detail)))
        callout.adjustSize()
        callout.show()
        callout.raise_()
        self._quality_place_callout()

    def _quality_place_callout(self, *_):
        callout = self._quality_callout
        focus = self._quality_focus
        if callout is None or focus is None or not callout.isVisible():
            return
        pixel = self.preview.getCoordinateTransform().transform(focus[1])
        view = self.preview.viewport().rect()
        x = int(pixel.x()) + 14
        y = int(pixel.y()) - callout.height() - 14
        if x + callout.width() > view.width() - 6:
            x = int(pixel.x()) - callout.width() - 14
        x = max(6, min(x, view.width() - callout.width() - 6))
        y = max(6, min(y, view.height() - callout.height() - 6))
        callout.move(x, y)

    # ------------------------------------------------------------ repair / undo
    def _quality_ask_copy_mode(self, layer):
        """Ask how to repair: on the layer itself (editable sources only) or on a
        GeoPackage copy that replaces the layer in the project or is added alongside.

        Returns 'in_place', 'replace', 'beside' or None (cancelled).
        """
        editable = can_edit_in_place(layer)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle('Layer Doctor')
        if editable:
            box.setText(label('Come vuoi riparare «{}»?', 'How should “{}” be repaired?').format(layer.name()))
            box.setInformativeText(label(
                'Puoi correggere direttamente il layer (prima viene salvato un backup) oppure creare una copia '
                'GeoPackage con le correzioni e caricarla nel progetto, al posto del layer o accanto. '
                'Con la copia il file originale non viene toccato.',
                'You can fix the layer itself (a backup is saved first) or create a GeoPackage copy with the '
                'fixes and load it in the project, in place of the layer or alongside it. '
                'With a copy the original file is not touched.'))
        else:
            box.setText(label(
                '«{}» non si può modificare direttamente (sola lettura o formato non modificabile).',
                '“{}” cannot be edited directly (read-only or a format that cannot be edited).').format(layer.name()))
            box.setInformativeText(label(
                'Creo una copia GeoPackage con le correzioni. Vuoi che prenda il posto del layer nel progetto? '
                'Nome, stile, etichette e posizione restano uguali; il file originale non viene toccato.',
                'A GeoPackage copy with the fixes will be created. Should it take the layer’s place in the project? '
                'Name, style, labels and position stay the same; the original file is not touched.'))
        in_place = None
        if editable:
            in_place = box.addButton(label('Correggi il layer', 'Fix the layer'), QMessageBox.ButtonRole.AcceptRole)
            replace = box.addButton(label('Copia al posto del layer', 'Copy in place of the layer'),
                                    QMessageBox.ButtonRole.ActionRole)
            beside = box.addButton(label('Copia accanto', 'Copy alongside'), QMessageBox.ButtonRole.ActionRole)
        else:
            replace = box.addButton(label('Sostituisci nel progetto', 'Replace in project'),
                                    QMessageBox.ButtonRole.AcceptRole)
            beside = box.addButton(label('Aggiungi accanto', 'Add alongside'), QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(in_place or replace)
        box.exec()
        clicked = box.clickedButton()
        if clicked is None:
            return None
        if clicked is in_place:
            return 'in_place'
        return 'replace' if clicked is replace else 'beside' if clicked is beside else None

    def _quality_repair(self):
        layer = self._quality_layer()
        plan = self._quality_plan
        if layer is None or plan is None or plan.layer_id != layer.id():
            return
        include_low = self.quality_low.isChecked()
        mode = self._quality_ask_copy_mode(layer)
        if mode is None:
            return
        if mode == 'in_place' and not can_edit_in_place(layer):
            mode = 'replace'
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        swap = None
        target = layer
        try:
            if mode != 'in_place':
                # Repair the copy first: if anything fails the project is untouched.
                target = make_editable_copy(layer)
                plan = analyse_layer(target, line_gap_m=self.quality_gap.value())
            record = apply_plan(target, plan, include_low=include_low)
            if mode == 'replace':
                swap = replace_in_project(layer, target)
            elif mode == 'beside':
                add_beside(layer, target)
        except (RepairError, RuntimeError, ValueError, TypeError, OSError) as exc:
            QApplication.restoreOverrideCursor()
            partial = getattr(exc, 'record', None)
            if partial is not None and target is layer:
                # Part of the repair reached the data source: keep a way back.
                self._quality_record = partial
                self._quality_swap = None
                self.undo_btn.setEnabled(True)
                self.status.setText(label('Riparazione salvata solo in parte. Usa «Annulla riparazione». ',
                                          'Repair saved only in part. Use “Undo repair”. ') + str(exc))
                self.iface.messageBar().pushMessage('Layer Doctor', str(exc), level=Qgis.MessageLevel.Critical,
                                                    duration=0)
                return
            self.status.setText(label('Riparazione non eseguita: ', 'Repair not done: ') + str(exc))
            self.iface.messageBar().pushMessage('Layer Doctor', str(exc), level=Qgis.MessageLevel.Warning,
                                                duration=8)
            return
        QApplication.restoreOverrideCursor()
        self._quality_record = record
        self._quality_swap = swap
        if target is not layer:
            self.refresh_layers()
            index = self.layer_choice.findData(target.id())
            if index >= 0:
                self.layer_choice.setCurrentIndex(index)
        message = label('{} riparato: {} valori, {} geometrie, {} rimossi. Backup: {}',
                        '{} repaired: {} values, {} geometries, {} removed. Backup: {}').format(
            target.name(), record.changed_values, record.changed_geometries, len(record.removed),
            record.backup_path)
        if target is not layer:
            message += ' · ' + label('Copia riparata: ', 'Repaired copy: ') + target.source().split('|')[0]
        self.status.setText(message)
        self.iface.messageBar().pushMessage('Layer Doctor', message, level=Qgis.MessageLevel.Success, duration=10)
        self.iface.mapCanvas().refresh()
        # Keep showing what was done: the table lists the values now in the layer.
        self._quality_plan = None
        self._quality_done = {'plan': plan, 'include_low': include_low, 'layer_id': target.id(),
                              'name': target.name(), 'record': record}
        self._clone = None          # rebuild the preview from the saved data
        self._quality_refresh_view()
        if self._quality_rows:
            self.quality_table.selectRow(0)
        self._request_preview()

    def _quality_undo(self):
        record = self._quality_record
        if record is None:
            return
        swap = getattr(self, '_quality_swap', None)
        try:
            if swap is not None:
                # The original was replaced in the project: just put it back.
                copy = QgsProject.instance().mapLayer(swap.copy_id)
                copy_path = copy.source().split('|')[0] if copy is not None else ''
                original = restore_original(swap)
                self.refresh_layers()
                index = self.layer_choice.findData(original.id())
                if index >= 0:
                    self.layer_choice.setCurrentIndex(index)
                done = label('Riparazione annullata: rimesso il layer originale. La copia riparata resta in ',
                             'Repair undone: the original layer is back. The repaired copy is kept in ') + copy_path
            else:
                conflicts = undo_repair(QgsProject.instance().mapLayer(record.layer_id), record)
                done = label('Riparazione annullata: layer come prima. Il backup resta in ',
                             'Repair undone: layer as before. The backup is kept in ') + record.backup_path
                if conflicts:
                    done += ' · ' + label(
                        '{} modifiche fatte dopo la riparazione (valori o geometrie) sono rimaste come le hai lasciate.',
                        '{} edits made after the repair (values or geometries) were left as you set them.').format(conflicts)
        except (RepairError, RuntimeError, ValueError, TypeError) as exc:
            self.status.setText(str(exc))
            return
        self._quality_record = None
        self._quality_swap = None
        self.status.setText(done)
        self.iface.mapCanvas().refresh()
        self._clone = None
        self._quality_analyse()
        self._request_preview()


def _html(text):
    return (str(text).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
