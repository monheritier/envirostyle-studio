"""Publication Kit: one folder with everything needed to publish the map.

map.pdf / map.png (the sheet with its legend), atlas.pdf (ArchiMap), styles/<layer>.qml and .sld,
the web package (GeoServer styles and a zoom-aware legend), readiness.json,
before_after.json/.html (when the map was improved in this session) and
manifest.json. Layers and the project are never modified.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone


def _safe(name):
    return re.sub(r'[^\w\-]+', '_', str(name)).strip('_') or 'layer'


def export_kit(parent_dir, layout, layers, *, title, readiness=None, version='', change_report=None, change_report_html='',
               atlas=None):
    """Write the kit into a new folder under ``parent_dir``; returns the manifest.

    ``layout`` is a ready print layout (or None to skip the sheet). A failing
    part is recorded in the manifest instead of stopping the whole kit.
    """
    from .legend_sheet_qgis import save_sheet
    from .web_legend_qgis import _unique_folder, export_web_package
    folder = _unique_folder(parent_dir, 'EnviroStyle_' + _safe(title or 'mappa'))
    (folder / 'styles').mkdir(parents=True)
    files, errors = [], []

    def part(label, action):
        try:
            action()
        except Exception as exc:   # one failing part never loses the others
            errors.append(f'{label}: {exc}')

    if layout is not None:
        for ext in ('pdf', 'png'):
            part('map.' + ext, lambda e=ext: files.append(save_sheet(layout, folder / f'map.{e}').name))
    if atlas is not None:
        part('atlas.pdf', lambda: files.append(save_sheet(atlas, folder / 'atlas.pdf').name))
    used = set()
    for layer in layers:
        base = _safe(layer.name())
        while base in used:
            base += '_'
        used.add(base)
        qml, sld = folder / 'styles' / f'{base}.qml', folder / 'styles' / f'{base}.sld'
        part(qml.name, lambda lyr=layer, f=qml: lyr.saveNamedStyle(str(f)))
        if hasattr(layer, 'saveSldStyle'):
            part(sld.name, lambda lyr=layer, f=sld: lyr.saveSldStyle(str(f)))
    files += [f'styles/{f.name}' for f in sorted((folder / 'styles').iterdir())]
    part('web', lambda: export_web_package(folder, list(layers), title=title or 'Map', folder_name='web'))
    if (folder / 'web').is_dir():
        files.append('web/')
    if readiness is not None:
        (folder / 'readiness.json').write_text(json.dumps(readiness, ensure_ascii=False, indent=2, default=str),
                                               encoding='utf-8')
        files.append('readiness.json')
    if change_report is not None:     # decisions and verified outcomes of "Migliora la mia mappa"
        (folder / 'before_after.json').write_text(json.dumps(change_report, ensure_ascii=False, indent=2, default=str),
                                                  encoding='utf-8')
        files.append('before_after.json')
        if change_report_html:
            (folder / 'before_after.html').write_text(
                '<!DOCTYPE html><html><head><meta charset="utf-8"><title>Prima e dopo</title></head><body>'
                + change_report_html + '</body></html>', encoding='utf-8')
            files.append('before_after.html')
    manifest = {
        'schema': 'envirostyle.publication_kit.v1',
        'title': title, 'created_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'envirostyle_version': version,
        'layers': [layer.name() for layer in layers],
        'readiness': (readiness or {}).get('status'),
        'files': files, 'errors': errors,
        'note': 'Preflight automatico: non certifica accessibilità o correttezza dei dati.',
    }
    (folder / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    manifest['folder'] = str(folder)
    return manifest
