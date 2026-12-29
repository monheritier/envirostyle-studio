"""«La tua opinione»: a vote and a comment, sent from the user's own e-mail program.

Nothing leaves by itself: the message opens already written, with the technical line in sight, and the user sends it.
The address is the one published in metadata.txt.
"""
import platform
from configparser import ConfigParser
from pathlib import Path
from urllib.parse import quote

from qgis.PyQt.QtCore import QEvent, QSettings, Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QPlainTextEdit,
                                 QPushButton, QToolButton, QVBoxLayout, QWidget)

from .i18n import tr
from .map_stage import FlowLayout
from .ui_theme import qss, qt_tokens

VOTE_URL = 'https://plugins.qgis.org/plugins/envirostyle_qgis/'
KINDS = ('Non funziona', 'Non mi piace', 'Un’idea', 'Mi piace')
# asked only here, never needed: who the plugin is for
WHO = ('Ente pubblico', 'Studio o azienda', 'Università o scuola', 'Associazione', 'Privato')
USES = ('Urbanistica', 'Ambiente e territorio', 'Mobilità', 'Turismo e cultura', 'Ricerca e didattica', 'Altro')
ANSWERED = 'feedback/answered'          # the version already voted, or whose question was closed
MAX_URL = 1900          # Windows cuts longer mailto addresses


def about():
    """(address, version) of the plugin, from its metadata."""
    meta = ConfigParser(interpolation=None)
    meta.read(Path(__file__).with_name('metadata.txt'), encoding='utf-8')
    return meta['general']['email'].strip(), meta['general']['version'].strip()


def system_line():
    from qgis.core import Qgis
    return f'EnviroStyle {about()[1]} · QGIS {Qgis.QGIS_VERSION.split("-")[0]} · {platform.system()} {platform.release()}'


def compose(stars, kind, text, system='', about_you=()):
    """(subject, body) of the message."""
    subject = ' · '.join(filter(None, ['EnviroStyle', '★' * stars + '☆' * (5 - stars) if stars else '', kind]))
    return subject, '\n\n'.join(filter(None, [text.strip(), '\n'.join(about_you), f'-- \n{system}' if system else '']))


def mail_url(address, subject, body):
    lines = '\r\n'.join(body.splitlines())         # the line ends the mailto standard asks for
    return f'mailto:{address}?subject={quote(subject)}&body={quote(lines)}'


class Stars(QWidget):
    """Five stars that fill up under the mouse; ``chosen`` receives 1..5."""

    def __init__(self, chosen, size=26, parent=None):
        super().__init__(parent)
        self.value, self._size, self.buttons = 0, size, []
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        for n in range(1, 6):
            star = QToolButton()
            star.setAutoRaise(True)
            star.setCursor(Qt.CursorShape.PointingHandCursor)
            star.setAccessibleName(tr('{n} stelle su 5').format(n=n))
            star.setToolTip(star.accessibleName())
            star.clicked.connect(lambda _on=False, k=n: chosen(k))
            star.installEventFilter(self)
            row.addWidget(star)
            self.buttons.append(star)
        row.addStretch(1)
        self.show_value(0)

    def show_value(self, value):
        self.value = value
        self._paint(value)

    def _paint(self, value):
        for n, star in enumerate(self.buttons, 1):
            star.setText('★' if n <= value else '☆')
            star.setStyleSheet('QToolButton { border: none; background: transparent; padding: 0 2px; font-size: %dpx; color: #E0A100; }' % self._size)

    def eventFilter(self, star, event):
        if event.type() == QEvent.Type.Enter:
            self._paint(self.buttons.index(star) + 1)
        elif event.type() == QEvent.Type.Leave:
            self._paint(self.value)
        return False


def feedback_button(window):
    """The coloured button at the bottom of every page, beside the coffee."""
    button = QPushButton('★  ' + tr('La tua opinione'))
    button.setObjectName('FeedbackButton')
    button.setAccessibleName(tr('La tua opinione'))
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    t = qt_tokens(window)
    button.setStyleSheet('QPushButton#FeedbackButton {{ background: {selected}; color: {text}; border: 1px solid {accent}; border-radius: 13px; '
                         'padding: 3px 12px; font-weight: 600; }} QPushButton#FeedbackButton:hover {{ background: {hover}; }}'.format(**t))
    button.setToolTip(tr('Vota il plugin, segnala un problema o proponi un’idea'))
    button.clicked.connect(lambda _on=False: FeedbackDialog(window).exec())
    return button


