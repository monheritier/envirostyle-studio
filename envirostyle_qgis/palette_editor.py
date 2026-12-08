"""Palette editor: edit role colours with live contrast and CVD feedback.

Colours are picked with QGIS' own QgsColorButton (eyedropper, recent colours,
colour schemes). Saved palettes live in the user's home folder and appear in
"Le mie palette", with an automatic high-contrast variant.
"""
from __future__ import annotations

import re

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QGridLayout,
                                 QLabel, QLineEdit, QMessageBox, QVBoxLayout, QFrame)
from qgis.gui import QgsColorButton

from .envirostyle.accessibility import _simulated_rgb
from .envirostyle.adjacency import audit_pairs
from .envirostyle.high_contrast import high_contrast_roles
from .envirostyle.matching import contrast_ratio
from .envirostyle.tokens import ROLE_LABELS
from .i18n import tr

ROLES = ('background', 'water', 'green', 'built', 'accent', 'roads')
VISIONS = (('normal', 'Visione tipica'), ('protan', 'Protanopia'),
           ('deutan', 'Deuteranopia'), ('tritan', 'Tritanopia'))
# Pairs that commonly touch on a basemap (used before real adjacency is known)
TYPICAL_PAIRS = {('water', 'green'): 3, ('water', 'built'): 2, ('green', 'built'): 3,
                 ('built', 'accent'): 2, ('green', 'accent'): 1, ('water', 'accent'): 1}


def _id_from(name):
    base = re.sub(r'[^a-z0-9]+', '_', name.lower()).strip('_') or 'palette'
    if not base[0].isalpha():
        base = 'p_' + base
    return base[:60]


