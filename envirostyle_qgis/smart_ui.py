"""Auto Improve My Map (1.1): one window, one decision.

Opening it already analyses the map and builds a full Before/After preview on
clones. The user can change the goal or the palette, or untick a layer; only
Apply changes the project (MapMakeoverTransaction: backup, rollback, undo).
With the EnviroStyle Assistant downloaded and on, the plan also carries its
advice; the user can correct a role, and the Assistant learns at Apply.
After Apply the read-only Map Readiness Check runs and the Publication Kit is
offered, never created automatically.
"""
from __future__ import annotations

from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtGui import QColor, QIcon, QPainter, QPixmap
from qgis.PyQt.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QMenu, QMessageBox, QToolButton, QFrame, QHBoxLayout, QLabel, QListWidget,
    QLineEdit, QListWidgetItem, QPushButton, QTabWidget, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QHeaderView, QWidget,
)
from itertools import zip_longest

from qgis.core import QgsRectangle
from qgis.gui import QgsMapCanvas, QgsMapToolPan

from .envirostyle.map_goals import GOALS
from .envirostyle.smart_workflow import (
    NEEDS_REVIEW, PROPOSED, PROTECTED, ROLE_LABELS, STATUS_LABELS, describe_reason, line_roles, protected_note, summary_line,
)
from .critic_qgis import MapCritic
from .envirostyle.colour_balance import SCHEMES, against
from .envirostyle.critic import describe as describe_finding
from .i18n import tr
from .ui_theme import qss, qt_tokens

SEVERITY_MARKS = {'high': '⛔', 'medium': '⚠', 'low': 'ℹ'}
MEMORY_ROWS = 4
TOP_FIXES = 3     # corrections shown in the main view; the Map Critic tab lists them all


def layer_colors(layer, limit=4):
    """The colours a layer shows (first classes for thematic layers); [] for rasters and services."""
    renderer = getattr(layer, 'renderer', lambda: None)()
    if renderer is None or not hasattr(renderer, 'symbols'):
        return []
    try:
        if hasattr(renderer, 'symbol') and renderer.symbol() is not None:
            return [renderer.symbol().color().name()]
        items = renderer.categories() if hasattr(renderer, 'categories') else renderer.ranges() if hasattr(renderer, 'ranges') else []
        return [item.symbol().color().name() for item in items[:limit] if item.symbol() is not None]
    except (AttributeError, RuntimeError, TypeError):
        return []


def swatch_icon(before, after):
    """before → after colour strips, one icon per layer row."""
    pix = QPixmap(64, 16)
    pix.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pix)
    for x0, colors in ((0, before), (38, after)):
        colors = colors or []
        if not colors:
            continue
        w = 26 / len(colors)
        for i, color in enumerate(colors):
            painter.fillRect(int(x0 + i * w), 2, int(w + .99), 12, QColor(color))
        painter.setPen(QColor('#8A8A8A'))
        painter.drawRect(x0, 2, 26, 12)
    if after and after != before:
        painter.setPen(QColor('#6A6A6A'))
        painter.drawText(27, 13, '→')
    painter.end()
    return QIcon(pix)

MARKS = {PROPOSED: '✓', NEEDS_REVIEW: '?', PROTECTED: '🔒', 'skipped': '–'}


