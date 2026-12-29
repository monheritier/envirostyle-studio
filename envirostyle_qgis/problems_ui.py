"""Problems that can be solved where they are read: one list with a remedy on every row.

A problem is a dict: mark, text, detail (one muted line), and at most one remedy:
  changes  [{'layer_id', 'symbol', 'color', 'was', 'path'}]  applied at once ("Correggi")
  apply    function(join) -> how many things changed, for a correction that is not only a colour
  action, run                                         a button with its own label
Without a remedy the detail says what to do by hand. ``chips`` are the colours before and after, shown on the row;
``free`` means another colour would do as well, so the person can pick it. Styles are changed, never data; every step
can be undone, and a named style is kept in the layer the first time it is corrected.
"""
from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree as ET     # nosec B405 - reads the style QGIS has just written

from qgis.PyQt.QtCore import QRectF, Qt
from qgis.PyQt.QtGui import QColor, QPainter, QPixmap
from qgis.PyQt.QtWidgets import QColorDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget
from qgis.core import QgsMapLayerStyle, QgsProject

from .envirostyle.style_rules import MARKS, _parse, corrected_copy, describe, recolor
from .i18n import tr

MAX_ROWS = 80
MAX_CHIPS = 12


class Fixer:
    """Applies corrections to the open map or to project files; undo() takes back the last step."""

    def __init__(self):
        self.steps = []         # each step: functions that put things back, run in reverse order
        self.copies = set()     # corrected projects written here: these, and only these, are updated in place
        self._kept = set()

    def add(self, restore, join=False):
        if join and self.steps:
            self.steps[-1].append(restore)
        else:
            self.steps.append([restore])

    @property
    def can_undo(self):
        return bool(self.steps)

    def undo(self):
        for restore in reversed(self.steps.pop() if self.steps else []):
            restore()

    def apply(self, changes, join=False):
        """How many symbols changed. The first change asked for a symbol wins."""
        by_place, seen = {}, set()
        for change in changes:
            key = (change.get('path', ''), change['layer_id'], change['symbol'])
            if key not in seen:
                seen.add(key)
                by_place.setdefault((key[0], None if key[0] else key[1]), []).append(change)
        done = 0
        for (path, layer_id), items in by_place.items():
            n = self._file(path, items, join or done > 0) if path else self._layer(layer_id, items, join or done > 0)
            done += n
        return done

    def _layer(self, layer_id, changes, join):
        layer = QgsProject.instance().mapLayer(layer_id)
        if layer is None:
            return 0
        style = QgsMapLayerStyle()
        style.readFromLayer(layer)
        before = style.xmlData()
        node = _parse(before)
        n = sum([recolor(node, change) for change in changes])
        if not n:
            return 0
        if layer_id not in self._kept:
            from .makeover_adapter import unique_backup_name
            layer.styleManager().addStyleFromLayer(unique_backup_name(layer.styleManager()))
            self._kept.add(layer_id)
        _write_style(layer, ET.tostring(node, encoding='unicode'))
        self.add(lambda: _restore_style(layer_id, before), join)
        return n

    def _file(self, path, changes, join):
        path = Path(path)
        ours = str(path) in self.copies
        before = path.read_bytes() if ours else None
        target = corrected_copy(path, changes, overwrite=ours)
        self.copies.add(str(target))

        def restore():
            if before is None:
                target.unlink()
                self.copies.discard(str(target))
            else:
                target.write_bytes(before)
        self.add(restore, join)
        return len(changes)


def _write_style(layer, xml):
    QgsMapLayerStyle(xml).writeToLayer(layer)
    layer.triggerRepaint()
    layer.emitStyleChanged()
    QgsProject.instance().setDirty(True)
    try:
        from qgis.utils import iface
        iface.layerTreeView().refreshLayerSymbology(layer.id())
    except (ImportError, AttributeError):       # no main window (tests, scripts)
        pass


