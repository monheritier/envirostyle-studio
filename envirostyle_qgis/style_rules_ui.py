"""House style rules and coherent series: one window to write the rules and check maps against them.

Rules start from a map that already looks right ("From this map"), can be edited in the table and
saved as a small JSON file to share. A check only reads. A correction changes the styles of the open
map, with undo, or writes a corrected copy beside a project of the folder: originals are never written.
"""
from __future__ import annotations

from pathlib import Path

from qgis.PyQt.QtCore import QSettings, QSize, Qt
from qgis.PyQt.QtGui import QColor, QIcon, QPixmap
from qgis.PyQt.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QGridLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget,
    QVBoxLayout, QWidget,
)
from qgis.core import QgsMapRendererParallelJob, QgsMapSettings, QgsProject

from .envirostyle.colour_balance import SCHEMES
from .envirostyle.style_rules import (
    SCHEMA, check_folder, check_project, check_series, clean_rules, load_rules, project_files, read_style,
    report_html, rules_from_project, save_rules, summary, without_replaced,
)
from .i18n import tr
from .problems_ui import Fixer, ProblemList, rule_problem
from .ui_theme import problem_style, qss, qt_tokens

SETTING = 'style_rules_path'


def last_rules():
    """The rules file saved or opened last, or None: Verify checks the map against it too."""
    path = str(QSettings('EnviroStyle', 'Studio').value(SETTING, '') or '')
    try:
        return load_rules(path) if path and Path(path).is_file() else None
    except (ValueError, OSError):       # it changed or moved: no rules, not an error on every check
        return None


# ------------------------------------------------------------------ measuring a drawn map
def _measure(settings):
    from .critic_qgis import RENDER_WIDTH, _image_bytes
    from .envirostyle.colour_balance import measure
    from .envirostyle.critic import _key_hex, _Lab, scan_image
    extent = settings.extent()
    if extent.isEmpty() or not settings.layers():
        return None
    ratio = max(.3, min(3, extent.height() / extent.width()))
    settings.setOutputSize(QSize(RENDER_WIDTH, int(RENDER_WIDTH * ratio)))
    job = QgsMapRendererParallelJob(settings)
    job.start()
    job.waitForFinished()
    scan = scan_image(_image_bytes(job.renderedImage()), _Lab())
    background = settings.backgroundColor().name()
    return measure([(background if key == -1 else _key_hex(key), n / scan['total']) for key, n in scan['counts'].items()])


def measure_canvas(canvas):
    settings = QgsMapSettings(canvas.mapSettings())
    settings.setBackgroundColor(canvas.canvasColor())
    return _measure(settings)


def measure_file(path):
    """Colour balance of a saved project at its default view; None when any of its layers cannot be drawn."""
    project = QgsProject()
    try:
        if not project.read(str(path)):
            return None
        layers = [lyr for lyr in project.layerTreeRoot().layerOrder() if project.layerTreeRoot().findLayer(lyr.id()).isVisible()]
        if not layers or not all(lyr.isValid() for lyr in layers):
            return None
        settings = QgsMapSettings()
        settings.setTransformContext(project.transformContext())
        settings.setDestinationCrs(project.crs())
        settings.setLayers(layers)
        settings.setBackgroundColor(project.backgroundColor())
        view = project.viewSettings()
        extent = view.defaultViewExtent()
        settings.setExtent(extent if not extent.isEmpty() else view.fullExtent())
        return _measure(settings)
    finally:
        project.clear()


def live_project(canvas):
    """The open map, unsaved styles included, as read_project() would give it."""
    from .archimap_qgis import live_layers
    from .legend_export_qgis import collect_visible_layers
    name = QgsProject.instance().title().strip() or QgsProject.instance().baseName() or tr('Mappa aperta')
    return {'name': name, 'path': '', 'background': canvas.canvasColor().name(),
            'layers': live_layers(collect_visible_layers(canvas), read_style)}


def _swatch(color):
    pix = QPixmap(18, 14)
    pix.fill(QColor(color))
    return QIcon(pix)


