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
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QMenu, QMessageBox, QToolButton, QFrame, QHBoxLayout, QLabel, QListWidget, QPushButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QHeaderView,
)
from qgis.gui import QgsMapCanvas

from .envirostyle.map_goals import GOALS
from .envirostyle.smart_workflow import (
    NEEDS_REVIEW, PROPOSED, PROTECTED, ROLE_LABELS, STATUS_LABELS, describe_reason, line_roles, summary_line,
)
from .i18n import tr
from .ui_theme import qss, qt_tokens

MARKS = {PROPOSED: '✓', NEEDS_REVIEW: '?', PROTECTED: '🔒', 'skipped': '–'}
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
        self._filling = False
        self._presets = []
        self._base_preset = None
        self.workflow.extra_presets = theme_presets()
        self.setWindowTitle(tr('Migliora la mia mappa'))
        self.resize(1080, 720)
        self.setStyleSheet(qss(qt_tokens(iface.mainWindow() if iface else self)))
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.refresh_preview)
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
        menu.addAction(tr('Esporta esempi per migliorare l’assistente…'), self._export_examples)
        menu.addAction(tr('Dimentica ciò che ha imparato su questo computer'), self._forget_assistant)
        menu.addAction(tr('Rimuovi l’assistente'), self._remove_assistant)
        self.assistant_menu.setMenu(menu)
        bar.addWidget(self.assistant_menu)
        v.addLayout(bar)
        maps = QHBoxLayout()
        self.before_canvas, self.after_canvas = QgsMapCanvas(self), QgsMapCanvas(self)
        for title, canvas in ((tr('Prima'), self.before_canvas), (tr('Dopo'), self.after_canvas)):
            col = QVBoxLayout()
            label = QLabel(title)
            label.setObjectName('SectionLabel')
            col.addWidget(label)
            canvas.setMinimumHeight(230)
            canvas.enableAntiAliasing(True)
            col.addWidget(canvas, 1)
            maps.addLayout(col, 1)
        self.before_canvas.extentsChanged.connect(lambda: self._sync(self.before_canvas, self.after_canvas))
        self.after_canvas.extentsChanged.connect(lambda: self._sync(self.after_canvas, self.before_canvas))
        v.addLayout(maps, 3)

        self.summary = QLabel('')
        self.summary.setObjectName('SectionLabel')
        v.addWidget(self.summary)
        self.layer_tree = QTreeWidget()
        self.layer_tree.setHeaderLabels([tr('Layer'), tr('Stato'), tr('Cosa succede'), tr('Ruolo')])
        self.layer_tree.setRootIsDecorated(False)
        self.layer_tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.layer_tree.itemChanged.connect(self._layer_toggled)
        v.addWidget(self.layer_tree, 2)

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
        v.addLayout(access)

        self.verify_box = QFrame()
        self.verify_box.setObjectName('SuggestionBar')
        vb = QVBoxLayout(self.verify_box)
        vb.setContentsMargins(10, 6, 10, 6)
        self.verify_label = QLabel('')
        self.verify_label.setWordWrap(True)
        vb.addWidget(self.verify_label)
        self.verify_list = QListWidget()
        self.verify_list.setMaximumHeight(90)
        vb.addWidget(self.verify_list)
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
        for canvas in (self.before_canvas, self.after_canvas):
            canvas.setExtent(main.extent())
            canvas.refresh()
        self._fill_tree(bundle)
        self.summary.setText(summary_line(self.workflow.plan, tr))
        self._show_tips()
        self._sync_assistant_bar()
        if bundle.count:
            self.status.setText(tr('Anteprima pronta: {n} layer cambiano, il progetto non è stato modificato.')
                                .format(n=bundle.count))
        else:
            self.status.setText(tr('Nessun layer da migliorare automaticamente. Prova gli strumenti avanzati.'))
        self._sync_buttons()

    def _fill_tree(self, bundle):
        self._filling = True
        try:
            self.layer_tree.clear()
            for row in self.workflow.plan['layers']:
                what = describe_reason(row['reason'], tr)
                extra = bundle.auto.get(row['id'])
                if extra and row['id'] in bundle.styled:
                    what += ' ' + extra[:1].upper() + extra[1:] + '.'
                item = QTreeWidgetItem([row['name'], MARKS.get(row['status'], '') + ' ' + tr(STATUS_LABELS[row['status']]), what])
                item.setData(0, Qt.ItemDataRole.UserRole, row['id'])
                item.setToolTip(2, what)
                if row.get('ai'):
                    what += ' ' + describe_reason(row['ai'], tr)
                    item.setText(2, what)
                    item.setToolTip(2, what)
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
                    self.layer_tree.setItemWidget(item, 3, combo)
            self.layer_tree.resizeColumnToContents(0)
            self.layer_tree.resizeColumnToContents(1)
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

    def _accessible_toggled(self, *_):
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
        installed = assistant_qgis.installed()
        self.assistant_download.setVisible(not installed)
        self.assistant_download.setToolTip(tr('Circa {kb} KB. Riconosce il ruolo dei layer nel {acc} dei nomi di prova.')
                                           .format(kb=SIZE // 1024, acc=f'{METRICS["role_heldout_accuracy"]:.0%}'))
        self.assistant_on.setVisible(installed)
        self.assistant_menu.setVisible(installed)
        self.assistant_on.blockSignals(True)
        self.assistant_on.setChecked(assistant_qgis.enabled())
        self.assistant_on.blockSignals(False)
        assistant = self.workflow.assistant
        if not installed:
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
        try:
            assistant_qgis.download()
            assistant_qgis.set_enabled(True)
        except Exception as exc:
            QMessageBox.warning(self, tr('Scarica l’assistente EnviroStyle'), tr('Download non riuscito: ') + str(exc))
            return
        self.analyse(self._forced_goal())

    def _assistant_toggled(self, on):
        from . import assistant_qgis
        assistant_qgis.set_enabled(on)
        self.analyse(self._forced_goal())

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
        box.setDetailedText('\n'.join(f"{e['role']:9} {e['name']}  [{', '.join(e['fields'][:8])}]" for e in data['examples']))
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
        if other.extent() != origin.extent():
            other.setExtent(origin.extent())
            other.refresh()

    def _sync_buttons(self):
        bundle = self.workflow.bundle
        n = bundle.count if bundle is not None else 0
        self.apply_btn.setEnabled(n > 0)
        self.apply_btn.setText(tr('Applica alla mappa ({n} layer)').format(n=n) if n else tr('Applica alla mappa'))
        self.undo_btn.setEnabled(self.workflow.can_undo)

    # ------------------------------------------------------------ apply
    def apply(self):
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
        self.show_verification()
        self.refresh_preview()
        return result

    def show_verification(self):
        """Read-only Map Readiness Check with its reasons; the Kit is only offered."""
        from .envirostyle.readiness import VERDICTS, item_title
        try:
            report = self.workflow.verify()
        except Exception as exc:
            self.verify_label.setText(tr('Controllo non riuscito: ') + str(exc))
            self.verify_box.show()
            return None
        marks = {'blocking': '⛔', 'review': '⚠', 'ready': '✓'}
        self.verify_label.setText(marks[report['status']] + '  ' + tr(VERDICTS[report['status']]))
        self.verify_list.clear()
        for item in report['items'][:30]:
            self.verify_list.addItem(f'{marks[item["status"]]}  {item_title(item, tr)}')
        self.verify_list.setVisible(bool(report['items']))
        self.verify_box.show()
        return report

    def undo(self):
        try:
            self.workflow.undo()
            self.status.setText(tr('Stili precedenti ripristinati sui layer modificati.'))
        except Exception as exc:
            self.status.setText(tr('Ripristino fallito') + ': ' + str(exc))
        self.verify_box.hide()
        if self.on_applied:
            self.on_applied()
        self.refresh_preview()

    def _advanced(self):
        if self.on_advanced:
            self.on_advanced()

    def showEvent(self, event):
        super().showEvent(event)
        # the project may have changed while the window was closed
        goal = self._forced_goal()
        QTimer.singleShot(0, lambda: self.analyse(goal))

    def closeEvent(self, event):
        self._timer.stop()
        for canvas in (self.before_canvas, self.after_canvas):
            canvas.stopRendering()
            canvas.setLayers([])
        self.workflow.bundle = None
        self._retired.clear()
        super().closeEvent(event)
