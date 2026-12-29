"""The EnviroStyle Assistant and its Design Memory: one small window for what they know and how to switch them off.

The Assistant is our own model, downloaded only on request; it works and learns on this computer. The palette
proposed by the Home and the reading of the layers use it when it is on (smart_workflow_qgis.py), and it learns
from every palette applied to the whole map and from every correction said in words (envirostyle/assistant/lessons.py). AssistantMixin keeps it in sight: a button beside the question
bar, and a card on the Home that presents it until it is switched on or put aside.
"""
from __future__ import annotations

import json

from qgis.PyQt.QtCore import QSettings, Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QProgressDialog,
    QPushButton, QVBoxLayout,
)

from . import assistant_qgis
from .envirostyle.assistant import lessons, memory as design_memory
from .envirostyle.assistant.manifest import METRICS, SIZE, VERSION
from .envirostyle.atlas_plan import THEMES
from .envirostyle.map_goals import GOALS
from .envirostyle.smart_workflow import ROLE_LABELS
from .i18n import tr
from .icons import icon
from .ui_theme import qss, qt_tokens


CARD_KEY = 'assistant/card_put_aside'       # the model version whose card the user closed
INVITED = 'assistant/invited'           # how many lessons there were when the user was last asked to share them
INVITE_EVERY = 5


def to_invite(assistant):
    asked = int(QSettings('EnviroStyle', 'Studio').value(INVITED, 0) or 0)
    if asked > len(assistant.lessons):          # some were forgotten since: count from here
        set_invited(assistant)
        return False
    return len(assistant.lessons) - asked >= INVITE_EVERY


def set_invited(assistant):
    QSettings('EnviroStyle', 'Studio').setValue(INVITED, len(assistant.lessons))


def lesson_words(row):
    """A lesson as the user said it."""
    if row['what'] == 'request':
        from .ask_ui import MEANING_WORDS
        return f"«{row['text']}» → {tr(MEANING_WORDS[row['intent']])}"
    from .analysis_ui import AnalysisMixin
    return f"«{row['name']}» → " + (AnalysisMixin._kind_word(row['kind']) if row.get('kind') else tr(THEMES[row['role']])).lower()


MEGABYTES = f'{SIZE / 1e6:.0f} MB'


def readings(assistant, descriptors):
    """[(layer name, what it is about or None when unsure, probability)] of the layers of the open map."""
    out = []
    for desc in descriptors:
        if desc.get('kind') == 'vector':
            _role, sure, theme = assistant.predict_role(desc)
            known = theme != 'other' and sure >= assistant.threshold('role')
            out.append((desc['name'], tr(THEMES[theme]) if known else None, sure))
    return out


