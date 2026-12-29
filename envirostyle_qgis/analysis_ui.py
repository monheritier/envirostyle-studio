"""«Analisi»: the Assistant reads the map and proposes the site analyses its layers can carry.

It is a function of the Assistant: when it is off the page offers to switch it on, and proposes nothing by
itself. Every layer is a row: its colour in the analysis, its name, and a menu that says what it is. What does
not add up is chosen there or written in the line below: the preview is redrawn. The analyses are cards in the strip of the palettes; the preview, the before/after, Apply and Undo
are those of the whole map.
"""
from __future__ import annotations

from html import escape

from qgis.PyQt.QtCore import QSize, Qt, QTimer
from qgis.PyQt.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from . import assistant_qgis
from .envirostyle import site_analysis as sa
from .envirostyle.assistant import analysis_talk as talk, lessons
from .envirostyle.assistant.ask import QUESTION
from .envirostyle.atlas_plan import THEMES
from .i18n import tr
from .icons import icon
from .layer_card import _swatch
from .map_stage import FlowLayout
from .ui_theme import qt_tokens

BAND = ('water', 'green', 'built', 'accent', 'roads')
ROOMY = 700         # in a lower window the cards come before what the other analyses need
ROWS_SEEN = 5       # more layers than these scroll: the analyses stay on screen


