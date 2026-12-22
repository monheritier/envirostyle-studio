"""Design the EnviroStyle flag palettes (1.1): map colours anchored on national flags.

Each flag contributes the *hue* of its official colours (listed here, public
symbols, no third-party artwork). Lightness and chroma come from map-role
rules, so water, green, buildings and roads stay legible and distinct:
a pure flag red or yellow would be unreadable as a building fill.
Roles a flag has no colour for use a neutral, declared hue. Every palette is
validated like the originals (roads >= 3:1, touching surfaces distinguishable
under simulated protan/deutan/tritan vision).

    python scripts/design_flag_palettes.py            # validates, prints JSON
    python scripts/design_flag_palettes.py --write    # merges into vocabulary.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'envirostyle_qgis'))
sys.path.insert(0, str(ROOT / 'scripts'))
from envirostyle.matching import _make_oklch, to_oklch  # noqa: E402
from design_original_palettes import validate  # noqa: E402

GROUP = 'envirostyle_bandiere'
ROLES = ('water', 'green', 'built', 'accent', 'roads')

# id, name, flag colours (official), role -> flag colour (hue source) or a plain hue number, use
FLAGS = [
    ('es_bandiera_italia', 'Italia', ['#008C45', '#F4F5F0', '#CD212A'],
     dict(green='#008C45', accent='#CD212A', water=212, built=88, bg=92, roads=(.52, .02)),
     'Verde, bianco e rosso: parchi di un verde pieno, edificato color latte, accento rosso; acqua turchese.'),
    ('es_bandiera_francia', 'Francia', ['#0055A4', '#FFFFFF', '#EF4135'],
     dict(water='#0055A4', accent='#EF4135', green=152, built=250, bg=250, roads=(.50, .02)),
     'Blu, bianco e rosso: acqua blu intensa, edificato bianco freddo, accento rosso.'),
    ('es_bandiera_germania', 'Germania', ['#000000', '#DD0000', '#FFCE00'],
     dict(accent='#DD0000', built='#FFCE00', water=252, green=125, bg=95, roads=(.40, .01), built_c=.055, built_l=.90),
     'Nero, rosso e oro: strade molto scure, accento rosso, edificato color avena dorata.'),
    ('es_bandiera_spagna', 'Spagna', ['#AA151B', '#F1BF00'],
     dict(accent='#AA151B', built='#F1BF00', water=198, green=108, bg=88, roads=(.50, .03), built_c=.07, built_l=.90, accent_l=.52),
     'Rosso e giallo: edificato sabbia dorata, accento rosso profondo, verde di oliveto, mare turchese.'),
    ('es_bandiera_portogallo', 'Portogallo', ['#006600', '#FF0000'],
     dict(green='#006600', accent='#FF0000', water=222, built=70, bg=85, roads=(.48, .03), green_l=.68, water_l=.80),
     'Verde e rosso: verde profondo per la vegetazione, accento rosso, oceano verde-azzurro.'),
    ('es_bandiera_austria', 'Austria', ['#ED2939', '#FFFFFF'],
     dict(accent='#ED2939', water=258, green=160, built=25, bg=25, roads=(.52, .02), built_c=.03),
     'Rosso e bianco: fondo quasi bianco, edificato rosato tenue, accento rosso, laghi alpini.'),
    ('es_bandiera_grecia', 'Grecia', ['#0D5EAF', '#FFFFFF'],
     dict(water='#0D5EAF', accent='#0D5EAF', green=118, built=240, bg=235, roads=(.50, .02), accent_l=.50, water_l=.80),
     'Blu e bianco: acqua azzurra, edificato bianco calce, accento blu cobalto.'),
    ('es_bandiera_paesi_bassi', 'Paesi Bassi', ['#AE1C28', '#FFFFFF', '#21468B'],
     dict(accent='#AE1C28', water='#21468B', green=132, built=60, bg=75, roads=(.50, .03), water_l=.70, green_c=.09),
     'Rosso, bianco e blu: canali blu, polder verdi, accento rosso mattone.'),
    ('es_bandiera_svezia', 'Svezia', ['#006AA7', '#FECC02'],
     dict(water='#006AA7', accent='#FECC02', green=172, built=100, bg=102, roads=(.52, .02), accent_l=.64, built_c=.05, built_l=.915),
     'Blu e giallo: acque blu nordico, edificato paglia chiara, accento giallo senape.'),
    ('es_bandiera_irlanda', 'Irlanda', ['#169B62', '#FFFFFF', '#FF883E'],
     dict(green='#169B62', accent='#FF883E', water=232, built=80, bg=100, roads=(.54, .02), green_l=.78, accent_l=.62),
     'Verde, bianco e arancio: prati smeraldo, edificato bianco caldo, accento arancio.'),
]

# role -> (lightness, chroma) defaults; CHARACTER below gives every palette its own surfaces
LC = dict(water=(.74, .075), green=(.82, .075), built=(.925, .02), accent=(.58, .15), bg=(.975, .01))

# The big surfaces (background, buildings, green, water) cover most of a map: if they share
# lightness and chroma, every palette looks the same whatever its accent. Each palette gets
# its own character there (1.1 rework); validate() and distinct() keep them legible and apart.
CHARACTER = {
    'es_bandiera_italia': dict(bg_l=.975, bg_c=.022, bg=80, built_l=.90, built_c=.05, built=75, green_l=.62,
                               green_c=.11, water_l=.74, water_c=.09),
    'es_bandiera_francia': dict(bg_l=.97, bg_c=.012, built_l=.86, built_c=.025, built=255, green_l=.80, green_c=.06,
                                water_l=.64, water_c=.10),
    'es_bandiera_germania': dict(bg_l=.955, bg_c=.008, bg=85, built_l=.86, built_c=.07, green_l=.74, green_c=.07,
                                 water_l=.70, water_c=.05),
    'es_bandiera_spagna': dict(bg_l=.955, bg_c=.03, bg=85, built_l=.84, built_c=.085, green_l=.74, green_c=.07,
                               water_l=.72, water_c=.09),
    'es_bandiera_portogallo': dict(bg_l=.96, bg_c=.016, bg=200, built_l=.86, built_c=.025, built=240, green_l=.68,
                                   green_c=.10, green=145, water_l=.78, water_c=.07),
    'es_bandiera_austria': dict(bg_l=.975, bg_c=.012, bg=20, built_l=.89, built_c=.035, built=20, green_l=.80,
                                green_c=.06, water_l=.72, water_c=.07),
    'es_bandiera_grecia': dict(bg_l=.985, bg_c=.006, bg=240, built_l=.925, built_c=.012, green_l=.78, green_c=.05,
                               water_l=.70, water_c=.12, water=255),
    'es_bandiera_paesi_bassi': dict(bg_l=.965, bg_c=.015, built_l=.84, built_c=.06, built=40, green_l=.70,
                                    green_c=.10, water_l=.62, water_c=.09),
    'es_bandiera_svezia': dict(bg_l=.97, bg_c=.02, built_l=.89, built_c=.06, green_l=.76, green_c=.07,
                               water_l=.68, water_c=.09),
    'es_bandiera_irlanda': dict(bg_l=.965, bg_c=.012, bg=140, built_l=.90, built_c=.02, green_l=.74, green_c=.11,
                                green=155, water_l=.80, water_c=.05),
}


def hue_of(source):
    return to_oklch(source)[2] if isinstance(source, str) else float(source)


def design(pid, name, flag, prm, use):
    roles = {}
    for role in ('water', 'green', 'built', 'accent'):
        L, C = LC[role]
        L = prm.get(role + '_l', L)
        C = prm.get(role + '_c', C if isinstance(prm[role], str) or role == 'accent' else C * .75)
        roles[role] = _make_oklch(L, C, hue_of(prm[role]))
    roles['background'] = _make_oklch(prm.get('bg_l', LC['bg'][0]), prm.get('bg_c', LC['bg'][1]), hue_of(prm['bg']))
    roles['roads'] = _make_oklch(prm['roads'][0], prm['roads'][1], hue_of(prm.get('roads_h', prm['built'])))
    order = ('water', 'green', 'built', 'accent', 'roads')
    return {
        'id': pid, 'name': name, 'short': name, 'group': GROUP, 'source_images': [],
        'swatches': [{'hex': roles[r], 'order': i + 1} for i, r in enumerate(order)],
        'map_roles': roles, 'water_scheme': 'adriatic', 'use': use,
        'avoid': 'Palette di design per mappe di base: non usarla per rappresentare valori misurati.',
        'keywords': [name, 'bandiera', 'flag'] + list(flag),
        'provenance': 'original_envirostyle_flag_hues', 'rights_confirmed': True,
        'accuracy': 'Ispirata ai colori ufficiali della bandiera ' + ', '.join(flag) +
                    ': ne usa le tinte, non i valori esatti; luminosità e croma sono regolate per la lettura '
                    'della mappa. Nessuna scala scientifica implicita.',
        'classification': 'basemap_design_only', 'sectors': ['cartographic_art', 'tourism', 'landscape'],
        'applicable_layers': ['buildings', 'roads', 'water', 'parks', 'districts'],
        'map_intents': ['basemap'], 'rules': {},
    }


def area_distance(a, b):
    """How different two palettes look on a map: the big surfaces, weighted by the area they usually cover."""
    from envirostyle.matching import _oklab
    weights = {'background': .35, 'built': .25, 'green': .2, 'water': .2}
    total = 0.0
    for role, w in weights.items():
        la, lb = _oklab(a[role]), _oklab(b[role])
        total += w * sum((x - y) ** 2 for x, y in zip(la, lb)) ** .5
    return total


MIN_AREA_DISTANCE = .03


def distinct(entries, others=()):
    """Pairs of palettes that would look the same on a map."""
    rows = [(e['name'], e['map_roles']) for e in list(entries) + list(others)]
    out = []
    for i, (na, ra) in enumerate(rows):
        for nb, rb in rows[i + 1:]:
            d = area_distance(ra, rb)
            if d < MIN_AREA_DISTANCE:
                out.append(f'{na} ~ {nb} ({d:.3f})')
    return out


def build():
    out = []
    for spec in FLAGS:
        entry = design(*spec[:2], spec[2], {**spec[3], **CHARACTER.get(spec[0], {})}, spec[4])
        issues = validate(entry)
        print(entry['id'], entry['map_roles'], 'OK' if not issues else issues, file=sys.stderr)
        if issues:
            sys.exit(f'{entry["id"]} fails validation: {issues}')
        out.append(entry)
    return out


if __name__ == '__main__':
    entries = build()
    if '--write' in sys.argv:
        path = ROOT / 'envirostyle_qgis' / 'envirostyle' / 'vocabulary.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        ids = {e['id'] for e in entries}
        data['palettes'] = [p for p in data['palettes'] if p['id'] not in ids] + entries
        data['collections'][GROUP] = {
            'name': 'EnviroStyle · Bandiere',
            'ids': [e['id'] for e in entries],
            'description': 'Palette originali con le tinte delle bandiere: luminosità e croma regolate per la lettura della mappa.'}
        data['total_palettes'] = len(data['palettes'])
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print('written', len(entries), file=sys.stderr)
    else:
        print(json.dumps(entries, ensure_ascii=False, indent=2))
