"""Offline colour inspiration for EnviroStyle Studio 1.0.8.

The 2027 Pantone Color of the Year NAME/CODE is attributed to Pantone; the
approximate sRGB sample is not a Pantone-approved conversion.  The map palettes
are new, independent EnviroStyle designs computed with the existing Oklch
Harmony Builder. No Pantone logos, proprietary palette sets or web calls.

Every daily colour is deterministic for the *local* calendar date and season.
Nothing here writes to a QGIS project or the user's palettes.
"""
from __future__ import annotations

from datetime import date

from .harmony_builder import harmony, map_roles
from .matching import _make_oklch, clean_hex, to_oklch
from .palette_treatments import treat_preset

YEAR = 2027
YEAR_NAME = 'Aqua Splash'
YEAR_CODE = 'PANTONE 14-4812'
YEAR_HEX = '#85CED1'  # EnviroStyle sRGB interpretation, NOT certified Pantone HEX
YEAR_SOURCE = 'https://www.pantone.com/color-of-the-year/2027'

# Six hand-picked hues per meteorological season. Each day also varies
# lightness slightly so the daily pick changes even after a six-day cycle.
# All hexes are original EnviroStyle editorial colour choices.
SEASONAL_COLORS = {
    'winter': (
        ('Nebbia artica', '#A2BCC5'), ('Pino innevato', '#729A87'),
        ('Ghiaccio blu', '#91C5D8'), ('Prugna fredda', '#9684A7'),
        ('Terra brinata', '#BCA28D'), ('Cielo boreale', '#6BAEAD'),
    ),
    'spring': (
        ('Germoglio', '#95BD84'), ('Iris', '#9A91CC'),
        ('Rugiada', '#79BEAD'), ('Pesco', '#D7A6A1'),
        ('Salvia', '#9BB89A'), ('Cielo di aprile', '#88BBD2'),
    ),
    'summer': (
        ('Adriatico', '#49AFC0'), ('Corallo', '#D7816B'),
        ('Limone', '#C7B04F'), ('Menta marina', '#68BEAE'),
        ('Lavanda', '#9E9BCC'), ('Sabbia dorata', '#C5A572'),
    ),
    'autumn': (
        ('Ocra', '#BB965A'), ('Sottobosco', '#758B68'),
        ('Rame', '#BC7861'), ('Petrolio', '#588D91'),
        ('Viola bosco', '#8F7795'), ('Argilla', '#BA9B83'),
    ),
}


def season_on(day: date) -> str:
    """Meteorological season in the Northern Hemisphere."""
    return ('winter' if day.month in (12, 1, 2) else
            'spring' if day.month in (3, 4, 5) else
            'summer' if day.month in (6, 7, 8) else 'autumn')


def daily_color(day: date | None = None) -> dict:
    """Stable offline colour; day is the user-local date, not UTC.

    Index rotates daily, independent of Python's process-randomised hash().
    Lightness shifts in a bounded range to create subtly varied daily editions.
    """
    day = day or date.today()
    if not isinstance(day, date):
        raise TypeError('Expected datetime.date')
    choices = SEASONAL_COLORS[season_on(day)]
    ordinal = day.toordinal()
    name, base = choices[ordinal % len(choices)]
    lightness, chroma, hue = to_oklch(base)
    # Period = 30 days per season; different on each adjacent date.
    shift = (-0.035, -0.015, 0.008, 0.028, 0.042)[(ordinal // len(choices)) % 5]
    hx = _make_oklch(max(0.35, min(0.83, lightness + shift)), chroma, hue)
    return {'date': day.isoformat(), 'hex': clean_hex(hx), 'name': name,
            'season': season_on(day)}


def _base_preset(main, pid, name, subtitle, *, other_side=False):
    h = harmony(main, accent_side=1 if other_side else -1)
    return {'id': pid, 'name': name, 'subtitle': subtitle,
            'theme': 'muted_earth', 'water_scheme': 'adriatic',
            'colors': map_roles(h), 'outlines': {},
            'swatches': [h['main'], h['accent'], h['light'], h['dark']],
            'harmony': h, 'warnings': []}


def _make_variant(main: str, pid: str, name: str, subtitle: str,
                  mood: str, *, other_side: bool = False) -> dict:
    """Use one perceptual treatment for any colour inspiration source."""
    source = _base_preset(main, pid, name, subtitle, other_side=other_side)
    return treat_preset(source, mood)


def year_palettes():
    """Three perceptually distinct original Aqua-2027 basemap variants."""
    # The reference colour is shared, but none of the six map roles merely
    # reuses the Coastal fill in the Urban or High Contrast edition.
    return [
        _make_variant(
            YEAR_HEX, 'es_aqua_2027_coastal', 'Aqua 2027 · Costiera',
            'Costiera: acqua pastello, vegetazione tenue, edifici chiari e strade discrete.',
            'soft'),
        _make_variant(
            YEAR_HEX, 'es_aqua_2027_urban', 'Aqua 2027 · Urbana',
            'Urbana: aqua intenso, parchi vivaci, edifici colorati e strade marcate.',
            'vibrant', other_side=True),
        _make_variant(
            YEAR_HEX, 'es_aqua_2027_accessible', 'Aqua 2027 · Alto contrasto',
            'Riempimenti più distinguibili e contorni di supporto: non è una certificazione.',
            'accessible'),
    ]


def daily_palettes(day: date | None = None):
    """Pastel, saturated and high-contrast basemaps based on the daily hue."""
    data = daily_color(day)
    stamp = data['date'].replace('-', '')
    main = data['hex']
    presets = (
        ('soft', 'soft', 'Soft',
         'Pastello: acqua tenue, verde delicato, edifici chiari e strade discrete.', False),
        ('vibrant', 'vibrant', 'Vibrant',
         'Vivace: acqua e vegetazione intense, edifici colorati e strade incisive.', True),
        ('accessible', 'accessible', 'Alto contrasto',
         'Riempimenti più distinguibili e contorni di supporto: non è una certificazione.', False),
    )
    return [_make_variant(
        main, f'es_daily_{stamp}_{suffix}', f'Colore del giorno · {name}',
        subtitle, mood, other_side=other_side)
        for mood, suffix, name, subtitle, other_side in presets]


def year_vocabulary_entries():
    """Convert the static year variants into validated bundled design entries."""
    entries = []
    for p in year_palettes():
        roles = p['colors']
        entries.append({
            'id': p['id'], 'name': p['name'], 'short': p['name'].split(' · ')[-1],
            'group': 'envirostyle_aqua_2027', 'source_images': [],
            'swatches': [{'hex': roles[r], 'order': i + 1} for i, r in enumerate(
                ('water', 'green', 'built', 'accent', 'roads'))],
            'map_roles': dict(roles), 'outlines': dict(p['outlines']),
            'harmony': dict(p['harmony']), 'water_scheme': 'adriatic',
            'use': p['subtitle'],
            'avoid': 'Palette di base illustrativa: non sovrascrivere scale tematiche o colori normativi.',
            'keywords': ['Aqua Splash', '2027', 'water', 'blue-green', 'EnviroStyle'],
            'provenance': 'original_envirostyle_oklch_inspired_by_named_pantone_color',
            'rights_confirmed': True,
            'accuracy': 'Palette originale EnviroStyle, sRGB approssimato: nessuna equivalenza Pantone certificata.',
            'classification': 'basemap_design_only',
            'sectors': ['cartographic_art', 'water_resources', 'urban_planning'],
            'applicable_layers': ['buildings', 'roads', 'water', 'parks', 'districts'],
            'map_intents': ['basemap'], 'rules': {},
        })
    return entries
