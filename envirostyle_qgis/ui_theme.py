"""QGIS-native light/dark palette for all EnviroStyle windows.

No forced 'light mode' or hard-coded dark panels. QGIS' mainWindow palette is
always authoritative; only map rendering colours come from map style presets.
"""


def _rgb(hex_color):
    value = hex_color.lstrip('#')
    return tuple(int(value[i:i+2],16) for i in (0,2,4))


def _hex(rgb):
    return '#' + ''.join(f'{max(0,min(255,round(value))):02X}' for value in rgb)


def blend(foreground, background, fraction):
    a,b = _rgb(foreground),_rgb(background)
    return _hex([a[i]*(1-fraction)+b[i]*fraction for i in range(3)])


def relative_luminance(color):
    rgb = _rgb(color)
    def linear(channel):
        x=channel/255.0
        return x/12.92 if x<=0.04045 else ((x+0.055)/1.055)**2.4
    return sum(weight*linear(value) for weight,value in zip((.2126,.7152,.0722),rgb))


def palette_tokens(window, base, text, highlight, highlighted_text=None):
    """A pure-python palette map; mockable without a QGIS desktop."""
    dark = relative_luminance(window) < .24
    # Honor the actual Qt palette even when it uses a non-standard dark theme.
    surface = blend(base, window, .16)
    surface_alt = blend(base, window, .53)
    border = blend(text, window, .79 if not dark else .71)
    muted = blend(text, window, .38)
    hover = blend(highlight, surface, .87)
    selected_bg = blend(highlight, surface, .78)
    # Contrast-safe text on primary action, independent of palette colour naming.
    on_accent = '#FFFFFF' if relative_luminance(highlight)<.20 else '#101418'
    if highlighted_text and relative_luminance(highlighted_text)>relative_luminance(highlight):
        on_accent = highlighted_text
    return dict(dark=dark, window=window, base=base, text=text,
        accent=highlight, accent_text=on_accent, border=border, muted=muted,
        surface=surface, surface_alt=surface_alt, hover=hover, selected=selected_bg,
        disabled=blend(text,window,.58))


def qt_tokens(qgis_window):
    from qgis.PyQt.QtGui import QPalette
    p = qgis_window.palette()
    def color(role):
        return p.color(role).name().upper()
    return palette_tokens(color(QPalette.ColorRole.Window),
        color(QPalette.ColorRole.Base),color(QPalette.ColorRole.Text),
        color(QPalette.ColorRole.Highlight),
        color(QPalette.ColorRole.HighlightedText))


def qss(tokens, *, dock=False, studio=False):
    t=tokens
    name = ('#EnviroStyleStudioDialog_v121' if studio else
            '#EnviroStyleStudioDock_v120' if dock else '#EnviroStyleMakeover_v120')
    shell = 'QDockWidget' if dock else 'QDialog'
    return f'''
    {shell}{name} {{ background: {t['window']}; color: {t['text']}; font-size:12px; }}
    {shell}{name} QLabel {{ color:{t['text']}; background: transparent; }}
    {shell}{name} QLabel#Muted, {shell}{name} QLabel#SummaryText,
    {shell}{name} QLabel#CountText {{color:{t['muted']};}}
    {shell}{name} QLabel#BigHeading {{font-size:22px;font-weight:700;}}
    {shell}{name} QLabel#SectionLabel {{font-size:12px;font-weight:700;}}
    {shell}{name} QWidget#StudioPreviewSurface {{background:{t['window']};}}
    {shell}{name} QWidget#StudioControlsSurface {{background:{t['surface']};}}
    {shell}{name} QScrollArea#StudioControlsScroll {{background:{t['surface']};border:1px solid {t['border']};border-radius:11px;}}
    {shell}{name} QFrame#StarterCard,
    {shell}{name} QFrame#MakeoverCard {{background:{t['surface']};border:1px solid {t['border']};border-radius:11px;}}
    {shell}{name} QFrame#MakeoverCard[selected="true"] {{border:2px solid {t['accent']};background:{t['selected']};}}
    {shell}{name} QLineEdit, {shell}{name} QComboBox,
    {shell}{name} QSpinBox, {shell}{name} QDoubleSpinBox,
    {shell}{name} QTreeWidget, {shell}{name} QPlainTextEdit {{
      background:{t['base']};color:{t['text']};border:1px solid {t['border']};border-radius:6px;padding:5px;
      selection-background-color:{t['accent']};selection-color:{t['accent_text']};
    }}
    {shell}{name} QTabWidget::pane {{background:{t['surface']};border:1px solid {t['border']};border-radius:7px;}}
    {shell}{name} QTabBar::tab {{background:{t['surface_alt']};color:{t['text']};padding:8px 11px;}}
    {shell}{name} QTabBar::tab:selected {{background:{t['surface']};border-bottom:2px solid {t['accent']};}}
    {shell}{name} QPushButton {{background:{t['surface_alt']};color:{t['text']};border:1px solid {t['border']};
      border-radius:7px;padding:5px 11px;min-height:26px;}}
    {shell}{name} QPushButton:hover {{background:{t['hover']};}}
    {shell}{name} QPushButton:disabled {{color:{t['disabled']};background:{t['surface_alt']};}}
    {shell}{name} QPushButton#PrimaryButton,
    {shell}{name} QPushButton#ApplyCTA,
    {shell}{name} QPushButton#MakeoverCTA {{background:{t['accent']};color:{t['accent_text']};
      border-color:{t['accent']};font-weight:700;}}
    {shell}{name} QPushButton#PrimaryButton:disabled,
    {shell}{name} QPushButton#ApplyCTA:disabled,
    {shell}{name} QPushButton#MakeoverCTA:disabled {{background:{t['surface_alt']};color:{t['disabled']};
      border-color:{t['border']};}}
    {shell}{name} QSplitter::handle {{background:{t['window']};}}
    {shell}{name} QFrame#ToolGroup {{background:{t['surface']};border:1px solid {t['border']};border-radius:8px;}}
    {shell}{name} QLabel#ToolGroupTitle {{color:{t['muted']};font-size:10px;font-weight:700;letter-spacing:1px;}}
    {shell}{name} QToolButton#ToolTile {{border:none;border-radius:6px;padding:3px;color:{t['text']};font-size:11px;}}
    {shell}{name} QToolButton#ToolTile:hover {{background:{t['hover']};}}
    {shell}{name} QLabel#RoleChip {{font-size:10px;color:{t['text']};}}
    {shell}{name} QPushButton#SourceChoice {{background:{t['surface_alt']}; border:1px solid {t['border']};font-weight:600;}}
    {shell}{name} QPushButton#SourceChoice:checked {{background:{t['selected']};border:2px solid {t['accent']};color:{t['text']};}}
    {shell}{name} QPushButton#GoalChip {{background:{t['surface']};border:1px solid {t['border']};
      border-radius:13px;padding:3px 11px;min-height:22px;}}
    {shell}{name} QPushButton#GoalChip:checked {{background:{t['selected']};border:2px solid {t['accent']};}}
    {shell}{name} QFrame#WhyCard {{background:{t['surface']};border:1px solid {t['border']};border-radius:9px;}}
    {shell}{name} QPushButton#SecondaryAction {{background:transparent;border:none;text-align:left;}}
    {shell}{name} QScrollArea, {shell}{name} QScrollArea > QWidget > QWidget {{background:{t['window']};}}
    {shell}{name} QCheckBox, {shell}{name} QRadioButton {{color:{t['text']};}}
    '''
