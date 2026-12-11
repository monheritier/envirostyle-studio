"""Studio section "Legend": the map and its legend as one sheet.

The right side of the Studio shows the sheet exactly as it will be saved,
copied or opened as a print layout (legend_sheet_qgis builds it). The left
column chooses which layers go in the legend, the title, the arrangement,
the columns and the background.
"""
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QPixmap
from qgis.PyQt.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSizePolicy, QSpinBox,
    QVBoxLayout, QWidget,
)

from .i18n import tr

FILE_FILTERS = (('png', 'PNG (*.png)'), ('pdf', 'PDF (*.pdf)'), ('svg', 'SVG (*.svg)'))


class LegendSectionMixin:
    # ------------------------------------------------------------ build
    def _build_legend_section(self, web_cards):
        """The Legend page; web_cards are the (title, description, callback) web exports."""
        from .navigation import action_card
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
        grid.setColumnStretch(1, 1)
        v.addLayout(grid)

        buttons = QHBoxLayout()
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
        for button in (self.legend_save_btn, self.legend_copy_btn, self.legend_layout_btn):
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            buttons.addWidget(button)
        v.addLayout(buttons)

        web = QLabel(tr('Esportazioni per il web'))
        web.setObjectName('SectionLabel')
        v.addWidget(web)
        for card_title, description, callback in web_cards:
            v.addWidget(action_card(card_title, description, callback))
        v.addStretch(1)

        self._legend_title_auto = True
        self._legend_layout = None
        self._legend_unchecked = set()
        canvas = self.iface.mapCanvas()
        canvas.layersChanged.connect(self._legend_canvas_changed)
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
            if self._legend_title_auto:
                self.legend_title.setText(self._legend_default_title())

    def _legend_default_title(self):
        palette = self._effective(self._candidate()) or {}
        name = palette.get('name')
        return tr('Legenda') + (' · ' + str(name) if name else '')

    def _legend_title_edited(self, text):
        self._legend_title_auto = not text.strip()
        self._legend_changed()

    def _legend_fill_layers(self):
        from .legend_export_qgis import collect_visible_layers
        self.legend_layers.blockSignals(True)
        self.legend_layers.clear()
        for layer in collect_visible_layers(self.iface.mapCanvas()):
            item = QListWidgetItem(layer.name())
            item.setData(Qt.ItemDataRole.UserRole, layer.id())
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked if layer.id() in self._legend_unchecked
                               else Qt.CheckState.Checked)
            self.legend_layers.addItem(item)
        self.legend_layers.blockSignals(False)

    def _legend_changed(self, *_):
        if not hasattr(self, 'legend_layers'):
            return
        unchecked = set()
        for row in range(self.legend_layers.count()):
            item = self.legend_layers.item(row)
            if item.checkState() != Qt.CheckState.Checked:
                unchecked.add(item.data(Qt.ItemDataRole.UserRole))
        self._legend_unchecked = unchecked
        if self._legend_active():
            self._request_preview()

    def _legend_canvas_changed(self, *_):
        if self.isVisible() and self._legend_active():
            self._legend_fill_layers()
            self._request_preview()

    def _legend_options(self):
        return {'title': self.legend_title.text(),
                'columns': self.legend_columns.value(),
                'position': self.legend_position.currentData(),
                'background': self.legend_background.currentData()}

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
        self.status.setText(tr('Mappa e legenda come verranno salvate. La mappa segue la vista corrente di QGIS.'))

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
