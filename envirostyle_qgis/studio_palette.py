"""EnviroStyle Studio home: one window, three ways to start, one preview.

Primary actions (always visible): Descrivi · Scegli una palette · Da foto,
a scope switch (Questo layer / Tutta la mappa), one preview and Apply.
Everything else (Style Manager, export, tokens, checks, editor, Lab) sits
in the secondary "Altro" menu: still one click away, never in the way.
"""
from __future__ import annotations

from pathlib import Path

from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtGui import QColor, QIcon, QImage
from qgis.PyQt.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFileDialog, QHBoxLayout,
                                 QInputDialog, QLabel, QLineEdit, QListView, QListWidget,
                                 QListWidgetItem, QMenu, QMessageBox, QPushButton, QStackedWidget,
                                 QSizePolicy, QToolButton, QVBoxLayout, QWidget)
from qgis.core import (Qgis, QgsCategorizedSymbolRenderer, QgsMarkerSymbol, QgsSingleSymbolRenderer,
                       QgsVectorLayer)

from .envirostyle.context_scope import semantic_role
from .envirostyle.matching import contrast_ratio
from .envirostyle.tokens import ROLE_LABELS
from .i18n import tr
from .navigation import fit_grid
from .lab import lab_enabled, set_lab_enabled
from .thumbnails import SIZE as THUMB, ProjectThumbnailer, sample_map

MAP_SCOPE = '__map__'     # the first entry of the work-on drop-down
ROLE_CHOICES = (('water', 'Acqua'), ('green', 'Verde'), ('built', 'Edificato'),
                ('accent', 'Accento'), ('roads', 'Strade'))
# user-facing sector filters -> vocabulary sectors
SECTOR_FILTERS = (
    ('all', 'Tutte', None),
    ('urban', 'Urbanistica', {'urban_planning', 'land_use', 'architecture', 'civic_services', 'demographics'}),
    ('env', 'Ambiente', {'environment', 'landscape', 'agriculture'}),
    ('water', 'Acqua', {'water_resources'}),
    ('mobility', 'Mobilità', {'infrastructure'}),
    ('heritage', 'Patrimonio', {'heritage', 'culture', 'tourism'}),
    ('editorial', 'Editoriale', {'cartographic_art'}),
    ('mine', 'Le mie', 'mine'),
)
SOURCES = (('describe', 'Descrivi'), ('palette', 'Scegli una palette'), ('photo', 'Da foto'))


def _candidate_from_entry(entry):
    return {'id': entry['id'], 'name': entry['name'], 'subtitle': tr(entry.get('use', '')),
            'map_roles': dict(entry['map_roles']), 'outlines': dict(entry.get('outlines') or {}),
            'swatches': [dict(s) for s in entry.get('swatches', [])],
            'water_scheme': entry.get('water_scheme', 'adriatic'), 'entry': entry,
            'warnings': [], 'user_authored': bool(entry.get('user_authored'))}


def _candidate_from_proposal(p):
    sw = p.get('swatches') or list(p['colors'].values())
    return {'id': p['id'], 'name': p['name'], 'subtitle': tr(p.get('subtitle', '')),
            'map_roles': dict(p['colors']), 'outlines': dict(p.get('outlines') or {}),
            'swatches': [{'hex': h, 'order': i + 1} for i, h in enumerate(sw[:5])],
            'water_scheme': p.get('water_scheme', 'adriatic'), 'entry': None,
            'warnings': list(p.get('warnings', [])), 'user_authored': False,
            'harmony': dict(p.get('harmony') or {})}


