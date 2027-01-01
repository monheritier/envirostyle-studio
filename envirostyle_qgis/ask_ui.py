"""Ask and guide: a panel beside the map that answers, shows how, or does it for you.

A question opens the right page of the guide (picture, short steps, "Portami lì", "Mostrami"). A
request becomes a proposal on the map: "Accetta" applies it, "No, grazie" puts everything back as it
was. The model is ours, ships with the plugin and works offline (envirostyle/assistant/ask.py).
"""
from __future__ import annotations

from pathlib import Path

from qgis.PyQt.QtCore import QSettings, Qt, QTimer
from qgis.PyQt.QtGui import QPixmap
from qgis.PyQt.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QToolButton,
                                 QVBoxLayout, QWidget)

from .assistant_qgis import load as load_assistant, requests, teach
from .envirostyle.assistant.lessons import SURE, request_lesson
from .envirostyle.tokens import ROLE_LABELS
from .guide_topics import TOPICS
from .i18n import tr
from .icons import icon
from .map_stage import FlowLayout
from .navigation import SECTIONS, TOOLS

PICTURES = Path(__file__).with_name('guide')
WIDTH = 316
# what a phrase can be told to mean, in a word or two
MEANING_WORDS = {'warmer': 'più calda', 'cooler': 'più fredda', 'muted': 'più tenue', 'vivid': 'più vivace', 'lighter': 'più chiara', 'darker': 'più scura',
                 'readability': 'più leggibile', 'accessible': 'leggibile anche dai daltonici', 'emphasize': 'in risalto', 'deemphasize': 'più discreta'}
MOODS = ('warmer', 'cooler', 'muted', 'vivid', 'lighter', 'darker')
# where the topics that are not a tool of their own belong in the index
INDEX = ((None, ('improve', 'assistant', 'layer', 'undo', 'sample', 'language')),) + tuple(
    (step, tuple(topic for topic in TOPICS if topic in keys)) for step, keys in (
        ('Stile', ('analysis', 'palette', 'describe', 'photo', 'symbols', 'areas', 'fibonacci', 'editor')),
        ('Controlla', ('verify', 'quality', 'rules', 'vision', 'critic', 'passport')),
        ('Pubblica', ('atlas', 'legend', 'timecube', 'zoom', 'web', 'kit'))))
# what is new, shown once to who updates: (version, ((topic, its own line or None for the one of the guide), ...))
NEWS_KEY = 'news_seen'
NEWS = ('1.1.0', (
    ('assistant', None), ('analysis', None), ('atlas', None), ('describe', None),
    ('symbols', '161 simboli in più: strade, geologia, agricoltura, archeologia, ecologia, mare, turismo. E importi i tuoi SVG.'),
    ('palette', 'C’è anche Grigio bugiardo: grigi di pietra e un solo arancio brace.')))


def _text(text, name='', wrap=True):
    label = QLabel(text)
    label.setWordWrap(wrap)
    label.setTextFormat(Qt.TextFormat.PlainText)
    if name:
        label.setObjectName(name)
    return label