class AssistantMixin:
    """The Assistant in the Studio window."""

    def _build_assistant_button(self):
        self.assistant_btn = QPushButton()
        self.assistant_btn.setMinimumHeight(32)
        self.assistant_btn.setIcon(icon('wand-sparkles', self))
        self.assistant_btn.clicked.connect(lambda _on=False: self._open_assistant())
        return self.assistant_btn

    def _build_assistant_card(self):
        card = self.assistant_card = QFrame()
        card.setObjectName('Proposal')
        box = QVBoxLayout(card)
        box.setContentsMargins(13, 11, 13, 11)
        box.setSpacing(6)
        self.assistant_new, self.assistant_name, self.assistant_line = QLabel(), QLabel(), QLabel()
        self.assistant_new.setObjectName('AssistantNew')
        self.assistant_name.setObjectName('InspirationName')
        for label in (self.assistant_new, self.assistant_name, self.assistant_line):
            label.setWordWrap(True)
            box.addWidget(label)
        self.assistant_help = QLabel()          # after a few corrections, never insisting: one line, once every INVITE_EVERY
        self.assistant_help.setObjectName('Muted')
        self.assistant_help.setWordWrap(True)
        self.assistant_help.linkActivated.connect(self._assistant_invited)
        box.addWidget(self.assistant_help)
        row = QHBoxLayout()
        self.assistant_go, self.assistant_later = QPushButton(), QPushButton(tr('Non ora'))
        self.assistant_go.setObjectName('CardAction')
        self.assistant_later.setObjectName('LinkButton')
        self.assistant_go.clicked.connect(lambda _on=False: self._open_assistant())
        self.assistant_later.clicked.connect(lambda _on=False: self._assistant_put_aside())
        row.addWidget(self.assistant_go)
        row.addWidget(self.assistant_later)
        self.assistant_analyses = QPushButton(tr('Vedi le analisi'))
        self.assistant_analyses.setObjectName('CardAction')
        self.assistant_analyses.clicked.connect(lambda _on=False: self._use_tool('analysis'))
        row.addWidget(self.assistant_analyses)
        row.addStretch(1)
        box.addLayout(row)
        return card

    def _assistant_put_aside(self):
        QSettings('EnviroStyle', 'Studio').setValue(CARD_KEY, VERSION)
        self._sync_assistant()

    def _assistant_invited(self, href):
        assistant = assistant_qgis.load()
        if assistant is not None:
            set_invited(assistant)
            if href == 'share':
                ShareDialog(self, assistant).exec()
        self._sync_assistant()

    def _assistant_readings(self):
        """What it says of the open map; nothing when it is off or there is no map."""
        assistant, workflow = assistant_qgis.load(), getattr(self, '_home_workflow', None)
        return readings(assistant, workflow.descriptors) if assistant is not None and workflow is not None else []

    def _sync_assistant(self):
        """The button says whether it is new, on or off; the card presents it, then says what it has understood."""
        state = assistant_qgis.status()
        on = state == 'ok' and assistant_qgis.enabled()
        text = tr('Assistente attivo') if on else tr('Assistente spento') if state == 'ok' else tr('Assistente') + ' · ' + tr('Novità')
        narrow = self.width() < 970
        self.assistant_btn.setText('' if narrow else text)
        self.assistant_btn.setAccessibleName(text)
        self.assistant_btn.setToolTip(text + '\n' + tr('Riconosce i layer e l’obiettivo della mappa, sul tuo computer'))
        name = 'AssistantOn' if on else 'AssistantOff' if state == 'ok' else 'AssistantFresh'
        if self.assistant_btn.objectName() != name:
            self.assistant_btn.setObjectName(name)
            self.assistant_btn.style().unpolish(self.assistant_btn)
            self.assistant_btn.style().polish(self.assistant_btn)
        aside = str(QSettings('EnviroStyle', 'Studio').value(CARD_KEY, '')) == str(VERSION)
        rows = self._assistant_readings() if on else []
        self.assistant_card.setVisible(bool(rows) if on else state != 'ok' and not aside)
        self.assistant_later.setVisible(not on)
        self.assistant_analyses.setVisible(on)
        self.assistant_new.setVisible(not on)
        assistant = assistant_qgis.load() if on else None
        self.assistant_help.setVisible(assistant is not None and to_invite(assistant))
        if self.assistant_help.isVisibleTo(self.assistant_card):
            look = f'style="color:{qt_tokens(self)["link"]}; text-decoration:none"'
            self.assistant_help.setText(tr('Gli hai insegnato {n} cose. Vuoi aiutare a migliorarlo per tutti?').format(n=len(assistant.lessons))
                                        + f' <a {look} href="share">{tr("Vedi cosa invieresti")}</a> · <a {look} href="later">{tr("Non ora")}</a>')
        if on:
            known = [theme for _n, theme, _p in rows if theme]
            self.assistant_name.setText(tr('L’assistente ha letto la tua mappa'))
            self.assistant_line.setText(tr('Layer riconosciuti: {k} su {n}.').format(k=len(known), n=len(rows))
                                        + (' ' + ', '.join(dict.fromkeys(known)) + '.' if known else ''))
            self.assistant_go.setText(tr('Vedi cosa ha capito'))
        else:
            self.assistant_new.setText(tr('Novità'))
            self.assistant_name.setText(tr('L’assistente EnviroStyle'))
            self.assistant_line.setText(tr('Un modello nostro che capisce di cosa parla ogni layer e a cosa serve la mappa: colori consigliati '
                                           'e atlante partono da lì. Lavora sul tuo computer.'))
            self.assistant_go.setText(tr('Scopri e attiva'))

    def _open_assistant(self):
        AssistantDialog(self, self._assistant_readings).exec()
        if getattr(self, '_home_workflow', None) is not None:
            self._home_workflow.plan = None         # read again: the assistant or the preferences may have changed
        self._sync_assistant()
        self._sync_section_buttons()
        if self._source == 'analysis':
            self._refresh_candidates()
        if self._legend_active() and self._is_atlas():
            self._request_preview()


