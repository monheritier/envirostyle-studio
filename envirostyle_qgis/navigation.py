"""Studio navigation: a Home with one "Auto Improve My Map" action (Smart mode)
or every tool (Advanced mode), a section bar, layer hints with badges, and
action pages for Legend / Web & sharing / Check.

Every feature stays reachable: in Smart mode the Advanced tools are one
click away on the Home, and the section bar appears outside the Home.
"""
import textwrap
from datetime import date

from qgis.PyQt.QtCore import QSize, Qt, QTimer
from qgis.PyQt.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy,
    QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

from qgis.PyQt.QtCore import QSettings

from .i18n import tr
from .tool_tiles import badge_icon, eye_icon, more_tool_icon, palette_icon, qgis_icon
from .ui_theme import qt_tokens

# key, short name (section bar), card title, card description, Studio tab key
SECTIONS = (
    ('colors', 'Colori', 'Dai colore alla mappa',
     'Palette pronte, da una descrizione o da una foto. Prima/Dopo e annulla.', 'palette'),
    ('symbols', 'Simboli', 'Scegli i simboli',
     'Punti, linee e poligoni con suggerimenti, libreria personale e pack.', 'symbol'),
    ('quality', 'Qualità dati', 'Ripara i dati',
     'Valori mancanti ricostruiti e geometrie riparate in un clic, con backup.', 'quality'),
    ('publish', 'Legenda', 'Mappa e legenda',
     'La mappa con la sua legenda: salvala, copiala o aprila come tavola. Visibilità per zoom.', 'publish'),
    ('verify', 'Verifica', 'Verifica la mappa',
     'Accessibilità, visione dei colori, aree confinanti e controllo della mappa.', 'doctor'),
    ('share', 'Web e condivisione', 'Web e condivisione',
     'Pacchetto per GeoServer e mappe web, palette in QGIS e per i colleghi.', 'share'),
)
TAB_TO_SECTION = {tab: key for key, _s, _t, _d, tab in SECTIONS}
TAB_TO_SECTION['auto'] = 'symbols'

# 1.1: Smart is the main experience; Advanced shows every 1.0.9 tool on the Home
MODE_KEY = 'ui_mode'
MODES = ('smart', 'advanced')


def ui_mode():
    value = str(QSettings('EnviroStyle', 'Studio').value(MODE_KEY, 'smart') or 'smart')
    return value if value in MODES else 'smart'


def set_ui_mode(mode):
    if mode not in MODES:
        raise ValueError('Unknown mode')
    QSettings('EnviroStyle', 'Studio').setValue(MODE_KEY, mode)


def _section_icon(key):
    return {
        'colors': palette_icon,
        'symbols': lambda: qgis_icon('/mActionStyleManager.svg', palette_icon),
        'quality': lambda: qgis_icon('/mActionCheckGeometry.svg', badge_icon),
        'publish': lambda: qgis_icon('/mActionNewLayout.svg', palette_icon),
        'verify': eye_icon,
        'share': lambda: qgis_icon('/mActionSharing.svg', palette_icon),
    }[key]()


DONATE_URL = 'https://paypal.me/alessiolerede'


