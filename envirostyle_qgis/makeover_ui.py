"""Map Makeover 1.3: three creation sources and responsive original/proposal preview.

Changing a HEX, choosing cards, panning, comparing Original/Proposed and
closing the dialog NEVER modify layer renderers. Only the Apply button calls
MapMakeoverTransaction.commit().
"""

from __future__ import annotations

from qgis.PyQt.QtCore import Qt, QTimer, QEvent
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QButtonGroup, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton,
    QVBoxLayout, QWidget, QScrollArea, QTreeWidget, QTreeWidgetItem, QCheckBox, QStackedWidget,
)
from qgis.gui import QgsMapCanvas, QgsMapToolPan
from qgis.core import QgsProject

from .envirostyle.makeover import makeover_presets, plan_map_makeover
from .envirostyle.map_goals import GOALS, goal_presets, explain_proposal, format_lines, suggest_goal
from .envirostyle.matching import clean_hex
from .envirostyle.vocabulary import (list_palette_collections, list_design_palettes, list_sectors, get_design_palette, import_palette_pack)
from .envirostyle.photo_palette import extract_photo_palette_pixels, photo_presets_from_swatches, make_photo_palette_pack
from .makeover_adapter import build_map_preview, describe_layer
from .envirostyle.context_scope import roles_from_prompt, layer_matches_scope, focus_label
from .ui_theme import qt_tokens, qss
from .i18n import tr


_CARD_STYLE = (
    'QFrame#MakeoverCard { border: 1px solid #D0D9DF; border-radius: 9px; '
    'background-color: palette(base); }'
)


def note(text, *, bold=False):
    label = QLabel(text)
    label.setWordWrap(True)
    if bold:
        f = label.font(); f.setBold(True); label.setFont(f)
    return label


