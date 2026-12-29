"""Studio navigation: the map in the middle, three steps, every tool under its own name.

Home and the steps share one frame: the tools of the step on top, what can be chosen in the column on
the left (with its options when asked for), the map on the right and one main button under it.
TOOLS is the single list of what can be done: the tool bar, the guide and "Chiedi" all read it.
"""
from datetime import date

from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QSizePolicy,
    QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

from .i18n import tr
from .icons import icon as ui_icon
from .map_stage import FlowLayout
from .ui_theme import ICONS, problem_style, qt_tokens

# key, name, description, Studio tab key
SECTIONS = (
    ('colors', 'Palette', 'Palette pronte, da una descrizione o da una foto.', 'palette'),
    ('symbols', 'Simboli', 'Punti, linee e poligoni con suggerimenti, libreria personale e pack.', 'symbol'),
    ('quality', 'Qualità dati', 'Valori mancanti ricostruiti e geometrie riparate in un clic, con backup.', 'quality'),
    ('publish', 'Atlante', 'La mappa in tavole A3 con strati e cubo spazio-tempo.', 'publish'),
    ('verify', 'Problemi', 'Contrasto, colori simili, dati e regole: ogni problema con la sua correzione.', 'doctor'),
    ('share', 'Web e condivisione', 'Pacchetto per GeoServer e mappe web, palette in QGIS e per i colleghi.', 'share'),
)
TAB_TO_SECTION = {tab: key for key, _n, _d, tab in SECTIONS}
TAB_TO_SECTION['auto'] = 'symbols'
STEPS = (
    ('style', 'Stile', 'Colori e simboli, con l’anteprima prima di applicare.', ('colors', 'symbols')),
    ('check', 'Controlla', 'I problemi della mappa e dei dati, ognuno con la sua correzione.', ('verify', 'quality')),
    ('publish', 'Pubblica', 'Atlante, legenda, pacchetto web e Publication Kit.', ('publish', 'share')),
)
STEP_OF = {key: step for step, _n, _d, keys in STEPS for key in keys}
DRAWER_SECTIONS = ('symbols', 'quality', 'share')       # the tool is the drawer: it cannot be closed

# key, step, name on the button, icon, tooltip, on the Home too
TOOLS = (
    ('palette', 'style', 'Palette', 'palette', SECTIONS[0][2], True),
    ('analysis', 'style', 'Analisi', 'wand-sparkles', 'L’assistente riconosce i layer e prepara densità, età, verde, mobilità e potenziale.', True),
    ('describe', 'style', 'Descrivi la mappa', 'message-square-text', 'Scrivi il tema e ricevi tre palette.', False),
    ('photo', 'style', 'Da foto', 'image-plus', 'I colori di una tua immagine diventano una palette.', False),
    ('symbols', 'style', 'Simboli', 'shapes', SECTIONS[1][2], True),
    ('areas', 'style', 'Aree confinanti', 'layout-grid', 'Due aree che si toccano non hanno mai lo stesso colore.', False),
    ('fibonacci', 'style', 'Fibonacci', 'shell', 'Colori distribuiti con l’angolo aureo.', False),
    ('editor', 'style', 'Crea palette', 'pencil', 'Una palette tua, con i colori del tuo ente.', False),
    ('verify', 'check', 'Problemi', 'list-checks', SECTIONS[4][2], True),
    ('quality', 'check', 'Qualità dati', 'database-zap', SECTIONS[2][2], True),
    ('rules', 'check', 'Regole dell’ente', 'shield-check',
     'Colori obbligatori, contrasto minimo e proporzioni: su questa mappa o su un’intera cartella.', False),
    ('borders', 'check', 'Controlla i confini', 'layout-grid',
     'Per layer poligonali a categorie: confronta solo le categorie che si toccano.', False),
    ('vision', 'check', 'Visione dei colori', 'eye',
     'L’anteprima come la vedrebbe chi ha protanopia, deuteranopia o tritanopia.', False),
    ('critic', 'check', 'Map Critic', 'star', 'Un parere sulla grafica: equilibrio, gerarchia, etichette.', False),
    ('passport', 'check', 'Accessibility Passport', 'file-text',
     'Report PDF su contrasto, contorni e aree confinanti. Controllo preliminare, non una certificazione.', False),
    ('atlas', 'publish', 'Atlante', 'layout-template', SECTIONS[3][2], True),
    ('legend', 'publish', 'Mappa e legenda', 'map', 'Una tavola con la mappa e la sua legenda, o la legenda da sola.', False),
    ('zoom', 'publish', 'Visibilità per zoom', 'zoom-in', 'Fino a quale scala mostrare ogni layer.', False),
    ('web', 'publish', 'Web e condivisione', 'globe', SECTIONS[5][2], True),
    ('kit', 'publish', 'Publication Kit', 'folder-down',
     'Controllo completo, tavola PDF e PNG con legenda, stili QML e SLD, pacchetto web e manifest.', False),
)
SECTION_TOOL = {'colors': 'palette', 'symbols': 'symbols', 'quality': 'quality', 'publish': 'atlas',
                'verify': 'verify', 'share': 'web'}


def ui_mode():
    return 'advanced'


DONATE_URL = 'https://paypal.me/alessiolerede'


