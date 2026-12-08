"""Palette -> design tokens for QGIS, GeoServer and web maps (pure Python).

One source of truth (a vocabulary entry) exported to:

* ``.tokens.json``  W3C Design Tokens (DTCG) format
* ``.css``          CSS custom properties for web pages/dashboards
* ``.gpl``          GIMP palette, importable as a QGIS colour scheme
* ``.maplibre.json`` minimal MapLibre/Mapbox GL style (OpenMapTiles layer names
                     by default, editable)
* ``.sld``          OGC SLD 1.0 for GeoServer (one NamedLayer per role)

Only colours and outline widths are exported: no data, no classification.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
from html import escape as _html_escape


def escape(text):
    """Escape text for XML element content (&, <, >)."""
    return _html_escape(str(text), quote=False)

from .matching import clean_hex

ROLE_ORDER = ('background', 'water', 'green', 'built', 'accent', 'roads')
ROLE_LABELS = {'background': 'Sfondo', 'water': 'Acqua', 'green': 'Verde',
               'built': 'Edificato', 'accent': 'Accento', 'roads': 'Strade'}
OUTLINE_WIDTH_MM = 0.35
ROAD_WIDTH_MM = 0.85

# OpenMapTiles-style defaults; users can override per export.
MAPLIBRE_LAYERS = {
    'water': ('fill', 'water', None),
    'green': ('fill', 'landcover', ['in', 'class', 'grass', 'wood', 'park']),
    'built': ('fill', 'building', None),
    'accent': ('fill', 'landuse', ['in', 'class', 'commercial', 'industrial', 'retail']),
    'roads': ('line', 'transportation', None),
}
SLD_LAYER_NAMES = {'water': 'water', 'green': 'green', 'built': 'buildings',
                   'accent': 'accent', 'roads': 'roads'}


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', str(text).lower()).strip('-') or 'palette'


def _roles(entry):
    roles = {k: clean_hex(v) for k, v in entry['map_roles'].items()}
    return {k: roles[k] for k in ROLE_ORDER if k in roles} | {
        k: v for k, v in roles.items() if k not in ROLE_ORDER}


def _outlines(entry):
    return {k: clean_hex(v) for k, v in (entry.get('outlines') or {}).items()}


def to_dtcg(entry):
    pid = entry['id']
    group = {role: {'$type': 'color', '$value': hx,
                    '$description': ROLE_LABELS.get(role, role)}
             for role, hx in _roles(entry).items()}
    outlines = _outlines(entry)
    if outlines:
        group['outline'] = {role: {'$type': 'color', '$value': hx} for role, hx in outlines.items()}
        group['outline']['width'] = {'$type': 'dimension', '$value': f'{OUTLINE_WIDTH_MM}mm'}
    group['swatches'] = {str(i + 1): {'$type': 'color', '$value': clean_hex(s['hex'])}
                         for i, s in enumerate(entry.get('swatches', []))}
    return {'envirostyle': {pid: {'$description': entry.get('name', pid), **group}},
            '$metadata': {'generator': 'EnviroStyle Studio',
                          'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                          'classification': entry.get('classification', 'basemap_design_only')}}


def to_css(entry, prefix='es'):
    pid = slug(entry['id'])
    lines = [f'/* EnviroStyle palette: {entry.get("name", pid)} */', ':root {']
    for role, hx in _roles(entry).items():
        lines.append(f'  --{prefix}-{pid}-{role}: {hx};')
    for role, hx in _outlines(entry).items():
        lines.append(f'  --{prefix}-{pid}-{role}-outline: {hx};')
    lines.append('}')
    return '\n'.join(lines) + '\n'


def to_gpl(entry):
    lines = ['GIMP Palette', f'Name: EnviroStyle - {entry.get("name", entry["id"])}', 'Columns: 6', '#']
    for role, hx in _roles(entry).items():
        r, g, b = (int(hx[i:i + 2], 16) for i in (1, 3, 5))
        lines.append(f'{r:3d} {g:3d} {b:3d}\t{ROLE_LABELS.get(role, role)}')
    for role, hx in _outlines(entry).items():
        r, g, b = (int(hx[i:i + 2], 16) for i in (1, 3, 5))
        lines.append(f'{r:3d} {g:3d} {b:3d}\t{ROLE_LABELS.get(role, role)} contorno')
    return '\n'.join(lines) + '\n'


def to_maplibre(entry, *, source='openmaptiles',
                tiles_url='https://YOUR-TILE-SERVER/{z}/{x}/{y}.pbf', layers=None):
    """Minimal MapLibre style. Replace ``tiles_url`` / source-layer names."""
    roles = _roles(entry)
    outlines = _outlines(entry)
    mapping = dict(MAPLIBRE_LAYERS)
    mapping.update(layers or {})
    style_layers = [{'id': 'background', 'type': 'background',
                     'paint': {'background-color': roles.get('background', '#FFFFFF')}}]
    px = round(OUTLINE_WIDTH_MM * 96 / 25.4, 2)
    for role in ('green', 'accent', 'water', 'built', 'roads'):
        if role not in roles or role not in mapping:
            continue
        kind, source_layer, flt = mapping[role]
        layer = {'id': f'es-{role}', 'type': kind, 'source': source, 'source-layer': source_layer}
        if flt:
            layer['filter'] = flt
        if kind == 'fill':
            layer['paint'] = {'fill-color': roles[role]}
            if role in outlines:
                layer['paint']['fill-outline-color'] = outlines[role]
                style_layers.append(layer)
                style_layers.append({'id': f'es-{role}-outline', 'type': 'line', 'source': source,
                                     'source-layer': source_layer, **({'filter': flt} if flt else {}),
                                     'paint': {'line-color': outlines[role], 'line-width': px}})
                continue
        else:
            layer['paint'] = {'line-color': roles[role],
                              'line-width': round(ROAD_WIDTH_MM * 96 / 25.4, 2)}
        style_layers.append(layer)
    return {'version': 8, 'name': f'EnviroStyle - {entry.get("name", entry["id"])}',
            'metadata': {'envirostyle:id': entry['id'],
                         'envirostyle:note': 'Sostituire tiles_url e source-layer con i propri.'},
            'sources': {source: {'type': 'vector', 'tiles': [tiles_url]}},
            'layers': style_layers}


def _sld_fill(fill, stroke):
    out = [
        '<PolygonSymbolizer>', '<Fill>',
        f'<CssParameter name="fill">{fill}</CssParameter>', '</Fill>']
    if stroke:
        width_px = round(OUTLINE_WIDTH_MM * 96 / 25.4, 2)
        out += ['<Stroke>', f'<CssParameter name="stroke">{stroke}</CssParameter>',
                f'<CssParameter name="stroke-width">{width_px}</CssParameter>', '</Stroke>']
    out.append('</PolygonSymbolizer>')
    return out


def to_sld(entry, layer_names=None):
    """OGC SLD 1.0.0 with one NamedLayer per role. Rename layers to yours."""
    roles = _roles(entry)
    outlines = _outlines(entry)
    names = dict(SLD_LAYER_NAMES)
    names.update(layer_names or {})
    title = escape(entry.get('name', entry['id']))
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<StyledLayerDescriptor version="1.0.0" '
             'xmlns="http://www.opengis.net/sld" xmlns:ogc="http://www.opengis.net/ogc" '
             'xmlns:xlink="http://www.w3.org/1999/xlink" '
             'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
             'xsi:schemaLocation="http://www.opengis.net/sld '
             'http://schemas.opengis.net/sld/1.0.0/StyledLayerDescriptor.xsd">']
    for role in ('water', 'green', 'built', 'accent', 'roads'):
        if role not in roles or role not in names:
            continue
        parts += ['<NamedLayer>', f'<Name>{escape(names[role])}</Name>', '<UserStyle>',
                  f'<Name>envirostyle_{escape(entry["id"])}_{role}</Name>',
                  f'<Title>{title} - {escape(ROLE_LABELS[role])}</Title>',
                  '<FeatureTypeStyle>', '<Rule>']
        if role == 'roads':
            width_px = round(ROAD_WIDTH_MM * 96 / 25.4, 2)
            parts += ['<LineSymbolizer>', '<Stroke>',
                      f'<CssParameter name="stroke">{roles[role]}</CssParameter>',
                      f'<CssParameter name="stroke-width">{width_px}</CssParameter>',
                      '</Stroke>', '</LineSymbolizer>']
        else:
            parts += _sld_fill(roles[role], outlines.get(role))
        parts += ['</Rule>', '</FeatureTypeStyle>', '</UserStyle>', '</NamedLayer>']
    parts.append('</StyledLayerDescriptor>')
    return '\n'.join(parts) + '\n'


FORMATS = {
    'tokens.json': lambda e: json.dumps(to_dtcg(e), ensure_ascii=False, indent=2),
    'css': to_css,
    'gpl': to_gpl,
    'maplibre.json': lambda e: json.dumps(to_maplibre(e), ensure_ascii=False, indent=2),
    'sld': to_sld,
}


def export_all(entry, folder, formats=None):
    """Write every requested format to ``folder``; returns the paths."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    base = slug(entry['id'])
    paths = []
    for ext in (formats or FORMATS):
        p = folder / f'{base}.{ext}'
        p.write_text(FORMATS[ext](entry), encoding='utf-8')
        paths.append(p)
    return paths