class BalanceBar(QWidget):
    """Map Colour Balance at a glance: the real shares of dominant, secondary and accent
    (in the map's own colours) above the classic proportion it is compared with (in greys)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result = None
        self.setMinimumHeight(30)
        self.setMaximumHeight(30)

    def set_result(self, result):
        self.result = result
        self.update()

    def paintEvent(self, event):
        try:    # an error while painting would abort QGIS (PyQt5): draw nothing instead
            self._paint()
        except Exception:   # noqa: BLE001  # nosec B110
            pass

    def _paint(self):
        if not self.result:
            return
        painter = QPainter(self)
        try:
            w, h = self.width(), self.height()
            x = 0.0
            for share, colours in zip(self.result['shares'], self.result['colors']):
                width = share * w
                painter.fillRect(int(x), 0, max(1, int(round(width))), h - 9, QColor(colours[0] if colours else '#999999'))
                x += width
            x = 0.0
            for share, grey in zip(self.result['target'], ('#8A8A8A', '#B5B5B5', '#DCDCDC')):
                width = share * w
                painter.fillRect(int(x), h - 6, max(1, int(round(width))), 6, QColor(grey))
                x += width
        finally:
            painter.end()
THEME_COLLECTIONS = ('envirostyle_bandiere', 'envirostyle_combinazioni')   # 1.1 themes


def theme_presets():
    """The flag and combination palettes as makeover proposals."""
    from .envirostyle.makeover import design_entry_preset
    from .envirostyle.vocabulary import list_design_palettes
    out = []
    for collection in THEME_COLLECTIONS:
        try:
            out += [design_entry_preset(e) for e in list_design_palettes(collection)]
        except ValueError:
            pass
    return out


class SmartImproveDialog(QDialog):
    def __init__(self, iface, workflow, *, parent=None, on_applied=None, on_advanced=None,
                 on_publication_kit=None, on_verify=None):
        super().__init__(parent)
        self.setObjectName('EnviroStyleMakeover_v120')
        self.iface = iface
        self.workflow = workflow
        self.on_applied = on_applied
        self.on_advanced = on_advanced
        self.on_publication_kit = on_publication_kit
        self.on_verify = on_verify
        self._retired = []        # clones stay alive while a canvas may still draw them
        self._syncing = False
        self._view_set = False    # the first preview takes QGIS' view; after that the user moves freely
        self._findings = []
        self._download_reply = None
        self._request_ops = []
        self._auto_fix = None      # 'high' or 'labels': a request asked the Map Critic to fix by itself
        self._filling = False
        self._presets = []
        self._base_preset = None
        self._accessible_by_memory = False   # the box was ticked by the Design Memory, not by the user
        self.workflow.extra_presets = theme_presets()
        self.setWindowTitle(tr('Migliora la mia mappa'))
        self.resize(1080, 720)
        self.setStyleSheet(qss(qt_tokens(iface.mainWindow() if iface else self)))
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.refresh_preview)
        self.critic = MapCritic(self)
        self.critic.finished.connect(self._critic_done)
        # the same critique on the Before map (baseline) and, after Apply, on the changed map: same view, same criteria
        self.critic_base = MapCritic(self)
        self.critic_base.finished.connect(self._baseline_done)
        self.critic_post = MapCritic(self)
        self.critic_post.finished.connect(self._post_done)
        self._baseline = None         # {'extent', 'entries', 'error'} of the untouched map
        self._baseline_extent = None
        self._frozen_base = None      # the baseline that was valid at Apply
        self._post_extent = None
        self._readiness_after = None
        self._critic_timer = QTimer(self)
        self._critic_timer.setSingleShot(True)
        self._critic_timer.setInterval(600)
        self._critic_timer.timeout.connect(self.run_critic)
        self._critic_extent = None    # the view the last critique looked at
        self._build()

    # ------------------------------------------------------------------ UI
    def _build(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(8)
        heading = QLabel(tr('Migliora la mia mappa'))
        heading.setObjectName('BigHeading')
        v.addWidget(heading)

        context = QHBoxLayout()
        self.context_label = QLabel('')
        self.context_label.setObjectName('Muted')
        context.addWidget(self.context_label, 1)
        context.addWidget(QLabel(tr('Obiettivo della mappa')))
        self.goal_box = QComboBox()
        for g in GOALS:
            self.goal_box.addItem(tr(g['label']), g['id'])
        self.goal_box.currentIndexChanged.connect(self._goal_changed)
        context.addWidget(self.goal_box)
        context.addWidget(QLabel(tr('Palette')))
        self.palette_box = QComboBox()
        self.palette_box.setMinimumWidth(190)
        self.palette_box.currentIndexChanged.connect(self._palette_changed)
        context.addWidget(self.palette_box)
        v.addLayout(context)

        bar = QHBoxLayout()
        self.assistant_label = QLabel('')
        self.assistant_label.setObjectName('Muted')
        self.assistant_label.setWordWrap(True)
        bar.addWidget(self.assistant_label, 1)
        self.assistant_download = QPushButton(tr('Scarica l’assistente EnviroStyle…'))
        self.assistant_download.clicked.connect(self._download_assistant)
        bar.addWidget(self.assistant_download)
        self.assistant_on = QCheckBox(tr('Assistente attivo'))
        self.assistant_on.toggled.connect(self._assistant_toggled)
        bar.addWidget(self.assistant_on)
        self.assistant_menu = QToolButton()
        self.assistant_menu.setText('⋯')
        self.assistant_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.assistant_menu)
        menu.addAction(tr('Memoria di design…'), self._show_memory)
        menu.addAction(tr('Esporta esempi per migliorare l’assistente…'), self._export_examples)
        menu.addAction(tr('Dimentica ciò che ha imparato su questo computer'), self._forget_assistant)
        menu.addAction(tr('Rimuovi l’assistente'), self._remove_assistant)
        self.assistant_menu.setMenu(menu)
        bar.addWidget(self.assistant_menu)
        v.addLayout(bar)

        ask = QHBoxLayout()
        self.request_edit = QLineEdit()
        self.request_edit.setClearButtonEnabled(True)
        self.request_edit.returnPressed.connect(self._interpret_request)
        ask.addWidget(self.request_edit, 1)
        self.request_btn = QPushButton(tr('Interpreta'))
        self.request_btn.clicked.connect(self._interpret_request)
        ask.addWidget(self.request_btn)
        v.addLayout(ask)
        self.request_box = QFrame()
        self.request_box.setObjectName('SuggestionBar')
        rb = QVBoxLayout(self.request_box)
        rb.setContentsMargins(10, 6, 10, 6)
        self.request_label = QLabel(tr('Ho capito:'))
        rb.addWidget(self.request_label)
        self.request_list = QListWidget()
        self.request_list.setMaximumHeight(110)
        rb.addWidget(self.request_list)
        rrow = QHBoxLayout()
        rrow.addStretch(1)
        dismiss = QPushButton(tr('Lascia stare'))
        dismiss.clicked.connect(self._dismiss_request)
        rrow.addWidget(dismiss)
        self.request_try = QPushButton(tr('Prova nell’anteprima'))
        self.request_try.setObjectName('PrimaryButton')
        self.request_try.clicked.connect(self._try_request)
        rrow.addWidget(self.request_try)
        rb.addLayout(rrow)
        self.request_box.hide()
        v.addWidget(self.request_box)
        maps = QHBoxLayout()
        self.before_canvas, self.after_canvas = QgsMapCanvas(self), QgsMapCanvas(self)
        self._pan_tools = []
        for title, canvas in ((tr('Prima'), self.before_canvas), (tr('Dopo'), self.after_canvas)):
            col = QVBoxLayout()
            head = QHBoxLayout()
            label = QLabel(title)
            label.setObjectName('SectionLabel')
            head.addWidget(label)
            head.addStretch(1)
            if canvas is self.after_canvas:
                reset = QToolButton()
                reset.setText(tr('Vista di QGIS'))
                reset.setToolTip(tr('Torna all’inquadratura della mappa di QGIS'))
                reset.clicked.connect(self._reset_view)
                head.addWidget(reset)
            col.addLayout(head)
            canvas.setMinimumHeight(230)
            canvas.enableAntiAliasing(True)
            tool = QgsMapToolPan(canvas)
            canvas.setMapTool(tool)
            self._pan_tools.append(tool)
            canvas.setToolTip(tr('Trascina per spostarti, rotella per lo zoom: le due mappe si muovono insieme.'))
            col.addWidget(canvas, 1)
            maps.addLayout(col, 1)
        self.before_canvas.extentsChanged.connect(lambda: self._sync(self.before_canvas, self.after_canvas))
        self.after_canvas.extentsChanged.connect(lambda: self._sync(self.after_canvas, self.before_canvas))
        self.after_canvas.mapCanvasRefreshed.connect(self._release_retired)
        self.after_canvas.extentsChanged.connect(self._view_moved)
        v.addLayout(maps, 3)

        self.summary = QLabel('')
        self.summary.setObjectName('SectionLabel')
        self.summary.setWordWrap(True)
        v.addWidget(self.summary)
        # the three most important Map Critic corrections, in the main view: no need to open its tab
        self.fix_box = QFrame()
        self.fix_box.setObjectName('SuggestionBar')
        fb = QVBoxLayout(self.fix_box)
        fb.setContentsMargins(10, 6, 10, 6)
        fb.setSpacing(2)
        self.fix_head = QLabel('')
        self.fix_head.setWordWrap(True)
        fb.addWidget(self.fix_head)
        self._fix_rows = []
        for _ in range(TOP_FIXES):
            row = QCheckBox()
            row.setVisible(False)
            row.toggled.connect(lambda on, r=row: self._top_fix_toggled(r, on))
            fb.addWidget(row)
            self._fix_rows.append(row)
        v.addWidget(self.fix_box)
        # what the Design Memory did to this proposal, with a one-map "ignore" (nothing is deleted)
        self.memory_box = QFrame()
        self.memory_box.setObjectName('SuggestionBar')
        mb = QVBoxLayout(self.memory_box)
        mb.setContentsMargins(10, 6, 10, 6)
        mb.setSpacing(2)
        self.memory_head = QLabel(tr('La tua memoria di design'))
        self.memory_head.setObjectName('SectionLabel')
        mb.addWidget(self.memory_head)
        self._memory_rows = []
        for _ in range(MEMORY_ROWS):
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            label = QLabel('')
            label.setWordWrap(True)
            rl.addWidget(label, 1)
            ignore = QCheckBox(tr('Ignora per questa mappa'))
            ignore.setToolTip(tr('La preferenza resta nella memoria: vale solo per la mappa che stai guardando.'))
            ignore.toggled.connect(lambda on, r=row: self._memory_ignored(r, on))
            rl.addWidget(ignore)
            row.label, row.ignore, row.statement_id = label, ignore, None
            row.setVisible(False)
            mb.addWidget(row)
            self._memory_rows.append(row)
        self.memory_box.hide()
        v.addWidget(self.memory_box)
        self.layer_tree = QTreeWidget()
        self.layer_tree.setHeaderLabels([tr('Layer'), tr('Colori'), tr('Stato'), tr('Cosa succede'), tr('Ruolo')])
        self.layer_tree.setRootIsDecorated(False)
        self.layer_tree.header().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.layer_tree.itemChanged.connect(self._layer_toggled)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.layer_tree, tr('Layer'))
        critic = QWidget()
        cv = QVBoxLayout(critic)
        cv.setContentsMargins(4, 4, 4, 4)
        crow = QHBoxLayout()
        self.critic_label = QLabel(tr('Il Map Critic guarda la mappa proposta come la vedrà chi la legge.'))
        self.critic_label.setObjectName('Muted')
        self.critic_label.setWordWrap(True)
        crow.addWidget(self.critic_label, 1)
        self.critic_again = QPushButton(tr('Ricontrolla'))
        self.critic_again.setToolTip(tr('Controlla di nuovo la vista attuale della mappa Dopo, anche dopo esserti spostato.'))
        self.critic_again.clicked.connect(self.run_critic)
        crow.addWidget(self.critic_again)
        cv.addLayout(crow)
        self.balance_label = QLabel()
        self.balance_label.setWordWrap(True)
        self.balance_bar = BalanceBar()
        self.balance_bar.setToolTip(tr('Sopra: quanto spazio occupano davvero dominante, secondario e accento. '
                                       'Sotto, in grigio: la proporzione di confronto.'))
        self._balance = None
        self.scheme_combo = QComboBox()
        self.scheme_combo.addItem(tr('Proporzione più vicina'), None)
        for scheme in SCHEMES:
            self.scheme_combo.addItem(scheme, scheme)
        self.scheme_combo.setToolTip(tr('Scegli la proporzione a cui vuoi avvicinarti. Le superfici dipendono dai dati: '
                                        'EnviroStyle misura la distanza, non cambia i colori da solo.'))
        self.scheme_combo.currentIndexChanged.connect(lambda _i: self._show_balance(self._balance))
        brow = QHBoxLayout()
        brow.addWidget(self.balance_label, 1)
        brow.addWidget(self.scheme_combo)
        cv.addLayout(brow)
        cv.addWidget(self.balance_bar)
        for widget in (self.balance_label, self.scheme_combo, self.balance_bar):
            widget.setVisible(False)
        self.critic_tree = QTreeWidget()
        self.critic_tree.setHeaderLabels([tr('Cosa si nota'), tr('Correzione proposta')])
        self.critic_tree.setRootIsDecorated(False)
        self.critic_tree.setWordWrap(True)
        self.critic_tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.critic_tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.critic_tree.itemChanged.connect(self._fix_toggled)
        cv.addWidget(self.critic_tree)
        self.tabs.addTab(critic, tr('Map Critic'))
        self._critic_stale = False
        self.tabs.currentChanged.connect(self._tab_changed)
        v.addWidget(self.tabs, 2)

        access = QHBoxLayout()
        self.access_label = QLabel('')
        self.access_label.setWordWrap(True)
        self.access_label.setObjectName('Muted')
        access.addWidget(self.access_label, 1)
        self.accessible_box = QCheckBox(tr('Versione accessibile'))
        self.accessible_box.setToolTip(tr('Strade, linee e simboli portati almeno a 3:1 sullo sfondo, '
                                          'cambiando solo la luminosità. Controllo preliminare, non una certificazione.'))
        self.accessible_box.toggled.connect(self._accessible_toggled)
        access.addWidget(self.accessible_box)
        self.original_box = QCheckBox(tr('Colori originali della palette'))
        self.original_box.setToolTip(tr('Di norma il verde resta verde e l’acqua resta blu, anche se la palette li colora '
                                        'diversamente. Spunta per usare i colori della palette così come sono.'))
        self.original_box.toggled.connect(self._original_toggled)
        access.addWidget(self.original_box)
        v.addLayout(access)

        self.verify_box = QFrame()
        self.verify_box.setObjectName('SuggestionBar')
        vb = QVBoxLayout(self.verify_box)
        vb.setContentsMargins(10, 6, 10, 6)
        self.verify_label = QLabel('')
        self.verify_label.setWordWrap(True)
        vb.addWidget(self.verify_label)
        self.report_view = QTextBrowser()      # the before/after report: decisions and verified outcomes in one place
        self.report_view.setMaximumHeight(210)
        vb.addWidget(self.report_view)
        next_row = QHBoxLayout()
        self.verify_btn = QPushButton(tr('Apri la verifica completa'))
        self.verify_btn.setObjectName('LinkButton')
        self.verify_btn.clicked.connect(lambda: self.on_verify and self.on_verify())
        next_row.addWidget(self.verify_btn)
        next_row.addStretch(1)
        self.kit_btn = QPushButton(tr('Crea Publication Kit…'))
        self.kit_btn.clicked.connect(lambda: self.on_publication_kit and self.on_publication_kit())
        next_row.addWidget(self.kit_btn)
        vb.addLayout(next_row)
        self.verify_box.hide()
        v.addWidget(self.verify_box)

        self.status = QLabel('')
        self.status.setObjectName('Muted')
        self.status.setWordWrap(True)
        v.addWidget(self.status)
        buttons = QHBoxLayout()
        self.advanced_btn = QPushButton(tr('Strumenti avanzati…'))
        self.advanced_btn.setObjectName('LinkButton')
        self.advanced_btn.setToolTip(tr('Tutte le opzioni del Map Makeover, come nella 1.0.9'))
        self.advanced_btn.clicked.connect(self._advanced)
        buttons.addWidget(self.advanced_btn)
        buttons.addStretch(1)
        self.undo_btn = QPushButton(tr('Annulla le modifiche'))
        self.undo_btn.clicked.connect(self.undo)
        buttons.addWidget(self.undo_btn)
        self.apply_btn = QPushButton(tr('Applica alla mappa'))
        self.apply_btn.setObjectName('PrimaryButton')
        self.apply_btn.setDefault(True)
        self.apply_btn.clicked.connect(self.apply)
        buttons.addWidget(self.apply_btn)
        v.addLayout(buttons)
        self._sync_buttons()

    # ------------------------------------------------------------ pipeline
    def analyse(self, goal_id=None):
        """scan -> understand -> plan, then preview. The project is only read."""
        try:
            plan = self.workflow.analyse(goal_id)
        except Exception as exc:   # the dialog must open even on an odd project
            self.status.setText(tr('Analisi non riuscita: ') + str(exc))
            return None
        self._show_plan(plan)
        return plan

    def _show_plan(self, plan, palettes=True):
        self._filling = True
        try:
            self.goal_box.setCurrentIndex(max(0, self.goal_box.findData(plan['goal'])))
            if not palettes:   # same goal: the palette the user picked stays selected
                return
            names = set()
            self._presets = []
            for preset in [plan['preset']] + list(plan['alternatives']) + self.workflow.extra_presets:
                if preset['name'] not in names:
                    names.add(preset['name'])
                    self._presets.append(preset)
            self.workflow.shown = self._presets
            self._base_preset = plan['preset']
            assistant = self.workflow.assistant
            if assistant is not None and not self.accessible_box.isChecked():
                from .envirostyle.assistant.memory import masked, wants_accessible
                if wants_accessible(masked(assistant.memory, self.workflow.ignored_memory), plan['goal']):
                    self.accessible_box.blockSignals(True)
                    self.accessible_box.setChecked(True)     # the Design Memory says so; one click undoes it
                    self.accessible_box.blockSignals(False)
                    self._accessible_by_memory = True
            self.workflow.accessible = self.accessible_box.isChecked()
            self._apply_accessible()
            self.palette_box.clear()
            for i, preset in enumerate(self._presets):
                name = preset['name'] if i else preset['name'] + ' ★'
                self.palette_box.addItem(name)
            self.palette_box.setCurrentIndex(0)
        finally:
            self._filling = False
            if not palettes:
                self.refresh_preview()
        if not palettes:
            return
        n = len(self.workflow.layers)
        goal_label = tr(next(g['label'] for g in GOALS if g['id'] == plan['goal']))
        text = tr('La tua mappa: {n} layer. Obiettivo: {goal}').format(n=n, goal=goal_label)
        if plan.get('goal_source') == 'assistant':
            text += ' ' + tr('(proposto dall’assistente)')
        elif plan['goal_suggested']:
            text += ' ' + tr('(riconosciuto dai layer)')
        self.context_label.setText(text)
        self.refresh_preview()

    def refresh_preview(self):
        """Clones only. Rebuilds the After map and the per-layer summary."""
        self._timer.stop()
        if self.workflow.plan is None:
            return
        main = self.iface.mapCanvas()
        if self.workflow.bundle is not None:
            self._retired += [clone for _, clone in self.workflow.bundle.styled.values()]
        try:
            bundle = self.workflow.preview()
        except Exception as exc:
            self.status.setText(tr('Impossibile creare le anteprime: ') + str(exc))
            self._sync_buttons()
            return
        crs = main.mapSettings().destinationCrs()
        self.before_canvas.setDestinationCrs(crs)
        self.before_canvas.setCanvasColor(main.canvasColor())
        self.before_canvas.setLayers(list(self.workflow.layers))
        self.after_canvas.setDestinationCrs(crs)
        self.after_canvas.setCanvasColor(QColor(bundle.preset['colors']['background']))
        self.after_canvas.setLayers(list(bundle.layers))
        if not self._view_set:
            self._view_set = True
            self._set_extent(main.extent())
        for canvas in (self.before_canvas, self.after_canvas):
            canvas.refresh()
        self._fill_tree(bundle)
        self._critic_stale = True
        self._clear_critic(tr('Controllo in corso…'))
        self._critic_timer.start()     # always: the main view shows the top corrections without opening the tab
        note = protected_note(self.workflow.plan, tr)
        self.summary.setText(summary_line(self.workflow.plan, tr) + ('\n' + note if note else ''))   # and why
        self._show_tips()
        self._sync_assistant_bar()
        self._sync_memory_box()
        if bundle.count:
            self.status.setText(tr('Anteprima pronta: {n} layer cambiano, il progetto non è stato modificato.')
                                .format(n=bundle.count))
            if bundle.preset.get('natural_adjusted'):      # said out loud: the palette was bent, and how to undo it
                self.status.setText(self.status.text() + ' ' + tr('Verde e acqua riportati nei loro colori naturali '
                                    '(togli con «Colori originali della palette»).'))
        else:
            self.status.setText(tr('Nessun layer da migliorare automaticamente. Prova gli strumenti avanzati.'))
        self._sync_buttons()

    def _fill_tree(self, bundle):
        self._filling = True
        sources = {lyr.id(): lyr for lyr in self.workflow.layers}
        try:
            self.layer_tree.clear()
            self.layer_tree.setIconSize(QPixmap(64, 16).size())
            for row in self.workflow.plan['layers']:
                what = describe_reason(row['reason'], tr)
                extra = bundle.auto.get(row['id'])
                if extra and row['id'] in bundle.styled:
                    what += ' ' + extra[:1].upper() + extra[1:] + '.'
                item = QTreeWidgetItem([row['name'], '', MARKS.get(row['status'], '') + ' ' + tr(STATUS_LABELS[row['status']]), what])
                item.setData(0, Qt.ItemDataRole.UserRole, row['id'])
                source = sources.get(row['id'])
                if source is not None:
                    before = layer_colors(source)
                    after = layer_colors(bundle.styled[row['id']][1]) if row['id'] in bundle.styled else before
                    item.setIcon(1, swatch_icon(before, after))
                    item.setToolTip(1, ' '.join(before) + ('  →  ' + ' '.join(after) if after != before else ''))
                item.setToolTip(3, what)
                if row.get('ai'):
                    what += ' ' + describe_reason(row['ai'], tr)
                    item.setText(3, what)
                    item.setToolTip(3, what)
                if row['include']:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(0, Qt.CheckState.Unchecked if row['id'] in self.workflow.excluded
                                       else Qt.CheckState.Checked)
                elif row.get('optional'):
                    # colours may encode values: only the user's own tick includes it
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(0, Qt.CheckState.Checked if row['id'] in self.workflow.included
                                       else Qt.CheckState.Unchecked)
                item.setData(1, Qt.ItemDataRole.UserRole, bool(row.get('optional')))
                self.layer_tree.addTopLevelItem(item)
                if row['include'] and row['mode'] != 'thematic_colors' and not str(row['mode']).startswith('raster_'):
                    combo = QComboBox()
                    for key in ('water', 'green', 'built', 'roads', 'accent'):
                        combo.addItem(tr(ROLE_LABELS[key]), key)
                    combo.setCurrentIndex(max(0, combo.findData(row['role'])))
                    combo.setToolTip(tr('Correggi il ruolo: l’anteprima si aggiorna e l’assistente impara.'))
                    combo.currentIndexChanged.connect(
                        lambda _i, c=combo, lid=row['id']: self._role_changed(lid, c.currentData()))
                    self.layer_tree.setItemWidget(item, 4, combo)
            for col in (0, 1, 2):
                self.layer_tree.resizeColumnToContents(col)
        finally:
            self._filling = False

    def _role_changed(self, layer_id, role):
        if self._filling:
            return
        self.workflow.set_role(layer_id, role)
        self.workflow.set_preset(self._effective_preset())
        self._timer.start()

    # ------------------------------------------------------------ accessibility
    def _effective_preset(self):
        from .envirostyle.assistant.aesthetic import accessible_variant
        base = self._base_preset or self.workflow.plan['preset']
        if self.accessible_box.isChecked():
            return accessible_variant(base, line_roles(self.workflow.plan))
        return base

    def _apply_accessible(self):
        if self.workflow.plan is not None:
            self.workflow.set_preset(self._effective_preset())

    def _original_toggled(self, *_):
        self.workflow.natural_colors = not self.original_box.isChecked()
        if self.workflow.plan is not None:
            self.refresh_preview()

    def _accessible_toggled(self, *_):
        self._accessible_by_memory = False     # from now on it is the user's own choice
        self.workflow.accessible = self.accessible_box.isChecked()
        if self.workflow.plan is None:
            return
        self._apply_accessible()
        self.refresh_preview()

    def _show_tips(self):
        from .envirostyle.assistant.aesthetic import accessibility_tips
        base = self._base_preset or self.workflow.plan['preset']
        tips = accessibility_tips(self.workflow.plan['preset']['colors'], line_roles(self.workflow.plan))
        text = ' · '.join(describe_reason(t, tr) for t in tips[:3])
        if self.accessible_box.isChecked() and base is not self.workflow.plan['preset']:
            text = tr('Versione accessibile attiva.') + ' ' + text
        self.access_label.setText(tr('Accessibilità') + ': ' + text)

    # ------------------------------------------------------------ the Assistant
    def _sync_assistant_bar(self):
        from . import assistant_qgis
        from .envirostyle.assistant.manifest import METRICS, SIZE
        state = assistant_qgis.status()
        installed = state != 'missing'
        accuracy = METRICS['role_gold_test']['accuracy']      # titles labelled by hand, never seen before
        self.assistant_download.setVisible(state != 'ok' and self._download_reply is None)
        self.assistant_download.setText(tr('Ripara l’assistente…') if state == 'invalid'
                                        else tr('Scarica l’assistente EnviroStyle…'))
        self.assistant_download.setToolTip(tr('Circa {kb} KB. Riconosce il ruolo dei layer nel {acc} dei nomi di prova.')
                                           .format(kb=SIZE // 1024, acc=f'{accuracy:.0%}'))
        self.assistant_on.setVisible(state == 'ok')
        self.assistant_menu.setVisible(installed)
        self.assistant_on.blockSignals(True)
        self.assistant_on.setChecked(assistant_qgis.enabled())
        self.assistant_on.blockSignals(False)
        assistant = self.workflow.assistant
        talks = assistant is not None and assistant.understands_requests
        self.request_edit.setEnabled(talks)
        self.request_btn.setEnabled(talks)
        self.request_edit.setPlaceholderText(
            tr('Chiedi all’assistente, per esempio: rendi più leggibile la mappa per un report sanitario, '
               'lasciando intatte le classi di rischio') if talks else
            tr('Scarica e accendi l’assistente per scrivere richieste alla mappa.'))
        if state == 'invalid':
            self.assistant_label.setText(tr('Il file dell’assistente è danneggiato o non corrisponde: riparalo scaricandolo '
                                            'di nuovo. Intanto decidono le regole.'))
        elif not installed:
            self.assistant_label.setText(tr('Assistente EnviroStyle: un modello nostro, facoltativo, che impara dalle '
                                            'tue scelte su questo computer.'))
        elif assistant is None:
            self.assistant_label.setText(tr('Assistente spento: decidono solo le regole.'))
        else:
            self.assistant_label.setText(tr('Assistente attivo: ha imparato da {n} mappe applicate su questo computer.')
                                         .format(n=assistant.events))

    def _download_assistant(self):
        from . import assistant_qgis
        from .envirostyle.assistant.manifest import SIZE
        answer = QMessageBox.question(
            self, tr('Scarica l’assistente EnviroStyle'),
            tr('Scaricare il modello dell’assistente ({kb} KB) dalla pagina GitHub di EnviroStyle?\n\n'
               '• È un modello nostro, non un servizio online: lavora solo su questo computer.\n'
               '• Impara dalle mappe che applichi; ciò che impara resta qui e puoi cancellarlo.\n'
               '• Il file viene verificato (SHA-256) prima di usarlo.\n'
               '• Le mappe quantitative restano protette: l’assistente può solo aggiungere prudenza.')
            .format(kb=SIZE // 1024),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        from qgis.PyQt.QtWidgets import QProgressDialog
        progress = QProgressDialog(tr('Scarico l’assistente…'), tr('Annulla'), 0, 100, self)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.setValue(0)
        self.assistant_download.setEnabled(False)

        def on_progress(received, total):
            progress.setValue(min(99, int(100 * received / max(1, total))))

        def on_done(error):
            self._download_reply = None
            progress.reset()
            self.assistant_download.setEnabled(True)
            if error == 'cancelled':
                self._sync_assistant_bar()
                return
            if error:
                QMessageBox.warning(self, tr('Scarica l’assistente EnviroStyle'), tr('Download non riuscito: ') + error)
                self._sync_assistant_bar()
                return
            assistant_qgis.set_enabled(True)
            self.analyse(self._forced_goal())

        self._download_reply = assistant_qgis.start_download(on_progress, on_done)
        progress.canceled.connect(lambda: self._download_reply is not None and self._download_reply.abort())

    def _assistant_toggled(self, on):
        from . import assistant_qgis
        assistant_qgis.set_enabled(on)
        self.analyse(self._forced_goal())

    # ------------------------------------------------------------ written requests
    def _request_layers(self):
        plan = self.workflow.plan or {'layers': []}
        return [{'id': r['id'], 'name': r['name'], 'role': r['role'], 'include': bool(r['include']),
                 'optional': bool(r.get('optional')), 'protected': r['status'] == PROTECTED} for r in plan['layers']]

    def _interpret_request(self):
        from .envirostyle.assistant.conversation import describe as describe_op, interpret
        text = self.request_edit.text().strip()
        assistant = self.workflow.assistant
        if not text or assistant is None or not assistant.understands_requests:
            return
        ops = interpret(text, assistant, self._request_layers(), [p['name'] for p in self._presets])
        self._request_ops = ops
        labels = {g['id']: tr(g['label']) for g in GOALS}
        self.request_list.clear()
        for op in ops:
            item = QListWidgetItem(describe_op(op, tr, goal_label=lambda g: labels.get(g, g),
                                               role_label=lambda r: tr(ROLE_LABELS.get(r, r)) if r in ROLE_LABELS
                                               else tr({'labels': 'etichette'}.get(r, r))))
            actionable = op['op'] not in ('unknown', 'note')
            if actionable:
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if op['on'] else Qt.CheckState.Unchecked)
            else:
                item.setForeground(QColor('#8A6D1F' if op['op'] == 'unknown' else '#5F6B73'))
            self.request_list.addItem(item)
        self.request_try.setEnabled(any(op['op'] not in ('unknown', 'note') for op in ops))
        self.request_box.show()

    def _dismiss_request(self):
        self._request_ops = []
        self.request_box.hide()

    def _try_request(self):
        """The understood operations, on the preview only; Apply stays the user's decision."""
        from .envirostyle.assistant.conversation import MOOD_LABELS, emphasis_variant, keep_hue_variant, mood_variant
        ops = [op for i, op in enumerate(self._request_ops) if op['op'] not in ('unknown', 'note')
               and self.request_list.item(i).checkState() == Qt.CheckState.Checked]
        if not ops or self.workflow.plan is None:
            return
        refused = []
        for op in [o for o in ops if o['op'] == 'goal']:
            if op['goal'] != self.workflow.plan['goal']:
                self._filling = True
                self.goal_box.setCurrentIndex(max(0, self.goal_box.findData(op['goal'])))
                self._filling = False
                self._show_plan(self.workflow.change_goal(op['goal']), palettes=True)
        for op in [o for o in ops if o['op'] == 'palette']:
            index = next((i for i, p in enumerate(self._presets) if p['name'] == op['palette']), -1)
            if index >= 0:
                self._filling = True
                self.palette_box.setCurrentIndex(index)
                self._filling = False
                self._base_preset = self._presets[index]
        preset = self._base_preset or self.workflow.plan['preset']
        changed = False
        self.workflow.flat_roles = {op['role'] for op in ops if op['op'] == 'flat'}
        self.workflow.shade_roles = {op['role'] for op in ops if op['op'] == 'keep_hue'}
        for op in ops:
            if op['op'] == 'keep_hue':
                variant = keep_hue_variant(preset, op['role'])
                if variant is None:
                    continue         # already in its colour family: only the shades apply
            elif op['op'] in MOOD_LABELS and op['op'] not in ('emphasize', 'deemphasize'):
                variant = mood_variant(preset, op['op'])
            elif op['op'] in ('emphasize', 'deemphasize'):
                variant = emphasis_variant(preset, op['role'], 1 if op['op'] == 'emphasize' else -1)
            else:
                continue
            if variant is None:
                refused.append(op)
            else:
                preset, changed = variant, True
        # talking about green spaces (or water) never turns them purple: the role keeps its colour family
        from .envirostyle.assistant.conversation import NATURAL_HUE, find_roles
        from .envirostyle.assistant.features import tokens
        named = {op['role'] for op in ops if op.get('role') in NATURAL_HUE}
        named |= {r for r in find_roles(tokens(self.request_edit.text(), 60)) if r in NATURAL_HUE}
        for role in sorted(named):
            variant = keep_hue_variant(preset, role)
            if variant is not None:
                preset, changed = variant, True
        if changed:
            preset = dict(preset)
            preset['name'] = preset['variant_of'] + ' · ' + ', '.join(tr(label) for label in preset['mood_labels'])
            self._presets.append(preset)
            self._filling = True
            self.palette_box.addItem(preset['name'])
            self.palette_box.setCurrentIndex(self.palette_box.count() - 1)
            self._filling = False
            self._base_preset = preset
        for op in ops:
            if op['op'] in ('readability', 'accessible'):
                self.accessible_box.blockSignals(True)
                self.accessible_box.setChecked(True)
                self.accessible_box.blockSignals(False)
                self.workflow.accessible = True
                if op['op'] == 'readability':
                    self._auto_fix = 'high'
            elif op['op'] == 'labels_up':
                self._auto_fix = self._auto_fix or 'labels'
            elif op['op'] in ('exclude', 'protect'):
                for lid in op['ids']:
                    self.workflow.set_excluded(lid, True)
                    self.workflow.set_included(lid, False)
            elif op['op'] == 'include':
                for lid in op['ids']:
                    self.workflow.set_excluded(lid, False)
        self._apply_accessible()
        self.refresh_preview()
        self.request_box.hide()
        message = tr('Provato nell’anteprima: controlla la mappa Dopo, poi premi Applica per confermare.')
        if refused:
            message += ' ' + tr('Non ho cambiato «{what}»: avrebbe peggiorato la leggibilità.').format(
                what=', '.join(tr(MOOD_LABELS.get(o['op'], o['op'])) for o in refused))
        self.status.setText(message)

    def _show_memory(self):
        """Design Memory: the learned preferences in plain words; each can be switched off or forgotten."""
        from . import assistant_qgis
        from .envirostyle.assistant import memory as design_memory
        assistant = self.workflow.assistant
        if assistant is None:
            QMessageBox.information(self, tr('Memoria di design'), tr('Accendi l’assistente per usare la memoria di design.'))
            return
        labels = {g['id']: tr(g['label']) for g in GOALS}
        dialog = QDialog(self)
        dialog.setWindowTitle(tr('Memoria di design'))
        dialog.resize(560, 380)
        lay = QVBoxLayout(dialog)
        intro = QLabel(tr('Ecco cosa l’assistente ha capito dei tuoi gusti. Togli la spunta a una frase per non usarla '
                          'più nelle proposte, oppure dimenticala. Le regole di sicurezza restano sempre valide.'))
        intro.setWordWrap(True)
        lay.addWidget(intro)
        listing = QListWidget()
        lay.addWidget(listing, 1)

        def fill():
            listing.blockSignals(True)
            listing.clear()
            for statement in design_memory.statements(assistant.memory):
                text = design_memory.describe(statement, tr, goal_label=lambda g: labels.get(g, g),
                                              role_label=lambda r: tr(ROLE_LABELS.get(r, r)))
                item = QListWidgetItem(text)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if statement['on'] else Qt.CheckState.Unchecked)
                item.setData(Qt.ItemDataRole.UserRole, statement['id'])
                listing.addItem(item)
            if not listing.count():
                listing.addItem(tr('Ancora niente: la memoria si riempie applicando e annullando proposte.'))
            listing.blockSignals(False)

        def toggled(item):
            sid = item.data(Qt.ItemDataRole.UserRole)
            if sid:
                design_memory.set_on(assistant.memory, sid, item.checkState() == Qt.CheckState.Checked)
                assistant_qgis.save_local(assistant)

        def forget_selected():
            item = listing.currentItem()
            sid = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
            if sid:
                design_memory.forget(assistant.memory, sid)
                assistant_qgis.save_local(assistant)
                fill()

        listing.itemChanged.connect(toggled)
        row = QHBoxLayout()
        forget_btn = QPushButton(tr('Dimentica la frase selezionata'))
        forget_btn.clicked.connect(forget_selected)
        row.addWidget(forget_btn)
        row.addStretch(1)
        close = QPushButton(tr('Chiudi'))
        close.clicked.connect(dialog.accept)
        row.addWidget(close)
        lay.addLayout(row)
        fill()
        dialog.exec()
        self.analyse(self._forced_goal())     # palettes re-ranked with the edited memory

    def _export_examples(self):
        """Save the confirmed examples to a file the user can choose to send; nothing is uploaded."""
        import json
        from qgis.PyQt.QtWidgets import QFileDialog
        assistant = self.workflow.assistant
        data = assistant.contribution() if assistant is not None else {'examples': []}
        if not data['examples']:
            QMessageBox.information(self, tr('Esempi'), tr('Non ci sono ancora esempi: applica qualche proposta e riprova.'))
            return
        box = QMessageBox(self)
        box.setWindowTitle(tr('Esempi'))
        box.setText(tr('Il file contiene {n} esempi: nomi dei layer, nomi dei campi, tipo di geometria e il ruolo che hai confermato. '
                       'Nessuna coordinata, nessun valore, nessun percorso. Controlla i nomi: se uno è riservato, non inviare il file.').format(n=len(data['examples'])))
        box.setDetailedText('\n'.join(f"{e['role'] or e['part']:9} {e['name']}  [{', '.join(e['fields'][:8])}]" for e in data['examples']))
        box.setStandardButtons(QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Cancel)
        if box.exec() != QMessageBox.StandardButton.Save:
            return
        path, _ = QFileDialog.getSaveFileName(self, tr('Esempi'), 'envirostyle-esempi.json', 'JSON (*.json)')
        if path:
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump(data, fh, ensure_ascii=False, indent=1)

    def _forget_assistant(self):
        from . import assistant_qgis
        assistant_qgis.forget()
        self.analyse(self._forced_goal())

    def _remove_assistant(self):
        from . import assistant_qgis
        assistant_qgis.uninstall()
        self.analyse(self._forced_goal())

    def _forced_goal(self):
        plan = self.workflow.plan
        return plan['goal'] if plan and not plan['goal_suggested'] else None

    def _goal_changed(self, *_):
        if self._filling or self.workflow.plan is None:
            return
        self._show_plan(self.workflow.change_goal(self.goal_box.currentData()))

    def _palette_changed(self, index):
        if self._filling or not (0 <= index < len(self._presets)):
            return
        self._base_preset = self._presets[index]
        self._apply_accessible()
        self.refresh_preview()

    def _layer_toggled(self, item, column):
        if self._filling or column != 0:
            return
        lid = item.data(0, Qt.ItemDataRole.UserRole)
        ticked = item.checkState(0) == Qt.CheckState.Checked
        if item.data(1, Qt.ItemDataRole.UserRole):
            self.workflow.set_included(lid, ticked)
        else:
            self.workflow.set_excluded(lid, not ticked)
        self._timer.start()

    def _sync(self, origin, other):
        if self._syncing:
            return     # the other map's answer: without this guard the two maps bounce forever
        self._syncing = True
        try:
            if other.extent() != origin.extent():
                other.setExtent(origin.extent())
                other.refresh()
        finally:
            self._syncing = False

    def _set_extent(self, extent):
        self._syncing = True
        try:
            for canvas in (self.before_canvas, self.after_canvas):
                canvas.setExtent(extent)
        finally:
            self._syncing = False

    def _reset_view(self):
        self._set_extent(self.iface.mapCanvas().extent())
        for canvas in (self.before_canvas, self.after_canvas):
            canvas.refresh()

    def _release_retired(self):
        """The After map finished drawing the new preview: the old clones can go."""
        self._retired.clear()

    # ------------------------------------------------------------ Map Critic
    def _clear_critic(self, text):
        self._filling = True
        try:
            self.critic_tree.clear()
        finally:
            self._filling = False
        self._findings = []
        self._show_balance(None)
        self.critic_label.setText(text)
        self.tabs.setTabText(1, tr('Map Critic'))
        self._fill_top_fixes(text)

    def _show_balance(self, balance):
        """Map Colour Balance: real proportions, the chosen or closest classic scheme, and where the eye goes."""
        self._balance = balance
        scheme = self.scheme_combo.currentData()
        if balance:
            balance = against(balance, scheme)
        self.balance_bar.set_result(balance)
        for widget in (self.balance_label, self.scheme_combo, self.balance_bar):
            widget.setVisible(bool(balance))
        if not balance:
            return
        shares = ' / '.join(f'{round(100 * v)}' for v in balance['shares'])
        text = tr('Bilanciamento colori: {shares} (dominante / secondario / accento), vicino a {scheme}: {score}/100.' if scheme is None
                  else 'Bilanciamento colori: {shares} (dominante / secondario / accento), obiettivo {scheme}: {score}/100.').format(
            shares=shares, scheme=balance['scheme'], score=balance['score'])
        if scheme is not None:
            gaps = [f'{round(100 * (s - t)):+d}' for s, t in zip(balance['shares'], balance['target'])]
            text += ' ' + tr('Differenza in punti: dominante {d}, secondario {s}, accento {a}.').format(
                d=gaps[0], s=gaps[1], a=gaps[2])
        area, weight = balance['shares'][2], balance['weights'][2]
        if weight > area * 1.5 and weight >= .15:
            text += ' ' + tr('L’accento occupa il {area} della vista ma attira il {weight} dell’attenzione.').format(
                area=f'{area:.0%}', weight=f'{weight:.0%}')
        self.balance_label.setText(text)

    # ------------------------------------------------------------ Design Memory, made visible
    def _sync_memory_box(self):
        """Say which remembered preferences shaped the proposal; stay silent when none did."""
        from .envirostyle.assistant.memory import describe_influence
        notes = []
        shown = self._base_preset or (self.workflow.plan or {}).get('preset')
        if shown is not None:
            self.workflow.accessible = self.accessible_box.isChecked()
            notes = self.workflow.memory_notes(shown) if shown is self.workflow.plan['preset'] or \
                shown.get('name') == self.workflow.plan['preset'].get('name') else []
        labels = {g['id']: tr(g['label']) for g in GOALS}
        for row, note in zip_longest(self._memory_rows, notes[:MEMORY_ROWS]):
            if note is None:
                row.setVisible(False)
                row.statement_id = None
                continue
            statement, ignored = note
            row.statement_id = statement['id']
            row.label.setText(describe_influence(statement, tr, goal_label=lambda g: labels.get(g, g)))
            row.ignore.blockSignals(True)
            row.ignore.setChecked(ignored)
            row.ignore.blockSignals(False)
            row.setVisible(True)
        self.memory_box.setVisible(bool(notes))

    def _memory_ignored(self, row, on):
        if row.statement_id is None or self.workflow.plan is None:
            return
        if on and row.statement_id.split(':')[1] == 'accessible' and self._accessible_by_memory:
            self.accessible_box.setChecked(False)      # it was ticked only because of this preference
            self._accessible_by_memory = False
        self._show_plan(self.workflow.ignore_memory(row.statement_id, on))

    def _view_moved(self):
        """The critique describes one view: when the user moves, it is redone, never reused for another view."""
        if self.workflow.bundle is None or not self.isVisible() or self._critic_extent is None:
            return
        if self.after_canvas.extent() != self._critic_extent:
            self._critic_timer.start()
            self.fix_head.setText(tr('Hai cambiato inquadratura: ricontrollo la vista attuale…'))

    def _fill_top_fixes(self, head, findings=()):
        """The most serious corrections (already sorted by severity) as tickable rows in the main view."""
        self.fix_head.setText(head)
        for row, finding in zip_longest(self._fix_rows, list(findings)[:TOP_FIXES]):
            if finding is None:
                row.setVisible(False)
                continue
            problem, fix = describe_finding(finding, tr)
            row.blockSignals(True)
            row.setText(SEVERITY_MARKS[finding['severity']] + '  ' + problem + ' — ' + fix)
            row.setToolTip(problem + '\n' + fix)
            row.setChecked(finding['id'] in self.workflow.fixes)
            row.setProperty('finding_index', self._findings.index(finding))
            row.blockSignals(False)
            row.setVisible(True)

    def _top_fix_toggled(self, row, on):
        index = row.property('finding_index')
        if index is None or self._filling or index >= len(self._findings):
            return
        item = self.critic_tree.topLevelItem(index)
        if item is not None:     # the tab's checkbox does the work; both lists stay in step
            item.setCheckState(0, Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
            if (item.checkState(0) == Qt.CheckState.Checked) != on:    # the fix could not be applied
                row.blockSignals(True)
                row.setChecked(False)
                row.blockSignals(False)
                row.setToolTip(tr('Questa correzione non si può applicare a questo layer.'))

    def _tab_changed(self, index):
        if index == 1 and self._critic_stale:
            self.critic_label.setText(tr('Controllo in corso…'))
            self._critic_timer.start()

    def run_critic(self):
        self._critic_stale = False
        bundle = self.workflow.bundle
        if bundle is None or not self.isVisible():
            return
        id_map = {clone.id(): lid for lid, (_src, clone) in bundle.styled.items()}
        self.critic_label.setText(tr('Controllo in corso…'))
        self._critic_extent = QgsRectangle(self.after_canvas.extent())
        protected = [row['id'] for row in (self.workflow.plan or {}).get('layers', ()) if row.get('status') == PROTECTED]
        self.critic.run(self.after_canvas, list(bundle.layers), id_map, bundle.preset['colors']['background'], protected)
        self._run_baseline()

    @staticmethod
    def _view_key(canvas):
        e = canvas.extent()
        return tuple(round(v, 6) for v in (e.xMinimum(), e.yMinimum(), e.xMaximum(), e.yMaximum()))

    def _run_baseline(self):
        """The critique of the untouched map for this view: kept, so Apply can compare against it."""
        key = self._view_key(self.before_canvas)
        if self._baseline is not None and self._baseline['extent'] == key:
            return
        self._baseline, self._baseline_extent = None, key
        layers = list(self.workflow.layers)
        self.critic_base.run(self.before_canvas, layers, {lyr.id(): lyr.id() for lyr in layers},
                             self.before_canvas.canvasColor().name())

    def _baseline_done(self, result):
        if self._baseline_extent != self._view_key(self.before_canvas):
            return      # the view moved while it worked: that answer is about another view
        self._baseline = self._critic_snapshot(result, self._baseline_extent)

    def _critic_snapshot(self, result, extent):
        from .envirostyle.change_report import critic_entries
        return {'extent': extent, 'error': result.get('error'), 'balance': result.get('balance'),
                'entries': critic_entries(result.get('findings', ()), describe_finding, tr)}

    def _critic_done(self, result):
        if self.workflow.bundle is None:
            return
        if self._critic_extent is not None and self.after_canvas.extent() != self._critic_extent:
            self._critic_timer.start()     # the user moved while it worked: this answer is about another view
            return
        applied = {f['id']: f for f in self._findings if f['id'] in self.workflow.fixes}
        findings = list(applied.values()) + [f for f in result.get('findings', ())
                                             if not any(f['check'] == a['check'] and f['layers'] == a['layers']
                                                        for a in applied.values())]
        self._findings = findings
        self._show_balance(result.get('balance'))
        self._filling = True
        try:
            self.critic_tree.clear()
            for index, finding in enumerate(findings):
                problem, fix = describe_finding(finding, tr)
                item = QTreeWidgetItem([SEVERITY_MARKS[finding['severity']] + '  ' + problem, fix])
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(0, Qt.CheckState.Checked if finding['id'] in self.workflow.fixes else Qt.CheckState.Unchecked)
                item.setData(0, Qt.ItemDataRole.UserRole, index)
                item.setToolTip(0, problem)
                item.setToolTip(1, fix)
                self.critic_tree.addTopLevelItem(item)
        finally:
            self._filling = False
        if self._auto_fix:
            wanted = self._auto_fix
            self._auto_fix = None
            for index, finding in enumerate(findings):
                take = (finding['severity'] == 'high' and wanted == 'high') or finding['check'].startswith('label_')
                if take and finding['id'] not in self.workflow.fixes and self.workflow.toggle_fix(finding, True):
                    self._filling = True
                    self.critic_tree.topLevelItem(index).setCheckState(0, Qt.CheckState.Checked)
                    self._filling = False
            if self.workflow.bundle is not None:
                self.after_canvas.setLayers(list(self.workflow.bundle.layers))
                self.after_canvas.refresh()
                self._fill_tree(self.workflow.bundle)
                self._sync_buttons()
        open_count = sum(1 for f in findings if f['id'] not in self.workflow.fixes)
        if result.get('error'):
            self.critic_label.setText(tr('Controllo non riuscito: ') + result['error'])
        elif not findings:
            self.critic_label.setText(tr('Nessun problema evidente in questa vista. Spostati o cambia zoom e premi Ricontrolla.'))
        else:
            self.critic_label.setText(tr('{n} cose da migliorare in questa vista: spunta una correzione per vederla nella mappa Dopo; '
                                         'Applica la aggiunge alle modifiche.').format(n=open_count))
        self.tabs.setTabText(1, tr('Map Critic') + (f' ({open_count})' if open_count else ''))
        if result.get('error'):
            head = tr('Controllo non riuscito: ') + result['error']
        elif not findings:
            head = tr('Nessun problema evidente in questa inquadratura. Spostati o cambia zoom: il controllo si rifà da solo.')
        else:
            head = tr('Correzioni suggerite per questa inquadratura ({shown} di {n}): spunta per provarle nella mappa Dopo.'
                      ).format(shown=min(TOP_FIXES, len(findings)), n=len(findings))
        self._fill_top_fixes(head, findings)

    def _fix_toggled(self, item, column):
        if self._filling or column != 0 or self.workflow.bundle is None:
            return
        finding = self._findings[item.data(0, Qt.ItemDataRole.UserRole)]
        bundle = self.workflow.bundle
        self._retired += list(bundle.layers)
        on = item.checkState(0) == Qt.CheckState.Checked
        if not self.workflow.toggle_fix(finding, on):
            self._filling = True
            item.setCheckState(0, Qt.CheckState.Unchecked)
            item.setToolTip(1, tr('Questa correzione non si può applicare a questo layer.'))
            self._filling = False
            return
        self.after_canvas.setLayers(list(bundle.layers))
        self.after_canvas.refresh()
        self._fill_tree(bundle)
        self._sync_buttons()
        for row in self._fix_rows:      # the main view mirrors the tab
            index = row.property('finding_index')
            if row.isVisible() and index is not None and index < len(self._findings):
                row.blockSignals(True)
                row.setChecked(self._findings[index]['id'] in self.workflow.fixes)
                row.blockSignals(False)

    def _sync_buttons(self):
        bundle = self.workflow.bundle
        n = bundle.count if bundle is not None else 0
        self.apply_btn.setEnabled(n > 0)
        self.apply_btn.setText(tr('Applica alla mappa ({n} layer)').format(n=n) if n else tr('Applica alla mappa'))
        self.undo_btn.setEnabled(self.workflow.can_undo)

    # ------------------------------------------------------------ apply
    def apply(self):
        base = self._baseline
        self._frozen_base = base if base is not None and base['extent'] == self._view_key(self.before_canvas) else None
        try:
            result = self.workflow.apply()
        except Exception as exc:
            # commit verifies everything first and rolls back on any error
            self.status.setText(tr('Nessuna modifica applicata: ') + str(exc))
            self._sync_buttons()
            return None
        self.status.setText(tr('Applicato «{name}» a {n} layer. Puoi annullare in un clic.')
                            .format(name=result['preset'], n=len(result['applied'])))
        if self.on_applied:
            self.on_applied()
        self._baseline = None      # the untouched map is gone: later comparisons start from these styles
        self.show_verification()
        self._start_post_critic()
        self.refresh_preview()
        return result

    def _start_post_critic(self):
        """The same critique, on the same view, now on the changed project layers."""
        layers = list(self.workflow.layers)
        self._post_extent = self._view_key(self.before_canvas)
        self.critic_post.run(self.before_canvas, layers, {lyr.id(): lyr.id() for lyr in layers},
                             self.before_canvas.canvasColor().name())

    def _post_done(self, result):
        if self._post_extent is None or self.workflow.last_report is None:
            return
        self._render_report(self._critic_snapshot(result, self._post_extent))

    def _render_report(self, critic_after=None):
        from .envirostyle.change_report import report_html
        labels = {g['id']: tr(g['label']) for g in GOALS}
        report = self.workflow.finish_report(self._readiness_after, self._frozen_base, critic_after, tr,
                                             goal_label=lambda g: labels.get(g, g), scheme=self.scheme_combo.currentData())
        if report is not None:
            self.report_view.setHtml(report_html(report, tr))

    def show_verification(self):
        """Read-only Map Readiness Check with its reasons; the Kit is only offered."""
        from .envirostyle.readiness import VERDICTS
        try:
            report = self.workflow.verify()
        except Exception as exc:
            self.verify_label.setText(tr('Controllo non riuscito: ') + str(exc))
            self.verify_box.show()
            return None
        marks = {'blocking': '⛔', 'review': '⚠', 'ready': '✓'}
        self.verify_label.setText(marks[report['status']] + '  ' + tr(VERDICTS[report['status']]))
        self._readiness_after = report
        self._render_report(None)       # decisions and the project check now; the view check follows
        self.verify_box.show()
        return report

    def undo(self):
        try:
            self.workflow.undo()
            self.status.setText(tr('Stili precedenti ripristinati sui layer modificati.'))
        except Exception as exc:
            self.status.setText(tr('Ripristino fallito') + ': ' + str(exc))
        self.verify_box.hide()
        self.workflow.last_report = None
        self._frozen_base = self._post_extent = None
        self.critic_post.cancel()
        if self.on_applied:
            self.on_applied()
        self.refresh_preview()

    def _advanced(self):
        if self.on_advanced:
            self.on_advanced()

    def showEvent(self, event):
        super().showEvent(event)
        self._view_set = False     # a new opening starts from QGIS' current view
        goal = self._forced_goal()
        QTimer.singleShot(0, lambda: self.reopen(goal))

    def reopen(self, goal=None):
        """Read the map again only if its layers changed; otherwise rebuild the preview from the current styles."""
        if self.workflow.plan is not None and not self.workflow.layers_changed():
            self._show_plan(self.workflow.plan)
            return self.workflow.plan
        return self.analyse(goal)

    def closeEvent(self, event):
        self._timer.stop()
        self._critic_timer.stop()
        self.critic.cancel()
        self.critic_base.cancel()
        self.critic_post.cancel()
        for canvas in (self.before_canvas, self.after_canvas):
            canvas.stopRendering()
            canvas.setLayers([])
        self.workflow.bundle = None
        self._retired.clear()
        super().closeEvent(event)
