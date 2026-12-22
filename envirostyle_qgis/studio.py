"""EnviroStyle Studio 1.3: centered, adaptive, theme-aware PyQGIS dialog.

Only ``_apply_clicked`` and ``_undo_clicked`` change a user's source layer.
Everything else builds renderers on a cloned, unpublished QgsVectorLayer.
"""

from __future__ import annotations

import json
import re

from qgis.PyQt.QtCore import Qt, QTimer, QSettings, QEvent
from qgis.PyQt.QtGui import QColor, QIcon, QPainter, QPixmap, QLinearGradient
from qgis.PyQt.QtWidgets import (
    QApplication,
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout,
    QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox,
    QPushButton, QScrollArea, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
    QSplitter, QSizePolicy,
)
from qgis.core import (
    Qgis, QgsCoordinateTransform, QgsFeatureRequest, QgsProject,
    QgsRectangle, QgsVectorLayer, QgsWkbTypes, QgsCategorizedSymbolRenderer,
    QgsSingleSymbolRenderer,
)
from qgis.gui import QgsMapCanvas, QgsMapToolPan

from .envirostyle.core import (
    get_water_palette, list_water_palettes, list_themes, suggest_style,
)
from .envirostyle.matching import clean_hex, match_palettes
from .qgis_adapter import apply_style, WATER_METHODS
from .envirostyle.context_scope import allowed_auto_styles, semantic_role
from .ui_theme import qt_tokens, qss
from .i18n import tr
from .lab import lab_enabled
from .studio_palette import MAP_SCOPE, PaletteTabMixin
from .symbol_studio_ui import SymbolStudioMixin
from .layer_doctor.ui.panel import LayerDoctorMixin
from .navigation import NavigationMixin
from .legend_ui import LegendSectionMixin
from .tour import TourMixin


STYLE_LABELS = {
    'auto': 'Suggerito per il layer',
    'water_gradient': 'Acqua - gradiente e texture',
    'water_flat': 'Acqua - semplice',
    'greenspace': 'Vegetazione',
    'buildings': 'Edifici',
    'site': 'Area studio',
    'transport': 'Viabilita',
    'categorized': 'Uso del suolo (classi)',
}


def _chip(p, width=92, height=20):
    pix = QPixmap(width, height)
    pix.fill(QColor('#FFFFFF'))
    painter = QPainter(pix)
    gradient = QLinearGradient(0, 0, width, 0)
    gradient.setColorAt(0, QColor(p['edge']))
    gradient.setColorAt(1, QColor(p['center']))
    painter.fillRect(0, 0, width, height, gradient)
    painter.end()
    return QIcon(pix)


def _label(title, style=None):
    w = QLabel(title)
    if style:
        w.setStyleSheet(re.sub(r'color\s*:\s*#[0-9A-Fa-f]{6};?', '', style))
    w.setWordWrap(True)
    return w



def shown_color(symbol):
    """The colour a reader sees for a symbol, as #RRGGBB, or None.

    symbol.color() is the first colour of the first layer: for a shapeburst or gradient water fill
    that is the pale edge, close to buildings, while the water itself is the other colour of the
    gradient. Of a two-colour layer the more vivid colour counts."""
    if symbol is None or not hasattr(symbol, 'symbolLayers'):
        return symbol.color().name() if symbol is not None and hasattr(symbol, 'color') else None
    from .envirostyle.matching import to_oklch
    for layer in symbol.symbolLayers():
        if not layer.enabled() or layer.layerType() in ('RasterFill', 'PointPatternFill', 'LinePatternFill'):
            continue
        colours = [layer.color()]
        if hasattr(layer, 'color2'):
            colours.append(layer.color2())
        colours = [c for c in colours if c.isValid() and c.alpha() >= 40]
        if colours:
            return max(colours, key=lambda c: to_oklch(c.name())[1]).name()
    return symbol.color().name()

