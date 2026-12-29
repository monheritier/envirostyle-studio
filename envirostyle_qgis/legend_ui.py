"""Studio section "Atlas": the ArchiMap atlas, the map with its legend, or the legend alone.

The right side of the Studio shows the sheet exactly as it will be saved,
copied or opened as a print layout (legend_sheet_qgis builds it). The left
column holds every option in sight: map with legend or legend alone, title,
layers, columns, background and, with a map, scale, grid and source.

"Visibility by zoom" sets, for each layer, the smallest scale at which it is
drawn. The rules are written into the project layers (undoable from here), so
QGIS, its print layouts, QGIS Server and Lizmap all follow them.
"""
from qgis.PyQt.QtCore import Qt, QTimer, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QPixmap
from qgis.PyQt.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton,
    QScrollArea, QSizePolicy, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .atlas_ui import AtlasMixin
from .i18n import tr
from .map_stage import FlowLayout
from .icons import icon as ui_icon

FILE_FILTERS = (('png', 'PNG (*.png)'), ('pdf', 'PDF (*.pdf)'), ('svg', 'SVG (*.svg)'))


class SheetView(QLabel):
    """The sheet, drawn again when its room changes; for a few pixels it is only made smaller."""

    def __init__(self, redraw):
        super().__init__()
        self._redraw, self._drawn = redraw, None

    def setPixmap(self, pixmap):
        super().setPixmap(pixmap)
        self._drawn = self.size()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._drawn is not None and (abs(self.width() - self._drawn.width()) > 24 or abs(self.height() - self._drawn.height()) > 24):
            self._redraw()
        elif self.pixmap() is not None and (self.pixmap().width() > self.width() or self.pixmap().height() > self.height()):
            super().setPixmap(self.pixmap().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))


