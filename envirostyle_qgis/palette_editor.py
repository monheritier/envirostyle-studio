"""Palette editor: edit role colours with live contrast and CVD feedback.

Colours are picked with QGIS' own QgsColorButton (eyedropper, recent colours,
colour schemes). Saved palettes live in the user's home folder and appear in
"Le mie palette", with an automatic high-contrast variant.
"""
from __future__ import annotations

import re

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGridLayout, QGroupBox,
                                 QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QFrame)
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
                              (f"{source['name']} (mia)" if source.get('name') else
                               tr('Palette Fibonacci') if (source.get('rule') or {}).get('type') == 'fibonacci'
                               else tr('Nuova palette')))
        self.pid = QLineEdit(source.get('id', '') if editing_own else _id_from(self.name.text()))
        self.pid.setEnabled(not editing_own)
        self.name.textEdited.connect(lambda t: (not editing_own) and self.pid.setText(_id_from(t)))
        form.addRow(tr('Nome'), self.name)
        form.addRow(tr('ID'), self.pid)
        layout.addLayout(form)
        layout.addWidget(self._build_harmony(source))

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
        if getattr(self, '_pending_rule_roles', False):
            self._apply_harmony()

    def _build_harmony(self, source):
        """Palette Harmony Builder: Main -> Accent (golden angle), Light, Dark -> map roles."""
        box = QGroupBox(tr('Costruisci da un colore'))
        v = QVBoxLayout(box)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr('Colore principale')))
        self.harmony_main = QgsColorButton(self, tr('Colore principale'))
        self.harmony_main.setAllowOpacity(False)
        self.harmony_main.setMinimumSize(110, 28)
        start = (source.get('harmony') or {}).get('main') or (source.get('map_roles') or {}).get('accent') or '#24B3A7'
        self.harmony_main.setColor(QColor(start))
        row.addWidget(self.harmony_main)
        self.harmony_flip = QCheckBox(tr('Accento dall’altro lato'))
        self.harmony_flip.setToolTip(tr('L’accento ruota la tinta di 137,5° (angolo aureo): in un verso o nell’altro.'))
        # Respect a seeded harmony created with the opposite golden-angle
        # direction, such as the Urban/Vibrant 1.0.8 inspiration variants.
        original_harmony = source.get('harmony') or {}
        if original_harmony.get('main') and original_harmony.get('accent'):
            from .envirostyle.harmony_builder import harmony
            other_side = harmony(original_harmony['main'], accent_side=1)
            if other_side['accent'].upper() == original_harmony['accent'].upper():
                self.harmony_flip.setChecked(True)
        row.addWidget(self.harmony_flip)
        row.addStretch(1)
        self.harmony_apply = QPushButton(tr('Usa per i ruoli della mappa'))
        self.harmony_apply.setToolTip(tr('Sfondo, acqua, verde, edificato, accento e strade nascono dai quattro '
                                         'colori: acqua e verde restano riconoscibili, intonati al principale.'))
        row.addWidget(self.harmony_apply)
        v.addLayout(row)
        # the rule that builds the palette: golden harmony (4 colours) or Fibonacci categories (5/8/13)
        rule_row = QHBoxLayout()
        rule_row.addWidget(QLabel(tr('Regola')))
        self.harmony_rule = QComboBox()
        for key, label in (('golden', 'Armonia aurea · 4 colori'),
                           ('fibonacci', 'Fibonacci · colori per categorie'),
                           ('matcha', 'Fibonacci Matcha · categorie tenui')):
            self.harmony_rule.addItem(tr(label), key)
        self.harmony_rule.setToolTip(tr('Fibonacci: ogni colore ruota di 137,5° (angolo aureo) e ogni coppia è '
                                        'controllata anche per la visione dei colori. I colori vengono salvati con '
                                        'la palette e usati per le categorie di tutta la mappa.'))
        rule_row.addWidget(self.harmony_rule)
        self.harmony_count = QComboBox()
        for n in (5, 8, 13):
            self.harmony_count.addItem(str(n), n)
        self.harmony_count.setCurrentIndex(1)
        rule_row.addWidget(self.harmony_count)
        rule_row.addStretch(1)
        v.addLayout(rule_row)
        old_rule = source.get('rule') or {}
        if old_rule.get('type') == 'fibonacci':
            self.harmony_rule.setCurrentIndex(self.harmony_rule.findData(
                'matcha' if old_rule.get('variant') == 'matcha' else 'fibonacci'))
            found = self.harmony_count.findData(old_rule.get('count'))
            if found >= 0:
                self.harmony_count.setCurrentIndex(found)
        self.fib_chips = []
        fib_row = QHBoxLayout()
        fib_row.setSpacing(3)
        for _ in range(13):
            chip = _Chip(self)
            chip.setFixedSize(30, 24)
            fib_row.addWidget(chip)
            self.fib_chips.append(chip)
        fib_row.addStretch(1)
        v.addLayout(fib_row)
        chips = QHBoxLayout()
        self.harmony_chips = {}
        for key, label in (('main', 'Principale'), ('accent', 'Accento'), ('light', 'Chiaro'), ('dark', 'Scuro')):
            cell = QVBoxLayout()
            chip = _Chip(self)
            chip.setFixedSize(64, 30)
            text = QLabel()
            text.setObjectName('Muted')
            cell.addWidget(chip)
            cell.addWidget(text)
            chips.addLayout(cell)
            self.harmony_chips[key] = (chip, text, tr(label))
        chips.addStretch(1)
        v.addLayout(chips)
        self.harmony_note = QLabel()
        self.harmony_note.setWordWrap(True)
        self.harmony_note.setObjectName('Muted')
        v.addWidget(self.harmony_note)
        self.harmony_main.colorChanged.connect(self._refresh_harmony)
        self.harmony_flip.toggled.connect(self._refresh_harmony)
        self.harmony_rule.currentIndexChanged.connect(self._refresh_harmony)
        self.harmony_count.currentIndexChanged.connect(self._refresh_harmony)
        self.harmony_apply.clicked.connect(self._apply_harmony)
        self._harmony = None
        self._fibonacci = None
        self._harmony_used = bool(source.get('harmony'))
        self._refresh_harmony()
        if (source.get('rule') or {}).get('type') == 'fibonacci' and not source.get('id'):
            self._pending_rule_roles = True   # a new Fibonacci palette starts with its map roles filled in
        return box

    def _refresh_harmony(self, *_):
        from .envirostyle.harmony_builder import checks, harmony, hsb
        self._harmony = harmony(self.harmony_main.color().name(), accent_side=1 if self.harmony_flip.isChecked() else -1)
        for key, (chip, text, label) in self.harmony_chips.items():
            colour = self._harmony[key]
            chip.set_color(colour)
            h, s_, b = hsb(colour)
            text.setText(f'{label}<br>{colour}<br>H {h:.0f}° S {s_}% B {b}%')
        ratios = {code: ratio for code, _ok, ratio in checks(self._harmony)}
        rule = self.harmony_rule.currentData()
        self.harmony_count.setVisible(rule != 'golden')
        self._fibonacci = None
        if rule != 'golden':
            from .envirostyle.fibonacci import fibonacci_palette
            self._fibonacci = fibonacci_palette(self.harmony_main.color().name(), self.harmony_count.currentData(),
                                                'matcha' if rule == 'matcha' else 'standard')
        colours = self._fibonacci['colors'] if self._fibonacci else []
        for i, chip in enumerate(self.fib_chips):
            chip.setVisible(i < len(colours))
            if i < len(colours):
                chip.set_color(colours[i])
                chip.setToolTip(colours[i])
        if self._fibonacci:
            f = self._fibonacci
            self.harmony_note.setText(tr('{n} colori per categorie con l’angolo aureo. Distanza minima {a} '
                                         '(visione dei colori simulata {b}). Premi «Usa per i ruoli della mappa»: '
                                         'i ruoli nascono dal colore principale. Salvando, le categorie di tutta la '
                                         'mappa useranno questi colori.').format(n=len(f['colors']), a=f['min_distance'],
                                                           b=f['min_cvd_distance'])
                                      + ''.join(' ' + tr(w) for w in f['warnings']))
            return
        self.harmony_note.setText(tr('Scuro su chiaro {a}:1 (testo leggibile), accento su chiaro {b}:1. '
                                     'Calcolato in Oklch: chiaro e scuro hanno la stessa luminosità percepita '
                                     'con qualsiasi tinta.').format(a=ratios['dark_on_light'],
                                                                    b=ratios['accent_on_light']))

    def _apply_harmony(self):
        from .envirostyle.harmony_builder import map_roles
        for role, colour in map_roles(self._harmony).items():
            if role in self.buttons:
                self.buttons[role].blockSignals(True)
                self.buttons[role].setColor(QColor(colour))
                self.buttons[role].blockSignals(False)
        self._harmony_used = True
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
        if self._harmony_used and self._harmony:
            # Main, Accent, Light and Dark stay with the palette, for legends and layouts
            entry['harmony'] = dict(self._harmony)
        entry.pop('categories', None)
        entry.pop('rule', None)
        if self._fibonacci:
            # the rule's categorical colours: Symbol Studio and the Makeover colour categories with them
            entry['categories'] = list(self._fibonacci['colors'])
            rule = self.harmony_rule.currentData()
            entry['rule'] = {'type': 'fibonacci', 'count': len(entry['categories']),
                             'variant': 'matcha' if rule == 'matcha' else 'standard'}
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