class MapMakeoverDialog(QDialog):
    def __init__(self, iface, transaction, on_applied=None, parent=None, seed='', goal=None, on_next=None):
        super().__init__(parent or iface.mainWindow())
        self.iface = iface
        self.transaction = transaction
        self.on_applied = on_applied
        self.on_next = on_next   # applied: go on to Check → Publish
        self.setWindowTitle(tr('EnviroStyle Studio · Map Makeover'))
        self.setObjectName('EnviroStyleMakeover_v120')
        from qgis.PyQt.QtGui import QIcon
        from pathlib import Path
        self.setWindowIcon(QIcon(str(Path(__file__).with_name('icon.png'))))
        self.setMinimumSize(610, 485)
        self.resize(1180, 780)
        self.setModal(False)
        self._building = False
        self._preview_ready = False  # read by _choose() while the UI is being built
        self._syncing = False
        self._bundles = [None, None, None]
        self._retired = []
        self._source_layers = []
        self._layer_options = {}  # per-source enabled flag and semantic role
        self._populating_layers = False
        self._presets = []
        self._selection = 0
        self._page = 0
        self._photo_presets = None
        self._photo_path = None
        self._photo_swatches = None
        self._word_mode = False
        self._word_presets = None
        self._word_scientific = False
        self._active_scopes = None  # None means whole project; otherwise constrained
        self._source_mode = 'suggested'
        self._comparison_view = 'after'
        self._compact = False
        self._generated_prompt = ''
        self._theme_signature = None
        # Smart Makeover: the map's goal drives the suggested proposals
        self._goal = goal if goal in {g['id'] for g in GOALS} else 'generic'
        self._goal_chosen = goal is not None   # an explicit goal is never overridden
        self._goal_total = 3
        self._context_sectors = []
        self._why_open = False
        from qgis.PyQt.QtCore import QSettings
        from .catalog_sync_qgis import CatalogSyncController
        self.catalog_settings = QSettings('EnviroStyle', 'Studio')
        self.catalog_sync = CatalogSyncController(self, self._catalog_sync_finished)
        self._auto_sync_checked = False
        self._build_ui()
        try:
            screen = self.screen()
            if screen is not None:
                area = screen.availableGeometry()
                self.resize(max(self.minimumWidth(), min(1260, area.width() - 35)),
                            max(self.minimumHeight(), min(840, area.height() - 40)))
        except (AttributeError, RuntimeError):
            pass
        self.online_auto.setChecked(str(self.catalog_settings.value('catalog/auto', 'false')).lower() in ('true','1','yes'))
        self._refresh_online_status()
        if seed:
            self.hex_input.setText(seed)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.regenerate)
        self.hex_input.textChanged.connect(self._seed_changed)
        self.lock_role.currentIndexChanged.connect(self._seed_changed)
        self.collection.currentIndexChanged.connect(self._reset_page)
        self.sector.currentIndexChanged.connect(self._reset_page)
        self.prev_page.clicked.connect(self._previous_page)
        self.next_page.clicked.connect(self._next_page)
        self.photo_btn.clicked.connect(self.import_photo)
        self.save_photo_btn.clicked.connect(self.save_photo_palette)
        self.pack_btn.clicked.connect(self.import_palette_pack)
        self.online_btn.clicked.connect(self.sync_catalog)
        self.online_config.clicked.connect(self.configure_catalog)
        self.online_auto.toggled.connect(self._set_auto_sync)
        self.zoom_btn.clicked.connect(self.zoom_to_main)
        self.apply_btn.clicked.connect(self.apply_selected)
        self.undo_btn.clicked.connect(self.undo_last)
        self.include_thematic.toggled.connect(self.schedule_update)
        self.include_raster.toggled.connect(self.schedule_update)
        self.include_unknown.toggled.connect(self.schedule_update)
        self.layer_table.itemChanged.connect(self._layer_option_changed)
        self.legibility_first.toggled.connect(self._legibility_changed)
        self.accessibility_btn.clicked.connect(self.export_accessibility)
        self.vision_btn.clicked.connect(self.preview_color_vision)
        self.word_btn.clicked.connect(self.generate_from_word)
        self.word_input.returnPressed.connect(self.generate_from_word)
        self.settings_btn.clicked.connect(self.open_settings)
        self.curated_picker.currentIndexChanged.connect(self._curated_changed)
        self.curated_btn.clicked.connect(self.regenerate)
        self.photo_open_btn.clicked.connect(self.import_photo)
        self.compare_before.clicked.connect(lambda: self._show_comparison('before'))
        self.compare_after.clicked.connect(lambda: self._show_comparison('after'))
        for goal_id, button in self.goal_buttons.items():
            button.clicked.connect(lambda checked=False, g=goal_id: self._goal_switch(g))
        self.more_btn.clicked.connect(self._more_proposals)
        self.why_toggle.clicked.connect(self._toggle_why)
        for mode, button in self.source_buttons.items():
            button.clicked.connect(lambda checked=False, m=mode: self._source_switch(m))
        self._radios[0].setChecked(True)
        self.iface.mainWindow().installEventFilter(self)
        self._apply_studio_theme()
        self.word_input.textChanged.connect(self._prompt_edited)
        self._apply_lab_visibility()

    def _apply_lab_visibility(self):
        """The online catalog is a Lab (opt-in) feature."""
        from .lab import lab_enabled
        lab = lab_enabled()
        self._lab = lab
        # "Da foto" is a primary mode again; only the online catalog is Lab
        for widget in (self.online_label, self.online_auto, self.online_config, self.online_btn):
            widget.setVisible(lab)

    def _build_ui(self):
        """One visible decision: prompt -> choose palette -> before/after -> apply."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 13, 16, 12)
        layout.setSpacing(9)
        self._root_layout = layout
        header = QHBoxLayout()
        logo = QLabel()
        from qgis.PyQt.QtGui import QPixmap
        from pathlib import Path
        pm = QPixmap(str(Path(__file__).with_name('icon.png')))
        if not pm.isNull():
            logo.setPixmap(pm.scaled(35, 35, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation))
        header.addWidget(logo)
        labels = QVBoxLayout()
        labels.setSpacing(1)
        title = note(tr('Map Makeover'), bold=True)
        title.setObjectName('BigHeading')
        labels.addWidget(title)
        labels.addWidget(note(tr('Scegli una fonte, guarda Prima / Dopo, applica.')))
        header.addLayout(labels, 1)
        self.zoom_btn = QPushButton(tr('Vista corrente'))
        self.zoom_btn.setToolTip(tr('Riallinea il confronto all’estensione della mappa QGIS'))
        header.addWidget(self.zoom_btn)
        self.settings_btn = QPushButton(tr('Altre opzioni…'))
        self.settings_btn.setToolTip(tr('Palette personali, catalogo, gestione layer, verifiche accessibilità'))
        header.addWidget(self.settings_btn)
        layout.addLayout(header)

        # Exactly three entry points; advanced settings never clutter the canvas.
        starter = QFrame(self)
        starter.setObjectName('StarterCard')
        starter_layout = QVBoxLayout(starter)
        starter_layout.setContentsMargins(12, 9, 12, 10)
        starter_layout.setSpacing(8)
        starter_layout.addWidget(note(tr('Da dove partiamo?'), bold=True))
        source_row = QHBoxLayout()
        source_row.setSpacing(6)
        self.source_buttons = {}
        self.source_button_group = QButtonGroup(self)
        self.source_button_group.setExclusive(True)
        for mode,label in (('suggested','Suggerito'), ('curated','Le mie palette'),
                           ('photo','Da foto')):
            btn = QPushButton(label)
            btn.setObjectName('SourceChoice')
            btn.setCheckable(True)
            btn.setAccessibleName(f'Fonte palette: {label}')
            self.source_button_group.addButton(btn)
            self.source_buttons[mode] = btn
            source_row.addWidget(btn,1)
        self.source_buttons['suggested'].setChecked(True)
        starter_layout.addLayout(source_row)
        self.source_stack = QStackedWidget(starter)

        # 1. Context-aware suggestions from a short phrase or fixed HEX.
        suggested = QWidget()
        sugg_layout = QVBoxLayout(suggested)
        sugg_layout.setContentsMargins(0,0,0,0)
        sugg_layout.setSpacing(6)
        goal_row = QHBoxLayout()
        goal_row.setSpacing(5)
        goal_row.addWidget(QLabel(tr('Obiettivo della mappa')))
        self.goal_buttons = {}
        self.goal_button_group = QButtonGroup(self)
        self.goal_button_group.setExclusive(True)
        for item in GOALS:
            btn = QPushButton(tr(item['label']))
            btn.setObjectName('GoalChip')
            btn.setCheckable(True)
            btn.setToolTip(tr(item['description']))
            btn.setAccessibleName(tr('Obiettivo della mappa') + ': ' + tr(item['label']))
            self.goal_button_group.addButton(btn)
            self.goal_buttons[item['id']] = btn
            goal_row.addWidget(btn)
        self.goal_buttons[self._goal].setChecked(True)
        goal_row.addStretch(1)
        self.more_btn = QPushButton(tr('Altre 3 proposte'))
        self.more_btn.setToolTip(tr('Altre palette per lo stesso obiettivo'))
        self.more_btn.setEnabled(False)
        goal_row.addWidget(self.more_btn)
        sugg_layout.addLayout(goal_row)
        prompt_row = QHBoxLayout()
        self.word_input = QLineEdit()
        self.word_input.setAccessibleName(tr('Descrivi la tua mappa'))
        self.word_input.setPlaceholderText(tr('Es. fiumi naturali, edifici moderni, parchi…'))
        self.word_input.setMinimumHeight(34)
        prompt_row.addWidget(self.word_input,1)
        self.word_btn = QPushButton(tr('Genera'))
        self.word_btn.setObjectName('PrimaryButton')
        self.word_btn.setMinimumHeight(34)
        prompt_row.addWidget(self.word_btn)
        sugg_layout.addLayout(prompt_row)
        lock_row = QHBoxLayout()
        lock_row.addWidget(QLabel(tr('HEX da mantenere (facoltativo)')))
        self.hex_input = QLineEdit()
        self.hex_input.setPlaceholderText(tr('#63A8A6'))
        self.hex_input.setMaximumWidth(105)
        self.hex_input.setAccessibleName(tr('Colore HEX bloccato'))
        lock_row.addWidget(self.hex_input)
        self.lock_role = QComboBox()
        self._restore_lock_roles()
        lock_row.addWidget(self.lock_role)
        lock_row.addStretch(1)
        self.scope_note = note(tr('Intero progetto'))
        self.scope_note.setObjectName('Muted')
        lock_row.addWidget(self.scope_note)
        sugg_layout.addLayout(lock_row)
        self.source_stack.addWidget(suggested)

        # 2. Curated palettes, as actually studied and stored in the vocabulary.
        curated = QWidget()
        curated_layout = QHBoxLayout(curated)
        curated_layout.setContentsMargins(0,0,0,0)
        curated_layout.setSpacing(8)
        self.curated_picker = QComboBox()
        self.curated_picker.setAccessibleName(tr('Palette cartografiche del vocabolario'))
        for entry in list_design_palettes():
            sectors = ', '.join(entry.get('sectors',[])[:2]).replace('_',' ')
            self.curated_picker.addItem(entry['name'] + (' · ' + sectors if sectors else ''), entry['id'])
        curated_layout.addWidget(self.curated_picker,1)
        self.curated_btn = QPushButton(tr('Anteprima'))
        self.curated_btn.setMinimumHeight(34)
        curated_layout.addWidget(self.curated_btn)
        self.source_stack.addWidget(curated)

        # 3. Local image extraction: never uploads the photo.
        photo = QWidget()
        photo_layout = QHBoxLayout(photo)
        photo_layout.setContentsMargins(0,0,0,0)
        photo_layout.setSpacing(8)
        self.photo_open_btn = QPushButton(tr('Scegli una foto…'))
        self.photo_open_btn.setMinimumHeight(34)
        photo_layout.addWidget(self.photo_open_btn)
        self.photo_summary = note(tr('5 colori estratti sul computer · Nessun caricamento online'))
        self.photo_summary.setObjectName('Muted')
        photo_layout.addWidget(self.photo_summary,1)
        self.source_stack.addWidget(photo)
        starter_layout.addWidget(self.source_stack)
        layout.addWidget(starter)

        self.summary = note(tr('Riconoscimento dei layer…'))
        self.summary.setObjectName('SummaryText')
        layout.addWidget(self.summary)

        # Only three small style choices. No redundant preview maps inside cards.
        choices = QHBoxLayout()
        choices.setSpacing(8)
        self._radio_group = QButtonGroup(self)
        self._radio_group.setExclusive(True)
        self._radios = []; self._frames = []; self._labels = []
        self._chips = []; self._counts = []
        self._canvases = []; self._pan_tools = []
        self._before_buttons = []  # retained only for old external callers
        for i in range(3):
            frame = QFrame()
            frame.setObjectName('MakeoverCard')
            frame.setAccessibleName(tr('Proposta {n}').format(n=i+1))
            self._frames.append(frame)
            col = QVBoxLayout(frame)
            col.setContentsMargins(10,8,10,8)
            col.setSpacing(4)
            radio = QRadioButton(tr('Proposta {n}').format(n=i+1))
            radio.setObjectName('CardTitle')
            radio.toggled.connect(lambda checked,k=i:self._choose(k) if checked else None)
            self._radio_group.addButton(radio,i)
            self._radios.append(radio)
            col.addWidget(radio)
            desc=note('')
            desc.setObjectName('Muted')
            desc.setMaximumHeight(28)
            self._labels.append(desc)
            col.addWidget(desc)
            swatch_row=QHBoxLayout()
            swatch_row.setSpacing(2)
            swatches=[]
            for _ in range(5):
                chip=QLabel('')
                chip.setFixedHeight(15)
                chip.setAccessibleName(tr('Campione cromatico'))
                swatch_row.addWidget(chip,1)
                swatches.append(chip)
            self._chips.append(swatches)
            col.addLayout(swatch_row)
            count=note('')
            count.hide()
            self._counts.append(count)
            choices.addWidget(frame,1)
        layout.addLayout(choices)

        # Why this proposal: goal, provenance, contrast and what stays untouched.
        self.why_card = QFrame(self)
        self.why_card.setObjectName('WhyCard')
        why_layout = QVBoxLayout(self.why_card)
        why_layout.setContentsMargins(10, 6, 10, 6)
        why_layout.setSpacing(3)
        why_head = QHBoxLayout()
        self.why_status = note('', bold=True)
        why_head.addWidget(self.why_status)
        self.why_summary = note('')
        self.why_summary.setObjectName('Muted')
        why_head.addWidget(self.why_summary, 1)
        self.why_toggle = QPushButton(tr('Perché questa proposta?'))
        self.why_toggle.setObjectName('SecondaryAction')
        self.why_toggle.setCheckable(True)
        why_head.addWidget(self.why_toggle)
        why_layout.addLayout(why_head)
        self.why_details = note('')
        self.why_details.setTextFormat(Qt.TextFormat.PlainText)
        self.why_details.hide()
        why_layout.addWidget(self.why_details)
        self.why_card.hide()
        layout.addWidget(self.why_card)

        # Side-by-side on desktop; one full-width canvas with BEFORE/AFTER toggle
        # on smaller screens. Same real layers and synchronized extents.
        self.compare_strip = QWidget(self)
        compare_actions = QHBoxLayout(self.compare_strip)
        compare_actions.setContentsMargins(0,0,0,0)
        compare_actions.addWidget(note(tr('Confronto'),bold=True))
        self.compare_before = QPushButton(tr('Prima'))
        self.compare_after = QPushButton(tr('Dopo'))
        self.compare_before.setCheckable(True)
        self.compare_after.setCheckable(True)
        self.compare_after.setChecked(True)
        compare_actions.addStretch(1)
        compare_actions.addWidget(self.compare_before)
        compare_actions.addWidget(self.compare_after)
        self.compare_strip.hide()
        layout.addWidget(self.compare_strip)
        self.maps_widget = QWidget(self)
        maps = QHBoxLayout(self.maps_widget)
        maps.setContentsMargins(0,0,0,0)
        maps.setSpacing(9)
        self.original_panel = QWidget(self.maps_widget)
        original_wrap = QVBoxLayout(self.original_panel)
        original_wrap.setContentsMargins(0,0,0,0)
        original_wrap.setSpacing(4)
        label_original = note(tr('PRIMA · Originale'), bold=True)
        label_original.setObjectName('SectionLabel')
        original_wrap.addWidget(label_original)
        self._original_canvas = QgsMapCanvas(self)
        self._original_canvas.setProject(QgsProject.instance())
        original_pan = QgsMapToolPan(self._original_canvas)
        self._original_canvas.setMapTool(original_pan)
        self._original_canvas.extentsChanged.connect(lambda:self._sync_zoom(-1))
        self._pan_tools.append(original_pan)
        self._original_canvas.setMinimumHeight(185)
        original_wrap.addWidget(self._original_canvas,1)
        maps.addWidget(self.original_panel,1)

        self.proposal_panel = QWidget(self.maps_widget)
        proposal_wrap = QVBoxLayout(self.proposal_panel)
        proposal_wrap.setContentsMargins(0,0,0,0)
        proposal_wrap.setSpacing(4)
        proposal_wrap.addWidget(note(tr('DOPO · Proposta'),bold=True))
        self._proposed_stack = QStackedWidget(self)
        for i in range(3):
            canvas=QgsMapCanvas(self._proposed_stack)
            canvas.setProject(QgsProject.instance())
            pan=QgsMapToolPan(canvas)
            canvas.setMapTool(pan)
            self._pan_tools.append(pan)
            canvas.extentsChanged.connect(lambda k=i:self._sync_zoom(k))
            self._canvases.append(canvas)
            self._proposed_stack.addWidget(canvas)
        self._proposed_stack.setMinimumHeight(185)
        proposal_wrap.addWidget(self._proposed_stack,1)
        maps.addWidget(self.proposal_panel,1)
        layout.addWidget(self.maps_widget,1)

        # All existing expert features live in a separate, theme-aware dialog.
        self.settings_dialog = QDialog(self)
        self.settings_dialog.setObjectName('EnviroStyleMakeover_v120')
        self.settings_dialog.setWindowTitle(tr('EnviroStyle · Impostazioni avanzate'))
        self.settings_dialog.resize(880, 610)
        settings_layout = QVBoxLayout(self.settings_dialog)
        self.advanced_panel = QScrollArea(self.settings_dialog)
        self.advanced_panel.setWidgetResizable(True)
        self.advanced_panel.setFrameShape(QFrame.Shape.NoFrame)
        expert_widget = QWidget()
        expert = QVBoxLayout(expert_widget)
        expert.setContentsMargins(12,10,12,12)
        expert.setSpacing(9)
        expert.addWidget(note(tr('Personalizzazione dei layer e libreria palette'),bold=True))
        palettes=QHBoxLayout()
        palettes.addWidget(note(tr('Collezione')))
        self.collection=QComboBox()
        for key,name in list_palette_collections().items():
            self.collection.addItem(name,key)
        self.collection.addItem(tr('Da foto · Personalizzata'),'photo')
        palettes.addWidget(self.collection,1)
        palettes.addWidget(note(tr('Settore')))
        self.sector=QComboBox()
        self.sector.addItem(tr('Tutti'),'all')
        for sector in list_sectors():
            self.sector.addItem(sector.replace('_',' ').title(),sector)
        palettes.addWidget(self.sector,1)
        expert.addLayout(palettes)
        catalog_row=QHBoxLayout()
        self.collection_note=note(tr('Palette editoriali per settori diversi, con valori scientifici protetti.'))
        self.collection_note.setObjectName('Muted')
        catalog_row.addWidget(self.collection_note,1)
        self.prev_page=QPushButton(tr('‹'))
        self.next_page=QPushButton(tr('›'))
        self.page_label=note(tr('1 / 1'))
        catalog_row.addWidget(self.prev_page)
        catalog_row.addWidget(self.page_label)
        catalog_row.addWidget(self.next_page)
        self.photo_btn=QPushButton(tr('Da foto'))
        self.pack_btn=QPushButton(tr('Importa JSON'))
        self.save_photo_btn=QPushButton(tr('Salva foto palette'))
        self.save_photo_btn.setEnabled(False)
        for btn in (self.photo_btn,self.pack_btn,self.save_photo_btn):
            catalog_row.addWidget(btn)
        expert.addLayout(catalog_row)

        opts=QHBoxLayout()
        self.include_thematic=QCheckBox(tr('Ricolora classi e regole'))
        self.include_thematic.setChecked(True)
        self.include_thematic.setToolTip(tr('Mantiene invariati valori, soglie, filtri ed etichette.'))
        self.include_raster=QCheckBox(tr('Raster tematici'))
        self.include_raster.setChecked(True)
        self.include_raster.setToolTip(tr('Pseudocolore, categorie e grigio locale; ortofoto e WMS restano invariati.'))
        self.include_unknown=QCheckBox(tr('Layer senza nome riconosciuto'))
        self.include_unknown.setChecked(True)
        self.include_unknown.setToolTip(tr('Assegna un ruolo cromatico modificabile, senza cambiare dati.'))
        self.auto_symbols=QCheckBox(tr('Simbologia automatica dai dati'))
        self.auto_symbols.setChecked(True)
        self.auto_symbols.setToolTip(tr('Strade per tipo e categorie riconosciute ricevono subito i colori della palette.'))
        self.auto_symbols.toggled.connect(self.schedule_update)
        self.legibility_first=QCheckBox(tr('Priorita leggibilita'))
        self.legibility_first.setChecked(True)
        for control in (self.auto_symbols,self.include_thematic,self.include_raster,self.include_unknown,self.legibility_first):
            opts.addWidget(control)
        opts.addStretch(1)
        expert.addLayout(opts)
        expert.addWidget(note(tr('LAYER DEL PROGETTO  ·  Disattiva o cambia il ruolo cromatico senza toccare i dati.'),bold=True))
        self.layer_table=QTreeWidget()
        self.layer_table.setColumnCount(3)
        self.layer_table.setHeaderLabels(['Layer','Stato previsto','Ruolo / scelta'])
        self.layer_table.setRootIsDecorated(False)
        self.layer_table.setAlternatingRowColors(False)
        self.layer_table.setMinimumHeight(110)
        expert.addWidget(self.layer_table)
        self.details=QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setMaximumHeight(100)
        expert.addWidget(self.details)
        sync=QHBoxLayout()
        self.online_label=note(tr('Catalogo: locale'))
        sync.addWidget(self.online_label,1)
        self.online_auto=QCheckBox(tr('Sincronizza automaticamente'))
        sync.addWidget(self.online_auto)
        self.online_config=QPushButton(tr('Fonte...'))
        self.online_btn=QPushButton(tr('Aggiorna catalogo'))
        self.accessibility_btn=QPushButton(tr('Accessibility Passport'))
        self.vision_btn=QPushButton(tr('Simula visione'))
        for btn in (self.online_config,self.online_btn,self.accessibility_btn,self.vision_btn):
            sync.addWidget(btn)
        expert.addLayout(sync)

        self.advanced_panel.setWidget(expert_widget)
        settings_layout.addWidget(self.advanced_panel,1)
        close_settings=QPushButton(tr('Chiudi'))
        close_settings.clicked.connect(self.settings_dialog.hide)
        settings_layout.addWidget(close_settings)

        footer = QHBoxLayout()
        self.status = note(tr('Anteprima in preparazione…'))
        self.status.setObjectName('Muted')
        footer.addWidget(self.status,1)
        self.undo_btn = QPushButton(tr('Annulla ultimo makeover'))
        self.undo_btn.setEnabled(self.transaction.can_undo)
        footer.addWidget(self.undo_btn)
        self.next_btn = QPushButton(tr('Controlla e pubblica →'))
        self.next_btn.setToolTip(tr('Controllo completo della mappa, poi il Publication Kit'))
        self.next_btn.hide()
        self.next_btn.clicked.connect(self._go_next)
        footer.addWidget(self.next_btn)
        self.apply_btn=QPushButton(tr('Applica alla mappa'))
        self.apply_btn.setObjectName('PrimaryButton')
        self.apply_btn.setMinimumWidth(170)
        self.apply_btn.setMinimumHeight(39)
        self.apply_btn.setEnabled(False)
        footer.addWidget(self.apply_btn)
        layout.addLayout(footer)

    def _source_switch(self, mode):
        """One visible mode, with no silent edits to map layers."""
        if mode not in ('suggested','curated','photo'):
            return
        self._source_mode = mode
        self.source_stack.setCurrentIndex({'suggested':0,'curated':1,'photo':2}[mode])
        self.source_buttons[mode].setChecked(True)
        self._preview_ready = False
        self.apply_btn.setEnabled(False)
        self._word_mode = False
        self._word_presets = None
        self._word_scientific = False
        self._active_scopes = None
        self.scope_note.setText(tr('Intero progetto'))
        if mode == 'suggested':
            # Always return to the three automatic candidates, never a stale photo.
            self.collection.blockSignals(True)
            ix = self.collection.findData('original')
            if ix >= 0: self.collection.setCurrentIndex(ix)
            self.collection.blockSignals(False)
            if self.word_input.text().strip():
                self.generate_from_word()
            else:
                self.regenerate()
        elif mode == 'photo' and self._photo_presets is None:
            for card in self._frames: card.hide()
            for canvas in self._canvases:
                canvas.setLayers([])
            self._proposed_stack.setEnabled(False)
            self.status.setText(tr('Scegli una foto per vedere il makeover in anteprima.'))
        else:
            self.regenerate()

    def _curated_changed(self, *_):
        if self._source_mode == 'curated':
            self.regenerate()

    def _curated_preset(self):
        """Use exactly the authored palette roles; no invented recoloring."""
        palette_id = self.curated_picker.currentData()
        if not palette_id:
            return []
        item = get_design_palette(palette_id)
        roles = dict(item['map_roles'])
        return [{'id': item['id'], 'name': item['name'],
                 'subtitle': item.get('use','Palette del vocabolario EnviroStyle'),
                 'theme': 'muted_earth',
                 'water_scheme': item.get('water_scheme','adriatic'),
                 'colors': roles,
                 'swatches': [s['hex'] for s in item['swatches']],
                 'vocabulary_id': item['id'],
                 'categories': list(item.get('categories') or []),
                 'design_only': True,
                 'warnings': ['Palette editoriale: l’accessibilita della mappa va verificata.']}]

    def _show_comparison(self, side):
        self._comparison_view = side
        self._adapt_layout()

    def _adapt_layout(self):
        """Fit even smaller QGIS laptop viewports without clipping controls."""
        if not hasattr(self,'original_panel'):
            return
        compact = self.width() < 980
        if getattr(self,'_adapting',False):
            return
        self._adapting = True
        self._compact = compact
        self.compare_strip.setVisible(compact)
        self.compare_before.setChecked(compact and self._comparison_view=='before')
        self.compare_after.setChecked(compact and self._comparison_view=='after')
        self.original_panel.setVisible(not compact or self._comparison_view=='before')
        self.proposal_panel.setVisible(not compact or self._comparison_view=='after')
        for label in self._labels:
            label.setVisible(not compact)
        self._root_layout.setContentsMargins(10 if compact else 16,
            9 if compact else 13, 10 if compact else 16, 8 if compact else 12)
        self._original_canvas.setMinimumHeight(175 if compact else 200)
        self._proposed_stack.setMinimumHeight(175 if compact else 200)
        self._adapting = False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._adapt_layout()

    def _apply_studio_theme(self):
        """Use exactly QGIS' current Qt palette, including dark-mode transitions."""
        tokens = qt_tokens(self.iface.mainWindow())
        signature = tuple(sorted(tokens.items()))
        if signature == self._theme_signature:
            return
        self._theme_signature = signature
        self.setStyleSheet(qss(tokens))
        self.settings_dialog.setStyleSheet(qss(tokens))

    def eventFilter(self, watched, event):
        if watched is self.iface.mainWindow() and event.type() in (
                QEvent.Type.PaletteChange,QEvent.Type.ApplicationPaletteChange,
                QEvent.Type.StyleChange):
            QTimer.singleShot(0,self._apply_studio_theme)
        return super().eventFilter(watched,event)

    def open_settings(self):
        self._apply_studio_theme()
        self.settings_dialog.show()
        self.settings_dialog.raise_()

    def _prompt_edited(self, *_):
        # Never apply the old proposal after the user edits its prompt.
        if self._source_mode != 'suggested':
            return
        self._preview_ready = False
        self.apply_btn.setEnabled(False)
        scope = roles_from_prompt(self.word_input.text())
        self.scope_note.setText(focus_label(scope))
        self.status.setText(tr('Premi Genera per aggiornare Prima/Dopo.'))

    def _constrain_lock_role(self, scopes):
        self.lock_role.blockSignals(True)
        current = self.lock_role.currentData()
        self.lock_role.clear()
        items = [('Acque','water'),('Edifici','built'),('Aree verdi','green')]
        eligible = not scopes or bool(scopes.intersection({'water','built','green'}))
        if scopes and eligible:
            items = [(title,role) for title,role in items if role in scopes]
        self.hex_input.setEnabled(eligible)
        self.lock_role.setEnabled(eligible)
        for title, role in items:
            self.lock_role.addItem(title,role)
        at = self.lock_role.findData(current)
        self.lock_role.setCurrentIndex(at if at >= 0 else 0)
        self.lock_role.blockSignals(False)

    def _restore_lock_roles(self):
        """All five roles can be locked again, e.g. after a description narrowed them."""
        self.lock_role.blockSignals(True)
        current = self.lock_role.currentData()
        self.lock_role.clear()
        for name, role in [('Acque','water'),('Edifici','built'),('Aree verdi','green'),
                           ('Viabilità','roads'),('Accento','accent')]:
            self.lock_role.addItem(tr(name), role)
        at = self.lock_role.findData(current)
        self.lock_role.setCurrentIndex(at if at >= 0 else 0)
        self.lock_role.setEnabled(True)
        self.hex_input.setEnabled(True)
        self.lock_role.blockSignals(False)

    def _refresh_layer_table(self, visible, plans):
        """Per-layer opt-outs and semantic overrides. No live-layer edits."""
        self._populating_layers=True
        try:
            self.layer_table.clear()
            eligible={p['id']:p for p in plans['eligible']}
            skipped={p['id']:p for p in plans['skipped']}
            active_ids=set()
            for layer in visible:
                lid=layer.id()
                active_ids.add(lid)
                plan=eligible.get(lid)
                choice=self._layer_options.get(lid,{})
                excluded = (plan is not None and not layer_matches_scope(
                    describe_layer(layer),self._active_scopes,choice.get('role')))
                if excluded:
                    plan = None
                row=QTreeWidgetItem([layer.name(),
                    'Da ricolorare' if plan else ('Fuori dall’ambito' if excluded else skipped.get(lid,{}).get('reason','Non supportato')),
                    '' if plan else 'Invariato'])
                row.setData(0,Qt.ItemDataRole.UserRole,lid)
                row.setToolTip(1,plan['reason'] if plan else skipped.get(lid,{}).get('reason',''))
                row.setFlags(row.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                row.setCheckState(0,Qt.CheckState.Checked if (plan and choice.get('enabled',True)) else Qt.CheckState.Unchecked)
                if not plan:
                    row.setFlags(row.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                self.layer_table.addTopLevelItem(row)
                if plan and plan['mode'] in ('generic','water_gradient','greenspace','buildings','water_flat','transport','site'):
                    chooser=QComboBox()
                    chooser.addItem(tr('Automatico'),'auto')
                    for role,label in [('water','Acqua'),('green','Verde'),('built','Edifici'),('roads','Viabilita'),('accent','Accento')]:
                        chooser.addItem(label,role)
                    role=choice.get('role','auto')
                    chooser.setCurrentIndex(max(0,chooser.findData(role)))
                    chooser.currentIndexChanged.connect(lambda _, x=chooser, key=lid:self._layer_role_changed(key,x.currentData()))
                    self.layer_table.setItemWidget(row,2,chooser)
            self._layer_options={lid:opt for lid,opt in self._layer_options.items() if lid in active_ids}
            for i,width in enumerate((290,280,140)):
                self.layer_table.setColumnWidth(i,width)
        finally:
            self._populating_layers=False

    def _layer_option_changed(self,item,col):
        if self._building or self._populating_layers or col != 0:return
        lid=item.data(0,Qt.ItemDataRole.UserRole)
        if not lid:return
        self._layer_options.setdefault(lid,{})['enabled']=(item.checkState(0)==Qt.CheckState.Checked)
        self.schedule_update()

    def _layer_role_changed(self,lid,role):
        if self._building or self._populating_layers:return
        opt=self._layer_options.setdefault(lid,{})
        if role and role!='auto': opt['role']=role
        else: opt.pop('role',None)
        self.schedule_update()


    def showEvent(self, event):
        super().showEvent(event)
        self._adapt_layout()
        QTimer.singleShot(0, self.regenerate)
        if not self._auto_sync_checked:
            self._auto_sync_checked = True
            QTimer.singleShot(650, self._maybe_auto_sync)

    def _reset_page(self, *_):
        self._page = 0
        self._word_mode = False
        self._word_presets = None
        self._word_scientific = False
        self.schedule_update()

    def generate_from_word(self, *_):
        """One descriptive phrase -> three map previews, no source changes."""
        if self._source_mode != 'suggested':
            return
        from .envirostyle.intelligence import compose_three
        prompt = self.word_input.text().strip()
        try:
            pending_scope = roles_from_prompt(prompt)
            # Never silently interpret a road or study-site HEX as a building colour.
            hex_lock = (self._current_seed() if not pending_scope or
                        pending_scope.intersection({'water','built','green'}) else None)
            plan = compose_three(prompt, locked_hex=hex_lock,
                legibility_first=self.legibility_first.isChecked())
            semantic = plan['semantic']
            self._active_scopes = pending_scope
            self._constrain_lock_role(self._active_scopes)
            self.scope_note.setText(focus_label(self._active_scopes))
            self._generated_prompt = prompt
            self._word_scientific = bool(semantic['scientific'])
            if self._word_scientific:
                self.include_thematic.setChecked(False)
            self._word_presets = []
            for suggestion in plan['proposals']:
                self._word_presets.append({
                    'id': suggestion['id'], 'name': suggestion['name'],
                    'subtitle': (semantic['intent'].replace('_',' ').title() + ' | ' +
                        ('SCIENTIFIC REVIEW REQUIRED' if self._word_scientific else 'Auto palette proposal')),
                    'theme':'muted_earth', 'water_scheme':'adriatic',
                    'colors':dict(suggestion['colors']),
                    'warnings':list(suggestion['warnings']),
                    'semantic':semantic,
                    **({'swatches': list(suggestion['swatches'])} if suggestion.get('swatches') else {}),
                })
            self._word_mode = True
            self._page = 0
            self.regenerate()
            if self._word_scientific:
                self.status.setText(tr('Dati quantitativi: le rampe sono solo proposte grafiche. Classi e soglie protette.'))
        except (ValueError, KeyError) as exc:
            self._word_mode = False
            self._word_presets = None
            self._generated_prompt = ''
            self._preview_ready = False
            self.apply_btn.setEnabled(False)
            self.status.setText(tr('Descrizione da rivedere: ') + str(exc))

    def preview_color_vision(self, *_):
        try:
            from .vision_preview_qgis import VisionPreviewDialog
            current = self._canvases[self._selection]
            self._vision_dialog = VisionPreviewDialog(current, self)
            self._vision_dialog.exec()
        except Exception as exc:
            QMessageBox.warning(self, tr('Anteprima visiva'), str(exc))

    def _previous_page(self, *_):
        self._page = max(0, self._page-1)
        self.regenerate()

    def _next_page(self, *_):
        self._page += 1
        self.regenerate()

    def import_photo(self, *_):
        """Photo input is processed locally with QImage. No online requests."""
        from qgis.PyQt.QtGui import QImage
        from qgis.PyQt.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(self, 'Scegli una foto', '',
                   'Immagini (*.jpg *.jpeg *.png *.bmp *.webp)')
        if not path:
            return
        image = QImage(path)
        if image.isNull():
            QMessageBox.warning(self, tr('Immagine non leggibile'), tr('Formato non supportato oppure file danneggiato.'))
            return
        image = image.scaledToWidth(min(128, image.width()))
        pixels = [tuple(image.pixelColor(x,y).getRgb()[:3])
                  for y in range(0,image.height(),2) for x in range(0,image.width(),2)]
        try:
            swatches = extract_photo_palette_pixels(pixels, 5)
            self._photo_presets = photo_presets_from_swatches(swatches)
            self._photo_swatches = swatches
            self.save_photo_btn.setEnabled(True)
        except ValueError as exc:
            QMessageBox.warning(self, tr('Foto non utilizzabile'), str(exc))
            return
        self._photo_path = path
        self.photo_summary.setText(tr('Foto: ') + __import__('pathlib').Path(path).name)
        self._source_mode = 'photo'
        self.source_buttons['photo'].setChecked(True)
        self.source_stack.setCurrentIndex(2)
        self._active_scopes = None
        self._generated_prompt = self.word_input.text().strip()
        self.collection.setCurrentIndex(self.collection.findData('photo'))
        self._page = 0
        self.regenerate()
        self.status.setText(tr('Cinque colori estratti dalla foto locale. Confronta tre stili prima di applicare.'))

    def save_photo_palette(self, *_):
        if not self._photo_swatches:
            return
        from qgis.PyQt.QtWidgets import QFileDialog
        from pathlib import Path
        import json
        path, _ = QFileDialog.getSaveFileName(self, 'Salva palette estratta',
                'envirostyle_photo_palette.json', 'Vocabolario EnviroStyle (*.json)')
        if not path:
            return
        pack = make_photo_palette_pack(self._photo_swatches)
        Path(path).write_text(json.dumps(pack,ensure_ascii=False,indent=2),encoding='utf-8')
        self.status.setText(tr('Palette fotografica salvata come JSON. Puoi importarla nel vocabolario in qualsiasi momento.'))

    def import_palette_pack(self, *_):
        from qgis.PyQt.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(self, 'Importa pacchetto di palette', '',
                   'Vocabolario EnviroStyle (*.json)')
        if not path:
            return
        try:
            result = import_palette_pack(path)
        except (ValueError, KeyError, OSError) as exc:
            QMessageBox.warning(self, tr('Importazione non riuscita'), str(exc))
            return
        self._refresh_catalog_selectors()
        self.status.setText(f'{result["added"]} nuove palette importate. Totale disponibile: {result["total"]}.')


    def _refresh_catalog_selectors(self):
        previous = self.collection.currentData()
        prior_sector = self.sector.currentData()
        self.collection.blockSignals(True)
        self.collection.clear()
        for key, name in list_palette_collections().items():
            self.collection.addItem(name, key)
        if getattr(self, '_lab', True):
            self.collection.addItem(tr('Da foto - Colori personalizzati'), 'photo')
        self.collection.setCurrentIndex(max(0, self.collection.findData(previous)))
        self.collection.blockSignals(False)
        self.sector.blockSignals(True)
        self.sector.clear()
        self.sector.addItem(tr('Tutti i settori'), 'all')
        for sector in list_sectors():
            self.sector.addItem(sector.replace('_', ' ').title(), sector)
        self.sector.setCurrentIndex(max(0, self.sector.findData(prior_sector)))
        self.sector.blockSignals(False)
        # Refresh the short curated list too after JSON imports/cloud updates.
        old_palette = self.curated_picker.currentData()
        self.curated_picker.blockSignals(True)
        self.curated_picker.clear()
        for entry in list_design_palettes():
            sectors = ', '.join(entry.get('sectors',[])[:2]).replace('_',' ')
            self.curated_picker.addItem(entry['name'] + (' · ' + sectors if sectors else ''),entry['id'])
        self.curated_picker.setCurrentIndex(max(0,self.curated_picker.findData(old_palette)))
        self.curated_picker.blockSignals(False)
        self._reset_page()

    def _catalog_url(self):
        from pathlib import Path
        import json
        configured = str(self.catalog_settings.value('catalog/manifest_url', '') or '').strip()
        if configured:
            return configured
        try:
            doc = json.loads(Path(__file__).with_name('catalog_config.json').read_text(encoding='utf-8'))
            return str(doc.get('manifest_url', '')).strip()
        except (ValueError, OSError):
            return ''

    def _refresh_online_status(self):
        from .envirostyle.cloud_catalog import get_official_state
        state = get_official_state()
        if state['valid']:
            self.online_label.setText('Catalogo ufficiale in cache: v{version} ({count} palette)'.format(**state))
        else:
            self.online_label.setText(tr('Catalogo incluso offline - fonte online non ancora configurata')
                if not self._catalog_url() else 'Catalogo incluso offline - aggiornamento disponibile')
        self.online_btn.setEnabled(not self.catalog_sync.busy)

    def configure_catalog(self, *_):
        from qgis.PyQt.QtWidgets import QInputDialog
        from .envirostyle.cloud_catalog import validated_https_url
        text, ok = QInputDialog.getText(self, 'Fonte catalogo EnviroStyle',
            'URL HTTPS del manifest.json pubblicato sul repository:', text=self._catalog_url())
        if not ok:
            return
        text = str(text).strip()
        if text:
            try:
                validated_https_url(text)
            except ValueError as exc:
                QMessageBox.warning(self, tr('URL non valido'), str(exc))
                return
        self.catalog_settings.setValue('catalog/manifest_url', text)
        self._refresh_online_status()
        self.status.setText(tr('Fonte catalogo aggiornata. Premi Aggiorna catalogo per scaricarlo.') if text
            else 'Sincronizzazione online disattivata: catalogo locale sempre disponibile.')

    def _set_auto_sync(self, checked):
        self.catalog_settings.setValue('catalog/auto', bool(checked))
        if checked and not self._catalog_url():
            self.status.setText(tr('Per attivare la sincronizzazione, configura prima la fonte HTTPS.'))

    def _maybe_auto_sync(self):
        import time
        if not getattr(self, '_lab', False) or not self.online_auto.isChecked() or not self._catalog_url():
            return
        last = float(self.catalog_settings.value('catalog/last_attempt', 0) or 0)
        if time.time() - last >= 86400:
            self.sync_catalog()

    def sync_catalog(self, *_):
        import time
        url = self._catalog_url()
        if not url:
            self.status.setText(tr('Nessuna fonte ufficiale configurata: impostala con Fonte...'))
            return
        self.catalog_settings.setValue('catalog/last_attempt', time.time())
        self.status.setText(tr('Controllo del catalogo HTTPS in corso...'))
        if self.catalog_sync.start(url):
            self.online_btn.setEnabled(False)

    def _catalog_sync_finished(self, success, message):
        self.online_btn.setEnabled(True)
        self.status.setText(message if success else 'Aggiornamento non applicato: '+message)
        self._refresh_online_status()
        if success:
            self._refresh_catalog_selectors()

    def _legibility_changed(self, *_):
        if self._word_mode and self.word_input.text().strip():
            self.generate_from_word()
        else:
            self.schedule_update()

    def _seed_changed(self, *_):
        if self._word_mode and self.word_input.text().strip():
            self.generate_from_word()
        else:
            self.schedule_update()

    def schedule_update(self, *_):
        self.apply_btn.setEnabled(False)
        self.status.setText(tr('Ricalcolo anteprime...'))
        if hasattr(self, '_timer'):
            self._timer.start(360)

    def _choose(self, i):
        self._selection = i
        bundle = self._bundles[i]
        self.apply_btn.setEnabled(self._preview_ready and bundle is not None and bundle.count > 0
            and self.word_input.text().strip() == self._generated_prompt)
        self._proposed_stack.setCurrentIndex(i)
        # Align the proposed map with the original after changing the theme.
        if not self._building and self._source_layers:
            self._sync_zoom(-1)
        for k,frame in enumerate(self._frames):
            frame.setProperty('selected','true' if i==k else 'false')
            frame.style().unpolish(frame)
            frame.style().polish(frame)
        if not self._building:
            self._refresh_why()

    # ------------------------------------------------------------ Smart Makeover
    def _suggest_goal_once(self):
        """Preselect the goal the project's layers point to, until the user picks one."""
        if self._goal_chosen:
            return
        self._goal_chosen = True
        try:
            from .envirostyle.intelligence import analyze_context
            layers = [lyr for lyr in self.iface.mapCanvas().layers() if lyr.isValid()]
            context = analyze_context([describe_layer(lyr) for lyr in layers])
            sectors = [row['sector'] for row in context['layers']]   # one per layer
        except Exception:   # a suggestion must never block the dialog
            return
        self._goal = suggest_goal(sectors)
        self.goal_buttons[self._goal].setChecked(True)

    def _goal_switch(self, goal_id):
        """A goal replaces a description: three new proposals, nothing applied."""
        self._goal_chosen = True
        self._goal = goal_id
        self.goal_buttons[goal_id].setChecked(True)
        self._page = 0
        self._selection = 0
        self._word_mode = False
        self._word_presets = None
        self._word_scientific = False
        self._active_scopes = None
        self.scope_note.setText(tr('Intero progetto'))
        self._restore_lock_roles()
        self.word_input.blockSignals(True)
        self.word_input.clear()
        self.word_input.blockSignals(False)
        self._generated_prompt = ''
        self.collection.blockSignals(True)
        at = self.collection.findData('original')
        if at >= 0:
            self.collection.setCurrentIndex(at)
        self.collection.blockSignals(False)
        self.schedule_update()

    def _more_proposals(self, *_):
        pages = max(1, (self._goal_total + 2) // 3)
        self._page = (self._page + 1) % pages
        self._selection = 0
        self.regenerate()

    def _toggle_why(self, checked):
        self._why_open = bool(checked)
        self.why_details.setVisible(self._why_open)

    def _refresh_why(self):
        """Explain the selected proposal; hidden when there is nothing to explain."""
        preset = self._presets[self._selection] if 0 <= self._selection < len(self._presets) else None
        if not preset or not self._preview_ready and not self._building:
            self.why_card.hide()
            return
        try:
            why = explain_proposal(preset, preset.get('goal', 'generic'), self._context_sectors, tr)
        except (ValueError, KeyError):
            self.why_card.hide()
            return
        lines = format_lines(why, tr)
        ok = why['status'] == 'ok'
        self.why_status.setText(('✓ ' + tr('Pronta')) if ok else ('! ' + tr('Da rivedere')))
        contrast = next((line for (template, _p), line in zip(why['lines'], lines)
                         if template.startswith('Contrasto')), '')
        self.why_summary.setText(lines[0] + ('  ·  ' + contrast if contrast else ''))
        self.why_details.setText('\n'.join('• ' + line for line in lines[1:]))
        self.why_details.setVisible(self._why_open)
        self.why_toggle.setChecked(self._why_open)
        self.why_card.show()

    def toggle_details(self, checked):
        if checked:
            self.open_settings()
        else:
            self.settings_dialog.hide()

    def _current_seed(self):
        value = self.hex_input.text().strip() if self.hex_input.isEnabled() else ''
        if not value:
            self.hex_input.setStyleSheet('')
            return None
        try:
            value = clean_hex(value)
            self.hex_input.setStyleSheet('')
            return value
        except ValueError:
            self.hex_input.setStyleSheet('border: 1px solid #B24B4B;')
            raise

    def regenerate(self):
        self._preview_ready = False
        self._timer.stop()
        self.apply_btn.setEnabled(False)
        self.why_card.hide()
        try:
            seed = self._current_seed() if self._source_mode == 'suggested' else None
            group = self.collection.currentData()
            sector = self.sector.currentData()
            if self._source_mode == 'curated':
                presets = self._curated_preset()
                total = len(presets)
            elif self._source_mode == 'photo':
                if self._photo_presets is None:
                    self.status.setText(tr('Scegli una foto per creare una palette locale.'))
                    return
                from copy import deepcopy
                presets = deepcopy(self._photo_presets)
                total = len(presets)
            elif self._word_mode and self._word_presets is not None:
                from copy import deepcopy
                presets = deepcopy(self._word_presets)
                total = len(presets)
            elif group == 'photo':
                if self._photo_presets is None:
                    self.status.setText(tr('Seleziona Da foto... per estrarre una palette dalla tua immagine.'))
                    return
                from copy import deepcopy
                presets = deepcopy(self._photo_presets)
                if seed:
                    role = self.lock_role.currentData()
                    for proposal in presets:
                        proposal['colors'][role] = seed
                        proposal['warnings'].append('Colore HEX inserito manualmente: verificare coerenza semantica.')
                total = len(presets)
            elif group == 'original':
                self._suggest_goal_once()
                presets, total = goal_presets(self._goal, seed, self.lock_role.currentData(),
                                              page=self._page if self._goal != 'generic' else 0)
                if self._goal == 'generic':
                    total = len(presets)
                self._goal_total = total
            else:
                total = len(list_design_palettes(group,sector))
                max_page = max(0, (total-1)//3)
                self._page = min(self._page, max_page)
                presets = makeover_presets(seed, self.lock_role.currentData(),
                        group, page=self._page, sector=sector)
            if len(presets) > 3:      # photo and HEX also bring a golden-angle harmony: three per page
                self._page = min(self._page, (len(presets)-1)//3)
                presets = presets[self._page*3:(self._page+1)*3]
            if self.legibility_first.isChecked() and self._source_mode == 'suggested' and not self._word_mode:
                from .envirostyle.accessibility import enhance_essential_contrast
                for preset in presets:
                    fixed = enhance_essential_contrast(preset['colors'],
                       background=preset['colors'].get('background'),
                       locked=[self.lock_role.currentData()] if seed else [],
                       essential_roles=('water','roads','accent'))
                    preset['colors'] = fixed['colors']
                    preset['subtitle'] += ' | variante di contrasto (preflight)'
                    preset.setdefault('warnings',[]).extend(fixed['warnings'])
            page_count = max(1, (total+2)//3)
            self.page_label.setText(f'{self._page+1} / {page_count}')
            self.prev_page.setEnabled(self._page>0)
            self.next_page.setEnabled(self._page<page_count-1)
            self.more_btn.setEnabled(self._source_mode == 'suggested' and not self._word_mode
                                     and group == 'original' and page_count > 1)
            if self._source_mode != 'suggested':
                self._generated_prompt = self.word_input.text().strip()
            self._selection = min(self._selection, max(0,len(presets)-1))
            if not presets:
                self.apply_btn.setEnabled(False)
                self.status.setText(tr('Nessuna palette per questi filtri. Prova un altro settore.'))
                return
        except (ValueError,KeyError) as exc:
            self.status.setText(str(exc))
            return
        self._building = True
        try:
            main = self.iface.mapCanvas()
            visible = [layer for layer in main.layers() if layer.isValid()]
            self._source_layers = visible
            collection = self.collection.currentData()
            self.collection_note.setText(tr('Tre proposte generate da parola, con controlli cromatici.') if self._word_mode else
                ('Tre proposte originali.' if collection == 'original' else
                 'Palette dal vocabolario o foto; non validano scale scientifiche.'))
            self._presets = presets
            self._proposed_stack.setEnabled(True)
            plan = plan_map_makeover([describe_layer(lyr) for lyr in visible])
            from .envirostyle.intelligence import analyze_context
            context_info = analyze_context([describe_layer(lyr) for lyr in visible])
            sector_label = ', '.join(context_info['sectors'][:4]) or 'non determinato'
            self._context_sectors = list(context_info['sectors'])
            eligible_in_scope = [p for p in plan['eligible'] if
                layer_matches_scope(next((describe_layer(lyr) for lyr in visible if lyr.id()==p['id']),{}),
                    self._active_scopes, self._layer_options.get(p['id'],{}).get('role'))]
            self.summary.setText(f'{focus_label(self._active_scopes)} · '
                f'{len(eligible_in_scope)} layer coinvolti su {len(visible)} visibili')
            self.summary.setToolTip(f'Settori: {sector_label}. Valori e classi restano invariati.')
            scoped_options = {lid: dict(opt) for lid,opt in self._layer_options.items()}
            if self._active_scopes:
                for layer in visible:
                    lid = layer.id()
                    if not layer_matches_scope(describe_layer(layer),self._active_scopes,
                            self._layer_options.get(lid,{}).get('role')):
                        scoped_options.setdefault(lid,{})['enabled'] = False
            self._refresh_layer_table(visible,plan)
            self._original_canvas.stopRendering()
            self._original_canvas.setLayers(visible)
            self._original_canvas.setDestinationCrs(main.mapSettings().destinationCrs())
            self._original_canvas.setCanvasColor(main.canvasColor())
            self._original_canvas.setExtent(main.extent())
            self._original_canvas.refresh()
            skipped = [f'• {p["name"]}: {p["reason"]}' for p in plan['skipped']]
            details = ['MODIFICABILI'] + [f'• {p["name"]}  ({p["role"]})' for p in plan['eligible']]
            self.details.setPlainText('\n'.join(details + ['','NON MODIFICATI'] + skipped))
            for i in range(3):
                if i>=len(presets):
                    self._frames[i].hide()
                    self._bundles[i] = None
                    self._radios[i].setEnabled(False)
                    continue
                self._frames[i].show()
                self._radios[i].setEnabled(True)
                preset = presets[i]
                canvas = self._canvases[i]
                canvas.stopRendering()
                canvas.waitWhileRendering()
                canvas.setLayers([])
                if self._bundles[i] is not None:
                    self._retired += [pair[1] for pair in self._bundles[i].styled.values()]
                bundle = build_map_preview(visible, preset,
                    include_thematic=self.include_thematic.isChecked() and not self._word_scientific,
                    include_raster=self.include_raster.isChecked() and not self._word_scientific,
                    include_unknown=self.include_unknown.isChecked(),
                    auto_symbols=self.auto_symbols.isChecked(),
                    layer_options=scoped_options)
                self._bundles[i] = bundle
                self._radios[i].setText(preset['name'])
                self._labels[i].setText(preset['subtitle'])
                self._labels[i].setToolTip(preset['subtitle'])
                self._counts[i].setText(f'{bundle.count} layer modificati · {len(bundle.skipped)} come contesto')
                swatch_data = [(f'colore {i+1}', c) for i,c in enumerate(preset['swatches'])] if 'swatches' in preset else [(r,preset['colors'][r]) for r in ('water','green','built','accent','background')]
                for chip, (role,color) in zip(self._chips[i], swatch_data):
                    chip.setStyleSheet(f'background-color: {color}; border-radius: 3px;')
                    chip.setToolTip(f'{role}: {color}')
                canvas.setTheme('')
                canvas.setDestinationCrs(main.mapSettings().destinationCrs())
                canvas.setCanvasColor(QColor(preset['colors']['background']))
                canvas.setLayers(bundle.layers)
                canvas.setExtent(main.extent())
                canvas.refresh()
            self._radios[self._selection].setChecked(True)
            self._proposed_stack.setCurrentIndex(self._selection)
            self._refresh_why()
            selected = self._bundles[self._selection]
            self._preview_ready = True
            self.apply_btn.setEnabled(selected is not None and selected.count > 0
                and self.word_input.text().strip() == self._generated_prompt)
            max_count = max((b.count for b in self._bundles if b), default=0)
            warning_count = sum(len(b.warnings) for b in self._bundles if b)
            if warning_count:
                self.status.setText(f'Anteprime create: {max_count} layer stilizzabili. '
                    f'{warning_count} avvisi tecnici: alcuni layer sono rimasti invariati.')
                self.details.appendPlainText('\nAVVISI DI ANTEPRIMA\n' + '\n'.join(
                    '• ' + w for b in self._bundles if b for w in b.warnings[:8]))
            elif max_count:
                notes = selected.notes if selected is not None else []
                self.status.setText(tr('Anteprime create senza modificare il progetto. Seleziona quella che preferisci.')
                                    + (' Classi confinanti rese più distinguibili.' if notes else ''))
                if notes:
                    self.details.appendPlainText('\nADIACENZE\n' + '\n'.join('• ' + n for n in notes))
            else:
                self.status.setText(tr('Nessun layer idoneo. I layer tematizzati non vengono sovrascritti.'))
        except Exception as exc:
            self.status.setText(tr('Impossibile creare le anteprime: ') + str(exc))
            self.apply_btn.setEnabled(False)
        finally:
            self._building = False

    def _toggle_before(self, i, checked):
        """Backwards compatible: actual original is always visible to the left."""
        self._sync_zoom(-1)

    def _sync_zoom(self, source_index):
        if self._building or self._syncing:
            return
        self._syncing = True
        try:
            origin = self._original_canvas if source_index < 0 else self._canvases[source_index]
            extent = origin.extent()
            for canvas in [self._original_canvas] + self._canvases:
                if canvas is not origin:
                    canvas.setExtent(extent)
                    canvas.refresh()
        finally:
            self._syncing = False

    def zoom_to_main(self):
        self._syncing = True
        try:
            extent = self.iface.mapCanvas().extent()
            for canvas in [self._original_canvas] + self._canvases:
                canvas.setExtent(extent)
                canvas.refresh()
        finally:
            self._syncing = False

    def export_accessibility(self, *_):
        from qgis.PyQt.QtWidgets import QFileDialog
        from .project_audit_qgis import export_bundle_report
        bundle=self._bundles[self._selection]
        if bundle is None:
            QMessageBox.information(self,tr('Accessibilita'),tr('Genera prima un’anteprima.'))
            return
        path,_=QFileDialog.getSaveFileName(self,'Esporta Accessibility Passport',
            'EnviroStyle_Accessibility_Passport.html','Pagina HTML (*.html);;Report JSON (*.json)')
        if path:
            try:
                report=export_bundle_report(bundle,path)
                QMessageBox.information(self,tr('Report esportato'),
                    f'Preflight cromatico su {len(report["layers"])} layer. '
                    'Questo NON certifica l’accessibilita finale: leggere avvisi e verificare la mappa.')
            except Exception as exc:
                QMessageBox.warning(self,tr('Errore report'),str(exc))

    def apply_selected(self):
        bundle = self._bundles[self._selection]
        if bundle is None or not bundle.count or not self._preview_ready:
            return
        if self.word_input.text().strip() != self._generated_prompt:
            QMessageBox.information(self,tr('Anteprima da rigenerare'),
                tr('La descrizione è cambiata. Premi Genera e verifica Prima/Dopo prima di applicare.'))
            return
        if self._word_scientific and bundle.thematic_details:
            QMessageBox.warning(self, tr('Classificazione protetta'),
                tr('La parola descrive una misura scientifica. Per modificare la simbologia '
                'quantitativa serve una scelta esplicita, fuori dal generatore automatico.'))
            return
        names = [src.name() for src, _ in bundle.styled.values()]
        msg = (f'Applicare «{bundle.preset["name"]}» ai {len(names)} layer selezionati?\n\n'
               f'Altri {len(bundle.skipped)} layer visibili resteranno invariati come contesto.\n'
               'Geometrie, attributi e valori raster non saranno modificati.\n'
               'Classificazioni e soglie esistenti sono preservate quando supportato.\n'
               'Verrà creato un backup QGIS di ogni stile originale.')
        if bundle.thematic_details:
            msg += (f'\nATTENZIONE: {len(bundle.thematic_details)} renderer tematici ricolorati. '
                    'Classi ed etichette sono preservate, ma occorre verificare la legenda.\n')
        answer = QMessageBox.question(self, tr('Conferma Map Makeover'), msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            result = self.transaction.commit(bundle)
            self.status.setText(f'Applicato {result["preset"]} a {len(result["applied"])} layer.')
            self.undo_btn.setEnabled(True)
            self.next_btn.setVisible(self.on_next is not None)
            if self.on_applied:
                self.on_applied()
            self.regenerate()  # refresh the original views following changes
        except Exception as exc:
            QMessageBox.warning(self, tr('Map Makeover non applicato'), str(exc))
            self.status.setText(tr('Nessun makeover applicato: ') + str(exc))

    def _go_next(self, *_):
        if self.on_next:
            self.on_next()

    def undo_last(self):
        if not self.transaction.can_undo:
            return
        try:
            self.transaction.undo()
            self.undo_btn.setEnabled(False)
            if self.on_applied:
                self.on_applied()
            self.regenerate()
            self.status.setText(tr('Stili precedenti ripristinati sui layer modificati.'))
        except Exception as exc:
            QMessageBox.warning(self, tr('Ripristino fallito'), str(exc))

    def closeEvent(self, event):
        self._building = True  # prevent linked extents signals during teardown
        if hasattr(self, 'catalog_sync'):
            self.catalog_sync.cancel()
        if hasattr(self, '_timer'):
            self._timer.stop()
        self.iface.mainWindow().removeEventFilter(self)
        self.settings_dialog.close()
        for canvas in [self._original_canvas] + self._canvases:
            canvas.stopRendering()
            canvas.waitWhileRendering()
            canvas.setLayers([])
        self._bundles = [None, None, None]
        self._retired.clear()
        super().closeEvent(event)