class EnviroStyleStudio(NavigationMixin, LegendSectionMixin, TourMixin, LayerDoctorMixin, SymbolStudioMixin, PaletteTabMixin, QDialog):
    """Central, modeless design studio with an expansive map preview."""

    def __init__(self, iface, parent=None):
        super().__init__(parent or iface.mainWindow())
        self.setWindowTitle(tr('EnviroStyle Studio'))
        self.iface = iface
        from pathlib import Path
        from qgis.PyQt.QtGui import QIcon
        self.setWindowIcon(QIcon(str(Path(__file__).with_name('icon.png'))))
        self.setObjectName('EnviroStyleStudioDialog_v121')
        self.setModal(False)  # QGIS map remains interactive behind the window.
        self.setSizeGripEnabled(True)
        self.setMinimumSize(650, 485)
        self.resize(1220, 790)
        self._positioned_once = False
        self._clone = None
        self._clone_id = None
        self._retired = []  # never free a layer while a render job may own it
        self._source_for_extent = None
        self._render_errors = []
        self._preview_note = ''
        self._ready_to_apply = False
        self._doctor_findings = []
        self._candidate_index = 0
        self._last_applied = None  # (layer id, named backup)
        self._loading_layers = False
        self._makeover_dialog = None
        self._makeover_transaction = None
        self._smart_dialog = None
        self._settings = QSettings('EnviroStyle', 'Studio')
        follow_pref = str(self._settings.value('follow_active_layer', 'true')).lower()
        self._follow_active_layer = follow_pref not in ('0', 'false', 'no')
        self._favorites = self._load_favorites()
        self._theme_signature = None
        self._current_role = None

        # A floating, centered window: never add this to QGIS dock areas.
        # The two columns scale independently; the left one scrolls on laptops.
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 17, 20, 16)
        layout.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(12)
        logo = QLabel()
        logo.setFixedSize(46, 46)
        icon = QPixmap(str(Path(__file__).with_name('icon.png')))
        if not icon.isNull():
            logo.setPixmap(icon.scaled(44, 44, Qt.AspectRatioMode.KeepAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation))
        header.addWidget(logo)
        header_words = QVBoxLayout()
        header_words.setSpacing(3)
        heading = _label(tr('EnviroStyle Studio'))
        heading.setObjectName('BigHeading')
        header_words.addWidget(heading)
        description = _label(tr('Progetta uno stile. Confrontalo sulla mappa. Applicalo solo quando vuoi.'))
        description.setObjectName('Muted')
        header_words.addWidget(description)
        header.addLayout(header_words, 1)
        self.makeover_btn = QPushButton(tr('Map Makeover'))
        self.makeover_btn.setObjectName('PrimaryButton')
        self.makeover_btn.setMinimumHeight(38)
        self.makeover_btn.setToolTip(tr('Riprogetta l’intero progetto con un confronto Prima / Dopo'))
        self.undo_makeover_btn = QPushButton(tr('Annulla makeover'))
        self.undo_makeover_btn.setEnabled(False)
        # One choice for every tool: the whole map or one layer, from the drop-down below (no separate switch)
        self.scope_buttons = {}
        self.header_layout = header
        layout.addLayout(header)

        self.workspace = QSplitter(Qt.Orientation.Horizontal, self)
        self.workspace.setObjectName('StudioWorkspace')
        self.workspace.setChildrenCollapsible(False)
        self.workspace.setHandleWidth(8)

        # LEFT: simple controls, never forced into a 315px-high tab region.
        self.controls_scroll = QScrollArea(self.workspace)
        self.controls_scroll.setObjectName('StudioControlsScroll')
        self.controls_scroll.setWidgetResizable(True)
        self.controls_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.controls_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.controls_scroll.setMinimumWidth(470)
        # The horizontal bar is hidden: never let focus changes scroll the
        # column sideways and cut its left edge.
        hbar = self.controls_scroll.horizontalScrollBar()
        hbar.valueChanged.connect(lambda value: value and hbar.setValue(0))
        controls = QWidget()
        controls.setObjectName('StudioControlsSurface')
        controls_layout = QVBoxLayout(controls)
        controls_layout.setContentsMargins(12, 12, 12, 12)
        controls_layout.setSpacing(11)
        selector_title = _label(tr('Su cosa vuoi lavorare'))
        selector_title.setObjectName('SectionLabel')
        self.selector_title = selector_title
        controls_layout.addWidget(selector_title)
        select_row = QHBoxLayout()
        select_row.setSpacing(7)
        self.layer_choice = QComboBox()
        self.layer_choice.setMinimumHeight(36)
        select_row.addWidget(self.layer_choice, 1)
        self.refresh_layers_btn = QPushButton(tr('Ricarica'))
        self.refresh_layers_btn.setToolTip(tr('Aggiorna elenco layer'))
        select_row.addWidget(self.refresh_layers_btn)
        controls_layout.addLayout(select_row)
        self.role_note = _label('')
        self.role_note.setObjectName('Muted')
        controls_layout.addWidget(self.role_note)

        self.tabs = QTabWidget(controls)
        self.tabs.setDocumentMode(True)
        self.tabs.setMinimumHeight(300)
        self.tabs.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._palette_adjacent_clone = None
        self._build_palette_tab()
        self._build_auto_tab()
        self._build_symbol_tab()
        self._build_quality_tab()
        self._build_publish_tab()
        self._build_share_tab()
        self._build_doctor_tab()
        self._extend_doctor_tab()
        self._extend_verify_tab()
        self._build_match_tab()
        self._finish_home()
        controls_layout.addWidget(self.tabs, 1)
        self.controls_scroll.setWidget(controls)
        self.workspace.addWidget(self.controls_scroll)

        # RIGHT: one large actual QGIS canvas, no compressed map or nested tabs.
        preview_panel = QWidget(self.workspace)
        preview_panel.setObjectName('StudioPreviewSurface')
        preview_layout = QVBoxLayout(preview_panel)
        preview_layout.setContentsMargins(7, 5, 6, 4)
        preview_layout.setSpacing(10)
        preview_header = QHBoxLayout()
        preview_title = _label(tr('Anteprima del layer'))
        self.preview_title = preview_title
        preview_title.setObjectName('SectionLabel')
        preview_header.addWidget(preview_title)
        preview_header.addStretch(1)
        self.before_toggle = QCheckBox(tr('Mostra originale'))
        self.before_toggle.setToolTip(tr('Alterna lo stile originale e la proposta senza modificare il layer'))
        preview_header.addWidget(self.before_toggle)
        preview_layout.addLayout(preview_header)

        self.preview = QgsMapCanvas(preview_panel)
        self.preview.setMinimumSize(265, 235)
        self.preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.preview.setCanvasColor(self.iface.mapCanvas().canvasColor())
        self.preview_pan = QgsMapToolPan(self.preview)
        self.preview.setMapTool(self.preview_pan)
        # whole-map colours: the original (left) and the proposal (right), side by side and panned together
        self.before_canvas = QgsMapCanvas(preview_panel)
        self.before_canvas.setMinimumSize(200, 235)
        self.before_canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.before_pan = QgsMapToolPan(self.before_canvas)
        self.before_canvas.setMapTool(self.before_pan)
        self._compare_syncing = False
        self.before_box, self.after_box = QWidget(preview_panel), QWidget(preview_panel)
        self.compare_split = QSplitter(Qt.Orientation.Horizontal, preview_panel)
        self.compare_split.setChildrenCollapsible(False)
        for box, caption, canvas in ((self.before_box, tr('Prima'), self.before_canvas),
                                     (self.after_box, tr('Dopo'), self.preview)):
            column = QVBoxLayout(box)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(3)
            cap = _label(caption)
            cap.setObjectName('SectionLabel')
            cap.setVisible(box is self.before_box or False)
            if box is self.after_box:
                self.after_caption = cap
            column.addWidget(cap)
            column.addWidget(canvas, 1)
            self.compare_split.addWidget(box)
        self.before_box.hide()
        self.after_caption.hide()
        self.before_canvas.extentsChanged.connect(lambda: self._sync_compare(self.before_canvas, self.preview))
        self.preview.extentsChanged.connect(lambda: self._sync_compare(self.preview, self.before_canvas))
        preview_layout.addWidget(self.compare_split, 1)
        self._build_legend_view(preview_layout)

        preview_toolbar = QHBoxLayout()
        preview_toolbar.setSpacing(7)
        self.context_check = QCheckBox(tr('Mostra contesto'))
        self.context_check.setChecked(True)
        self.context_check.setToolTip(tr('Mostra i layer presenti sotto quello selezionato'))
        preview_toolbar.addWidget(self.context_check)
        preview_toolbar.addStretch(1)
        self.zoom_current = QPushButton(tr('Vista corrente'))
        self.zoom_detail = QPushButton(tr('Dettaglio'))
        self.zoom_all = QPushButton(tr('Tutto il layer'))
        for control in (self.zoom_current, self.zoom_detail, self.zoom_all):
            preview_toolbar.addWidget(control)
        preview_layout.addLayout(preview_toolbar)
        self.status = _label(tr('Caricamento anteprima...'))
        self.status.setObjectName('Muted')
        preview_layout.addWidget(self.status)
        self.workspace.addWidget(preview_panel)
        self.workspace.setStretchFactor(0, 0)
        self.workspace.setStretchFactor(1, 1)
        self.workspace.setSizes([520, 700])
        work_page = QWidget()
        work_layout = QVBoxLayout(work_page)
        work_layout.setContentsMargins(0, 0, 0, 0)
        work_layout.setSpacing(10)
        work_layout.addWidget(self.workspace, 1)

        footer = QHBoxLayout()
        from .navigation import coffee_link
        self.footer_coffee = coffee_link()
        footer.addWidget(self.footer_coffee)
        footer.addStretch(1)
        self.undo_btn = QPushButton(tr('Ripristina stile'))
        self.undo_btn.setEnabled(False)
        footer.addWidget(self.undo_btn)
        self.apply_btn = QPushButton(tr('Applica al layer'))
        self.apply_btn.setMinimumSize(190, 43)
        self.apply_btn.setObjectName('ApplyCTA')
        self.apply_btn.setEnabled(False)
        self.apply_btn.setToolTip(tr('Modifica solo la simbologia del layer selezionato'))
        footer.addWidget(self.apply_btn)
        work_layout.addLayout(footer)
        self._build_navigation(layout, work_page)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._render_preview)
        self.preview.mapCanvasRefreshed.connect(self._render_done)
        self.preview.renderErrorOccurred.connect(self._render_error)
        self.makeover_btn.clicked.connect(self._open_makeover)
        self.undo_makeover_btn.clicked.connect(self._undo_makeover)
        self.refresh_layers_btn.clicked.connect(self.refresh_layers)
        self.layer_choice.currentIndexChanged.connect(self._layer_changed)
        # Automatically track layer selection in the actual QGIS Layers panel.
        # This modifies only Studio selection and its cloned map preview.
        self.iface.currentLayerChanged.connect(self._active_qgis_layer_changed)
        self.tabs.currentChanged.connect(self._mode_changed)
        self.before_toggle.toggled.connect(self._request_preview)
        self.context_check.toggled.connect(self._request_preview)
        self.zoom_current.clicked.connect(self._zoom_main)
        self.zoom_detail.clicked.connect(self._zoom_feature)
        self.zoom_all.clicked.connect(self._zoom_full)
        self.apply_btn.clicked.connect(self._apply_clicked)
        self.undo_btn.clicked.connect(self._undo_clicked)
        # long palette/collection names must not widen the left column
        for combo in self.findChildren(QComboBox):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(10)
        self.iface.mainWindow().installEventFilter(self)
        self._apply_studio_theme()
        self.refresh_layers()

    # --- controls ---------------------------------------------------------

    def _tab_key(self):
        widget = self.tabs.currentWidget()
        for key in ('palette', 'auto', 'symbol', 'quality', 'publish', 'share', 'doctor', 'match'):
            if widget is not None and widget is getattr(self, f'_{key}_widget', None):
                return key
        return None

    def _build_auto_tab(self):
        widget = QWidget()
        box = QVBoxLayout(widget)
        box.setContentsMargins(11, 12, 11, 10)
        box.setSpacing(10)
        self.auto_style = QComboBox()
        self.auto_style.setAccessibleName(tr('Stili applicabili al layer'))
        self.auto_style.addItem(tr(STYLE_LABELS['auto']), 'auto')
        box.addWidget(_label(tr('Stile'), 'font-weight: 600;'))
        box.addWidget(self.auto_style)
        box.addWidget(_label(tr('SCELTE RAPIDE'), 'font-size: 10px; font-weight: 750; color:#4F7779;'))
        quick = QHBoxLayout()
        quick.setSpacing(6)
        self.quick_buttons = []
        for label, style_key, water_key in (
            ('Adriatico', 'muted_earth', 'adriatic'),
            ('Nebbia', 'quiet_context', 'mist'),
            ('Estuario', 'muted_earth', 'estuary'),
        ):
            btn=QPushButton(tr(label))
            btn.setObjectName('QuickStyle')
            btn.setToolTip(tr('Imposta palette e tema, aggiorna subito l’anteprima'))
            btn.setMinimumHeight(33)
            btn.clicked.connect(lambda _, t=style_key, w=water_key:self._set_quick_style(t,w))
            self.quick_buttons.append(btn)
            quick.addWidget(btn,1)
        box.addLayout(quick)
        self.water_box = QWidget()
        water_form = QFormLayout(self.water_box)
        water_form.setContentsMargins(0, 0, 0, 0)
        self.water_scheme = QComboBox()
        for key, text in list_water_palettes().items():
            self.water_scheme.addItem(_chip(get_water_palette(key)), tr(text), key)
        self.water_scheme.setCurrentIndex(self.water_scheme.findData('adriatic'))
        water_form.addRow(tr('Palette acqua'), self.water_scheme)
        box.addWidget(self.water_box)
        self.theme_box = QWidget()
        theme_form = QFormLayout(self.theme_box)
        theme_form.setContentsMargins(0, 0, 0, 0)
        self.theme_choice = QComboBox()
        for key, text in list_themes().items():
            self.theme_choice.addItem(tr(text), key)
        self.theme_choice.setCurrentIndex(max(0, self.theme_choice.findData('quiet_context')))
        theme_form.addRow(tr('Tema'), self.theme_choice)
        box.addWidget(self.theme_box)
        self.field_box = QWidget()
        field_form = QFormLayout(self.field_box)
        field_form.setContentsMargins(0, 0, 0, 0)
        self.field_choice = QComboBox()
        field_form.addRow(tr('Campo classi'), self.field_choice)
        box.addWidget(self.field_box)

        self.advanced_btn = QPushButton(tr('Opzioni avanzate  +'))
        self.advanced_btn.setCheckable(True)
        box.addWidget(self.advanced_btn)
        self.advanced_widget = QWidget()
        adv = QFormLayout(self.advanced_widget)
        adv.setContentsMargins(0, 0, 0, 0)
        self.water_method = QComboBox()
        for key, name in WATER_METHODS.items():
            self.water_method.addItem(tr(name), key)
        self.texture_strength = QSpinBox()
        self.texture_strength.setRange(0, 100)
        self.texture_strength.setValue(30)
        self.texture_strength.setSuffix(' %')
        self.width_m = QDoubleSpinBox()
        self.width_m.setRange(.5, 5000)
        self.width_m.setDecimals(1)
        self.width_m.setValue(25)
        self.width_m.setSuffix(' m')
        adv.addRow(tr('Gradiente'), self.water_method)
        adv.addRow(tr('Texture carta'), self.texture_strength)
        adv.addRow(tr('Semilarghezza'), self.width_m)
        box.addWidget(self.advanced_widget)
        self.advanced_widget.hide()
        box.addStretch(1)
        self._auto_widget = widget
        self.tabs.addTab(widget, tr('2 · Stile layer'))
        self.auto_style.currentIndexChanged.connect(self._auto_changed)
        for widget_with_signal, sig in (
            (self.water_scheme, self.water_scheme.currentIndexChanged),
            (self.theme_choice, self.theme_choice.currentIndexChanged),
            (self.field_choice, self.field_choice.currentIndexChanged),
            (self.water_method, self.water_method.currentIndexChanged),
            (self.texture_strength, self.texture_strength.valueChanged),
            (self.width_m, self.width_m.valueChanged),
        ):
            sig.connect(self._request_preview)
        self.advanced_btn.toggled.connect(self._toggle_advanced)

    def _set_quick_style(self, theme, water_scheme):
        """One click changes only preview choices, never the active layer."""
        i=self.theme_choice.findData(theme)
        if i >= 0:self.theme_choice.setCurrentIndex(i)
        i=self.water_scheme.findData(water_scheme)
        if i >= 0:self.water_scheme.setCurrentIndex(i)
        self._request_preview()

    def _apply_studio_theme(self):
        """Use the palette of QGIS, not a local hard-coded light theme."""
        tokens = qt_tokens(self.iface.mainWindow())
        signature = tuple(sorted(tokens.items()))
        if signature == self._theme_signature:
            return
        self._theme_signature = signature
        from .navigation import _home_style   # keep the home and section styles on theme changes
        self.setStyleSheet(qss(tokens,studio=True) + _home_style(self))
        if hasattr(self, 'more_tool_buttons'):
            from .tool_tiles import more_tool_icon
            for button in self.more_tool_buttons:
                button.setIcon(more_tool_icon(button.es_icon_name, ink=tokens['text']))

    def eventFilter(self, watched, event):
        if watched is self.iface.mainWindow() and event.type() in (
                QEvent.Type.PaletteChange,QEvent.Type.ApplicationPaletteChange,
                QEvent.Type.StyleChange):
            QTimer.singleShot(0,self._apply_studio_theme)
        return super().eventFilter(watched,event)

    def _configure_auto_controls(self, role, geometry):
        """Only context-relevant style and matching choices; safe by default."""
        modes = allowed_auto_styles(role, geometry)
        previous = self.auto_style.currentData()
        self.auto_style.blockSignals(True)
        self.auto_style.clear()
        for mode in modes:
            self.auto_style.addItem(tr(STYLE_LABELS[mode]), mode)
        at = self.auto_style.findData(previous)
        self.auto_style.setCurrentIndex(at if at >= 0 else 0)
        self.auto_style.blockSignals(False)
        self._current_role = role

        # Quick styles are role-specific; hidden entirely for unknown/thematic.
        options = {
            'water': [('Adriatico','muted_earth','adriatic'),
                      ('Nebbia','quiet_context','mist'),
                      ('Estuario','muted_earth','estuary')],
            'built': [('Neutro','quiet_context','atlas'),
                      ('Terra','muted_earth','estuary'),
                      ('Urbano','warm_density','adriatic')],
            'green': [('Naturale','muted_earth','estuary'),
                      ('Salvia','quiet_context','mist'),
                      ('Atlante','warm_density','atlas')],
            'roads': [('Minimale','quiet_context','atlas'),
                      ('Terra','muted_earth','estuary'),
                      ('Atlante','warm_density','adriatic')],
        }.get(role, [])
        for i, button in enumerate(self.quick_buttons):
            if i < len(options):
                label, theme, water = options[i]
                button.setText(tr(label))
                button.show()
                try: button.clicked.disconnect()
                except (TypeError,RuntimeError): pass
                button.clicked.connect(lambda _,t=theme,w=water:self._set_quick_style(t,w))
            else:
                button.hide()

        role_map = {'water':'water','built':'built','green':'green'}
        match_index = self.tabs.indexOf(self._match_widget)
        if self._tab_key() == 'match' and role not in role_map:
            self.tabs.setCurrentWidget(self._auto_widget)
        if match_index >= 0:
            self.tabs.setTabEnabled(match_index, role in role_map)
        self.match_role.blockSignals(True)
        previous = self.match_role.currentData()
        self.match_role.clear()
        matching = [(name,key) for name,key in (
            ('Acque','water'),('Vegetazione','green'),('Edifici','built'))
            if role_map.get(role, key)==key] if role in role_map else [
            ('Acque','water'),('Vegetazione','green'),('Edifici','built')]
        for name,key in matching:
            self.match_role.addItem(name,key)
        found = self.match_role.findData(previous)
        self.match_role.setCurrentIndex(found if found>=0 else 0)
        self.match_role.blockSignals(False)
        self._auto_changed()

    def _toggle_advanced(self, visible):
        self.advanced_widget.setVisible(visible)
        self.advanced_btn.setText(tr('Opzioni avanzate  -') if visible else 'Opzioni avanzate  +')

    def _auto_changed(self, *_):
        mode = self.auto_style.currentData()
        role = self._current_role
        if mode == 'auto' and self.selected_layer():
            layer = self.selected_layer()
            mode = suggest_style(layer.name(),[f.name() for f in layer.fields()])['mode']
        water = role == 'water' and mode in ('water_gradient','water_flat','auto')
        self.water_box.setVisible(bool(water))
        self.theme_box.setVisible(not water and mode != 'categorized')
        self.field_box.setVisible(mode == 'categorized')
        # Width/gradient/texture are NEVER presented for buildings or parks.
        self.advanced_btn.setVisible(bool(water))
        self.advanced_widget.setVisible(bool(water) and self.advanced_btn.isChecked())
        self._request_preview()

    def _build_match_tab(self):
        widget = QWidget()
        box = QVBoxLayout(widget)
        box.setContentsMargins(11, 12, 11, 10)
        box.setSpacing(10)
        input_row = QHBoxLayout()
        self.hex_input = QLineEdit('#4C9DB5')
        self.hex_input.setPlaceholderText(tr('#4C9DB5'))
        self.hex_input.setMaximumWidth(135)
        self.match_role = QComboBox()
        self.match_role.addItem(tr('Acque'), 'water')
        self.match_role.addItem(tr('Vegetazione'), 'green')
        self.match_role.addItem(tr('Edifici'), 'built')
        input_row.addWidget(self.hex_input)
        input_row.addWidget(self.match_role, 1)
        box.addWidget(_label(tr('Descrivi la mappa oppure blocca un HEX'), 'font-weight: 600;'))
        semantic_row = QHBoxLayout()
        self.semantic_input = QLineEdit()
        self.semantic_input.setPlaceholderText(tr('Es. fiume, parco, edifici, anomalia termica...'))
        semantic_row.addWidget(self.semantic_input, 1)
        self.semantic_generate = QPushButton(tr('Genera'))
        semantic_row.addWidget(self.semantic_generate)
        box.addLayout(semantic_row)
        self.llm_optional = QCheckBox(tr('AI locale opzionale (Ollama su questo computer)'))
        self.llm_optional.setToolTip(tr('Richiede Ollama con modello scaricato. Solo il testo che digiti viene inviato a 127.0.0.1. Nessuna chiamata cloud.'))
        box.addWidget(self.llm_optional)
        box.addLayout(input_row)
        self.semantic_explanation = _label(tr('Parole e HEX interpretati offline, senza usare un LLM.'),
            'font-size: 11px; color: #64737B;')
        box.addWidget(self.semantic_explanation)
        self._semantic_scientific = False
        self.semantic_ramp_note = _label('', 'font-size: 10px; color: #64737B;')
        self.semantic_ramp_note.hide()
        box.addWidget(self.semantic_ramp_note)
        self.card_title = _label('', 'font-weight: 700; font-size: 14px;')
        self.card_subtitle = _label('', 'font-size: 11px; color: #77868E;')
        box.addWidget(self.card_title)
        box.addWidget(self.card_subtitle)
        swatch_row = QHBoxLayout()
        self.swatches = {}
        # Keep the display roles aligned with the six-role palette contract.
        # In 1.0.8 the matching engine started returning 'roads' as well;
        # omitting its swatch made the Studio crash on startup (KeyError).
        for role, title in [('water','Acqua'),('green','Verde'),('built','Edifici'),
                            ('accent','Accento'),('background','Sfondo'),
                            ('roads','Strade')]:
            color_box = QWidget()
            vertical = QVBoxLayout(color_box)
            vertical.setContentsMargins(0, 0, 0, 0)
            vertical.setSpacing(2)
            chip = QLabel()
            chip.setFixedHeight(27)
            hex_label = _label(tr('------'), 'font-size: 9px; color: #6A7984;')
            vertical.addWidget(chip)
            vertical.addWidget(_label(tr(title), 'font-size: 10px;'))
            vertical.addWidget(hex_label)
            swatch_row.addWidget(color_box, 1)
            self.swatches[role] = (chip,hex_label)
        box.addLayout(swatch_row)
        self.match_warnings = _label('', 'font-size: 10px; color: #916D48;')
        box.addWidget(self.match_warnings)
        action_row = QHBoxLayout()
        self.pass_btn = QPushButton(tr('Passa  →'))
        self.like_btn = QPushButton(tr('♥  Salva'))
        self.copy_btn = QPushButton(tr('Copia HEX'))
        self.favorites_label = _label('', 'font-size: 11px; color: #69818F;')
        action_row.addWidget(self.pass_btn)
        action_row.addWidget(self.like_btn)
        action_row.addWidget(self.copy_btn)
        box.addLayout(action_row)
        box.addWidget(self.favorites_label)
        self.favorite_choice = QComboBox()
        self.favorite_choice.setToolTip(tr('Riapri una palette salvata sul dispositivo'))
        box.addWidget(self.favorite_choice)
        self._refresh_favorite_choice()
        box.addWidget(_label(tr('Il matching e un suggerimento estetico: non modifica classi o soglie scientifiche.'),
                             'font-size: 10px; color: #75848B;'))
        box.addStretch(1)
        self._match_widget = widget
        if lab_enabled():
            self.tabs.addTab(widget, tr('Lab · EnviroMatch'))
        else:
            widget.hide()
        self.hex_input.textChanged.connect(self._match_seed_changed)
        self.semantic_generate.clicked.connect(self._generate_semantic)
        self.semantic_input.returnPressed.connect(self._generate_semantic)
        self.match_role.currentIndexChanged.connect(self._match_seed_changed)
        self.pass_btn.clicked.connect(self._next_match)
        self.like_btn.clicked.connect(self._like_match)
        self.copy_btn.clicked.connect(self._copy_match)
        self.favorite_choice.currentIndexChanged.connect(self._favorite_selected)
        self._populate_match_card()

    def _generate_semantic(self, *_):
        text = self.semantic_input.text().strip()
        if self.llm_optional.isChecked():
            from .local_llm_qgis import OllamaPromptWorker
            self.semantic_generate.setEnabled(False)
            self.semantic_explanation.setText(tr('Analisi locale in corso...'))
            worker = OllamaPromptWorker(text, self)
            self._llm_worker = worker
            worker.proposed.connect(self._llm_suggestion)
            worker.problem.connect(self._llm_failure)
            worker.finished.connect(self._llm_cleanup)
            worker.start()
        else:
            self._apply_semantic_plan(text)

    def _llm_suggestion(self, suggestion):
        role = suggestion.get('role')
        prompt = self.semantic_input.text()
        if role and role != 'unknown':
            prompt = str(role).replace('_',' ') + ' ' + prompt
        self._apply_semantic_plan(prompt)
        self.semantic_explanation.setText(tr('AI locale: suggerimento da verificare. ') + self.semantic_explanation.text())

    def _llm_failure(self, error):
        self._apply_semantic_plan(self.semantic_input.text())
        self.semantic_explanation.setText(tr('AI locale non disponibile (usata regola offline): ') + str(error)[:130])

    def _llm_cleanup(self):
        self.semantic_generate.setEnabled(True)
        if getattr(self,'_llm_worker',None):
            self._llm_worker.deleteLater()
            self._llm_worker = None

    def _apply_semantic_plan(self, prompt):
        from .envirostyle.semantic import interpret_prompt
        try:
            plan = interpret_prompt(prompt)
            self._semantic_scientific = bool(plan['scientific'])
            if self._semantic_scientific:
                from .envirostyle.semantic import scientific_scale_suggestion
                ramp = scientific_scale_suggestion(plan['intent'])
                if ramp:
                    self.semantic_ramp_note.setText(tr('Rampa quantitativa illustrativa: ') +
                        '  ·  '.join(ramp['hex_stops']) +
                        '  |  Classi e unita non validate: applicazione bloccata.')
                    self.semantic_ramp_note.show()
                else:
                    self.semantic_ramp_note.hide()
            else:
                self.semantic_ramp_note.hide()
            self.hex_input.setText(plan['suggested_hex'])
            idx = self.match_role.findData(plan['target'])
            if idx >= 0:
                self.match_role.setCurrentIndex(idx)
            self.semantic_explanation.setText(
                tr('Contesto: {intent}. {explanation}').format(intent=plan['intent'], explanation=tr(plan['explanation'])))
            self._match_seed_changed()
        except Exception as exc:
            self._semantic_scientific = False
            self.semantic_ramp_note.hide()
            self.semantic_explanation.setText(tr('Non riconosciuto: ')+str(exc))

    def _match_seed_changed(self, *_):
        self._candidate_index = 0
        self._populate_match_card()
        self._request_preview()

    def _current_candidate(self):
        matches = match_palettes(self.hex_input.text(), self.match_role.currentData())
        return matches[self._candidate_index % len(matches)]

    def _populate_match_card(self):
        try:
            card = self._current_candidate()
        except ValueError:
            self.card_title.setText(tr('Inserisci un HEX valido'))
            self.card_subtitle.setText(tr('Esempio: #4C9DB5'))
            self.match_warnings.setText(tr('Il colore deve avere sei caratteri esadecimali.'))
            self.hex_input.setStyleSheet('border: 1px solid #D16666;')
            self.like_btn.setEnabled(False)
            self._clear_swatches()
            return
        self.hex_input.setStyleSheet('')
        self.like_btn.setEnabled(True)
        self.card_title.setText(f'{self._candidate_index%6+1}/6  ·  {card["name"]}')
        self.card_subtitle.setText(card['subtitle'])
        self.match_warnings.setText(tr('  ').join(card['warnings'][:2]))
        # Drive the preview from the controls that actually exist. Unknown
        # future palette roles must not crash the entire QGIS Studio; absent
        # colours are shown as empty chips instead of stale previous values.
        for role, (label, code) in self.swatches.items():
            color = card['colors'].get(role)
            if not color:
                label.setStyleSheet('background-color: #F0F0F0; border: 1px solid #E1E1E1;')
                label.setToolTip('')
                code.setText(tr('------'))
                continue
            label.setStyleSheet(f'background-color: {color}; border: 1px solid #B6C5CB; border-radius: 4px;')
            code.setText(color)
            label.setToolTip(f'{role}: {color}')
        self.favorites_label.setText(f'♥ {len(self._favorites)}')

    def _clear_swatches(self):
        for label, code in self.swatches.values():
            label.setStyleSheet('background-color: #F0F0F0; border: 1px solid #E1E1E1;')
            code.setText(tr('------'))

    def _next_match(self):
        self._candidate_index += 1
        self._populate_match_card()
        self._request_preview()

    def _load_favorites(self):
        try:
            stored = json.loads(self._settings.value('favorites', '[]'))
            return stored if isinstance(stored,list) else []
        except Exception:
            return []

    def _copy_match(self):
        try:
            card = self._current_candidate()
            QApplication.clipboard().setText('\n'.join(
                f'{key}: {value}' for key,value in card['colors'].items()))
            self.status.setText(tr('Palette copiata negli appunti.'))
        except ValueError:
            pass

    def _refresh_favorite_choice(self):
        self.favorite_choice.blockSignals(True)
        self.favorite_choice.clear()
        self.favorite_choice.addItem(tr('Preferiti salvati  ·  scegli per riaprire'), None)
        for favorite in reversed(self._favorites):
            role = {'water':'Acque','green':'Verde','built':'Edifici'}.get(
                favorite.get('role'),'Layer')
            label = f"{favorite.get('hex','HEX')}  ·  {role}  ·  {favorite.get('id','Palette')}"
            self.favorite_choice.addItem(label, favorite)
        self.favorite_choice.blockSignals(False)

    def _favorite_selected(self, *_):
        saved = self.favorite_choice.currentData()
        if not saved:
            return
        try:
            seed = clean_hex(saved['hex'])
            role = saved['role']
            cards = match_palettes(seed, role)
        except (ValueError, KeyError, TypeError):
            return
        self.hex_input.blockSignals(True)
        self.hex_input.setText(seed)
        self.hex_input.blockSignals(False)
        self.match_role.blockSignals(True)
        idx = self.match_role.findData(role)
        if idx >= 0:
            self.match_role.setCurrentIndex(idx)
        self.match_role.blockSignals(False)
        self._candidate_index = next((i for i, card in enumerate(cards)
                                      if card['id'] == saved.get('id')), 0)
        self._populate_match_card()
        self._request_preview()

    def _like_match(self):
        try:
            card = self._current_candidate()
        except ValueError:
            return
        # Preferences are local, bounded and do not leave QGIS.
        item = {'id':card['id'], 'hex':card['locked_hex'],
                'role':card['locked_role'], 'colors':card['colors']}
        if item not in self._favorites:
            self._favorites.append(item)
            self._favorites = self._favorites[-100:]
            self._settings.setValue('favorites', json.dumps(self._favorites))
            self._refresh_favorite_choice()
        self._next_match()

    def _build_doctor_tab(self):
        widget = QWidget()
        box = QVBoxLayout(widget)
        box.setContentsMargins(11, 12, 11, 10)
        box.setSpacing(10)
        box.addWidget(_label(tr('Controlla la mappa senza modificarla.'),
                             'font-size: 11px; color: #71818C;'))
        self.doctor_run = QPushButton(tr('La mappa è pronta? Controllo completo'))
        self.doctor_run.setObjectName('PrimaryButton')
        self.doctor_verdict = _label('', 'font-weight: 600;')
        box.addWidget(self.doctor_run)
        box.addWidget(self.doctor_verdict)
        self.doctor_list = QListWidget()
        self.doctor_list.setMinimumHeight(125)
        box.addWidget(self.doctor_list)
        self.doctor_detail = _label(tr('Contrasto, categorie e coerenza cromatica: controlli euristici.'),
                                    'font-size: 11px; color: #7B8A91;')
        box.addWidget(self.doctor_detail)
        self.doctor_fix = QPushButton(tr('Prova correzione in anteprima'))
        self.doctor_fix.setEnabled(False)
        box.addWidget(self.doctor_fix)
        box.addStretch(1)
        self._doctor_widget = widget
        self.tabs.addTab(widget, tr('3 · Controllo'))
        self.doctor_run.clicked.connect(self._readiness_check)
        self.doctor_list.currentRowChanged.connect(self._doctor_selected)
        self.doctor_fix.clicked.connect(self._preview_doctor_fix)

    def _diagnose(self):
        from .smart_workflow_qgis import doctor_findings
        self._doctor_findings = doctor_findings(self.iface.mapCanvas())
        self.doctor_list.clear()
        for item in self._doctor_findings:
            mark = {'warning':'⚠', 'tip':'○', 'info':'✓'}[item['level']]
            self.doctor_list.addItem(f'{mark}  {item["title"]}')
        if self._doctor_findings:
            self.doctor_list.setCurrentRow(0)
        self.status.setText(tr('Map Doctor: {n} risultati, nessun layer modificato.').format(n=len(self._doctor_findings)))

    def _readiness_check(self):
        """Map Readiness Check: Map Doctor plus data quality, one verdict. Nothing is edited."""
        from .envirostyle.readiness import item_title, VERDICTS
        from .smart_workflow_qgis import readiness_report
        self._diagnose()
        report = readiness_report(self.iface.mapCanvas(), self._doctor_findings)
        self._readiness = report
        self._doctor_findings = report['items']
        self.doctor_list.clear()
        marks = {'blocking': '⛔', 'review': '⚠', 'ready': '✓'}
        for item in report['items']:
            self.doctor_list.addItem(f'{marks[item["status"]]}  {item_title(item, tr)}')
        self.doctor_verdict.setText(marks[report['status']] + '  ' + tr(VERDICTS[report['status']]))
        if report['items']:
            self.doctor_list.setCurrentRow(0)
        else:
            self._doctor_selected(-1)
        self.status.setText(tr('Controllo completo: nessun layer modificato.'))
        return report

    def _doctor_selected(self, row):
        finding = (self._doctor_findings[row] if 0 <= row < len(self._doctor_findings) else None)
        self.doctor_detail.setText(finding['explanation'] if finding else '')
        self.doctor_fix.setEnabled(bool(finding and (finding.get('fix') or finding.get('section'))))
        self.doctor_fix.setText(tr('Prova correzione in anteprima') if finding and finding.get('fix')
                                else tr('Vai a sistemare'))

    def _preview_doctor_fix(self):
        row = self.doctor_list.currentRow()
        if row < 0 or row >= len(self._doctor_findings):
            return
        item = self._doctor_findings[row]
        if not item.get('fix'):
            if item.get('section') and hasattr(self, '_go_section'):
                at = self.layer_choice.findData(item.get('layer_id'))
                if at >= 0:
                    self.layer_choice.setCurrentIndex(at)
                self._go_section(item['section'])
            return
        layer_idx = self.layer_choice.findData(item['layer_id'])
        if layer_idx >= 0:
            self.layer_choice.setCurrentIndex(layer_idx)
        idx = self.auto_style.findData(item['fix'])
        if idx >= 0:
            self.auto_style.setCurrentIndex(idx)
        if item['fix'] == 'water_gradient':
            i = self.water_scheme.findData('deep')
            if i >= 0:
                self.water_scheme.setCurrentIndex(i)
        self.tabs.setCurrentWidget(self._auto_widget)
        self._request_preview()

    # --- data collection + preview ---------------------------------------

    def refresh_layers(self):
        active = self.iface.activeLayer()
        previous = self.layer_choice.currentData()
        self._loading_layers = True
        self.layer_choice.blockSignals(True)
        self.layer_choice.clear()
        self.layer_choice.addItem(tr('Tutta la mappa'), MAP_SCOPE)      # first entry: the choice stays across tools
        layers = [x for x in QgsProject.instance().mapLayers().values()
                  if isinstance(x, QgsVectorLayer) and x.isValid()]
        for layer in sorted(layers, key=lambda x:x.name().casefold()):
            self.layer_choice.addItem(layer.name(), layer.id())
        chosen = (MAP_SCOPE if previous == MAP_SCOPE
                  else active.id() if isinstance(active, QgsVectorLayer) else previous)
        at = self.layer_choice.findData(chosen)
        if at >= 0:
            self.layer_choice.setCurrentIndex(at)
        self.layer_choice.blockSignals(False)
        self._loading_layers = False
        self._layer_changed()
        if hasattr(self, '_smart_timer') and self.current_section() == 'verify':
            self._smart_timer.start()   # the Home summary follows the project

    def selected_layer(self):
        lid = self.layer_choice.currentData()
        return QgsProject.instance().mapLayer(lid) if lid else None

    def _active_qgis_layer_changed(self, layer):
        """Follow QGIS layer selection only when enabled and layer is supported."""
        if not self._follow_active_layer or self._loading_layers or self._scope == 'map':
            return
        if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
            return
        index = self.layer_choice.findData(layer.id())
        if index < 0:
            # A newly created layer can appear while Studio is already open.
            self.refresh_layers()
            index = self.layer_choice.findData(layer.id())
        if index >= 0 and index != self.layer_choice.currentIndex():
            self.layer_choice.setCurrentIndex(index)

    def _set_follow_active_layer(self, enabled):
        self._follow_active_layer = bool(enabled)
        self._settings.setValue('follow_active_layer', 'true' if enabled else 'false')
        if enabled:
            self._active_qgis_layer_changed(self.iface.activeLayer())

    def _layer_changed(self, *_):
        if self._loading_layers:
            return
        wanted = 'map' if self.layer_choice.currentData() == MAP_SCOPE else 'layer'
        if wanted != self._scope:
            self._set_scope(wanted)
        layer = self.selected_layer()
        self._source_for_extent = None
        self.field_choice.blockSignals(True)
        self.field_choice.clear()
        self.field_choice.addItem(tr('(seleziona)'), None)
        if layer:
            for field in layer.fields():
                self.field_choice.addItem(field.name(), field.name())
            guess = suggest_style(layer.name(), [f.name() for f in layer.fields()])
            self.role_note.setText(tr('Riconoscimento: ') + guess['reason'])
            if guess['field']:
                i = self.field_choice.findData(guess['field'])
                if i >= 0:
                    self.field_choice.setCurrentIndex(i)
            geom_type = QgsWkbTypes.geometryType(layer.wkbType())
            geometry = ('line' if geom_type == Qgis.GeometryType.Line else
                        'point' if geom_type == Qgis.GeometryType.Point else 'polygon')
            role = semantic_role(layer.name())
            if role is None and guess['role']:
                role = semantic_role(str(guess['role']).replace('_',' '))
            self._configure_auto_controls(role, geometry)
            self._sync_palette_role(layer)
            self.pal_adjacency.blockSignals(True)
            from .adjacency_qgis import layer_nature
            self.pal_adjacency.setChecked(isinstance(layer.renderer(), QgsCategorizedSymbolRenderer)
                                          and geometry == 'polygon'
                                          and layer_nature(layer)['nature'] == 'qualitative')
            self.pal_adjacency.blockSignals(False)
            self._update_role_visibility()
            wanted = guess['mode'] if guess['mode'] in allowed_auto_styles(role, geometry) else 'auto'
            if role == 'water' and geometry == 'point':
                wanted = 'water_flat'
            self.auto_style.blockSignals(True)
            idx = self.auto_style.findData(wanted)
            self.auto_style.setCurrentIndex(max(0,idx))
            self.auto_style.blockSignals(False)
            aliases={'water':tr('Acque'),'built':tr('Edifici'),'green':tr('Vegetazione'),
                     'roads':tr('Viabilità'),'site':tr('Area studio')}
            from .envirostyle.core import detect_role
            context = (tr('Ferrovie') if detect_role(layer.name(), partial=True) == 'rail_infrastructure'
                       else aliases.get(role, tr('Contesto da specificare')))
            self.role_note.setText(context +
                    tr(' · opzioni pertinenti al layer'))
        else:
            self._current_role = None
            self.role_note.setText(tr('Seleziona un layer per vedere le opzioni pertinenti.'))
        self.field_choice.blockSignals(False)
        self._auto_changed()
        self._sync_symbol_tab()
        self._quality_layer_changed()
        self._schedule_hints()

    def _mode_changed(self, *_):
        # Contextual primary action: never ask users to hunt for another button.
        is_symbol = self._tab_key() == 'symbol'
        self.apply_btn.setText(tr('Applica simbolo') if is_symbol else
                               tr('Applica alla mappa') if self._scope == 'map' else
                               tr('Applica al layer'))
        if is_symbol:
            self.apply_btn.setToolTip(tr('Applica il simbolo selezionato dopo backup dello stile originale.'))
            self._symbol_sync_palette_on_entry()
        self._legend_enter(self._tab_key() == 'publish')
        if self._tab_key() == 'quality':
            self._quality_sync_footer()
        elif getattr(self, '_quality_widget', None) is not None:
            self._quality_leave()
        # Map Doctor diagnoses only; all fixes flow through Auto Style.
        if self._tab_key() == 'doctor':
            self.before_toggle.setChecked(True)
        elif self.before_toggle.isChecked():
            self.before_toggle.setChecked(False)
        self._request_preview()

    def _options(self):
        tab = self._tab_key()
        if tab in ('doctor', 'symbol', 'quality', 'publish', 'share'):
            return None
        if tab == 'palette':
            return self._palette_options()
        params = dict(theme=self.theme_choice.currentData() or 'quiet_context',
                      water_method=self.water_method.currentData() or 'shapeburst',
                      water_scheme=self.water_scheme.currentData() or 'adriatic',
                      texture_opacity=self.texture_strength.value()/100,
                      line_half_width_m=self.width_m.value(),
                      backup=False)
        if tab == 'auto':
            params['mode'] = self.auto_style.currentData()
            params['category_field'] = self.field_choice.currentData()
        else:
            card = self._current_candidate()
            role = self.match_role.currentData()
            params['mode'] = {'water':'water_gradient',
                              'green':'greenspace', 'built':'buildings'}[role]
            params['match_colors'] = card['colors']
        return params

    def _request_preview(self, *_):
        self._ready_to_apply = False
        self.apply_btn.setEnabled(False)
        self.status.setText(tr('Aggiornamento anteprima…'))
        self._timer.start(230)

    def _preview_bounds(self, layer):
        target = self.iface.mapCanvas().mapSettings().destinationCrs()
        if not target.isValid():
            target = layer.crs()
        bounds = QgsCoordinateTransform(layer.crs(),target,QgsProject.instance()).transformBoundingBox(layer.extent())
        bounds.scale(1.12)
        return bounds

    def _sync_compare(self, source, target):
        if self._compare_syncing or not self.before_box.isVisible():
            return
        self._compare_syncing = True
        try:
            target.setExtent(source.extent())
            target.refresh()
        finally:
            self._compare_syncing = False

    def _set_compare(self, on):
        """Original and proposal side by side (colours on the whole map)."""
        self.before_box.setVisible(on)
        self.after_caption.setVisible(on)
        self.before_toggle.setVisible(not on)
        if on:
            self.before_toggle.setChecked(False)

    def _render_preview(self):
        self._set_compare(self._scope == 'map' and self._tab_key() == 'palette')
        if self._tab_key() == 'publish':
            return self._render_legend_preview()
        if self._tab_key() in ('palette', 'symbol') and self._scope == 'map':
            try:
                if self._tab_key() == 'symbol':
                    return self._render_symbol_map_preview()
                return self._render_map_preview()
            except Exception as exc:
                self._ready_to_apply = False
                self.apply_btn.setEnabled(False)
                self.status.setText(tr('Impossibile creare le anteprime: ') + str(exc))
                return
        layer = self.selected_layer()
        if not isinstance(layer,QgsVectorLayer) or not layer.isValid():
            self.status.setText(tr('Questo strumento lavora su un layer: sceglilo dalla tendina.')
                                if self._scope == 'map' else tr('Seleziona un layer vettoriale valido.'))
            return
        try:
            self.preview.stopRendering()
            if self._clone is None or self._clone_id != layer.id():
                clone = layer.clone()
                if not isinstance(clone,QgsVectorLayer) or not clone.isValid():
                    raise RuntimeError('Impossibile clonare il layer per l’anteprima.')
                if self._clone is not None:
                    self._retired.append(self._clone)
                self._clone = clone
                self._clone_id = layer.id()
                self._source_for_extent = None
                self._clone.setName(layer.name() + ' [preview]')
            opts = self._options()
            if (opts is not None or self._tab_key() == 'symbol') and not self.before_toggle.isChecked():
                if self._tab_key() == 'match' and not isinstance(layer.renderer(), QgsSingleSymbolRenderer):
                    raise ValueError('EnviroMatch non sostituisce classificazioni tematiche: prova Map Makeover con opzione dedicata.')
                if self._tab_key() == 'palette':
                    result = self._palette_preview(layer, opts)
                elif self._tab_key() == 'symbol':
                    result = self._symbol_preview(self._clone)
                else:
                    result = apply_style(self._clone, **opts)
                self._ready_to_apply = True
                warning = '; '.join(result.get('warnings', [])[:2])
                if result.get('notes'):
                    warning = (warning + ' ' if warning else '') + tr('Finitura: {n}.').format(n=', '.join(result['notes']))
            else:
                self._clone.setRenderer(layer.renderer().clone())
                warning = 'La diagnosi non applica modifiche.' if opts is None else 'Stile originale.'
                self._ready_to_apply = False
            if self._tab_key() in ('match', 'palette') and opts is not None:
                self.preview.setCanvasColor(QColor(opts['match_colors']['background']))
            else:
                self.preview.setCanvasColor(self.iface.mapCanvas().canvasColor())
            main_canvas = self.iface.mapCanvas()
            main_layers = [x for x in main_canvas.layers() if x.isValid()]
            pos = next((i for i,x in enumerate(main_layers) if x.id()==layer.id()),None)
            underneath = (main_layers[pos+1:] if pos is not None else
                          [x for x in main_layers if x.id()!=layer.id()])
            context = [x for x in underneath if x.id()!=layer.id()][:8]
            if not self.context_check.isChecked():
                context = []
            self.preview.setDestinationCrs(main_canvas.mapSettings().destinationCrs())
            self.preview.setLayers([self._preview_main_layer()] + context)
            if self._source_for_extent != layer.id():
                bounds = self._preview_bounds(layer)
                visible_extent = main_canvas.extent()
                self.preview.setExtent(visible_extent if visible_extent.intersects(bounds) else bounds)
                self._source_for_extent = layer.id()
            if self._tab_key() == 'quality':
                self._quality_keep_focus()   # stay on the selected fix after a rebuild
            self._render_errors.clear()
            self._preview_note = warning
            self.preview.refresh()
            if self._tab_key() == 'quality':
                self._quality_sync_footer()
            else:
                self.apply_btn.setEnabled(self._ready_to_apply and self._tab_key() != 'doctor')
            if self._tab_key() not in ('doctor', 'quality'):
                self.status.setText(tr('Anteprima in aggiornamento.') + (' ' + warning if warning else ''))
        except Exception as exc:
            self._ready_to_apply = False
            self.apply_btn.setEnabled(False)
            self._preview_note = ''
            self._render_errors.append(str(exc))   # keeps _render_done from overwriting this
            self.status.setText(tr('Non applicato: ')+str(exc))
            if isinstance(layer, QgsVectorLayer) and layer.isValid():
                # show the untouched layer, never a stale preview of another one
                self.preview.setLayers([layer])
                self.preview.setExtent(self._preview_bounds(layer))
                self._source_for_extent = layer.id()
                self.preview.refresh()

    def _render_done(self):
        if self._tab_key() in ('doctor', 'quality', 'publish'):
            return   # keep the check results (or the sheet status) visible
        if not self._render_errors and getattr(self, '_scope', 'layer') == 'map':
            self.status.setText(tr('Anteprima aggiornata. Progetto non modificato.') + ' ' + self._preview_note)
        elif not self._render_errors and self.selected_layer():
            note = (' ' + self._preview_note) if self._preview_note else ''
            self.status.setText(tr('Anteprima aggiornata. Layer originale non modificato.') + note)

    def _render_error(self, message, layer):
        self._render_errors.append(str(message))
        self.apply_btn.setEnabled(False)
        self._ready_to_apply = False
        self.status.setText(tr('Errore di rendering: ')+str(message))

    def _zoom_main(self):
        self.preview.setExtent(self.iface.mapCanvas().extent())
        self.preview.refresh()

    def _zoom_full(self):
        if self.selected_layer():
            try:
                self.preview.setExtent(self._preview_bounds(self.selected_layer()))
                self.preview.refresh()
            except Exception as exc:
                self.status.setText(str(exc))

    def _zoom_feature(self):
        layer = self.selected_layer()
        if not layer:
            return
        try:
            feature = next(layer.getFeatures(QgsFeatureRequest().setLimit(1)),None)
            if feature is None or not feature.hasGeometry():
                raise ValueError('Nessuna geometria da mostrare.')
            main_crs = self.iface.mapCanvas().mapSettings().destinationCrs()
            center = QgsCoordinateTransform(layer.crs(), main_crs, QgsProject.instance()).transform(
                feature.geometry().boundingBox().center())
            bounds = self._preview_bounds(layer)
            # Never zoom to an arbitrarily enormous national extent.
            span = max(bounds.width(),bounds.height()) / 75
            span = max(span,1e-8)
            ratio = max(1.0, self.preview.width()/max(1,self.preview.height()))
            self.preview.setExtent(QgsRectangle(
                center.x()-span*ratio/2,center.y()-span/2,
                center.x()+span*ratio/2,center.y()+span/2))
            self.preview.refresh()
        except Exception as exc:
            self.status.setText(tr('Dettaglio non disponibile: ')+str(exc))

    # --- only source-modifying actions -----------------------------------

    def _apply_clicked(self):
        if self._tab_key() == 'quality':
            return self._quality_repair()
        if not self._ready_to_apply or self._tab_key() == 'doctor':
            return
        if self._tab_key() == 'palette':
            return self._apply_palette()
        if self._tab_key() == 'symbol':
            if self._scope == 'map':
                return self._apply_map()
            return self._symbol_apply()
        layer = self.selected_layer()
        if not layer or not layer.isValid():
            return
        try:
            if self._tab_key() == 'match' and getattr(self, '_semantic_scientific', False):
                raise ValueError(tr('Richiesta quantitativa: la rampa visualizzata e solo illustrativa. Classi, unita, NoData e significato scientifico vanno verificati prima di applicare uno stile.'))
            opts = self._options()
            if opts is None:
                return
            opts['backup'] = True
            renderer = layer.renderer()
            if self._tab_key() in ('match', 'palette') and renderer is not None and not isinstance(renderer, QgsSingleSymbolRenderer):
                raise ValueError(tr('La classificazione esistente e protetta. Usa Map Makeover con la specifica opzione per tematizzati.'))
            if renderer is not None and not isinstance(renderer, QgsSingleSymbolRenderer):
                confirm = QMessageBox.question(
                    self, tr('Sostituire la simbologia?'),
                    tr('Questo layer usa una classificazione o uno stile composto.\nIl nuovo stile la sostituira (senza cambiare i dati).\nLo stile attuale verra salvato. Continuare?'),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)
                if confirm != QMessageBox.StandardButton.Yes:
                    return
            result = apply_style(layer, **opts)
            self._last_applied = (layer.id(),result.get('backup'))
            self.undo_btn.setEnabled(bool(result.get('backup')))
            self.iface.mapCanvas().refresh()
            self._source_for_extent = None
            self._request_preview()
            message = tr('Stile applicato a ') + layer.name()
            self.iface.messageBar().pushMessage('EnviroStyle Studio',message,
                level=Qgis.MessageLevel.Success,duration=5)
        except Exception as exc:
            QMessageBox.warning(self, tr('Stile non applicato'), str(exc))

    def _undo_clicked(self):
        if self._tab_key() == 'quality':
            return self._quality_undo()
        if getattr(self, '_last_map', False):
            return self._undo_map()
        if getattr(self, '_last_area', None):
            return self._undo_areas()
        if not self._last_applied:
            return
        lid, style_name = self._last_applied
        layer = QgsProject.instance().mapLayer(lid)
        if not layer or not style_name:
            self.undo_btn.setEnabled(False)
            return
        manager = layer.styleManager()
        current = manager.currentStyle()
        if style_name in manager.styles() and manager.setCurrentStyle(style_name):
            # QGIS keeps the style being left (with any edit made after EnviroStyle)
            # under its own name: nothing is thrown away.
            self.undo_btn.setEnabled(False)
            self._last_applied = None
            self.iface.mapCanvas().refresh()
            self._request_preview()
            message = tr('Ripristinato lo stile salvato prima di EnviroStyle.')
            if current and current != style_name:
                message += ' ' + tr('Lo stile che avevi resta nel layer come «{s}» (Proprietà › Stile).').format(s=current)
            self.status.setText(message)
        else:
            QMessageBox.warning(self,tr('Ripristino fallito'),tr('Lo stile di backup non e disponibile.'))

    # --- full-project Map Makeover ----------------------------------------

    def _open_makeover(self):
        from .makeover_ui import MapMakeoverDialog
        self._shared_transaction()
        if self._makeover_dialog is None:
            seed = ''
            if self._tab_key() == 'match':
                seed = self.hex_input.text().strip()
            self._makeover_dialog = MapMakeoverDialog(
                self.iface, self._makeover_transaction,
                on_applied=self._on_makeover_applied,
                parent=self.iface.mainWindow(), seed=seed,
                on_next=self._check_after_makeover,
            )
        self._makeover_dialog.show()
        self._makeover_dialog.raise_()
        self._makeover_dialog.activateWindow()

    def _shared_transaction(self):
        from .makeover_adapter import MapMakeoverTransaction
        if self._makeover_transaction is None:
            self._makeover_transaction = MapMakeoverTransaction(self.iface.mapCanvas())
        return self._makeover_transaction

    def _open_smart(self):
        """Auto Improve My Map: analysis and preview at once, Apply is the only change."""
        from .smart_ui import SmartImproveDialog
        from .smart_workflow_qgis import SmartWorkflow
        if self._smart_dialog is None:
            workflow = SmartWorkflow(self.iface.mapCanvas(), self._shared_transaction())
            self._smart_dialog = SmartImproveDialog(
                self.iface, workflow, parent=self.iface.mainWindow(),
                on_applied=self._on_makeover_applied, on_advanced=self._open_makeover,
                on_publication_kit=self._publication_kit, on_verify=self._check_after_makeover)
        self._smart_dialog.show()
        self._smart_dialog.raise_()
        self._smart_dialog.activateWindow()
        return self._smart_dialog

    def _check_after_makeover(self):
        """Makeover applied → Verifica with the full check; the Kit is one click away."""
        if hasattr(self, '_go_section'):
            self._go_section('verify')
        self._readiness_check()
        self.show()
        self.raise_()
        self.activateWindow()

    def _on_makeover_applied(self):
        self.undo_makeover_btn.setEnabled(bool(
            self._makeover_transaction and self._makeover_transaction.can_undo))
        self._request_preview()

    def _undo_makeover(self):
        if not self._makeover_transaction or not self._makeover_transaction.can_undo:
            return
        try:
            self._makeover_transaction.undo()
            self._on_makeover_applied()
            if self._makeover_dialog and self._makeover_dialog.isVisible():
                self._makeover_dialog.regenerate()
        except Exception as exc:
            QMessageBox.warning(self, tr('Ripristino fallito'), str(exc))

    def showEvent(self, event):
        """Center on QGIS once; allow repositioning/resizing on subsequent opens."""
        super().showEvent(event)
        self.iface.mainWindow().installEventFilter(self)
        if hasattr(self, '_inspiration_timer'):
            self._inspiration_timer.start()
            self._maybe_refresh_inspiration()
        if self._positioned_once:
            self._relayout_home(max(280, self.main_stack.width() - 38))
            return
        self._positioned_once = True
        self._maybe_start_tour()
        window = self.iface.mainWindow()
        screen = window.screen() or QApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
            self.resize(max(self.minimumWidth(), min(1220, int(available.width() * .92))),
                        max(self.minimumHeight(), min(790, int(available.height() * .90))))
            self.move(available.x() + max(0, (available.width()-self.width()) // 2),
                      available.y() + max(0, (available.height()-self.height()) // 2))
        self._adapt_workspace()
        if hasattr(self, 'home_grid'):
            self._relayout_home(max(280, self.main_stack.width() - 38))

    def _adapt_workspace(self):
        """Side-by-side on large screens, stacked on portable-sized viewports."""
        if not hasattr(self, 'workspace'):
            return
        if self.width() < 970:
            if self.workspace.orientation() != Qt.Orientation.Vertical:
                self.workspace.setOrientation(Qt.Orientation.Vertical)
            self.controls_scroll.setMinimumHeight(110)
            self.preview.setMinimumHeight(165)
            self.tabs.setMinimumHeight(280)
            self.workspace.setSizes([max(165,int(self.workspace.height()*.39)),
                                     max(220,int(self.workspace.height()*.61))])
        else:
            if self.workspace.orientation() != Qt.Orientation.Horizontal:
                self.workspace.setOrientation(Qt.Orientation.Horizontal)
            self.preview.setMinimumHeight(235)
            self.tabs.setMinimumHeight(300)
            self.workspace.setSizes([max(480,int(self.workspace.width()*.42)),
                                     max(360,int(self.workspace.width()*.58))])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'workspace'):
            previous = getattr(self,'_responsive_narrow',None)
            narrow = self.width() < 970
            if previous is None or previous != narrow:
                self._responsive_narrow = narrow
                self._adapt_workspace()
        if hasattr(self, 'home_grid'):
            self._relayout_home(max(280, self.main_stack.width() - 38))

    def closeEvent(self, event):
        self.iface.mainWindow().removeEventFilter(self)
        if self._makeover_dialog is not None:
            self._makeover_dialog.close()
            self._makeover_dialog = None
        if self._smart_dialog is not None:
            self._smart_dialog.close()
            self._smart_dialog = None
        if hasattr(self, '_smart_timer'):
            self._smart_timer.stop()
        self._timer.stop()
        if hasattr(self, '_inspiration_timer'):
            self._inspiration_timer.stop()
        if hasattr(self, 'thumbnailer'):
            self.thumbnailer.shutdown()
        self.preview.stopRendering()
        # Rubber bands belong to the preview scene: take them out before the
        # canvas is destroyed, or Python would delete them a second time.
        self._quality_clear_band(everything=True)
        self.preview.setLayers([])
        self._legend_layout = None
        self._clone = None
        self._bundle = None
        self._retired_bundles = []
        self._retired.clear()
        super().closeEvent(event)
