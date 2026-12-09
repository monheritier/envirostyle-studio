"""First-run guide: a few speech bubbles pointing at the main controls."""
from qgis.PyQt.QtCore import QPoint, QSettings, QTimer
from qgis.PyQt.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .i18n import tr
from .ui_theme import qt_tokens

TOUR_KEY = 'tour_done_v1'


def tour_steps(studio):
    return [
        (lambda: studio.home_page if studio.main_stack.currentIndex() == 0 else studio.section_bar,
         tr('Tutto in una pagina'),
         tr('Da qui scegli cosa fare: colori, simboli, riparazione dei dati, legende, verifiche e condivisione.')),
        (lambda: studio.section_bar, tr('Una sezione, un clic'),
         tr('Questa barra porta in ogni sezione. Il numero accanto a «Qualità dati» indica i problemi del layer selezionato.')),
        (lambda: studio.suggestion_bar if studio.suggestion_bar.isVisible() else studio.section_bar,
         tr('Suggerimenti sul layer'),
         tr('Quando selezioni un layer, qui compare cosa EnviroStyle può fare per lui. Basta un clic.')),
        (lambda: studio.scope_buttons.get('map', studio.section_bar), tr('Questo layer o tutta la mappa'),
         tr('Scegli se lavorare su un layer o su tutto il progetto. Ogni modifica si vede prima e si può annullare.')),
    ]


class TourBubble(QFrame):
    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.steps = tour_steps(studio)
        self.index = 0
        self.setObjectName('TourBubble')
        t = qt_tokens(studio)
        self.setStyleSheet(
            'QFrame#TourBubble {{ background: {base}; border: 2px solid {accent}; border-radius: 10px; }}'
            ' QLabel {{ color: {text}; }}'.format(**t))
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 11, 14, 11)
        self.title = QLabel('')
        self.title.setStyleSheet('font-weight: 700; font-size: 14px;')
        self.text = QLabel('')
        self.text.setWordWrap(True)
        v.addWidget(self.title)
        v.addWidget(self.text)
        row = QHBoxLayout()
        self.counter = QLabel('')
        row.addWidget(self.counter)
        row.addStretch(1)
        self.skip = QPushButton(tr('Salta'))
        self.next = QPushButton(tr('Avanti'))
        self.next.setObjectName('PrimaryButton')
        self.skip.clicked.connect(self.finish)
        self.next.clicked.connect(self.advance)
        row.addWidget(self.skip)
        row.addWidget(self.next)
        v.addLayout(row)
        self.setFixedWidth(330)

    def show_step(self):
        target_fn, title, text = self.steps[self.index]
        self.title.setText(title)
        self.text.setText(text)
        self.counter.setText('{} / {}'.format(self.index + 1, len(self.steps)))
        self.next.setText(tr('Fine') if self.index == len(self.steps) - 1 else tr('Avanti'))
        self.adjustSize()
        target = target_fn()
        anchor = target.mapTo(self.studio, QPoint(0, target.height())) if target is not None else QPoint(40, 80)
        x = min(max(8, anchor.x() + 12), self.studio.width() - self.width() - 8)
        y = anchor.y() + 6
        if y + self.height() > self.studio.height() - 8:
            y = max(8, anchor.y() - target.height() - self.height() - 6)
        self.move(x, y)
        self.show()
        self.raise_()

    def advance(self):
        self.index += 1
        if self.index >= len(self.steps):
            self.finish()
        else:
            self.show_step()

    def finish(self):
        QSettings('EnviroStyle', 'Studio').setValue(TOUR_KEY, 'true')
        self.hide()
        self.deleteLater()
        if getattr(self.studio, '_tour', None) is self:
            self.studio._tour = None


class TourMixin:
    def _start_tour(self, force=False):
        settings = QSettings('EnviroStyle', 'Studio')
        if not force and str(settings.value(TOUR_KEY, 'false')).lower() in ('true', '1'):
            return None
        if getattr(self, '_tour', None) is not None:
            self._tour.finish()
        self._tour = TourBubble(self)
        self._tour.show_step()
        return self._tour

    def _maybe_start_tour(self):
        timer = QTimer(self)   # child timer: dies with the window
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: self.isVisible() and self._start_tour())
        timer.start(450)