class _Chip(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(34, 22)
        self.setFrameShape(QFrame.Shape.Box)

    def set_color(self, hx):
        self.setStyleSheet(f'background:{hx}; border:1px solid #555;')
        self.setToolTip(hx)


class PaletteEditor(QDialog):
    """Create or edit a palette. ``palette`` is a vocabulary entry or None."""

    def __init__(self, palette=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr('Editor palette'))
        self.setMinimumWidth(680)
        self.saved = None
        source = palette or {}
        self._base = dict(source)
        editing_own = bool(source.get('user_authored'))
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(source.get('name', '') if editing_own else
                              (f"{source['name']} (mia)" if source else tr('Nuova palette')))
        self.pid = QLineEdit(source.get('id', '') if editing_own else _id_from(self.name.text()))
        self.pid.setEnabled(not editing_own)
        self.name.textEdited.connect(lambda t: (not editing_own) and self.pid.setText(_id_from(t)))
        form.addRow(tr('Nome'), self.name)
        form.addRow(tr('ID'), self.pid)
        layout.addLayout(form)

        roles = source.get('map_roles') or {'background': '#F8F5F0', 'water': '#9CC9D6',
                                            'green': '#CFDDBF', 'built': '#E6DED4',
                                            'accent': '#C9895F', 'roads': '#BDB3A5'}
        grid = QGridLayout()
        grid.setVerticalSpacing(8)
        grid.setHorizontalSpacing(14)
        headers = [tr('Ruolo'), tr('Colore'), tr('Contrasto sullo sfondo'), tr('Contorno 3:1 suggerito')]
        for c, h in enumerate(headers):
            lbl = QLabel(f'<b>{h}</b>')
            lbl.setWordWrap(True)
            grid.addWidget(lbl, 0, c)
        self.buttons, self.ratio_labels, self.outline_chips = {}, {}, {}
        for r, role in enumerate(ROLES, start=1):
            grid.addWidget(QLabel(tr(ROLE_LABELS[role])), r, 0)
            btn = QgsColorButton(self, tr(ROLE_LABELS[role]))
            btn.setAllowOpacity(False)
            btn.setColor(QColor(roles.get(role, '#CCCCCC')))
            btn.setMinimumSize(120, 28)
            btn.setAccessibleName(tr(ROLE_LABELS[role]))
            btn.colorChanged.connect(self._refresh)
            self.buttons[role] = btn
            grid.addWidget(btn, r, 1)
            if role != 'background':
                self.ratio_labels[role] = QLabel()
                grid.addWidget(self.ratio_labels[role], r, 2)
                chip = _Chip(self)
                self.outline_chips[role] = chip
                grid.addWidget(chip, r, 3)
        layout.addLayout(grid)

        layout.addWidget(QLabel('<b>' + tr('Simulazione della visione dei colori (approssimata)') + '</b>'))
        self.cvd_rows = {}
        cvd = QGridLayout()
        cvd.setVerticalSpacing(6)
        for r, (vision, label) in enumerate(VISIONS):
            cvd.addWidget(QLabel(tr(label)), r, 0)
            chips = []
            for c, role in enumerate(ROLES):
                chip = _Chip(self)
                cvd.addWidget(chip, r, c + 1)
                chips.append(chip)
            self.cvd_rows[vision] = chips
        layout.addLayout(cvd)
        self.pairs_note = QLabel()
        self.pairs_note.setWordWrap(True)
        self.pairs_note.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.pairs_note)
        disclaimer = QLabel(tr('Controllo preliminare sui colori: non certifica la mappa finale. '
                               'Le coppie confrontate sono quelle che di solito si toccano; '
                               'per le adiacenze reali usa "Controllo" nello Studio.'))
        disclaimer.setWordWrap(True)
        disclaimer.setObjectName('Muted')
        layout.addWidget(disclaimer)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        box.button(QDialogButtonBox.StandardButton.Save).setText(tr('Salva'))
        box.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('Annulla'))
        box.accepted.connect(self._save)
        box.rejected.connect(self.reject)
        layout.addWidget(box)
        self._refresh()

    def roles(self):
        return {role: btn.color().name().upper() for role, btn in self.buttons.items()}

    def _refresh(self, *_):
        roles = self.roles()
        bg = roles['background']
        _, outlines = high_contrast_roles(roles)
        for role, label in self.ratio_labels.items():
            ratio = contrast_ratio(roles[role], bg)
            ok = ratio >= 3.0
            need = tr('serve tono più scuro') if role == 'roads' else tr('serve contorno')
            label.setText(f"{ratio:.2f}:1 {'✓' if ok else '· ' + need}")
            label.setAccessibleName(f'{role} {ratio:.2f}')
            chip = self.outline_chips[role]
            if role in outlines:
                chip.set_color(outlines[role]); chip.show()
            elif role == 'roads' and not ok:
                from .envirostyle.high_contrast import darken_to_contrast
                chip.set_color(darken_to_contrast(roles[role], bg)); chip.show()
            else:
                chip.hide()
        for vision, chips in self.cvd_rows.items():
            for chip, role in zip(chips, ROLES):
                hx = roles[role] if vision == 'normal' else _simulated_rgb(roles[role], vision)
                chip.set_color(hx)
        rows = audit_pairs(roles, TYPICAL_PAIRS)
        bad = [r for r in rows if r['status'] != 'ok']
        if not bad:
            self.pairs_note.setText('✓ ' + tr('Le coppie che di solito confinano restano distinguibili '
                                              'anche nelle simulazioni.'))
        else:
            items = ', '.join(f"{tr(ROLE_LABELS[r['a']])}/{tr(ROLE_LABELS[r['b']])} "
                              f"({r['worst_vision']}, {r['worst_distance']:.3f})" for r in bad[:4])
            self.pairs_note.setText('⚠ ' + tr('Poco distinguibili:') + ' ' + items)

    def entry(self):
        entry = {k: v for k, v in self._base.items()
                 if k not in ('outlines', 'variant', 'variant_of', 'accessibility_note')}
        roles = self.roles()
        order = ('water', 'green', 'built', 'accent', 'roads')
        entry.update({
            'id': self.pid.text().strip(), 'name': self.name.text().strip(),
            'short': self.name.text().strip()[:24], 'map_roles': roles,
            'swatches': [{'hex': roles[r], 'order': i + 1} for i, r in enumerate(order)],
            'water_scheme': self._base.get('water_scheme', 'adriatic'),
            'use': self._base.get('use', tr('Palette personale.')),
            'avoid': self._base.get('avoid', ''),
            'keywords': self._base.get('keywords', []),
            'provenance': 'user_authored', 'classification': 'basemap_design_only',
            'sectors': self._base.get('sectors') or ['custom'],
            'group': 'mie_palette'})
        if self._base.get('id') and self._base.get('id') != entry['id']:
            entry['derived_from'] = self._base['id']
        return entry

    def _save(self):
        from .envirostyle.vocabulary import save_user_palette
        try:
            self.saved = save_user_palette(self.entry())
        except ValueError as exc:
            QMessageBox.warning(self, tr('Palette non salvata'), str(exc))
            return
        self.accept()