class AssistantDialog(QDialog):
    def __init__(self, parent=None, read=lambda: []):
        super().__init__(parent)
        self._reply, self._read = None, read
        self.setWindowTitle(tr('Assistente e memoria di design'))
        self.setObjectName('EnviroStyleMakeover_v120')      # the shared window style
        self.setStyleSheet(qss(qt_tokens(parent or self)))
        self.resize(600, 460)
        box = QVBoxLayout(self)
        box.setSpacing(10)
        self.state = self._words('')
        box.addWidget(self.state)
        self.promise = self._words('')
        box.addWidget(self.promise)
        row = QHBoxLayout()
        self.download_btn = self._button('', self.download)
        self.download_btn.setObjectName('PrimaryButton')
        self.on_box = QCheckBox(tr('Assistente attivo'))
        self.on_box.toggled.connect(self._toggled)
        row.addWidget(self.download_btn)
        row.addWidget(self.on_box)
        row.addStretch(1)
        box.addLayout(row)
        self.map_words = self._words(tr('Ecco cosa ha capito di questa mappa:'))
        self.map_list = QListWidget()
        self.map_list.setAccessibleName(tr('Ecco cosa ha capito di questa mappa:'))
        self.map_list.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.map_list.setMaximumHeight(150)
        box.addWidget(self.map_words)
        box.addWidget(self.map_list)
        self.intro = self._words(tr('Ecco cosa l’assistente ha capito dei tuoi gusti. Togli la spunta a una frase per non usarla '
                                    'più nelle proposte, oppure dimenticala. Le regole di sicurezza restano sempre valide.'))
        box.addWidget(self.intro)
        self.listing = QListWidget()
        self.listing.setAccessibleName(tr('Memoria di design'))
        self.listing.itemChanged.connect(self._sentence_toggled)
        box.addWidget(self.listing, 1)
        self.forget_one = self._button(tr('Dimentica la frase selezionata'), self._forget_sentence)
        self.forget_all = self._button(tr('Dimentica ciò che ha imparato su questo computer'), self._forget_all)
        self.export_btn = self._button(tr('Esporta esempi per migliorare l’assistente…'), self._export)
        self.remove_btn = self._button(tr('Rimuovi l’assistente'), self._remove)
        for pair in ((self.forget_one, self.forget_all), (self.export_btn, self.remove_btn)):
            row = QHBoxLayout()
            for button in pair:
                row.addWidget(button, 1)
            box.addLayout(row)
        close = self._button(tr('Chiudi'), self.accept)
        box.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
        self.fill()

    @staticmethod
    def _words(text):
        label = QLabel(text)
        label.setWordWrap(True)
        return label

    @staticmethod
    def _button(text, slot):
        button = QPushButton(text)
        button.clicked.connect(lambda _on=False: slot())
        return button

    # ------------------------------------------------------------ what is shown
    def fill(self):
        state = assistant_qgis.status()
        self.assistant = assistant = assistant_qgis.load()
        accuracy = METRICS['role_gold_test']['accuracy']      # titles labelled by hand, never seen before
        self.download_btn.setVisible(state != 'ok')
        self.download_btn.setText(tr('Ripara l’assistente…') if state == 'invalid' else tr('Scarica e attiva ({size})').format(size=MEGABYTES))
        self.on_box.setVisible(state == 'ok')
        self.on_box.blockSignals(True)
        self.on_box.setChecked(assistant_qgis.enabled())
        self.on_box.blockSignals(False)
        if state == 'invalid':
            text = tr('Il file dell’assistente è danneggiato o non corrisponde: riparalo scaricandolo '
                      'di nuovo. Intanto decidono le regole.')
        elif state == 'missing':
            text = tr('L’assistente EnviroStyle è un modello nostro, facoltativo e gratuito.')
        elif assistant is None:
            text = tr('Assistente spento: decidono solo le regole.')
        else:
            text = tr('Assistente attivo: ha imparato da {n} mappe applicate su questo computer.').format(n=assistant.events)
        self.state.setText(text)
        if assistant is not None and assistant.lessons:
            self.state.setText(self.state.text() + ' ' + tr('Cose che gli hai insegnato tu: {n}.').format(n=len(assistant.lessons)))
        self.promise.setVisible(state != 'ok')
        self.promise.setText('\n'.join('•  ' + line for line in (
            tr('Capisce di cosa parla ogni layer, anche dai nomi difficili: indovina il ruolo nel {acc} dei nomi di prova.').format(
                acc=f'{accuracy:.0%}'),
            tr('Riconosce l’obiettivo della mappa: colori consigliati e atlante partono da lì.'),
            tr('Impara dalle tue scelte. Ciò che impara resta su questo computer e puoi cancellarlo.'),
            tr('Non è un servizio online: scarichi un file da GitHub, verificato prima dell’uso, e nessun dato viene inviato.'),
            tr('I colori con un significato, come classi e valori, restano protetti.'))))
        rows = self._read() if assistant is not None else []
        self.map_list.clear()
        for name, theme, sure in rows:
            self.map_list.addItem(f'{name}   →   {theme}  ({sure:.0%})' if theme else f'{name}   →   ' + tr('non è sicuro: decidono le regole'))
        self.map_words.setVisible(bool(rows))
        self.map_list.setVisible(bool(rows))
        for widget in (self.intro, self.listing, self.forget_one, self.forget_all, self.export_btn):
            widget.setVisible(assistant is not None)
        self.remove_btn.setVisible(state != 'missing')
        self._fill_sentences()
        self.layout().activate()
        self.resize(600, (600 if rows else 460) if assistant is not None else self.layout().totalHeightForWidth(600))

    def _fill_sentences(self):
        self.listing.blockSignals(True)
        self.listing.clear()
        for row in reversed(self.assistant.lessons if self.assistant is not None else ()):      # what was said in words comes first
            item = QListWidgetItem(tr('Mi hai detto') + ': ' + lesson_words(row))
            item.setData(Qt.ItemDataRole.UserRole, 'lesson ' + lessons.key_of(row))
            self.listing.addItem(item)
        goals = {g['id']: tr(g['label']) for g in GOALS}
        for sentence in design_memory.statements(self.assistant.memory) if self.assistant is not None else ():
            item = QListWidgetItem(design_memory.describe(sentence, tr, goal_label=lambda g: goals.get(g, g),
                                                          role_label=lambda r: tr(ROLE_LABELS.get(r, r))))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if sentence['on'] else Qt.CheckState.Unchecked)
            item.setData(Qt.ItemDataRole.UserRole, sentence['id'])
            self.listing.addItem(item)
        if not self.listing.count():
            self.listing.addItem(tr('Ancora niente: la memoria si riempie applicando, annullando e correggendo le proposte.'))
        self.listing.blockSignals(False)

    # ------------------------------------------------------------ the model
    def download(self):
        """Only from this button, whose window says what is downloaded and from where."""
        progress = QProgressDialog(tr('Scarico l’assistente…'), tr('Annulla'), 0, 100, self)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.setValue(0)
        self.download_btn.setEnabled(False)

        def on_progress(received, total):
            progress.setValue(min(99, int(100 * received / max(1, total))))

        def on_done(error):
            self._reply = None
            progress.reset()
            self.download_btn.setEnabled(True)
            if error and error != 'cancelled':
                QMessageBox.warning(self, tr('Scarica l’assistente EnviroStyle'), tr('Download non riuscito: ') + error)
            elif not error:
                assistant_qgis.set_enabled(True)
            self.fill()

        self._reply = assistant_qgis.start_download(on_progress, on_done)
        progress.canceled.connect(lambda: self._reply is not None and self._reply.abort())

    def _toggled(self, on):
        assistant_qgis.set_enabled(on)
        self.fill()

    def _remove(self):
        assistant_qgis.uninstall()
        self.fill()

    # ------------------------------------------------------------ the memory
    def _sentence_toggled(self, item):
        sentence = item.data(Qt.ItemDataRole.UserRole)
        if sentence and not sentence.startswith('lesson '):
            design_memory.set_on(self.assistant.memory, sentence, item.checkState() == Qt.CheckState.Checked)
            assistant_qgis.save_local(self.assistant)

    def _forget_sentence(self):
        item = self.listing.currentItem()
        sentence = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if sentence:
            if sentence.startswith('lesson '):
                self.assistant.forget_lesson(sentence[len('lesson '):])
            else:
                design_memory.forget(self.assistant.memory, sentence)
            assistant_qgis.save_local(self.assistant)
            self._fill_sentences()

    def _forget_all(self):
        assistant_qgis.forget()
        self.fill()

    def _export(self):
        if not self.assistant.lessons:
            QMessageBox.information(self, tr('Esempi'), tr('Non ci sono ancora esempi: correggi un’analisi o una proposta e riprova.'))
            return
        ShareDialog(self, self.assistant).exec()

    def closeEvent(self, event):
        if self._reply is not None:
            self._reply.abort()
        super().closeEvent(event)


