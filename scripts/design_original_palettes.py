"""Design the original EnviroStyle palettes from explicit Oklch rules.

Every colour is defined here (no external source): background, water, green,
built, accent, roads, each from a hue/lightness/chroma rule (or, for the six
palettes regraded in 1.0.8, an explicit HEX), then validated:
roads >= 3:1 on background, every touching-role pair distinguishable under
typical and simulated protan/deutan/tritan vision (worst Oklab >= 0.04).
Run:  python scripts/design_original_palettes.py   (prints JSON entries)
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'envirostyle_qgis'))
from envirostyle.matching import _make_oklch, contrast_ratio  # noqa: E402
from envirostyle.adjacency import audit_pairs  # noqa: E402

# id, name, sectors, use, parameters (Oklch: L lightness, C chroma, H hue)
DESIGNS = [
    ('es_litorale', 'Litorale', ['water_resources', 'tourism', 'landscape'],
     'Coste, porti e lungomare: acqua turchese luminosa, sabbia e verde secco.',
     dict(bg=(0.975, 0.012, 85), water=(0.80, 0.075, 205), green=(0.83, 0.06, 120),
          built=(0.93, 0.02, 80), accent=(0.66, 0.12, 30))),
    ('es_pietra_calcarea', 'Pietra calcarea', ['heritage', 'architecture', 'culture'],
     'Centri storici e patrimonio: pietra chiara, verde oliva, acqua acciaio, accento in cotto.',
     dict(bg=(0.97, 0.014, 75), water=(0.74, 0.05, 240), green=(0.82, 0.055, 112),
          built=(0.92, 0.025, 70), accent=(0.60, 0.11, 42))),
    ('es_uliveto', 'Uliveto', ['agriculture', 'landscape', 'environment'],
     'Paesaggio rurale: argento d’olivo, terra rossa, acqua spenta.',
     dict(bg=(0.972, 0.012, 100), water=(0.76, 0.045, 200), green=(0.80, 0.05, 125),
          built=(0.93, 0.018, 60), accent=(0.58, 0.12, 28))),
    ('es_delta', 'Delta', ['environment', 'water_resources'],
     'Ambiente e reticolo idrografico: acqua profonda, zone umide, verde intenso.',
     dict(bg=(0.972, 0.01, 150), water=(0.68, 0.085, 232), green=(0.80, 0.085, 145),
          built=(0.935, 0.014, 95), accent=(0.62, 0.12, 320))),
    ('es_nebbia_urbana', 'Nebbia urbana', ['urban_planning', 'land_use', 'civic_services', 'demographics'],
     'Pianificazione urbana: grigi caldi, verde pubblico, accento blu-ardesia per i servizi.',
     dict(bg=(0.968, 0.006, 70), water=(0.73, 0.05, 225), green=(0.84, 0.07, 138),
          built=(0.915, 0.008, 60), accent=(0.55, 0.10, 258))),
    ('es_reti', 'Reti e mobilità', ['infrastructure', 'urban_planning'],  # 1.1: accent darkened to reach 3:1
     'Infrastrutture e mobilità: strade leggibili, edificato neutro freddo, accento arancio.',
     dict(bg=(0.975, 0.008, 250), water=(0.79, 0.06, 218), green=(0.83, 0.06, 130),
          built=(0.92, 0.012, 250), accent=(0.63, 0.13, 55))),
    # --- 1.1: four palettes that close gaps found by the audit of 26 palettes
    ('es_inchiostro', 'Inchiostro', ['urban_planning', 'infrastructure', 'civic_services'],
     'Base pronta per la consultazione: strade a 4,5:1, acqua e accento a 3:1 senza bisogno di bordi.',
     dict(bg=(0.985, 0.004, 90), water=(0.64, 0.085, 235), green=(0.93, 0.06, 135),
          built=(0.83, 0.008, 80), accent=(0.50, 0.14, 30), roads=(0.50, 0.012, 80),
          rules=dict(roads=4.5, water=3.0, accent=3.0, min_distance=0.08))),
    ('es_sicura', 'Sicura per tutti', ['civic_services', 'demographics', 'urban_planning'],
     'Superfici distinte anche con protanopia, deuteranopia e tritanopia: differenze affidate alla luminosità.',
     dict(bg=(0.98, 0.006, 95), water=(0.62, 0.085, 245), green=(0.88, 0.07, 105),
          built=(0.80, 0.02, 60), accent=(0.45, 0.10, 300), roads=(0.56, 0.012, 60),
          rules=dict(roads=3.0, water=3.0, accent=3.0, min_distance=0.08))),
    ('es_base_rischio', 'Base per il rischio', ['environment', 'civic_services'],
     'Base silenziosa sotto scale di pericolosità e allerta: niente rossi né arancioni, croma minima.',
     dict(bg=(0.975, 0.003, 250), water=(0.82, 0.04, 230), green=(0.935, 0.035, 150),
          built=(0.875, 0.006, 250), accent=(0.52, 0.05, 250), roads=(0.58, 0.008, 250),
          rules=dict(roads=3.0, accent=3.0, no_warm=True))),
    ('es_notte', 'Notte', ['infrastructure', 'tourism', 'urban_planning'],
     'Tema scuro per WebGIS, cruscotti e sale operative: sfondo ardesia, strade chiare, accento caldo.',
     dict(bg=(0.22, 0.02, 250), water=(0.29, 0.06, 235), green=(0.37, 0.05, 150),
          built=(0.46, 0.012, 250), accent=(0.82, 0.12, 80), roads=(0.78, 0.015, 250),
          rules=dict(roads=3.0, accent=3.0))),
    # --- 1.1: two quiet bases for site analyses, a warm accent and a planning one
    ('es_carta_corallo', 'Carta e corallo', ['urban_planning', 'architecture', 'demographics'],
     'Analisi del costruito: carta calda, edifici rosa cipria e un corallo per ciò che conta.',
     dict(bg=(0.945, 0.008, 70), water=(0.72, 0.03, 220), green=(0.86, 0.045, 130),
          built=(0.78, 0.06, 30), accent=(0.58, 0.15, 25))),
    ('es_salvia_lavanda', 'Salvia e lavanda', ['urban_planning', 'environment', 'land_use'],
     'Aree da trasformare: salvia per i parchi, lavanda per le case, prugna per i punti da risolvere.',
     dict(bg=(0.97, 0.005, 100), water=(0.72, 0.075, 218), green=(0.79, 0.085, 130),
          built=(0.87, 0.04, 290), accent=(0.42, 0.13, 10))),
    # --- 1.1: greys only. The water is an exact neutral grey; the warm stone around it makes the eye see it bluish
    # (simultaneous contrast), so paper, buildings and roads must stay warm: see 'neutral_water' in validate()
    ('es_grigio_bugiardo', 'Grigio bugiardo', ['urban_planning', 'architecture', 'heritage'],
     'Tutto in grigio pietra e un solo arancio brace: l’acqua è grigio puro, ma accanto ai toni caldi sembra azzurra.',
     dict(bg=(0.945, 0.013, 68), water=(0.69, 0, 0), green=(0.80, 0.024, 125),
          built=(0.865, 0.016, 60), accent=(0.62, 0.19, 42), roads=(0.47, 0.018, 55),
          rules=dict(roads=4.5, accent=3.0, neutral_water=True, min_distance=0.055))),
]
ROADS = (0.58, 0.014)

# 1.0.8 distinctness audit (docs/PALETTE_AUDIT_1.0.8.md): six palettes were
# regraded by hand so that no two originals look like twins on the map. Their
# six colours are fixed here; validate() still checks them like the others.
REGRADED_1_0_8 = {
    'es_pietra_calcarea': dict(water='#738DA4', green='#B5AE83', built='#DEC7AC',
                               accent='#AE6043', background='#F8EEDD', roads='#806959'),
    'es_uliveto': dict(water='#4EA9A0', green='#74A14F', built='#E6E0C5',
                       accent='#95663A', background='#F4F3E4', roads='#55764A'),
    'es_delta': dict(water='#4C9BC1', green='#80BB8A', built='#E3E9DE',
                     accent='#A05DB0', background='#F2FAF1', roads='#647B79'),
    'es_nebbia_urbana': dict(water='#748FA3', green='#A4C2B8', built='#BCCAD4',
                             accent='#516C8C', background='#F0F6FA', roads='#536B7D'),
    'es_reti': dict(water='#4D98C6', green='#D6E3A5', built='#C7D5E4',
                    accent='#E98835', background='#F0F6FF', roads='#4A596A'),
    'es_sicura': dict(water='#4177A3', green='#DCE3A4', built='#B5B5AA',
                      accent='#5E4784', background='#FCFAF4', roads='#676E6A'),
}


def design(pid, name, sectors, use, prm):
    roles = {k: _make_oklch(*prm[k]) for k in ('water', 'green', 'built', 'accent')}
    roles['background'] = _make_oklch(*prm['bg'])
    roles['roads'] = _make_oklch(*prm['roads']) if 'roads' in prm else _make_oklch(ROADS[0], ROADS[1], prm['built'][2])
    if pid in REGRADED_1_0_8:
        roles = dict(REGRADED_1_0_8[pid])
    return {
        'id': pid, 'name': name, 'short': name, 'group': 'envirostyle_originali',
        # the five gallery swatches are the real map fills
        'source_images': [], 'swatches': [{'hex': roles[r], 'order': i + 1} for i, r in enumerate(
            ('water', 'green', 'built', 'accent', 'roads'))],
        'map_roles': roles, 'water_scheme': 'adriatic', 'use': use,
        'avoid': 'Palette di design per mappe di base: non usarla per rappresentare valori misurati.',
        'keywords': [], 'provenance': 'original_envirostyle_rule_based', 'rights_confirmed': True,
        'accuracy': 'Design cartografico EnviroStyle. I sei colori HEX applicati sono dichiarati in map_roles; '
                    'nessuna scala scientifica implicita.',
        'classification': 'basemap_design_only', 'sectors': sectors,
        'applicable_layers': ['buildings', 'roads', 'water', 'parks', 'districts'],
        'map_intents': ['basemap'] + (['high_contrast', 'accessible_basemap'] if pid in ('es_inchiostro', 'es_sicura') else [])
                       + (['quiet_basemap'] if pid in ('es_base_rischio', 'es_grigio_bugiardo') else []) + (['dark_theme'] if pid == 'es_notte' else []),
        'rules': prm.get('rules', {}),
    }


def validate(entry):
    r = entry['map_roles']; rules = entry.get('rules') or {}
    problems = []
    if contrast_ratio(r['roads'], r['background']) < rules.get('roads', 3):
        problems.append(f"roads < {rules.get('roads', 3)}:1")
    for role in ('water', 'accent'):
        if role in rules and contrast_ratio(r[role], r['background']) < rules[role]:
            problems.append(f'{role} < {rules[role]}:1')
    if rules.get('no_warm'):
        from envirostyle.matching import to_oklch
        for role in ('water', 'green', 'built', 'accent', 'roads'):
            L, C, Hh = to_oklch(r[role])
            if C > 0.04 and (Hh < 75 or Hh > 330):
                problems.append(f'{role} warm hue')
    if rules.get('neutral_water'):
        from envirostyle.matching import to_oklch
        if len({r['water'][i:i + 2] for i in (1, 3, 5)}) != 1:
            problems.append('water is not an exact grey')
        for role in ('background', 'built', 'roads'):
            L, C, Hh = to_oklch(r[role])
            if not (C >= 0.010 and 40 <= Hh <= 90):
                problems.append(f'{role} is not warm')
    pairs = {('water', 'green'): 1, ('water', 'built'): 1, ('green', 'built'): 1,
             ('built', 'accent'): 1, ('green', 'accent'): 1, ('water', 'accent'): 1}
    for row in audit_pairs(r, pairs):
        if row['worst_distance'] < rules.get('min_distance', 0.04):
            problems.append(f"{row['a']}/{row['b']} {row['worst_distance']:.3f} ({row['worst_vision']})")
    return problems


if __name__ == '__main__':
    out = []
    for d in DESIGNS:
        e = design(*d)
        issues = validate(e)
        print(e['id'], e['map_roles'], 'OK' if not issues else issues, file=sys.stderr)
        if issues:
            sys.exit(f'{e["id"]} fails validation: {issues}')
        out.append(e)
    print(json.dumps(out, ensure_ascii=False, indent=2))
