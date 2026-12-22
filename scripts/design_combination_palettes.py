"""Design the EnviroStyle "Combinazioni" palettes (1.1): seven classic colour combinations.

Source hues: named colours of historical colour combinations (sRGB values
from the MIT-licensed dataset github.com/mattdesl/dictionary-of-colour-combinations,
after Sanzo Wada's 1930s dictionary). Only the hues are taken; lightness and
chroma follow the same map-role rules as the flag palettes, and every palette
is validated like the originals. "Light Green" is not in the dataset: a
declared hue (135) stands in for it. Names are original EnviroStyle names.

    python scripts/design_combination_palettes.py            # validates, prints JSON
    python scripts/design_combination_palettes.py --write    # merges into vocabulary.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from design_flag_palettes import design  # noqa: E402
from design_original_palettes import validate  # noqa: E402

GROUP = 'envirostyle_combinazioni'
C = {  # named source colours (sRGB)
    'white': '#FFFFFF', 'cossack_green': '#437742', 'dusky_green': '#004F46', 'burnt_sienna': '#AE5224',
    'yellow': '#FFF200', 'light_porcelain_green': '#00908A', 'orange_citrine': '#986F2D',
    'dark_tyrian_blue': '#12354E', 'coral_red': '#F58E84', 'cobalt_green': '#96D1AA',
    'yellow_orange': '#F99D1B', 'grayish_lavender': '#B5B1D8', 'olympic_blue': '#5A82B3',
    'chromium_green': '#719470', 'english_red': '#D96629', 'mars_brown': '#653514',
    'oil_green': '#819238', 'orange': '#F37420', 'madder_brown': '#762C19',
}

CHARACTER = {   # own surfaces per palette (see design_flag_palettes.CHARACTER)
    'es_abetaia': dict(bg_l=.96, bg_c=.015, bg=150, built_l=.88, built_c=.02, built=150, green_l=.62, green_c=.08,
                       water_l=.68, water_c=.06),
    'es_orto_settembre': dict(bg_l=.96, bg_c=.03, bg=95, built_l=.88, built_c=.07, green_l=.70, green_c=.09,
                              water_l=.79, water_c=.07),
    'es_porto_imbrunire': dict(bg_l=.93, bg_c=.012, bg=250, built_l=.82, built_c=.05, green_l=.74, green_c=.05,
                               water_l=.54, water_c=.07, roads=(.36, .04)),
    'es_agrumeto': dict(bg_l=.985, bg_c=.008, built_l=.92, built_c=.03, built=80, green_l=.84, green_c=.09,
                        water_l=.74, water_c=.08),
    'es_glicine': dict(bg_l=.965, bg_c=.015, bg=295, built_l=.86, built_c=.04, green_l=.84, green_c=.07,
                       water_l=.70, water_c=.06),
    'es_carta_archivio': dict(bg_l=.935, bg_c=.03, bg=80, built_l=.84, built_c=.04, built=70, green_l=.72,
                              green_c=.06, water_l=.66, water_c=.07, roads=(.38, .04)),
    'es_vigna_autunno': dict(bg_l=.95, bg_c=.025, bg=70, built_l=.83, built_c=.045, built=55, green_l=.70,
                             green_c=.09, green=115, water_l=.72, water_c=.06),
}

DESIGNS = [
    ('es_abetaia', 'Abetaia', ['white', 'cossack_green', 'dusky_green'],
     dict(green=C['cossack_green'], water=C['dusky_green'], accent=C['dusky_green'], built=95, bg=110,
          roads=(.50, .02), roads_h=170, accent_l=.45, accent_c=.08, water_l=.72),
     'Bianco e due verdi di bosco: acqua verde-petrolio, verde abete, edificato chiarissimo.'),
    ('es_orto_settembre', 'Orto di settembre', ['cossack_green', 'burnt_sienna', 'light_green', 'yellow', 'light_porcelain_green'],
     dict(green=C['cossack_green'], water=C['light_porcelain_green'], built=C['yellow'], accent=C['burnt_sienna'], bg=95,
          roads=(.50, .03), roads_h=C['burnt_sienna'], built_c=.05, built_l=.92, green_l=.78),
     'Verde d’orto, terra di Siena e giallo paglia: acqua verde porcellana, accento ruggine.'),
    ('es_porto_imbrunire', 'Porto all’imbrunire', ['orange_citrine', 'dark_tyrian_blue', 'white', 'coral_red'],
     dict(water=C['dark_tyrian_blue'], built=C['orange_citrine'], accent=C['coral_red'], green=128, bg=85,
          roads=(.42, .03), roads_h=C['dark_tyrian_blue'], built_c=.035, water_l=.66, accent_l=.60),
     'Blu notte e ocra: acqua profonda, edificato color corda, accento corallo; strade blu scuro.'),
    ('es_agrumeto', 'Agrumeto', ['cobalt_green', 'white', 'yellow_orange'],
     dict(green=C['cobalt_green'], accent=C['yellow_orange'], water=218, built=90, bg=95,
          roads=(.52, .02), accent_l=.64, green_l=.84),
     'Verde menta e arancio: verde fresco, edificato bianco, accento giallo-arancio.'),
    ('es_glicine', 'Glicine', ['grayish_lavender', 'white', 'cobalt_green'],
     dict(built=C['grayish_lavender'], green=C['cobalt_green'], accent=C['grayish_lavender'], water=228, bg=290,
          roads=(.50, .02), built_c=.035, accent_l=.48, accent_c=.11, water_l=.70, green_l=.85),
     'Lavanda e verde cobalto: edificato lilla tenue, verde chiaro, accento viola.'),
    ('es_carta_archivio', 'Carta d’archivio', ['olympic_blue', 'chromium_green', 'white', 'english_red', 'mars_brown'],
     dict(water=C['olympic_blue'], green=C['chromium_green'], accent=C['english_red'], built=75, bg=80,
          roads=(.42, .04), roads_h=C['mars_brown'], green_c=.06),
     'Blu olimpico, verde cromo e rosso inglese: strade bruno tabacco, come una carta d’epoca.'),
    ('es_vigna_autunno', 'Vigna d’autunno', ['oil_green', 'white', 'orange', 'madder_brown'],
     dict(green=C['oil_green'], accent=C['orange'], water=215, built=80, bg=90,
          roads=(.40, .05), roads_h=C['madder_brown'], accent_l=.62),
     'Verde oliva, arancio e bruno robbia: vigne e campi, strade color mosto.'),
]


def build():
    out = []
    for pid, name, sources, prm, use in DESIGNS:
        entry = design(pid, name, [C.get(k, 'hue 135') for k in sources], {**prm, **CHARACTER.get(pid, {})}, use)
        entry.update(
            group=GROUP, provenance='original_envirostyle_named_colour_hues',
            keywords=[name] + [k.replace('_', ' ') for k in sources],
            sectors=['cartographic_art', 'landscape', 'tourism'],
            accuracy='Tinte da una combinazione di colori storica (' + ', '.join(k.replace('_', ' ') for k in sources) +
                     '); luminosità e croma regolate per la lettura della mappa. Nessuna scala scientifica implicita.')
        issues = validate(entry)
        print(pid, entry['map_roles'], 'OK' if not issues else issues, file=sys.stderr)
        if issues:
            sys.exit(f'{pid} fails validation: {issues}')
        out.append(entry)
    return out


if __name__ == '__main__':
    entries = build()
    from design_flag_palettes import build as build_flags, distinct
    same = distinct(build_flags() + entries)
    if same:
        sys.exit('Palettes too similar on a map: ' + '; '.join(same))
    if '--write' in sys.argv:
        path = ROOT / 'envirostyle_qgis' / 'envirostyle' / 'vocabulary.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        ids = {e['id'] for e in entries}
        data['palettes'] = [p for p in data['palettes'] if p['id'] not in ids] + entries
        data['collections'][GROUP] = {
            'name': 'EnviroStyle · Combinazioni',
            'ids': [e['id'] for e in entries],
            'description': 'Palette originali dalle tinte di combinazioni di colori storiche, regolate per la mappa.'}
        data['total_palettes'] = len(data['palettes'])
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print('written', len(entries), file=sys.stderr)
    else:
        print(json.dumps(entries, ensure_ascii=False, indent=2))
