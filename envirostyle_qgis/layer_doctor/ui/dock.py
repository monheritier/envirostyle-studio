"""Non-destructive, guided QGIS Layer Doctor dock.

Uses the QGIS qgis.PyQt shim and scoped enums to work with Qt5 and Qt6.
"""
import html
import json
from datetime import datetime, timezone

from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QComboBox, QDockWidget, QDoubleSpinBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton,
    QSpinBox, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)
from qgis.core import QgsCoordinateTransform, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer
from qgis.gui import QgsRubberBand, QgsVertexMarker

from ..engine.models import Issue, ScanSettings
from ..engine.qgis_scan import scan_layer
from ..localization import issue_text, label
from ...ui_theme import qt_tokens


def _style(window):
    """Honor QGIS light/dark palette and EnviroStyle's soft design tokens."""
    t = qt_tokens(window)
    return """
    QWidget#ldRoot {{ background: {window}; color: {text}; }}
    QLabel#ldHeading {{ font-size: 19px; font-weight: 700; color: {text}; }}
    QLabel#ldIntro {{ color: {muted}; font-size: 11px; }}
    QLabel#ldStats {{ font-size: 12px; font-weight: 600; color: {text}; }}
    QPushButton {{ background: {surface_alt}; color: {text}; border: 1px solid {border};
                   border-radius: 6px; padding: 7px; font-weight: 600; }}
    QPushButton:hover {{ background: {hover}; }}
    QPushButton:disabled {{ color: {disabled}; }}
    QPushButton#ldPrimary {{ background: {accent}; border-color: {accent}; color: {accent_text}; }}
    QTreeWidget, QTextBrowser {{ background: {base}; color: {text}; border: 1px solid {border};
                  border-radius: 5px; padding: 4px; }}
    QTreeWidget::item:selected {{ background: {selected}; color: {text}; }}
    QTreeWidget::item:alternate {{ background: {base}; }}
    QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox {{ background: {base}; color: {text};
         border: 1px solid {border}; border-radius: 5px; padding: 4px; }}
    QProgressBar {{ background: {surface_alt}; border: none; border-radius: 3px; height: 7px; }}
    QProgressBar::chunk {{ background: {accent}; border-radius: 3px; }}
    """.format(**t)



def _plugin_version():
    """Version from metadata.txt, so reports always match the installed plugin."""
    import configparser
    from pathlib import Path
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(Path(__file__).resolve().parents[2] / 'metadata.txt', encoding='utf-8')
    return cfg.get('general', 'version', fallback='unknown')