def _restore_style(layer_id, xml):
    layer = QgsProject.instance().mapLayer(layer_id)
    if layer is not None:
        _write_style(layer, xml)


def problem(mark, text, detail='', changes=(), action='', run=None, layer_id=None, apply=None, chips=None, free=False):
    changes = list(changes)
    if chips is None:
        chips = [(c.get('was'), c['color']) for c in changes]
    return {'mark': mark, 'text': text, 'detail': detail, 'changes': changes, 'action': action, 'run': run,
            'apply': apply, 'chips': [pair for pair in chips if pair[0]], 'free': free,
            'layer_id': layer_id or (changes[0]['layer_id'] if changes else None)}


def rule_problem(finding, action='', run=None):
    """A finding of style_rules as a problem; ``action``/``run`` is the remedy when a colour is not decided."""
    changes = [dict(t, color=finding['color']) for t in finding['targets']] if finding['color'] else []
    free = finding['code'] in ('line_contrast', 'label_contrast', 'series_same_color') and not finding['params'].get('rule')
    return problem(MARKS[finding['level']], describe(finding, tr), changes=changes, free=free,
                   action='' if changes else action, run=None if changes else run)


def with_other_colour(parent, row):
    """The same correction with a colour picked by the person, starting from the suggested one; None if cancelled."""
    color = QColorDialog.getColor(QColor(row['changes'][0]['color']), parent, tr('Altro colore…'))
    if not color.isValid():
        return None
    return dict(row, changes=[dict(c, color=color.name().upper()) for c in row['changes']])


