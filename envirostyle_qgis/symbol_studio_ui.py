"""Symbol Studio: a native panel inside the existing EnviroStyle design workspace.

Only an explicit Apply action modifies the selected layer's renderer. The
preview uses the Studio's unpublished clone. No feature or attribute is edited.
"""
from __future__ import annotations

from pathlib import Path
import uuid

from qgis.PyQt.QtCore import Qt, QSize
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QHBoxLayout, QInputDialog,
    QLabel, QListWidget, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)
from qgis.core import (
    Qgis, QgsApplication, QgsSingleSymbolRenderer, QgsSymbolLayerUtils,
)
from qgis.gui import QgsSymbolButton

from .assistant_qgis import symbol_for
from .icons import icon
from .i18n import tr
from .symbol_studio_core import (
    BUILTIN, FILL_STYLES, ICONS, LICENSES, LINE_STYLES, ONE_SIDED, OWN_ICON, SHAPES, bedding_fields, builtin_display_name,
    normalize, read_library, read_pack, save_library, slug, unique_ids, write_pack,
)
from .symbol_harmony import harmonize_symbol_spec
from .symbol_studio_qgis import (
    geometry_kind, qgis_symbol_type, nonportable_native_symbol,
    numeric_fields, single_renderer, spec_from_svg, symbol_from_spec, symbol_to_xml,
)

LINE_LABELS = {'barbs': 'Trattini a destra', 'barbs left': 'Trattini a sinistra', 'teeth': 'Triangoli a destra', 'teeth left': 'Triangoli a sinistra',
               'comb': 'Pettine a destra', 'comb left': 'Pettine a sinistra', 'dextral': 'Frecce opposte, destra',
               'sinistral': 'Frecce opposte, sinistra', 'bank': 'Argine', 'arrows': 'Frecce nel verso della linea', 'section': 'Traccia di sezione', 'hedge': 'Siepe o filare',
               'stones': 'Muro', 'double dash': 'Doppio tratteggio', 'push': 'Frecce verso destra', 'push left': 'Frecce verso sinistra',
               'paws': 'Corridoio ecologico', 'crosses': 'Croci', 'transect': 'Transetto di rilievo', 'cable': 'Cavo sottomarino',
               'pipe': 'Condotta sottomarina', 'blocks': 'Scogliera o pennello', 'lane': 'Canale navigabile o rotta',
               'planned': 'Strada di progetto', 'view': 'Asse visuale', 'front': 'Fronte commerciale o attivo', 'greenway': 'Connessione verde di progetto',
               'boots': 'Cammino a tappe', 'horseshoe': 'Ippovia', 'grapes': 'Strada del vino e dei sapori', 'paddle': 'Percorso in canoa',
               'pluses': 'Via ferrata', 'tracks': 'Pista di sci di fondo', 'gondola': 'Funivia o seggiovia'}
FILL_LABELS = {'hatch': 'Tratteggio colorato', 'debris': 'Detriti', 'waves': 'Onde', 'flames': 'Fiamme',
               'furrows': 'Seminativo', 'vine': 'Vigneto', 'olive': 'Oliveto', 'orchard': 'Frutteto', 'rice': 'Risaia', 'grass': 'Prato o pascolo',
               'grid': 'Serra agricola', 'drops': 'Area irrigua', 'shards': 'Area di frammenti fittili', 'bricks': 'Muratura in pianta',
               'grave': 'Necropoli', 'amphora': 'Area di interesse archeologico', 'dots': 'Puntini', 'leaf': 'Isola di passaggio',
               'flower': 'Habitat di interesse', 'dune': 'Duna costiera', 'mud': 'Fondale fangoso', 'rocks': 'Fondale roccioso',
               'pebbles': 'Fondale ghiaioso', 'seagrass': 'Prateria di Posidonia', 'coral': 'Coralligeno o barriera corallina',
               'fish': 'Impianto di acquacoltura', 'no_anchor': 'Divieto di ancoraggio', 'houses': 'Centro storico',
               'temple': 'Attrezzature pubbliche', 'factory': 'Area produttiva', 'bag': 'Area commerciale', 'landscape': 'Vincolo paesaggistico',
               'renew': 'Ambito di rigenerazione urbana', 'no_build': 'Area inedificabile', 'snow': 'Comprensorio sciistico',
               'umbrella': 'Spiaggia attrezzata', 'tent': 'Campeggio o villaggio turistico', 'compass': 'Distretto turistico',
               'wide': 'Fascia di rispetto'}