class LayerDoctorDock(QDockWidget):
    def __init__(self, iface):
        super().__init__(label("Layer Doctor | Qualità dati", "Layer Doctor | Data Quality"), iface.mainWindow())
        self.setObjectName("layer_doctor_v103")
        self.iface = iface
        self.canvas = iface.mapCanvas()
        self.issues = []
        self._layers = []
        self._scanned = 0
        self._cancel = False
        self._highlights = []
        self._active_issue = None
        self.on_back_to_studio = None
        self._closing_for_unload = False
        self._configure_ui()

    def _configure_ui(self):
        root = QWidget(self)
        root.setObjectName("ldRoot")
        root.setStyleSheet(_style(self.iface.mainWindow()))
        layout = QVBoxLayout(root)
        layout.setContentsMargins(11, 12, 11, 11)
        layout.setSpacing(9)
        top = QHBoxLayout()
        self.back_button = QPushButton(label("← Torna a EnviroStyle Studio", "← Back to EnviroStyle Studio"))
        self.back_button.setToolTip(label("Riapre lo Studio nello stesso punto, senza usare il menu", "Return to Studio without using the QGIS menu"))
        self.back_button.clicked.connect(self.back_to_studio)
        top.addWidget(self.back_button)
        top.addStretch(1)
        layout.addLayout(top)
        header = QLabel("Layer Doctor")
        header.setObjectName("ldHeading")
        layout.addWidget(header)
        intro = QLabel(label("Trova / Localizza / Comprendi / Anteprima", "Detect / Locate / Understand / Preview"))
        intro.setObjectName("ldIntro")
        layout.addWidget(intro)
        self.summary = QLabel(label("Pronto ad analizzare il progetto QGIS", "Ready to check the current QGIS project"))
        self.summary.setObjectName("ldStats")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        form = QFormLayout()
        self.scope = QComboBox()
        self.scope.addItem(label("Tutto il progetto", "Whole project"), "project")
        self.scope.addItem(label("Solo layer attivo", "Active layer only"), "active")
        form.addRow(label("Ambito", "Scope"), self.scope)
        self.line_gap = QDoubleSpinBox()
        self.line_gap.setRange(0.1, 200)
        self.line_gap.setDecimals(2)
        self.line_gap.setSingleStep(0.25)
        self.line_gap.setValue(2.0)
        self.line_gap.setSuffix(" m")
        self.line_gap.setToolTip(label("Raggio di ricerca per estremità di linee sospette; risultato indicativo", "Search radius for aligned but disconnected line endpoints; advisory only"))
        form.addRow(label("Gap linee ≤", "Line gaps ≤"), self.line_gap)
        self.max_features = QSpinBox()
        self.max_features.setRange(100, 5000)
        self.max_features.setSingleStep(250)
        self.max_features.setValue(2000)
        self.max_features.setToolTip(label("Numero massimo di elementi campionati per layer vettoriale", "Maximum features sampled per vector layer"))
        form.addRow(label("Elementi/layer", "Features/layer"), self.max_features)
        layout.addLayout(form)
        actions = QHBoxLayout()
        self.scan_button = QPushButton(label("Analizza dati", "Analyze project"))
        self.scan_button.setObjectName("ldPrimary")
        self.scan_button.clicked.connect(self.start_scan)
        self.cancel_button = QPushButton(label("Annulla", "Cancel"))
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_scan)
        actions.addWidget(self.scan_button, 1)
        actions.addWidget(self.cancel_button)
        layout.addLayout(actions)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.search = QLineEdit()
        self.search.setPlaceholderText(label("Filtra per layer o problema…", "Filter issues by layer or diagnosis..."))
        self.search.textChanged.connect(self.filter_items)
        layout.addWidget(self.search)
        self.show_filter = QComboBox()
        self.show_filter.addItem(label("Principali + riepiloghi dati", "Important + field summaries"), "focused")
        self.show_filter.addItem(label("Tutti i risultati", "All findings"), "all")
        self.show_filter.addItem(label("Solo da verificare", "Review items only"), "warning")
        self.show_filter.currentIndexChanged.connect(self.filter_items)
        layout.addWidget(self.show_filter)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels([label("Livello", "Level"), "Layer", label("Problema", "Finding")])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(False)
        self.tree.setMinimumHeight(190)
        self.tree.setColumnWidth(0, 78)
        self.tree.setColumnWidth(1, 158)
        self.tree.currentItemChanged.connect(self.select_issue)
        layout.addWidget(self.tree, 3)
        detail = QLabel(label("Perché è importante / Come intervenire", "Why this matters / How to fix"))
        detail.setObjectName("ldStats")
        layout.addWidget(detail)
        self.explanation = QTextBrowser()
        self.explanation.setOpenExternalLinks(False)
        self.explanation.setHtml(label("<p>Seleziona un problema per vedere la spiegazione guidata.</p>", "<p>Select a finding to view a guided explanation.</p>"))
        self.explanation.setMinimumHeight(115)
        layout.addWidget(self.explanation, 2)
        self.table_button = QPushButton(label("Apri tabella attributi", "Open attribute table"))
        self.table_button.setEnabled(False)
        self.table_button.clicked.connect(self.open_attribute_table)
        self.fix_button = QPushButton(label("Correggi valori…", "Fix values…"))
        self.fix_button.setObjectName("ldPrimary")
        self.fix_button.setToolTip(label("Anteprima e conferma delle correzioni: modifiche NON salvate", "Preview and confirm fixes; changes remain UNSAVED"))
        self.fix_button.setEnabled(False)
        self.fix_button.clicked.connect(self.open_guided_fix)
        correction_row = QHBoxLayout()
        correction_row.addWidget(self.table_button)
        correction_row.addWidget(self.fix_button)
        layout.addLayout(correction_row)
        bottom = QHBoxLayout()
        self.zoom_button = QPushButton(label("Localizza", "Locate"))
        self.zoom_button.setEnabled(False)
        self.zoom_button.clicked.connect(self.zoom_to_issue)
        self.preview_button = QPushButton(label("Anteprima", "Preview"))
        self.preview_button.setEnabled(False)
        self.preview_button.setCheckable(True)
        self.preview_button.toggled.connect(self.toggle_preview)
        self.save_button = QPushButton(label("Esporta report", "Export report"))
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self.export_report)
        bottom.addWidget(self.zoom_button)
        bottom.addWidget(self.preview_button)
        bottom.addWidget(self.save_button)
        layout.addLayout(bottom)
        safety = QLabel(label("La scansione è in sola lettura. Eventuali correzioni richiedono anteprima e conferma; QGIS non salva automaticamente.", "The scan is read-only. Corrections require preview and confirmation; QGIS never saves automatically."))
        safety.setObjectName("ldIntro")
        safety.setWordWrap(True)
        layout.addWidget(safety)
        self.setWidget(root)
        self.setMinimumWidth(390)
        self.resize(490, 780)

    def start_scan(self):
        self.clear_highlight()
        self.issues = []
        self.tree.clear()
        self._scanned = 0
        self._cancel = False
        self._active_issue = None
        self.preview_button.blockSignals(True)
        self.preview_button.setChecked(False)
        self.preview_button.blockSignals(False)
        self.zoom_button.setEnabled(False)
        self.preview_button.setEnabled(False)
        self.table_button.setEnabled(False)
        self.fix_button.setEnabled(False)
        self.save_button.setEnabled(False)
        scope = self.scope.currentData()
        if scope == "active":
            layer = self.iface.activeLayer()
            self._layers = [layer] if layer is not None else []
        else:
            self._layers = list(QgsProject.instance().mapLayers().values())
        self._total = len(self._layers)
        self.progress.setValue(0)
        if not self._layers:
            self.summary.setText(label("Nessun layer disponibile per la scansione", "No layers available for this scan"))
            return
        self.scan_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.summary.setText(label("Scansione di 0 / {} layer…", "Scanning 0 of {} layers...").format(self._total))
        QTimer.singleShot(0, self._scan_next)

    def _scan_next(self):
        if self._cancel or not self._layers:
            self._finish_scan(cancelled=self._cancel)
            return
        layer = self._layers.pop(0)
        settings = ScanSettings(
            line_gap_m=float(self.line_gap.value()),
            max_features_per_layer=int(self.max_features.value()),
        )
        try:
            found = scan_layer(layer, settings)
        except Exception as exc:
            # Report a limited, non-sensitive diagnostic rather than crash the dock.
            found = [Issue(
                rule="SCAN_FAILED", severity="warning", title="Scan could not finish",
                layer_id=layer.id(), layer_name=layer.name(),
                explanation="A scan exception occurred: {}".format(type(exc).__name__),
                guidance="Try a smaller layer and review the QGIS Python console for a traceback.",
            )]
            # The full error is printed in QGIS Python log/console for the author.
            import traceback
            traceback.print_exc()
        self.issues.extend(found)
        self._scanned += 1
        self.progress.setValue(int(100 * self._scanned / self._total))
        self.summary.setText(label("Analizzati {} / {} layer · {} risultati", "Scanned {} / {} layers · {} findings").format(
            self._scanned, self._total, len(self.issues)
        ))
        # Yield to event loop, keeping map canvas and Cancel responsive between layers.
        QTimer.singleShot(0, self._scan_next)

    def cancel_scan(self):
        self._cancel = True
        self.summary.setText(label("Termino il layer corrente, poi interrompo…", "Finishing current layer, then cancelling..."))

    def _finish_scan(self, cancelled=False):
        self._layers = []
        self.scan_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        warnings = sum(i.severity == "warning" for i in self.issues)
        optional = sum(len(i.evidence.get("fields", [])) for i in self.issues
                       if i.rule == "OPTIONAL_FIELDS_MISSING")
        other_info = sum(i.severity == "info" and i.rule != "OPTIONAL_FIELDS_MISSING" for i in self.issues)
        prefix = label("Scansione parziale", "Partial scan") if cancelled else label("Scansione conclusa", "Scan finished")
        self.summary.setText(label(
            "{} · {} layer · {} da verificare · {} campi facoltativi da valutare · {} note",
            "{} · {} layers · {} to review · {} optional fields to assess · {} notes").format(
            prefix, self._scanned, warnings, optional, other_info
        ))
        # Prioritize review items; optional attribute completeness is a single
        # finding per layer instead of one row for every nullable column.
        self.issues.sort(key=lambda i: (0 if i.severity == "warning" else
                                         1 if i.rule == "OPTIONAL_FIELDS_MISSING" else 2,
                                         i.layer_name.casefold(), i.rule))
        for index, issue in enumerate(self.issues):
            level = label("Verifica", "Review") if issue.severity == "warning" else label("Facoltativo", "Optional") if issue.rule == "OPTIONAL_FIELDS_MISSING" else "Info"
            title, _desc, _guide = issue_text(issue)
            item = QTreeWidgetItem([level, issue.layer_name, title])
            item.setData(0, Qt.ItemDataRole.UserRole, index)
            item.setToolTip(1, issue.layer_name)
            item.setToolTip(2, title)
            if issue.severity == "warning":
                item.setForeground(0, QColor("#c77d52"))
            self.tree.addTopLevelItem(item)
        self.filter_items()
        self.save_button.setEnabled(bool(self.issues))
        if self.tree.topLevelItemCount():
            self.tree.setCurrentItem(self.tree.topLevelItem(0))

    def filter_items(self, *_):
        query = self.search.text().strip().casefold()
        mode = self.show_filter.currentData()
        first_visible = None
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            index = item.data(0, Qt.ItemDataRole.UserRole)
            issue = self.issues[index] if index is not None and index < len(self.issues) else None
            haystack = " ".join(item.text(c) for c in range(3)).casefold()
            visible = bool(issue and (not query or query in haystack))
            if mode == "warning":
                visible = visible and issue.severity == "warning"
            elif mode == "focused":
                visible = visible and (issue.severity == "warning" or issue.rule == "OPTIONAL_FIELDS_MISSING")
            item.setHidden(not visible)
            if visible and first_visible is None:
                first_visible = item
        if first_visible is not None:
            if self.tree.currentItem() is None or self.tree.currentItem().isHidden():
                self.tree.setCurrentItem(first_visible)
        else:
            self.tree.setCurrentItem(None)
            self.explanation.setHtml(label(
                "<p>Nessun risultato in questo filtro. Prova <b>Tutti i risultati</b> oppure analizza un altro layer.</p>",
                "<p>No findings in this filter. Try <b>All findings</b> or scan another layer.</p>"))

    def select_issue(self, item, _previous):
        self.clear_highlight()
        self._active_issue = None
        if item is None:
            self.explanation.setHtml(label("<p>Seleziona un problema da esaminare.</p>", "<p>Select a finding to inspect it.</p>"))
            self.zoom_button.setEnabled(False)
            self.preview_button.setEnabled(False)
            self.table_button.setEnabled(False)
            self.fix_button.setEnabled(False)
            return
        index = item.data(0, Qt.ItemDataRole.UserRole)
        if index is None or index >= len(self.issues):
            return
        issue = self.issues[index]
        self._active_issue = issue
        title_raw, explanation_raw, guidance_raw = issue_text(issue)
        explanation = html.escape(explanation_raw)
        guidance = html.escape(guidance_raw)
        title = html.escape(title_raw)
        ids = ", ".join(str(fid) for fid in issue.feature_ids[:8]) or label("Non riferito a un elemento", "Not feature-specific")
        info_html = (
            "<h3>{}</h3>" +
            label("<p><b>Problema individuato</b><br>{}</p>",
                  "<p><b>What we found</b><br>{}</p>") +
            label("<p><b>Azione manuale consigliata</b><br>{}</p>",
                  "<p><b>Suggested manual action</b><br>{}</p>") +
            "<p>Feature IDs: {}<br>Rule: {}</p>"
        )
        self.explanation.setHtml(info_html.format(
            title, explanation, guidance, html.escape(ids), html.escape(issue.rule)
        ))
        self.preview_button.blockSignals(True)
        self.preview_button.setChecked(False)
        self.preview_button.blockSignals(False)
        layer = QgsProject.instance().mapLayer(issue.layer_id)
        is_vector = isinstance(layer, QgsVectorLayer)
        self.table_button.setEnabled(is_vector)
        self.fix_button.setEnabled(is_vector and issue.rule in (
            "REQUIRED_FIELD_NULL", "OPTIONAL_FIELDS_MISSING", "HIGH_NULL_RATE"))
        self.zoom_button.setEnabled(issue.geometry is not None)
        self.preview_button.setEnabled(issue.preview is not None)
        if issue.geometry is not None:
            self._draw_geometry(issue.geometry, issue, QColor("#c4554a"))

    def _draw_geometry(self, geometry, issue, color, dashed=False):
        try:
            if int(geometry.type()) == 0:
                canvas_crs = self.canvas.mapSettings().destinationCrs()
                center = QgsPointXY(geometry.asPoint())
                if issue.crs is not None and issue.crs.isValid():
                    transform = QgsCoordinateTransform(
                        issue.crs, canvas_crs, QgsProject.instance().transformContext()
                    )
                    center = transform.transform(center)
                marker = QgsVertexMarker(self.canvas)
                marker.setCenter(center)
                marker.setColor(color)
                marker.setIconSize(14)
                marker.setPenWidth(3)
                self._highlights.append(marker)
            else:
                ribbon = QgsRubberBand(self.canvas, geometry.type())
                ribbon.setToGeometry(QgsGeometry(geometry), QgsProject.instance().mapLayer(issue.layer_id))
                ribbon.setColor(color)
                ribbon.setWidth(3 if not dashed else 4)
                if int(geometry.type()) == 2:
                    ribbon.setFillColor(QColor(193, 148, 51, 35) if dashed else QColor(196, 85, 74, 30))
                if dashed:
                    ribbon.setLineStyle(Qt.PenStyle.DashLine)
                self._highlights.append(ribbon)
        except (RuntimeError, ValueError, TypeError):
            # Highlight is optional; the report must remain available.
            pass

    def clear_highlight(self):
        for overlay in self._highlights:
            try:
                self.canvas.scene().removeItem(overlay)
            except RuntimeError:
                pass
        self._highlights = []

    def toggle_preview(self, checked):
        issue = self._active_issue
        self.clear_highlight()
        if issue is None:
            return
        if issue.geometry is not None:
            self._draw_geometry(issue.geometry, issue, QColor("#c4554a"))
        if checked and issue.preview is not None:
            self._draw_geometry(issue.preview, issue, QColor("#c19433"), dashed=True)

    def zoom_to_issue(self):
        issue = self._active_issue
        if issue is None or issue.geometry is None:
            return
        try:
            geom = QgsGeometry(issue.geometry)
            target = self.canvas.mapSettings().destinationCrs()
            if issue.crs is not None and issue.crs.isValid() and issue.crs != target:
                geom.transform(QgsCoordinateTransform(
                    issue.crs, target, QgsProject.instance().transformContext()
                ))
            rect = geom.boundingBox()
            if rect.isNull():
                return
            if max(rect.width(), rect.height()) <= 0:
                self.canvas.setCenter(QgsPointXY(rect.center()))
                self.canvas.zoomScale(max(1.0, self.canvas.scale() / 4.0))
            else:
                margin = max(rect.width(), rect.height()) * 0.6
                rect.grow(max(margin, 0.00001))
                self.canvas.setExtent(rect)
            self.canvas.refresh()
        except (RuntimeError, ValueError, TypeError):
            pass

    def back_to_studio(self):
        """One-click navigation: no more hunting for the plugin in QGIS menus."""
        callback = self.on_back_to_studio
        if callable(callback):
            callback()
        else:
            self.hide()

    def open_attribute_table(self):
        if self._active_issue is None:
            return
        layer = QgsProject.instance().mapLayer(self._active_issue.layer_id)
        if isinstance(layer, QgsVectorLayer):
            self.iface.setActiveLayer(layer)
            self.iface.showAttributeTable(layer)

    def open_guided_fix(self):
        if self._active_issue is None:
            return
        issue = self._active_issue
        if issue.rule not in ("REQUIRED_FIELD_NULL", "OPTIONAL_FIELDS_MISSING", "HIGH_NULL_RATE"):
            return
        layer = QgsProject.instance().mapLayer(issue.layer_id)
        if not isinstance(layer, QgsVectorLayer):
            return
        from .attribute_fix import AttributeFixDialog
        dialog = AttributeFixDialog(layer, issue, self)
        if dialog.exec() and dialog.applied_count:
            # Refresh visible counts from the CURRENT edit buffer.
            self.start_scan()

    def export_report(self):
        name, _filter = QFileDialog.getSaveFileName(
            self, label("Salva report Layer Doctor", "Save Layer Doctor report"), "layer_doctor_report.json", "JSON files (*.json)"
        )
        if not name:
            return
        report = {
            "tool": "Layer Doctor · EnviroStyle Studio",
            "version": _plugin_version(),
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "scan_read_only": True,
            "edits_committed_by_plugin": False,
            "scope": self.scope.currentData(),
            "sample_max_features_per_layer": self.max_features.value(),
            "line_gap_search_m": self.line_gap.value(),
            "completed_layers": self._scanned,
            "issues": [i.to_report() for i in self.issues],
        }
        try:
            with open(name, "w", encoding="utf-8") as fp:
                json.dump(report, fp, ensure_ascii=False, indent=2)
        except OSError as exc:
            QMessageBox.warning(self, label("Report non salvato", "Report not saved"), str(exc))

    def closeEvent(self, event):
        # The window X also returns to Studio. During plugin unload this would
        # accidentally reopen the plugin, hence the explicit shutdown guard.
        self._cancel = True
        self.clear_highlight()
        super().closeEvent(event)
        if not self._closing_for_unload and callable(self.on_back_to_studio):
            QTimer.singleShot(0, self.on_back_to_studio)
