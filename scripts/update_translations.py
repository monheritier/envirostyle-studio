"""Collect tr('...') strings, write i18n/envirostyle_en.ts and compile .qm.

Usage (from the repository root):  python scripts/update_translations.py
Requires `lrelease` (Qt Linguist tools) for the .qm step.
"""
import ast, shutil, subprocess, sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1] / 'envirostyle_qgis'
sys.path.insert(0, str(Path(__file__).parent))
from translations_en import EN  # noqa: E402
EXTRA = ['Sfondo', 'Acqua', 'Verde', 'Edificato', 'Accento', 'Strade',
         'Visione tipica', 'Protanopia', 'Deuteranopia', 'Tritanopia',
         # labels passed through tr(variable) in studio_palette.py
         'Descrivi', 'Scegli una palette', 'Da foto', 'Tutte', 'Urbanistica', 'Ambiente',
         'Mobilità', 'Patrimonio', 'Editoriale', 'Le mie', 'Palette']


def collect():
    found = {}
    for f in sorted(ROOT.glob('*.py')) + sorted((ROOT / 'envirostyle').glob('*.py')):
        for node in ast.walk(ast.parse(f.read_text(encoding='utf-8'))):
            if isinstance(node, ast.Call) and getattr(node.func, 'id', None) in ('tr', '_t') and node.args \
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                found.setdefault(node.args[0].value, f.name)
    for e in EXTRA:
        found.setdefault(e, 'envirostyle/tokens.py')
    return found


def main():
    strings = collect()
    missing = [s for s in strings if s.strip() and s not in EN and not s.startswith('#') and any(c.isalpha() for c in s)]
    out = ['<?xml version="1.0" encoding="utf-8"?>', '<!DOCTYPE TS>',
           '<TS version="2.1" language="en" sourcelanguage="it">', '<context>', '<name>EnviroStyle</name>']
    for src, fname in sorted(strings.items()):
        tgt = EN.get(src)
        state = '' if tgt else ' type="unfinished"'
        out += ['<message>', f'<location filename="../{fname}"/>', f'<source>{escape(src)}</source>',
                f'<translation{state}>{escape(tgt or "")}</translation>', '</message>']
    out += ['</context>', '</TS>']
    ts = ROOT / 'i18n' / 'envirostyle_en.ts'
    ts.parent.mkdir(exist_ok=True)
    ts.write_text('\n'.join(out) + '\n', encoding='utf-8')
    tool = shutil.which('lrelease') or shutil.which('lrelease-qt5') or shutil.which('pyside6-lrelease')
    if tool:
        subprocess.run([tool, str(ts), '-qm', str(ts.with_suffix('.qm'))], check=True)
    print(f'{len(strings)} strings, {len(missing)} missing translations')
    for m in missing:
        print('  MISSING:', repr(m))


if __name__ == '__main__':
    main()
