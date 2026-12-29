"""Verify: the map is checked on arrival, and every problem carries its remedy.

One list for everything: contrast, similar colours, missing CRS, broken data and, when a rules file
has been saved, the house style rules. "Correggi" solves one row, the footer solves all of them, and
the same footer undoes the last correction. The problems are cards on the left of the map, and pins on it.

"Controlla i confini" and "Map Critic" fill the same list with their own findings: same cards, same
buttons, same undo. The check on screen is the one repeated after a correction (self._verify_mode).
"""
from __future__ import annotations

from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from qgis.core import Qgis, QgsCategorizedSymbolRenderer, QgsProject, QgsVectorLayer

from .i18n import tr
from .problems_ui import Fixer, ProblemList, problem, rule_problem

STATUS_MARKS = {'blocking': '⛔', 'review': '⚠', 'ready': '✓'}
MAX_PINS = 9
CRITIC_MARKS = {'high': '⛔', 'medium': '⚠', 'low': '○'}
VISIONS = {'normal': 'visione tipica', 'protan': 'protanopia', 'deutan': 'deuteranopia', 'tritan': 'tritanopia'}
QUIET = .06         # Oklab: all the classes of a layer within this distance are one colour, probably on purpose
MANY_CLASSES = 12   # beyond this nobody matches colours to a legend: a few calm tones are repeated
MAX_PASSES = 3      # a correction can uncover another one; more than this would be going round in circles