class AnalysisMixin:
    def _build_analysis_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        head = QHBoxLayout()
        self.analysis_read = QLabel()
        self.analysis_read.setObjectName('SectionLabel')
        self.analysis_read.setWordWrap(True)
        self.analysis_undo = QPushButton(tr('Annulla la correzione'))
        self.analysis_undo.setObjectName('LinkButton')
        self.analysis_undo.setAutoDefault(False)
        self.analysis_undo.clicked.connect(lambda _on=False: self._analysis_link('undo:'))
        self.analysis_undo.hide()
        head.addWidget(self.analysis_read, 1)
        head.addWidget(self.analysis_undo, 0, Qt.AlignmentFlag.AlignTop)
        box.addLayout(head)
        self.analysis_off = QLabel(tr('Legge i layer, riconosce edifici, verde, strade e date, e propone le analisi adatte alla tua mappa. '
                                      'Lavora sul tuo computer.'))
        self.analysis_off.setWordWrap(True)
        box.addWidget(self.analysis_off)
        self.analysis_on = QPushButton(tr('Attiva l’assistente'))
        self.analysis_on.setObjectName('PrimaryButton')
        self.analysis_on.setIcon(icon('wand-sparkles', self))
        self.analysis_on.clicked.connect(lambda _on=False: self._open_assistant())
        box.addWidget(self.analysis_on)
        self.analysis_kinds, self._analysis_swatches = {}, {}       # layer id: its menu, its colour
        self.analysis_card = QFrame()
        self.analysis_card.setObjectName('WhyCard')
        self.analysis_card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        inside = QVBoxLayout(self.analysis_card)
        inside.setContentsMargins(8, 4, 4, 4)
        self.analysis_rows = QScrollArea()
        self.analysis_rows.setObjectName('CardScroll')
        self.analysis_rows.setFrameShape(QFrame.Shape.NoFrame)
        self.analysis_rows.setWidgetResizable(True)
        self.analysis_rows.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inside.addWidget(self.analysis_rows)
        box.addWidget(self.analysis_card)
        self.analysis_talk = QWidget()
        line = QHBoxLayout(self.analysis_talk)
        line.setContentsMargins(0, 0, 0, 0)
        self.analysis_input = QLineEdit()
        self.analysis_input.setPlaceholderText(tr('Cosa non ti torna? Es. «i sentieri sono ciclabili»'))
        self.analysis_input.setAccessibleName(tr('Cosa non ti torna?'))
        self.analysis_input.setClearButtonEnabled(True)
        self.analysis_input.returnPressed.connect(self._analysis_send)
        self.analysis_send = QPushButton(tr('Correggi'))
        self.analysis_send.setAutoDefault(False)
        self.analysis_send.clicked.connect(lambda _on=False: self._analysis_send())
        line.addWidget(self.analysis_input, 1)
        line.addWidget(self.analysis_send)
        box.addWidget(self.analysis_talk)
        self.analysis_reply = QLabel()
        self.analysis_reply.setWordWrap(True)
        self.analysis_reply.setTextFormat(Qt.TextFormat.RichText)
        self.analysis_reply.linkActivated.connect(self._analysis_link)
        self.analysis_reply.hide()
        box.addWidget(self.analysis_reply)
        self.analysis_answers = QWidget()
        self.analysis_answers.hide()
        self.analysis_chips = {}        # what each answer on screen does: its button
        FlowLayout(self.analysis_answers)
        box.addWidget(self.analysis_answers)
        self._site = (None, [], [])
        self._site_fix, self._site_steps = {}, []           # the corrections, and what there was before each of them
        self._site_lessons = None       # what the Assistant knew before the analysis that Undo takes back
        return page

    def _analysis_active(self):
        return self._source == 'analysis' and self._scope == 'map'

    def _read_site(self):
        """(rows, analyses ready, analyses without data) for the open map; read again only when it changes."""
        from .site_analysis_qgis import read_site
        assistant = assistant_qgis.load()
        canvas = self.iface.mapCanvas()
        layers = [lyr for lyr in canvas.layers() if lyr.isValid()]
        if assistant is None or not layers:
            self._site = (None, [], [])
            return [], [], []
        try:
            goal = self._home_plan()['goal']
        except Exception:   # nosec B110 - without a reading of the goal the usual order is kept
            goal = 'generic'
        key = (id(assistant), goal, [(lyr.id(), lyr.name(), getattr(lyr, 'featureCount', int)()) for lyr in layers])
        if self._site[0] != key:
            rows = read_site(layers, assistant, canvas.extent(), canvas.mapSettings().destinationCrs())
            if self._site[1] and not {r['id'] for r in rows} & {r['id'] for r in self._site[1]}:
                self._site_fix, self._site_steps = {}, []       # another map
                self._analysis_hush()
            self._site = (key, rows, goal)
        rows = sa.corrected(self._site[1], self._site_fix)
        return (rows, *sa.propose(rows, self._site[2]))

    def _analysis_candidates(self):
        rows, ready, missing = self._read_site()
        off = assistant_qgis.load() is None
        self.analysis_on.setVisible(off)
        self.analysis_talk.setVisible(bool(rows))
        self.analysis_card.setVisible(bool(rows))
        self.analysis_off.setVisible(off)
        self.analysis_undo.setVisible(bool(self._site_steps))
        if not rows:
            self._analysis_hush()
        self._analysis_missing = missing
        self.source_stack.updateGeometry()
        self.analysis_read.setText(tr('Le analisi le prepara l’assistente') if off else tr('L’assistente ha letto la tua mappa') if rows else
                                   tr('Nessun layer riconosciuto: dai ai layer un nome che dica cosa contengono.'))
        self._analysis_list(rows)
        self._fit_source()
        out = []
        for found in ready:
            one = sa.ANALYSES[found['id']]
            out.append({'id': 'analysis:' + found['id'], 'name': tr(one['name']), 'subtitle': tr(one['why']), 'map_roles': sa.roles(found['id']),
                        'outlines': {}, 'swatches': [], 'water_scheme': 'adriatic', 'entry': None, 'warnings': [], 'user_authored': False,
                        'analysis': {**found, 'rows': rows, 'fixes': self._site_fix}})
        return out

    # ------------------------------------------------------------ the layers, one row each
    def _analysis_list(self, rows):
        focus = next((lid for lid, button in self.analysis_kinds.items() if button.hasFocus()), None)
        page = QWidget()
        page.setObjectName('CardPage')
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 4, 0)
        box.setSpacing(2)
        self.analysis_kinds, self._analysis_swatches = {}, {}
        height = 0
        for row in rows:
            line = QHBoxLayout()
            line.setSpacing(8)
            swatch = QLabel()
            name = QLabel(row['name'])
            name.setTextFormat(Qt.TextFormat.PlainText)
            name.setToolTip(row['name'])
            name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)        # a long name is cut, the menu is not
            word = self._analysis_word(row)
            button = QToolButton()
            button.setObjectName('KindButton')
            button.setProperty('told', 'true' if row.get('said') else 'false')
            button.setText(word or (self._kind_word('other') if row.get('said') else tr('Che cos’è?')))
            button.setToolTip(tr('Clicca per dire che cos’è'))
            button.setAccessibleName(f"{row['name']}: {button.text()}")
            button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            menu = QMenu(button)
            menu.aboutToShow.connect(lambda m=menu, r=row: self._analysis_menu(m, r))
            button.setMenu(menu)
            line.addWidget(swatch)
            line.addWidget(name, 1)
            line.addWidget(button)
            box.addLayout(line)
            self.analysis_kinds[row['id']], self._analysis_swatches[row['id']] = button, swatch
        box.addStretch(1)
        self.analysis_rows.setWidget(page)
        for button in self.analysis_kinds.values():
            button.ensurePolished()
            height = max(height, button.sizeHint().height())
        seen = min(len(rows), ROWS_SEEN)
        self.analysis_rows.setFixedHeight(seen * (height + 2) + (height // 2 if len(rows) > ROWS_SEEN else 0))   # half a row: there is more
        if focus in self.analysis_kinds:
            self.analysis_kinds[focus].setFocus()

    def _analysis_menu(self, menu, row):
        """What the layer can be, with what it is now ticked; at the end, back to the reading of the Assistant."""
        menu.clear()
        now = row.get('said') or (talk.kind_now(row) if self._analysis_word(row) else None)
        for kind in talk.choices(row):
            if kind == 'other':
                menu.addSeparator()
            action = menu.addAction(self._kind_word(kind))
            action.setCheckable(True)
            action.setChecked(kind == now)
            # after the menu is closed: the row it belongs to is drawn again
            action.triggered.connect(lambda _on=False, k=kind: QTimer.singleShot(0, lambda: self._analysis_link(f"set:{k}:{row['id']}")))
        if row['id'] in self._site_fix.get('layers', {}):
            read = next((r for r in self._site[1] if r['id'] == row['id']), row)
            menu.addSeparator()
            menu.addAction(tr('Come l’ha letto l’assistente: {word}').format(word=self._analysis_word(read).lower() or '?'),
                           lambda: QTimer.singleShot(0, lambda: self._analysis_link('auto:' + row['id'])))

    def _analysis_paint(self, cand):
        """Beside each name the colour the layer takes in the chosen analysis: the list is its legend too."""
        found = cand['analysis'] if cand and cand.get('analysis') else None
        classes = {k: colour for k, _l, colour in sa.tuned(found['id'], self._site_fix)['classes']} if found else {}
        for lid, swatch in self._analysis_swatches.items():
            part = found['layers'].get(lid) if found else None
            colours = [classes[part]] if part in classes else list(classes.values())[:3] if part else []
            swatch.setPixmap(_swatch(colours, QSize(22, 14)))
            swatch.setToolTip(tr(sa.ANALYSES[found['id']]['name']) if colours else tr('Resta grigio in questa analisi'))

    @staticmethod
    def _analysis_word(row):
        """What a layer was taken for: the part it plays when it says more than its theme."""
        part = sa.subject(row)
        if row.get('potential_name'):
            return tr('Aree da trasformare')
        for key in ('green_blue', 'mobility'):
            if part.get(key) in ('trees', 'cycle', 'foot', 'barrier'):
                return tr(next(label for k, label, _c in sa.ANALYSES[key]['classes'] if k == part[key]))
        return tr(THEMES[row['theme']]) if row['theme'] != 'other' else ''

    @staticmethod
    def _analysis_band(cand):
        """The colours of the classes, for the lower part of the card."""
        return dict(zip(BAND, (c for _k, _l, c in sa.tuned(cand['analysis']['id'], cand['analysis'].get('fixes'))['classes'])))

    def _analysis_legend(self, analysis):
        """[(label, colour)] of what the preview draws; empty before the preview is ready."""
        bundle = self._bundle
        if bundle is None or (bundle.preset.get('analysis') or {}).get('id') != analysis['id']:
            return []
        labels, out = {k: sa.say(label, tr) for k, label, _c in sa.tuned(analysis['id'], self._site_fix)['classes']}, {}
        for lid, part in analysis['layers'].items():
            clone = bundle.styled.get(lid, (None, None))[1]
            for entry in clone.renderer().legendSymbolItems() if clone is not None else ():
                if entry.symbol() is not None:
                    if entry.label() == tr('Altri edifici'):
                        continue                # the buildings drawn after the analysis
                    out.setdefault(labels[part] if part in labels and not entry.label() else entry.label(), entry.symbol().color().name())
        return [(label, colour) for label, colour in out.items() if label]

    def _analysis_info(self, cand=None):
        """The legend of the chosen analysis, what it is for, and what the others would need."""
        self._analysis_paint(cand)
        parts = []
        if cand is not None:
            shown = self._analysis_legend(cand['analysis']) or [
                (sa.say(label, tr), colour) for _k, label, colour in sa.tuned(cand['analysis']['id'], self._site_fix)['classes']]
            ink = qt_tokens(self.iface.mainWindow())['text']
            parts.append(f'<span style="color:{ink}">' + ' &nbsp; '.join(
                f'<span style="background-color:{colour}">&nbsp;&nbsp;&nbsp;&nbsp;</span>&nbsp;{escape(label).replace(" ", "&nbsp;")}'
                for label, colour in shown) + '</span>')
            parts.append(escape(cand['subtitle']))
        if self._analysis_missing and assistant_qgis.load() is not None and (cand is None or self.height() >= ROOMY):
            ink = qt_tokens(self.iface.mainWindow())['text']
            parts.append(f'<b style="color:{ink}">' + escape(tr('Cosa serve per le altre analisi')) + '</b><table cellspacing="0" cellpadding="1">' + ''.join(
                f'<tr><td style="padding-right:12px">{escape(tr(sa.ANALYSES[key]["name"]))}</td><td>{escape(tr(sa.ANALYSES[key]["needs"]))}</td></tr>'
                for key in self._analysis_missing) + '</table>')
        return '<br><br>'.join(parts)

    # ------------------------------------------------------------ "this does not add up"
    def _link_look(self):
        return f'style="color:{qt_tokens(self.iface.mainWindow())["link"]}; text-decoration:none"'

    @staticmethod
    def _kind_word(kind):
        """The name of what a layer can be told to be."""
        if kind == 'other':
            return tr('Nessuno di questi')
        for one in sa.ANALYSES.values():
            for key, label, _colour in one['classes']:
                if key == kind:
                    return tr(label)
        return tr(THEMES[kind])

    def _analysis_send(self):
        text = self.analysis_input.text().strip()
        if text:
            self._analysis_told(text)

    def _analysis_told(self, text, only_if_clear=False):
        """Correct the analysis with what the user wrote. With ``only_if_clear`` (the question bar) a sentence
        that is not a correction is left to the guide: False."""
        rows = self._read_site()[0]
        if not rows or (only_if_clear and QUESTION.search(text)):
            return False
        cand = self._candidate()
        key = cand['analysis']['id'] if cand and cand.get('analysis') else 'mobility'
        found = talk.understand(text, rows, key, self._site_fix, {r['id']: r['fields'] for r in rows if r['geometry'] == 'polygon'},
                                assistant_qgis.requests().predict_intent)
        if only_if_clear and not found['ops']:
            return False
        if found['ops']:
            self._analysis_correct(found['ops'], found['ask'])
        else:
            self._analysis_question(found['ask'])
        return True

    def _analysis_correct(self, ops, ask=None):
        """Redraw the preview with the corrections; the project does not change before Apply."""
        rows = {row['id']: row for row in self._read_site()[0]}
        ops = [op for op in ops if op['op'] != 'is' or talk.kind_now(rows[op['id']]) != op['kind'] or not self._analysis_word(rows[op['id']])]
        if not ops:
            return self._analysis_say(escape(tr('È già così sulla mappa: guarda i nomi qui sopra.')))
        self._site_steps.append(self._site_fix)
        self._site_fix = talk.adjust(self._site_fix, ops)
        self.analysis_input.clear()
        home = next((sa.HOME[op['kind']] for op in ops if op['op'] == 'is' and op['kind'] in sa.HOME), None)
        self._refresh_candidates()
        if home:
            self._select_palette('analysis:' + home)
        self._request_preview_safe()
        lines = [escape(line) for line in dict.fromkeys(self._analysis_line(op) for op in ops)]
        self._analysis_say('<b>' + escape(tr('Ho corretto')) + '</b>: ' + '; '.join(lines) + '.')
        if ask is not None:
            self._analysis_question(ask, after=True)

    def _analysis_learn(self):
        """After Apply: the layers the user named are remembered for the next maps too. "Leave it out" is about this map
        only, and what the Assistant guessed by itself teaches nothing."""
        assistant = assistant_qgis.load()
        if assistant is None:
            return
        self._site_lessons = list(assistant.lessons)
        known = {row['id']: row for row in self._site[1]}
        rows = []
        for lid, kind in self._site_fix.get('layers', {}).items():
            if kind == 'other' or lid not in known or kind not in sa.KINDS:
                continue
            _shapes, theme, part = sa.KINDS[kind]
            rows.append(lessons.layer_lesson(known[lid], role=None if theme == 'other' else theme, part=part, kind=kind))
        fresh = [row for row in rows if row not in assistant.lessons]
        if assistant_qgis.teach(fresh):
            self._analysis_say(escape(tr('Me lo ricordo anche per le prossime mappe')) + ': ' + '; '.join(
                escape(f"«{row['name']}» → {self._kind_word(row['kind']).lower()}") for row in fresh)
                + f'. <a {self._link_look()} href="lessons:">{escape(tr("Vedi cosa ha imparato"))}</a>')

    def _analysis_unlearn(self):
        """Undo: what the analysis taught is forgotten. True when the last Apply was an analysis."""
        before, self._site_lessons = self._site_lessons, None
        assistant = assistant_qgis.load()
        if before is not None and assistant is not None and before != assistant.lessons:
            assistant.lessons = []
            assistant_qgis.teach(before) or assistant_qgis.save_local(assistant)
            self._analysis_hush()
        return before is not None

    def _analysis_line(self, op):
        if op['op'] == 'is':
            return tr('«{layer}» fuori dalle analisi').format(layer=op['name']) if op['kind'] == 'other' else (
                f"«{op['name']}» → {self._kind_word(op['kind']).lower()}")
        if op['op'] == 'year':
            return tr('«{layer}»: anno dal campo «{field}»').format(layer=op['name'], field=op['field'])
        one = sa.tuned(op['key'], self._site_fix)
        labels = {key: sa.say(label, tr) for key, label, _colour in one['classes']}
        if op['op'] == 'limits':
            return tr('nuove classi') + ': ' + ' · '.join(labels[key] for _start, key in one['limits'])
        if op['op'] == 'size':
            return tr('segni più grandi') if op['way'] > 0 else tr('segni più piccoli')
        what = labels.get(op.get('cls')) or tr('tutti i colori')
        return what + ': ' + (tr('nuovo colore') if op['op'] == 'colour' else tr('più chiaro') if op['way'] > 0 else tr('più scuro'))

    def _analysis_question(self, ask, after=False):
        """What is missing to understand, with the answers one click away."""
        rows = {row['id']: row for row in self._read_site()[0]}
        known, answers = [rows[lid] for lid in ask['ids'] if lid in rows], []
        if ask['why'] == 'what' and known:
            row = known[0]
            text = escape(tr('Che cos’è «{layer}»?').format(layer=row['name']))
            answers = [(self._kind_word(kind), f"set:{kind}:{row['id']}") for kind in talk.choices(row)]
        elif ask['why'] == 'which' and known and ask['kind']:
            text = escape(tr('Quale layer è «{kind}»?').format(kind=self._kind_word(ask['kind'])) if ask['kind'] != 'other' else
                          tr('Quale layer lascio fuori?'))
            answers = [(row['name'], f"set:{ask['kind']}:{row['id']}") for row in known[:9]]
        elif ask['why'] == 'shape' and known:
            text = escape(tr('«{layer}» non può essere «{kind}»: la sua geometria non è adatta.').format(
                layer=known[0]['name'], kind=self._kind_word(ask['kind']) if ask['kind'] else '?'))
        elif ask['why'] == 'limits':
            text = escape(tr('Questi limiti si sovrappongono. Scrivili insieme, per esempio «soglie 20 e 40».'))
        else:
            text = escape(tr('Non ho capito. Scegli che cos’è un layer dall’elenco qui sopra, oppure prova con:'))
            answers = [(tr(example), 'say:' + tr(example)) for example in self._analysis_examples()]
        self._analysis_say((self.analysis_reply.text() + '<br>' if after else '') + text, answers)

    def _analysis_examples(self):
        cand = self._candidate()
        key = cand['analysis']['id'] if cand and cand.get('analysis') else None
        first = {'density': 'alta oltre il 40 %', 'age': 'classi 1900, 1945 e 1980', 'green_blue': 'acqua più scura', 'mobility': 'le strade non si vedono'}
        return [first.get(key, 'colori più scuri'), 'i sentieri sono ciclabili', 'togli i parchi']

    def _analysis_say(self, html, answers=()):
        """One line, and under it the possible answers as buttons."""
        flow = self.analysis_answers.layout()
        while flow.count():
            flow.takeAt(0).widget().deleteLater()
        self.analysis_chips = {}
        for word, href in answers:
            chip = QPushButton(word)
            chip.setObjectName('GoalChip')
            chip.setAutoDefault(False)
            chip.clicked.connect(lambda _on=False, h=href: QTimer.singleShot(0, lambda: self._analysis_link(h)))
            flow.addWidget(chip)
            chip.show()             # counted at once in the height of the page
            self.analysis_chips[href] = chip
        self.analysis_answers.setVisible(bool(answers))
        self.analysis_reply.setText(html)
        self.analysis_reply.setVisible(bool(html))
        self.analysis_answers.updateGeometry()
        self._fit_source()
        QTimer.singleShot(0, self._fit_source)          # and again when the text knows how it wraps

    def _analysis_hush(self):
        self._analysis_say('')

    def _analysis_link(self, href):
        what, _colon, rest = href.partition(':')
        if what == 'say':
            self.analysis_input.setText(rest)
            return self._analysis_send()
        if what == 'lessons':
            return self._open_assistant()
        if what == 'undo':
            if self._site_steps:
                self._site_fix = self._site_steps.pop()
                self._refresh_candidates()
                self._request_preview_safe()
                self._analysis_say(escape(tr('Correzione annullata.')))
            return None
        if what == 'auto':
            self._site_steps.append(self._site_fix)
            self._site_fix = {**self._site_fix, 'layers': {k: v for k, v in self._site_fix.get('layers', {}).items() if k != rest}}
            self._refresh_candidates()
            self._request_preview_safe()
            return self._analysis_say(escape(tr('Correzione annullata.')))
        kind, _colon, lid = rest.partition(':')
        row = next((r for r in self._read_site()[0] if r['id'] == lid), None)
        if row is not None and kind in sa.KINDS:
            self._analysis_correct([{'op': 'is', 'id': lid, 'name': row['name'], 'kind': kind}])
        return None