def feedback_card(window):
    """The Home card: a vote is one click away, the coffee is under it."""
    from .navigation import coffee_link
    card = QFrame()
    card.setObjectName('InspirationCard')
    box = QVBoxLayout(card)
    box.setContentsMargins(13, 10, 13, 8)
    box.setSpacing(3)
    name, line = QLabel(tr('Ti piace EnviroStyle?')), QLabel(tr('Votalo o dimmi cosa migliorare: leggo tutti i messaggi.'))
    name.setObjectName('InspirationName')
    line.setObjectName('Muted')
    line.setWordWrap(True)
    box.addWidget(name)
    box.addWidget(line)
    row = QHBoxLayout()
    card.stars = Stars(lambda n: FeedbackDialog(window, n).exec(), 28)
    row.addWidget(card.stars)
    row.addStretch(1)
    row.addWidget(coffee_link(), 0, Qt.AlignmentFlag.AlignVCenter)
    box.addLayout(row)
    return card


def answered():
    return str(QSettings('EnviroStyle', 'Studio').value(ANSWERED, '')) == about()[1]


def set_answered():
    QSettings('EnviroStyle', 'Studio').setValue(ANSWERED, about()[1])


class ThanksRow(QWidget):
    """One line beside «Salva…» after a file is saved. It asks once per version: a vote or × ends it."""

    def __init__(self, window):
        super().__init__(window)
        from .navigation import coffee_link
        self._window, self._section = window, None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.words = QLabel(tr('Ti è stato utile?'))
        self.stars = Stars(self._vote, 20)
        self.coffee = coffee_link()
        self.close_btn = QToolButton()
        self.close_btn.setText('×')
        self.close_btn.setAutoRaise(True)
        self.close_btn.setFixedSize(26, 26)
        self.close_btn.setStyleSheet('QToolButton { border: none; background: transparent; font-size: 18px; }')
        self.close_btn.setToolTip(tr('Non chiedermelo più'))
        self.close_btn.setAccessibleName(tr('Non chiedermelo più'))
        self.close_btn.clicked.connect(lambda _on=False: (set_answered(), self.leave()))
        for widget in (self.words, self.stars, self.coffee, self.close_btn):
            row.addWidget(widget)
        self.hide()

    def ask(self):
        if not answered():
            self._section = self._window.current_section()
            self.show()
            self.fit()

    def fit(self):
        """The row takes the place of the same links in the footer; on a narrow window only the stars fit."""
        shown, narrow = not self.isHidden(), self._window.width() < 970
        self.words.setVisible(not narrow)
        self.coffee.setVisible(not narrow)
        self._window.footer_feedback.setVisible(not shown)
        self._window.footer_coffee.setVisible(not shown or narrow)

    def leave(self, section=None):
        """Gone when closed, or when the user moves to another section."""
        if section is None or section != self._section:
            self.hide()
            self.fit()

    def _vote(self, stars):
        FeedbackDialog(self._window, stars).exec()
        if answered():
            self.leave()