class PaletteTabMixin:
    # ================================================================ build
    def _build_palette_tab(self):
        self._source = 'palette'
        self._scope = 'layer'
        self._candidates = []
        self._describe_candidates = []
        self._inspiration_candidates = []
        self._photo_candidates = []
        self._photo_swatches = None
        self._sector = 'all'
        self._bundle = None
        self._retired_bundles = []
        self._last_map = False
        widget = QWidget()
        box = QVBoxLayout(widget)
        box.setContentsMargins(4, 8, 4, 6)
        box.setSpacing(9)

        # --- three primary ways to start
        row = QHBoxLayout()
        row.setSpacing(5)
        self.source_group = QButtonGroup(widget)
        self.source_buttons = {}
        for key, label in SOURCES:
            btn = QPushButton(tr(label))
            btn.setObjectName('SourceChoice')
            btn.setCheckable(True)
            btn.setMinimumHeight(36)
            btn.setAccessibleName(tr(label))
            self.source_group.addButton(btn)
            self.source_buttons[key] = btn
            row.addWidget(btn, 1)
            btn.clicked.connect(lambda _=False, k=key: self._set_source(k))
        self.source_buttons['palette'].setChecked(True)
        box.addLayout(row)

        self.source_stack = QStackedWidget()
        # describe
        d = QWidget(); dl = QHBoxLayout(d); dl.setContentsMargins(0, 0, 0, 0)
        self.describe_input = QLineEdit()
        self.describe_input.setPlaceholderText(tr('Es. fiumi naturali, centro storico, parchi…'))
        self.describe_input.setAccessibleName(tr('Descrivi la tua mappa'))
        self.describe_btn = QPushButton(tr('Genera'))
        self.describe_btn.setObjectName('PrimaryButton')
        dl.addWidget(self.describe_input, 1); dl.addWidget(self.describe_btn)
        # palette filters
        f = QWidget(); fl = QVBoxLayout(f); fl.setContentsMargins(0, 0, 0, 0); fl.setSpacing(4)
        from qgis.PyQt.QtWidgets import QGridLayout
        chips = QGridLayout(); chips.setContentsMargins(0, 0, 0, 0); chips.setSpacing(4)
        self.sector_group = QButtonGroup(f)
        self.sector_buttons = {}
        for i, (key, label, _) in enumerate(SECTOR_FILTERS):
            b = QPushButton(tr(label))
            b.setObjectName('Chip')
            b.setCheckable(True)
            b.setStyleSheet('QPushButton#Chip{padding:3px 8px;border-radius:11px;}')
            b.setAccessibleName(tr('Filtro') + ' ' + tr(label))
            self.sector_group.addButton(b)
            self.sector_buttons[key] = b
            b.clicked.connect(lambda _=False, k=key: self._set_sector(k))
        fit_grid(chips, list(self.sector_buttons.values()), 4)
        self.sector_buttons['all'].setChecked(True)
        fl.addLayout(chips)
        # photo
        ph = QWidget(); pl = QHBoxLayout(ph); pl.setContentsMargins(0, 0, 0, 0)
        self.photo_btn_main = QPushButton(tr('Scegli una foto…'))
        self.photo_btn_main.setObjectName('PrimaryButton')
        self.photo_note = QLabel(tr('I colori sono estratti sul computer: nessun caricamento online.'))
        self.photo_note.setWordWrap(True)
        self.photo_note.setObjectName('Muted')
        pl.addWidget(self.photo_btn_main); pl.addWidget(self.photo_note, 1)
        for page in (d, f, ph):
            self.source_stack.addWidget(page)
        self.source_stack.setCurrentIndex(1)
        box.addWidget(self.source_stack)

        # --- visual cards: the palette on a territory
        self.pal_list = QListWidget()
        self.pal_list.setViewMode(QListView.ViewMode.IconMode)
        self.pal_list.setResizeMode(QListView.ResizeMode.Adjust)
        self.pal_list.setMovement(QListView.Movement.Static)
        self.pal_list.setIconSize(THUMB)
        self.pal_list.setGridSize(QSize(THUMB.width() + 16, THUMB.height() + 50))
        self.pal_list.setWordWrap(True)
        self.pal_list.setSpacing(4)
        self.pal_list.setMinimumHeight(THUMB.height() + 70)   # grows with the window
        self.pal_list.setAccessibleName(tr('Palette disponibili'))
        box.addWidget(self.pal_list, 1)
        # role card: what each colour is for, and whether it reads on the background
        from qgis.PyQt.QtWidgets import QGridLayout
        self.role_card = QWidget()
        self.role_grid = QGridLayout(self.role_card)
        self.role_grid.setContentsMargins(0, 0, 0, 0)
        self.role_grid.setHorizontalSpacing(6)
        self.role_grid.setVerticalSpacing(1)
        self.role_cells = {}
        for col, role in enumerate(('background', 'water', 'green', 'built', 'accent', 'roads')):
            sw = QLabel(); sw.setFixedHeight(18); sw.setMinimumWidth(16)
            name = QLabel(tr(ROLE_LABELS[role])); name.setObjectName('RoleChip')
            badge = QLabel(); badge.setObjectName('RoleChip')
            for row, w in enumerate((sw, name, badge)):
                w.setAlignment(Qt.AlignmentFlag.AlignHCenter)
                w.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)   # shrink, never widen
                self.role_grid.addWidget(w, row, col)
            self.role_cells[role] = (sw, name, badge)
        box.addWidget(self.role_card)
        self.pal_info = QLabel()
        self.pal_info.setWordWrap(True)
        self.pal_info.setObjectName('Muted')
        box.addWidget(self.pal_info)
        # Direct, low-friction actions; reuse the existing whole-map renderer.
        carto_actions = QVBoxLayout()   # stacked: two long labels never fit side by side
        carto_actions.setSpacing(6)
        self.harmonize_map_btn = QPushButton(tr('Armonizza tutta la mappa'))
        self.harmonize_map_btn.setToolTip(tr('Passa alla proposta per tutta la mappa. Anteprima immediata, modifiche solo con Applica alla mappa.'))
        # everything about palettes themselves in one place
        self.palette_menu_btn = QToolButton()
        self.palette_menu_btn.setText(tr('Palette'))
        self.palette_menu_btn.setToolTip(tr('Crea, modifica o salva una palette, o importa i colori del tuo ente.'))
        self.palette_menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.palette_menu_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        palette_menu = QMenu(self.palette_menu_btn)
        palette_menu.addAction(tr('Nuova…'), lambda: self._open_editor(None))
        palette_menu.addAction(tr('Modifica / duplica…'), lambda: self._open_editor(self._current_palette(base=True)))
        palette_menu.addAction(tr('Salva come mia palette…'), self._save_candidate)
        palette_menu.addAction(tr('Sequenza di Fibonacci (copia HEX, rampe)…'), self._open_fibonacci)
        palette_menu.addSeparator()
        palette_menu.addAction(tr('Importa i colori del tuo ente'), self._import_tokens)
        self.palette_menu_btn.setMenu(palette_menu)
        self.fibonacci_btn = QPushButton('✦  ' + tr('Crea palette Fibonacci'))
        self.fibonacci_btn.setToolTip(tr('Nuova palette da un colore con la regola di Fibonacci (angolo aureo): '
                                         'ruoli della mappa e 5, 8 o 13 colori per le categorie, controllati per '
                                         'la visione dei colori.'))
        self.fibonacci_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.fibonacci_btn.clicked.connect(lambda: self._open_editor({'rule': {'type': 'fibonacci', 'count': 8}}))
        carto_actions.addWidget(self.harmonize_map_btn)
        carto_actions.addWidget(self.fibonacci_btn)
        carto_actions.addWidget(self.palette_menu_btn)
        box.addLayout(carto_actions)

        # contextual action: polygon layers only (never lines, points, rasters)
        self.area_box = QWidget()
        ab = QVBoxLayout(self.area_box); ab.setContentsMargins(0, 2, 0, 0); ab.setSpacing(3)
        arow = QHBoxLayout()
        self.area_btn = QPushButton(tr('Colora le aree confinanti'))
        self.area_btn.setCheckable(True)
        self.area_btn.setToolTip(tr('Ogni area riceve un colore della palette diverso dai vicini, scelto per distanza '
                                    'percettiva con verifica indicativa della visione dei colori. Per mappe qualitative '
                                    '(quartieri, lotti, comuni, zone). Crea un nuovo layer: i dati originali non cambiano.'))
        self.area_k = QComboBox()
        for k in (4, 5, 6, 7, 8):
            self.area_k.addItem(tr('{k} colori').format(k=k), k)
        self.area_k.setCurrentIndex(1)
        # button and colour count on separate lines: long translations fit
        ab.addWidget(self.area_btn)
        arow.addStretch(1); arow.addWidget(self.area_k)
        ab.addLayout(arow)
        self.area_note = QLabel()
        self.area_note.setWordWrap(True)
        self.area_note.setObjectName('Muted')
        ab.addWidget(self.area_note)
        box.addWidget(self.area_box)
        self.area_box.hide()
        self._area_layer = None
        self._area_cache = {}
        self._area_verdict = None
        self._last_area = None
        # --- two options only
        opts = QGridLayout()            # 2 × 2: four options never fit on one line
        opts.setHorizontalSpacing(12)
        opts.setVerticalSpacing(4)
        self.pal_hc = QCheckBox(tr('Alto contrasto'))
        self.pal_hc.setToolTip(tr('Contorni ad almeno 3:1 su sfondo e riempimento, strade più scure.'))
        self.pal_hc.setChecked(True)
        self.pal_adjacency = QCheckBox(tr('Vicini distinguibili'))
        self.pal_adjacency.setToolTip(tr('Le categorie che si toccano ricevono colori ben distinguibili, '
                                         'anche con deficit della visione dei colori. Valori ed etichette non cambiano.'))
        self.pal_outline = QCheckBox(tr('Bordi sottili edifici'))
        self.pal_outline.setToolTip(tr('Gli edifici ricevono un bordo di 0,1 mm, un tono più scuro del riempimento. '
                                       'Con l’alto contrasto attivo resta il bordo a 3:1.'))
        self.pal_outline.setChecked(True)
        self.pal_scale = QCheckBox(tr('Stile per scala'))
        self.pal_scale.setToolTip(tr('Strade e simboli più spessi da vicino e più sottili da lontano; bordi degli edifici '
                                     'da 1:20.000 in giù; impronte degli edifici visibili da 1:75.000 in giù.'))
        self.pal_scale.setChecked(True)
        self.pal_original = QCheckBox(tr('Colori originali della palette'))
        self.pal_original.setToolTip(tr('Di norma il verde resta verde e l’acqua resta blu, anche se la palette li colora '
                                        'diversamente. Spunta per usare i colori della palette così come sono.'))
        fit_grid(opts, [self.pal_hc, self.pal_adjacency, self.pal_outline, self.pal_scale, self.pal_original], 2)
        opts.setColumnStretch(2, 1)
        self.more_btn = QToolButton()
        from .icons import icon as ui_icon
        self.more_btn.setText(tr('Impostazioni'))
        self.more_btn.setIcon(ui_icon('settings', self))
        self.more_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.more_btn.setToolTip(tr('Lingua, Lab, file generati e menu completo'))
        self.more_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more_btn.setAccessibleName(tr('Altre azioni'))
        self.more_btn.setMenu(self._build_more_menu())
        box.addLayout(opts)   # "Tutte le funzioni" lives in the header (see _finish_home)
        # role correction: only shown when the layer name is ambiguous
        role_row = QHBoxLayout()
        self.pal_role_label = QLabel(tr('Il layer è'))
        self.pal_role = QComboBox()
        for key, label in ROLE_CHOICES:
            self.pal_role.addItem(tr(label), key)
        self.pal_role.setToolTip(tr('Riconosciuto dal nome del layer; correggilo se serve.'))
        role_row.addWidget(self.pal_role_label); role_row.addWidget(self.pal_role, 1)
        box.addLayout(role_row)

        self._palette_widget = widget
        self.tabs.addTab(widget, tr('Palette'))
        self.thumbnailer = ProjectThumbnailer(self.iface.mapCanvas(), self)
        self.thumbnailer.ready.connect(self._thumbnail_ready)
        self.pal_list.currentRowChanged.connect(self._palette_changed)
        self.harmonize_map_btn.clicked.connect(lambda: self._set_scope('map'))
        self.pal_role.currentIndexChanged.connect(self._request_preview_safe)
        self.pal_hc.toggled.connect(self._hc_toggled)
        self.pal_adjacency.toggled.connect(self._adjacency_toggled)
        self.pal_outline.toggled.connect(self._request_preview_safe)
        self.pal_original.toggled.connect(self._request_preview_safe)
        self.pal_scale.toggled.connect(self._request_preview_safe)
        self.describe_btn.clicked.connect(self._generate_described)
        self.describe_input.returnPressed.connect(self._generate_described)
        self.photo_btn_main.clicked.connect(self._choose_photo)
        self.area_btn.toggled.connect(self._area_toggled)
        self.area_k.currentIndexChanged.connect(self._request_preview_safe)
        self._refresh_candidates()

    def _build_more_menu(self):
        # settings only: every feature lives in its section, never twice
        menu = QMenu(self)
        menu.addAction(tr('File generati da EnviroStyle…'), self._open_generated_files)
        follow = menu.addAction(tr('Segui automaticamente il layer selezionato in QGIS'))
        follow.setCheckable(True)
        follow.setChecked(self._follow_active_layer)
        follow.toggled.connect(self._set_follow_active_layer)
        menu.addSeparator()
        menu.addAction(tr('Guida rapida'), lambda: self._start_tour(force=True))
        lab = menu.addAction(tr('Funzioni sperimentali (Lab)'))
        lab.setCheckable(True)
        lab.setChecked(lab_enabled())
        lab.setToolTip(tr('Funzioni in prova: AI locale (Ollama) e catalogo online.'))
        lab.toggled.connect(self._lab_toggled)
        if lab_enabled():
            menu.addAction(tr('Lab · EnviroMatch'), lambda: self._show_secondary('match'))
        # Single unobtrusive control; language changes rebuild only the plugin UI.
        from .i18n import language_preference
        language_menu = menu.addMenu('Language / Lingua / Langue / Idioma / Sprache')
        choice = language_preference()
        from .i18n_langs import LANGUAGE_NAMES
        for code, label in (('auto', 'Automatic (QGIS)'),) + LANGUAGE_NAMES:
            action = language_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(code == choice)
            action.triggered.connect(lambda _checked=False, lang=code: self._select_language(lang))
        return menu

    def _open_layer_doctor(self):
        """Layer Doctor is a section of this window, not a separate panel."""
        self._show_secondary('quality')

    def _select_language(self, language):
        callback = getattr(self, 'on_language_change', None)
        if callback is not None:
            callback(language)

    # ================================================================ secondary panels
    def _wrap_secondary(self, widget, title):
        """Give a secondary panel a visible way back to the main flow."""
        back = QPushButton('←  ' + tr('Torna ai simboli'))
        back.setFlat(True)
        back.setStyleSheet('text-align:left; font-weight:600;')
        back.clicked.connect(lambda: self._go_section('symbols'))
        heading = QLabel(title)
        heading.setObjectName('SectionLabel')
        heading.setWordWrap(True)
        widget.layout().insertWidget(0, back)
        widget.layout().insertWidget(1, heading)

    def _show_secondary(self, key, run_adjacency=False, run_doctor=False):
        if hasattr(self, 'main_stack'):
            self.main_stack.setCurrentIndex(1)
        target = getattr(self, f'_{key}_widget', None)
        if target is None or self.tabs.indexOf(target) < 0:
            return
        self.tabs.setCurrentWidget(target)
        if run_adjacency:
            self._run_adjacency_check()
        if run_doctor:
            self._readiness_check()

    def _extend_doctor_tab(self):
        box = self._doctor_widget.layout()
        self.layer_quality_run = QPushButton(tr('Layer Doctor · Analizza la qualità dei dati'))
        self.layer_quality_run.setObjectName('PrimaryButton')
        self.layer_quality_run.setMinimumHeight(38)
        self.layer_quality_run.setToolTip(tr('Ricostruisce i valori mancanti e ripara le geometrie, con backup'))
        self.layer_quality_run.clicked.connect(self._open_layer_doctor)
        box.insertWidget(1, self.layer_quality_run)
        self.adjacency_run = QPushButton(tr('Controlla le aree confinanti della mappa'))
        self.adjacency_run.setToolTip(tr('Per layer poligonali a categorie: confronta solo le categorie che si toccano.'))
        box.insertWidget(2, self.adjacency_run)
        self.adjacency_run.clicked.connect(self._run_adjacency_check)
        self.doctor_list.setWordWrap(True)

    def _finish_home(self):
        """Called by the Studio once every panel exists."""
        self.more_btn.setMinimumHeight(36)
        self.header_layout.insertWidget(self.header_layout.count() - 1, self.more_btn)
        self.tabs.tabBar().hide()
        self.tabs.currentChanged.connect(self._sync_layer_selector)
        self.tabs.currentChanged.connect(lambda *_: self._symbol_sync_scope())
        # Sections are reached from the Home page and the section bar
        # (navigation.py); only the quick styles keep a way back to symbols.
        self._wrap_secondary(self._auto_widget, tr('Stili rapidi del layer'))
        self.tabs.setCurrentWidget(self._palette_widget)

    # ================================================================ scope and sources
    def _set_scope(self, scope):
        self._scope = scope
        # the drop-down is the only control: keep it in step when the scope is set from code
        current = self.layer_choice.currentData()
        if (current == MAP_SCOPE) != (scope == 'map'):
            if scope == 'map':
                at = self.layer_choice.findData(MAP_SCOPE)
            else:
                active = self.iface.activeLayer()
                at = self.layer_choice.findData(active.id()) if active is not None else -1
                if at < 0:
                    at = 1 if self.layer_choice.count() > 1 else 0
            self.layer_choice.blockSignals(True)
            self.layer_choice.setCurrentIndex(max(0, at))
            self.layer_choice.blockSignals(False)
            self._source_for_extent = None
            if scope == 'layer' and hasattr(self, 'field_choice'):
                self._layer_changed()
        layer_mode = scope == 'layer'
        self._sync_layer_selector()
        self._update_role_visibility()
        self.preview_title.setText(tr('Anteprima del layer') if layer_mode else tr('Anteprima della mappa'))
        self.apply_btn.setText(tr('Applica al layer') if layer_mode else tr('Applica alla mappa'))
        self.apply_btn.setToolTip(tr('Modifica solo la simbologia del layer selezionato') if layer_mode
                                  else tr('Ristila tutti i layer visibili compatibili; annullabile'))
        if hasattr(self, '_symbol_sync_scope'):
            self._symbol_sync_scope()
        self._source_for_extent = None
        self._request_preview_safe()

    def _sync_layer_selector(self, *_):
        """The layer picker shows only where one layer is edited: Verify checks the whole map."""
        show = self._tab_key() != 'doctor'
        for w in (self.layer_choice, self.refresh_layers_btn, self.selector_title, self.role_note):
            w.setVisible(show)

    def _set_source(self, source):
        self._inspiration_candidates = []
        self._source = source
        self.source_buttons[source].setChecked(True)
        self.source_stack.setCurrentIndex({'describe': 0, 'palette': 1, 'photo': 2}[source])
        self._refresh_candidates()
        if source == 'describe' and not self._describe_candidates:
            self.describe_input.setFocus()
        if source == 'photo' and not self._photo_candidates:
            self._choose_photo()

    def _set_sector(self, key):
        self._sector = key
        if self._source == 'inspiration':
            self._set_source('palette')
        else:
            self._refresh_candidates()

    @staticmethod
    def _inspiration_candidate(p):
        candidate = _candidate_from_proposal(p)
        candidate['name'] = tr(p['name'])
        candidate['subtitle'] = tr(p.get('subtitle', ''))
        return candidate

    def _show_inspiration(self, kind):
        """Preview new palette ideas in the EXISTING non-destructive workflow."""
        from datetime import date
        from .envirostyle.color_inspiration import daily_palettes, year_palettes
        if kind == 'year':
            proposals = year_palettes()
        elif kind == 'day':
            proposals = daily_palettes(date.today())
        else:
            raise ValueError(f'Unknown inspiration: {kind}')
        self._inspiration_candidates = [self._inspiration_candidate(p) for p in proposals]
        if kind == 'day':
            for candidate in self._inspiration_candidates:
                candidate['name'] += ' · ' + date.today().isoformat()
        self._sector = 'all'
        self.sector_buttons['all'].setChecked(True)
        self._source = 'inspiration'
        self.source_buttons['palette'].setChecked(True)
        self.source_stack.setCurrentIndex(1)
        self._refresh_candidates()
        self._go_tab('palette')

    def _palette_entries(self):
        """Vocabulary entries for the active sector filter (no HC twins)."""
        from .envirostyle.vocabulary import list_design_palettes
        entries = [e for e in list_design_palettes() if e.get('variant') != 'high_contrast']
        sectors = dict((k, v) for k, _, v in SECTOR_FILTERS)[self._sector]
        if sectors == 'mine':
            return [e for e in entries if e.get('user_authored')]
        if sectors:
            return [e for e in entries if sectors & set(e.get('sectors', []))]
        return entries

    def _refresh_candidates(self):
        if self._source == 'palette':
            self._candidates = [_candidate_from_entry(e) for e in self._palette_entries()]
            empty = tr('Nessuna palette per questo filtro.')
        elif self._source == 'inspiration':
            self._candidates = list(self._inspiration_candidates)
            empty = tr('Nessuna proposta cromatica disponibile.')
        elif self._source == 'describe':
            self._candidates = list(self._describe_candidates)
            empty = tr('Scrivi cosa rappresenta la mappa e premi Genera: avrai tre proposte.')
        else:
            self._candidates = list(self._photo_candidates)
            empty = tr('Scegli una foto: avrai tre proposte con i suoi colori.')
        self._populate_palette_list(empty)

    def _populate_palette_list(self, empty_text=''):
        previous = self.pal_list.currentItem().data(Qt.ItemDataRole.UserRole) if self.pal_list.currentItem() else None
        self.pal_list.blockSignals(True)
        self.pal_list.clear()
        self._thumb_rows = {}
        for row, cand in enumerate(self._candidates):
            eff = self._effective(cand)
            self._thumb_rows[eff['id']] = row
            item = QListWidgetItem(QIcon(sample_map(eff['map_roles'], eff.get('outlines'))),
                                   cand['name'] + ('  ★' if cand.get('user_authored') else ''))
            item.setData(Qt.ItemDataRole.UserRole, cand['id'])
            item.setToolTip(cand.get('subtitle', ''))
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
            self.pal_list.addItem(item)
            if cand['id'] == previous:
                self.pal_list.setCurrentItem(item)
        self.pal_list.blockSignals(False)
        if self.pal_list.currentRow() < 0 and self.pal_list.count():
            self.pal_list.setCurrentRow(0)
        if not self._candidates:
            self.pal_info.setText(empty_text)
        self._palette_changed()
        self._request_thumbnails()

    # ================================================================ thumbnails
    def _request_thumbnails(self):
        if not hasattr(self, 'thumbnailer'):
            return
        presets = [self._map_preset(self._effective(c)) for c in self._candidates[:24]]
        self.thumbnailer.request(presets)

    def _thumbnail_ready(self, pid, pixmap):
        row = getattr(self, '_thumb_rows', {}).get(pid)   # ignore renders of a stale state
        if row is not None and row < self.pal_list.count():
            self.pal_list.item(row).setIcon(QIcon(pixmap))

    # ================================================================ candidates
    def _candidate(self):
        item = self.pal_list.currentItem()
        if item is None:
            return None
        cid = item.data(Qt.ItemDataRole.UserRole)
        return next((c for c in self._candidates if c['id'] == cid), None)

    def _effective(self, cand):
        """Candidate with the high-contrast variant applied when requested."""
        if cand is None:
            return None
        hc_on = self.pal_hc.isChecked() if hasattr(self, 'pal_hc') else False
        if not hc_on:
            out = dict(cand)
            out['outlines'] = dict(cand.get('outlines') or {})
            return out
        if cand.get('entry') is not None:
            from .envirostyle.vocabulary import get_design_palette
            try:
                hc = get_design_palette(cand['id'] + '_hc')
                out = _candidate_from_entry(hc)
                out['name'] = cand['name']
                return out
            except ValueError:
                pass
        from .envirostyle.high_contrast import high_contrast_roles
        roles, outlines = high_contrast_roles(cand['map_roles'])
        out = dict(cand)
        out.update({'id': cand['id'] + '__hc', 'map_roles': roles, 'outlines': outlines})
        return out

    def _current_palette(self, base=False):
        cand = self._candidate()
        if cand is None:
            return None
        if base:
            return cand.get('entry') or self._entry_from_candidate(cand)
        eff = self._effective(cand)
        return eff.get('entry') if eff.get('entry') is not None and eff['id'].endswith('_hc') else \
            self._entry_from_candidate(eff)

    @staticmethod
    def _entry_from_candidate(cand):
        entry = dict(cand.get('entry') or {})
        entry.update({'id': cand['id'].replace('__hc', '_hc'), 'name': cand['name'],
                      'map_roles': cand['map_roles'], 'swatches': cand['swatches'],
                      'water_scheme': cand.get('water_scheme', 'adriatic'),
                      'use': cand.get('subtitle', ''), 'classification': 'basemap_design_only',
                      'sectors': entry.get('sectors') or ['custom']})
        if cand.get('outlines'):
            entry['outlines'] = cand['outlines']
        else:
            entry.pop('outlines', None)
        if cand.get('harmony'):
            entry['harmony'] = dict(cand['harmony'])
        return entry

    @staticmethod
    def _map_preset(eff):
        return {'id': eff['id'], 'name': eff['name'], 'subtitle': tr(eff.get('subtitle', '')),
                'theme': 'muted_earth', 'water_scheme': eff.get('water_scheme', 'adriatic'),
                'colors': dict(eff['map_roles']), 'outlines': dict(eff.get('outlines') or {}),
                'swatches': [s['hex'] for s in eff.get('swatches', [])], 'warnings': list(eff.get('warnings', []))}

    def _palette_changed(self, *_):
        cand = self._candidate()
        if cand is None:
            return
        eff = self._effective(cand)
        roles = eff['map_roles']
        bg = roles['background']
        weak = [tr(ROLE_LABELS[r]) for r in ('water', 'green', 'built', 'accent')
                if r in roles and contrast_ratio(roles[r], bg) < 3 and r not in (eff.get('outlines') or {})]
        outl = eff.get('outlines') or {}
        for role, (sw, name, badge) in self.role_cells.items():
            hx = roles.get(role)
            if hx is None:
                sw.setStyleSheet(''); badge.setText(''); continue
            border = outl.get(role, '#8A8A8A')
            width = 3 if role in outl else 1
            sw.setStyleSheet(f'background:{hx}; border:{width}px solid {border}; border-radius:3px;')
            sw.setToolTip(f'{tr(ROLE_LABELS[role])} {hx}' + (' · ' + tr('contorno') + f' {outl[role]}' if role in outl else ''))
            if role == 'background':
                badge.setText(tr('sfondo'))
                badge.setToolTip('')
                continue
            ratio = contrast_ratio(hx, bg)
            if ratio >= 3:
                badge.setText(f'✓ {ratio:.1f}:1')
            elif role in outl:
                badge.setText('✓ ' + tr('bordo'))
            else:
                badge.setText(f'{ratio:.1f}:1')
            badge.setToolTip(tr('Contrasto con lo sfondo. ✓ = almeno 3:1 (riempimento o contorno).'))
        note = cand.get('subtitle', '')
        if weak:
            note += '\n' + tr('Riempimenti tenui senza contorno:') + ' ' + ', '.join(weak) + '. ' + \
                tr('Attiva "Alto contrasto" se la mappa va pubblicata.')
        elif eff.get('outlines'):
            note += ' ' + tr('Bordi ad almeno 3:1: verifica comunque il rendering.')
        if cand.get('warnings'):
            note += '\n' + cand['warnings'][0]
        self.pal_info.setText(note.strip())
        self._request_preview_safe()

    def _hc_toggled(self, *_):
        self._populate_palette_list()

    def _request_preview_safe(self, *_):
        if hasattr(self, 'apply_btn'):   # not during construction
            self._request_preview()

    # ================================================================ describe / photo
    def _generate_described(self):
        from .envirostyle.intelligence import compose_three
        text = self.describe_input.text().strip()
        if not text:
            self.describe_input.setFocus()
            return
        try:
            plan = compose_three(text, legibility_first=True)
        except (ValueError, KeyError) as exc:
            self.pal_info.setText(tr('Descrizione da rivedere: ') + str(exc))
            return
        sem = plan['semantic']
        self._describe_candidates = []
        for p in plan['proposals']:
            c = _candidate_from_proposal(p)
            c['id'] = 'desc_' + p['id']
            c['subtitle'] = sem.get('explanation') or text
            if sem.get('scientific'):
                c['warnings'] = [tr('Dati quantitativi: le rampe sono solo proposte grafiche. Classi e soglie protette.')]
            self._describe_candidates.append(c)
        self._set_source('describe')

    def _choose_photo(self):
        from .envirostyle.photo_palette import extract_photo_palette_pixels, photo_presets_from_swatches
        path, _ = QFileDialog.getOpenFileName(self, tr('Scegli una foto'), '',
                                              tr('Immagini (*.jpg *.jpeg *.png *.bmp *.webp)'))
        if not path:
            return
        image = QImage(path)
        if image.isNull():
            QMessageBox.warning(self, tr('Immagine non leggibile'), tr('Formato non supportato oppure file danneggiato.'))
            return
        image = image.scaledToWidth(min(128, image.width()))
        pixels = [tuple(image.pixelColor(x, y).getRgb()[:3])
                  for y in range(0, image.height(), 2) for x in range(0, image.width(), 2)]
        try:
            swatches = extract_photo_palette_pixels(pixels, 5)
            presets = photo_presets_from_swatches(swatches)
        except ValueError as exc:
            QMessageBox.warning(self, tr('Foto non utilizzabile'), str(exc))
            return
        self._photo_swatches = swatches
        self._photo_candidates = [_candidate_from_proposal(p) for p in presets]
        self.photo_note.setText(tr('Foto: ') + Path(path).name + ' · ' +
                                tr('colori estratti sul computer, nessun caricamento online.'))
        self._source = 'photo'
        self.source_buttons['photo'].setChecked(True)
        self.source_stack.setCurrentIndex(2)
        self._refresh_candidates()

    def _save_candidate(self):
        cand = self._candidate()
        if cand is None:
            return
        self._open_editor(self._entry_from_candidate(cand))

    # ================================================================ preview / apply
    def _palette_role_for(self, layer):
        role = semantic_role(layer.name()) if layer is not None else None
        role = {'site': 'accent'}.get(role, role)
        return role if role in dict(ROLE_CHOICES) else None

    def _sync_palette_role(self, layer):
        role = self._palette_role_for(layer)
        self._role_guessed = role is not None
        if role is None:
            geom = layer.geometryType() if isinstance(layer, QgsVectorLayer) else None
            role = 'roads' if geom == Qgis.GeometryType.Line else 'accent'
        idx = self.pal_role.findData(role)
        if idx >= 0:
            self.pal_role.blockSignals(True)
            self.pal_role.setCurrentIndex(idx)
            self.pal_role.blockSignals(False)
        self._update_role_visibility()

    def _update_role_visibility(self):
        layer = self.selected_layer() if hasattr(self, 'layer_choice') else None
        categorized = isinstance(getattr(layer, 'renderer', lambda: None)(), QgsCategorizedSymbolRenderer)
        show_role = self._scope == 'layer' and not self.pal_adjacency.isChecked() and \
            not getattr(self, '_role_guessed', False)
        self.pal_role.setVisible(show_role)
        self.pal_role_label.setVisible(show_role)
        area_mode = getattr(self, 'area_btn', None) is not None and self.area_btn.isChecked()
        self.pal_adjacency.setVisible(self._scope == 'layer' and categorized and not area_mode)
        if categorized and self._scope == 'layer':
            from .adjacency_qgis import layer_nature
            qualitative = layer_nature(layer)['nature'] == 'qualitative'
            self.pal_adjacency.setEnabled(qualitative)
            if not qualitative and self.pal_adjacency.isChecked():
                self.pal_adjacency.blockSignals(True)
                self.pal_adjacency.setChecked(False)
                self.pal_adjacency.blockSignals(False)
            self.pal_adjacency.setToolTip(tr('Le categorie che si toccano ricevono colori ben distinguibili, '
                                             'anche con deficit della visione dei colori. Valori ed etichette non cambiano.')
                                          if qualitative else
                                          tr('Non disponibile: le classi di questo layer sembrano rappresentare valori '
                                             'o un ordine (es. R1-R4, alto/medio/basso).'))
        if area_mode:
            self.pal_role.setVisible(False)
            self.pal_role_label.setVisible(False)
        self._update_area_action(layer)

    # ================================================================ contextual: colour neighbouring areas
    def _update_area_action(self, layer):
        if not hasattr(self, 'area_box'):
            return
        is_polygon = isinstance(layer, QgsVectorLayer) and layer.geometryType() == Qgis.GeometryType.Polygon
        show = self._scope == 'layer' and is_polygon and self._source != 'none'
        self.area_box.setVisible(show)
        if not show:
            if self.area_btn.isChecked():
                self.area_btn.setChecked(False)
            return
        from .adjacency_qgis import layer_nature
        from .envirostyle.data_nature import explain
        verdict = layer_nature(layer)       # rules only here: instant, offline
        self._area_verdict = verdict
        quantitative = verdict['nature'] == 'quantitative'
        self.area_btn.setEnabled(not quantitative)
        self.area_k.setEnabled(not quantitative)
        if quantitative and self.area_btn.isChecked():
            self.area_btn.setChecked(False)
        if verdict['nature'] == 'qualitative':
            self.area_note.setText('')
        else:
            head = explain({'nature': verdict['nature'], 'reasons': []})
            self.area_note.setText(('⛔ ' if quantitative else '⚠ ') + head)
            self.area_note.setToolTip(explain(verdict))
        self.area_note.setVisible(bool(self.area_note.text()))

    def _area_toggled(self, checked):
        layer = self.selected_layer()
        if checked and self._area_verdict and self._area_verdict['nature'] != 'qualitative':
            verdict = self._area_verdict
            if lab_enabled():   # optional local AI: may only add caution
                from qgis.PyQt.QtWidgets import QApplication
                from .adjacency_qgis import layer_nature
                QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                try:
                    verdict = layer_nature(layer, use_llm=True)
                finally:
                    QApplication.restoreOverrideCursor()
                self._area_verdict = verdict
            from .envirostyle.data_nature import explain
            if verdict['nature'] == 'quantitative':
                QMessageBox.information(self, tr('Mappa quantitativa'), explain(verdict))
                self.area_btn.blockSignals(True); self.area_btn.setChecked(False); self.area_btn.blockSignals(False)
                self._update_area_action(layer)
                return
            answer = QMessageBox.question(self, tr('Le aree rappresentano valori?'), explain(verdict) + '\n\n' + tr(
                'Confermi che i colori di questo layer NON rappresentano un valore (rischio, temperatura, '
                'concentrazione, classi ordinate) e che le aree si possono colorare solo per distinguerle?'))
            if answer != QMessageBox.StandardButton.Yes:
                self.area_btn.blockSignals(True); self.area_btn.setChecked(False); self.area_btn.blockSignals(False)
                return
            self._area_confirmed = layer.id()
        self._update_role_visibility()
        self._request_preview_safe()

    def _area_active(self):
        return (getattr(self, 'area_btn', None) is not None and self.area_btn.isChecked()
                and self.area_box.isVisible() and self._scope == 'layer')

    def _area_preview(self, layer, eff):
        from qgis.PyQt.QtWidgets import QApplication
        from .adjacency_qgis import color_areas
        from .adjacency_qgis import data_fingerprint
        k = self.area_k.currentData()
        self._watch_layer_data(layer)
        # content fingerprint: any geometry or attribute change invalidates the preview
        key = (layer.id(), eff['id'], k, data_fingerprint(layer))
        if key not in self._area_cache:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                self._area_cache = {key: color_areas(layer, self._entry_from_candidate(eff), k=k)}
            finally:
                QApplication.restoreOverrideCursor()
        self._area_layer, report, pool, field = self._area_cache[key]
        verdict = tr('nessun vicino con lo stesso colore') if report['conflicts'] == 0 else \
            tr('ATTENZIONE: {c} coppie di vicini hanno lo stesso colore: aumenta il numero di colori').format(c=report['conflicts'])
        return {'warnings': [tr('Aree confinanti: {v}; {u} colori usati; distanza minima tra vicini {d} '
                                '(verifica indicativa, caso peggiore tra visione tipica e simulazioni).').format(
                                    v=verdict, u=report['colors_used'], d=report['worst_distance'])]}

    def _watch_layer_data(self, layer):
        """Drop cached previews as soon as the layer's data change."""
        if getattr(self, '_watched_layer', None) is layer:
            return
        old = getattr(self, '_watched_layer', None)
        signals = ('dataChanged', 'layerModified', 'geometryChanged', 'featureAdded', 'featuresDeleted',
                   'attributeValueChanged', 'afterRollBack', 'afterCommitChanges')
        if old is not None:
            for name in signals:
                try:
                    getattr(old, name).disconnect(self._layer_data_changed)
                except (TypeError, RuntimeError, AttributeError):
                    pass
        self._watched_layer = layer
        for name in signals:   # committed AND uncommitted (edit buffer) changes
            if hasattr(layer, name):
                getattr(layer, name).connect(self._layer_data_changed)

    def _layer_data_changed(self, *_):
        self._area_cache = {}
        self._area_layer = None
        if hasattr(self, 'thumbnailer'):
            self.thumbnailer.cache.clear()
        if self._area_active():
            self.status.setText(tr('I dati del layer sono cambiati: anteprima ricalcolata.'))
            self._request_preview_safe()

    def _open_generated_files(self):
        from .generated_files import GeneratedFilesDialog
        GeneratedFilesDialog(self).exec()

    def _confirm_remove_area_layer(self, layer, path):
        """Removing a temporary layer, or one with unsaved edits, loses data: ask first."""
        temporary = not path or layer.providerType() == 'memory'
        unsaved = layer.isEditable() and layer.isModified()
        if not temporary and not unsaved:
            return True
        text = (tr('«{n}» ha modifiche non salvate.') if unsaved
                else tr('«{n}» è un layer temporaneo: esiste solo in memoria.')).format(n=layer.name())
        answer = QMessageBox.question(
            self, tr('Rimuovere il layer delle aree?'),
            text + '\n' + tr('Annullando, il layer viene tolto dal progetto e il suo contenuto va perso. Continuare?'),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            self.status.setText(tr('Annullamento interrotto: il layer delle aree resta nel progetto.'))
            return False
        if unsaved:
            layer.rollBack()
        return True

    def _preview_main_layer(self):
        return self._area_layer if self._area_active() and self._area_layer is not None else self._clone

    def _apply_areas(self):
        layer = self.selected_layer()
        if self._area_layer is None or layer is None:
            return
        from qgis.core import QgsProject
        from .adjacency_qgis import save_beside_project
        new = save_beside_project(self._area_layer)
        temporary = new is None
        from .generated_files import file_of, register
        path = None if temporary else file_of(new)
        if path:
            register(path)
        if temporary:
            new = self._area_layer.clone()
            new.setName(self._area_layer.name())
        project = QgsProject.instance()
        project.addMapLayer(new, False)
        root = project.layerTreeRoot()
        node = root.findLayer(layer.id())
        parent = node.parent() if node is not None else root
        index = parent.children().index(node) if node is not None else 0
        parent.insertLayer(index, new)
        was_visible = node.isVisible() if node is not None else True
        if node is not None:
            node.setItemVisibilityChecked(False)   # avoid drawing the same areas twice
        self._last_area = (new.id(), layer.id(), was_visible, path)
        self._last_map = False
        self._last_applied = None
        self.undo_btn.setEnabled(True)
        self.iface.mapCanvas().refresh()
        msg = tr('Aggiunto il layer "{n}". I dati originali non sono cambiati; il layer di partenza è nascosto.').format(n=new.name())
        if temporary:
            msg += ' ' + tr('Il progetto non è salvato: il nuovo layer è temporaneo, rendilo permanente prima di chiudere.')
        self.iface.messageBar().pushMessage('EnviroStyle', msg, level=Qgis.MessageLevel.Success, duration=8)
        self.area_btn.setChecked(False)

    def _undo_areas(self):
        from qgis.core import QgsProject
        new_id, src_id, was_visible, path = self._last_area
        project = QgsProject.instance()
        new = project.mapLayer(new_id)
        if new is not None and not self._confirm_remove_area_layer(new, path):
            return
        if new is not None:
            project.removeMapLayer(new_id)
        file_note = ''
        if path:
            from .generated_files import ask_keep_or_delete
            file_note = ' ' + ask_keep_or_delete(self, path)[1]
        node = project.layerTreeRoot().findLayer(src_id)
        if node is not None:
            node.setItemVisibilityChecked(was_visible)
        self._last_area = None
        self.undo_btn.setEnabled(False)
        self.iface.mapCanvas().refresh()
        self.status.setText(tr('Layer delle aree rimosso; layer di partenza di nuovo visibile.') + file_note)
        self._request_preview_safe()

    def _adjacency_toggled(self, checked):
        self._update_role_visibility()
        self._request_preview_safe()

    def _palette_options(self):
        eff = self._effective(self._candidate())
        if eff is None:
            return None
        return {'match_colors': eff['map_roles'], 'palette': eff, 'role': self.pal_role.currentData()}

    def _palette_symbol(self, layer, entry, role):
        from .style_library_qgis import fill_symbol, line_symbol
        roles = entry['map_roles']
        outlines = entry.get('outlines') or {}
        color = roles.get(role, roles['accent'])
        if role in ('green', 'water') and not self.pal_original.isChecked():
            from .envirostyle.assistant.conversation import natural_hex
            color = natural_hex(role, color)    # green spaces stay green, water stays blue, whatever the palette
        geom = layer.geometryType()
        if geom == Qgis.GeometryType.Polygon:
            return fill_symbol(color, outlines.get(role))
        if geom == Qgis.GeometryType.Line:
            if role == 'water' and contrast_ratio(color, roles['background']) < 3 and outlines.get('water'):
                color = outlines['water']   # thin water lines need the darker ink
            return line_symbol(color)
        if geom == Qgis.GeometryType.Point:
            from .envirostyle.high_contrast import darken_to_contrast
            return QgsMarkerSymbol.createSimple({'name': 'circle', 'size': '2.4',
                                                 'color': darken_to_contrast(color, roles['background']),
                                                 'outline_color': '#FFFFFF', 'outline_width': '0.3'})
        raise ValueError(tr('Geometria non supportata.'))

    def _palette_preview(self, layer, opts):
        entry, role = opts['palette'], opts['role']
        self._palette_adjacent_clone = None
        if self._area_active():
            return self._area_preview(layer, entry)
        renderer = layer.renderer()
        if self.pal_adjacency.isChecked() and isinstance(renderer, QgsCategorizedSymbolRenderer):
            from .adjacency_qgis import adjacency_recolor, layer_nature
            if layer_nature(layer)['nature'] != 'qualitative':
                raise ValueError(tr('Classi che sembrano rappresentare valori: i loro colori non vengono sostituiti.'))
            pool = [s['hex'] for s in entry.get('swatches', [])] + \
                [v for k, v in entry['map_roles'].items() if k != 'background']
            clone, result = adjacency_recolor(layer, pool, background=entry['map_roles']['background'],
                                              roles=entry['map_roles'])
            self._clone.setRenderer(clone.renderer().clone())
            self._palette_adjacent_clone = clone
            s0, s1 = result['before'], result['summary']
            return {'warnings': [tr('Coppie confinanti critiche: {a} → {b}; distanza minima {c} → {d}.').format(
                a=s0['critical'], b=s1['critical'], c=s0['worst_distance'], d=s1['worst_distance'])]}
        if renderer is not None and not isinstance(renderer, QgsSingleSymbolRenderer):
            from .adjacency_qgis import layer_nature
            if layer_nature(layer)['nature'] != 'qualitative':
                raise ValueError(tr('Questo layer ha classi che sembrano rappresentare valori o un ordine: '
                                    'EnviroStyle non ne sostituisce i colori.'))
            raise ValueError(tr('Il layer ha classi o regole: attiva "Vicini distinguibili" oppure passa a '
                                '"Tutta la mappa", che ricolora senza toccare le classi.'))
        self._clone.setRenderer(QgsSingleSymbolRenderer(self._palette_symbol(layer, entry, role)))
        # the clone may carry scale settings from a previous preview: start from the source's
        self._clone.setScaleBasedVisibility(layer.hasScaleBasedVisibility())
        self._clone.setMinimumScale(layer.minimumScale()); self._clone.setMaximumScale(layer.maximumScale())
        notes = self._finish_layer(self._clone, entry, role)
        return {'warnings': [], 'notes': notes}

    def _finish_layer(self, target, entry, role):
        from .cartography_qgis import finish
        return finish(target, mode='buildings' if role == 'built' else None, role=role,
                      preset={'colors': entry['map_roles'], 'outlines': entry.get('outlines')},
                      building_outlines=self.pal_outline.isChecked(), scale_rules=self.pal_scale.isChecked())

    def _render_map_preview(self):
        """Tutta la mappa: whole-project proposal from layer clones."""
        from .makeover_adapter import build_map_preview
        eff = self._effective(self._candidate())
        main = self.iface.mapCanvas()
        layers = [lyr for lyr in main.layers() if lyr.isValid()]
        if eff is None or not layers:
            self.status.setText(tr('Nessun layer visibile nella mappa.'))
            return
        self.preview.stopRendering()
        if self._bundle is not None:
            self._retired_bundles.append(self._bundle)
            self._retired_bundles = self._retired_bundles[-3:]
        preset = self._map_preset(eff)
        # whole map: categories always take palette colours, neighbours kept distinguishable
        self._bundle = build_map_preview(layers, preset, adjacency=True, natural_colors=not self.pal_original.isChecked(),
                                         building_outlines=self.pal_outline.isChecked(),
                                         scale_rules=self.pal_scale.isChecked())
        show_before = self.before_toggle.isChecked() and not self.before_box.isVisible()
        self.preview.setDestinationCrs(main.mapSettings().destinationCrs())
        self.preview.setCanvasColor(main.canvasColor() if show_before else QColor(preset['colors']['background']))
        self.preview.setLayers(layers if show_before else self._bundle.layers)
        if self.before_box.isVisible():     # the original on the left: every layer, untouched
            self.before_canvas.setDestinationCrs(main.mapSettings().destinationCrs())
            self.before_canvas.setCanvasColor(main.canvasColor())
            self.before_canvas.setLayers(layers)
        if self._source_for_extent != '__map__':
            self._compare_syncing = True
            self.preview.setExtent(main.extent())
            self.before_canvas.setExtent(main.extent())
            self._compare_syncing = False
            self._source_for_extent = '__map__'
        self.preview.refresh()
        if self.before_box.isVisible():
            self.before_canvas.refresh()
        self._ready_to_apply = self._bundle.count > 0 and not show_before
        self.apply_btn.setEnabled(self._ready_to_apply)
        note = ' '.join(self._bundle.notes[:1])
        self._preview_note = tr('{n} layer ristilati, {s} lasciati invariati.').format(
            n=self._bundle.count, s=len(self._bundle.skipped)) + (' ' + note if note else '')
        self.status.setText(self._preview_note)

    def _apply_palette(self):
        if self._scope == 'map':
            return self._apply_map()
        if self._area_active():
            return self._apply_areas()
        layer = self.selected_layer()
        if not isinstance(layer, QgsVectorLayer) or self._clone is None:
            return
        try:
            manager = layer.styleManager()
            from .qgis_adapter import _next_backup
            backup = _next_backup(manager)
            if not manager.addStyleFromLayer(backup):
                raise RuntimeError(tr('Impossibile salvare lo stile precedente: nessuna modifica.'))
            if self._palette_adjacent_clone is not None:
                src = [(c.value(), c.label()) for c in layer.renderer().categories()]
                new = self._palette_adjacent_clone.renderer().clone()
                if [(c.value(), c.label()) for c in new.categories()] != src:
                    raise RuntimeError(tr('Le categorie del layer sono cambiate: rigenera l’anteprima.'))
            else:
                opts = self._palette_options()
                new = QgsSingleSymbolRenderer(self._palette_symbol(layer, opts['palette'], opts['role']))
            layer.setRenderer(new)
            if self._palette_adjacent_clone is None:
                self._finish_layer(layer, opts['palette'], opts['role'])
            layer.triggerRepaint()
            self._last_applied = (layer.id(), backup)
            self._last_map = False
            self._last_area = None
            self.undo_btn.setEnabled(True)
            self.iface.mapCanvas().refresh()
            self._request_preview()
            self.iface.messageBar().pushMessage('EnviroStyle', tr('Palette applicata a {name}').format(name=layer.name()),
                                                level=Qgis.MessageLevel.Success, duration=5)
        except Exception as exc:
            QMessageBox.warning(self, tr('Palette non applicata'), str(exc))

    def _apply_map(self):
        from .makeover_adapter import MapMakeoverTransaction
        if self._bundle is None or not self._bundle.count:
            return
        if self._makeover_transaction is None:
            self._makeover_transaction = MapMakeoverTransaction(self.iface.mapCanvas())
        try:
            result = self._makeover_transaction.commit(self._bundle)
        except Exception as exc:
            QMessageBox.warning(self, tr('Map Makeover non applicato'), str(exc))
            return
        self._last_map = True
        self._last_area = None
        self.undo_btn.setEnabled(True)
        self._source_for_extent = None
        self._request_preview()
        self.iface.messageBar().pushMessage('EnviroStyle', tr('Mappa ristilata: {n} layer. "Ripristina" annulla.').format(
            n=len(result['applied'])), level=Qgis.MessageLevel.Success, duration=6)

    def _undo_map(self):
        try:
            ok = self._makeover_transaction is not None and self._makeover_transaction.undo()
        except ValueError as exc:
            QMessageBox.warning(self, tr('Ripristino fallito'), str(exc))
            return
        self._last_map = False
        self.undo_btn.setEnabled(False)
        if ok:
            self.status.setText(tr('Stili precedenti ripristinati sui layer modificati.'))
        self._request_preview()

    def _export_passport(self):
        from .project_audit_qgis import export_bundle_report
        if self._scope != 'map' or self._bundle is None:
            self._set_scope('map')
            self._render_map_preview()
        if self._bundle is None or not self._bundle.count:
            return
        path, _ = QFileDialog.getSaveFileName(self, tr('Accessibility Passport'), 'accessibility_passport.pdf',
                                              'PDF (*.pdf);;HTML (*.html);;JSON (*.json)')
        if path:
            try:
                export_bundle_report(self._bundle, path)
                self.status.setText(tr('Report esportato') + ': ' + path)
            except Exception as exc:
                QMessageBox.warning(self, tr('Errore report'), str(exc))

    def _open_fibonacci(self):
        from .fibonacci_ui import FibonacciDialog
        self._fibonacci_dialog = FibonacciDialog(self)
        self._fibonacci_dialog.show()

    def _vision_check(self):
        from .vision_preview_qgis import VisionPreviewDialog
        self._vision_dialog = VisionPreviewDialog(self.preview, self)
        self._vision_dialog.exec()

    # ------------------------------------------------------------ library actions
    def _open_editor(self, entry):
        from .palette_editor import PaletteEditor
        dlg = PaletteEditor(entry, self)
        if dlg.exec() and dlg.saved:
            self._show_mine(dlg.saved['id'])
            self._go_tab('palette')

    def _show_mine(self, select_id=None):
        self._sector = 'mine'
        self.sector_buttons['mine'].setChecked(True)
        self._set_source('palette')
        for i in range(self.pal_list.count()):
            if self.pal_list.item(i).data(Qt.ItemDataRole.UserRole) == select_id:
                self.pal_list.setCurrentRow(i)

    def _selected_or_collection(self, all_in_collection):
        from .envirostyle.vocabulary import get_design_palette
        if all_in_collection and self._source == 'palette':
            entries = self._palette_entries()
            ids = {e['id'] for e in entries}
            extra = []
            for e in entries:   # always ship the high-contrast twin too
                try:
                    hc = get_design_palette(e['id'] + '_hc')
                    if hc['id'] not in ids:
                        extra.append(hc)
                except ValueError:
                    pass
            return entries + extra
        base = self._current_palette(base=True)
        if base is None:
            return []
        out = [base]
        try:
            out.append(get_design_palette(base['id'] + '_hc'))
        except ValueError:
            pass
        return out

    def _install_palettes(self, all_in_collection=False):
        from .style_library_qgis import install_palettes, register_color_schemes
        palettes = self._selected_or_collection(all_in_collection)
        if not palettes:
            return
        from .style_library_qgis import set_tag_enabled, tag_enabled
        box = QMessageBox(QMessageBox.Icon.Question, tr('Installa nello Style Manager'),
                          tr('Le palette vengono aggiunte allo Style Manager di QGIS. Per ritrovarle, i simboli e le '
                             'palette di colore ricevono il tag «EnviroStyle»: è facoltativo.'),
                          QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel, self)
        tag_box = QCheckBox(tr('Aggiungi il tag «EnviroStyle» agli elementi installati'))
        tag_box.setChecked(tag_enabled())
        box.setCheckBox(tag_box)
        if box.exec() != QMessageBox.StandardButton.Ok:
            return
        tagged = tag_box.isChecked()
        set_tag_enabled(tagged)
        counts = install_palettes(palettes, tag=tagged)
        schemes = register_color_schemes(palettes)
        where = (tr('Le trovi nello Style Manager con il tag "EnviroStyle".') if tagged
                 else tr('Nessun tag EnviroStyle applicato: li trovi nello Style Manager per nome.'))
        self.iface.messageBar().pushMessage(
            'EnviroStyle', tr('{p} palette installate: {s} simboli, {r} color ramp, {c} schemi colore. ').format(
                p=len(palettes), s=counts['symbols'], r=counts['ramps'], c=len(schemes)) + where,
            level=Qgis.MessageLevel.Success, duration=8)

    def _uninstall_palettes(self):
        from .style_library_qgis import uninstall_palettes
        if QMessageBox.question(self, tr('Rimuovere?'), tr('Rimuovere dallo Style Manager tutti gli elementi con tag EnviroStyle?')) \
                != QMessageBox.StandardButton.Yes:
            return
        n = uninstall_palettes()
        self.iface.messageBar().pushMessage('EnviroStyle', tr('{n} elementi rimossi.').format(n=n),
                                            level=Qgis.MessageLevel.Info, duration=5)

    def _export_style_xml(self):
        from .style_library_qgis import export_style_xml
        palettes = self._selected_or_collection(True)
        path, _ = QFileDialog.getSaveFileName(self, tr('Esporta stile QGIS'), 'envirostyle_palettes.xml', 'XML (*.xml)')
        if path:
            export_style_xml(palettes, path)
            self.status.setText(tr('Esportato: {p}. Importalo da Style Manager > Importa/Esporta.').format(p=path))

    def _export_resource_sharing(self):
        from .style_library_qgis import export_resource_sharing_repo
        folder = QFileDialog.getExistingDirectory(self, tr('Cartella del repository Resource Sharing'))
        if not folder:
            return
        author, ok = QInputDialog.getText(self, tr('Autore'), tr('Autore o ente (obbligatorio per Resource Sharing):'))
        if not ok or not author.strip():
            return
        try:
            root = export_resource_sharing_repo(self._selected_or_collection(True), folder, author=author.strip(),
                                                name=tr('EnviroStyle - {c}').format(c=self.sector_buttons[self._sector].text()))
        except ValueError as exc:
            QMessageBox.warning(self, tr('Esportazione non riuscita'), str(exc))
            return
        QMessageBox.information(self, tr('Repository pronto'), tr(
            'Creato in {p}.\n\nPubblica la cartella su GitHub o GitLab: i colleghi la aggiungono da '
            'Plugin > Resource Sharing > Impostazioni e installano la collezione. '
            'Quando aggiorni le palette, a loro basta "Ricarica".\n\n'
            'Nota: il plugin Resource Sharing dichiara attualmente compatibilità solo con QGIS 3.x. '
            'Per colleghi su QGIS 4 condividi il file di stile XML (Style Manager › Importa).').format(p=root))

    def _export_tokens(self):
        from .envirostyle.tokens import export_all
        entry = self._current_palette()
        if entry is None:
            return
        folder = QFileDialog.getExistingDirectory(self, tr('Cartella per i design token'))
        if folder:
            paths = export_all(entry, folder)
            self.status.setText(tr('Esportati {n} file in {f} (stessi colori per QGIS, GeoServer e web).').format(
                n=len(paths), f=folder))

    def _open_polygon_coloring(self):
        """Open the Processing dialog pre-filled with layer and palette."""
        from .envirostyle.vocabulary import vocabulary
        params = {}
        layer = self.selected_layer()
        if isinstance(layer, QgsVectorLayer) and layer.geometryType() == Qgis.GeometryType.Polygon:
            params['INPUT'] = layer
        entry = self._current_palette(base=True)
        ids = [p['id'] for p in vocabulary()['palettes']]
        if entry is not None and entry['id'] in ids:
            params['PALETTE'] = ids.index(entry['id'])
        try:
            import processing
            processing.execAlgorithmDialog('envirostyle:adjacency_polygons', params)
        except Exception as exc:
            QMessageBox.warning(self, tr('Processing non disponibile'), str(exc))

    def _export_qml(self):
        from .style_library_qgis import export_qml
        entry = self._current_palette()
        if entry is None:
            return
        folder = QFileDialog.getExistingDirectory(self, tr('Cartella per gli stili QML'))
        if folder:
            paths = export_qml(entry, folder)
            self.status.setText(tr('Esportati {n} stili QML in {f}.').format(n=len(paths), f=folder))

    def _import_tokens(self):
        from .envirostyle.token_sync import parse_tokens
        from .envirostyle.vocabulary import save_user_palette
        path, _ = QFileDialog.getOpenFileName(self, tr('Importa design token'), '',
                                              tr('Token (*.json *.css)'))
        if not path:
            return
        name, ok = QInputDialog.getText(self, tr('Nome della palette'), tr('Nome:'), text=Path(path).stem)
        if not ok:
            return
        try:
            entry = parse_tokens(Path(path).read_text(encoding='utf-8'), name=name.strip() or Path(path).stem)
            saved = save_user_palette(entry)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, tr('Importazione non riuscita'), str(exc))
            return
        self._show_mine(saved['id'])
        self.status.setText(tr('Palette "{n}" importata dai token, con variante ad alto contrasto.').format(n=saved['name']))

    def _check_drift(self):
        from .envirostyle.token_sync import drift_report, drift_html
        entry = self._current_palette()
        if entry is None:
            return
        path, _ = QFileDialog.getOpenFileName(self, tr('Stile pubblicato da controllare'), '',
                                              tr('Stili (*.sld *.xml *.json)'))
        if not path:
            return
        try:
            report = drift_report(Path(path).read_text(encoding='utf-8'), entry)
        except Exception as exc:
            QMessageBox.warning(self, tr('Controllo non riuscito'), str(exc))
            return
        out = Path(path).with_name(Path(path).stem + '_controllo_token.html')
        out.write_text(drift_html(report), encoding='utf-8')
        worst = report['rows'][0] if report['rows'] else None
        detail = (tr('Peggiore: {w} {p} {h} (distanza {d:.3f} da {t}).').format(
            w=worst['where'], p=worst['property'], h=worst['hex'], d=worst['distance'], t=worst['token'])
            if worst and worst['status'] != 'ok' else '')
        QMessageBox.information(self, tr('Controllo token'), tr(
            '{c} colori nello stile: {ok} identici, {v} vicini, {dr} in deriva rispetto a "{p}".\n{detail}\n\n'
            'Report: {out}').format(c=report['colours'], ok=report['ok'], v=report['vicino'],
                                     dr=report['deriva'], p=report['palette'], detail=detail, out=out))

    def _lab_toggled(self, checked):
        set_lab_enabled(checked)
        QMessageBox.information(self, 'Lab', tr('Impostazione salvata: chiudi e riapri EnviroStyle Studio per applicarla.'))

    # ------------------------------------------------------------ step 3: real adjacency
    def _run_adjacency_check(self):
        """Every visible categorised polygon layer of the map: only categories that touch."""
        from .adjacency_qgis import audit_layer
        layers = [lyr for lyr in self.iface.mapCanvas().layers()
                  if isinstance(lyr, QgsVectorLayer) and lyr.isValid()
                  and isinstance(lyr.renderer(), QgsCategorizedSymbolRenderer)
                  and lyr.geometryType() == Qgis.GeometryType.Polygon]
        self.doctor_list.clear()
        findings, total = [], {'pairs': 0, 'critical': 0, 'review': 0}
        if not layers:
            self.doctor_list.addItem('○  ' + tr('Nessun layer a categorie con aree confinanti nella mappa.'))
            self._doctor_findings = []
            return
        for layer in layers:
            try:
                result = audit_layer(layer)
            except Exception as exc:   # one unreadable layer must not stop the others
                self.doctor_list.addItem(f'○  {layer.name()}: {exc}')
                continue
            for key in total:
                total[key] += result['summary'][key]
            for row in result['audit']:
                if row['status'] == 'ok':
                    continue
                mark = '⚠' if row['status'] == 'critical' else '○'
                title = f"{layer.name()}: {row['a']} / {row['b']}"
                self.doctor_list.addItem(f'{mark}  {title}  ({row["worst_vision"]}, {row["worst_distance"]:.3f})')
                findings.append({'level': 'warning' if row['status'] == 'critical' else 'tip', 'title': title,
                                 'explanation': tr('Queste categorie confinano per {w:.0f} unità di bordo. '
                                                   'Distanza percettiva peggiore {d:.3f} ({v}). '
                                                   'Prova "colori per adiacenza" nel passo 1.').format(
                                     w=row['weight'], d=row['worst_distance'], v=row['worst_vision']),
                                 'fix': None, 'layer_id': layer.id()})
        if not findings:
            self.doctor_list.addItem('✓  ' + tr('Tutte le {n} coppie confinanti sono distinguibili.').format(n=total['pairs']))
        self._doctor_findings = findings
        if findings:
            self.doctor_list.setCurrentRow(0)
        self.status.setText(tr('Adiacenze: {n} coppie che si toccano, {c} critiche, {r} da rivedere.').format(
            n=total['pairs'], c=total['critical'], r=total['review']))
