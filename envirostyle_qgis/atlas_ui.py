"""The atlas in the Studio: the list of its plates on the left, what can be changed of the selected one beside it.

EnviroStyle reads every layer of the map and proposes the plates (atlas_facts_qgis, envirostyle/atlas_plan); the
user ticks, reorders and edits them. The preview draws one plate at a time, so an edit never rebuilds the atlas.
The edited atlas is saved in the project (EnviroStyle/atlas). Nothing here changes layers or styles.
"""
from __future__ import annotations

import json

from qgis.core import QgsProject, QgsVectorLayer
from qgis.PyQt.QtCore import QSize, Qt, QTimer
from qgis.PyQt.QtGui import QPixmap
from qgis.PyQt.QtWidgets import (
    QAbstractItemView, QBoxLayout, QCheckBox, QComboBox, QFontComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from .envirostyle import atlas_plan
from .i18n import tr
from .ui_theme import qt_tokens
from .icons import icon as ui_icon, picture
from .map_stage import FlowLayout

THUMB = QSize(78, 55)
ID = Qt.ItemDataRole.UserRole
SETTINGS = {'format': 'a3', 'look': 'ivory', 'text': 'normal', 'font': '', 'frame': 'whole', 'grid': None, 'goal': ''}
CHECKED, UNCHECKED = Qt.CheckState.Checked, Qt.CheckState.Unchecked


def _combo(rows, name, changed):
    box = QComboBox()
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(6)
    box.setAccessibleName(name)
    for key, label in rows:
        box.addItem(label, key)
    box.activated.connect(changed)              # only the user, never the program
    return box


def _form(rows):
    """A column of label + control that fits a narrow panel."""
    page = QWidget()
    grid = QGridLayout(page)
    grid.setContentsMargins(0, 4, 8, 4)
    grid.setHorizontalSpacing(8)
    grid.setVerticalSpacing(7)
    grid.setColumnStretch(1, 1)
    labels = {}
    for at, (key, label, control) in enumerate(rows):
        if label:
            labels[key] = QLabel(label)
            grid.addWidget(labels[key], at, 0, Qt.AlignmentFlag.AlignTop if key in ('text', 'layers') else Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(control, at, 1)
        else:
            grid.addWidget(control, at, 0, 1, 2)
    grid.setRowStretch(len(rows), 1)
    scroll = QScrollArea()
    scroll.setObjectName('HomeStrip')
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setWidget(page)
    return scroll, labels


class _Halves(QWidget):
    """The list and its options side by side, one above the other where there is no room."""

    def __init__(self):
        super().__init__()
        self.halves = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.halves.setSpacing(10)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        way = QBoxLayout.Direction.LeftToRight if self.width() >= 420 else QBoxLayout.Direction.TopToBottom
        if self.halves.direction() != way:
            self.halves.setDirection(way)


class AtlasMixin:
    # ------------------------------------------------------------ build
    def _build_atlas_panel(self):
        self._atlas_pages, self._atlas_first, self._atlas_known = [], [], []
        self._atlas_set, self._atlas_edited = dict(SETTINGS), False
        self._atlas_facts, self._atlas_goal, self._atlas_assistant = [], 'generic', None
        self._atlas_drawn, self._atlas_key, self._atlas_learned = {}, None, None
        self.atlas_area = _Halves()
        box = QVBoxLayout(self.atlas_area)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        self.atlas_by = QLabel('')
        self.atlas_by.setObjectName('Muted')
        self.atlas_by.setWordWrap(True)
        self.atlas_by.setTextFormat(Qt.TextFormat.RichText)
        self.atlas_by.linkActivated.connect(lambda _l: self._open_assistant())
        box.addWidget(self.atlas_by)
        halves = self.atlas_area.halves
        box.addLayout(halves, 1)

        left = QVBoxLayout()
        left.setSpacing(6)
        self.page_list = QListWidget()
        self.page_list.setObjectName('StripList')
        self.page_list.setIconSize(THUMB)
        self.page_list.setSpacing(1)
        self.page_list.setWordWrap(True)
        self.page_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.page_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.page_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.page_list.setAccessibleName(tr('Tavole dell’atlante'))
        self.page_list.setToolTip(tr('La spunta mette la tavola nell’atlante. Trascina per cambiare l’ordine.'))
        self.page_list.currentRowChanged.connect(self._atlas_select)
        self.page_list.itemChanged.connect(self._atlas_ticked)
        self.page_list.model().rowsMoved.connect(lambda *_: QTimer.singleShot(0, self._atlas_reordered))
        left.addWidget(self.page_list, 1)
        tools = QWidget()
        row = FlowLayout(tools)
        self.atlas_add_btn = QPushButton(tr('Aggiungi'))
        self.atlas_add_menu = QMenu(self.atlas_add_btn)
        self.atlas_add_menu.aboutToShow.connect(self._atlas_fill_add_menu)
        self.atlas_add_btn.setMenu(self.atlas_add_menu)
        self.atlas_up_btn, self.atlas_down_btn = QPushButton('↑'), QPushButton('↓')
        for button, name, step in ((self.atlas_up_btn, tr('Sposta prima'), -1), (self.atlas_down_btn, tr('Sposta dopo'), 1)):
            button.setToolTip(name)
            button.setAccessibleName(name)
            button.setFixedWidth(34)
            button.clicked.connect(lambda _on=False, s=step: self._atlas_move(s))
        self.atlas_remove_btn = QPushButton(tr('Togli'))
        self.atlas_remove_btn.clicked.connect(self._atlas_remove)
        for button in (self.atlas_add_btn, self.atlas_up_btn, self.atlas_down_btn, self.atlas_remove_btn):
            row.addWidget(button)
        left.addWidget(tools)
        halves.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(6)
        tabs = QHBoxLayout()
        tabs.setSpacing(6)
        self.atlas_page_btn, self.atlas_all_btn = QPushButton(tr('Questa tavola')), QPushButton(tr('Tutto l’atlante'))
        for button in (self.atlas_page_btn, self.atlas_all_btn):
            button.setMinimumWidth(80)           # in a narrow window with wide fonts they give up some margin
        self.atlas_editor = QStackedWidget()
        for at, button in enumerate((self.atlas_page_btn, self.atlas_all_btn)):
            button.setObjectName('CardAction')
            button.setCheckable(True)
            button.clicked.connect(lambda _on=False, i=at: self._atlas_show_editor(i))
            tabs.addWidget(button)
        tabs.addStretch(1)
        right.addLayout(tabs)
        self.atlas_editor.addWidget(self._build_atlas_page_form())
        self.atlas_editor.addWidget(self._build_atlas_general_form())
        right.addWidget(self.atlas_editor, 1)
        halves.addLayout(right, 1)
        self._atlas_show_editor(0)
        self.atlas_again_btn = QPushButton(tr('Proponi di nuovo'))
        self.atlas_again_btn.setIcon(ui_icon('wand-sparkles', self))
        self.atlas_again_btn.setToolTip(tr('Rilegge tutta la mappa e propone le tavole da capo'))
        self.atlas_again_btn.clicked.connect(lambda _on=False: self._atlas_again())
        return self.atlas_area

    def _build_atlas_page_form(self):
        self.atlas_why = QLabel('')
        self.atlas_why.setObjectName('Muted')
        self.atlas_why.setWordWrap(True)
        self.atlas_page_title = QLineEdit()
        self.atlas_page_title.setAccessibleName(tr('Titolo della tavola'))
        self.atlas_page_title.textEdited.connect(lambda text: self._atlas_edit(title=text))
        self.atlas_page_text = QPlainTextEdit()
        self.atlas_page_text.setTabChangesFocus(True)
        self.atlas_page_text.setFixedHeight(92)
        self.atlas_page_text.setAccessibleName(tr('Testo della tavola'))
        self.atlas_page_text.textChanged.connect(self._atlas_text_edited)
        self.atlas_page_layers = QListWidget()
        self.atlas_page_layers.setMaximumHeight(118)
        self.atlas_page_layers.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.atlas_page_layers.setAccessibleName(tr('Layer in primo piano'))
        self.atlas_page_layers.itemChanged.connect(self._atlas_layers_edited)
        self.atlas_page_time = _combo((), tr('Il layer e il campo data da mettere nel cubo: la mappa in basso, il tempo verso l’alto.'),
                                      lambda _i: self._atlas_edit(time=self.atlas_page_time.currentData()))
        self.atlas_page_frame = _combo((), tr('Inquadratura della tavola'), self._atlas_frame_edited)
        self.atlas_page_place = _combo((('right', tr('Testo a destra')), ('left', tr('Testo a sinistra')), ('full', tr('Mappa a tutta tavola'))),
                                       tr('Composizione della tavola'), lambda _i: self._atlas_edit(place=self.atlas_page_place.currentData()))
        self.atlas_page_context = _combo(((0, tr('Nascosti')), (22, tr('Appena visibili')), (50, tr('Attenuati')), (100, tr('Come sulla mappa'))),
                                         tr('Gli altri layer'), lambda _i: self._atlas_edit(context=self.atlas_page_context.currentData()))
        checks = QWidget()
        row = FlowLayout(checks)
        self.atlas_page_words, self.atlas_page_legend, self.atlas_page_furniture = (
            QCheckBox(tr('Testo')), QCheckBox(tr('Legenda')), QCheckBox(tr('Nord e scala')))
        for key, box in (('words', self.atlas_page_words), ('legend', self.atlas_page_legend), ('furniture', self.atlas_page_furniture)):
            box.clicked.connect(lambda on, k=key: self._atlas_edit(**{k: bool(on)}))
            row.addWidget(box)
        scroll, self._atlas_labels = _form((
            ('why', '', self.atlas_why), ('title', tr('Titolo'), self.atlas_page_title), ('text', tr('Testo'), self.atlas_page_text),
            ('layers', tr('Layer'), self.atlas_page_layers), ('time', tr('Data'), self.atlas_page_time),
            ('frame', tr('Inquadra'), self.atlas_page_frame), ('place', tr('Disposizione'), self.atlas_page_place),
            ('context', tr('Altri layer'), self.atlas_page_context), ('checks', '', checks)))
        self._atlas_rows = {'title': self.atlas_page_title, 'text': self.atlas_page_text, 'layers': self.atlas_page_layers,
                            'time': self.atlas_page_time, 'frame': self.atlas_page_frame, 'place': self.atlas_page_place,
                            'context': self.atlas_page_context}
        return scroll

    def _build_atlas_general_form(self):
        from .envirostyle.map_goals import GOALS
        self.atlas_title, self.atlas_source = QLineEdit(), QLineEdit()
        self.atlas_title.setAccessibleName(tr('Titolo dell’atlante'))
        self.atlas_source.setAccessibleName(tr('Fonte dei dati, stampata in fondo alla tavola'))
        self.atlas_source.setPlaceholderText(tr('es. Comune, ARPA, OpenStreetMap'))
        self.atlas_title.textEdited.connect(lambda text: (self.legend_title.setText(text), self._legend_title_edited(text)))
        self.atlas_source.textEdited.connect(lambda text: (self.legend_source.setText(text), self._legend_source_edited(text)))

        def setting(key, name, rows):
            box = _combo(rows, name, lambda _i: self._atlas_setting(key, box.currentData()))
            return box
        self.atlas_format = setting('format', tr('Formato'), (('a3', 'A3'), ('a4', 'A4'), ('wide', tr('Schermo 16:9'))))
        self.atlas_look = setting('look', tr('Aspetto'), (('ivory', tr('Avorio')), ('white', tr('Bianco')), ('night', tr('Notte')),
                                                          ('palette', tr('Colori della palette'))))
        self.atlas_text = setting('text', tr('Dimensione dei testi'), (('small', tr('Piccoli')), ('normal', tr('Normali')), ('large', tr('Grandi'))))
        self.atlas_frame = setting('frame', tr('Inquadratura dell’atlante'), (('whole', tr('Tutta la mappa')), ('view', tr('Vista di QGIS'))))
        self.atlas_grid = setting('grid', tr('Griglia delle coordinate sulla mappa'), (
            (None, tr('Nessuna')), ('map', tr('Coordinate della proiezione')), ('degrees', tr('Gradi (WGS 84)'))))
        self.atlas_goal = setting('goal', tr('Obiettivo della mappa'), (('', tr('Automatico')), *((g['id'], tr(g['label'])) for g in GOALS)))
        self.atlas_goal.setToolTip(tr('Decide quali temi vengono prima'))
        self.atlas_font = QFontComboBox()
        self.atlas_font.setMinimumContentsLength(6)
        self.atlas_font.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.atlas_font.setAccessibleName(tr('Carattere'))
        self.atlas_font.activated.connect(lambda _i: self._atlas_setting('font', self.atlas_font.currentFont().family()))
        scroll, _labels = _form((
            ('title', tr('Titolo'), self.atlas_title), ('source', tr('Fonte'), self.atlas_source), ('format', tr('Formato'), self.atlas_format),
            ('look', tr('Aspetto'), self.atlas_look), ('size', tr('Testi'), self.atlas_text), ('font', tr('Carattere'), self.atlas_font),
            ('frame', tr('Inquadra'), self.atlas_frame), ('grid', tr('Griglia'), self.atlas_grid), ('goal', tr('Obiettivo'), self.atlas_goal)))
        return scroll

    def _atlas_show_editor(self, at):
        self.atlas_editor.setCurrentIndex(at)
        self.atlas_page_btn.setChecked(at == 0)
        self.atlas_all_btn.setChecked(at == 1)

    # ------------------------------------------------------------ reading the map
    def _atlas_read(self, layers, fresh=False):
        """What every layer holds, and the goal of the map: from our model when it is on, from the rules otherwise."""
        from .atlas_facts_qgis import read_map, whole_extent
        canvas = self.iface.mapCanvas()
        crs = canvas.mapSettings().destinationCrs()
        extent = canvas.extent() if self._atlas_set['frame'] == 'view' else whole_extent(layers, canvas.extent(), crs)
        plan = assistant = None
        try:
            plan = self._home_plan()
            assistant = self._home_workflow.assistant
        except Exception:   # nosec B110 - without a reading of the goal the atlas is still an atlas
            pass
        facts, goal = read_map(layers, extent, crs, plan, assistant, fresh)
        self._atlas_facts, self._atlas_assistant = facts, assistant
        self._atlas_goal = self._atlas_set['goal'] or goal
        self._atlas_extent = extent
        return extent, crs

    def _atlas_ready(self, layers, fresh=False):
        """The plates for the map as it is: the ones saved in the project, or a proposal."""
        ids = [lyr.id() for lyr in layers if isinstance(lyr, QgsVectorLayer)]
        if not self._atlas_pages or not set(self._atlas_known) & set(ids):          # first time, or another project
            self._atlas_load()
        extent, crs = self._atlas_read(layers, fresh)
        now = [f['id'] for f in self._atlas_facts]
        if not self._atlas_edited:
            proposal = self._atlas_proposal()
            kept = {p['id']: p for p in self._atlas_pages}
            if [(p['id'], p['on'], p['why'], p['layers']) for p in proposal] != [(p['id'], p['on'], p['why'], p['layers']) for p in kept.values()]:
                self._atlas_pages = proposal
            self._atlas_first = [{k: p[k] for k in ('id', 'kind', 'on')} for p in proposal]
        else:
            self._atlas_pages = atlas_plan.add_new(self._atlas_pages, self._atlas_facts, self._atlas_known, self._atlas_goal)
        self._atlas_known = sorted(set(self._atlas_known) | set(now)) if self._atlas_edited else now
        return extent, crs

    def _atlas_proposal(self):
        avoided = ()
        if self._atlas_assistant is not None:
            from .envirostyle.assistant.memory import avoided_plates
            avoided = avoided_plates(self._atlas_assistant.memory, self._atlas_goal)
        return atlas_plan.propose(self._atlas_facts, self._atlas_goal, avoided)

    def _atlas_load(self):
        text, _ok = QgsProject.instance().readEntry('EnviroStyle', 'atlas', '')
        try:
            data = json.loads(text) if text else {}
        except ValueError:
            data = {}
        data = data if isinstance(data, dict) else {}
        pages = atlas_plan.clean(data)
        self._atlas_edited = pages is not None
        self._atlas_pages = pages or []
        self._atlas_known = [str(x) for x in data.get('known') or ()]
        self._atlas_first = [p for p in data.get('first') or () if isinstance(p, dict) and {'id', 'kind', 'on'} <= set(p)]
        saved = data.get('set') if isinstance(data.get('set'), dict) else {}
        self._atlas_set = {key: saved.get(key, value) for key, value in SETTINGS.items()}
        for key, box in (('format', self.atlas_format), ('look', self.atlas_look), ('text', self.atlas_text), ('frame', self.atlas_frame),
                         ('grid', self.atlas_grid), ('goal', self.atlas_goal)):
            at = box.findData(self._atlas_set[key])
            self._atlas_set[key] = self._atlas_set[key] if at >= 0 else SETTINGS[key]
            box.setCurrentIndex(max(0, at if at >= 0 else box.findData(SETTINGS[key])))
        if self._atlas_set['font']:
            from qgis.PyQt.QtGui import QFont
            self.atlas_font.setCurrentFont(QFont(self._atlas_set['font']))
        self._atlas_key = None

    def _atlas_store(self):
        """An atlas the user changed belongs to the project."""
        self._atlas_edited = True
        QgsProject.instance().writeEntry('EnviroStyle', 'atlas', json.dumps(
            {'pages': self._atlas_pages, 'set': self._atlas_set, 'known': self._atlas_known, 'first': self._atlas_first}, ensure_ascii=False))
        self._atlas_say_by()
        self._request_preview()

    # ------------------------------------------------------------ the list
    def _atlas_page(self):
        item = self.page_list.currentItem()
        return next((p for p in self._atlas_pages if item is not None and p['id'] == item.data(ID)), None)

    def _atlas_fill_list(self, select=None):
        from .archimap_qgis import page_title
        item = self.page_list.currentItem()
        select = select or (item.data(ID) if item is not None else None)
        options = {'title': self.legend_title.text()}
        rows = [(p['id'], page_title(p, self._atlas_facts, options), p['on']) for p in self._atlas_pages]
        listed = [(self.page_list.item(i).data(ID), self.page_list.item(i).text(), self.page_list.item(i).checkState() == CHECKED)
                  for i in range(self.page_list.count())]
        self.page_list.blockSignals(True)
        if rows != listed:
            icons = {self.page_list.item(i).data(ID): self.page_list.item(i).icon() for i in range(self.page_list.count())}
            blank = QPixmap(THUMB)
            blank.fill(Qt.GlobalColor.white)
            self.page_list.clear()
            for key, title, on in rows:
                item = QListWidgetItem(icons.get(key) or picture(blank), title)
                item.setData(ID, key)
                item.setFlags((item.flags() | Qt.ItemFlag.ItemIsUserCheckable) & ~Qt.ItemFlag.ItemIsDropEnabled)
                item.setCheckState(CHECKED if on else UNCHECKED)
                self.page_list.addItem(item)
        at = next((i for i, (key, _t, _o) in enumerate(rows) if key == select), 0)
        self.page_list.setCurrentRow(at)
        self.page_list.blockSignals(False)
        self._atlas_fill_page()

    def _atlas_select(self, _row):
        self._atlas_show_editor(0)
        self._atlas_fill_page()
        self._atlas_show_page()

    def _atlas_select_kind(self, kind):
        at = next((i for i, p in enumerate(self._atlas_pages) if p['kind'] == kind), None)
        if at is not None:
            self.page_list.setCurrentRow(at)

    def _atlas_ticked(self, item):
        page = next((p for p in self._atlas_pages if p['id'] == item.data(ID)), None)
        if page is not None and page['on'] != (item.checkState() == CHECKED):
            page['on'] = item.checkState() == CHECKED
            self._atlas_store()

    def _atlas_reordered(self):
        order = [self.page_list.item(i).data(ID) for i in range(self.page_list.count())]
        if sorted(order) == sorted(p['id'] for p in self._atlas_pages) and order != [p['id'] for p in self._atlas_pages]:
            self._atlas_pages.sort(key=lambda p: order.index(p['id']))
            self._atlas_store()

    def _atlas_move(self, step):
        at, to = self.page_list.currentRow(), self.page_list.currentRow() + step
        if at >= 0 and 0 <= to < len(self._atlas_pages):
            pages = self._atlas_pages
            pages[at], pages[to] = pages[to], pages[at]
            self._atlas_fill_list(pages[to]['id'])
            self._atlas_store()

    def _atlas_remove(self):
        at = self.page_list.currentRow()
        if at >= 0 and len(self._atlas_pages) > 1:
            del self._atlas_pages[at]
            self._atlas_fill_list(self._atlas_pages[min(at, len(self._atlas_pages) - 1)]['id'])
            self._atlas_store()

    def _atlas_add(self, kind, layers=(), **changes):
        page = atlas_plan.new_page(kind, self._atlas_pages, layers, **changes)
        self._atlas_pages.insert(self.page_list.currentRow() + 1, page)
        self._atlas_fill_list(page['id'])
        self._atlas_show_editor(0)
        self._atlas_store()
        return page

    def _atlas_view(self):
        box = self.iface.mapCanvas().extent()
        return [box.xMinimum(), box.yMinimum(), box.xMaximum(), box.yMaximum()]

    def _atlas_fill_add_menu(self):
        menu = self.atlas_add_menu
        menu.clear()
        menu.addAction(tr('Zoom sulla vista di QGIS'), lambda: self._atlas_add('zoom', extent=self._atlas_view()))
        themes = menu.addMenu(tr('Tema di un layer'))
        for fact in self._atlas_facts:
            themes.addAction(fact['name'], lambda i=fact['id']: self._atlas_add('theme', [i]))
        for kind, name in (('map', tr('Mappa e legenda')), ('layers', tr('Gli strati della mappa')), ('compare', tr('Layer affiancati'))):
            menu.addAction(name, lambda k=kind: self._atlas_add(k))
        times = self._atlas_times()
        if times:
            menu.addAction(tr('Cubo spazio-tempo'), lambda: self._atlas_add('time', time=times[0][0]))
        menu.addAction(tr('Numeri, fonti e metodo'), lambda: self._atlas_add('numbers'))

    def _atlas_times(self):
        return [(f'{f["id"]}\n{field}', f'{f["name"]} · {field}') for f in self._atlas_facts for field in f['dates']]

    # ------------------------------------------------------------ the options of one plate
    def _atlas_fill_page(self):
        from .archimap_qgis import page_text, page_title, said
        page = self._atlas_page()
        self.atlas_remove_btn.setEnabled(page is not None and len(self._atlas_pages) > 1)
        self.atlas_up_btn.setEnabled(self.page_list.currentRow() > 0)
        self.atlas_down_btn.setEnabled(0 <= self.page_list.currentRow() < len(self._atlas_pages) - 1)
        if page is None:
            return
        kind = page['kind']
        maps = kind in atlas_plan.MAPS
        shown = {'title': True, 'text': True, 'layers': kind not in ('cover', 'time'), 'time': kind == 'time', 'frame': maps,
                 'place': kind not in ('compare', 'numbers'), 'context': kind in ('theme', 'zoom') or bool(kind == 'map' and page['layers'])}
        for key, control in self._atlas_rows.items():
            control.setVisible(shown[key])
            self._atlas_labels[key].setVisible(shown[key])
        self.atlas_why.setText(said(*page['why']))
        options = {'title': self.legend_title.text()}
        if self.atlas_page_title.text() != page['title']:
            self.atlas_page_title.setText(page['title'])
        self.atlas_page_title.setPlaceholderText(page_title({**page, 'title': ''}, self._atlas_facts, options))
        self.atlas_page_text.blockSignals(True)
        if self.atlas_page_text.toPlainText() != page['text']:
            self.atlas_page_text.setPlainText(page['text'])
        self.atlas_page_text.setPlaceholderText(page_text({**page, 'text': ''}, self._atlas_facts))
        self.atlas_page_text.blockSignals(False)
        self.atlas_page_layers.blockSignals(True)
        rows = [self.atlas_page_layers.item(i) for i in range(self.atlas_page_layers.count())]
        same = [(row.data(ID), row.text()) for row in rows] == [(f['id'], f['name']) for f in self._atlas_facts]
        for row in rows if same else ():        # in place: the row under the cursor stays there
            row.setCheckState(CHECKED if not page['layers'] or row.data(ID) in page['layers'] else UNCHECKED)
        if not same:
            self.atlas_page_layers.clear()
        for fact in () if same else self._atlas_facts:
            item = QListWidgetItem(fact['name'])
            item.setData(ID, fact['id'])
            item.setToolTip(tr('Doppio clic per cambiare il nome in legenda. Il layer non viene rinominato.'))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEditable)
            item.setCheckState(CHECKED if not page['layers'] or fact['id'] in page['layers'] else UNCHECKED)
            self.atlas_page_layers.addItem(item)
        self.atlas_page_layers.blockSignals(False)
        self.atlas_page_time.clear()
        for key, name in self._atlas_times() or [('', tr('Nessuna data nei layer'))]:
            self.atlas_page_time.addItem(name, key)
        self.atlas_page_time.setCurrentIndex(max(0, self.atlas_page_time.findData(page['time'])))
        self.atlas_page_frame.clear()
        if page['extent']:
            self.atlas_page_frame.addItem(tr('Area scelta'), 'own')
        self.atlas_page_frame.addItem(tr('Come l’atlante'), 'atlas')
        self.atlas_page_frame.addItem(tr('Vista di QGIS adesso'), 'view')
        self.atlas_page_frame.setCurrentIndex(0)
        self.atlas_page_place.setCurrentIndex(self.atlas_page_place.findData(page['place']))
        steps = [self.atlas_page_context.itemData(i) for i in range(self.atlas_page_context.count())]
        self.atlas_page_context.setCurrentIndex(steps.index(min(steps, key=lambda s: abs(s - page['context']))))
        self.atlas_page_legend.setText(tr('Indice') if kind == 'cover' else tr('Legenda'))
        for box, on, visible in ((self.atlas_page_words, page['words'], kind != 'numbers'), (self.atlas_page_legend, page['legend'], maps),
                                 (self.atlas_page_furniture, page['furniture'], maps and kind != 'cover')):
            box.setChecked(on)
            box.setVisible(visible)

    def _atlas_edit(self, **changes):
        page = self._atlas_page()
        if page is not None:
            page.update(changes)
            self._atlas_store()

    def _atlas_text_edited(self):
        page = self._atlas_page()
        if page is not None and page['text'] != self.atlas_page_text.toPlainText():
            self._atlas_edit(text=self.atlas_page_text.toPlainText())

    def _atlas_layers_edited(self, item):
        from .legend_names_qgis import legend_name, set_legend_name
        layer = QgsProject.instance().mapLayer(item.data(ID))
        if layer is not None and item.text() != legend_name(layer):
            set_legend_name(layer, item.text())
            return self._request_preview()
        rows = [self.atlas_page_layers.item(i) for i in range(self.atlas_page_layers.count())]
        chosen = [row.data(ID) for row in rows if row.checkState() == CHECKED]
        if not chosen:                      # a plate about nothing: the last tick stays
            self.atlas_page_layers.blockSignals(True)
            item.setCheckState(CHECKED)
            self.atlas_page_layers.blockSignals(False)
            return self.status.setText(tr('Serve almeno un layer.'))
        self._atlas_edit(layers=[] if len(chosen) == len(rows) else chosen)

    def _atlas_frame_edited(self, _i):
        choice = self.atlas_page_frame.currentData()
        if choice != 'own':
            self._atlas_edit(extent=self._atlas_view() if choice == 'view' else None)
            self._atlas_fill_page()

    # ------------------------------------------------------------ the whole atlas
    def _atlas_setting(self, key, value):
        if self._atlas_set[key] == value:
            return
        if key == 'goal' and self._atlas_edited and not self._atlas_may_restart():
            self.atlas_goal.setCurrentIndex(self.atlas_goal.findData(self._atlas_set['goal']))
            return
        self._atlas_set[key] = value
        if key == 'goal':                   # another story: the plates are proposed again, then they are the user's
            self._atlas_goal = value or 'generic'
            self._atlas_edited, self._atlas_pages = False, []
            self._atlas_ready(self._atlas_layers())
            self._atlas_fill_list()
        self._atlas_store()

    def _atlas_may_restart(self):
        return QMessageBox.question(
            self, tr('Atlante'), tr('Le tavole vengono proposte da capo e le tue modifiche si perdono. Continuare?')) == QMessageBox.StandardButton.Yes

    def _atlas_again(self):
        if self._atlas_edited and not self._atlas_may_restart():
            return
        QgsProject.instance().removeEntry('EnviroStyle', 'atlas')
        self._atlas_edited, self._atlas_pages, self._atlas_key = False, [], None
        if getattr(self, '_home_workflow', None) is not None:
            self._home_workflow.plan = None             # the goal is read again too
        self._request_preview()

    def _atlas_say_by(self):
        from .envirostyle.map_goals import goal
        name = tr(goal(self._atlas_goal)['label'])
        link = f' <a style="color:{qt_tokens(self.iface.mainWindow())["link"]}; text-decoration:none" href="assistant">{tr("Assistente")}…</a>'
        if self._atlas_edited:
            text = tr('L’atlante è tuo: le modifiche restano nel progetto.')
        elif self._atlas_assistant is not None:
            text = tr('Proposto dall’assistente EnviroStyle dopo aver letto tutti i layer. Obiettivo: {goal}.').format(goal=name) + link
        else:
            text = tr('Proposto dalle regole dopo aver letto tutti i layer. Con l’assistente attivo, temi e obiettivo li riconosce il nostro modello.') + link
        self.atlas_by.setText(text)

    # ------------------------------------------------------------ drawing
    def _atlas_layers(self):
        from .legend_export_qgis import collect_visible_layers
        return collect_visible_layers(self.iface.mapCanvas())

    def _atlas_options(self, editable=False):
        options = {'title': self.legend_title.text(), 'source': self.legend_source.text(), 'goal': self._atlas_goal, 'editable': editable,
                   'areas': self.legend_areas.isChecked(), **{k: self._atlas_set[k] for k in ('format', 'look', 'text', 'font', 'grid')}}
        if options['look'] == 'palette':
            roles = {k: v for k, v in ((self._effective(self._candidate()) or {}).get('map_roles') or {}).items() if v}
            if roles:
                options['colors'] = atlas_plan.palette_look(roles)
        return options

    def _atlas_build(self, editable=False):
        """The whole atlas, with every table read again: what is saved is never older than the data."""
        from .archimap_qgis import build_atlas
        layers = self._atlas_layers()
        if not layers:
            raise ValueError(tr('Nessun layer visibile nella mappa.'))
        extent, crs = self._atlas_ready(layers, fresh=True)
        atlas = build_atlas(QgsProject.instance(), layers, extent, crs, self._atlas_pages, self._atlas_facts, self._atlas_options(editable))
        atlas.layout.es_atlas = atlas            # the drawings live as long as the layout
        return atlas.layout

    def _atlas_plate(self, page):
        """One plate on its own, as it will be in the atlas."""
        from .archimap_qgis import build_atlas
        pages = self._atlas_pages if page['on'] else [p if p is not page else {**p, 'on': True} for p in self._atlas_pages]
        return build_atlas(QgsProject.instance(), self._atlas_layers(), self._atlas_extent, self.iface.mapCanvas().mapSettings().destinationCrs(),
                           pages, self._atlas_facts, self._atlas_options(), only=page['id'])

    def _atlas_preview(self):
        layers = self._atlas_layers()
        if not layers:
            raise ValueError(tr('Nessun layer visibile nella mappa.'))
        from .atlas_facts_qgis import signature
        self._atlas_ready(layers)
        for box, line in ((self.atlas_title, self.legend_title), (self.atlas_source, self.legend_source)):
            if box.text() != line.text():
                box.setText(line.text())
        self._atlas_say_by()
        self._atlas_fill_list()
        options = {k: v for k, v in self._atlas_options().items() if k not in ('title', 'source')}
        self._atlas_stamp = json.dumps([[signature(lyr) for lyr in layers], self._atlas_extent.toString(2), options], default=str)
        self._legend_set_enabled(any(p['on'] for p in self._atlas_pages))
        self._atlas_show_page()
        self._pages_left = [p['id'] for p in self._atlas_pages]
        self._page_timer.start(700)            # not while the user is still changing something

    def _atlas_mark(self, page, small=False):
        """What the drawing of a plate depends on; ``small``: only what can be told in the list."""
        shown = [p for p in self._atlas_pages if p['on']]
        index = [p['title'] + p['id'] for p in shown] if page['kind'] == 'cover' else [p['id'] for p in shown]
        if small and page['kind'] != 'cover':
            index = []
        words = [self.legend_title.text(), self.legend_source.text()] if index else []
        return json.dumps([self._atlas_stamp, {k: v for k, v in page.items() if k not in ('on', 'why')}, index, words], default=str)

    def _atlas_show_page(self, *_):
        """The selected plate, large: built again only when something in it changed."""
        from .legend_sheet_qgis import render_image
        page = self._atlas_page()
        if page is None or not self._is_atlas() or not hasattr(self, '_atlas_stamp'):
            return
        mark = self._atlas_mark(page)
        if self._atlas is None or self._atlas_key != mark:
            self._atlas, self._atlas_key = self._atlas_plate(page), mark
            self._legend_layout = self._atlas.layout
        self._atlas.prepare(0, 1000)
        size = self.legend_view.size()
        self.legend_view.setPixmap(QPixmap.fromImage(
            render_image(self._atlas.layout, max(200, size.width() - 8), max(160, size.height() - 8), 0)))
        shown = [p['id'] for p in self._atlas_pages if p['on']]
        where = f'{shown.index(page["id"]) + 1} / {len(shown)}' if page['on'] else tr('Fuori dall’atlante')
        note, self._legend_note = getattr(self, '_legend_note', ''), ''
        self.status.setText(' '.join(filter(None, [note, f'{where} · {self._atlas.titles[0]}.'] + self._atlas.notes)))

    def _draw_next_page(self):
        """One small drawing at a time, and only of the plates that changed: the window stays usable."""
        from .legend_sheet_qgis import render_image
        if not self._legend_active() or not self._is_atlas():
            return
        while self._pages_left:
            key = self._pages_left.pop(0)
            row = next((i for i in range(self.page_list.count()) if self.page_list.item(i).data(ID) == key), None)
            page = next((p for p in self._atlas_pages if p['id'] == key), None)
            if row is None or page is None or self._atlas_drawn.get(key) == self._atlas_mark(page, True):
                continue
            atlas = self._atlas if self._atlas_key == self._atlas_mark(page) else self._atlas_plate(page)
            atlas.prepare(0, THUMB.width() * 4)
            image = render_image(atlas.layout, THUMB.width() * 2, THUMB.height() * 2, 0)
            self.page_list.blockSignals(True)
            self.page_list.item(row).setIcon(picture(QPixmap.fromImage(image)))
            self.page_list.blockSignals(False)
            self._atlas_drawn[key] = self._atlas_mark(page, True)
            break
        if self._pages_left:
            self._page_timer.start(60)

    def _atlas_learn(self):
        """A saved atlas tells which plates the user takes out: Design Memory remembers it for this goal."""
        out, back = atlas_plan.changed_kinds(self._atlas_first, self._atlas_pages)
        event = (self._atlas_goal, sorted(out), sorted(back))
        if self._atlas_assistant is None or not (out or back) or event == self._atlas_learned:
            return
        from . import assistant_qgis
        from .envirostyle.assistant.memory import record_atlas
        try:
            record_atlas(self._atlas_assistant.memory, self._atlas_goal, out, back)
            assistant_qgis.save_local(self._atlas_assistant)
            self._atlas_learned = event
        except OSError:
            pass            # a preference not remembered must not stop the export