class StyleRulesDialog(QDialog):
    """Two pages: the rules, and the problems found with a remedy on every row."""

    def __init__(self, iface, parent=None):
        super().__init__(parent or iface.mainWindow())
        self.iface = iface
        self.report = None
        self.fixer = Fixer()
        self.folder = None          # the folder checked last; None = the open map
        self.setWindowTitle(tr('EnviroStyle - Regole di stile e serie coerente'))
        self.resize(760, 620)
        tokens = qt_tokens(iface.mainWindow() or self)
        self.setObjectName('EnviroStyleMakeover_v120')      # the shared window style
        self.setStyleSheet(qss(tokens) + problem_style(tokens))
        v = QVBoxLayout(self)
        v.setSpacing(10)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self._rules_page(), tr('Regole'))
        self.tabs.addTab(self._problems_page(), tr('Problemi'))
        v.addWidget(self.tabs, 1)
        self.status = QLabel('')
        self.status.setWordWrap(True)
        v.addWidget(self.status)
        row = QHBoxLayout()
        self.folder_btn = QPushButton(tr('Controlla una cartella…'))
        self.folder_btn.setToolTip(tr('Tutti i progetti .qgs e .qgz: rispetto alle regole e tra loro (stesso significato, stesso colore)'))
        self.folder_btn.clicked.connect(lambda _on=False: self.check_folder())
        self.check_btn = QPushButton(tr('Controlla questa mappa'))
        self.check_btn.setObjectName('PrimaryButton')
        self.check_btn.clicked.connect(lambda _on=False: self.check_map())
        row.addStretch(1)
        for button in (self.folder_btn, self.check_btn):
            button.setMinimumHeight(34)
            row.addWidget(button)
        v.addLayout(row)
        rules = last_rules()
        if rules:
            self.set_rules(rules)

    def _rules_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 10, 0, 0)
        row = QHBoxLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr('Nome delle regole, es. Comune, stile 2027'))
        self.name.setAccessibleName(tr('Regole'))
        row.addWidget(self.name, 1)
        for text, slot in ((tr('Apri…'), self.open_rules), (tr('Salva…'), self.save_rules)):
            button = QPushButton(text)
            button.clicked.connect(lambda _on=False, s=slot: s())
            row.addWidget(button)
        v.addLayout(row)

        self.empty = QWidget()
        box = QVBoxLayout(self.empty)
        box.addStretch(1)
        words = QLabel(tr('Nessun colore obbligatorio. Parti da una mappa che ha già i colori giusti: '
                          'ogni voce diventa una regola, poi togli quelle che non servono.'))
        words.setWordWrap(True)
        words.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(words)
        start = QPushButton(tr('Prendi i colori da questa mappa'))
        start.clicked.connect(lambda _on=False: self.from_map())
        box.addWidget(start, 0, Qt.AlignmentFlag.AlignHCenter)
        box.addStretch(1)
        v.addWidget(self.empty, 1)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr('Significato'), tr('Altri nomi, separati da virgola'), tr('Colore')])
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.cellDoubleClicked.connect(self._pick_color)
        v.addWidget(self.table, 1)
        row = QHBoxLayout()
        for text, slot in ((tr('Aggiungi'), self._add_empty), (tr('Togli'), self._remove)):
            button = QPushButton(text)
            button.clicked.connect(lambda _on=False, s=slot: s())
            row.addWidget(button)
        row.addStretch(1)
        v.addLayout(row)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        self.lines = self._contrast(grid, 0, tr('Contrasto linee e punti'), 3)
        self.labels = self._contrast(grid, 2, tr('Contrasto etichette'), 4.5)
        self.proportions = QCheckBox(tr('Proporzioni dei colori'))
        grid.addWidget(self.proportions, 1, 0)
        self.scheme = QComboBox()
        self.scheme.addItems(list(SCHEMES))
        grid.addWidget(self.scheme, 1, 1)
        grid.addWidget(QLabel(tr('punteggio minimo')), 1, 2)
        self.score = QSpinBox()
        self.score.setRange(0, 100)
        self.score.setValue(80)
        grid.addWidget(self.score, 1, 3)
        grid.setColumnStretch(4, 1)
        for widget in (self.scheme, self.score):
            widget.setEnabled(False)
            self.proportions.toggled.connect(widget.setEnabled)
        v.addLayout(grid)
        self._sync_empty()
        return page

    def _problems_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 10, 0, 0)
        self.list = ProblemList(self.fix)
        self.list.show_groups([], tr('Controlla questa mappa o una cartella: qui compare ogni differenza, con la correzione.'))
        v.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.save_report_btn = QPushButton(tr('Salva il resoconto…'))
        self.save_report_btn.setEnabled(False)
        self.save_report_btn.clicked.connect(lambda _on=False: self.save_report())
        row.addWidget(self.save_report_btn)
        row.addStretch(1)
        self.undo_btn = QPushButton(tr('Annulla correzione'))
        self.undo_btn.clicked.connect(lambda _on=False: self.undo())
        self.fix_all_btn = QPushButton(tr('Correggi tutto'))
        self.fix_all_btn.clicked.connect(lambda _on=False: self.fix_all())
        for button in (self.undo_btn, self.fix_all_btn):
            button.setEnabled(False)
            row.addWidget(button)
        v.addLayout(row)
        return page

    @staticmethod
    def _contrast(grid, column, text, value):
        grid.addWidget(QLabel(text), 0, column)
        spin = QDoubleSpinBox()
        spin.setRange(0, 21)
        spin.setSingleStep(.5)
        spin.setDecimals(1)
        spin.setValue(value)
        spin.setSuffix(':1')
        spin.setSpecialValueText(tr('nessun limite'))
        grid.addWidget(spin, 0, column + 1)
        return spin

    # ------------------------------------------------------------ the table
    def _add_row(self, meaning='', names=(), color='#808080'):
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(meaning))
        self.table.setItem(row, 1, QTableWidgetItem(', '.join(names)))
        cell = QTableWidgetItem(_swatch(color), color)
        cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
        cell.setToolTip(tr('Doppio clic per scegliere il colore'))
        self.table.setItem(row, 2, cell)
        self._sync_empty()

    def _sync_empty(self):
        empty = self.table.rowCount() == 0
        self.empty.setVisible(empty)
        self.table.setVisible(not empty)

    def _add_empty(self):
        self._add_row()
        self.table.editItem(self.table.item(self.table.rowCount() - 1, 0))

    def _remove(self):
        for row in sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(row)
        self._sync_empty()

    def _pick_color(self, row, column):
        if column != 2:
            return
        item = self.table.item(row, 2)
        color = QColorDialog.getColor(QColor(item.text()), self)
        if color.isValid():
            item.setText(color.name().upper())
            item.setIcon(_swatch(color.name()))

    def set_rules(self, rules):
        self.name.setText(rules['name'])
        self.table.setRowCount(0)
        for row in rules['colors']:
            self._add_row(row['meaning'], row['names'], row['color'])
        self.lines.setValue(rules['min_contrast']['lines'])
        self.labels.setValue(rules['min_contrast']['labels'])
        self._sync_empty()
        self.proportions.setChecked(bool(rules['proportions']))
        if rules['proportions']:
            self.scheme.setCurrentText(rules['proportions']['scheme'])
            self.score.setValue(rules['proportions']['min_score'])

    def rules(self):
        """The rules on screen, validated; empty rows are ignored."""
        colors = []
        for row in range(self.table.rowCount()):
            meaning, names, color = (self.table.item(row, c).text() for c in range(3))
            if meaning.strip() or names.strip():
                colors.append({'meaning': meaning, 'names': names.split(','), 'color': color})
        return clean_rules({
            'schema': SCHEMA, 'name': self.name.text(), 'colors': colors,
            'min_contrast': {'lines': self.lines.value(), 'labels': self.labels.value()},
            'proportions': {'scheme': self.scheme.currentText(), 'min_score': self.score.value()}
            if self.proportions.isChecked() else None})

    def _checked_rules(self):
        try:
            return self.rules()
        except ValueError as exc:
            QMessageBox.warning(self, tr('Regole'), tr(str(exc)))
            return None

    # ------------------------------------------------------------ files
    def from_map(self):
        if self.table.rowCount() and QMessageBox.question(
                self, tr('Regole'), tr('Sostituire le regole nella tabella con i colori di questa mappa?')
        ) != QMessageBox.StandardButton.Yes:
            return
        rules = rules_from_project(live_project(self.iface.mapCanvas()), self.name.text())
        self.set_rules(rules)
        self.tabs.setCurrentIndex(0)
        self.status.setText(tr('{n} colori presi dalla mappa: togli quelli che non sono obbligatori, poi salva.').format(
            n=len(rules['colors'])))

    def open_rules(self):
        path, _f = QFileDialog.getOpenFileName(self, tr('Apri le regole'), '', 'JSON (*.json)')
        if not path:
            return
        try:
            self.set_rules(load_rules(path))
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, tr('Regole'), tr(str(exc)))
            return
        QSettings('EnviroStyle', 'Studio').setValue(SETTING, path)

    def save_rules(self):
        rules = self._checked_rules()
        if rules is None:
            return
        path, _f = QFileDialog.getSaveFileName(self, tr('Salva le regole'), 'envirostyle_regole.json', 'JSON (*.json)')
        if not path:
            return
        path = path if path.lower().endswith('.json') else path + '.json'
        try:
            save_rules(rules, path)
        except OSError as exc:
            QMessageBox.warning(self, tr('Regole'), str(exc))
            return
        QSettings('EnviroStyle', 'Studio').setValue(SETTING, path)
        self.status.setText(tr('Salvato: ') + path)

    # ------------------------------------------------------------ checks
    def check_map(self):
        self.folder = None
        return self._check()

    def check_folder(self):
        if self._checked_rules() is None:
            return
        folder = QFileDialog.getExistingDirectory(self, tr('Cartella con i progetti da controllare'))
        if folder:
            self.folder = folder
            self._check()

    def _check(self):
        """Check again what was checked last: the open map or the folder."""
        rules = self._checked_rules()
        if rules is None:
            return False
        note = ''
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            if self.folder is None:
                canvas = self.iface.mapCanvas()
                project = live_project(canvas)
                balance = measure_canvas(canvas) if rules['proportions'] else None
                report = {'rules': rules['name'], 'compared': 1, 'series': check_series([project], rules),
                          'projects': [{'name': project['name'], 'findings': check_project(project, rules, balance)}]}
            else:
                files, replaced = without_replaced(project_files(self.folder))
                if not files:
                    self.status.setText(tr('Nessun progetto .qgs o .qgz in questa cartella.'))
                    return False
                report = check_folder(files, rules, measure_file)
                if replaced:
                    note = ' ' + tr('Al posto di {n} originali è controllata la copia corretta.').format(n=len(replaced))
        finally:
            QApplication.restoreOverrideCursor()
        self.show_report(report)
        self.status.setText(summary(report, tr) + note)
        return True

    def show_report(self, report):
        self.report = report
        groups = [(row['name'], [self._problem(f) for f in row['findings']]) for row in report['projects']]
        groups.append((tr('Serie coerente') + f' ({report["compared"]})', [self._problem(f) for f in report['series']]))
        self.list.show_groups(groups, tr('Nessuna differenza trovata.'))
        n = len(self.list.fixable())
        self.fix_all_btn.setText(tr('Correggi tutto ({n})').format(n=n) if n else tr('Correggi tutto'))
        self.fix_all_btn.setEnabled(n > 0)
        self.undo_btn.setEnabled(self.fixer.can_undo)
        self._primary(self.fix_all_btn if n else self.check_btn)
        found = len(self.list.problems())
        self.tabs.setTabText(1, tr('Problemi') + (f' ({found})' if found else ''))
        self.tabs.setCurrentIndex(1)
        self.save_report_btn.setEnabled(True)

    def _primary(self, wanted):
        """One highlighted button at a time: the next thing to do."""
        for button in (self.check_btn, self.fix_all_btn):
            button.setObjectName('PrimaryButton' if button is wanted else '')
            button.style().unpolish(button)
            button.style().polish(button)

    # ------------------------------------------------------------ remedies
    def _problem(self, finding):
        code = finding['code']
        if code in ('line_contrast', 'series_tie', 'series_same_color'):
            return rule_problem(finding, tr('Scegli il colore…'), lambda: self._choose(finding))
        if code == 'absent':
            return rule_problem(finding, tr('Rivedi le regole'), lambda: self.tabs.setCurrentIndex(0))
        if code == 'proportion' and self.folder is None and hasattr(self.parent(), '_tool_critic'):
            return rule_problem(finding, 'Map Critic', self._to_critic)
        return rule_problem(finding)

    def _to_critic(self):
        """The Studio's Map Critic measures the proportions and has the corrections."""
        self.close()
        self.parent()._tool_critic()

    def _choose(self, finding, color=None):
        """No colour can be proposed safely: the person picks it. For a meaning it becomes a rule, so it holds everywhere."""
        params = finding['params']
        now = next((t['was'] for t in finding['targets'] if t.get('was')), '#808080')
        color = color or QColorDialog.getColor(QColor(now), self, tr('Scegli il colore…'))
        if not QColor(color).isValid():
            return
        color = QColor(color).name().upper()
        meaning = params.get('rule') or params.get('meaning')
        if meaning:
            self._set_rule_color(meaning, color)
        self._corrected(self._apply([dict(t, color=color) for t in finding['targets']]))

    def _set_rule_color(self, meaning, color):
        for row in range(self.table.rowCount()):
            if self.table.item(row, 0).text() == meaning:
                item = self.table.item(row, 2)
                item.setText(color)
                item.setIcon(_swatch(color))
                return
        self._add_row(meaning, (), color)

    def _apply(self, changes, join=False):
        try:
            return self.fixer.apply(changes, join)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, tr('Correzione non riuscita'), str(exc))
            return 0

    def fix(self, row):
        self._corrected(self._apply(row['changes']), row['text'])

    def fix_all(self):
        done = 0
        for _pass in range(3):      # a correction can uncover another one
            n = self._apply([c for p in self.list.fixable() for c in p['changes']], join=done > 0)
            done += n
            if not n or not self._check() or not self.list.fixable():
                break
        self._corrected(done)

    def _corrected(self, done, text=''):
        self._check()
        self.iface.mapCanvas().refresh()
        if not done or (text and text in {p['text'] for p in self.list.problems()}):
            self.status.setText(tr('Correzione non riuscita: sistemala a mano.'))
        elif self.folder is None:
            self.status.setText(tr('Corretto e ricontrollato. Problemi rimasti: {n}.').format(n=len(self.list.problems())))
        else:
            self.status.setText(tr('Corretto in una copia accanto all’originale: {files}. Problemi rimasti: {n}.').format(
                files=', '.join(sorted(Path(c).name for c in self.fixer.copies)), n=len(self.list.problems())))

    def undo(self):
        self.fixer.undo()
        self._check()
        self.iface.mapCanvas().refresh()
        self.status.setText(tr('Ultima correzione annullata.'))

    def save_report(self):
        path, _f = QFileDialog.getSaveFileName(self, tr('Salva il resoconto…'), 'envirostyle_controllo.html', 'HTML (*.html)')
        if not path:
            return
        path = path if path.lower().endswith('.html') else path + '.html'
        try:
            Path(path).write_text(report_html(self.report, tr), encoding='utf-8')
        except OSError as exc:
            QMessageBox.warning(self, tr('Esportazione fallita'), str(exc))
            return
        self.status.setText(tr('Salvato: ') + path)