class ShareDialog(QDialog):
    """Every line that would leave, each with its tick. It goes out only from the user's own e-mail program."""

    def __init__(self, parent, assistant):
        super().__init__(parent)
        self.assistant = assistant
        self.setWindowTitle(tr('Aiuta a migliorare l’assistente'))
        self.setObjectName('EnviroStyleMakeover_v120')      # the shared window style
        self.setStyleSheet(qss(qt_tokens(parent or self)))
        self.resize(520, 440)
        box = QVBoxLayout(self)
        box.setSpacing(10)
        words = AssistantDialog._words
        box.addWidget(words(tr('Queste sono le tue correzioni. Le controllo a mano prima di usarle per la prossima versione dell’assistente.')))
        self.rows = QListWidget()
        self.rows.setAccessibleName(tr('Le tue correzioni'))
        for row in reversed(assistant.lessons):
            item = QListWidgetItem(lesson_words(row) + ('\n      ' + ', '.join(row['fields']) if row.get('fields') else ''))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            item.setData(Qt.ItemDataRole.UserRole, lessons.key_of(row))
            self.rows.addItem(item)
        self.rows.itemChanged.connect(lambda *_: self._ready())
        box.addWidget(self.rows, 1)
        box.addWidget(words(tr('Partono solo le righe con la spunta: nomi dei layer e dei campi, tipo di geometria e frasi scritte da te. '
                               'Nessuna coordinata, nessun valore, nessun percorso. Togli la spunta ai nomi riservati.')))
        row = QHBoxLayout()
        self.mail_btn = AssistantDialog._button(tr('Prepara la mail'), self._mail)
        self.mail_btn.setObjectName('PrimaryButton')
        self.save_btn = AssistantDialog._button(tr('Salva il file…'), self._save)
        for button in (self.mail_btn, self.save_btn):
            row.addWidget(button, 1)
        row.addWidget(AssistantDialog._button(tr('Chiudi'), self.reject))
        box.addLayout(row)
        self.note = words('')
        self.note.setObjectName('Muted')
        self.note.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.note.hide()
        box.addWidget(self.note)

    def data(self):
        items = [self.rows.item(i) for i in range(self.rows.count())]
        return self.assistant.contribution({i.data(Qt.ItemDataRole.UserRole) for i in items if i.checkState() == Qt.CheckState.Checked})

    def _ready(self):
        data = self.data()
        for button in (self.mail_btn, self.save_btn):
            button.setEnabled(bool(data['examples'] or data['requests']))

    def _done(self, text):
        set_invited(self.assistant)
        self.note.setText(text)
        self.note.show()

    def _mail(self):
        from .feedback_ui import MAX_URL, about, mail_url
        address, body = about()[0], json.dumps(self.data(), ensure_ascii=False, separators=(',', ':'))
        url = mail_url(address, tr('EnviroStyle · esempi per l’assistente'), body)
        QApplication.clipboard().setText(body)
        if len(url) > MAX_URL:                  # too long to be handed over: it goes through the clipboard
            url = mail_url(address, tr('EnviroStyle · esempi per l’assistente'), tr('Incolla qui il messaggio (Ctrl+V): è già copiato.'))
        QDesktopServices.openUrl(QUrl(url, QUrl.ParsingMode.StrictMode))
        self._done(tr('Controlla il messaggio e premi Invia. Se non si è aperto nulla, il testo è già copiato: incollalo in una mail a {mail}. Grazie!')
                   .format(mail=address))

    def _save(self):
        path, _f = QFileDialog.getSaveFileName(self, tr('Esempi'), 'envirostyle-esempi.json', 'JSON (*.json)')
        if path:
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump(self.data(), fh, ensure_ascii=False, indent=1)
            self._done(tr('File salvato') + ': ' + path)