class VerifyMixin:
    def _build_doctor_tab(self):
        self._fixer = Fixer()
        self._readiness = None
        self._verify_mode, self._verify_pending, self._critic = 'verify', None, None
        self.doctor_verdict = QLabel(tr('Controllo della mappa in corso…'))
        self.doctor_verdict.setObjectName('SectionLabel')
        self.doctor_verdict.setWordWrap(True)
        self.doctor_list = ProblemList(self._verify_fix, cards=True)
        self.doctor_list.setAccessibleName(tr('Problemi della mappa'))
        self.doctor_run = QPushButton(tr('Ricontrolla'))
        self.doctor_run.clicked.connect(lambda _on=False: self._verify_again())
        strip = QWidget()
        column = QVBoxLayout(strip)
        column.setContentsMargins(0, 4, 0, 0)
        column.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(self.doctor_verdict, 1)
        head.addWidget(self.doctor_run, 0, Qt.AlignmentFlag.AlignTop)
        column.addLayout(head)
        column.addWidget(self.doctor_list, 1)
        self._verify_strip = strip
        widget = QWidget()          # the page of the drawer: empty, this section never opens it
        self._doctor_widget = widget
        self.tabs.addTab(widget, tr('Verifica'))
        self._verify_timer = QTimer(self)
        self._verify_timer.setSingleShot(True)
        self._verify_timer.setInterval(60)
        self._verify_timer.timeout.connect(self._readiness_check)

    # ------------------------------------------------------------ the check
    def _verify_entered(self):
        self._verify_mode = 'verify'
        self._verify_sync_footer()
        self._verify_timer.start()

    def _readiness_check(self):
        """Every check, one verdict and one list. Nothing is edited."""
        from .envirostyle.readiness import VERDICTS
        from .smart_workflow_qgis import doctor_findings, readiness_report
        canvas = self.iface.mapCanvas()
        self._verify_mode = 'verify'
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            report = readiness_report(canvas, doctor_findings(canvas))
            faint = {item['layer_id'] for item in report['items'] if item['code'] == 'thin_line_contrast'}
            groups = [('', self._readiness_problems(report))] + self._rules_problems(canvas, faint)
        finally:
            QApplication.restoreOverrideCursor()
        self._readiness = report
        self.layer_card.fill()
        found = sum(len(rows) for _title, rows in groups)
        self.doctor_verdict.setText(STATUS_MARKS[report['status']] + '  ' + tr(VERDICTS[report['status']])
                                    if canvas.layers() else tr('Nessun layer visibile nella mappa.'))
        self.doctor_list.show_groups(groups, tr('Nessun problema trovato nei controlli automatici.') if canvas.layers() else
                                     tr('Accendi almeno un layer, poi premi Ricontrolla.'))
        self.status.setText(tr('Problemi trovati: {n}.').format(n=found))
        self._verify_pins()
        self._verify_sync_footer()
        return report

    def _readiness_problems(self, report):
        from .envirostyle.readiness import item_title
        from .envirostyle.style_rules import color_remedy
        from .style_rules_ui import last_rules
        live, rules = self._live_project(), last_rules()
        rows = []
        for item in report['items']:
            layer_id, code = item['layer_id'], item['code']
            changes, action, run = [], '', None
            if code in ('thin_line_contrast', 'similar_roles'):
                changes = color_remedy(live, layer_id, code, item['color'], item['other'], rules)
                action, run = tr('Scegli i colori'), lambda i=layer_id: self._verify_go('colors', i)
            elif code == 'missing_crs':
                action, run = tr('Scegli il CRS…'), lambda i=layer_id: self._verify_crs(i)
            elif item['section'] == 'quality':
                action, run = tr('Ripara…'), lambda i=layer_id: self._verify_go('quality', i)
            elif code == 'many_categories':
                action, run = tr('Vai ai simboli'), lambda i=layer_id: self._verify_go('symbols', i)
            rows.append(problem(STATUS_MARKS[item['status']], item_title(item, tr), item['explanation'],
                                changes, '' if changes else action, None if changes else run, layer_id))
        return rows

    def _live_project(self):
        from .style_rules_ui import live_project
        return live_project(self.iface.mapCanvas())

    def _rules_problems(self, canvas, faint=()):
        """The saved house rules, checked with everything else; nothing when no rules were saved.

        faint: layers whose low contrast is already in the list, not to be told twice."""
        from .envirostyle.style_rules import check_project, check_series
        from .style_rules_ui import last_rules, measure_canvas
        rules = last_rules()
        if rules is None or not canvas.layers():
            return []
        live = self._live_project()
        balance = measure_canvas(canvas) if rules['proportions'] else None
        rows = []
        for finding in check_project(live, rules, balance) + check_series([live], rules):
            if finding['code'] == 'line_contrast' and finding['targets'][0]['layer_id'] in faint:
                continue
            if finding['code'] == 'proportion':
                rows.append(rule_problem(finding, 'Map Critic', self._tool_critic))
            elif finding['code'] in ('proportion_unknown', 'renderer'):
                rows.append(rule_problem(finding))
            else:
                rows.append(rule_problem(finding, tr('Apri le regole'), self._open_style_rules))
        return [(tr('Regole') + (': ' + rules['name'] if rules['name'] else ''), rows)]

    def _run_adjacency_check(self):
        """Every visible categorised polygon layer of the map: only categories that touch, one card per layer."""
        from .adjacency_qgis import audit_layer
        self._verify_mode = 'borders'
        layers = [lyr for lyr in self.iface.mapCanvas().layers()
                  if isinstance(lyr, QgsVectorLayer) and lyr.isValid()
                  and isinstance(lyr.renderer(), QgsCategorizedSymbolRenderer)
                  and lyr.geometryType() == Qgis.GeometryType.Polygon]
        rows, total = [], {'pairs': 0, 'critical': 0, 'review': 0}
        for layer in layers:
            try:
                result = audit_layer(layer)
            except Exception as exc:   # noqa: BLE001 - one unreadable layer must not stop the others
                rows.append(problem('○', f'{layer.name()}: {exc}'))
                continue
            for key in total:
                total[key] += result['summary'][key]
            if result['summary']['critical']:
                rows.append(self._border_problem(layer, result))
        self.doctor_verdict.setText(tr('Aree confinanti'))
        self.doctor_list.show_groups([('', rows)], tr('Tutte le {n} coppie confinanti sono distinguibili.').format(n=total['pairs'])
                                     if layers else tr('Nessun layer a categorie con aree confinanti nella mappa.'))
        self.status.setText(tr('Adiacenze: {n} coppie che si toccano, {c} critiche, {r} da rivedere.').format(
            n=total['pairs'], c=total['critical'], r=total['review']))
        self._verify_pins()
        self._verify_sync_footer()

    def _border_problem(self, layer, result):
        """One layer whose neighbours are hard to tell apart, with the new colours already worked out."""
        from .adjacency_qgis import layer_nature, renderer_colors
        from .envirostyle.matching import distance
        bad = [row for row in result['audit'] if row['status'] == 'critical']
        worst, colors = bad[0], sorted(set(renderer_colors(layer).values()))
        quiet = all(distance(a, b) < QUIET for i, a in enumerate(colors) for b in colors[i + 1:])
        text = tr('{name}: {n} coppie di aree confinanti su {total} si confondono.').format(
            name=layer.name(), n=len(bad), total=len(result['audit']))
        words = [tr('La più difficile: {a} e {b} ({v}).').format(a=worst['a'], b=worst['b'], v=tr(VISIONS[worst['worst_vision']]))]
        mark = '○' if quiet else '⚠'
        verdict = layer_nature(layer)
        if verdict['nature'] == 'quantitative':
            words.append(tr('I colori rappresentano valori o un ordine: restano come sono.'))
            return problem(mark, text, ' '.join(words), layer_id=layer.id())
        if quiet:
            words = [tr('Tutte le classi hanno quasi lo stesso colore: se è uno sfondo voluto, lascialo così.')]
        changes, palette = self._border_changes(layer, result['edges'], len(bad))
        if not changes:
            words.append(tr('Con la palette scelta non migliora: provane un’altra.'))
            return problem(mark, text, ' '.join(words), action=tr('Scegli i colori'),
                           run=lambda: self._go_section('colors'), layer_id=layer.id())
        words.append(tr('Nuovi colori dalla palette «{name}», quella scelta nel passo 1.').format(name=palette))
        shown = {'chips': [(c['was'], c['color']) for c in changes], 'action': tr('Distingui i vicini'), 'layer_id': layer.id()}
        if verdict['nature'] == 'qualitative' and not quiet:
            return problem(mark, text, ' '.join(words), changes, **shown)
        # perhaps meant to be so, or perhaps values: never part of "Correggi tutto"
        return problem(mark, text, ' '.join(words), run=lambda: self._separate(layer, changes, verdict), **shown)

    def _border_changes(self, layer, edges, critical):
        """([colour changes], palette name) that tell neighbours apart with the palette chosen in step 1."""
        from .adjacency_qgis import adjacency_recolor
        from .archimap_qgis import live_layers
        from .envirostyle.style_rules import read_style
        entry = self._effective(self._candidate())
        if entry is None:
            return [], ''
        roles = entry['map_roles']
        pool = [s['hex'] for s in entry.get('swatches', [])] + [v for k, v in roles.items() if k != 'background']
        try:
            clone, result = adjacency_recolor(layer, pool, background=roles['background'], edges=edges, roles=roles,
                                              calm=len(layer.renderer().categories()) > MANY_CLASSES)
        except (ValueError, RuntimeError):
            return [], ''
        if result['summary']['critical'] >= critical:
            return [], ''
        before, after = live_layers([layer, clone], read_style)
        new = {e['symbol']: e['color'] for e in after['entries']}
        return [{'layer_id': layer.id(), 'symbol': e['symbol'], 'was': e['color'], 'color': new[e['symbol']]}
                for e in before['entries'] if new.get(e['symbol'], e['color']) != e['color']], entry['name'].split(': ', 1)[-1]

    def _separate(self, layer, changes, verdict):
        from qgis.PyQt.QtWidgets import QMessageBox
        from .envirostyle.data_nature import explain
        if verdict['nature'] != 'qualitative':
            answer = QMessageBox.question(self, tr('Le aree rappresentano valori?'), explain(verdict) + '\n\n' + tr(
                'Confermi che i colori di questo layer NON rappresentano un valore (rischio, temperatura, '
                'concentrazione, classi ordinate) e che le aree si possono colorare solo per distinguerle?'))
            if answer != QMessageBox.StandardButton.Yes:
                return
        self._verify_after(self._fixer.apply(changes))

    # ------------------------------------------------------------ Map Critic, in the same list
    def _tool_critic(self):
        self._go_section('verify')
        self._verify_timer.stop()
        self._critic_check()

    def _critic_check(self):
        """Draw the map as it is and judge it; the findings arrive in _critic_done, the window stays usable."""
        from .critic_qgis import MapCritic
        from .envirostyle.smart_workflow import PROTECTED
        canvas = self.iface.mapCanvas()
        self._verify_mode = 'critic'
        if self._critic is None:
            self._critic = MapCritic(self)
            self._critic.finished.connect(self._critic_done)
        self.doctor_verdict.setText(tr('Controllo della mappa in corso…'))
        self.doctor_list.show_groups([])
        self._verify_pins()
        self._verify_sync_footer()
        try:
            protected = [row['id'] for row in self._home_plan()['layers'] if row['status'] == PROTECTED]
        except Exception:   # noqa: BLE001 - not understood: no colour is touched
            protected = [layer.id() for layer in canvas.layers()]
        self._critic.run(canvas, [layer for layer in canvas.layers() if layer.isValid()], {}, canvas.canvasColor().name(), protected)

    def _critic_done(self, result):
        from .envirostyle.critic import describe
        if self._verify_mode != 'critic' or self._tab_key() != 'doctor' or self._at_home:
            return
        rows = []
        for finding in result.get('findings', ()):
            words, remedy = describe(finding, tr)
            layer_id = finding['fix'].get('layer') or finding['layers'][0]
            rows.append(problem(CRITIC_MARKS[finding['severity']], words, remedy, layer_id=layer_id,
                                apply=lambda join=False, f=finding: self._critic_apply(f, join)))
        error = result.get('error')
        self.doctor_verdict.setText(tr('Controllo non riuscito: ') + error if error else
                                    self._balance_words(result.get('balance')) or 'Map Critic')
        self.doctor_list.show_groups([('', rows)], '' if error else
                                     tr('Nessun problema evidente in questa inquadratura.'))
        self.status.setText(tr('Problemi trovati: {n}.').format(n=len(rows)))
        self._verify_pins()
        self._verify_sync_footer()
        if self._verify_pending is not None:
            pending, self._verify_pending = self._verify_pending, None
            self._verify_say(*pending)

    @staticmethod
    def _balance_words(balance):
        from .envirostyle.colour_balance import against
        from .style_rules_ui import last_rules
        if not balance:
            return ''
        wanted = ((last_rules() or {}).get('proportions') or {}).get('scheme')
        balance = against(balance, wanted)
        return tr('Bilanciamento colori: {shares} (dominante / secondario / accento), vicino a {scheme}: {score}/100.' if wanted is None
                  else 'Bilanciamento colori: {shares} (dominante / secondario / accento), obiettivo {scheme}: {score}/100.').format(
            shares=' / '.join(f'{round(100 * v)}' for v in balance['shares']), scheme=balance['scheme'], score=balance['score'])

    def _critic_apply(self, finding, join=False):
        """One correction of the Map Critic on the project itself: named backup, rollback on error, undo."""
        from .critic_qgis import apply_fix
        from .makeover_adapter import MapMakeoverTransaction, PreviewBundle
        canvas = self.iface.mapCanvas()
        layers = [layer for layer in canvas.layers() if layer.isValid()]
        bundle = PreviewBundle(preset={'name': 'Map Critic', 'colors': {'background': canvas.canvasColor().name()}}, layers=layers)
        transaction = MapMakeoverTransaction(canvas)
        try:
            if apply_fix(bundle, finding['fix'], {layer.id(): layer for layer in layers}) is None:
                return 0
            transaction.commit(bundle)
        except (ValueError, RuntimeError):
            return 0
        QgsProject.instance().setDirty(True)
        self._fixer.add(transaction.undo, join)
        return 1

    def _verify_pins(self):
        """The number of each card on the map, on the first layer it talks about; a click brings the card into view."""
        if self._tab_key() != 'doctor':
            return
        marks = []
        for number, row in enumerate(self.doctor_list.problems()[:MAX_PINS], 1):
            layer = QgsProject.instance().mapLayer(row['layer_id']) if row['layer_id'] else None
            if isinstance(layer, QgsVectorLayer):
                marks.append((number, row['text'], layer, lambda n=number: self._verify_show_card(n)))
        self.stage.show_pins(marks)

    def _verify_show_card(self, number):
        cards = self.doctor_list.widget().findChildren(QFrame, 'ProblemCard')
        if number <= len(cards):
            self.doctor_list.ensureWidgetVisible(cards[number - 1])
            button = cards[number - 1].findChild(QPushButton)
            if button is not None:
                button.setFocus()

    # ------------------------------------------------------------ the remedies
    def _verify_go(self, section, layer_id, adjacency=False):
        """Open the tool that solves the problem, already set on the right layer."""
        if section == 'colors' and not adjacency:
            self._open_layer_card(layer_id)     # one colour of one layer: chosen on the map
            return
        self._go_section(section, layer_id=layer_id)
        if section == 'quality':
            self._quality_analyse()
        if adjacency:
            self.pal_adjacency.setChecked(True)

    def _verify_crs(self, layer_id):
        from qgis.gui import QgsProjectionSelectionDialog
        layer = QgsProject.instance().mapLayer(layer_id)
        dialog = QgsProjectionSelectionDialog(self)
        if layer is None or not dialog.exec() or not dialog.crs().isValid():
            return
        before = layer.crs()
        layer.setCrs(dialog.crs())
        self._fixer.add(lambda: layer.setCrs(before))
        self._verify_after(1, layer.name())

    def _verify_fix(self, row):
        self._verify_after(self._run_fix(row), row['text'])

    def _run_fix(self, row, join=False):
        return row['apply'](join) if row['apply'] else self._fixer.apply(row['changes'], join)

    def _verify_fix_all(self):
        done = 0
        if self._verify_mode != 'verify':
            for row in self.doctor_list.fixable():
                done += self._run_fix(row, join=done > 0)
            self._verify_after(done)
            return
        for _pass in range(MAX_PASSES):
            changes = [c for p in self.doctor_list.fixable() for c in p['changes']]
            n = self._fixer.apply(changes, join=done > 0) if changes else 0
            if not n:
                break
            done += n
            self._readiness_check()
        self._verify_after(done)

    def _verify_after(self, done, text=''):
        """Check again after a correction: what is still there is said, never taken for solved."""
        self.iface.mapCanvas().refresh()
        self._request_preview()
        self._verify_again((done, text))

    def _verify_again(self, pending=None):
        """Repeat the check on screen. ``pending``: (how many corrected, the problem) to be told when it ends."""
        self._verify_pending = pending
        if self._verify_mode == 'critic':
            self._critic_check()        # its answer comes later
            return
        self._run_adjacency_check() if self._verify_mode == 'borders' else self._readiness_check()
        if pending is not None:
            self._verify_pending = None
            self._verify_say(*pending)

    def _verify_say(self, done, text=''):
        self._verify_sync_footer()
        still = text and text in {p['text'] for p in self.doctor_list.problems()}
        left = len(self.doctor_list.problems())
        self.status.setText(
            tr('Correzione non riuscita: sistemala a mano.') if not done or still else
            tr('Corretto e ricontrollato. Problemi rimasti: {n}.').format(n=left))

    def _verify_undo(self):
        try:
            self._fixer.undo()
            said = tr('Ultima correzione annullata.')
        except ValueError as exc:       # the style was edited by hand after the correction: it is not overwritten
            said = str(exc)
        self.iface.mapCanvas().refresh()
        self._request_preview()
        self._verify_again()
        self.status.setText(said)

    def _verify_sync_footer(self):
        if self._tab_key() != 'doctor':
            return
        n = len(self.doctor_list.fixable())
        self.apply_btn.setText(tr('Correggi tutto ({n})').format(n=n) if n else tr('Correggi tutto'))
        self.apply_btn.setToolTip(tr('Corregge i problemi che hanno una soluzione sicura. Si può annullare.') if n else
                                  tr('Nessun problema da correggere in automatico'))
        self.apply_btn.setEnabled(n > 0)
        self.undo_btn.setText(tr('Annulla correzione'))
        self.undo_btn.setEnabled(self._fixer.can_undo)
        self._sync_go()

    def _render_verify_preview(self):
        """The map as it is now: corrections are seen here as soon as they are made."""
        canvas = self.iface.mapCanvas()
        self.preview.stopRendering()
        self.preview.setDestinationCrs(canvas.mapSettings().destinationCrs())
        self.preview.setCanvasColor(canvas.canvasColor())
        self.preview.setLayers([layer for layer in canvas.layers() if layer.isValid()])
        if self._source_for_extent != '__map__':
            self.preview.setExtent(canvas.extent())
            self._source_for_extent = '__map__'
        self.preview.refresh()
        self.layer_card.fill()
        if self._tab_key() == 'home':
            self.status.setText(tr('La mappa com’è adesso. Clicca un layer per cambiarne il colore.'))