class FeedbackDialog(QDialog):
    def __init__(self, parent=None, stars=0):
        super().__init__(parent)
        self.address, self.stars = about()[0], 0
        self.setWindowTitle(tr('La tua opinione'))
        self.setObjectName('EnviroStyleMakeover_v120')      # the shared window style
        self.setStyleSheet(qss(qt_tokens(parent or self)))
        self.resize(480, 520)
        box = QVBoxLayout(self)
        box.setSpacing(10)
        box.addWidget(self._words(tr('Cosa ti piace, cosa no, cosa non funziona: leggo tutti i messaggi e migliorano le prossime versioni.')))
        self.star_row = Stars(self._vote)
        box.addWidget(self.star_row)
        kinds = QWidget()
        flow = FlowLayout(kinds)
        self.kinds = QButtonGroup(self)
        for kind in KINDS:
            chip = QPushButton(tr(kind))
            chip.setObjectName('GoalChip')
            chip.setCheckable(True)
            self.kinds.addButton(chip)
            flow.addWidget(chip)
        box.addWidget(kinds)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(tr('Scrivi qui. Se qualcosa non funziona, racconta cosa stavi facendo.'))
        self.text.setAccessibleName(tr('Il tuo messaggio'))
        self.text.setTabChangesFocus(True)
        self.text.textChanged.connect(self._ready)
        box.addWidget(self.text, 1)
        row = QHBoxLayout()
        self.who, self.use = self._question(tr('Chi sei?'), WHO), self._question(tr('Per cosa lo usi?'), USES)
        row.addWidget(self.who, 1)
        row.addWidget(self.use, 1)
        box.addLayout(row)
        self.system = QCheckBox(system_line())
        self.system.setToolTip(tr('Aiuta a trovare un problema. Mappe, layer e nomi dei file non vengono mai aggiunti.'))
        self.system.setChecked(True)
        box.addWidget(self.system)
        row = QHBoxLayout()
        self.send_btn = QPushButton(tr('Prepara la mail'))
        self.send_btn.setObjectName('PrimaryButton')
        self.send_btn.clicked.connect(lambda _on=False: self._send())
        self.copy_btn = QPushButton(tr('Copia il testo'))
        self.copy_btn.clicked.connect(lambda _on=False: self._copy())
        row.addWidget(self.send_btn, 1)
        row.addWidget(self.copy_btn)
        box.addLayout(row)
        self.note = self._words(tr('Si apre il tuo programma di posta con il messaggio già scritto per {mail}. Parte solo quando premi Invia.')
                                .format(mail=self.address))
        self.note.setObjectName('Muted')
        self.note.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.addWidget(self.note)
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        box.addWidget(line)
        vote = self._words('<a href="{url}" style="color:{ink}">{text}</a>'.format(url=VOTE_URL, ink=qt_tokens(parent or self)['link'], text=tr('Vota EnviroStyle anche sul sito dei plugin di QGIS')))
        vote.setOpenExternalLinks(True)
        box.addWidget(vote)
        from .navigation import coffee_link
        box.addWidget(self._words(tr('EnviroStyle è gratuito. Se ti fa risparmiare tempo, un caffè aiuta a farlo crescere.')))
        self.coffee = coffee_link()
        box.addWidget(self.coffee, 0, Qt.AlignmentFlag.AlignLeft)
        self._vote(stars)

    def _question(self, question, answers):
        """The question is its own first entry: left there, nothing is written in the message."""
        box = QComboBox()
        box.setAccessibleName(question)
        box.addItem(question + ' ' + tr('(facoltativo)'), '')
        for answer in answers:
            box.addItem(tr(answer), f'{question} {tr(answer)}')
        box.setToolTip(tr('Mi aiuta a capire per chi migliorare il plugin. Va solo nella tua mail.'))
        box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        box.setMinimumContentsLength(12)
        box.currentIndexChanged.connect(self._ready)
        return box

    @staticmethod
    def _words(text):
        label = QLabel(text)
        label.setWordWrap(True)
        return label

    def _vote(self, stars):
        self.stars = 0 if stars == self.stars else stars        # the same star again takes the vote back
        self.star_row.show_value(self.stars)
        self._ready()

    def _answers(self):
        return [box.currentData() for box in (self.who, self.use) if box.currentData()]

    def _ready(self, *_):
        something = bool(self.stars or self.text.toPlainText().strip() or self._answers())
        self.send_btn.setEnabled(something)
        self.copy_btn.setEnabled(something)

    def message(self):
        kind = self.kinds.checkedButton()
        return compose(self.stars, kind.text() if kind else '', self.text.toPlainText(), self.system.text() if self.system.isChecked() else '',
                       self._answers())

    def _copy(self):
        QApplication.clipboard().setText('\n\n'.join(self.message()))
        set_answered()
        self.note.setText(tr('Testo copiato: incollalo in una mail a {mail}.').format(mail=self.address))

    def _send(self):
        subject, body = self.message()
        url = mail_url(self.address, subject, body)
        if len(url) > MAX_URL:                  # too long to be handed over: it goes through the clipboard
            QApplication.clipboard().setText(body)
            url = mail_url(self.address, subject, tr('Incolla qui il messaggio (Ctrl+V): è già copiato.'))
        if QDesktopServices.openUrl(QUrl(url, QUrl.ParsingMode.StrictMode)):
            set_answered()
            self.note.setText(tr('Controlla il messaggio nel tuo programma di posta e premi Invia. Grazie! Se non si è aperto nulla, '
                                 'usa «Copia il testo» e scrivi a {mail}.').format(mail=self.address))
        else:
            self._copy()
