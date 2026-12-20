"""Prepare the PyPI package "envirostyle" from the plugin's QGIS-independent core.

The source of truth stays envirostyle_qgis/envirostyle/: this script copies it
into packages/envirostyle-py/src/ (ignored by git) and sets the version, so
the plugin and the library can never drift apart.

    python scripts/build_python_package.py          # then: python -m build packages/envirostyle-py
"""
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'envirostyle_qgis' / 'envirostyle'
PKG = ROOT / 'packages' / 'envirostyle-py'
DEST = PKG / 'src' / 'envirostyle'


def build():
    sys.path.insert(0, str(ROOT / 'envirostyle_qgis'))
    from envirostyle import __version__
    if DEST.parent.exists():
        shutil.rmtree(DEST.parent)
    shutil.copytree(SRC, DEST, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    for imported in ('qgis', 'PyQt'):   # the library must stay QGIS-free
        hits = [p for p in DEST.rglob('*.py') if re.search(rf'^\s*(from|import) {imported}', p.read_text(encoding='utf-8'), re.M)]
        if hits:
            sys.exit(f'{imported} imported in the library: {hits}')
    shutil.copy2(ROOT / 'LICENSE', PKG / 'LICENSE')
    toml = PKG / 'pyproject.toml'
    text = re.sub(r'^version = ".*"$', f'version = "{__version__}"', toml.read_text(encoding='utf-8'), flags=re.M)
    toml.write_text(text, encoding='utf-8')
    return __version__


if __name__ == '__main__':
    print('envirostyle', build(), '->', DEST)