class LegendSectionMixin(AtlasMixin):
    # ------------------------------------------------------------ build
    def _build_legend_section(self):
        """The Legend page. Web exports live in "Web & sharing"; a link leads there."""
        widget = QWidget()
        v = QVBoxLayout(widget)
        v.setContentsMargins(4, 8, 4, 6)
        v.setSpacing(8)

        options = QWidget()
        panel = QVBoxLayout(options)
        panel.setContentsMargins(0, 0, 8, 0)
        panel.setSpacing(8)
        # what to make; the atlas has its own tool, so this list is only the state behind the two choices
        self.legend_position = QComboBox(options)
        for key in ('atlas', 'right', 'below', 'legend'):
            self.legend_position.addItem(key, key)
        self.legend_position.hide()
        self.legend_position.currentIndexChanged.connect(self._legend_position_changed)
        choice = QHBoxLayout()
        choice.setSpacing(6)
        self.legend_with_map, self.legend_alone = QPushButton(tr('Mappa con legenda')), QPushButton(tr('Solo legenda'))
        for button, picture, alone in ((self.legend_with_map, 'map', False), (self.legend_alone, 'list', True)):
            button.setObjectName('ToolChoice')
            button.setCheckable(True)
            button.setIcon(ui_icon(picture, self))
            button.setMinimumHeight(34)
            button.clicked.connect(lambda _on=False, only=alone: self._legend_choose(only))
            choice.addWidget(button, 1)
        panel.addLayout(choice)

        def field(name, control):
            """A control with its name above: two of them fit side by side in the column."""
            cell = QWidget()
            box = QVBoxLayout(cell)
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(3)
            label = QLabel(name)
            label.setObjectName('Muted')
            label.setBuddy(control)
            box.addWidget(label)
            box.addWidget(control)
            if isinstance(control, QComboBox):
                control.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                control.setMinimumContentsLength(6)
            return cell
        self.legend_title = QLineEdit()
        self.legend_title.setAccessibleName(tr('Titolo della legenda'))
        self.legend_title.textEdited.connect(self._legend_title_edited)
        panel.addWidget(field(tr('Titolo'), self.legend_title))
        self.legend_layers = QListWidget()
        self.legend_layers.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.legend_layers.setAccessibleName(tr('Layer nella legenda'))
        self.legend_layers.itemChanged.connect(self._legend_changed)
        panel.addWidget(field(tr('Nella legenda') + ' · ' + tr('doppio clic per cambiare un nome'), self.legend_layers))

        self.legend_place = QComboBox()
        self.legend_place.addItem(tr('Accanto alla mappa'), 'right')
        self.legend_place.addItem(tr('Sotto la mappa'), 'below')
        self.legend_place.activated.connect(lambda _i: self._legend_choose(False))
        self.legend_columns = QSpinBox()
        self.legend_columns.setRange(0, 4)
        self.legend_columns.setSpecialValueText(tr('Automatico'))      # 0: as many as a readable sheet needs
        self.legend_columns.valueChanged.connect(self._legend_changed)
        self.legend_background = QComboBox()
        self.legend_background.addItem(tr('Chiaro'), 'light')
        self.legend_background.addItem(tr('Scuro'), 'dark')
        self.legend_background.currentIndexChanged.connect(self._legend_changed)
        from .envirostyle.scale_rules import SCALE_STEPS, describe
        self.legend_scale = QComboBox()
        self.legend_scale.setAccessibleName(tr('Scala della mappa nella tavola'))
        self.legend_scale.addItem(tr('Vista corrente di QGIS'), None)
        for step in SCALE_STEPS:
            self.legend_scale.addItem(describe(step), step)
        self.legend_scale.currentIndexChanged.connect(self._legend_changed)
        self.legend_graticule = QComboBox()
        for key, label in ((None, tr('Nessuna')), ('map', tr('Coordinate della proiezione')), ('degrees', tr('Gradi (WGS 84)'))):
            self.legend_graticule.addItem(label, key)
        self.legend_graticule.setAccessibleName(tr('Griglia delle coordinate sulla mappa'))
        self.legend_graticule.setToolTip(tr('Griglia delle coordinate sulla mappa'))
        self.legend_graticule.currentIndexChanged.connect(self._legend_changed)
        self.legend_source = QLineEdit()
        self.legend_source.setPlaceholderText(tr('es. Comune, ARPA, OpenStreetMap'))
        self.legend_source.setAccessibleName(tr('Fonte dei dati, stampata in fondo alla tavola'))
        self.legend_source.setToolTip(tr('Fonte dei dati, stampata in fondo alla tavola. Resta salvata nel progetto.'))
        self.legend_source.textEdited.connect(self._legend_source_edited)
        self.legend_visible_only = QCheckBox(tr('Legenda: solo ciò che si vede'))
        self.legend_visible_only.setToolTip(tr('In legenda solo ciò che si vede alla scala della mappa'))
        self.legend_visible_only.setChecked(True)
        self.legend_furniture = QCheckBox(tr('Scala grafica e nord'))
        self.legend_furniture.setChecked(True)
        self.legend_areas = QCheckBox(tr('Legenda divisa per ambiti'))
        self.legend_areas.setToolTip(tr('Idrologia, vegetazione, fauna, opere urbane… Se i layer sono in gruppi nel pannello di QGIS, '
                                        'valgono i tuoi gruppi.'))
        for box in (self.legend_visible_only, self.legend_areas, self.legend_furniture):
            box.toggled.connect(self._legend_changed)

        both = QHBoxLayout()
        both.setSpacing(10)
        both.addWidget(field(tr('Colonne'), self.legend_columns), 1)
        both.addWidget(field(tr('Sfondo'), self.legend_background), 1)
        panel.addLayout(both)
        self.legend_map_options = QWidget()             # nothing here changes a legend without its map
        grid = QGridLayout(self.legend_map_options)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        for at, (name, control) in enumerate(((tr('Posizione della legenda'), self.legend_place), (tr('Scala'), self.legend_scale),
                                              (tr('Griglia'), self.legend_graticule), (tr('Fonte'), self.legend_source))):
            grid.addWidget(field(name, control), at // 2, at % 2)
        for column in (0, 1):
            grid.setColumnStretch(column, 1)
        panel.addWidget(self.legend_map_options)
        checks = QWidget()
        row = FlowLayout(checks, 14)
        for box in (self.legend_areas, self.legend_visible_only, self.legend_furniture):
            row.addWidget(box)
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        policy.setHeightForWidth(True)
        checks.setSizePolicy(policy)
        panel.addWidget(checks)
        panel.addStretch(1)

        self.legend_save_btn = QPushButton(tr('Salva…'))
        self.legend_save_btn.setObjectName('PrimaryButton')
        self.legend_save_btn.setMinimumHeight(36)
        self.legend_save_btn.setToolTip(tr('Un solo file: PNG, PDF o SVG'))
        self.legend_save_btn.clicked.connect(self._legend_save)
        # one main button; the two other ways to take the sheet away are in a menu
        self.legend_more_btn = QPushButton(tr('Altro'))
        self.legend_more_btn.setMinimumHeight(34)
        self.legend_more_btn.setAccessibleName(tr('Altre azioni'))
        more = QMenu(self.legend_more_btn)
        more.setToolTipsVisible(True)
        self.legend_copy_btn = more.addAction(tr('Copia'), self._legend_copy)
        self.legend_copy_btn.setToolTip(tr('Copia l’immagine negli appunti, da incollare in documenti e presentazioni'))
        self.legend_layout_btn = more.addAction(tr('Apri come tavola'), self._legend_open_layout)
        self.legend_layout_btn.setToolTip(tr('Aggiunge al progetto un layout di stampa modificabile con mappa e legenda'))
        self.legend_more_btn.setMenu(more)

        self.legend_options_panel = QScrollArea()
        self.legend_options_panel.setWidgetResizable(True)
        self.legend_options_panel.setFrameShape(QFrame.Shape.NoFrame)
        self.legend_options_panel.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.legend_options_panel.setWidget(options)
        self._publish_strip = self._build_publish_strip()
        zoom_page = QWidget()
        zoom_box = QVBoxLayout(zoom_page)
        zoom_box.setContentsMargins(0, 0, 0, 0)
        v.addWidget(zoom_page)
        self.zoom_page = zoom_page
        zoom_intro = QLabel(tr('Fino a quale scala mostrare ogni layer. Le regole vengono salvate nel progetto: '
                               'valgono in QGIS, nei layout di stampa, in QGIS Server e Lizmap.'))
        zoom_intro.setObjectName('Muted')
        zoom_intro.setWordWrap(True)
        zoom_box.addWidget(zoom_intro)
        self.zoom_table = QTableWidget(0, 2)
        self.zoom_table.setHorizontalHeaderLabels([tr('Layer'), tr('Visibile fino a')])
        self.zoom_table.verticalHeader().setVisible(False)
        self.zoom_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.zoom_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = self.zoom_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.zoom_table.setAccessibleName(tr('Visibilità per zoom'))
        zoom_box.addWidget(self.zoom_table)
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
            button.setMinimumWidth(130)         # side by side also with the wide fonts of Linux
            zoom_buttons.addWidget(button)
        zoom_box.addLayout(zoom_buttons)

        v.addStretch(1)

        self._legend_title_auto = True
        self._legend_layout = None
        self._atlas = None
        self._legend_unchecked = set()
        self._legend_seen, self._legend_backdrops = set(), set()     # backgrounds start unticked, once
        self._zoom_backup = {}
        self._zoom_applied = {}     # layer id -> scales EnviroStyle set (to spot later edits)
        self._zoom_filling = False
        canvas = self.iface.mapCanvas()
        canvas.layersChanged.connect(self._legend_layers_changed)
        canvas.extentsChanged.connect(self._legend_canvas_changed)
        self._sync_atlas_controls()
        return widget

    def _build_legend_view(self, preview_layout):
        """The sheet preview, in place of the layer canvas while Legend is open."""
        self.legend_view = SheetView(lambda: self._request_preview() if self._legend_active() else None)
        self.legend_view.setObjectName('LegendSheetView')
        self.legend_view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.legend_view.setMinimumSize(265, 235)
        self.legend_view.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.legend_view.setAccessibleName(tr('Anteprima della mappa con legenda'))
        self.legend_view.setVisible(False)
        preview_layout.insertWidget(preview_layout.indexOf(self.compare_split) + 1, self.legend_view, 1)

    def _build_publish_strip(self):
        """Beside the sheet: the plates of the atlas, or everything that can be chosen about a single sheet."""
        strip = QWidget()
        line = QVBoxLayout(strip)
        line.setContentsMargins(0, 4, 0, 0)
        line.setSpacing(8)
        line.addWidget(self._build_atlas_panel(), 1)
        line.addWidget(self.legend_options_panel, 1)
        actions = QWidget()
        row = FlowLayout(actions)
        for button in (self.atlas_again_btn, self.legend_more_btn):
            row.addWidget(button)
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        policy.setHeightForWidth(True)
        actions.setSizePolicy(policy)
        line.addWidget(actions)
        self._page_timer = QTimer(self)
        self._page_timer.setSingleShot(True)
        self._page_timer.setInterval(30)
        self._page_timer.timeout.connect(self._draw_next_page)
        return strip

    # ------------------------------------------------------------ state
    def _legend_active(self):
        return self._tab_key() == 'publish'

    def _legend_enter(self, active):
        """Swap the layer canvas for the sheet preview (and back)."""
        if not hasattr(self, 'legend_view'):
            return
        self.preview.setVisible(not active)
        self.compare_split.setVisible(not active)     # its empty frame would keep half of the space
        self.legend_view.setVisible(active)
        tab = self._tab_key()
        self.view_btn.setVisible(not active)
        layer_mode = getattr(self, '_scope', 'layer') == 'layer' and tab not in ('home', 'doctor', 'share')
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
        if self._is_atlas():
            return QgsProject.instance().baseName().replace('_', ' ').strip() or tr('Atlante')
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
        from .atlas_facts_qgis import is_backdrop
        canvas = self.iface.mapCanvas()
        layers = collect_visible_layers(canvas)
        fresh = [layer for layer in layers if layer.id() not in self._legend_seen]
        self._legend_seen |= {layer.id() for layer in fresh}
        backdrops = {layer.id() for layer in fresh if is_backdrop(layer, canvas.extent(), canvas.mapSettings().destinationCrs())}
        if any(layer.id() not in backdrops | self._legend_unchecked for layer in layers):       # never an empty legend
            self._legend_backdrops |= backdrops
            self._legend_unchecked |= backdrops
        for layer in layers:
            item = QListWidgetItem(legend_name(layer))
            item.setData(Qt.ItemDataRole.UserRole, layer.id())
            item.setToolTip(tr('Doppio clic per cambiare il nome in legenda. Il layer non viene rinominato.')
                            + '\n' + layer.name())
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEditable)
            item.setCheckState(Qt.CheckState.Unchecked if layer.id() in self._legend_unchecked
                               else Qt.CheckState.Checked)
            self.legend_layers.addItem(item)
        self.legend_layers.blockSignals(False)
        rows = max(2, min(7, self.legend_layers.count()))           # as tall as its layers: the options stay close
        self.legend_layers.setFixedHeight(rows * max(18, self.legend_layers.sizeHintForRow(0)) + 8)

    def _is_atlas(self):
        return self.legend_position.currentData() == 'atlas'

    def _legend_position_changed(self, *_):
        self._sync_atlas_controls()
        if self._legend_title_auto and self._legend_active():
            self.legend_title.setText(self._legend_default_title())
        self._legend_changed()

    def _legend_choose(self, alone=None):
        """The legend by itself, or the map with its legend where it was last time."""
        if alone is None:                               # from the tool: the last sheet made
            alone = self.legend_alone.isChecked()
        self.legend_position.setCurrentIndex(self.legend_position.findData('legend' if alone else self.legend_place.currentData()))
        self._sync_atlas_controls()
        self._sync_section_buttons()

    def _sync_atlas_controls(self):
        """Only the options that change the chosen product are shown."""
        atlas, position = self._is_atlas(), self.legend_position.currentData()
        self.atlas_area.setVisible(atlas)
        self.legend_options_panel.setVisible(not atlas)
        self.atlas_again_btn.setVisible(atlas)
        if not atlas:                                          # from the atlas you come back to the last choice
            self.legend_alone.setChecked(position == 'legend')
            self.legend_with_map.setChecked(position != 'legend')
        self.legend_map_options.setVisible(position != 'legend')
        self.legend_furniture.setVisible(position != 'legend')
        self.legend_visible_only.setVisible(position != 'legend')
        self.legend_place.setCurrentIndex(max(0, self.legend_place.findData(position)) if position in ('right', 'below')
                                          else self.legend_place.currentIndex())
        self.legend_save_btn.setToolTip(tr('Un PDF con tutte le tavole, o una PNG per tavola') if atlas
                                        else tr('Un solo file: PNG, PDF o SVG'))
        self.legend_copy_btn.setText(tr('Copia la pagina') if atlas else tr('Copia'))

    def _open_style_rules(self):
        from .style_rules_ui import StyleRulesDialog
        self._rules_dialog = StyleRulesDialog(self.iface, self)
        self._rules_dialog.show()
        return self._rules_dialog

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
        self._sync_section_buttons()

    def _legend_canvas_changed(self, *_):
        if self.isVisible() and self._legend_active() and not (self._is_atlas() and self._atlas_set['frame'] == 'whole'):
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
                'grid': self.legend_graticule.currentData(),
                'areas': self.legend_areas.isChecked(),
                'furniture': self.legend_furniture.isChecked()}

    def _legend_build(self, position=None, editable=False):
        """The layout to show or save; position overrides the choice on screen (the Publication Kit's sheet)."""
        from .legend_export_qgis import collect_visible_layers
        from .legend_sheet_qgis import build_sheet
        from qgis.core import QgsProject
        if (position or self.legend_position.currentData()) == 'atlas':
            return self._atlas_build(editable)
        canvas = self.iface.mapCanvas()
        layers = collect_visible_layers(canvas)
        in_legend = [layer for layer in layers if layer.id() not in self._legend_unchecked]
        options = self._legend_options()
        options['position'] = position or options['position']
        if options['position'] == 'legend':             # no map: no scale that could hide a layer
            options['scale'] = None
        return build_sheet(QgsProject.instance(), layers, in_legend, canvas.extent(),
                           canvas.mapSettings().destinationCrs(), options,
                           name='EnviroStyle | ' + tr('Legenda'))

    # ------------------------------------------------------------ preview
    def _render_legend_preview(self):
        from .legend_sheet_qgis import render_image
        self._ready_to_apply = False
        self.apply_btn.setEnabled(False)
        try:
            if self._is_atlas():
                return self._atlas_preview()
            self._atlas = None
            self._legend_layout = self._legend_build()
            size = self.legend_view.size()
            image = render_image(self._legend_layout, max(200, size.width() - 8), max(160, size.height() - 8))
        except (ValueError, RuntimeError) as exc:
            self._legend_layout = self._atlas = None
            self.legend_view.setPixmap(QPixmap())
            self.legend_view.setText(str(exc))
            self.status.setText(str(exc))
            self._legend_set_enabled(False)
            return
        self.legend_view.setPixmap(QPixmap.fromImage(image))
        self._legend_set_enabled(True)
        note, self._legend_note = getattr(self, '_legend_note', ''), ''
        self.status.setText(note or (tr('La legenda come verrà salvata.') if self.legend_position.currentData() == 'legend' else
                                     tr('Mappa e legenda come verranno salvate. La mappa segue la vista corrente di QGIS.')))

    def _legend_set_enabled(self, enabled):
        for button in (self.legend_save_btn, self.legend_copy_btn, self.legend_layout_btn):
            button.setEnabled(enabled)

    # ------------------------------------------------------------ actions
    @staticmethod
    def _prepared(layout):
        """An atlas with its drawings at print quality; any other layout as it is."""
        atlas = getattr(layout, 'es_atlas', None)
        if atlas is not None:
            atlas.prepare_all()
        return layout

    def _legend_save(self):
        from .legend_sheet_qgis import save_sheet
        if self._legend_layout is None:
            return
        palette = (self._effective(self._candidate()) or {}).get('name', 'map')
        import re
        stem = 'legend_' + (re.sub(r'[^a-zA-Z0-9._-]+', '_', str(palette)).strip('._')[:42] or 'map')
        filters = FILE_FILTERS
        if self._atlas is not None:
            filters = (FILE_FILTERS[1], FILE_FILTERS[0])
            stem = 'archimap' + stem[len('legend'):]
        path, chosen = QFileDialog.getSaveFileName(
            self, tr('Salva l’atlante') if self._atlas is not None else tr('Salva mappa e legenda'),
            f'{stem}.{filters[0][0]}', ';;'.join(f for _e, f in filters))
        if not path:
            return
        if not any(path.lower().endswith('.' + ext) for ext, _f in filters):
            path += '.' + next((ext for ext, f in filters if f == chosen), filters[0][0])
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            # always a fresh layout: layers may have changed since the preview
            target = save_sheet(self._prepared(self._legend_build()), path)
        except (ValueError, RuntimeError, OSError) as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, tr('Esportazione fallita'), str(exc))
            return
        QApplication.restoreOverrideCursor()
        if self._atlas is not None:
            self._atlas_learn()
        self.status.setText(tr('Salvato: ') + str(target))
        self.thanks_row.ask()

    def _legend_copy(self):
        from .legend_sheet_qgis import clipboard_image
        if self._legend_layout is None:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            if self._atlas is not None:
                self._atlas.prepare(0, 2600)
            image = clipboard_image(self._legend_layout if self._atlas is not None else self._legend_build())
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
            name = 'ArchiMap' if self._is_atlas() else tr('Legenda')
            layout = add_sheet_to_project(self._prepared(self._legend_build(editable=True)), 'EnviroStyle | ' + name)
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
        # every layer in sight while there is room; a long list scrolls with the drawer
        table = self.zoom_table
        rows = sum(table.rowHeight(row) for row in range(table.rowCount()))
        table.setFixedHeight(max(120, table.horizontalHeader().sizeHint().height() + rows + 2 * table.frameWidth() + 2))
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
        # a background left out of the legend is still part of the web map
        unchecked = getattr(self, '_legend_unchecked', set()) - getattr(self, '_legend_backdrops', set())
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