def coffee_link():
    """A quiet thank-you link: a small cup and one line, opens PayPal in the browser.
    Never a pop-up or a reminder."""
    from qgis.PyQt.QtCore import QSize, Qt
    from qgis.PyQt.QtWidgets import QApplication, QToolButton
    from .tool_tiles import coffee_icon
    ink = '#E0A878' if QApplication.palette().window().color().lightness() < 128 else '#8A5A3B'     # readable on both themes
    link = QToolButton()
    link.setObjectName('CoffeeLink')
    link.setText(tr('Offrimi un caffè'))
    link.setIcon(coffee_icon(ink))
    link.setIconSize(QSize(18, 18))
    link.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    link.setAutoRaise(True)
    link.setCursor(Qt.CursorShape.PointingHandCursor)
    link.setStyleSheet('QToolButton#CoffeeLink { border: none; background: transparent; color: ' + ink + '; '
                       'padding: 2px 4px; } QToolButton#CoffeeLink:hover { text-decoration: underline; }')
    link.setToolTip(tr('EnviroStyle è gratuito. Se ti è utile puoi offrire un caffè, anche 1 €, '
                       'con PayPal: si apre nel browser.') + '\n' + DONATE_URL)
    link.clicked.connect(_open_donation)
    return link


def _open_donation(*_):
    from qgis.PyQt.QtCore import QUrl
    from qgis.PyQt.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl(DONATE_URL))


def _home_style(window):
    t = qt_tokens(window.iface.mainWindow() if getattr(window, 'iface', None) else window)      # as the rest of the window
    rules = """
    QFrame#InspirationCard {{ background: {base}; border: 1px solid {border}; border-radius: 10px; }}
    QFrame#InspirationCard QLabel {{ background: transparent; border: none; }}
    QLabel#InspirationEyebrow {{ color: {muted}; font-size: 11px; font-weight: 600; }}
    QLabel#InspirationName {{ color: {text}; font-size: 14px; font-weight: 600; }}
    QToolButton#InspirationLink {{ background: transparent; border: none; color: {link}; padding: 1px 0; font-size: 11px; }}
    QToolButton#InspirationLink:hover, QToolButton#InspirationLink:focus {{ text-decoration: underline; }}
    QPushButton#HintChip {{ background: {base}; color: {text}; border: 1px solid {accent}; border-radius: 13px; padding: 4px 11px; }}
    QPushButton#HintChip:hover {{ background: {hover}; }}
    QPushButton#LinkButton {{ border: none; background: transparent; color: {link}; font-weight: 600; text-align: left; padding: 2px; }}
    QPushButton#LinkButton:hover, QPushButton#LinkButton:focus {{ text-decoration: underline; }}
    QPushButton#StepChoice {{ background: transparent; color: {muted}; border: none; border-bottom: 2px solid transparent;
        border-radius: 0; padding: 5px 13px; font-size: 14px; font-weight: 600; }}
    QPushButton#StepChoice:hover {{ color: {text}; background: {hover}; }}
    QPushButton#StepChoice:checked {{ color: {text}; border-bottom-color: {accent}; }}
    QPushButton#StepChoice:focus {{ background: {hover}; }}
    QPushButton#ToolChoice {{ background: {base}; border: 1px solid {border}; padding: 5px 11px; font-weight: 500; }}
    QPushButton#ToolChoice:hover {{ background: {hover}; }}
    QPushButton#ToolChoice:checked {{ background: {selected}; border-color: {accent}; }}
    QPushButton#ToolChoice:focus {{ border-color: {accent}; }}
    QLineEdit#AskInput {{ border-radius: 15px; padding: 5px 13px; }}
    QPushButton#AssistantFresh {{ background: {selected}; border-color: {accent}; font-weight: 600; border-radius: 15px; padding: 4px 13px; }}
    QPushButton#AssistantOn {{ border-color: {accent}; border-radius: 15px; padding: 4px 13px; }}
    QPushButton#AssistantOff {{ color: {muted}; border-radius: 15px; padding: 4px 13px; }}
    QLabel#AssistantNew {{ color: {link}; font-size: 11px; font-weight: 700; }}
    QLineEdit#AskInput:focus {{ border-color: {accent}; }}
    QLabel#StageCaption {{ background: rgba(20, 30, 34, 205); color: #FFFFFF; border-radius: 6px; padding: 3px 9px; font-weight: 600; }}
    QFrame#LayerCard {{ background: {base}; border: 1px solid {border}; border-radius: 10px; }}
    QFrame#LayerCard QWidget#CardPage, QFrame#LayerCard QScrollArea#CardScroll,
    QFrame#LayerCard QScrollArea#CardScroll > QWidget > QWidget {{ background: {base}; }}
    QPushButton#CardHead {{ border: none; background: transparent; text-align: left; font-weight: 600; padding: 2px; }}
    QPushButton#LayerRow {{ border: none; background: transparent; text-align: left; padding: 3px 5px; border-radius: 6px; font-weight: 400; }}
    QPushButton#LayerRow:hover, QPushButton#LayerRow:focus {{ background: {hover}; }}
    QPushButton#LayerRow:checked {{ background: {selected}; font-weight: 600; }}
    QToolButton#LayerEye {{ border: none; background: transparent; padding: 3px; border-radius: 6px; }}
    QToolButton#LayerEye:hover, QToolButton#LayerEye:focus {{ background: {hover}; }}
    QToolButton#ColourChip {{ border: 1px solid {muted}; border-radius: 15px; }}
    QToolButton#ColourChip:checked, QToolButton#ColourChip:focus {{ border: 3px solid {accent}; }}
    QPushButton#CardAction {{ padding: 3px 10px; }}
    QPushButton#CardAction:checked {{ background: {selected}; border-color: {accent}; }}
    QToolButton#MapPin {{ background: #B3261E; color: #FFFFFF; border: 2px solid #FFFFFF; border-radius: 13px; font-weight: 700; }}
    QToolButton#MapPin:hover, QToolButton#MapPin:focus {{ background: #7A1510; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
    QScrollBar::handle {{ background: {disabled}; border-radius: 4px; min-width: 36px; min-height: 36px; margin: 1px; }}
    QScrollBar::handle:hover {{ background: {muted}; }}
    QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ width: 0; height: 0; background: transparent; }}
    QListWidget#StripList {{ background: transparent; border: none; }}
    QListWidget#StripList::item {{ border: 2px solid transparent; border-radius: 8px; color: {text}; padding: 2px; }}
    QListWidget#StripList::item:hover {{ background: {hover}; }}
    QListWidget#StripList::item:selected {{ background: {selected}; border-color: {accent}; color: {text}; }}
    QListWidget#StripList::indicator {{ width: 15px; height: 15px; border: 1px solid {muted}; border-radius: 4px; background: {base}; }}
    QListWidget#StripList::indicator:checked {{ background: {accent}; border-color: {accent}; image: url("%ICONS%/check-light.svg"); }}
    QScrollArea#HomeStrip, QScrollArea#HomeStrip > QWidget > QWidget {{ background: transparent; border: none; }}
    QFrame#GuidePanel {{ background: {base}; border: 1px solid {border}; border-radius: 10px; }}
    QFrame#GuidePanel QScrollArea, QFrame#GuidePanel QScrollArea > QWidget > QWidget {{ background: {base}; }}
    QLabel#GuideTitle {{ font-size: 15px; font-weight: 600; }}
    QPushButton#GuideRow {{ border: none; background: transparent; text-align: left; padding: 6px 7px; border-radius: 7px; font-weight: 500; }}
    QPushButton#GuideRow:hover, QPushButton#GuideRow:focus {{ background: {hover}; }}
    QFrame#Proposal {{ background: {selected}; border: 1px solid {accent}; border-radius: 10px; }}
    """.format(**t).replace('%ICONS%', ICONS)
    prefix = '#EnviroStyleStudioDialog_v121 '
    out = []
    for block in rules.split('}'):
        if '{' in block:
            names, body = block.split('{', 1)
            out.append(', '.join(prefix + name.strip() for name in names.split(',')) + ' {' + body + '}')
    return '\n'.join(out) + problem_style(t)