class AskMixin:
    # ------------------------------------------------------------ the panel
    def _build_guide_panel(self):
        self._proposal = None
        panel = QFrame()
        panel.setObjectName('GuidePanel')
        panel.setFixedWidth(WIDTH)
        box = QVBoxLayout(panel)
        box.setContentsMargins(12, 9, 12, 11)
        head = QHBoxLayout()
        self.guide_back = QToolButton()
        self.guide_back.setObjectName('LayerEye')
        self.guide_back.setIcon(icon('list', self))
        self.guide_back.setToolTip(tr('Tutti gli argomenti'))
        self.guide_back.setAccessibleName(tr('Tutti gli argomenti'))
        self.guide_back.clicked.connect(lambda _on=False: self._guide_index())
        head.addWidget(self.guide_back)
        self.guide_title = _text('', 'GuideTitle')
        head.addWidget(self.guide_title, 1)
        close = QToolButton()
        close.setObjectName('LayerEye')
        close.setIcon(icon('x', self))
        close.setToolTip(tr('Chiudi'))
        close.setAccessibleName(tr('Chiudi'))
        close.clicked.connect(lambda _on=False: self._close_guide())
        head.addWidget(close)
        box.addLayout(head)
        self.guide_scroll = QScrollArea()
        self.guide_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.guide_scroll.setWidgetResizable(True)
        self.guide_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        box.addWidget(self.guide_scroll, 1)
        self.guide_panel = panel
        panel.hide()
        return panel

    def _guide_show_page(self, title, index=False):
        """An empty page with its title; returns its layout."""
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 4, 4, 0)
        box.setSpacing(9)
        self.guide_title.setText(title)
        self.guide_back.setVisible(not index)
        old = self.guide_scroll.takeWidget()
        self.guide_scroll.setWidget(page)
        if old is not None:             # the button being clicked may live inside it
            old.hide()
            old.deleteLater()
        self.guide_panel.show()
        self.guide_btn.setChecked(True)
        return box

    def _toggle_guide(self):
        if self.guide_panel.isVisibleTo(self):
            self._close_guide()
        else:
            self._guide_index()

    def _close_guide(self):
        if self._proposal is not None:
            self._refuse_proposal()
        self.guide_panel.hide()
        self.guide_btn.setChecked(False)

    def _guide_row(self, topic):
        picture, title, line, _go, _steps = TOPICS[topic]
        row = QPushButton(tr(title).replace('&', '&&'))
        row.setObjectName('GuideRow')
        row.setIcon(icon(picture, self))
        row.setToolTip(tr(line))
        row.clicked.connect(lambda _on=False: self._guide_page(topic))
        return row

    def _guide_index(self):
        if self._proposal is not None:
            self._refuse_proposal()
        box = self._guide_show_page(tr('Guida'), index=True)
        box.setSpacing(2)
        box.addWidget(_text(tr('Scegli un argomento, oppure scrivi una domanda in alto.'), 'Muted'))
        news = QPushButton(tr('Novità della versione {v}').format(v=NEWS[0]))
        news.setObjectName('GuideRow')
        news.setIcon(icon('star', self))
        news.clicked.connect(lambda _on=False: self._guide_news())
        box.addWidget(news)
        for step, topics in INDEX:
            if step:
                box.addSpacing(8)
                box.addWidget(_text(tr(step), 'SectionLabel'))
            for topic in topics:
                box.addWidget(self._guide_row(topic))
        box.addStretch(1)

    def _guide_news(self):
        """What this version adds: every row opens its page of the guide."""
        box = self._guide_show_page(tr('Novità della versione {v}').format(v=NEWS[0]))
        box.setSpacing(1)
        box.addWidget(_text(tr('Clicca una novità per vedere com’è fatta e dove si trova. Questa pagina resta nella Guida.'), 'Muted'))
        box.addSpacing(6)
        for topic, line in NEWS[1]:
            box.addWidget(self._guide_row(topic))
            about = _text(tr(line or TOPICS[topic][2]), 'Muted')
            about.setContentsMargins(30, 0, 4, 7)
            box.addWidget(about)
        window = QPushButton(tr('Scopri la nuova finestra'))
        window.setObjectName('PrimaryButton')
        window.setToolTip(tr('Un passo alla volta, sui pulsanti veri'))
        window.clicked.connect(lambda _on=False: self._news_tour())
        box.addSpacing(6)
        box.addWidget(window)
        box.addStretch(1)

    def _news_tour(self):
        self._close_guide()
        self._go_section('home')
        QTimer.singleShot(0, lambda: self._start_tour(force=True))      # after the page has taken its place

    def _welcome(self):
        """First opening: the tour for who is new, what is new for who already knew EnviroStyle. Once each."""
        settings = QSettings('EnviroStyle', 'Studio')
        seen = str(settings.value(NEWS_KEY, '')) == NEWS[0]
        if self._start_tour() is None and not seen and not self.guide_panel.isVisibleTo(self):
            if self.width() < 970:
                return              # no room beside the map: the page waits in the guide
            self._guide_news()
        settings.setValue(NEWS_KEY, NEWS[0])

    def _guide_page(self, topic, others=(), note=''):
        """One topic: what it does, a picture, the steps, and two ways to go on."""
        _picture, title, line, go, steps = TOPICS[topic]
        box = self._guide_show_page(tr(title))
        self._guide_topic = topic
        if note:
            box.addWidget(_text(note, 'Muted'))
        box.addWidget(_text(tr(line)))
        file = PICTURES / f'{topic}.jpg'
        if file.is_file():
            pixmap = QPixmap(str(file))
            width = self.guide_panel.width() - 44
            shown = QLabel()
            shown.setPixmap(pixmap.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation))
            shown.setAccessibleName(tr(title))
            box.addWidget(shown)
        for number, (_where, text) in enumerate(steps, 1):
            row = QHBoxLayout()
            row.setSpacing(9)
            count = _text(str(number), 'SectionLabel', wrap=False)
            row.addWidget(count, 0, Qt.AlignmentFlag.AlignTop)
            row.addWidget(_text(tr(text)), 1)
            box.addLayout(row)
        buttons = QHBoxLayout()
        show = QPushButton(tr('Mostrami'))
        show.setObjectName('PrimaryButton')
        show.setToolTip(tr('Un passo alla volta, sui pulsanti veri'))
        show.clicked.connect(lambda _on=False: self._guide_walk(topic))
        there = QPushButton(tr('Portami lì'))
        there.clicked.connect(lambda _on=False: self._use_topic(go))
        for button in (show, there):
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            buttons.addWidget(button)
        box.addLayout(buttons)
        if others:
            box.addWidget(_text(tr('Cercavi altro?'), 'SectionLabel'))
            for other in others:
                box.addWidget(self._guide_row(other))
        box.addStretch(1)

    # ------------------------------------------------------------ taking the user there
    def _use_topic(self, go):
        """Open the page a topic lives on. Tools that open a window of their own are only pointed at."""
        if go in {key for key, *_ in SECTIONS} | {'home'}:
            self._go_section(go)
        elif go in {key for key, *_ in TOOLS}:
            self._use_tool(go)

    def _guide_target(self, where):
        if where == 'apply_btn' and self.current_section() == 'home':
            self._improve()                 # the proposal the step talks about (seen, not applied)
        if where == 'pal_list' and not self._candidates:
            return self.pal_empty           # nothing generated yet: the place where the palettes will be
        if where == 'analysis_input' and self.analysis_talk.isHidden():
            return self.analysis_read       # nothing to correct yet: the Assistant is off or the map is empty
        if where.startswith('tool:'):
            return self.tool_buttons[where[5:]]
        if where == 'apply_btn' and self.apply_btn.isHidden() and self.current_section() != 'home':
            return self.go_area             # nothing left to apply: the place where the button lives
        return getattr(self, where)

    def _guide_walk(self, topic):
        """The steps of the page, one after the other, pointing at the real controls."""
        from .tour import TourBubble
        _picture, title, _line, go, steps = TOPICS[topic]
        self._use_topic(go)
        if topic == 'timecube':
            self._atlas_select_kind('time')
        if getattr(self, '_tour', None) is not None:
            self._tour.finish()
        self._tour = TourBubble(self, [(lambda w=where: self._guide_target(w), tr(title), tr(text)) for where, text in steps])
        QTimer.singleShot(0, self._tour.show_step)      # after the page has taken its place

    # ------------------------------------------------------------ asking
    def _ask_layers(self):
        from .envirostyle.data_nature import QUANTITATIVE
        plan = self._home_plan()
        natures = {lid: v.get('nature') for lid, v in getattr(self._home_workflow, 'verdicts', {}).items()}
        return [{'id': r['id'], 'name': r['name'], 'role': r['role'], 'include': bool(r['include']),
                 'optional': bool(r.get('optional')), 'protected': natures.get(r['id']) == QUANTITATIVE}
                for r in plan['layers']]

    def _ask(self, *_):
        from .envirostyle.assistant.ask import answer, guesses, meaning
        text = self.ask_input.text().strip()
        if not text:
            return self._guide_index()
        if self._proposal is not None:
            self._refuse_proposal()
        if self._analysis_active() and self.current_section() == 'colors' and self._analysis_told(text, only_if_clear=True):
            return None                     # a correction of the analysis on screen
        try:
            layers = self._ask_layers()
        except Exception:   # noqa: BLE001 - without a map the guide still answers
            layers = []
        names = {c['name']: c['id'] for c in map(self._palette_name, self._all_palettes())}
        model = requests()
        found = answer(text, layers, list(names), model)
        said = meaning(text, model)
        self._request = (text, *said) if said and any(op['op'] == said[0] for op in found['ops']) else None
        topics = found['topics']
        best = topics[0] if topics else None
        if found['refused'] and not found['ops']:
            return self._said(tr('Meglio di no'), tr('«{layers}»: qui i colori hanno un significato, cioè classi o valori. Non li cambio.').format(
                layers=', '.join(found['refused'])))
        if found['ops'] and layers and self._propose(found['ops'], names, topics):
            return
        if best == 'verify' and found['sure'] and not found['question']:
            return self._propose_fixes()
        if best == 'undo' and found['sure'] and not found['question'] and self._can_undo_here():
            return self._undo_asked()
        if best == 'improve' and found['sure'] and not found['question'] and layers:
            self._improve()
            return self._proposal_page(tr('Ecco la palette che sceglierei per questa mappa.'), self._last_snapshot)
        if best is None:
            box = self._guide_show_page(tr('Non ho capito'))
            if layers and not found['question']:
                self._meaning_row(box, text, guesses(text, layers, model, least=.08), tr('Forse volevi la mappa così?'))
            box.addWidget(_text(tr('So rispondere su EnviroStyle e cambiare colori e stili della mappa. Prova così:')))
            for example in ('come esporto la legenda?', 'strade più visibili', 'fiume blu', 'colori più caldi', 'correggi i problemi'):
                button = QPushButton('«' + tr(example) + '»')
                button.setObjectName('GuideRow')
                button.clicked.connect(lambda _on=False, t=tr(example): (self.ask_input.setText(t), self._ask()))
                box.addWidget(button)
            box.addStretch(1)
            return None
        return self._guide_page(best, topics[1:], '' if found['sure'] else tr('Non sono sicuro: forse intendevi questo.'))

    @staticmethod
    def _palette_name(entry):
        return {'name': entry['name'], 'id': entry['id']}

    @staticmethod
    def _all_palettes():
        from .envirostyle.vocabulary import list_design_palettes
        return [e for e in list_design_palettes() if e.get('variant') != 'high_contrast']

    # ------------------------------------------------------------ a proposal: tried on the map, kept or thrown away
    def _snapshot(self):
        item = self.pal_list.currentItem()
        return {'section': self.current_section(), 'source': self._source, 'sector': self._sector,
                'asked': list(self._asked), 'recommended': self._recommended, 'overrides': dict(self._layer_overrides),
                'flat': set(self._flat_roles), 'shade': set(self._shade_roles), 'contrast': self.pal_hc.isChecked(),
                'palette': item.data(Qt.ItemDataRole.UserRole) if item is not None else None}

    @property
    def _last_snapshot(self):
        return getattr(self, '_before_improve', None) or self._snapshot()

    def _select_palette(self, palette_id):
        for row in range(self.pal_list.count()):
            if self.pal_list.item(row).data(Qt.ItemDataRole.UserRole) == palette_id:
                self.pal_list.setCurrentRow(row)
                self.pal_list.scrollToItem(self.pal_list.item(row))
                return True
        return False

    def _propose(self, ops, names, topics=()):
        """Try the understood operations on the preview. False when none of them can be done here."""
        from .envirostyle.assistant.conversation import (MOOD_LABELS, describe, emphasis_variant, keep_hue_variant,
                                                         mood_variant)
        from .envirostyle.map_goals import goal
        before = self._snapshot()
        self._go_section('colors')
        candidate = self._candidate() or {}
        if (self._applied_key is None and self._recommended is None and before['section'] != 'colors'):
            candidate = {}                      # nothing chosen yet: start from the palette made for this map
        # one layer was asked for: the others stay as they are, unless a palette is already being tried
        only = all(op['op'] == 'paint' for op in ops) and (before['section'] != 'colors' or self._applied_key == self._map_key())
        self._clear_auto_keep()
        if only:
            painted = {lid for op in ops for lid in op['ids']}
            for row in self._home_plan()['layers']:
                if row['id'] not in painted:
                    self._layer_overrides.setdefault(row['id'], {'keep': True, 'auto': True})
        wanted, done, refused = None, [], []
        for op in ops:
            if op['op'] == 'palette':
                wanted = names[op['palette']]
                done.append(op)
            elif op['op'] == 'goal':
                self._recommended = self._home_workflow.change_goal(op['goal'])['preset']
                candidate = {}
                done.append(op)
        if wanted or not candidate:
            if not wanted and self._recommended is None:
                self._recommended = self._home_plan()['preset']
            self._sector = 'all'
            self._sync_sector()
            self._set_source('palette')
            if not (wanted and self._select_palette(wanted)):
                self.pal_list.setCurrentRow(0)
        candidate = self._candidate()
        if candidate is None:
            self._restore(before)
            return False
        preset, changed = self._map_preset(candidate), False
        for op in ops:
            kind = op['op']
            if kind in MOODS:
                variant = mood_variant(preset, kind)
            elif kind in ('emphasize', 'deemphasize'):
                variant = emphasis_variant(preset, op['role'], 1 if kind == 'emphasize' else -1)
            elif kind == 'keep_hue':
                self._shade_roles.add(op['role'])
                done.append(op)
                variant = keep_hue_variant(preset, op['role'])
                if variant is None:             # already in its family: only the shades apply
                    continue
                preset, changed = variant, True
                continue
            else:
                if kind == 'flat':
                    self._flat_roles.add(op['role'])
                elif kind == 'paint':
                    for lid in op['ids']:
                        self._layer_overrides[lid] = {'color': op['color']}
                elif kind in ('exclude', 'protect'):
                    for lid in op['ids']:
                        self._layer_overrides[lid] = {'keep': True}
                elif kind == 'include':
                    for lid in op['ids']:
                        self._layer_overrides.pop(lid, None)
                elif kind in ('readability', 'accessible'):
                    if self.pal_hc.isChecked():
                        continue                # already on: the check does the rest
                    self.pal_hc.setChecked(True)
                elif kind not in ('palette', 'goal'):
                    continue
                if op not in done:
                    done.append(op)
                continue
            if variant is None:
                refused.append(op)
            else:
                preset, changed = variant, True
                done.append(op)
        if not done:
            self._restore(before)
            if any(op['op'] in ('readability', 'accessible') for op in ops):
                return self._propose_fixes() is not False
            if refused:
                box = self._guide_show_page(tr('Meglio di no'))
                box.addWidget(_text(tr('Non ho cambiato «{what}»: avrebbe peggiorato la leggibilità.').format(
                    what=', '.join(tr(MOOD_LABELS.get(op['op'], op['op'])) for op in refused))))
                box.addStretch(1)
                return True
            return False
        if changed:
            asked = {'id': 'asked_' + candidate['id'].replace('asked_', ''), 'entry': None, 'user_authored': False,
                     'name': '✦ ' + candidate['name'].replace('✦ ', '').replace('★ ' + tr('Consigliata') + ': ', ''),
                     'subtitle': ', '.join(tr(label) for label in preset.get('mood_labels', [])),
                     'map_roles': dict(preset['colors']), 'outlines': {}, 'swatches': [
                         {'hex': hex_, 'order': i} for i, hex_ in enumerate(preset['colors'].values(), 1)][:5],
                     'water_scheme': candidate.get('water_scheme', 'adriatic'), 'warnings': []}
            self._asked = [asked]
            self._refresh_candidates()
            self._select_palette(asked['id'])
        self._request_preview()
        words = [describe(op, tr, goal_label=lambda g: tr(goal(g)['label']),
                          role_label=lambda r: tr(ROLE_LABELS.get(r, r))) for op in done]
        if not only and not any(op['op'] == 'palette' for op in done):
            words.append(tr('Palette') + ': ' + candidate['name'].replace('★ ' + tr('Consigliata') + ': ', ''))
        if refused:
            words.append(tr('Non ho cambiato «{what}»: avrebbe peggiorato la leggibilità.').format(
                what=', '.join(tr(MOOD_LABELS.get(op['op'], op['op'])) for op in refused)))
        self._proposal_page('\n'.join('• ' + word for word in words), before, topics)
        return True

    def _clear_auto_keep(self):
        """The layers left alone because only one was asked for follow the palette again."""
        self._layer_overrides = {lid: choice for lid, choice in self._layer_overrides.items() if not choice.get('auto')}

    def _proposal_page(self, text, before, topics=(), accept=None):
        """What was understood, and the two answers. Nothing is written before "Accetta"."""
        box = self._guide_show_page(tr('Ho preparato una proposta'))
        self._proposal = {'before': before, 'accept': accept or self._apply_map}
        frame = QFrame()
        frame.setObjectName('Proposal')
        inner = QVBoxLayout(frame)
        inner.setContentsMargins(12, 11, 12, 12)
        inner.setSpacing(9)
        inner.addWidget(_text(text))
        inner.addWidget(_text(tr('La vedi sulla mappa. Il progetto non è ancora cambiato.'), 'Muted'))
        row = QHBoxLayout()
        self.accept_btn = QPushButton(tr('Accetta'))
        self.accept_btn.setObjectName('PrimaryButton')
        self.accept_btn.clicked.connect(lambda _on=False: self._accept_proposal())
        self.refuse_btn = QPushButton(tr('No, grazie'))
        self.refuse_btn.clicked.connect(lambda _on=False: self._refuse_proposal(say=True))
        for button in (self.accept_btn, self.refuse_btn):
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            row.addWidget(button)
        inner.addLayout(row)
        box.addWidget(frame)
        if topics:
            box.addWidget(_text(tr('Per saperne di più'), 'SectionLabel'))
            for topic in topics[:2]:
                box.addWidget(self._guide_row(topic))
        box.addStretch(1)

    # ------------------------------------------------------------ "you got me wrong": said once, learned on this computer
    def _meaning_row(self, box, text, meanings, title):
        """The other things a phrase may mean, one click each. A click tries it; accepting teaches it."""
        if not meanings:
            return
        box.addWidget(_text(title))
        chips = QWidget()
        flow = FlowLayout(chips)
        for intent in meanings:
            chip = QPushButton(tr(MEANING_WORDS[intent]))
            chip.setObjectName('GoalChip')
            chip.clicked.connect(lambda _on=False, i=intent: self._meant(text, i))
            flow.addWidget(chip)
        box.addWidget(chips)

    def _meant(self, text, intent):
        from .envirostyle.assistant.ask import Told
        from .envirostyle.assistant.conversation import interpret
        layers = self._ask_layers()
        ops = [op for op in interpret(text, Told(intent), layers) if op['op'] == intent]
        self._request = (text, intent, 0.0)         # learned with "Accetta": a click may only be a change of mind
        self.ask_input.setText(text)
        if ops and self._propose(ops, {}) and self._proposal is not None and load_assistant() is not None:
            page = self.guide_scroll.widget().layout()
            page.insertWidget(page.count() - 1, _text(tr('Se accetti, d’ora in poi «{text}» per me vuol dire «{meaning}».').format(
                text=text, meaning=tr(MEANING_WORDS[intent])), 'Muted'))

    def _accept_proposal(self):
        proposal, self._proposal = self._proposal, None
        if proposal is None:
            return
        if proposal['accept'] == self._apply_map:
            self._timer.stop()          # what is accepted is what was asked, even before the preview was drawn
            self._render_preview()
        proposal['accept']()
        self._accepted()

    def _accepted(self):
        self._proposal = None
        request, self._request = getattr(self, '_request', None), None
        if request and request[2] < SURE:       # understood, but not for sure: the yes is worth remembering
            teach([request_lesson(*request[:2])])
        self._said(tr('Fatto'), tr('Se cambi idea, il pulsante in basso a destra riporta tutto com’era.'))

    def _refuse_proposal(self, say=False):
        proposal, self._proposal = self._proposal, None
        if proposal is None:
            return
        self._restore(proposal['before'])
        if say:
            box = self._guide_show_page(tr('Tutto come prima'))
            request, self._request = getattr(self, '_request', None), None
            if request:                         # a no alone may be a matter of taste: it teaches nothing until the user says why
                from .envirostyle.assistant.ask import guesses
                self._meaning_row(box, request[0], guesses(request[0], self._ask_layers(), requests(), skip=(request[1],)),
                                  tr('Avevo capito male? Scegli cosa intendevi:'))
            box.addWidget(_text(tr('Scrivi in alto che cosa vorresti di diverso, per esempio «più tenue» o «fiume blu».')))
            box.addStretch(1)

    def _leave_proposal(self):
        """Going somewhere else without answering is a no."""
        if self._proposal is not None:
            self._refuse_proposal()
            self._close_guide()

    def _said(self, title, text):
        box = self._guide_show_page(title)
        box.addWidget(_text(text))
        box.addStretch(1)

    def _restore(self, before):
        self._asked, self._recommended = before['asked'], before['recommended']
        self._layer_overrides = before['overrides']
        self._flat_roles, self._shade_roles = before['flat'], before['shade']
        self.pal_hc.setChecked(before['contrast'])
        self._sector = before['sector']
        self._sync_sector()
        self._source = before['source']
        self.source_stack.setCurrentIndex({'describe': 0, 'photo': 2, 'analysis': 3}.get(self._source, 1))
        self._refresh_candidates()
        self._select_palette(before['palette'])
        self._go_section(before['section'])

    def _propose_fixes(self):
        """"Correggi i problemi": what can be corrected safely, all at once and only if accepted."""
        before = self._snapshot()
        self._go_section('verify')
        self._verify_timer.stop()
        self._readiness_check()
        rows = self.doctor_list.fixable()
        if not rows:
            self._said(tr('Nessun problema da correggere in automatico'),
                       tr('Le schede accanto alla mappa dicono che cosa resta da vedere a mano.') if self.doctor_list.problems()
                       else tr('Nessun problema trovato nei controlli automatici.'))
            return None
        words = '\n'.join('• ' + row['text'] for row in rows[:6])
        if len(rows) > 6:
            words += '\n' + tr('… e altri {n}').format(n=len(rows) - 6)
        self._proposal_page(tr('Correggo questi problemi:') + '\n' + words, before, accept=self._verify_fix_all)
        return None

    def _can_undo_here(self):
        return bool(self._last_map or self._last_applied or self._last_area or self._fixer.can_undo)

    def _undo_asked(self):
        """"Torna come prima": the last change, wherever it was made."""
        if self._last_map or self._last_applied or self._last_area:
            if self.current_section() in ('verify', 'quality'):
                self._go_section('home')
        else:
            self._go_section('verify')
        self._undo_clicked()
        self._said(tr('Tutto come prima'), tr('Ho annullato l’ultima modifica.'))
