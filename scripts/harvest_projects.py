"""Turn your own QGIS projects (and users' contribution files) into a review sheet.

Reads only layer names, field names, geometry type and renderer type from .qgs/.qgz
files and from envirostyle-esempi.json contribution files. No coordinates, values,
data sources or paths are kept. The sheet goes to data/training/private/, which git
ignores: open it, fill the "label" column where the suggestion is wrong (leave it
empty to accept the suggestion, write "skip" to drop the row), then retrain.

    python scripts/harvest_projects.py C:/path/to/projects [more folders or files]
"""
import csv
import json
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree  # nosec B405: the user's own project files

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'envirostyle_qgis'))
OUT = ROOT / 'data' / 'training' / 'private' / 'progetti.csv'
COLUMNS = ('name', 'fields', 'geometry', 'kind', 'renderer', 'suggested', 'confidence', 'label', 'part', 'origin')
REQUESTS = OUT.with_name('richieste.csv')
GEOMETRY = {'point': 'point', 'line': 'line', 'polygon': 'polygon'}
RENDERER = {'singleSymbol': 'single', 'categorizedSymbol': 'categorized', 'graduatedSymbol': 'graduated',
            'RuleRenderer': 'rule', 'heatmapRenderer': 'heatmap'}


def project_xml(path):
    if path.suffix.lower() == '.qgz':
        with zipfile.ZipFile(path) as z:
            name = next(n for n in z.namelist() if n.endswith('.qgs'))
            return z.read(name)
    return path.read_bytes()


def layers_of_project(path):
    root = ElementTree.fromstring(project_xml(path))  # nosec B314: local files chosen by the user
    for layer in root.iter('maplayer'):
        name = (layer.findtext('layername') or '').strip()
        if not name:
            continue
        kind = 'raster' if layer.get('type') == 'raster' else 'vector'
        renderer = layer.find('renderer-v2')
        yield {'name': name, 'kind': kind,
               'geometry': GEOMETRY.get((layer.get('geometry') or '').lower(), 'raster' if kind == 'raster' else ''),
               'renderer': RENDERER.get(renderer.get('type'), 'other') if renderer is not None else ('raster' if kind == 'raster' else ''),
               'fields': [f.get('name') for f in layer.iterfind('fieldConfiguration/field') if f.get('name')][:40],
               'origin': 'project'}


def contribution(path):
    """The JSON of a saved file, or of an e-mail saved as text."""
    text = path.read_text(encoding='utf-8')
    return json.loads(text[text.index('{'):text.rindex('}') + 1], strict=False)


def requests_of(paths):
    """Phrases and what the user said they mean."""
    for arg in paths:
        p = Path(arg)
        for f in [p] if p.is_file() else p.rglob('*'):
            if f.suffix.lower() in ('.json', '.txt', '.eml'):
                try:
                    yield from ((r['text'], r['intent']) for r in contribution(f).get('requests', ()))
                except (OSError, ValueError, KeyError):
                    continue


def layers_of_contribution(path):
    data = contribution(path)
    if not str(data.get('format', '')).endswith('-contribution'):
        return
    for e in data.get('examples', ()):
        yield {'name': e.get('name', ''), 'kind': e.get('kind') or 'vector', 'geometry': e.get('geometry') or '',
               'renderer': e.get('renderer') or '', 'fields': list(e.get('fields') or ()),
               'origin': 'contribution', 'label': e.get('role') or '', 'part': e.get('part') or ''}


def collect(paths):
    for arg in paths:
        p = Path(arg)
        files = [p] if p.is_file() else [f for f in p.rglob('*') if f.suffix.lower() in ('.qgs', '.qgz', '.json', '.txt', '.eml')]
        for f in files:
            try:
                yield from (layers_of_contribution(f) if f.suffix.lower() in ('.json', '.txt', '.eml') else layers_of_project(f))
            except (OSError, ValueError, KeyError, StopIteration, zipfile.BadZipFile, ElementTree.ParseError) as exc:
                print('  skipped', f.name, exc, file=sys.stderr)


def main(paths):
    from envirostyle.assistant import Assistant
    from envirostyle.assistant.manifest import VERSION
    model = ROOT / 'models' / f'envirostyle-assistant-{VERSION}.json'
    assistant = Assistant(json.loads(model.read_text(encoding='utf-8')))
    old = {}
    if OUT.exists():        # keep labels already written
        with OUT.open(encoding='utf-8', newline='') as fh:
            old = {(r['name'], r['fields']): r['label'] for r in csv.DictReader(fh)}
    rows, seen = [], set()
    for desc in collect(paths):
        key = (desc['name'], '|'.join(desc['fields']))
        if key in seen:
            continue
        seen.add(key)
        _, conf, cls = assistant.predict_role(desc)
        rows.append({'name': desc['name'], 'fields': key[1], 'geometry': desc['geometry'], 'kind': desc['kind'],
                     'renderer': desc['renderer'], 'suggested': cls, 'confidence': f'{conf:.2f}',
                     'label': old.get(key, desc.get('label', '')), 'part': desc.get('part', ''), 'origin': desc['origin']})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open('w', encoding='utf-8', newline='') as fh:
        writer = csv.DictWriter(fh, COLUMNS)
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda r: float(r['confidence'])))   # least sure first
    phrases = sorted(set(requests_of(paths)))
    if phrases:
        with REQUESTS.open('w', encoding='utf-8', newline='') as fh:
            csv.writer(fh).writerows([('text', 'intent'), *phrases])
        print(len(phrases), 'requests ->', REQUESTS, '(delete the wrong ones, then retrain)')
    print(len(rows), 'layers ->', OUT, '(least confident first)')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
