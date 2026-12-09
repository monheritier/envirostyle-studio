"""Update root READMEs for non-experimental EnviroStyle Studio v1.0.3.

Run once after extracting the v1.0.3 GitHub update ZIP into the existing repo:
    python scripts/update_root_readmes_v103.py

Preserves unrelated README sections; migrates previously inserted 1.0.7 blocks.
Repeated runs do not duplicate or change the v1.0.3 section.
"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
EN = """<!-- ENVIROSTYLE-1.0.3-START -->
### New in 1.0.3

- **Layer Doctor:** quality diagnostics and guided, explicitly confirmed corrections in the QGIS edit buffer (never auto-saved).
- **Symbol Studio:** point, line and polygon presets, QGIS-native editing, portable creator packs and contextual suggestions.
- **Automatic harmony:** non-destructive whole-map previews and palette-aware symbol suggestions.
- **Native legends and WebGIS:** legend graphics PNG/SVG/PDF from applied QGIS renderers, QML, best-effort SLD and editable QGIS Print Layout legend.

The plugin metadata now sets `experimental=False`. QGIS Desktop / Qt6 and GeoServer rendering still require runtime acceptance testing. Marketplace and layout templates are planned for a later version. See `CHANGELOG.md` and `docs/RELEASE_NOTES_1.0.3.md`.
<!-- ENVIROSTYLE-1.0.3-END -->"""
IT = """<!-- ENVIROSTYLE-1.0.3-START -->
### Novità della versione 1.0.3

- **Layer Doctor:** analisi qualità e correzioni guidate confermate, mai salvate automaticamente.
- **Symbol Studio:** simboli per punti, linee e poligoni, editor nativo, pack e suggerimenti contestuali.
- **Armonizzazione:** anteprima non distruttiva dell'intera mappa e proposte coerenti con la palette.
- **Legende e WebGIS:** esportazione PNG/SVG/PDF, QML e SLD best-effort e creazione di legenda QGIS editabile nel Print Layout.

Il plugin ora ha `experimental=False` nei metadati. Restano da effettuare test desktop QGIS / Qt6 e verifiche GeoServer. Marketplace e template layout sono previsti in una versione successiva. Vedi `CHANGELOG.md` e `docs/RELEASE_NOTES_1.0.3.md`.
<!-- ENVIROSTYLE-1.0.3-END -->"""


def refresh(path: Path, language: str, paragraph: str) -> None:
    if not path.exists():
        print('SKIP (README not present):', path)
        return
    src = path.read_text(encoding='utf-8')
    # Remove a previous 1.0.7/1.0.3 generated block and surrounding blank lines.
    src = re.sub(
        r'\n*<!-- ENVIROSTYLE-1\.0\.(?:3|7)-START -->\n.*?<!-- ENVIROSTYLE-1\.0\.(?:3|7)-END -->\n*',
        '\n', src, flags=re.DOTALL,
    )
    status_pat = r'(?m)^>\s*(?:Status|Stato):[^\n]*$'
    status = ('> Status: non-experimental 1.0.3 (desktop validation pending)' if language == 'en'
              else '> Stato: 1.0.3 non sperimentale (collaudo desktop da completare)')
    src, count = re.subn(status_pat, lambda _: status, src, count=1)
    if not count:
        lines = src.splitlines(keepends=True)
        insert = 1 if lines and lines[0].startswith('# ') else 0
        lines.insert(insert, '\n' + status + '\n')
        src = ''.join(lines)
    lines = src.splitlines(keepends=True)
    position = next(i+1 for i, line in enumerate(lines) if line.startswith('> Status:') or line.startswith('> Stato:'))
    before = ''.join(lines[:position]).rstrip('\n')
    after = ''.join(lines[position:]).lstrip('\n')
    updated = before + '\n\n' + paragraph.rstrip() + '\n\n' + after
    if updated != path.read_text(encoding='utf-8'):
        path.write_text(updated, encoding='utf-8')
        print('UPDATED:', path.name)
    else:
        print('UNCHANGED:', path.name)


if __name__ == '__main__':
    refresh(ROOT / 'README.md', 'en', EN)
    refresh(ROOT / 'README.it.md', 'it', IT)
