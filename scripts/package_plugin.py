"""Build the ZIP for the QGIS plugin repository.

    python scripts/package_plugin.py            ->  dist/envirostyle_qgis-<version>.zip
    python scripts/package_plugin.py <folder>   ->  the same file in another folder

Only what the plugin needs at runtime is packaged: no tests, scripts,
caches, hidden files, translation sources (.ts) or editor leftovers.
"""
import configparser
import fnmatch
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PLUGIN = REPO / 'envirostyle_qgis'
EXCLUDE_DIRS = {'__pycache__', '.pytest_cache', '.mypy_cache', 'tests', 'scripts', '__MACOSX'}
# smart_ui.py: the old "Migliora la mia mappa" window, no longer opened by anything
EXCLUDE_FILES = ['smart_ui.py', '*.pyc', '*.pyo', '*.ts', '*~', '.DS_Store', '*.orig', '*.rej', '*.zip']
SAMPLE_FILES = ('envirostyle_demo.qgs', 'envirostyle_demo.gpkg')
MAX_BYTES = 25 * 1024 * 1024


def included(path):
    rel = path.relative_to(PLUGIN)
    if any(part.startswith('.') or part in EXCLUDE_DIRS for part in rel.parts):
        return False
    return not any(fnmatch.fnmatch(path.name, pat) for pat in EXCLUDE_FILES)


def main():
    meta = configparser.ConfigParser(interpolation=None)
    meta.read(PLUGIN / 'metadata.txt', encoding='utf-8')
    general = meta['general']
    for key in ('name', 'version', 'author', 'email', 'homepage', 'repository', 'tracker', 'license', 'about'):
        if not general.get(key, '').strip():
            sys.exit(f'metadata.txt: missing {key}')
    for key in ('email', 'homepage', 'repository', 'tracker'):
        if any(bad in general[key] for bad in ('example.', 'SET-YOUR', 'MAINTAINER')):
            sys.exit(f'metadata.txt: placeholder in {key}')
    import json
    vocab = json.loads((PLUGIN / 'envirostyle' / 'vocabulary.json').read_text(encoding='utf-8'))
    unconfirmed = [p['id'] for p in vocab['palettes'] if p.get('rights_confirmed') is not True]
    if unconfirmed:
        sys.exit('palettes without rights_confirmed: ' + ', '.join(unconfirmed) +
                 ' (see docs/PALETTE_PROVENANCE.md)')
    version = general['version']
    init = (PLUGIN / 'envirostyle' / '__init__.py').read_text(encoding='utf-8')
    if f"__version__ = '{version}'" not in init:
        sys.exit('envirostyle/__init__.py __version__ differs from metadata.txt')
    dist = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / 'dist'
    dist.mkdir(exist_ok=True)
    target = dist / f'envirostyle_qgis-{version}.zip'
    files = sorted(p for p in PLUGIN.rglob('*') if p.is_file() and included(p))
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            zf.write(p, Path('envirostyle_qgis') / p.relative_to(PLUGIN))
        # Synthetic demo for "Open sample map": kept once in the repo root.
        for name in SAMPLE_FILES:
            src = REPO / 'sample_data' / name
            if not src.is_file():
                sys.exit(f'missing sample_data/{name} (run scripts/make_sample_data.py)')
            zf.write(src, Path('envirostyle_qgis') / 'sample_data' / name)
    size = target.stat().st_size
    if size > MAX_BYTES:
        sys.exit(f'{target.name} is {size / 1e6:.1f} MB (> 25 MB)')
    print(f'{target}  ({len(files) + len(SAMPLE_FILES)} files, {size / 1024:.0f} KB)')


if __name__ == '__main__':
    main()