class SymbolStudioMixin:
    def _symbol_library_path(self):
        return Path(QgsApplication.qgisSettingsDirPath()) / 'envirostyle' / 'symbols.json'

    def _build_symbol_tab(self):
        self._user_symbols = []
        self._symbol_library_error = None
        self._symbol_block = False
        self._symbol_color = '#548C73'
        self._symbol_outline = '#233C3E'
        self._symbol_current_spec = None
        self._symbol_last_layer_id = None
        self._symbol_layer_selections = {}  # session-only, don't overwrite user presets
        self._symbol_recommendation = None
        self._symbol_advanced = False
        self._symbol_last_palette_key = None
        self._symbol_road_plans = {}  # layer id -> road plan (None: not a road network)
        self._symbol_theme_plans = {}  # (layer id, field or None) -> categorized plan
        try:
            self._user_symbols = read_library(self._symbol_library_path())
        except (ValueError, OSError) as exc:
            # Never overwrite a damaged library silently.
            self._symbol_library_error = str(exc)
        widget = QWidget()
        v = QVBoxLayout(widget)
        v.setContentsMargins(4, 8, 4, 6)
        v.setSpacing(8)
        suggestion_row = QHBoxLayout()
        self.symbol_recommend_note = QLabel('')
        self.symbol_recommend_note.setWordWrap(True)
        self.symbol_recommend_note.setObjectName('Muted')
        suggestion_row.addWidget(self.symbol_recommend_note, 1)
        self.symbol_recommend_btn = QPushButton(tr('Usa suggerito'))
        self.symbol_recommend_btn.setToolTip(tr('Ripristina il simbolo consigliato nell’anteprima; non cambia il layer.'))
        v.addLayout(suggestion_row)
        self.symbol_harmony = QCheckBox(tr('Armonia automatica con la palette scelta'))
        self.symbol_harmony.setChecked(True)
        self.symbol_harmony.setToolTip(tr('Usa i ruoli cromatici della palette corrente per i simboli semplici. Non modifica il layer. I simboli QGIS complessi mantengono le loro proprietà.'))
        self.symbol_harmony_note = QLabel('')
        self.symbol_harmony_note.setWordWrap(True)
        self.symbol_harmony_note.setObjectName('Muted')
        # 1.1: "Tutta la mappa" in the header gives every layer its symbology at once
        self.symbol_map_note = QLabel(tr('Tutta la mappa: ogni layer riceve il simbolo consigliato, nei colori della '
                                         'palette. Le classificazioni esistenti restano invariate.'))
        self.symbol_map_note.setWordWrap(True)
        self.symbol_map_note.setObjectName('Muted')
        self.symbol_map_note.hide()
        v.addWidget(self.symbol_map_note)
        self.symbol_map_list = QListWidget()
        self.symbol_map_list.setWordWrap(True)
        self.symbol_map_list.setMinimumHeight(160)
        self.symbol_map_list.hide()
        v.addWidget(self.symbol_map_list)
        # road networks: one style per road type (motorway, main roads, historic streets…)
        self.symbol_roads = QCheckBox(tr('Stile per tipo di strada'))
        self.symbol_roads.setToolTip(tr('Autostrade, strade principali, locali e storiche con colori e spessori '
                                        'diversi, coordinati con la palette. Gli spessori seguono la scala.'))
        self.symbol_roads.hide()
        v.addWidget(self.symbol_roads)
        self.symbol_roads_note = QLabel('')
        self.symbol_roads_note.setWordWrap(True)
        self.symbol_roads_note.setObjectName('Muted')
        self.symbol_roads_note.hide()
        v.addWidget(self.symbol_roads_note)
        # thematic layers: water status, contaminated sites, risk, energy... or any category field
        theme_row = QHBoxLayout()
        self.symbol_theme = QCheckBox(tr('Colori per categoria'))
        self.symbol_theme.setToolTip(tr('Un colore per ogni valore del campo. Temi riconosciuti (stato delle acque, '
                                        'siti contaminati, rischio, energia, uso del suolo) usano i colori di '
                                        'riferimento; gli altri campi quelli della palette.'))
        theme_row.addWidget(self.symbol_theme)
        self.symbol_theme_field = QComboBox()
        self.symbol_theme_field.setToolTip(tr('Campo da usare per le categorie'))
        theme_row.addWidget(self.symbol_theme_field, 1)
        v.addLayout(theme_row)
        self.symbol_theme_note = QLabel('')
        self.symbol_theme_note.setWordWrap(True)
        self.symbol_theme_note.setObjectName('Muted')
        v.addWidget(self.symbol_theme_note)
        self.symbol_theme_ai = QPushButton(tr('Interpreta con l’AI locale'))
        self.symbol_theme_ai.setToolTip(tr('Per temi non riconosciuti: un modello Ollama su questo computer propone '
                                           'il significato di ogni valore; colori e legenda li costruisce '
                                           'EnviroStyle. Vengono inviati solo nome del layer, nome del campo e '
                                           'fino a 40 valori, a 127.0.0.1. Nessuna chiamata cloud.'))
        self.symbol_theme_ai.setObjectName('LinkButton')
        self.symbol_theme_ai.hide()
        v.addWidget(self.symbol_theme_ai)
        self.symbol_category = QComboBox()
        self.symbol_category.addItem(tr('Tutte le categorie'), 'all')
        self.symbol_category.setToolTip(tr('Filtra i simboli disponibili.'))
        pick = QHBoxLayout()
        pick.addWidget(self.symbol_category, 1)
        self.symbol_svg = QPushButton(tr('Importa SVG'))
        self.symbol_svg.setToolTip(tr('Usa le tue icone come simboli dei punti: puoi scegliere più file. Il disegno entra nello stile, '
                                      'senza bisogno del file originale.'))
        pick.addWidget(self.symbol_svg)
        v.addLayout(pick)
        self.symbol_gallery = QListWidget()
        self.symbol_gallery.setIconSize(QSize(58, 30))
        self.symbol_gallery.setMinimumHeight(160)
        v.addWidget(self.symbol_gallery)
        # Progressive disclosure: most users only need the suggestion, gallery,
        # preview and the EXISTING Studio Apply button. Advanced controls stay
        # available without adding any more top-level menu entries.
        self.symbol_customize_toggle = QPushButton(tr('Personalizza simbolo  ▸').rstrip(' ▸'))
        self.symbol_customize_toggle.setIcon(icon('chevron-right', self))
        self.symbol_customize_toggle.setObjectName('LinkButton')
        self.symbol_customize_toggle.setCheckable(True)
        self.symbol_customize_toggle.setToolTip(tr('Colori, geometria e editor QGIS avanzato'))
        v.addWidget(self.symbol_customize_toggle)
        self.symbol_customize_panel = QWidget(widget)
        customize = QVBoxLayout(self.symbol_customize_panel)
        customize.setContentsMargins(0, 0, 0, 0)
        customize.setSpacing(7)
        self.symbol_customize_panel.hide()
        customize.addWidget(self.symbol_recommend_btn)     # the way back after trying other colours and sizes
        customize.addWidget(self.symbol_harmony)
        customize.addWidget(self.symbol_harmony_note)

        colors = QHBoxLayout()
        self.symbol_color_btn = QPushButton(tr('Colore principale'))
        self.symbol_outline_btn = QPushButton(tr('Bordo / dettaglio'))
        colors.addWidget(self.symbol_color_btn)
        colors.addWidget(self.symbol_outline_btn)
        customize.addLayout(colors)
        opts = QHBoxLayout()
        self.symbol_shape = QComboBox()
        for shape in SHAPES:
            label = next((s['name'] for s in BUILTIN if shape in ICONS and s['shape'] == shape), None)
            self.symbol_shape.addItem(tr(label) if label else 'X' if shape == 'cross2' else shape.replace('_', ' ').title(), shape)
        self.symbol_line_style = QComboBox()
        for key in LINE_STYLES:
            self.symbol_line_style.addItem(tr(LINE_LABELS[key]) if key in LINE_LABELS else key.replace('_', ' ').title(), key)
        self.symbol_fill_style = QComboBox()
        for key in FILL_STYLES:
            self.symbol_fill_style.addItem(tr(FILL_LABELS[key]) if key in FILL_LABELS else key.replace('_', ' ').title(), key)
        self.symbol_size = QDoubleSpinBox()
        self.symbol_size.setRange(0.5, 40)
        self.symbol_size.setDecimals(1)
        self.symbol_size.setSuffix(' mm')
        self.symbol_size.setToolTip(tr('Dimensione del punto o larghezza della linea in millimetri'))
        self.symbol_size.setValue(3.3)
        self.symbol_outline_width = QDoubleSpinBox()
        self.symbol_outline_width.setRange(0, 10)
        self.symbol_outline_width.setDecimals(2)
        self.symbol_outline_width.setSingleStep(.1)
        self.symbol_outline_width.setSuffix(' mm')
        self.symbol_outline_width.setToolTip(tr('Spessore del contorno'))
        self.symbol_outline_width.setValue(.22)
        opts.addWidget(self.symbol_shape, 1)
        opts.addWidget(self.symbol_line_style, 1)
        opts.addWidget(self.symbol_fill_style, 1)
        opts.addWidget(self.symbol_size, 1)
        opts.addWidget(self.symbol_outline_width, 1)
        customize.addLayout(opts)
        options_help = QLabel(tr('Forma o pattern, dimensione e contorno. Per modifiche multilivello usa l\'editor QGIS.'))
        options_help.setObjectName('Muted')
        options_help.setWordWrap(True)
        customize.addWidget(options_help)
        self.symbol_native_btn = QgsSymbolButton(widget, tr('Editor avanzato di QGIS'))
        self.symbol_native_btn.setMapCanvas(self.iface.mapCanvas())
        self.symbol_native_btn.setMinimumHeight(42)
        self.symbol_native_btn.setToolTip(tr('Apri l\'editor QGIS: anche simboli a piu livelli, pattern e simboli complessi.'))
        customize.addWidget(self.symbol_native_btn)
        v.addWidget(self.symbol_customize_panel)
        self.symbol_notice = QLabel(tr('Scegli un preset per iniziare.'))
        self.symbol_notice.setWordWrap(True)
        self.symbol_notice.setObjectName('Muted')
        v.addWidget(self.symbol_notice)

        self.symbol_share_toggle = QPushButton(tr('Libreria e Pack  ▸').rstrip(' ▸'))
        self.symbol_share_toggle.setIcon(icon('chevron-right', self))
        self.symbol_share_toggle.setCheckable(True)
        self.symbol_share_toggle.setObjectName('LinkButton')
        self.symbol_share_toggle.setToolTip(tr('Salva, importa o condividi simbologie.'))
        v.addWidget(self.symbol_share_toggle)
        self.symbol_share_panel = QWidget(widget)
        share_box = QVBoxLayout(self.symbol_share_panel)
        share_box.setContentsMargins(0, 0, 0, 0)
        share_box.setSpacing(7)
        self.symbol_share_panel.hide()
        quick = QPushButton(tr('Stili rapidi'))
        quick.setToolTip(tr('Suggerimenti di stile per il layer selezionato'))
        quick.clicked.connect(lambda _on=False: self._go_tab('auto'))
        share_box.addWidget(quick)

        actions = QHBoxLayout()
        self.symbol_save = QPushButton(tr('Salva nei miei simboli'))
        self.symbol_qml = QPushButton(tr('Esporta stile QML'))
        actions.addWidget(self.symbol_save, 1)
        actions.addWidget(self.symbol_qml, 1)
        share_box.addLayout(actions)
        market = QHBoxLayout()
        self.symbol_import = QPushButton(tr('Importa Pack'))
        self.symbol_export = QPushButton(tr('Crea EnviroStyle Pack'))
        market.addWidget(self.symbol_import, 1)
        market.addWidget(self.symbol_export, 1)
        share_box.addLayout(market)
        self.symbol_remove = QPushButton(tr('Togli dai miei simboli'))
        self.symbol_remove.setEnabled(False)
        share_box.addWidget(self.symbol_remove)
        v.addWidget(self.symbol_share_panel)
        v.addStretch(1)

        self._symbol_widget = widget
        self.tabs.addTab(widget, tr('Symbol Studio'))
        self.symbol_recommend_btn.clicked.connect(self._symbol_use_recommendation)
        self.symbol_harmony.toggled.connect(self._symbol_harmony_changed)
        self.symbol_customize_toggle.toggled.connect(self._symbol_toggle_customize)
        self.symbol_share_toggle.toggled.connect(self._symbol_toggle_share)
        self.symbol_category.currentIndexChanged.connect(self._symbol_filter_gallery)
        self.symbol_gallery.currentRowChanged.connect(self._symbol_gallery_clicked)
        self.symbol_gallery.itemClicked.connect(self._symbol_single_chosen)
        self.symbol_roads.toggled.connect(self._symbol_roads_toggled)
        self.symbol_theme.toggled.connect(self._symbol_theme_toggled)
        self.symbol_theme_field.activated.connect(self._symbol_theme_field_chosen)
        self.symbol_theme_ai.clicked.connect(self._symbol_theme_ask_ai)
        self.symbol_color_btn.clicked.connect(lambda: self._symbol_pick_color('color'))
        self.symbol_outline_btn.clicked.connect(lambda: self._symbol_pick_color('outline'))
        for control in (self.symbol_shape, self.symbol_line_style, self.symbol_fill_style):
            control.currentIndexChanged.connect(self._symbol_quick_edit)
        for control in (self.symbol_size, self.symbol_outline_width):
            control.valueChanged.connect(self._symbol_quick_edit)
        self.symbol_native_btn.changed.connect(self._symbol_advanced_edit)
        self.symbol_save.clicked.connect(self._symbol_save_current)
        self.symbol_qml.clicked.connect(self._symbol_export_qml)
        self.symbol_import.clicked.connect(self._symbol_import_pack)
        self.symbol_svg.clicked.connect(self._symbol_import_svg)
        self.symbol_remove.clicked.connect(self._symbol_remove_current)
        self.symbol_export.clicked.connect(self._symbol_export_pack)
        self._symbol_refresh_gallery()
        if self._symbol_library_error:
            self.symbol_save.setEnabled(False)
            self.symbol_import.setEnabled(False)
            self.symbol_svg.setEnabled(False)
            self.symbol_export.setEnabled(False)
            self.symbol_notice.setText(tr('Libreria personale danneggiata. Non viene sovrascritta: ')
                                       + self._symbol_library_error)

    def _symbol_palette(self):
        if not hasattr(self, '_candidate'):
            return None
        cand = self._candidate()
        return self._effective(cand) if cand is not None else None

    def _symbol_palette_key(self):
        palette = self._symbol_palette()
        if not palette:
            return None
        return (palette.get('id'), tuple(sorted((palette.get('map_roles') or {}).items())),
                bool(self.symbol_harmony.isChecked()))

    def _symbol_harmonized(self, original):
        entry = dict(original)
        palette = self._symbol_palette()
        if palette and self.symbol_harmony.isChecked():
            entry, _role, _changed = harmonize_symbol_spec(entry, palette)
        return entry

    def _symbol_sync_palette_on_entry(self):
        """Refresh only when palette actually changed, preserving other UI state."""
        current = self._symbol_palette_key()
        if current == self._symbol_last_palette_key:
            return
        self._symbol_last_palette_key = current
        if self.symbol_gallery.currentRow() >= 0:
            self._symbol_gallery_clicked(self.symbol_gallery.currentRow())

    def _symbol_harmony_changed(self, *_):
        if self._symbol_block:
            return
        self._symbol_last_palette_key = self._symbol_palette_key()
        selected = self.symbol_gallery.currentRow()
        self._symbol_refresh_gallery()
        if selected >= 0 and self.symbol_gallery.currentRow() < 0:
            self._symbol_gallery_clicked(selected)

    def _symbol_usable(self):
        layer = self.selected_layer()
        kind = geometry_kind(layer)
        if not kind:
            self.symbol_notice.setText(tr('Seleziona un layer vettoriale di punti, linee o poligoni.'))
        return layer, kind

    def _sync_symbol_tab(self):
        layer, kind = self._symbol_usable()
        self.symbol_gallery.setToolTip(tr('Tipo layer: ') + (kind or tr('non supportato')))
        self.symbol_native_btn.setEnabled(bool(kind))
        self.symbol_native_btn.setLayer(layer if kind else None)
        self.symbol_gallery.setEnabled(bool(kind))
        self.symbol_recommend_btn.setEnabled(bool(kind))
        self.symbol_customize_toggle.setEnabled(bool(kind))
        self.symbol_save.setEnabled(bool(kind) and not self._symbol_library_error)
        self.symbol_qml.setEnabled(bool(kind))
        changed = (layer.id() if kind else None) != self._symbol_last_layer_id
        if kind:
            self._symbol_recommendation = symbol_for(layer, kind)
            preferred = self._symbol_layer_selections.get(layer.id(),
                                                          self._symbol_recommendation['id'])
            label = next((builtin_display_name(s, tr) for s in BUILTIN
                          if s['id'] == self._symbol_recommendation['id']), '')
            source = self._symbol_recommendation['confidence']
            explanation = (tr('Riconosciuto dal nome del layer') if source == 'context' else
                           tr('Suggerito dai campi') if source == 'field' else
                           tr('Riconosciuto dall’assistente ({p}): verifica').format(p=self._symbol_recommendation['reason']) if source == 'assistant' else
                           tr('Scelta generica: verifica che sia appropriata'))
            self.symbol_recommend_note.setText(tr('Consigliato: ') + label +
                                               '  ·  ' + explanation)
        else:
            self._symbol_recommendation = None
            self.symbol_recommend_note.setText(tr('Seleziona un layer vettoriale valido.'))
            preferred = None
        if changed:
            # A filter from the old geometry must never hide the new suggestion.
            self._symbol_block = True
            idx = self.symbol_category.findData('all')
            if idx >= 0:
                self.symbol_category.setCurrentIndex(idx)
            self._symbol_block = False
        self._symbol_sync_roads(layer if kind == 'line' else None, changed)
        self._symbol_sync_theme(layer if kind else None, changed)
        self._symbol_refresh_gallery(preferred_id=preferred if changed else None)
        self._symbol_last_layer_id = layer.id() if kind else None
        if getattr(self, '_scope', 'layer') == 'map':
            self._symbol_sync_scope()

    # ------------------------------------------------------------ whole map
    def _symbol_sync_scope(self):
        """Per-layer controls for "Questo layer", one list of outcomes for "Tutta la mappa"."""
        whole = getattr(self, '_scope', 'layer') == 'map'
        per_layer = (self.symbol_recommend_note, self.symbol_recommend_btn,
                     self.symbol_category, self.symbol_gallery, self.symbol_customize_toggle,
                     self.symbol_notice, self.symbol_share_toggle)
        if whole:
            for w in per_layer + (self.symbol_customize_panel, self.symbol_share_panel, self.symbol_roads,
                                  self.symbol_roads_note, self.symbol_theme, self.symbol_theme_field,
                                  self.symbol_theme_note, self.symbol_theme_ai):
                w.hide()
        elif getattr(self, '_symbol_scope_shown', 'layer') == 'map':
            for w in per_layer:
                w.show()
            self.symbol_customize_panel.setVisible(self.symbol_customize_toggle.isChecked())
            self.symbol_share_panel.setVisible(self.symbol_share_toggle.isChecked())
            self._symbol_scope_shown = 'layer'
            self._sync_symbol_tab()   # restores the road and category options of the layer
        self.symbol_map_note.setVisible(whole)
        self.symbol_map_list.setVisible(whole)
        self._symbol_scope_shown = 'map' if whole else 'layer'

    def _render_symbol_map_preview(self):
        """Clones only: the Symbol Studio's choice for every visible layer."""
        from .symbol_map_qgis import build_symbol_map_preview
        main = self.iface.mapCanvas()
        layers = [lyr for lyr in main.layers() if lyr.isValid()]
        if not layers:
            self.status.setText(tr('Nessun layer visibile nella mappa.'))
            return
        self.preview.stopRendering()
        if self._bundle is not None:
            self._retired_bundles.append(self._bundle)
            self._retired_bundles = self._retired_bundles[-3:]
        self._bundle = build_symbol_map_preview(layers, self._symbol_palette(), main.canvasColor().name(),
                                                harmony=self.symbol_harmony.isChecked())
        self.preview.setDestinationCrs(main.mapSettings().destinationCrs())
        self.preview.setCanvasColor(main.canvasColor())
        self.preview.setLayers(self._bundle.layers)
        if self._source_for_extent != '__map__':
            self.preview.setExtent(main.extent())
            self._source_for_extent = '__map__'
        self.preview.refresh()
        self._show_before(layers, self._before_key == self._choice_key())
        self.symbol_map_list.clear()
        for line in self._bundle.notes + self._bundle.warnings:
            self.symbol_map_list.addItem(line)
        self._ready_to_apply = self._bundle.count > 0
        self.apply_btn.setEnabled(self._ready_to_apply)
        self._preview_note = tr('{n} layer ristilati, {s} lasciati invariati.').format(
            n=self._bundle.count, s=len(self._bundle.skipped))
        self.status.setText(self._preview_note)

    def _symbol_road_plan(self, layer):
        if layer is None:
            return None
        if layer.id() not in self._symbol_road_plans:
            from .road_style_qgis import road_plan
            try:
                self._symbol_road_plans[layer.id()] = road_plan(layer)
            except Exception:
                self._symbol_road_plans[layer.id()] = None
        return self._symbol_road_plans[layer.id()]

    def _symbol_sync_roads(self, layer, changed):
        plan = self._symbol_road_plan(layer)
        self.symbol_roads.setVisible(plan is not None)
        self.symbol_roads_note.setVisible(plan is not None)
        if plan is None:
            self.symbol_roads.blockSignals(True)
            self.symbol_roads.setChecked(False)
            self.symbol_roads.blockSignals(False)
            return
        from .road_style_qgis import describe
        self.symbol_roads_note.setText(describe(plan))
        if changed:
            # a recognised road network starts with the road-type style
            self.symbol_roads.blockSignals(True)
            self.symbol_roads.setChecked(True)
            self.symbol_roads.blockSignals(False)

    def _symbol_roads_active(self):
        layer, kind = self._symbol_usable()
        if kind != 'line' or not self.symbol_roads.isChecked():
            return None
        return self._symbol_road_plan(layer)

    def _symbol_palette_roles(self):
        palette = self._symbol_palette()
        if palette and self.symbol_harmony.isChecked():
            roles = dict(palette.get('map_roles') or {})
            if palette.get('categories'):
                roles['categories'] = list(palette['categories'])
            return roles
        return None

    def _symbol_single_chosen(self, *_):
        # picking a symbol in the gallery means one symbol for every feature
        for box in (self.symbol_roads, self.symbol_theme):
            if box.isChecked():
                box.setChecked(False)

    def _symbol_theme_plan(self, layer, field=None):
        if layer is None:
            return None
        key = (layer.id(), field)
        if key not in self._symbol_theme_plans:
            from .thematic_style_qgis import thematic_plan
            try:
                self._symbol_theme_plans[key] = thematic_plan(layer, field)
            except Exception:
                self._symbol_theme_plans[key] = None
        return self._symbol_theme_plans[key]

    def _symbol_sync_theme(self, layer, changed):
        from .thematic_style_qgis import category_fields, describe
        fields = category_fields(layer) if layer is not None else []
        for widget in (self.symbol_theme, self.symbol_theme_field, self.symbol_theme_note):
            widget.setVisible(bool(fields))
        if not fields:
            self._symbol_set_checked(self.symbol_theme, False)
            return
        if changed or self.symbol_theme_field.count() != len(fields):
            self.symbol_theme_field.blockSignals(True)
            self.symbol_theme_field.clear()
            for name in fields:
                self.symbol_theme_field.addItem(name, name)
            self.symbol_theme_field.blockSignals(False)
            found = self._symbol_theme_plan(layer)
            if found is not None:
                self.symbol_theme_field.setCurrentIndex(self.symbol_theme_field.findData(found['field']))
            # a recognised theme starts categorized, unless the layer is a road network
            self._symbol_set_checked(self.symbol_theme, found is not None and not self.symbol_roads.isChecked())
        plan = self._symbol_theme_plan(layer, self.symbol_theme_field.currentData())
        self.symbol_theme_note.setText(describe(plan) if plan else
                                       tr('Troppi valori diversi per colorarli uno per uno.'))
        # themes without rules: the local model can propose what the values mean (Lab only, off by default)
        from .lab import lab_enabled
        self.symbol_theme_ai.setVisible(bool(plan) and not plan['domain'] and lab_enabled())
        self.symbol_theme_ai.setEnabled(getattr(self, '_symbol_ai_worker', None) is None)

    def _symbol_theme_ask_ai(self):
        layer, kind = self._symbol_usable()
        plan = self._symbol_theme_active() or self._symbol_theme_plan(
            layer if kind else None, self.symbol_theme_field.currentData())
        if plan is None or plan['domain'] or getattr(self, '_symbol_ai_worker', None) is not None:
            return
        from .local_llm_qgis import StyleInterpretWorker
        key = (layer.id(), self.symbol_theme_field.currentData())
        worker = StyleInterpretWorker(layer.name(), plan['field'], plan['values'], self)
        self._symbol_ai_worker = worker
        self.symbol_theme_ai.setEnabled(False)
        self.symbol_theme_note.setText(tr('Analisi locale in corso...'))
        worker.proposed.connect(lambda answer: self._symbol_theme_ai_done(key, answer))
        worker.problem.connect(self._symbol_theme_ai_failed)
        worker.finished.connect(self._symbol_theme_ai_cleanup)
        worker.start()

    def _symbol_theme_ai_done(self, key, answer):
        plan = self._symbol_theme_plans.get(key)
        if plan is None:
            return
        if not answer.get('classes'):
            self.symbol_theme_note.setText(tr('L’AI locale non ha riconosciuto i valori: restano i colori della palette.'))
            return
        self._symbol_theme_plans[key] = dict(plan, llm=answer)
        from .thematic_style_qgis import describe
        self.symbol_theme_note.setText(describe(self._symbol_theme_plans[key]))
        if not self.symbol_theme.isChecked():
            self.symbol_theme.setChecked(True)
        else:
            self._request_preview()

    def _symbol_theme_ai_failed(self, error):
        self.symbol_theme_note.setText(tr('AI locale non disponibile: ') + str(error)[:130])

    def _symbol_theme_ai_cleanup(self):
        worker = getattr(self, '_symbol_ai_worker', None)
        self._symbol_ai_worker = None
        if worker is not None:
            worker.deleteLater()
        self.symbol_theme_ai.setEnabled(True)

    def _symbol_set_checked(self, box, value):
        box.blockSignals(True)
        box.setChecked(bool(value))
        box.blockSignals(False)

    def _symbol_theme_active(self):
        layer, kind = self._symbol_usable()
        if not kind or not self.symbol_theme.isChecked():
            return None
        return self._symbol_theme_plan(layer, self.symbol_theme_field.currentData())

    def _symbol_theme_field_chosen(self, *_):
        layer, kind = self._symbol_usable()
        if kind:
            self._symbol_sync_theme(layer, False)
            if not self.symbol_theme.isChecked():
                self.symbol_theme.setChecked(True)      # choosing a field means colouring by it
            else:
                self._request_preview()

    def _symbol_theme_toggled(self, checked):
        if checked:
            self._symbol_set_checked(self.symbol_roads, False)
            self.symbol_notice.setText(tr('Colori per categoria: anteprima non distruttiva; '
                                          'Applica al layer solo dopo conferma.'))
        self._request_preview()

    def _symbol_roads_toggled(self, checked):
        if checked:
            self._symbol_set_checked(self.symbol_theme, False)
            self.symbol_notice.setText(tr('Stile per tipo di strada: anteprima non distruttiva; '
                                          'Applica al layer solo dopo conferma.'))
        self._request_preview()

    def _symbol_refresh_gallery(self, preferred_id=None):
        old = self.symbol_gallery.currentItem()
        previous = preferred_id if preferred_id is not None else (
            old.data(Qt.ItemDataRole.UserRole) if old else None)
        layer = self.selected_layer() if hasattr(self, 'layer_choice') else None
        kind = geometry_kind(layer)
        self._symbol_block = True
        categories = ['all'] + sorted({p['category'] for p in list(BUILTIN) + self._user_symbols if p['kind'] == kind})
        prior_cat = self.symbol_category.currentData()
        self.symbol_category.clear()
        self.symbol_category.addItem(tr('Tutte le categorie'), 'all')
        for category in categories[1:]:
            self.symbol_category.addItem(tr(category), category)
        choice = self.symbol_category.findData(prior_cat)
        if choice >= 0:
            self.symbol_category.setCurrentIndex(choice)
        self._symbol_block = False
        self._symbol_filter_gallery(previous)

    def _symbol_filter_gallery(self, selected_id=None):
        if self._symbol_block:
            return
        if isinstance(selected_id, int):
            selected_id = None
        layer, kind = self._symbol_usable()
        category = self.symbol_category.currentData() or 'all'
        self._symbol_block = True
        self.symbol_gallery.clear()
        candidates = [s for s in list(BUILTIN) + self._user_symbols
                      if s['kind'] == kind and category in ('all', s['category'])]
        preferred = (self._symbol_recommendation or {}).get('id')
        candidates.sort(key=lambda s: (s['id'] != preferred,
                                       tr(s['category']).casefold(), builtin_display_name(s, tr).casefold()))
        for entry in candidates:
            item_title = (tr('★ Suggerito · ') if entry['id'] == preferred else '') + builtin_display_name(entry, tr)
            if entry in self._user_symbols:
                item_title = item_title + '  (My Symbols)'
            from qgis.PyQt.QtWidgets import QListWidgetItem
            item = QListWidgetItem(item_title)
            item.setData(Qt.ItemDataRole.UserRole, entry['id'])
            try:
                icon = QgsSymbolLayerUtils.symbolPreviewIcon(symbol_from_spec(self._symbol_harmonized(entry)), QSize(58, 30), 2)
                item.setIcon(icon)
            except (ValueError, RuntimeError):
                # Preserve navigation when an imported symbol is incompatible.
                pass
            item.setToolTip(tr('Categoria: ') + tr(entry['category']))
            self.symbol_gallery.addItem(item)
        self._symbol_block = False
        best = next((i for i in range(self.symbol_gallery.count())
                     if self.symbol_gallery.item(i).data(Qt.ItemDataRole.UserRole) == selected_id), 0)
        if self.symbol_gallery.count():
            self.symbol_gallery.setCurrentRow(best)
        else:
            self._symbol_current_spec = None

    def _symbol_gallery_clicked(self, index):
        if self._symbol_block or index < 0:
            return
        item = self.symbol_gallery.item(index)
        if item is None:
            return
        ident = item.data(Qt.ItemDataRole.UserRole)
        spec = next((entry for entry in list(BUILTIN)+self._user_symbols if entry['id'] == ident), None)
        if spec is None:
            return
        layer, kind = self._symbol_usable()
        if kind != spec['kind']:
            return
        try:
            spec = self._symbol_harmonized(spec)
            symbol = symbol_from_spec(spec, numeric_fields(layer))
        except (ValueError, RuntimeError) as exc:
            QMessageBox.warning(self, 'Symbol Studio', str(exc))
            return
        self._symbol_block = True
        try:
            self._symbol_current_spec = normalize(spec)
            self._symbol_color = spec['color']
            self._symbol_outline = spec['outline_color']
            self._symbol_advanced = bool(spec.get('native_xml'))
            self._symbol_paint_buttons()
            own = self.symbol_shape.findData(OWN_ICON)
            if spec['shape'] == OWN_ICON and own < 0:
                self.symbol_shape.insertItem(0, tr('Disegno importato'), OWN_ICON)
            elif spec['shape'] != OWN_ICON and own >= 0:
                self.symbol_shape.removeItem(own)
            self.symbol_remove.setEnabled(not self._symbol_library_error and any(s['id'] == ident for s in self._user_symbols))
            for ctrl, value in ((self.symbol_shape, spec['shape']),
                                (self.symbol_line_style, spec['line_style']),
                                (self.symbol_fill_style, spec['fill_style'])):
                idx = ctrl.findData(value)
                if idx >= 0:
                    ctrl.setCurrentIndex(idx)
            self.symbol_size.setValue(spec['size'] if kind == 'point' else spec['width'])
            self.symbol_outline_width.setValue(spec['outline_width'])
            self.symbol_shape.setVisible(kind == 'point')
            self.symbol_line_style.setVisible(kind == 'line')
            self.symbol_fill_style.setVisible(kind == 'polygon')
            self.symbol_outline_width.setVisible(kind != 'line')
            self.symbol_native_btn.setSymbolType(qgis_symbol_type(kind))
            self.symbol_native_btn.setSymbol(symbol)
        finally:
            self._symbol_block = False
        # Remember a manually selected symbol per layer for this Studio session.
        # Never change the actual QGIS renderer as a side effect of selection.
        if layer is not None:
            self._symbol_layer_selections[layer.id()] = ident
        palette = self._symbol_palette()
        if palette and self.symbol_harmony.isChecked():
            if spec.get('native_xml'):
                self.symbol_harmony_note.setText(tr('Simbolo QGIS complesso: colori originali conservati per sicurezza.'))
            else:
                self.symbol_harmony_note.setText(tr('Colori coordinati con: ') + str(palette.get('name', 'EnviroStyle')))
        else:
            self.symbol_harmony_note.setText(tr('Colori originali del simbolo.'))
        self._symbol_last_palette_key = self._symbol_palette_key()
        self.symbol_notice.setText(tr('Selezionato: ') + builtin_display_name(spec, tr) +
            tr('. Anteprima non distruttiva; Applica al layer solo dopo conferma.') + self._symbol_hint(spec, layer))
        self._request_preview()

    def _symbol_toggle_customize(self, visible):
        self.symbol_customize_panel.setVisible(bool(visible))
        self.symbol_customize_toggle.setIcon(icon('chevron-down' if visible else 'chevron-right', self))

    def _symbol_toggle_share(self, visible):
        self.symbol_share_panel.setVisible(bool(visible))
        self.symbol_share_toggle.setIcon(icon('chevron-down' if visible else 'chevron-right', self))

    def _symbol_use_recommendation(self):
        if not self._symbol_recommendation:
            return
        layer, kind = self._symbol_usable()
        if not kind:
            return
        ident = self._symbol_recommendation['id']
        if self.symbol_category.currentData() != 'all':
            self.symbol_category.setCurrentIndex(self.symbol_category.findData('all'))
        for row in range(self.symbol_gallery.count()):
            if self.symbol_gallery.item(row).data(Qt.ItemDataRole.UserRole) == ident:
                if row == self.symbol_gallery.currentRow():
                    self._symbol_gallery_clicked(row)
                else:
                    self.symbol_gallery.setCurrentRow(row)
                return

    def _symbol_paint_buttons(self):
        for button, col in ((self.symbol_color_btn, self._symbol_color),
                            (self.symbol_outline_btn, self._symbol_outline)):
            # Use only a color chip; do not override the rest of the Studio theme.
            button.setStyleSheet('border-left: 6px solid ' + col + ';')

    def _symbol_pick_color(self, which):
        from qgis.PyQt.QtWidgets import QColorDialog
        color = QColorDialog.getColor(QColor(self._symbol_color if which == 'color'
                                           else self._symbol_outline), self,
                                      tr('Scegli il colore del simbolo'))
        if not color.isValid():
            return
        if which == 'color':
            self._symbol_color = color.name().upper()
        else:
            self._symbol_outline = color.name().upper()
        self._symbol_paint_buttons()
        self._symbol_quick_edit()

    @staticmethod
    def _symbol_hint(spec, layer):
        """What the user must know to read the sign the right way round."""
        if spec['kind'] == 'line' and spec['line_style'].replace(' left', '') in ONE_SIDED:
            return ' ' + tr('I segni stanno a destra del verso in cui è disegnata la linea: se la tua è al contrario, scegli lo stile «a sinistra».')
        if spec.get('svg') and 'param(' not in spec['svg']:
            return ' ' + tr('Il disegno ha più colori: restano quelli del file.')
        if spec.get('shape') == 'icon_bedding' and not spec.get('native_xml'):
            direction, _turn, dip = bedding_fields(numeric_fields(layer))
            if direction is None:
                return ' ' + tr('Per orientare il segno serve un campo numerico chiamato «immersione», «dip_dir» o «strike».')
            return ' ' + tr('Il segno ruota con il campo «{field}».').format(field=direction)
        return ''

    def _symbol_quick_spec(self):
        layer, kind = self._symbol_usable()
        base = dict(self._symbol_current_spec or {})
        base.pop('native_xml', None)
        if self.symbol_shape.currentData() != OWN_ICON:
            base.pop('svg', None)
        base.update(kind=kind, color=self._symbol_color,
                    outline_color=self._symbol_outline,
                    shape=self.symbol_shape.currentData() or 'circle',
                    line_style=self.symbol_line_style.currentData() or 'solid',
                    fill_style=self.symbol_fill_style.currentData() or 'solid',
                    size=self.symbol_size.value() if kind == 'point' else base.get('size', 3.3),
                    width=self.symbol_size.value() if kind == 'line' else base.get('width', 0.55),
                    outline_width=self.symbol_outline_width.value())
        return normalize(base)

    def _symbol_quick_edit(self, *_):
        if self._symbol_block or self._symbol_current_spec is None:
            return
        try:
            spec = self._symbol_quick_spec()
            sym = symbol_from_spec(spec, numeric_fields(self._symbol_usable()[0]))
            self._symbol_block = True
            self._symbol_current_spec = spec
            self.symbol_native_btn.setSymbol(sym)
            self._symbol_advanced = False
            self._symbol_single_chosen()
            self.symbol_notice.setText(tr('Parametri rapidi aggiornati. Controlla l\'anteprima sulla mappa.'))
        except (ValueError, RuntimeError) as exc:
            self.symbol_notice.setText(str(exc))
        finally:
            self._symbol_block = False
        self._request_preview()

    def _symbol_advanced_edit(self):
        if self._symbol_block:
            return
        self._symbol_advanced = True
        self.symbol_notice.setText(tr('Simbolo avanzato QGIS. I controlli rapidi sostituiscono le personalizzazioni avanzate.'))
        self._request_preview()

    def _symbol_preview(self, clone):
        theme = self._symbol_theme_active()
        if theme is not None:
            from .thematic_style_qgis import category_renderer, describe as describe_theme
            clone.setRenderer(category_renderer(theme, self._symbol_palette_roles()))
            return {'notes': ['Symbol Studio', describe_theme(theme)], 'warnings': []}
        plan = self._symbol_roads_active()
        if plan is not None:
            from .road_style_qgis import describe, road_renderer
            clone.setRenderer(road_renderer(plan, self._symbol_palette_roles()))
            return {'notes': ['Symbol Studio', describe(plan)], 'warnings': []}
        layer, kind = self._symbol_usable()
        symbol = self.symbol_native_btn.symbol()
        if not kind or symbol is None or symbol.type() != qgis_symbol_type(kind):
            raise ValueError(tr('Seleziona un simbolo compatibile con il layer.'))
        clone.setRenderer(single_renderer(symbol.clone()))
        return {'notes':['Symbol Studio'], 'warnings':[]}

    def _symbol_apply(self):
        layer, kind = self._symbol_usable()
        plan = self._symbol_roads_active()
        theme = self._symbol_theme_active()
        sym = self.symbol_native_btn.symbol()
        if theme is not None:
            from .thematic_style_qgis import category_renderer
            response = QMessageBox.question(
                self, tr('Applicare i colori per categoria?'),
                tr('Ogni valore del campo «{field}» avrà il suo colore. Lo stile originale verrà salvato. '
                   'Continuare?').format(field=theme['field']),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if response != QMessageBox.StandardButton.Yes:
                return
            sym = None
            new_renderer = category_renderer(theme, self._symbol_palette_roles())
        elif plan is not None:
            from .road_style_qgis import road_renderer
            response = QMessageBox.question(
                self, tr('Applicare lo stile per tipo di strada?'),
                tr('Ogni tipo di strada avrà il suo colore e spessore. Lo stile originale verrà salvato. Continuare?'),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if response != QMessageBox.StandardButton.Yes:
                return
            sym = None
            new_renderer = road_renderer(plan, self._symbol_palette_roles())
        elif not kind or sym is None or sym.type() != qgis_symbol_type(kind):
            return
        else:
            new_renderer = None
        current_renderer = layer.renderer()
        if new_renderer is None and current_renderer is not None and \
                not isinstance(current_renderer, QgsSingleSymbolRenderer):
            response = QMessageBox.question(
                self, tr('Sostituire la simbologia?'),
                tr('Il layer ha una simbologia categorizzata o a regole. Il nuovo simbolo singolo la sostituira. Lo stile originale verra salvato. Continuare?'),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if response != QMessageBox.StandardButton.Yes:
                return
        from .qgis_adapter import _next_backup
        try:
            # Backup is mandatory and must succeed before any alteration.
            manager = layer.styleManager()
            backup = _next_backup(manager)
            if not manager.addStyleFromLayer(backup):
                raise RuntimeError(tr('Impossibile creare un backup dello stile originale.'))
            self._keep_before()
            layer.setRenderer(new_renderer or single_renderer(sym.clone()))
            layer.triggerRepaint()
            self._last_applied = (layer.id(), backup)
            self.undo_btn.setEnabled(True)
            self.iface.mapCanvas().refresh()
            self._request_preview()
            self.iface.messageBar().pushMessage('EnviroStyle',
                tr('Simbolo applicato. Puoi usare Ripristina stile per annullare.'),
                level=Qgis.MessageLevel.Success, duration=5)
        except Exception as exc:
            QMessageBox.warning(self, tr('Simbolo non applicato'), str(exc))

    def _symbol_save_current(self):
        _, kind = self._symbol_usable()
        symbol = self.symbol_native_btn.symbol()
        if not kind or symbol is None or self._symbol_library_error:
            return
        current = self._symbol_current_spec or {}
        proposed = current.get('name', tr('Nuovo simbolo'))
        name, ok = QInputDialog.getText(self, tr('Salva simbolo'),
                                        tr('Nome del tuo simbolo:'), text=proposed)
        if not ok or not name.strip():
            return
        data = dict(current)
        data.update(id=slug(name) + '-' + uuid.uuid4().hex[:8],
                    name=name.strip(), category='My Symbols', kind=kind,
                    native_xml=symbol_to_xml(symbol))
        if not self._symbol_advanced and str(current.get('shape')).startswith('icon_') and not current.get('native_xml'):
            data.pop('native_xml')              # an icon is all in its own words: it still follows the palette and fits in a pack
        try:
            data = normalize(data)
            updated = unique_ids([data], self._user_symbols)
            save_library(self._symbol_library_path(), updated)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, tr('Salvataggio fallito'), str(exc))
            return
        self._user_symbols = updated
        self._symbol_refresh_gallery()
        category_index = self.symbol_category.findData('My Symbols')
        if category_index >= 0:
            self.symbol_category.setCurrentIndex(category_index)
        for row in range(self.symbol_gallery.count()):
            if self.symbol_gallery.item(row).data(Qt.ItemDataRole.UserRole) == data['id']:
                self.symbol_gallery.setCurrentRow(row)
                break
        self.symbol_notice.setText(tr('Salvato nei tuoi simboli. Puoi esportarlo come EnviroStyle Pack.'))

    def _symbol_export_qml(self):
        layer, kind = self._symbol_usable()
        symbol = self.symbol_native_btn.symbol()
        if not kind or symbol is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, tr('Esporta stile QGIS'),
                     slug(layer.name()) + '.qml', 'QGIS Layer Style (*.qml)')
        if not path:
            return
        if not path.lower().endswith('.qml'):
            path += '.qml'
        try:
            copy = layer.clone()
            if copy is None or not copy.isValid():
                raise ValueError('Could not clone the layer.')
            copy.setRenderer(single_renderer(symbol.clone()))
            message, ok = copy.saveNamedStyle(path)
            if not ok:
                raise RuntimeError(message)
            self.symbol_notice.setText(tr('Esportato stile QGIS: ') + path)
        except Exception as exc:
            QMessageBox.warning(self, tr('Esportazione fallita'), str(exc))

    def _symbol_import_pack(self):
        if self._symbol_library_error:
            QMessageBox.warning(self, 'Symbol Studio', self._symbol_library_error)
            return
        path, _ = QFileDialog.getOpenFileName(self, tr('Importa EnviroStyle Pack'), '',
                                        'EnviroStyle Pack (*.envirostylepack *.zip)')
        if not path:
            return
        try:
            manifest, symbols = read_pack(path)
            # Check both runtime readability and portability before importing.
            for data in symbols:
                if nonportable_native_symbol(data):
                    raise ValueError('Pack references external SVG/image assets not bundled in this format.')
                _ = symbol_from_spec(data)
            summary = ('{title}\nCreator: {author}\nLicense: {license}\nSymbols: {count}\n\n'
                       'Import these symbols?').format(**manifest)
            yes = QMessageBox.question(self, tr('Verifica pack'), summary,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)
            if yes != QMessageBox.StandardButton.Yes:
                return
            previous_count = len(self._user_symbols)
            updated = unique_ids(symbols, self._user_symbols, {s['id'] for s in BUILTIN})
            save_library(self._symbol_library_path(), updated)
            self._user_symbols = updated
            # Focus the first imported symbol matching the current geometry.
            _, kind = self._symbol_usable()
            imported = [s for s in updated[previous_count:] if s['kind'] == kind]
            if imported and self.symbol_category.currentData() != 'all':
                self.symbol_category.setCurrentIndex(self.symbol_category.findData('all'))
            self._symbol_refresh_gallery(preferred_id=imported[0]['id'] if imported else None)
            self.symbol_notice.setText(tr('Pack importato: ') + manifest['title'] +
                                       tr(' · Simboli disponibili nella galleria.'))
        except (ValueError, OSError, RuntimeError, TypeError) as exc:
            QMessageBox.warning(self, tr('Pack non valido'), str(exc))

    def _symbol_import_svg(self):
        paths, _ = QFileDialog.getOpenFileNames(self, tr('Importa SVG'), '', 'SVG (*.svg)')
        if paths:
            self._symbol_add_svg(paths)

    def _symbol_add_svg(self, paths):
        """The files become symbols of the user; what cannot be read is told, file by file."""
        added, refused, left_out = [], [], set()
        for path in paths:
            try:
                data, missing = spec_from_svg(path)
                data = normalize({**data, 'id': slug(data['name']) + '-' + uuid.uuid4().hex[:8]})
                symbol_from_spec(data)
                added.append(data)
                left_out.update(missing)
            except (ValueError, OSError, RuntimeError) as exc:
                refused.append(Path(path).name + ': ' + tr(str(exc)))
        if added:
            try:
                updated = unique_ids(added, self._user_symbols, {s['id'] for s in BUILTIN})
                save_library(self._symbol_library_path(), updated)
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, tr('Salvataggio fallito'), str(exc))
                return
            self._user_symbols = updated
            if self.symbol_category.currentData() != 'all':
                self.symbol_category.setCurrentIndex(self.symbol_category.findData('all'))
            self._symbol_refresh_gallery(preferred_id=added[0]['id'])
            text = tr('Aggiunti ai tuoi simboli: {names}.').format(names=', '.join(s['name'] for s in added))
            if geometry_kind(self.selected_layer()) != 'point':
                text += ' ' + tr('Li trovi quando scegli un layer di punti.')
            elif 'param(' not in added[0]['svg']:
                text += ' ' + tr('Il disegno ha più colori: restano quelli del file.')
            if left_out:
                text += ' ' + tr('Parti del file non importate: {parts}. Controlla che il disegno sia quello che vuoi.').format(
                    parts=', '.join(tr(p) for p in sorted(left_out)))
            self.symbol_notice.setText(text)
        if refused:
            QMessageBox.warning(self, tr('SVG non importato'), '\n'.join(refused[:12]))

    def _symbol_remove_current(self):
        item = self.symbol_gallery.currentItem()
        entry = next((s for s in self._user_symbols if item is not None and s['id'] == item.data(Qt.ItemDataRole.UserRole)), None)
        if entry is None:
            return
        answer = QMessageBox.question(self, tr('Togli dai miei simboli'),
            tr('Togliere «{name}» dai tuoi simboli? I layer che lo usano non cambiano.').format(name=entry['name']),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        kept = [s for s in self._user_symbols if s is not entry]
        try:
            save_library(self._symbol_library_path(), kept)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, tr('Salvataggio fallito'), str(exc))
            return
        self._user_symbols = kept
        self._symbol_refresh_gallery()

    def _symbol_export_pack(self):
        if self._symbol_library_error:
            QMessageBox.warning(self, 'Symbol Studio', self._symbol_library_error)
            return
        if not self._user_symbols:
            QMessageBox.information(self, 'EnviroStyle Pack',
                 tr('Salva almeno un simbolo in My Symbols prima di creare il pacchetto.'))
            return
        nonportable = [p['name'] for p in self._user_symbols if nonportable_native_symbol(p)]
        if nonportable:
            QMessageBox.warning(self, 'EnviroStyle Pack',
                tr('Questo formato non include file SVG o raster esterni. Sostituisci i riferimenti esterni nei simboli: ') +
                ', '.join(nonportable[:5]))
            return
        name, ok = QInputDialog.getText(self, tr('Crea EnviroStyle Pack'), tr('Nome collezione:'))
        if not ok or not name.strip():
            return
        saved_author = str(self._settings.value('symbol_creator_name', '') or '')
        author, ok = QInputDialog.getText(self, tr('Crea EnviroStyle Pack'),
                                          tr('Nome creator:'), text=saved_author)
        if not ok or not author.strip():
            return
        previous_license = self._settings.value('symbol_creator_license', 'CC-BY-4.0')
        default_license = list(LICENSES).index(previous_license) if previous_license in LICENSES else 1
        license_id, ok = QInputDialog.getItem(self, tr('Licenza'),
                          tr('Scegli la licenza dei simboli:'), list(LICENSES), default_license, False)
        if not ok:
            return
        answer = QMessageBox.question(self, tr('Conferma i diritti'),
            tr('Confermi di possedere i diritti per distribuire tutti i simboli del pacchetto con questa licenza?'),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        path, _ = QFileDialog.getSaveFileName(self, tr('Salva EnviroStyle Pack'),
                         slug(name) + '.envirostylepack', 'EnviroStyle Pack (*.envirostylepack)')
        if not path:
            return
        if not path.lower().endswith('.envirostylepack'):
            path += '.envirostylepack'
        try:
            write_pack(path, name, author, license_id, self._user_symbols)
            self._settings.setValue('symbol_creator_name', author.strip())
            self._settings.setValue('symbol_creator_license', license_id)
            self.symbol_notice.setText(tr('EnviroStyle Pack creato e pronto per la distribuzione: ') + path)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, tr('Esportazione fallita'), str(exc))