def disclosure(text, panel, owner=None, opened=False):
    """A quiet toggle that shows or hides ``panel``: secondary options stay one click away."""
    from .icons import icon
    button = QPushButton(text)
    button.setObjectName('LinkButton')
    button.setCheckable(True)
    button.setChecked(opened)

    def sync(on):
        panel.setVisible(on)
        button.setIcon(icon('chevron-down' if on else 'chevron-right', owner))
    button.toggled.connect(sync)
    sync(opened)
    return button


def fit_grid(grid, widgets, max_cols, budget=400):
    """Lay widgets out in as many columns (up to max_cols) as fit in budget px.

    Buttons and check boxes never wrap their text, so longer translations or
    wider fonts get fewer columns instead of widening the Studio's left column.
    """
    widths = [w.sizeHint().width() for w in widgets]
    gap = grid.horizontalSpacing() if grid.horizontalSpacing() >= 0 else 6

    def layout(n):
        # a lone last widget spans the whole row, so it does not widen a column
        lone = n > 1 and len(widths) % n == 1
        body = widths[:-1] if lone else widths
        # a grid column is as wide as its widest cell
        cols = [max(body[c::n], default=0) for c in range(n)]
        return lone, sum(cols) + gap * (n - 1) <= budget and (not lone or widths[-1] <= budget)

    cols, lone = 1, False
    for n in range(max_cols, 0, -1):
        lone, fits = layout(n)
        if fits:
            cols = n
            break
    for i, w in enumerate(widgets):
        if lone and i == len(widgets) - 1:
            grid.addWidget(w, i // cols, 0, 1, cols)
        else:
            grid.addWidget(w, i // cols, i % cols)
    return cols


class NavigationMixin:
    # ------------------------------------------------------------ tools
    def _make_tools(self):
        """One button per tool; the sources of the palettes are three of them."""
        self._at_home = True
        self._drawer_open = False
        self._zoom_panel = False
        self._frame = None
        self._focused = None        # the layer the preview is zoomed on (layer_card.py)
        self._applied_key = None
        self.tool_buttons = {}
        for key, _step, name, picture, tip, _home in TOOLS:
            button = QPushButton(tr(name).replace('&', '&&'))       # '&' is not a shortcut
            button.setObjectName('ToolChoice')
            button.setCheckable(True)
            button.setIcon(ui_icon(picture, self))
            button.setToolTip(tr(tip))
            button.setAccessibleName(tr(name))
            button.setMinimumHeight(34)
            button.clicked.connect(lambda _on=False, k=key: self._use_tool(k))
            self.tool_buttons[key] = button
        self.source_buttons = {key: self.tool_buttons[key] for key in ('describe', 'palette', 'photo', 'analysis')}

    def _use_tool(self, key):
        self._leave_proposal()
        actions = {'areas': self._tool_areas, 'fibonacci': self._open_fibonacci, 'editor': lambda: self._open_editor(None),
                   'rules': self._open_style_rules, 'vision': self._vision_check, 'critic': self._tool_critic,
                   'passport': self._export_passport, 'kit': self._publication_kit, 'borders': self._tool_borders}
        if key in actions:
            actions[key]()
        elif key in self.source_buttons:
            self._go_section('colors')
            if key != self._source:
                self._set_source(key)
        elif key in ('atlas', 'legend', 'zoom'):
            self._go_section('publish')
            if key == 'zoom':
                self._zoom_panel = self._drawer_open = True
            elif key == 'atlas':
                self.legend_position.setCurrentIndex(self.legend_position.findData('atlas'))
            else:
                self._legend_choose()
        else:
            self._go_section({tool: section for section, tool in SECTION_TOOL.items()}[key])
        self._sync_section_buttons()

    def _tool_areas(self):
        """Neighbouring areas, already set on a layer of polygons that may take new colours."""
        from qgis.core import Qgis, QgsSingleSymbolRenderer, QgsVectorLayer
        from .adjacency_qgis import layer_nature
        from .envirostyle.context_scope import semantic_role
        polygons = [lyr for lyr in self.iface.mapCanvas().layers() if isinstance(lyr, QgsVectorLayer)
                    and lyr.isValid() and lyr.geometryType() == Qgis.GeometryType.Polygon and lyr.featureCount() > 1]
        active = self.selected_layer() or self.iface.activeLayer()
        # plain layers first: where categories have a meaning of their own, new colours would hide it
        polygons.sort(key=lambda lyr: (not isinstance(lyr.renderer(), QgsSingleSymbolRenderer), layer_nature(lyr)['nature'] != 'qualitative', lyr is not active,
                                       semantic_role(lyr.name()) is not None, -lyr.featureCount()))
        if not polygons:
            self.status.setText(tr('Nessun layer di poligoni visibile nella mappa.'))
            return
        self._go_section('colors', layer_id=polygons[0].id())
        if self.area_btn.isEnabled():
            self.area_btn.setChecked(True)

    def _tool_borders(self):
        self._go_section('verify')
        self._verify_timer.stop()
        self._run_adjacency_check()
        self._sync_section_buttons()

    # ------------------------------------------------------------ build
    def _build_navigation(self, layout):
        self._hint_quality = None
        self.section_buttons = {key: self.tool_buttons[tool] for key, tool in SECTION_TOOL.items()}
        self.step_buttons = {}

        def choice(text, tip, target):
            button = QPushButton(text)
            button.setCheckable(True)
            button.setObjectName('StepChoice')
            button.setMinimumHeight(34)
            button.setToolTip(tip)
            button.clicked.connect(lambda _=False: (self._leave_proposal(), self._go_section(target)))
            return button
        bar = QWidget()
        row = QHBoxLayout(bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        home = self.section_buttons['home'] = choice(tr('Home'), tr('Da dove cominciare'), 'home')
        row.addWidget(home)
        for n, (step, name, description, keys) in enumerate(STEPS, 1):
            button = self.step_buttons[step] = choice(f'{n}  {tr(name)}', tr(description), keys[0])
            row.addWidget(button)
        self.section_bar = bar
        self.header_layout.insertWidget(1, bar)
        self.ask_input = QLineEdit()
        self.ask_input.setObjectName('AskInput')
        self.ask_input.setPlaceholderText(tr('Chiedi: «come esporto la legenda?», «strade più visibili»…'))
        self.ask_input.setAccessibleName(tr('Chiedi a EnviroStyle'))
        self.ask_input.setMinimumWidth(110)
        self.ask_input.setMinimumHeight(32)
        self.ask_input.returnPressed.connect(self._ask)
        self.header_layout.insertWidget(2, self._build_assistant_button())
        self.header_layout.insertWidget(3, self.ask_input, 1)
        self.guide_btn = QPushButton(tr('Guida'))
        self.guide_btn.setCheckable(True)
        self.guide_btn.setIcon(ui_icon('circle-help', self))
        self.guide_btn.setToolTip(tr('Tutti gli strumenti spiegati, con immagini'))
        self.guide_btn.setAccessibleName(tr('Guida'))
        self.guide_btn.clicked.connect(lambda _on=False: self._toggle_guide())
        self.header_layout.insertWidget(4, self.guide_btn)

        self.tool_bar = QWidget()
        flow = FlowLayout(self.tool_bar)
        for button in self.tool_buttons.values():
            flow.addWidget(button)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        policy.setHeightForWidth(True)
        self.tool_bar.setSizePolicy(policy)
        layout.addWidget(self.tool_bar)

        hints = QWidget()
        hint_row = FlowLayout(hints)
        self.hint_title = QLabel('')
        self.hint_title.setObjectName('Muted')
        hint_row.addWidget(self.hint_title)
        self.hint_chips = []
        for _ in range(2):
            chip = QPushButton('')
            chip.setObjectName('HintChip')
            chip.setVisible(False)
            hint_row.addWidget(chip)
            self.hint_chips.append(chip)
        hints.setVisible(False)
        self.suggestion_bar = hints
        self._hints_found = [None, None]
        self.left_layout.insertWidget(1, hints)

        body = QHBoxLayout()
        body.setSpacing(10)
        body.addWidget(self.workspace, 1)
        body.addWidget(self._build_guide_panel())
        layout.addLayout(body, 1)
        self._build_strips()
        self._build_footer()
        self.tabs.currentChanged.connect(self._sync_section_buttons)
        self._hint_timer = QTimer(self)
        self._hint_timer.setSingleShot(True)
        self._hint_timer.setInterval(300)
        self._hint_timer.timeout.connect(self._refresh_hints)
        self._inspiration_timer = QTimer(self)
        self._inspiration_timer.setInterval(60_000)
        self._inspiration_timer.timeout.connect(self._maybe_refresh_inspiration)
        self._inspiration_timer.start()
        self._smart_timer = QTimer(self)
        self._smart_timer.setSingleShot(True)
        self._smart_timer.setInterval(400)
        self._smart_timer.timeout.connect(self._refresh_smart_summary)
        self._sync_section_buttons()

    def _build_strips(self):
        """The cards of each step, in the column on the left: palettes, problems, sheets."""
        self.strip = QStackedWidget()
        self.strips = {'home': self._build_home_strip(), 'colors': self._palette_strip,
                       'verify': self._verify_strip, 'publish': self._publish_strip}
        for page in self.strips.values():
            self.strip.addWidget(page)
        self.left_layout.insertWidget(2, self.strip, 2)

    def _build_footer(self):
        """Under the map, always in the same corner: the one main button of the step."""
        go = QWidget()
        box = QHBoxLayout(go)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)
        from .feedback_ui import ThanksRow
        self.thanks_row = ThanksRow(self)
        box.addWidget(self.thanks_row)
        box.addStretch(1)
        self.undo_btn = QPushButton(tr('Ripristina stile'))
        self.undo_btn.setEnabled(False)
        self.apply_btn = QPushButton(tr('Applica al layer'))
        self.apply_btn.setObjectName('ApplyCTA')
        self.apply_btn.setEnabled(False)
        self.next_btn = QPushButton('')              # where to go when this step is done
        self.next_btn.clicked.connect(lambda _on=False: (self._leave_proposal(), self._go_section(self._next_section)))
        for button in (self.undo_btn, self.next_btn, self.apply_btn, self.legend_save_btn):
            box.addWidget(button)
        for button in (self.apply_btn, self.legend_save_btn):
            button.setMinimumHeight(42)
            button.setMinimumWidth(170)
        self.go_area = go
        self.preview_layout.addWidget(go)

    def _build_home_strip(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(4, 6, 8, 4)
        box.setSpacing(8)
        box.addWidget(self._build_assistant_card())
        title = QLabel(tr('Questa è la tua mappa: miglioriamola'))
        title.setObjectName('BigHeading')
        self.smart_context, self.smart_summary, self.home_note = QLabel(''), QLabel(''), QLabel('')
        self.smart_context.setObjectName('Muted')
        for label in (title, self.smart_context, self.smart_summary, self.home_note):
            label.setWordWrap(True)
            box.addWidget(label)
        self.home_note.hide()
        self.smart_cta = QPushButton(tr('Inizia dai colori consigliati'))
        self.smart_cta.setObjectName('PrimaryButton')
        self.smart_cta.setMinimumHeight(46)
        self.smart_cta.clicked.connect(lambda _on=False: self._improve())
        box.addSpacing(4)
        box.addWidget(self.smart_cta)
        self.sample_link = QPushButton(tr('Non hai dati? Apri la mappa di esempio'))
        self.sample_link.setIcon(ui_icon('play', self))
        self.sample_link.setObjectName('LinkButton')
        self.sample_link.clicked.connect(self._open_sample)
        box.addWidget(self.sample_link, 0, Qt.AlignmentFlag.AlignLeft)
        box.addSpacing(10)
        self.inspiration_cards = {kind: self._make_inspiration_card(kind) for kind in ('year', 'day')}
        for card in self.inspiration_cards.values():
            box.addWidget(card)
        from .feedback_ui import feedback_card
        self.feedback_card = feedback_card(self)
        box.addWidget(self.feedback_card)
        box.addStretch(1)
        self._refresh_inspiration_cards()
        scroll = QScrollArea()
        scroll.setObjectName('HomeStrip')
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        return scroll

    # ------------------------------------------------------------ Home summary
    def _home_plan(self):
        """The Smart plan for the map as it is; read again only when its layers change."""
        from .smart_workflow_qgis import SmartWorkflow
        if getattr(self, '_home_workflow', None) is None:
            self._home_workflow = SmartWorkflow(self.iface.mapCanvas(), getattr(self, '_makeover_transaction', None))
        return self._home_workflow.analyse_if_changed()

    def _refresh_smart_summary(self):
        """Home context: what the map contains and what EnviroStyle would do (read-only)."""
        try:
            from .envirostyle.map_goals import goal
            from .envirostyle.smart_workflow import summary_line
            plan = self._home_plan()
        except Exception:   # noqa: BLE001 - a summary must never break the Home
            self.smart_context.setText('')
            self.smart_summary.setText('')
            return
        self._sync_assistant()
        n = len(self._home_workflow.layers)
        self.smart_cta.setEnabled(bool(n))
        if not n:
            self.smart_context.setText(tr('Nessun layer nella mappa: apri un progetto o la mappa di esempio.'))
            self.smart_summary.setText('')
            return
        self.smart_context.setText(tr('La tua mappa: {n} layer. Obiettivo: {goal}').format(
            n=n, goal=tr(goal(plan['goal'])['label'])) + ' · ' + tr('Palette') + ': ' + plan['preset']['name'])
        self.smart_summary.setText(summary_line(plan, tr))

    def _improve(self):
        """The proposal EnviroStyle would choose, seen on the map next to the original."""
        self._before_improve = self._snapshot()
        try:
            preset = self._home_plan()['preset']
        except Exception as exc:   # noqa: BLE001
            self.status.setText(tr('Impossibile creare le anteprime: ') + str(exc))
            return
        self._recommended = preset
        self._clear_auto_keep()
        self._sector = 'all'
        self._sync_sector()
        self._go_section('colors')
        self._set_source('palette')
        self.pal_list.setCurrentRow(0)
        self.pal_list.scrollToItem(self.pal_list.item(0))

    def _make_inspiration_card(self, kind):
        frame = QFrame()
        frame.setObjectName('InspirationCard')
        outer = QHBoxLayout(frame)
        outer.setContentsMargins(11, 10, 11, 10)
        outer.setSpacing(11)
        large = QLabel()
        large.setFixedSize(46, 78)
        large.setAccessibleName(tr('Campione cromatico'))
        outer.addWidget(large, 0, Qt.AlignmentFlag.AlignTop)
        right = QVBoxLayout()
        right.setSpacing(4)
        eyebrow = QLabel(tr('Colore dell’anno 2027') if kind == 'year' else tr('Colore del giorno'))
        eyebrow.setObjectName('InspirationEyebrow')
        right.addWidget(eyebrow)
        name = QLabel()
        name.setObjectName('InspirationName')
        name.setWordWrap(True)
        right.addWidget(name)
        swatches = QHBoxLayout()
        swatches.setSpacing(3)
        minis = []
        for _ in range(6):
            chip = QLabel()
            chip.setFixedSize(20, 12)
            minis.append(chip)
            swatches.addWidget(chip)
        swatches.addStretch(1)
        right.addLayout(swatches)
        preview = QPushButton(tr('Esplora 3 palette'))
        preview.setObjectName('CardAction')
        preview.setToolTip(tr('Apri tre proposte con anteprima, senza cambiare la mappa.'))
        preview.clicked.connect(lambda _=False, k=kind: self._preview_inspiration(k))
        right.addWidget(preview)
        if kind == 'year':
            source = QToolButton()
            source.setObjectName('InspirationLink')
            source.setText(tr('Fonte: Pantone ↗'))
            source.setToolTip(tr('Vai alla pagina ufficiale Pantone (browser esterno).'))
            source.clicked.connect(self._open_pantone_source)
            right.addWidget(source)
        right.addStretch(1)
        outer.addLayout(right, 1)
        if not hasattr(self, '_inspiration_controls'):
            self._inspiration_controls = {}
        self._inspiration_controls[kind] = {'frame': frame, 'swatch': large, 'name': name, 'minis': minis}
        return frame

    def _refresh_inspiration_cards(self):
        """Re-read the local day when Home opens, with no network or data writes."""
        if not hasattr(self, '_inspiration_controls'):
            return
        from .envirostyle.color_inspiration import (
            YEAR_CODE, YEAR_HEX, YEAR_NAME, daily_color, daily_palettes, year_palettes,
        )
        daily = daily_color(date.today())
        entries = {
            'year': (YEAR_NAME, YEAR_HEX,
                     YEAR_CODE + ' · ' + YEAR_HEX + ' · ' + tr('HEX indicativo, non certificato'),
                     year_palettes()[0]['colors']),
            'day': (tr(daily['name']), daily['hex'],
                    daily['date'] + ' · ' + daily['hex'] + ' · ' + tr('Nuovo ogni giorno, anche offline'),
                    daily_palettes(date.today())[0]['colors']),
        }
        from .envirostyle.tokens import ROLE_LABELS
        for kind, (name, hx, details, roles) in entries.items():
            control = self._inspiration_controls[kind]
            control['name'].setText(name)
            control['frame'].setToolTip(details)
            control['swatch'].setStyleSheet(
                'background:' + hx + '; border:1px solid #6F777B; border-radius:11px;')
            control['swatch'].setToolTip(hx)
            for chip, (role, colour) in zip(control['minis'], roles.items()):
                chip.setStyleSheet('background:' + colour + '; border:1px solid #89999B;'
                                   ' border-radius:3px;')
                chip.setToolTip(tr(ROLE_LABELS[role]) + ': ' + colour)
        self._home_inspiration_date = daily['date']

    def _maybe_refresh_inspiration(self):
        if getattr(self, '_home_inspiration_date', None) != date.today().isoformat():
            self._refresh_inspiration_cards()

    def _preview_inspiration(self, kind):
        """Only updates Studio candidates and its safe preview; never applies."""
        self._show_inspiration(kind)

    def _open_pantone_source(self, *_):
        from qgis.PyQt.QtCore import QUrl
        from qgis.PyQt.QtGui import QDesktopServices
        from .envirostyle.color_inspiration import YEAR_SOURCE
        QDesktopServices.openUrl(QUrl(YEAR_SOURCE))

    def _paint_home_note(self):
        """The Home says when the selected layer has data to repair."""
        from .layer_hints import problem_count
        layer = self.selected_layer() if hasattr(self, 'layer_choice') else None
        n = problem_count(self._hint_quality) if self._hint_quality and layer is not None else 0
        self.home_note.setText('⚠ ' + tr('{n} da sistemare in «{name}»').format(n=n, name=layer.name()) if n else '')
        self.home_note.setVisible(bool(n))

    # ------------------------------------------------------------ sections
    def _go_tab(self, tab):
        self._go_section(TAB_TO_SECTION[tab])

    def _go_section(self, key, layer_id=None):
        """Open a section. Colours work on the whole map unless ``layer_id`` opens the drawer on one layer."""
        tour = getattr(self, '_tour', None)
        if tour is not None and not getattr(tour, 'guided', False) and key != self.current_section():
            tour.finish()           # whoever moves on by themselves must not find it over the new page
        self._at_home = key == 'home'
        self._zoom_panel = False
        self._drawer_open = key in DRAWER_SECTIONS
        if key != 'colors' and self._focused is not None:
            self._focus_layer(None)
            self.layer_card.open(None)
        if key == 'home':
            self._maybe_refresh_inspiration()
            self.smart_cta.setFocus()
        else:
            tab = next(t for k, _n, _d, t in SECTIONS if k == key)
            self.tabs.setCurrentWidget(getattr(self, f'_{tab}_widget'))
            self.step_buttons[STEP_OF[key]].setFocus()      # not on whatever control comes first
        if layer_id is not None:
            at = self.layer_choice.findData(layer_id)
            if at >= 0:
                self.layer_choice.setCurrentIndex(at)
        elif key == 'colors' and self._scope != 'map':
            self._set_scope('map')
        self._mode_changed()
        self._sync_section_buttons()

    def _toggle_drawer(self, opened=None):
        """The options of a step, closed until asked. A sheet has its own in sight: its drawer is the visibility by zoom."""
        opened = not self._drawer_open if opened is None else opened
        self._drawer_open, self._zoom_panel = opened, opened and self.current_section() == 'publish'
        if not opened and self.current_section() == 'colors' and self._scope != 'map':
            self._set_scope('map')
        self._sync_section_buttons()

    def current_section(self):
        if self._at_home:
            return 'home'
        return TAB_TO_SECTION.get(self._tab_key(), 'colors')

    def _sync_section_buttons(self, *_):
        if not hasattr(self, 'go_area'):
            return
        current = self.current_section()
        step = STEP_OF.get(current)
        position = self.legend_position.currentData()
        source = {'inspiration': 'palette'}.get(self._source, self._source)
        areas = self._scope == 'layer' and self.area_btn.isChecked()
        checked = {'verify': self._verify_mode, 'colors': 'areas' if areas else source, 'publish': 'zoom' if self._zoom_panel else
                   'atlas' if position == 'atlas' else 'legend'}.get(current, SECTION_TOOL.get(current))
        for key, tool_step, _n, _i, _t, home in TOOLS:
            button = self.tool_buttons[key]
            button.setVisible(home if current == 'home' else tool_step == step)
            button.setChecked(key == checked)
        self.tool_bar.updateGeometry()
        self.section_buttons['home'].setChecked(current == 'home')
        for key, button in self.step_buttons.items():
            button.setChecked(key == step)
        strip = self.strips.get(current)
        self.strip.setVisible(strip is not None and not self._zoom_panel)      # the table takes the whole column
        if strip is not None:
            self.strip.setCurrentWidget(strip)
        titles = {'colors': tr('Opzioni dei colori'), 'publish': tr('Visibilità per zoom')}
        self.drawer_title.setText(titles.get(current) or tr(dict((k, n) for k, n, *_ in SECTIONS).get(current, '')))
        self.drawer_close.setVisible(current not in DRAWER_SECTIONS)
        self.controls_scroll.setVisible(self._drawer_open)
        self.controls_scroll.setMaximumHeight(210 if current == 'colors' else 16777215)   # five boxes: the cards keep the room
        frame = (current in DRAWER_SECTIONS, self.width() < 970)
        if frame != self._frame:                # only then: a splitter moved by hand stays where it was put
            self._frame = frame
            self._adapt_workspace()
        self.zoom_page.setVisible(self._zoom_panel)
        self.pal_options_toggle.setChecked(self._drawer_open and not self._zoom_panel)
        self._sync_layer_selector()
        # a page is as large as itself: the hidden ones must not add empty scrolling, nor widen the column
        for i in range(self.tabs.count()):
            page = self.tabs.widget(i)
            policy = page.sizePolicy()
            kept = QSizePolicy.Policy.Preferred if page is self.tabs.currentWidget() else QSizePolicy.Policy.Ignored
            policy.setVerticalPolicy(kept)
            policy.setHorizontalPolicy(kept)
            page.setSizePolicy(policy)
        self.tabs.updateGeometry()
        self.controls_scroll.verticalScrollBar().setValue(0)
        self.layer_card.setVisible(current in ('home', 'verify') or (current == 'colors' and self._scope == 'map'))
        order = [step for step, *_ in STEPS]
        at = order.index(step) + 1 if step else len(order)
        self._has_next = at < len(order)
        if self._has_next:
            _key, name, _d, keys = STEPS[at]
            self._next_section = keys[0]
            self.next_btn.setText(tr('Poi') + f': {at + 1}  {tr(name)}  ›')
        self._sync_hint_bar()
        self._sync_go()
        if current == 'home':
            self._smart_timer.start()

    def _sync_go(self):
        """One main button: the action of the step or, when nothing is left to do, the next step."""
        if not hasattr(self, 'go_area'):
            return
        current = self.current_section()
        works = current in ('colors', 'symbols', 'quality', 'verify')
        done = (current == 'colors' and self._applied_key is not None and self._applied_key == self._map_key()) or (
            current == 'verify' and self._readiness is not None and not self.doctor_list.fixable())
        self.legend_save_btn.setVisible(current == 'publish')
        self.thanks_row.leave(current)
        self.apply_btn.setVisible(works and not done)
        self.undo_btn.setVisible(works or (current == 'home' and self.undo_btn.isEnabled()))
        self.next_btn.setVisible(works and self._has_next)
        name = 'PrimaryButton' if done else 'LinkButton'
        if self.next_btn.objectName() != name:
            self.next_btn.setObjectName(name)
            self.next_btn.setMinimumHeight(42 if done else 0)
            self.next_btn.style().unpolish(self.next_btn)
            self.next_btn.style().polish(self.next_btn)

    def _sync_hint_bar(self):
        """Hints only where one layer is styled, and never one that leads to the page already open."""
        current, shown = self.current_section(), False
        for chip, hint in zip(self.hint_chips, self._hints_found):
            useful = hint is not None and hint[1] in ('colors', 'symbols', 'quality') and (
                hint[1] != current or bool(hint[2]))
            chip.setVisible(useful)
            shown = shown or useful
        self.suggestion_bar.setVisible(shown and self._scope == 'layer' and current in ('colors', 'symbols'))

    def _open_sample(self):
        callback = getattr(self, 'on_sample_project', None)
        if callable(callback):
            callback()

    # ------------------------------------------------------------ hints and badges
    def _schedule_hints(self):
        if hasattr(self, '_hint_timer'):
            self._hint_timer.start()

    def _refresh_hints(self):
        from .layer_hints import layer_hints, problem_count, quick_quality
        layer = self.selected_layer()
        try:
            quality = quick_quality(layer)
            hints = layer_hints(layer, quality)
        except Exception:   # hints must never break the Studio
            quality, hints = None, []
        self._hint_quality = quality
        n = problem_count(quality) if quality else 0
        name = tr('Qualità dati')
        self.section_buttons['quality'].setText(name + ('  ' + str(n) if n else ''))
        step, short = next((i, name) for i, (key, name, *_r) in enumerate(STEPS, 1) if key == 'check')
        self.step_buttons['check'].setText(f'{step}  {tr(short)}' + (f'  ({n})' if n else ''))
        self.section_buttons['quality'].setToolTip(
            tr('{n} problemi nel layer selezionato').format(n=n) if n else
            tr(SECTIONS[2][2]))
        self._paint_home_note()
        self.hint_title.setText(tr('Per «{name}»:').format(name=layer.name()) if layer is not None and hints else '')
        for chip, hint in zip(self.hint_chips, hints + [None] * 2):
            try:
                chip.clicked.disconnect()
            except (TypeError, RuntimeError):
                pass
            if hint is None:
                continue
            text, section, action = hint
            chip.setText(text)
            chip.clicked.connect(lambda _=False, s=section, a=action: self._follow_hint(s, a))
        self._hints_found = (hints + [None] * 2)[:2]
        self._sync_hint_bar()

    def _follow_hint(self, section, action):
        self._verify_go(section, self.layer_choice.currentData(), adjacency=action == 'adjacency')

    # ------------------------------------------------------------ publishing
    def _build_publish_tab(self):
        self._publish_widget = self._build_legend_section()
        self.tabs.addTab(self._publish_widget, tr('Atlante'))

    def _build_share_tab(self):
        """Every export under its own name, in two groups."""
        widget = QWidget()
        v = QVBoxLayout(widget)
        v.setContentsMargins(4, 8, 4, 6)
        v.setSpacing(6)
        self.share_buttons = []
        for title, items in (
                (tr('Per il web'), (
                    (tr('Pacchetto web (GeoServer, Leaflet, OpenLayers, MapLibre)'), self._legend_export_web),
                    (tr('Design token per il web (JSON, CSS, SLD, MapLibre, GPL)'), self._export_tokens),
                    (tr('Stili QML per ruolo'), self._export_qml),
                    (tr('Controlla uno stile già pubblicato'), self._check_drift))),
                (tr('Palette in QGIS e nel team'), (
                    (tr('Installa in QGIS'), lambda: self._install_palettes(all_in_collection=False)),
                    (tr('Installa tutte quelle filtrate'), lambda: self._install_palettes(all_in_collection=True)),
                    (tr('Repository per il team'), self._export_resource_sharing),
                    (tr('File di stile QGIS (.xml)'), self._export_style_xml),
                    (tr('Rimuovi le palette EnviroStyle da QGIS'), self._uninstall_palettes)))):
            heading = QLabel(title)
            heading.setObjectName('SectionLabel')
            v.addWidget(heading)
            for text, callback in items:
                button = QPushButton(text)
                button.setObjectName('ToolChoice')
                button.setStyleSheet('text-align: left;')
                button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
                button.setMinimumHeight(34)
                button.setToolTip(text)
                button.clicked.connect(lambda _on=False, run=callback: run())
                v.addWidget(button)
                self.share_buttons.append(button)
            v.addSpacing(6)
        v.addStretch(1)
        self._share_widget = widget
        self.tabs.addTab(self._share_widget, tr('Web e condivisione'))

    def _publication_kit(self, *_):
        """Readiness Check first (warns, never blocks), then one folder with everything."""
        from qgis.PyQt.QtWidgets import QFileDialog, QMessageBox
        from .envirostyle import __version__
        from .legend_export_qgis import collect_visible_layers
        from .publication_kit_qgis import export_kit
        report = self._readiness_check()
        if report['status'] == 'blocking':
            answer = QMessageBox.question(
                self, tr('Publication Kit'),
                tr('Il controllo ha trovato {n} punti bloccanti. Esportare comunque?').format(n=report['counts']['blocking']),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                self._go_section('verify')
                return
        parent = QFileDialog.getExistingDirectory(self, tr('Publication Kit: scegli dove salvare'))
        if not parent:
            return
        layers = collect_visible_layers(self.iface.mapCanvas())
        try:
            chosen = self.legend_position.currentData()
            layout = self._legend_build('right' if chosen == 'atlas' else None)
        except Exception:   # the kit still carries styles and web files
            layout = None
        try:
            atlas = self._prepared(self._legend_build('atlas'))
        except Exception:   # noqa: BLE001 - the same: a kit without the atlas is still a kit
            atlas = None
        title = self.legend_title.text().strip() if hasattr(self, 'legend_title') else ''
        change, change_html = None, ''
        workflow = getattr(self, '_home_workflow', None)
        if workflow is not None and workflow.last_report is not None:     # restyled in this session
            from .envirostyle.change_report import report_html
            change = workflow.last_report
            change_html = report_html(change, tr)
        manifest = export_kit(parent, layout, layers, title=title or self._legend_default_title(),
                              readiness=report, version=__version__, change_report=change,
                              change_report_html=change_html, atlas=atlas)
        text = tr('Publication Kit salvato in {folder}').format(folder=manifest['folder'])
        if manifest['errors']:
            QMessageBox.warning(self, tr('Publication Kit'), text + '\n\n' + '\n'.join(manifest['errors']))
        else:
            self.thanks_row.ask()
        self.status.setText(text)
        return manifest