def coffee_link():
    """A quiet thank-you link: a small cup and one line, opens PayPal in the browser.
    Never a pop-up or a reminder."""
    from qgis.PyQt.QtCore import QSize, Qt
    from qgis.PyQt.QtWidgets import QToolButton
    from .tool_tiles import coffee_icon
    link = QToolButton()
    link.setObjectName('CoffeeLink')
    link.setText(tr('Offrimi un caffè'))
    link.setIcon(coffee_icon())
    link.setIconSize(QSize(18, 18))
    link.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    link.setAutoRaise(True)
    link.setCursor(Qt.CursorShape.PointingHandCursor)
    link.setStyleSheet('QToolButton#CoffeeLink { border: none; background: transparent; color: #8A5A3B; '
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
    t = qt_tokens(window)
    return """
    QToolButton#HomeCard {{ background: {surface_alt}; color: {text}; border: 1px solid {border};
        border-radius: 12px; padding: 14px; text-align: left; font-size: 13px; }}
    QToolButton#HomeCard:hover {{ background: {hover}; border-color: {accent}; }}
    QToolButton#HomeCard QLabel#HomeCardTitle {{ color: {text}; font-size: 15px; font-weight: 700; background: transparent; }}
    QToolButton#HomeCard QLabel#HomeCardText {{ color: {muted}; font-size: 13px; background: transparent; }}
    QToolButton#HomeCard QLabel#HomeCardNote {{ color: {text}; font-size: 13px; font-weight: 600; background: transparent; }}
    QPushButton#ActionCard {{ background: {surface_alt}; color: {text}; border: 1px solid {border};
        border-radius: 9px; padding: 10px 12px; text-align: left; }}
    QPushButton#ActionCard:hover {{ background: {hover}; border-color: {accent}; }}
    QFrame#SuggestionBar {{ background: {surface_alt}; border: 1px solid {border}; border-radius: 8px; }}
    QPushButton#HintChip {{ background: {base}; color: {text}; border: 1px solid {accent};
        border-radius: 13px; padding: 4px 11px; }}
    QPushButton#HintChip:hover {{ background: {hover}; }}
    QPushButton#LinkButton {{ border: none; color: {accent}; font-weight: 600; text-align: left; padding: 2px; }}
    QFrame#InspirationCard {{ background: {surface_alt}; border: 1px solid {border};
        border-radius: 13px; }}
    QFrame#InspirationCard QLabel {{ background: transparent; border: none; }}
    QLabel#InspirationEyebrow {{ color: {muted}; font-size: 10px; font-weight: 700; }}
    QLabel#InspirationName {{ color: {text}; font-size: 16px; font-weight: 700; }}
    QLabel#InspirationDetails {{ color: {muted}; font-size: 11px; }}
    QToolButton#InspirationCTA {{ background: {accent}; color: {accent_text};
        border: 1px solid {accent}; border-radius: 7px; padding: 5px 9px;
        font-size: 11px; font-weight: 700; }}
    QToolButton#InspirationCTA:hover {{ background: {selected}; color: {text}; }}
    QToolButton#InspirationSecondary {{ background: {base}; color: {text};
        border: 1px solid {border}; border-radius: 7px; padding: 5px 9px;
        font-size: 11px; }}
    QToolButton#InspirationSecondary:hover {{ background: {hover}; border-color: {accent}; }}
    QToolButton#InspirationLink {{ background: transparent; border: none;
        color: {accent}; padding: 1px 3px; font-size: 10px; }}
    QToolButton#MoreToolTile {{ background: {surface_alt}; color: {text};
        border: 1px solid {border}; border-radius: 12px; padding: 8px;
        font-size: 12px; font-weight: 600; }}
    QToolButton#MoreToolTile:hover {{ background: {hover}; border-color: {accent}; }}
    QToolButton#MoreToolTile:pressed {{ background: {selected}; }}
    QFrame#SmartHero {{ background: {surface_alt}; border: 1px solid {border}; border-radius: 14px; }}
    QFrame#SmartHero QLabel {{ background: transparent; border: none; }}
    QPushButton#SmartCTA {{ background: {accent}; color: {accent_text}; border: 1px solid {accent};
        border-radius: 9px; padding: 11px 22px; font-size: 15px; font-weight: 700; }}
    QPushButton#SmartCTA:hover {{ background: {selected}; color: {text}; }}
    QPushButton#ModeChoice {{ background: {base}; color: {text}; border: 1px solid {border};
        padding: 3px 10px; font-size: 11px; }}
    QPushButton#ModeChoice:checked {{ background: {accent}; color: {accent_text}; border-color: {accent}; }}
    """.format(**t)


def fit_grid(grid, widgets, max_cols, budget=400):
    """Lay widgets out in as many columns (up to max_cols) as fit in budget px.

    Buttons and check boxes never wrap their text, so longer translations or
    wider fonts get fewer columns instead of widening the Studio's left column.
    """
    widths = [w.sizeHint().width() for w in widgets]
    gap = grid.horizontalSpacing() if grid.horizontalSpacing() >= 0 else 6
    cols = 1
    for n in range(max_cols, 0, -1):
        rows = [widths[i:i + n] for i in range(0, len(widths), n)]
        if all(sum(r) + gap * (len(r) - 1) <= budget for r in rows):
            cols = n
            break
    for i, w in enumerate(widgets):
        grid.addWidget(w, i // cols, i % cols)
    return cols


def action_card(title, description, callback, width=40):
    # QPushButton never wraps: break title and description into short lines
    # so a long sentence (or a longer language) cannot widen the left column.
    button = QPushButton(textwrap.fill(title, width) + '\n' + textwrap.fill(description, width))
    button.setObjectName('ActionCard')
    button.setMinimumHeight(58)
    button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    button.setToolTip(description)
    button.setAccessibleName(title)
    button.setAccessibleDescription(description)
    button.clicked.connect(callback)
    return button


class NavigationMixin:
    # ------------------------------------------------------------ build
    def _build_navigation(self, layout, work_page):
        self._hint_quality = None
        if 'HomeCard' not in self.styleSheet():
            self.setStyleSheet(self.styleSheet() + _home_style(self))
        bar = QWidget()
        row = QHBoxLayout(bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.section_buttons = {}
        home = QPushButton('⌂  ' + tr('Home'))
        home.setCheckable(True)
        home.setObjectName('SourceChoice')
        home.setMinimumHeight(34)
        home.setToolTip(tr('Cosa vuoi fare? Tutte le funzioni in una pagina'))
        home.clicked.connect(lambda: self._go_section('home'))
        self.section_buttons['home'] = home
        row.addWidget(home)
        for key, short, _title, description, _tab in SECTIONS:
            btn = QPushButton(tr(short).replace('&', '&&'))   # '&' is not a shortcut
            btn.setCheckable(True)
            btn.setObjectName('SourceChoice')
            btn.setMinimumHeight(34)
            btn.setIcon(_section_icon(key))
            btn.setToolTip(tr(description))
            btn.setAccessibleName(tr(short))
            btn.clicked.connect(lambda _=False, k=key: self._go_section(k))
            self.section_buttons[key] = btn
            row.addWidget(btn, 1)
        self.section_bar = bar
        layout.addWidget(bar)

        hints = QFrame()
        hints.setObjectName('SuggestionBar')
        hint_row = QHBoxLayout(hints)
        hint_row.setContentsMargins(10, 5, 10, 5)
        hint_row.setSpacing(7)
        self.hint_title = QLabel('')
        self.hint_title.setObjectName('Muted')
        hint_row.addWidget(self.hint_title)
        self.hint_chips = []
        for _ in range(3):
            chip = QPushButton('')
            chip.setObjectName('HintChip')
            chip.setVisible(False)
            hint_row.addWidget(chip)
            self.hint_chips.append(chip)
        hint_row.addStretch(1)
        hints.setVisible(False)
        self.suggestion_bar = hints
        layout.addWidget(hints)

        self.main_stack = QStackedWidget()
        self.main_stack.addWidget(self._build_home())
        self.main_stack.addWidget(work_page)
        layout.addWidget(self.main_stack, 1)
        self.tabs.currentChanged.connect(self._sync_section_buttons)
        for btn in getattr(self, 'scope_buttons', {}).values():
            btn.clicked.connect(lambda _=False: self._go_section('colors'))
        self._hint_timer = QTimer(self)
        self._hint_timer.setSingleShot(True)
        self._hint_timer.setInterval(300)
        self._hint_timer.timeout.connect(self._refresh_hints)
        self._inspiration_timer = QTimer(self)
        self._inspiration_timer.setInterval(60_000)
        self._inspiration_timer.timeout.connect(self._maybe_refresh_inspiration)
        self._inspiration_timer.start()
        self._go_section('home')

    def _build_home(self):
        # The Home is taller from 1.0.8 onward. A native scroll area prevents
        # laptop users and longer translations from losing the last actions.
        scroll = QScrollArea()
        scroll.setObjectName('HomeScroll')
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page = QWidget()
        page.setObjectName('HomePage')
        v = QVBoxLayout(page)
        v.setContentsMargins(17, 15, 17, 17)
        v.setSpacing(13)
        header = QHBoxLayout()
        title = QLabel(tr('Questa è la tua mappa: miglioriamola'))
        title.setObjectName('BigHeading')
        title.setWordWrap(True)
        header.addWidget(title, 1)
        self.mode_buttons = {}
        for mode, text, tip in (('smart', 'Smart', 'Un pulsante: EnviroStyle sceglie gli strumenti, tu confermi'),
                                ('advanced', 'Avanzata', 'Tutti gli strumenti della 1.0.9 nella Home')):
            btn = QPushButton(tr(text))
            btn.setObjectName('ModeChoice')
            btn.setCheckable(True)
            btn.setToolTip(tr(tip))
            btn.clicked.connect(lambda _=False, m=mode: self._set_mode(m))
            self.mode_buttons[mode] = btn
            header.addWidget(btn, 0, Qt.AlignmentFlag.AlignTop)
        v.addLayout(header)

        hero = QFrame()
        hero.setObjectName('SmartHero')
        hv = QVBoxLayout(hero)
        hv.setContentsMargins(18, 14, 18, 14)
        hv.setSpacing(8)
        intro = QLabel(tr('EnviroStyle legge i layer, sceglie gli strumenti e ti mostra il risultato '
                          'prima di toccare il progetto. Le mappe quantitative restano protette.'))
        intro.setWordWrap(True)
        hv.addWidget(intro)
        cta_row = QHBoxLayout()
        self.smart_cta = QPushButton('✨  ' + tr('Migliora la mia mappa'))
        self.smart_cta.setObjectName('SmartCTA')
        self.smart_cta.setCursor(Qt.CursorShape.PointingHandCursor)
        self.smart_cta.setAccessibleName(tr('Migliora la mia mappa'))
        self.smart_cta.clicked.connect(self._open_smart)
        cta_row.addWidget(self.smart_cta)
        cta_row.addStretch(1)
        hv.addLayout(cta_row)
        self.smart_context = QLabel('')
        self.smart_context.setObjectName('Muted')
        self.smart_context.setWordWrap(True)
        hv.addWidget(self.smart_context)
        self.smart_summary = QLabel('')
        self.smart_summary.setWordWrap(True)
        hv.addWidget(self.smart_summary)
        self.advanced_link = QPushButton(tr('Strumenti avanzati ›'))
        self.advanced_link.setObjectName('LinkButton')
        self.advanced_link.setToolTip(tr('Tutti gli strumenti della 1.0.9 nella Home'))
        self.advanced_link.clicked.connect(lambda: self._set_mode('advanced'))
        hv.addWidget(self.advanced_link, 0, Qt.AlignmentFlag.AlignLeft)
        v.addWidget(hero)
        self._advanced_home = []

        inspiration_heading = QLabel(tr('Ispirazione colore'))
        inspiration_heading.setObjectName('SectionLabel')
        v.addWidget(inspiration_heading)
        self._advanced_home.append(inspiration_heading)
        self.inspiration_grid = QGridLayout()
        self.inspiration_grid.setSpacing(12)
        self.inspiration_cards = {
            kind: self._make_inspiration_card(kind) for kind in ('year', 'day')
        }
        for i, kind in enumerate(('year', 'day')):
            self.inspiration_grid.addWidget(self.inspiration_cards[kind], 0, i)
        v.addWidget(self._home_box(self.inspiration_grid))
        self._refresh_inspiration_cards()

        activities_heading = QLabel(tr('Esplora EnviroStyle'))
        activities_heading.setObjectName('SectionLabel')
        v.addWidget(activities_heading)
        self._advanced_home.append(activities_heading)
        grid = QGridLayout()
        grid.setSpacing(12)
        self.home_cards = {}
        for n, (key, _short, card_title, description, _tab) in enumerate(SECTIONS):
            card = QToolButton()
            card.setObjectName('HomeCard')
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            card.setMinimumHeight(145)
            card.setMaximumHeight(215)
            row = QHBoxLayout(card)
            row.setContentsMargins(16, 12, 16, 12)
            row.setSpacing(12)
            icon = QLabel()
            icon.setPixmap(_section_icon(key).pixmap(QSize(38, 38)))
            icon.setAlignment(Qt.AlignmentFlag.AlignTop)
            row.addWidget(icon)
            texts = QVBoxLayout()
            texts.setSpacing(4)
            card.es_labels = []
            for name in ('HomeCardTitle', 'HomeCardText', 'HomeCardNote'):
                label = QLabel()
                label.setObjectName(name)
                label.setWordWrap(True)
                label.setTextFormat(Qt.TextFormat.PlainText)
                texts.addWidget(label)
                card.es_labels.append(label)
            texts.addStretch(1)
            row.addLayout(texts, 1)
            for child in (icon, *card.es_labels):
                child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            card.setAccessibleName(tr(card_title))
            card.setAccessibleDescription(tr(description))
            card.clicked.connect(lambda _=False, k=key: self._go_section(k))
            self.home_cards[key] = card
            grid.addWidget(card, n // 3, n % 3)
        self.home_grid = grid
        v.addWidget(self._home_box(grid))
        self._paint_home_cards()

        more = QLabel(tr('Altri strumenti'))
        more.setObjectName('SectionLabel')
        v.addWidget(more)
        self._advanced_home.append(more)
        self.more_tools_grid = QGridLayout()
        self.more_tools_grid.setSpacing(10)
        from .ui_theme import qt_tokens
        ink = qt_tokens(self)['text']
        self.more_tool_buttons = []
        for n, (icon_name, text, tip, callback) in enumerate((
            ('quick', 'Stili rapidi', 'Suggerimenti di stile per il layer selezionato',
             lambda: self._go_tab('auto')),
            ('adjacency', 'Aree confinanti', 'Colora aree adiacenti con colori distinguibili',
             self._open_polygon_coloring),
            ('options', 'Opzioni mappa', 'Apri le opzioni avanzate per il Map Makeover',
             self._open_makeover),
            ('create', 'Crea palette', 'Apri l’editor palette con il generatore da colore',
             lambda: self._open_editor(None)),
        )):
            tile = QToolButton()
            tile.setObjectName('MoreToolTile')
            tile.setText(tr(text))
            tile.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            tile.setIcon(more_tool_icon(icon_name, ink=ink))
            tile.setIconSize(QSize(38, 38))
            tile.setMinimumHeight(88)
            tile.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            tile.setCursor(Qt.CursorShape.PointingHandCursor)
            tile.setToolTip(tr(tip))
            tile.setAccessibleName(tr(text))
            tile.setAccessibleDescription(tr(tip))
            tile.clicked.connect(callback)
            tile.es_icon_name = icon_name
            self.more_tool_buttons.append(tile)
            self.more_tools_grid.addWidget(tile, n // 4, n % 4)
        v.addWidget(self._home_box(self.more_tools_grid))

        bottom = QHBoxLayout()
        self.sample_link = QPushButton('▶  ' + tr('Non hai dati? Apri la mappa di esempio'))
        self.sample_link.setObjectName('LinkButton')
        self.sample_link.clicked.connect(self._open_sample)
        bottom.addWidget(self.sample_link)
        bottom.addStretch(1)
        tour = QPushButton('?  ' + tr('Guida rapida'))
        tour.setObjectName('LinkButton')
        tour.clicked.connect(lambda: self._start_tour(force=True))
        bottom.addWidget(tour)
        self.donate_link = coffee_link()
        bottom.addWidget(self.donate_link)
        v.addLayout(bottom)
        v.addStretch(1)
        self.home_page = page
        self.home_scroll = scroll
        scroll.setWidget(page)
        self._smart_timer = QTimer(self)
        self._smart_timer.setSingleShot(True)
        self._smart_timer.setInterval(400)
        self._smart_timer.timeout.connect(self._refresh_smart_summary)
        return scroll

    def _home_box(self, grid):
        box = QWidget()
        box.setLayout(grid)
        self._advanced_home.append(box)
        return box

    # ------------------------------------------------------------ Smart / Advanced
    def _set_mode(self, mode):
        set_ui_mode(mode)
        self._apply_mode()

    def _apply_mode(self):
        """Smart: one CTA on the Home, no section bar there. Advanced: the 1.0.9 Home."""
        if not hasattr(self, 'mode_buttons'):
            return
        mode = ui_mode()
        advanced = mode == 'advanced'
        for key, btn in self.mode_buttons.items():
            btn.setChecked(key == mode)
        for widget in self._advanced_home:
            widget.setVisible(advanced)
        self.advanced_link.setVisible(not advanced)
        on_home = self.main_stack.currentIndex() == 0 if hasattr(self, 'main_stack') else True
        if hasattr(self, 'section_bar'):
            self.section_bar.setVisible(advanced or not on_home)
        if hasattr(self, 'suggestion_bar') and not advanced and on_home:
            self.suggestion_bar.setVisible(False)

    def _refresh_smart_summary(self):
        """Home context: what the map contains and what Smart would do (read-only)."""
        try:
            from .smart_workflow_qgis import SmartWorkflow
            from .envirostyle.map_goals import goal
            from .envirostyle.smart_workflow import summary_line
            workflow = SmartWorkflow(self.iface.mapCanvas(), getattr(self, '_makeover_transaction', None))
            plan = workflow.analyse()
        except Exception:   # a summary must never break the Home
            self.smart_context.setText('')
            self.smart_summary.setText('')
            return
        n = len(workflow.layers)
        if not n:
            self.smart_context.setText(tr('Nessun layer nella mappa: apri un progetto o la mappa di esempio.'))
            self.smart_summary.setText('')
            self.smart_cta.setEnabled(False)
            return
        self.smart_cta.setEnabled(True)
        self.smart_context.setText(tr('La tua mappa: {n} layer. Obiettivo: {goal}').format(
            n=n, goal=tr(goal(plan['goal'])['label'])) + ' · ' + tr('Palette') + ': ' + plan['preset']['name'])
        self.smart_summary.setText(summary_line(plan, tr))

    def _make_inspiration_card(self, kind):
        frame = QFrame()
        frame.setObjectName('InspirationCard')
        frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        outer = QHBoxLayout(frame)
        outer.setContentsMargins(13, 13, 13, 13)
        outer.setSpacing(13)

        large_swatch = QLabel()
        large_swatch.setFixedSize(70, 116)
        large_swatch.setAccessibleName(tr('Campione cromatico'))
        outer.addWidget(large_swatch, 0, Qt.AlignmentFlag.AlignTop)

        right = QVBoxLayout()
        right.setSpacing(5)
        eyebrow = QLabel(tr('COLORE DELL’ANNO · 2027') if kind == 'year' else
                         tr('COLORE DEL GIORNO'))
        eyebrow.setObjectName('InspirationEyebrow')
        right.addWidget(eyebrow)
        name = QLabel()
        name.setObjectName('InspirationName')
        name.setWordWrap(True)
        right.addWidget(name)
        details = QLabel()
        details.setObjectName('InspirationDetails')
        details.setWordWrap(True)
        right.addWidget(details)
        swatches = QHBoxLayout()
        swatches.setSpacing(4)
        minis = []
        for _ in range(6):
            chip = QLabel()
            chip.setFixedSize(27, 13)
            chip.setAccessibleName(tr('Campione cromatico'))
            minis.append(chip)
            swatches.addWidget(chip)
        swatches.addStretch(1)
        right.addLayout(swatches)

        actions = QHBoxLayout()
        actions.setSpacing(7)
        preview = QToolButton()
        preview.setObjectName('InspirationCTA')
        preview.setText(tr('Esplora 3 palette'))
        preview.setAccessibleName(tr('Esplora 3 palette'))
        preview.setToolTip(tr('Apri tre proposte con anteprima, senza cambiare la mappa.'))
        preview.setCursor(Qt.CursorShape.PointingHandCursor)
        preview.clicked.connect(lambda _=False, k=kind: self._preview_inspiration(k))
        edit = QToolButton()
        edit.setObjectName('InspirationSecondary')
        edit.setText(tr('Crea da colore'))
        edit.setAccessibleName(tr('Crea da colore'))
        edit.setToolTip(tr('Personalizza e salva una palette nell’editor.'))
        edit.setCursor(Qt.CursorShape.PointingHandCursor)
        edit.clicked.connect(lambda _=False, k=kind: self._create_from_inspiration(k))
        actions.addWidget(preview)
        actions.addWidget(edit)
        actions.addStretch(1)
        right.addLayout(actions)
        if kind == 'year':
            source = QToolButton()
            source.setObjectName('InspirationLink')
            source.setText(tr('Fonte: Pantone ↗'))
            source.setToolTip(tr('Vai alla pagina ufficiale Pantone (browser esterno).'))
            source.clicked.connect(self._open_pantone_source)
            right.addWidget(source, 0, Qt.AlignmentFlag.AlignLeft)
        outer.addLayout(right, 1)
        if not hasattr(self, '_inspiration_controls'):
            self._inspiration_controls = {}
        self._inspiration_controls[kind] = {
            'swatch': large_swatch, 'name': name, 'details': details, 'minis': minis,
        }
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
            control['details'].setText(details)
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

    def _create_from_inspiration(self, kind):
        from .envirostyle.color_inspiration import daily_palettes, year_palettes
        p = year_palettes()[0] if kind == 'year' else daily_palettes(date.today())[0]
        candidate = self._inspiration_candidate(p)
        if kind == 'day':
            candidate['name'] += ' · ' + date.today().isoformat()
        entry = self._entry_from_candidate(candidate)
        self._open_editor(entry)

    def _open_pantone_source(self, *_):
        from qgis.PyQt.QtCore import QUrl
        from qgis.PyQt.QtGui import QDesktopServices
        from .envirostyle.color_inspiration import YEAR_SOURCE
        QDesktopServices.openUrl(QUrl(YEAR_SOURCE))

    def _relayout_home(self, width):
        """Reflow inspirational cards, main cards and icon tiles at breakpoints."""
        if not hasattr(self, 'home_grid'):
            return
        feat_cols = 1 if width < 890 else 2
        activity_cols = 1 if width < 440 else 2 if width < 830 else 3
        tile_cols = 2 if width < 700 else 4
        layout_sets = (
            ('_home_feature_cols', feat_cols, self.inspiration_grid,
             [self.inspiration_cards[k] for k in ('year', 'day')]),
            ('_home_activity_cols', activity_cols, self.home_grid,
             [self.home_cards[k] for k, *_ in SECTIONS]),
            ('_home_tile_cols', tile_cols, self.more_tools_grid, self.more_tool_buttons),
        )
        for attr, cols, grid, widgets in layout_sets:
            if getattr(self, attr, None) == cols:
                continue
            for widget in widgets:
                grid.removeWidget(widget)
            for i, widget in enumerate(widgets):
                grid.addWidget(widget, i // cols, i % cols)
            setattr(self, attr, cols)

    def _paint_home_cards(self):
        quality = self._hint_quality
        layer = self.selected_layer() if hasattr(self, 'layer_choice') else None
        for key, _short, card_title, description, _tab in SECTIONS:
            note = ''
            if key == 'quality' and quality:
                from .layer_hints import problem_count
                n = problem_count(quality)
                if n and layer is not None:
                    note = '⚠ ' + tr('{n} da sistemare in «{name}»').format(n=n, name=layer.name())
            title, text, extra = self.home_cards[key].es_labels
            title.setText(tr(card_title))
            text.setText(tr(description))
            extra.setText(note)
            extra.setVisible(bool(note))

    # ------------------------------------------------------------ sections
    def _go_tab(self, tab):
        self.main_stack.setCurrentIndex(1)
        if tab == 'palette':
            self.tabs.setCurrentWidget(self._palette_widget)
        else:
            self._show_secondary(tab)
        self._sync_section_buttons()

    def _go_section(self, key):
        if key == 'home':
            if getattr(self, '_home_inspiration_date', None) != date.today().isoformat():
                self._refresh_inspiration_cards()
            self.main_stack.setCurrentIndex(0)
            self._sync_section_buttons()
            return
        tab = next(t for k, _s, _ti, _d, t in SECTIONS if k == key)
        self._go_tab(tab)

    def current_section(self):
        if self.main_stack.currentIndex() == 0:
            return 'home'
        return TAB_TO_SECTION.get(self._tab_key(), 'colors')

    def _sync_section_buttons(self, *_):
        if not hasattr(self, 'main_stack'):
            return
        current = self.current_section()
        for key, btn in self.section_buttons.items():
            btn.setChecked(key == current)
        self._apply_mode()
        if current == 'home' and hasattr(self, '_smart_timer'):
            self._smart_timer.start()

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
        name = tr(dict((k, s) for k, s, _t, _d, _tab in SECTIONS)['quality'])
        self.section_buttons['quality'].setText(name + ('  ' + str(n) if n else ''))
        self.section_buttons['quality'].setToolTip(
            tr('{n} problemi nel layer selezionato').format(n=n) if n else
            tr(dict((k, d) for k, _s, _t, d, _tab in SECTIONS)['quality']))
        self._paint_home_cards()
        self.hint_title.setText(tr('Per «{name}»:').format(name=layer.name()) if layer is not None and hints else '')
        for chip, hint in zip(self.hint_chips, hints + [None] * 3):
            try:
                chip.clicked.disconnect()
            except (TypeError, RuntimeError):
                pass
            chip.setVisible(hint is not None)
            if hint is None:
                continue
            text, section, action = hint
            chip.setText(text)
            chip.clicked.connect(lambda _=False, s=section, a=action: self._follow_hint(s, a))
        self.suggestion_bar.setVisible(bool(hints) and (ui_mode() == 'advanced' or self.current_section() != 'home'))

    def _follow_hint(self, section, action):
        self._go_section(section)
        if action == 'analyse':
            self._quality_analyse()
        elif action == 'adjacency':
            self.pal_adjacency.setChecked(True)

    # ------------------------------------------------------------ action pages
    def _action_page(self, title, intro, cards, primary=None):
        """Cards in a column. With ``primary`` = n only the first n cards show;
        the others wait behind one toggle (1.1: fewer buttons, nothing removed)."""
        widget = QWidget()
        v = QVBoxLayout(widget)
        v.setContentsMargins(11, 12, 11, 10)
        v.setSpacing(9)
        heading = QLabel(title)
        heading.setObjectName('SectionLabel')
        v.addWidget(heading)
        text = QLabel(intro)
        text.setObjectName('Muted')
        text.setWordWrap(True)
        v.addWidget(text)
        target, shown = v, 0
        rest = None
        for card in cards:
            if primary is not None and shown == primary and rest is None:
                more_count = sum(not isinstance(c, str) for c in cards) - primary
                toggle = QPushButton('▸  ' + tr('Altre esportazioni ({n})').format(n=more_count))
                toggle.setObjectName('LinkButton')
                toggle.setCheckable(True)
                v.addWidget(toggle)
                rest = QWidget()
                target = QVBoxLayout(rest)
                target.setContentsMargins(0, 0, 0, 0)
                target.setSpacing(9)
                rest.setVisible(False)
                toggle.toggled.connect(rest.setVisible)
                toggle.toggled.connect(lambda on, b=toggle, n=more_count: b.setText(
                    ('▾  ' if on else '▸  ') + tr('Altre esportazioni ({n})').format(n=n)))
                v.addWidget(rest)
                widget.es_more_toggle = toggle
            if isinstance(card, str):          # a heading between groups of cards
                label = QLabel(card)
                label.setObjectName('SectionLabel')
                target.addWidget(label)
                continue
            card_title, description, callback = card
            target.addWidget(action_card(card_title, description, callback))
            shown += 1
        v.addStretch(1)
        return widget

    def _build_publish_tab(self):
        self._publish_widget = self._build_legend_section()
        self.tabs.addTab(self._publish_widget, tr('Legenda'))

    def _build_share_tab(self):
        self._share_widget = self._action_page(
            tr('Web e condivisione'),
            tr('Un clic prepara tutto: controllo, tavola con legenda, stili QML e SLD, pacchetto web. '
               'Le singole esportazioni restano disponibili sotto.'),
            [
                (tr('Publication Kit: tutto in una cartella'),
                 tr('Controllo completo, tavola PDF e PNG con legenda, stili QML e SLD, pacchetto web e manifest.'),
                 self._publication_kit),
                tr('Per il web'),
                (tr('Pacchetto web: GeoServer e legenda che segue lo zoom'),
                 tr('Stili SLD e QML con le regole di scala, e una legenda per Leaflet, OpenLayers e MapLibre.'),
                 self._legend_export_web),
                (tr('Design token per il web'),
                 tr('Colori della palette in JSON, CSS, SLD, MapLibre e GPL.'), self._export_tokens),
                (tr('Stili QML per ruolo'),
                 tr('Un file di stile per acqua, verde, edificato, strade e accento.'), self._export_qml),
                (tr('Controlla uno stile già pubblicato'),
                 tr('Confronta un file SLD o MapLibre con la palette e segnala le differenze.'), self._check_drift),
                tr('Palette in QGIS e nel team'),
                (tr('Installa in QGIS'),
                 tr('Simboli e color ramp nello Style Manager, colori nei pulsanti colore.'),
                 lambda: self._install_palettes(all_in_collection=False)),
                (tr('Installa tutte quelle filtrate'),
                 tr('Tutte le palette del settore scelto, in un colpo solo.'),
                 lambda: self._install_palettes(all_in_collection=True)),
                (tr('Repository per il team'),
                 tr('I colleghi installano e aggiornano le palette con QGIS Resource Sharing.'),
                 self._export_resource_sharing),
                (tr('File di stile QGIS (.xml)'),
                 tr('Da importare in qualsiasi QGIS, anche 4.x.'), self._export_style_xml),
                (tr('Importa i colori del tuo ente'),
                 tr('Da design token JSON o CSS.'), self._import_tokens),
                (tr('Rimuovi le palette EnviroStyle da QGIS'),
                 tr('Toglie dallo Style Manager gli elementi installati da EnviroStyle.'), self._uninstall_palettes),
            ], primary=1)
        self.tabs.addTab(self._share_widget, tr('Web e condivisione'))

    def _publication_kit(self):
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
            layout = self._legend_build()
        except Exception:   # the kit still carries styles and web files
            layout = None
        title = self.legend_title.text().strip() if hasattr(self, 'legend_title') else ''
        manifest = export_kit(parent, layout, layers, title=title or self._legend_default_title(),
                              readiness=report, version=__version__)
        text = tr('Publication Kit salvato in {folder}').format(folder=manifest['folder'])
        if manifest['errors']:
            QMessageBox.warning(self, tr('Publication Kit'), text + '\n\n' + '\n'.join(manifest['errors']))
        self.status.setText(text)
        return manifest

    def _extend_verify_tab(self):
        box = self._doctor_widget.layout()
        at = box.count() - 1   # before the stretch
        for card_title, description, callback in (
            (tr('Accessibility Passport'),
             tr('Report PDF su contrasto, contorni e aree confinanti. Controllo preliminare, non una certificazione.'),
             self._export_passport),
            (tr('Simula la visione dei colori'),
             tr('L’anteprima come la vedrebbe chi ha protanopia, deuteranopia o tritanopia.'), self._vision_check),
        ):
            box.insertWidget(at, action_card(card_title, description, callback))
            at += 1
