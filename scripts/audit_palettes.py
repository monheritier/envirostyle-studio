"""Audit every palette: contrast with the background, simulated colour vision,
high-contrast variant. Writes a Markdown report.

    python scripts/audit_palettes.py                          # public vocabulary -> docs/PALETTE_AUDIT.md
    python scripts/audit_palettes.py private/palette_pack_in_review.json private/PALETTE_AUDIT.md
"""
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'envirostyle_qgis'))
from envirostyle.matching import contrast_ratio  # noqa: E402
from envirostyle.adjacency import audit_pairs  # noqa: E402
from envirostyle.high_contrast import high_contrast_variant  # noqa: E402

PAIRS = {('water', 'green'): 1, ('water', 'built'): 1, ('green', 'built'): 1,
         ('built', 'accent'): 1, ('green', 'accent'): 1, ('water', 'accent'): 1}
IT = {'background': 'sfondo', 'built': 'edificato', 'green': 'verde', 'water': 'acqua', 'accent': 'accento', 'roads': 'strade'}


def audit(entry):
    r = entry['map_roles']; bg = r['background']
    ratio = {k: contrast_ratio(r[k], bg) for k in ('built', 'green', 'water', 'accent', 'roads')}
    rows = audit_pairs(r, PAIRS)
    worst = min(rows, key=lambda x: x['worst_distance'])
    hv = high_contrast_variant(entry); hr = hv['map_roles']; outl = hv.get('outlines', {})
    hc_ok = contrast_ratio(hr['roads'], bg) >= 3 and all(
        contrast_ratio(o, bg) >= 3 and contrast_ratio(o, hr[k]) >= 3 for k, o in outl.items())
    lines_ok = all(ratio[k] >= 3 for k in ('roads', 'water', 'accent'))
    if worst['worst_distance'] < 0.04:
        verdict = 'Da rivedere: due superfici si confondono'
    elif lines_ok and worst['worst_distance'] >= 0.08:
        verdict = 'Pronta così'
    elif hc_ok:
        verdict = 'Pronta con alto contrasto attivo'
    else:
        verdict = 'Da rivedere: la variante ad alto contrasto non basta'
    return dict(id=entry['id'], name=entry.get('name', entry['id']), ratio=ratio, worst=worst,
                hc_roads=hr['roads'], hc_roads_ratio=contrast_ratio(hr['roads'], bg), hc_ok=hc_ok, verdict=verdict)


def report(entries, title):
    out = [f'# {title}', '',
           'Contrasto con lo sfondo (soglia 3:1 per i ruoli che diventano linee o simboli: strade, acqua, accento), '
           'distanza minima tra superfici in Oklab nel caso peggiore tra visione tipica e protanopia, deuteranopia, '
           'tritanopia simulate (sotto 0,04 si confondono, sotto 0,08 servono bordi), variante ad alto contrasto.', '',
           '| Palette | Strade | Acqua | Accento | Edificato | Verde | Superfici più vicine | Strade in alto contrasto | Verdetto |',
           '|---|---|---|---|---|---|---|---|---|']
    def f(x, line=False):
        s = f'{x:.2f}'.replace('.', ',')
        return s + (' ✓' if x >= 3 else ' ✗') if line else s
    counts = {}
    for e in entries:
        a = audit(e); counts[a['verdict']] = counts.get(a['verdict'], 0) + 1
        w = a['worst']
        out.append(f"| {a['name']} | {f(a['ratio']['roads'], 1)} | {f(a['ratio']['water'], 1)} | {f(a['ratio']['accent'], 1)} | "
                   f"{f(a['ratio']['built'])} | {f(a['ratio']['green'])} | {IT[w['a']]}/{IT[w['b']]} {w['worst_distance']:.3f} ({w['worst_vision']}) | "
                   f"{a['hc_roads']} ({f(a['hc_roads_ratio'])}) | {a['verdict']} |".replace('0.', '0,'))
    out += ['', '## Riepilogo', ''] + [f'- {k}: {v}' for k, v in sorted(counts.items())]
    return '\n'.join(out) + '\n'


if __name__ == '__main__':
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'envirostyle_qgis/envirostyle/vocabulary.json'
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / 'docs/PALETTE_AUDIT.md'
    data = json.load(open(src, encoding='utf-8'))
    pals = [p for p in data['palettes'] if not p['id'].endswith('_hc')]
    dst.write_text(report(pals, f'Verifica delle palette · {src.name}'), encoding='utf-8')
    print(dst)
