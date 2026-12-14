"""Colours → Mathematical palettes: the Fibonacci Palette dialog.

Shows the colours, copies their HEX or adds them to QGIS as a colour ramp for
the categorized renderer. No layer is changed.
"""
from __future__ import annotations

from qgis.PyQt.QtWidgets import (QApplication, QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit,
                                 QPushButton, QVBoxLayout)

from .envirostyle.fibonacci import COUNTS, fibonacci_palette
from .i18n import tr


class FibonacciDialog(QDialog):
    def __init__(self, parent=None, seed='#24B3A7'):
        super().__init__(parent)
        self.setWindowTitle(tr('Palette di Fibonacci'))
        self.result = None
        v = QVBoxLayout(self)
        intro = QLabel(tr('Tinte distribuite con l’angolo aureo (137,508°), verificate per la visione dei colori. '
                          'Solo per categorie: per valori ordinati usa una scala sequenziale.'))
        intro.setWordWrap(True)
        v.addWidget(intro)
        row = QHBoxLayout()
        self.seed = QLineEdit(seed)
        self.seed.setMaximumWidth(100)
        self.seed.setAccessibleName(tr('Colore di partenza'))
        self.count = QComboBox()
        for n in COUNTS:
            self.count.addItem(tr('{n} colori').format(n=n), n)
        self.count.setCurrentIndex(1)
        self.variant = QComboBox()
        self.variant.addItem(tr('Standard'), 'standard')
        self.variant.addItem(tr('Matcha · tenue'), 'matcha')
        for w in (QLabel(tr('Colore di partenza')), self.seed, self.count, self.variant):
            row.addWidget(w)
        row.addStretch(1)
        v.addLayout(row)
        self.chips_row = QHBoxLayout()
        self.chips = []
        for _ in range(max(COUNTS)):
            chip = QLabel()
            chip.setFixedHeight(30)
            self.chips_row.addWidget(chip, 1)
            self.chips.append(chip)
        v.addLayout(self.chips_row)
        self.info = QLabel()
        self.info.setWordWrap(True)
        v.addWidget(self.info)
        buttons = QHBoxLayout()
        self.copy_btn = QPushButton(tr('Copia HEX'))
        self.ramp_btn = QPushButton(tr('Aggiungi a QGIS come color ramp'))
        self.ramp_btn.setObjectName('PrimaryButton')
        close = QPushButton(tr('Chiudi'))
        buttons.addStretch(1)
        for b in (self.copy_btn, self.ramp_btn, close):
            buttons.addWidget(b)
        v.addLayout(buttons)
        self.seed.textChanged.connect(self.refresh)
        self.count.currentIndexChanged.connect(self.refresh)
        self.variant.currentIndexChanged.connect(self.refresh)
        self.copy_btn.clicked.connect(self.copy_hex)
        self.ramp_btn.clicked.connect(self.add_ramp)
        close.clicked.connect(self.close)
        self.resize(620, 220)
        self.refresh()

    def refresh(self, *_):
        try:
            self.result = fibonacci_palette(self.seed.text().strip(), self.count.currentData(),
                                            self.variant.currentData())
        except ValueError as exc:
            self.result = None
            self.info.setText(str(exc))
        colors = self.result['colors'] if self.result else []
        for chip, color in zip(self.chips, colors + [None] * len(self.chips)):
            chip.setVisible(color is not None)
            if color:
                chip.setStyleSheet(f'background-color:{color};border-radius:4px;')
                chip.setToolTip(color)
        self.copy_btn.setEnabled(bool(colors))
        self.ramp_btn.setEnabled(bool(colors))
        if self.result:
            text = tr('Distanza minima {d} (visione dei colori {c}); {a} colori ritoccati in luminosità.').format(
                d=self.result['min_distance'], c=self.result['min_cvd_distance'], a=self.result['adjusted'])
            self.info.setText('\n'.join([text] + [tr(w) for w in self.result['warnings']]))

    def copy_hex(self, *_):
        if self.result:
            QApplication.clipboard().setText(' '.join(self.result['colors']))
            self.info.setText(tr('HEX copiati negli appunti.'))

    def ramp_name(self):
        return 'EnviroStyle · Fibonacci {variant} {n} · {seed}'.format(
            variant=self.variant.currentData(), n=len(self.result['colors']), seed=self.result['colors'][0])

    def add_ramp(self, *_):
        from qgis.PyQt.QtGui import QColor
        from qgis.core import QgsPresetSchemeColorRamp, QgsStyle
        if not self.result:
            return None
        ramp = QgsPresetSchemeColorRamp([QColor(c) for c in self.result['colors']])
        name = self.ramp_name()
        QgsStyle.defaultStyle().addColorRamp(name, ramp, True)
        self.info.setText(tr('Color ramp «{name}» aggiunta: sceglila nel renderer Categorizzato.').format(name=name))
        return name
