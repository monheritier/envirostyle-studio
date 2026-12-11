"""Studio navigation: a "What do you want to do?" home, a section bar,
layer hints with badges, and action pages for Legend / Web & sharing / Check.

Every feature is reachable from the home cards or the section bar, so no
capability hides behind a menu.
"""
import textwrap

from qgis.PyQt.QtCore import QSize, Qt, QTimer
from qgis.PyQt.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QStackedWidget,
    QToolButton, QVBoxLayout, QWidget,
)

from .i18n import tr
from .tool_tiles import badge_icon, eye_icon, palette_icon, qgis_icon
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
        self._go_section('home')

    def _build_home(self):
        page = QWidget()
        page.setObjectName('HomePage')
        v = QVBoxLayout(page)
        v.setContentsMargins(24, 14, 24, 14)
        v.setSpacing(12)
        title = QLabel(tr('Cosa vuoi fare oggi?'))
        title.setObjectName('BigHeading')
        v.addWidget(title)
        subtitle = QLabel(tr('Scegli un’attività: ogni modifica si vede in anteprima e si può annullare.'))
        subtitle.setObjectName('Muted')
        v.addWidget(subtitle)
        grid = QGridLayout()
        grid.setSpacing(12)
        self.home_cards = {}
        for n, (key, _short, card_title, description, _tab) in enumerate(SECTIONS):
            # labels inside the button: the text wraps instead of being cut, and '&' stays an '&'
            card = QToolButton()
            card.setObjectName('HomeCard')
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            card.setMinimumHeight(150)
            card.setMaximumHeight(200)
            row = QHBoxLayout(card)
            row.setContentsMargins(16, 12, 16, 12)
            row.setSpacing(14)
            icon = QLabel()
            icon.setPixmap(_section_icon(key).pixmap(QSize(40, 40)))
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
        v.addLayout(grid)
        v.addStretch(1)
        self._paint_home_cards()

        more = QLabel(tr('Altri strumenti'))
        more.setObjectName('SectionLabel')
        v.addWidget(more)
        tools = QHBoxLayout()
        for text, callback in (
            (tr('Stili rapidi del layer'), lambda: self._go_tab('auto')),
            (tr('Colora le aree confinanti (Processing)'), self._open_polygon_coloring),
            (tr('Opzioni avanzate della mappa'), self._open_makeover),
            (tr('Nuova palette'), lambda: self._open_editor(None)),
        ):
            link = QPushButton('›  ' + text)
            link.setObjectName('LinkButton')
            link.clicked.connect(callback)
            tools.addWidget(link)
        tools.addStretch(1)
        v.addLayout(tools)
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
        self.home_page = page
        return page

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
        self.suggestion_bar.setVisible(bool(hints))

    def _follow_hint(self, section, action):
        self._go_section(section)
        if action == 'analyse':
            self._quality_analyse()
        elif action == 'adjacency':
            self.pal_adjacency.setChecked(True)

    # ------------------------------------------------------------ action pages
    def _action_page(self, title, intro, cards):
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
        for card in cards:
            if isinstance(card, str):          # a heading between groups of cards
                label = QLabel(card)
                label.setObjectName('SectionLabel')
                v.addWidget(label)
                continue
            card_title, description, callback = card
            v.addWidget(action_card(card_title, description, callback))
        v.addStretch(1)
        return widget

    def _build_publish_tab(self):
        self._publish_widget = self._build_legend_section()
        self.tabs.addTab(self._publish_widget, tr('Legenda'))

    def _build_share_tab(self):
        self._share_widget = self._action_page(
            tr('Web e condivisione'),
            tr('Porta la mappa sul web e le palette in QGIS e ai colleghi, o importa i colori del tuo ente.'),
            [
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
            ])
        self.tabs.addTab(self._share_widget, tr('Web e condivisione'))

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