def chips_picture(chips, ratio=1.0):
    """The colours as they are, an arrow, the colours as they will be."""
    chips = chips[:MAX_CHIPS]
    cell, tall, gap = 20 if len(chips) < 5 else 12, 16, 20
    strip = cell * len(chips)
    pixmap = QPixmap(int((2 * strip + gap + 2) * ratio), int((tall + 2) * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for side, start in ((0, 1), (1, strip + gap + 1)):
            painter.setPen(Qt.PenStyle.NoPen)
            for place, pair in enumerate(chips):
                painter.setBrush(QColor(pair[side]))
                painter.drawRect(QRectF(start + place * cell, 1, cell, tall))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QColor('#8A8A8A'))
            painter.drawRect(QRectF(start, 1, strip, tall))
        middle = 1 + tall / 2
        x = strip + 5.0
        painter.drawLine(int(x), int(middle), int(x + 11), int(middle))
        painter.drawLine(int(x + 11), int(middle), int(x + 7), int(middle - 4))
        painter.drawLine(int(x + 11), int(middle), int(x + 7), int(middle + 4))
    finally:
        painter.end()
    return pixmap


class ProblemList(QScrollArea):
    """Groups of problems, each row with its remedy; ``fix`` receives the problem to correct."""

    def __init__(self, fix, parent=None, cards=False):
        super().__init__(parent)
        self.cards = cards          # numbered cards, for the column beside the map
        self.fix = fix
        self.groups = []
        self.setObjectName('ProblemList')
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumHeight(120 if cards else 180)

    def problems(self):
        return [p for _title, rows in self.groups for p in rows]

    def fixable(self):
        return [p for p in self.problems() if p['changes'] or p['apply']]

    def show_groups(self, groups, empty=''):
        """groups: [(title or '', [problem])]. ``empty`` is shown when there is nothing to report."""
        self.groups = groups
        self.buttons = []
        page = QWidget()
        page.setObjectName('ProblemPage')
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 6, 0)
        box.setSpacing(8 if self.cards else 0)
        shown = 0
        for title, rows in groups:
            if title and (rows or len(groups) > 1):
                head = QLabel(title if rows else '✓  ' + title)
                head.setObjectName('ProblemGroup')
                head.setWordWrap(True)
                box.addWidget(head)
            for row in rows[:max(0, MAX_ROWS - shown)]:
                shown += 1
                box.addWidget(self._card(row, shown) if self.cards else self._row(row))
        rest = len(self.problems()) - shown
        if rest > 0:
            box.addWidget(self._muted(tr('… e altri {n}: compaiono qui dopo aver corretto i primi.').format(n=rest)))
        if not self.problems() and empty:
            box.addWidget(self._muted(empty))
        box.addStretch(1)
        old = self.takeWidget()     # setWidget() would destroy it at once, with the button being clicked inside
        self.setWidget(page)
        if old is not None:
            old.hide()
            old.deleteLater()

    @staticmethod
    def _muted(text):
        label = QLabel(text)
        label.setObjectName('Muted')
        label.setWordWrap(True)
        return label

    def _card(self, row, number):
        """The same problem as a card: number (the pin on the map), words, one button at the bottom."""
        frame = QFrame()
        frame.setObjectName('ProblemCard')
        box = QVBoxLayout(frame)
        box.setContentsMargins(11, 8, 11, 9)
        box.setSpacing(3)
        text = QLabel(f"{number}  {row['mark']}  {row['text']}")
        text.setTextFormat(Qt.TextFormat.PlainText)
        text.setWordWrap(True)
        text.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        text.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        box.addWidget(text)
        if row['detail']:
            detail = self._muted(row['detail'])
            detail.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            box.addWidget(detail)
        if row['chips']:
            box.addWidget(self._chips(row))
        if row['changes'] or row['apply'] or row['run']:
            box.addWidget(self._buttons(row), 0, Qt.AlignmentFlag.AlignLeft)
        return frame

    def _chips(self, row):
        label = QLabel()
        label.setPixmap(chips_picture(row['chips'], self.devicePixelRatioF()))
        words = ', '.join(f'{was} → {new}' for was, new in row['chips'][:MAX_CHIPS])
        label.setToolTip(words)
        label.setAccessibleName(words)
        return label

    def _buttons(self, row):
        """The remedy and, where the colour is only a suggestion, the way to pick another one."""
        if not (row['changes'] and row['free']):
            return self._button(row)
        both = QWidget()
        line = QHBoxLayout(both)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(6)
        line.addWidget(self._button(row))
        other = QPushButton(tr('Altro colore…'))
        other.setObjectName('CardAction')
        other.setAccessibleName(other.text() + ': ' + row['text'])
        other.clicked.connect(lambda _on=False, r=row: self._other(r))
        line.addWidget(other)
        return both

    def _other(self, row):
        chosen = with_other_colour(self, row)
        if chosen is not None:
            self.fix(chosen)

    def _button(self, row):
        solves = bool(row['changes'] or row['apply'])
        button = QPushButton(row['action'] or tr('Correggi') if solves else row['action'])
        button.setObjectName('FixButton')
        button.setAccessibleName(button.text() + ': ' + row['text'])
        button.clicked.connect(lambda _on=False, r=row: self.fix(r) if solves else r['run']())
        self.buttons.append(button)
        return button

    def _row(self, row):
        frame = QFrame()
        frame.setObjectName('ProblemRow')
        line = QHBoxLayout(frame)
        line.setContentsMargins(0, 8, 0, 8)
        line.setSpacing(10)
        words = QVBoxLayout()
        words.setSpacing(2)
        text = QLabel(row['mark'] + '  ' + row['text'])
        text.setWordWrap(True)
        text.setTextFormat(Qt.TextFormat.PlainText)
        # long file names and values wrap: they never widen the column
        text.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        words.addWidget(text)
        if row['detail']:
            detail = self._muted(row['detail'])
            detail.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            words.addWidget(detail)
        if row['chips']:
            words.addWidget(self._chips(row))
        line.addLayout(words, 1)
        if row['changes'] or row['apply'] or row['run']:
            line.addWidget(self._buttons(row), 0, Qt.AlignmentFlag.AlignTop)
        return frame

