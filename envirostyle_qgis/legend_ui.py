"""Studio section "Legend": the map and its legend as one sheet.

The right side of the Studio shows the sheet exactly as it will be saved,
copied or opened as a print layout (legend_sheet_qgis builds it). The left
column chooses which layers go in the legend, the title, the arrangement,
the columns and the background.

"Visibility by zoom" sets, for each layer, the smallest scale at which it is
drawn. The rules are written into the project layers (undoable from here), so
QGIS, its print layouts, QGIS Server and Lizmap all follow them.
"""
from qgis.PyQt.QtCore import Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QPixmap
from qgis.PyQt.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QFileDialog, QGridLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QSizePolicy, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .i18n import tr

FILE_FILTERS = (('png', 'PNG (*.png)'), ('pdf', 'PDF (*.pdf)'), ('svg', 'SVG (*.svg)'))


class LegendSectionMixin:
    # ------------------------------------------------------------ build
    def _build_legend_section(self):
        """The Legend page. Web exports live in "Web & sharing"; a link leads there."""
        widget = QWidget()
        v = QVBoxLayout(widget)
        v.setContentsMargins(11, 12, 11, 10)
        v.setSpacing(9)
        heading = QLabel(tr('Legenda'))
        heading.setObjectName('SectionLabel')
        v.addWidget(heading)
        intro = QLabel(tr('La mappa con la sua legenda, come verrà salvata. Niente viene caricato online.'))
        intro.setObjectName('Muted')
        intro.setWordWrap(True)
        v.addWidget(intro)

        v.addWidget(QLabel(tr('Nella legenda')))
        self.legend_layers = QListWidget()
        self.legend_layers.setMaximumHeight(150)
        self.legend_layers.setAccessibleName(tr('Layer nella legenda'))
        self.legend_layers.itemChanged.connect(self._legend_changed)
        v.addWidget(self.legend_layers)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        grid.addWidget(QLabel(tr('Titolo')), 0, 0)
        self.legend_title = QLineEdit()
        self.legend_title.setAccessibleName(tr('Titolo della legenda'))
        self.legend_title.textEdited.connect(self._legend_title_edited)
        grid.addWidget(self.legend_title, 0, 1)
        grid.addWidget(QLabel(tr('Disposizione')), 1, 0)
        self.legend_position = QComboBox()
        for key, label in (('right', tr('Accanto alla mappa')), ('below', tr('Sotto la mappa')),
                           ('legend', tr('Solo legenda'))):
            self.legend_position.addItem(label, key)
        self.legend_position.currentIndexChanged.connect(self._legend_changed)
        grid.addWidget(self.legend_position, 1, 1)
        grid.addWidget(QLabel(tr('Colonne')), 2, 0)
        self.legend_columns = QSpinBox()
        self.legend_columns.setRange(1, 4)
        self.legend_columns.valueChanged.connect(self._legend_changed)
        grid.addWidget(self.legend_columns, 2, 1)
        grid.addWidget(QLabel(tr('Sfondo')), 3, 0)
        self.legend_background = QComboBox()
        self.legend_background.addItem(tr('Chiaro'), 'light')
        self.legend_background.addItem(tr('Scuro'), 'dark')
        self.legend_background.currentIndexChanged.connect(self._legend_changed)
        grid.addWidget(self.legend_background, 3, 1)
        from .envirostyle.scale_rules import SCALE_STEPS, describe
        grid.addWidget(QLabel(tr('Scala')), 4, 0)
        self.legend_scale = QComboBox()
        self.legend_scale.setAccessibleName(tr('Scala della mappa nella tavola'))
        self.legend_scale.addItem(tr('Vista corrente di QGIS'), None)
        for step in SCALE_STEPS:
            self.legend_scale.addItem(describe(step), step)
        self.legend_scale.currentIndexChanged.connect(self._legend_changed)
        grid.addWidget(self.legend_scale, 4, 1)
        self.legend_visible_only = QCheckBox(tr('Legenda: solo ciò che si vede'))
        self.legend_visible_only.setToolTip(tr('In legenda solo ciò che si vede alla scala della mappa'))
        self.legend_visible_only.setChecked(True)
        self.legend_visible_only.toggled.connect(self._legend_changed)
        grid.addWidget(self.legend_visible_only, 6, 0, 1, 2)
        grid.addWidget(QLabel(tr('Fonte')), 5, 0)
        self.legend_source = QLineEdit()
        self.legend_source.setPlaceholderText(tr('es. Comune, ARPA, OpenStreetMap'))
        self.legend_source.setAccessibleName(tr('Fonte dei dati, stampata in fondo alla tavola'))
        self.legend_source.setToolTip(tr('Fonte dei dati, stampata in fondo alla tavola. Resta salvata nel progetto.'))
        self.legend_source.textEdited.connect(self._legend_source_edited)
        grid.addWidget(self.legend_source, 5, 1)
        self.legend_furniture = QCheckBox(tr('Scala grafica e nord'))
        self.legend_furniture.setChecked(True)
        self.legend_furniture.toggled.connect(self._legend_changed)
        grid.addWidget(self.legend_furniture, 7, 0, 1, 2)
        grid.setColumnStretch(1, 1)
        v.addLayout(grid)

        self.legend_save_btn = QPushButton(tr('Salva…'))
        self.legend_save_btn.setObjectName('PrimaryButton')
        self.legend_save_btn.setMinimumHeight(36)
        self.legend_save_btn.setToolTip(tr('Un solo file: PNG, PDF o SVG'))
        self.legend_save_btn.clicked.connect(self._legend_save)
        self.legend_copy_btn = QPushButton(tr('Copia'))
        self.legend_copy_btn.setMinimumHeight(36)
        self.legend_copy_btn.setToolTip(tr('Copia l’immagine negli appunti, da incollare in documenti e presentazioni'))
        self.legend_copy_btn.clicked.connect(self._legend_copy)
        self.legend_layout_btn = QPushButton(tr('Apri come tavola'))
        self.legend_layout_btn.setMinimumHeight(36)
        self.legend_layout_btn.setToolTip(tr('Aggiunge al progetto un layout di stampa modificabile con mappa e legenda'))
        self.legend_layout_btn.clicked.connect(self._legend_open_layout)
        # Save on its own row, the other two below: long translations never widen the column
        self.legend_save_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        v.addWidget(self.legend_save_btn)
        buttons = QHBoxLayout()
        for button in (self.legend_copy_btn, self.legend_layout_btn):
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            buttons.addWidget(button)
        v.addLayout(buttons)

        zoom = QLabel(tr('Visibilità per zoom'))
        zoom.setObjectName('SectionLabel')
        v.addWidget(zoom)
        zoom_intro = QLabel(tr('Fino a quale scala mostrare ogni layer. Le regole vengono salvate nel progetto: '
                               'valgono in QGIS, nei layout di stampa, in QGIS Server e Lizmap.'))
        zoom_intro.setObjectName('Muted')
        zoom_intro.setWordWrap(True)
        v.addWidget(zoom_intro)
        self.zoom_table = QTableWidget(0, 2)
        self.zoom_table.setHorizontalHeaderLabels([tr('Layer'), tr('Visibile fino a')])
        self.zoom_table.verticalHeader().setVisible(False)
        self.zoom_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.zoom_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = self.zoom_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.zoom_table.setMaximumHeight(220)
        self.zoom_table.setAccessibleName(tr('Visibilità per zoom'))
        v.addWidget(self.zoom_table)
        zoom_buttons = QHBoxLayout()
        self.zoom_suggest_btn = QPushButton(tr('Proponi scale'))
        self.zoom_suggest_btn.setToolTip(tr('Una scala per ogni layer in base al tipo: edifici e punti da vicino, '
                                            'confini e acque sempre.'))
        self.zoom_suggest_btn.clicked.connect(self._zoom_suggest)
        self.zoom_restore_btn = QPushButton(tr('Ripristina'))
        self.zoom_restore_btn.setToolTip(tr('Rimette le scale che i layer avevano prima'))
        self.zoom_restore_btn.setEnabled(False)
        self.zoom_restore_btn.clicked.connect(self._zoom_restore)
        for button in (self.zoom_suggest_btn, self.zoom_restore_btn):
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            zoom_buttons.addWidget(button)
        v.addLayout(zoom_buttons)

        web = self.legend_web_link = QPushButton('›  ' + tr('Pacchetto web'))
        web.setObjectName('LinkButton')
        web.setToolTip(tr('Per il web: GeoServer, Leaflet, OpenLayers, MapLibre') + '. '
                       + tr('Il pacchetto web con le scale è in «Web e condivisione»'))
        web.clicked.connect(lambda: self._go_section('share'))
        v.addWidget(web)
        v.addStretch(1)

        self._legend_title_auto = True
        self._legend_layout = None
        self._legend_unchecked = set()
        self._zoom_backup = {}
        self._zoom_applied = {}     # layer id -> scales EnviroStyle set (to spot later edits)
        self._zoom_filling = False
        canvas = self.iface.mapCanvas()
        canvas.layersChanged.connect(self._legend_layers_changed)
        canvas.extentsChanged.connect(self._legend_canvas_changed)
        return widget

    def _build_legend_view(self, preview_layout):
        """The sheet preview, in place of the layer canvas while Legend is open."""
        self.legend_view = QLabel()
        self.legend_view.setObjectName('LegendSheetView')
        self.legend_view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.legend_view.setMinimumSize(265, 235)
        self.legend_view.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.legend_view.setAccessibleName(tr('Anteprima della mappa con legenda'))
        self.legend_view.setVisible(False)
        preview_layout.insertWidget(preview_layout.indexOf(self.preview) + 1, self.legend_view, 1)

    # ------------------------------------------------------------ state
    def _legend_active(self):
        return self._tab_key() == 'publish'

    def _legend_enter(self, active):
        """Swap the layer canvas for the sheet preview (and back)."""
        if not hasattr(self, 'legend_view'):
            return
        self.preview.setVisible(not active)
        self.legend_view.setVisible(active)
        for control in (self.before_toggle, self.context_check, self.zoom_current,
                        self.zoom_detail, self.zoom_all):
            control.setVisible(not active)
        # the sheet uses every visible layer: no layer to pick, nothing to apply
        layer_mode = getattr(self, '_scope', 'layer') == 'layer'
        for control in (self.layer_choice, self.refresh_layers_btn, self.selector_title, self.role_note):
            control.setVisible(layer_mode and not active)
        for control in (self.apply_btn, self.undo_btn):
            control.setVisible(not active)
        self.preview_title.setText(tr('Anteprima della tavola') if active else
                                   tr('Anteprima del layer') if layer_mode else tr('Anteprima della mappa'))
        if active:
            self._legend_fill_layers()
            self._zoom_fill()
            from qgis.core import QgsProject
            saved, _ok = QgsProject.instance().readEntry('EnviroStyle', 'sheet_source', '')
            if not self.legend_source.isModified():
                self.legend_source.setText(saved)
            if self._legend_title_auto:
                self.legend_title.setText(self._legend_default_title())

    def _legend_default_title(self):
        from qgis.core import QgsProject
        project_title = QgsProject.instance().title().strip()
        if project_title:      # a sheet is about the map: the project's own title first
            return project_title
        palette = self._effective(self._candidate()) or {}
        name = palette.get('name')
        return tr('Legenda') + (' · ' + str(name) if name else '')

    def _legend_source_edited(self, text):
        from qgis.core import QgsProject
        QgsProject.instance().writeEntry('EnviroStyle', 'sheet_source', text.strip())
        self._legend_changed()

    def _legend_title_edited(self, text):
        self._legend_title_auto = not text.strip()
        self._legend_changed()

    def _legend_fill_layers(self):
        from .legend_export_qgis import collect_visible_layers
        self.legend_layers.blockSignals(True)
        self.legend_layers.clear()
        from .legend_names_qgis import legend_name
        for layer in collect_visible_layers(self.iface.mapCanvas()):
            item = QListWidgetItem(legend_name(layer))
            item.setData(Qt.ItemDataRole.UserRole, layer.id())
            item.setToolTip(tr('Doppio clic per cambiare il nome in legenda. Il layer non viene rinominato.')
                            + '\n' + layer.name())
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEditable)
            item.setCheckState(Qt.CheckState.Unchecked if layer.id() in self._legend_unchecked
                               else Qt.CheckState.Checked)
            self.legend_layers.addItem(item)
        self.legend_layers.blockSignals(False)

    def _legend_changed(self, *_):
        if not hasattr(self, 'legend_layers'):
            return
        unchecked = set()
        from qgis.core import QgsProject
        from .legend_names_qgis import legend_name, set_legend_name
        for row in range(self.legend_layers.count()):
            item = self.legend_layers.item(row)
            layer = QgsProject.instance().mapLayer(item.data(Qt.ItemDataRole.UserRole))
            if layer is not None and item.text() != legend_name(layer):
                set_legend_name(layer, item.text())
                if not item.text().strip():
                    self.legend_layers.blockSignals(True)
                    item.setText(legend_name(layer))
                    self.legend_layers.blockSignals(False)
            if item.checkState() != Qt.CheckState.Checked:
                unchecked.add(item.data(Qt.ItemDataRole.UserRole))
        self._legend_unchecked = unchecked
        if self._legend_active():
            self._request_preview()

    def _legend_canvas_changed(self, *_):
        if self.isVisible() and self._legend_active():
            self._request_preview()

    def _legend_layers_changed(self, *_):
        if self.isVisible() and self._legend_active():
            self._legend_fill_layers()
            self._zoom_fill()
            self._request_preview()

    def _legend_options(self):
        return {'title': self.legend_title.text(),
                'columns': self.legend_columns.value(),
                'position': self.legend_position.currentData(),
                'background': self.legend_background.currentData(),
                'scale': self.legend_scale.currentData(),
                'visible_only': self.legend_visible_only.isChecked(),
                'source': self.legend_source.text(),
                'furniture': self.legend_furniture.isChecked()}

    def _legend_build(self):
        from .legend_export_qgis import collect_visible_layers
        from .legend_sheet_qgis import build_sheet
        from qgis.core import QgsProject
        canvas = self.iface.mapCanvas()
        layers = collect_visible_layers(canvas)
        in_legend = [layer for layer in layers if layer.id() not in self._legend_unchecked]
        return build_sheet(QgsProject.instance(), layers, in_legend, canvas.extent(),
                           canvas.mapSettings().destinationCrs(), self._legend_options(),
                           name='EnviroStyle | ' + tr('Legenda'))

    # ------------------------------------------------------------ preview
    def _render_legend_preview(self):
        from .legend_sheet_qgis import render_image
        self._ready_to_apply = False
        self.apply_btn.setEnabled(False)
        try:
            self._legend_layout = self._legend_build()
            size = self.legend_view.size()
            image = render_image(self._legend_layout, max(200, size.width() - 8), max(160, size.height() - 8))
        except (ValueError, RuntimeError) as exc:
            self._legend_layout = None
            self.legend_view.setPixmap(QPixmap())
            self.legend_view.setText(str(exc))
            self.status.setText(str(exc))
            self._legend_set_enabled(False)
            return
        self.legend_view.setPixmap(QPixmap.fromImage(image))
        self._legend_set_enabled(True)
        note, self._legend_note = getattr(self, '_legend_note', ''), ''
        self.status.setText(note or tr('Mappa e legenda come verranno salvate. La mappa segue la vista corrente di QGIS.'))

    def _legend_set_enabled(self, enabled):
        for button in (self.legend_save_btn, self.legend_copy_btn, self.legend_layout_btn):
            button.setEnabled(enabled)

    # ------------------------------------------------------------ actions
    def _legend_save(self):
        from .legend_sheet_qgis import save_sheet
        if self._legend_layout is None:
            return
        palette = (self._effective(self._candidate()) or {}).get('name', 'map')
        import re
        stem = 'legend_' + (re.sub(r'[^a-zA-Z0-9._-]+', '_', str(palette)).strip('._')[:42] or 'map')
        path, chosen = QFileDialog.getSaveFileName(
            self, tr('Salva mappa e legenda'), stem + '.png', ';;'.join(f for _e, f in FILE_FILTERS))
        if not path:
            return
        if not any(path.lower().endswith('.' + ext) for ext, _f in FILE_FILTERS):
            path += '.' + next((ext for ext, f in FILE_FILTERS if f == chosen), 'png')
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            # always a fresh layout: layers may have changed since the preview
            target = save_sheet(self._legend_build(), path)
        except (ValueError, RuntimeError, OSError) as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, tr('Esportazione fallita'), str(exc))
            return
        QApplication.restoreOverrideCursor()
        self.status.setText(tr('Salvato: ') + str(target))

    def _legend_copy(self):
        from .legend_sheet_qgis import clipboard_image
        if self._legend_layout is None:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            image = clipboard_image(self._legend_build())
        except (ValueError, RuntimeError) as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, tr('Esportazione fallita'), str(exc))
            return
        QApplication.restoreOverrideCursor()
        QApplication.clipboard().setImage(image)
        self.status.setText(tr('Copiata negli appunti: incollala in un documento o in una presentazione.'))

    def _legend_open_layout(self):
        from .legend_sheet_qgis import add_sheet_to_project
        try:
            layout = add_sheet_to_project(self._legend_build(), 'EnviroStyle | ' + tr('Legenda'))
        except (ValueError, RuntimeError) as exc:
            QMessageBox.warning(self, tr('Legenda non creata'), str(exc))
            return
        if hasattr(self.iface, 'openLayoutDesigner'):
            self.iface.openLayoutDesigner(layout)
        else:
            QMessageBox.information(self, 'EnviroStyle',
                                    tr('Layout creato. Aprilo dal Gestore layout QGIS: ') + layout.name())

    # ------------------------------------------------------------ visibility by zoom
    def _zoom_layers(self):
        from .legend_export_qgis import collect_visible_layers
        return collect_visible_layers(self.iface.mapCanvas())

    def _zoom_fill(self):
        from .envirostyle.scale_rules import SCALE_STEPS, describe
        from .scale_visibility_qgis import current_max_scale
        self._zoom_filling = True
        layers = self._zoom_layers()
        self.zoom_table.setRowCount(len(layers))
        for row, layer in enumerate(layers):
            name = QTableWidgetItem(layer.name())
            name.setData(Qt.ItemDataRole.UserRole, layer.id())
            self.zoom_table.setItem(row, 0, name)
            combo = QComboBox()
            combo.addItem(tr('Sempre'), None)
            for step in SCALE_STEPS:
                combo.addItem(describe(step), step)
            current = current_max_scale(layer)
            index = combo.findData(current)
            if index < 0:   # a scale set by hand in QGIS: keep it as it is
                combo.addItem(describe(current), current)
                index = combo.count() - 1
            combo.setCurrentIndex(index)
            combo.setAccessibleName(tr('Visibile fino a') + ' · ' + layer.name())
            combo.currentIndexChanged.connect(
                lambda _i, c=combo, lid=layer.id(): self._zoom_set(lid, c.currentData()))
            self.zoom_table.setCellWidget(row, 1, combo)
        self.zoom_table.resizeRowsToContents()
        self.zoom_restore_btn.setEnabled(bool(self._zoom_backup))
        self._zoom_filling = False

    def _zoom_set(self, layer_id, max_scale, refresh=True):
        from qgis.core import QgsProject
        from .scale_visibility_qgis import set_max_scale, snapshot
        layer = QgsProject.instance().mapLayer(layer_id)
        if layer is None or self._zoom_filling:
            return
        if layer_id not in self._zoom_backup:
            self._zoom_backup.update(snapshot([layer]))
        set_max_scale(layer, max_scale)
        self._zoom_applied.update(snapshot([layer]))
        QgsProject.instance().setDirty(True)
        self.zoom_restore_btn.setEnabled(True)
        if refresh:
            self.iface.mapCanvas().refresh()
            self._request_preview()

    def _zoom_suggest(self):
        from .envirostyle.scale_rules import suggest_max_scale
        from .scale_visibility_qgis import geometry_of
        changed = 0
        for row in range(self.zoom_table.rowCount()):
            layer = self._zoom_layer_at(row)
            combo = self.zoom_table.cellWidget(row, 1)
            if layer is None or combo is None:
                continue
            index = combo.findData(suggest_max_scale(layer.name(), geometry_of(layer)))
            if index >= 0 and index != combo.currentIndex():
                combo.blockSignals(True)
                combo.setCurrentIndex(index)
                combo.blockSignals(False)
                self._zoom_set(layer.id(), combo.currentData(), refresh=False)
                changed += 1
        self.iface.mapCanvas().refresh()
        self._request_preview()
        self._legend_note = (tr('Scale proposte per {n} layer e salvate nel progetto. «Ripristina» le annulla.').format(n=changed)
                             if changed else tr('Le scale dei layer corrispondono già alla proposta.'))

    def _zoom_layer_at(self, row):
        from qgis.core import QgsProject
        item = self.zoom_table.item(row, 0)
        return QgsProject.instance().mapLayer(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def _zoom_restore(self):
        from qgis.core import QgsProject
        from .scale_visibility_qgis import restore
        kept = restore(QgsProject.instance(), self._zoom_backup, getattr(self, '_zoom_applied', None))
        self._zoom_backup = {}
        self._zoom_applied = {}
        self._zoom_fill()
        self.iface.mapCanvas().refresh()
        self._request_preview()
        self._legend_note = tr('Scale dei layer ripristinate.')
        if kept:
            self._legend_note += ' ' + tr('Lasciate come sono le scale cambiate dopo in QGIS: {n}.').format(
                n=', '.join(kept))

    # ------------------------------------------------------------ web package
    def _legend_export_web(self):
        """SLD + QML with the scale rules, and the web legend, in a new folder."""
        from .web_legend_qgis import export_web_package
        from .legend_export_qgis import collect_visible_layers
        parent = QFileDialog.getExistingDirectory(self, tr('Scegli dove creare il pacchetto web'))
        if not parent:
            return
        unchecked = getattr(self, '_legend_unchecked', set())
        layers = [layer for layer in collect_visible_layers(self.iface.mapCanvas()) if layer.id() not in unchecked]
        title = self.legend_title.text().strip() if hasattr(self, 'legend_title') else ''
        labels = {'visible_from': tr('Visibile da'), 'zoom_in': tr('Avvicinati per vedere i layer')}
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            summary = export_web_package(parent, layers, title=title or self._legend_default_title(), labels=labels)
        except (ValueError, RuntimeError, OSError) as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, tr('Esportazione fallita'), str(exc))
            return
        QApplication.restoreOverrideCursor()
        text = (tr('Pacchetto web creato: {n} layer in legenda, {s} stili SLD ({k} con regole di scala).')
                .format(n=summary['layers'], s=summary['sld'], k=summary['sld_with_scales'])
                + '\n' + summary['folder'] + '\n\n'
                + tr('Istruzioni per GeoServer, Leaflet, OpenLayers, MapLibre e Lizmap nel file README.md.'))
        if summary['warnings']:
            text += '\n\n' + '\n'.join(summary['warnings'][:5])
        box = QMessageBox(QMessageBox.Icon.Information, tr('Pacchetto web'), text, parent=self)
        open_button = box.addButton(tr('Apri la cartella'), QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if box.clickedButton() is open_button:
            QDesktopServices.openUrl(QUrl.fromLocalFile(summary['folder']))
        self.status.setText(tr('Pacchetto web creato: ') + summary['folder'])

