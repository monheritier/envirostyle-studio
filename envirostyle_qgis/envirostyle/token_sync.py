"""Keep QGIS and WebGIS on the same colours (pure Python).

* ``parse_tokens``   reads a token file (W3C DTCG JSON, Style Dictionary
  JSON with "value", or CSS custom properties) into a palette entry;
* ``extract_style_colors`` lists every colour in a published style
  (MapLibre/Mapbox GL JSON or OGC SLD/SE XML);
* ``drift_report``   matches each style colour to the nearest token and flags
  drift, so a WebGIS can be checked against the organisation's palette.

Full QGIS→SLD/MapLibre style conversion is deliberately out of scope: use
GeoCat Bridge / bridge-style for that, then check the result here.
"""
from __future__ import annotations

from html import escape
import json
import re
import xml.etree.ElementTree as ET  # nosec B405 - guarded by _safe_xml(): no DTD/entities allowed

from .matching import clean_hex, distance

ROLES = ('background', 'water', 'green', 'built', 'accent', 'roads')
ALIASES = {
    'background': ('background', 'sfondo', 'bg', 'paper', 'land', 'base'),
    'water': ('water', 'acqua', 'hydro', 'river', 'sea', 'idrografia'),
    'green': ('green', 'verde', 'park', 'parks', 'vegetation', 'vegetazione', 'landcover'),
    'built': ('built', 'edificato', 'building', 'buildings', 'edifici', 'urban'),
    'accent': ('accent', 'accento', 'highlight', 'primary', 'site', 'focus'),
    'roads': ('roads', 'road', 'strade', 'streets', 'transport', 'transportation'),
}
EXACT, CLOSE = 0.01, 0.03

_HEX = re.compile(r'#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b')
_FUNC = re.compile(r'(rgba?|hsla?)\(\s*([^)]*)\)', re.I)


def to_hex(value):
    """Normalise #rgb, #rrggbb(aa), rgb()/rgba(), hsl()/hsla() to #RRGGBB."""
    v = str(value).strip()
    m = _HEX.fullmatch(v)
    if m:
        h = v[1:]
        if len(h) == 3:
            h = ''.join(c * 2 for c in h)
        return '#' + h[:6].upper()
    m = _FUNC.fullmatch(v)
    if not m:
        return None
    kind = m.group(1).lower()
    parts = [p.strip() for p in re.split(r'[,\s/]+', m.group(2)) if p.strip()]
    try:
        if kind.startswith('rgb'):
            rgb = [float(p[:-1]) * 2.55 if p.endswith('%') else float(p) for p in parts[:3]]
        else:
            import colorsys
            h = float(parts[0].rstrip('deg')) / 360
            s = float(parts[1].rstrip('%')) / 100
            light = float(parts[2].rstrip('%')) / 100
            rgb = [c * 255 for c in colorsys.hls_to_rgb(h, light, s)]
    except (ValueError, IndexError):
        return None
    return '#' + ''.join(f'{max(0, min(255, round(c))):02X}' for c in rgb)


def _role_for(name):
    words = set(re.split(r'[^a-z]+', str(name).lower()))
    for role in ROLES:
        if words & set(ALIASES[role]):
            return role
    return None


def _walk_tokens(node, path=()):
    """Yield (path, colour) for DTCG ($value) and Style Dictionary (value)."""
    if isinstance(node, dict):
        val = node.get('$value', node.get('value'))
        if isinstance(val, str) and to_hex(val):
            yield path, to_hex(val)
            return
        for k, v in node.items():
            if not str(k).startswith('$'):
                yield from _walk_tokens(v, path + (str(k),))


def parse_tokens(text, *, name=None):
    """Return a palette entry from token text. Raises if roles are missing."""
    text = text.strip()
    found = []
    if text.startswith('{'):
        for path, hx in _walk_tokens(json.loads(text)):
            found.append((path, hx))
    else:  # CSS custom properties
        for prop, val in re.findall(r'--([A-Za-z0-9_-]+)\s*:\s*([^;]+);', text):
            hx = to_hex(val)
            if hx:
                found.append((tuple(prop.split('-')), hx))
    roles, outlines, swatches = {}, {}, []
    for path, hx in found:
        joined = '-'.join(path).lower()
        role = None
        for part in reversed(path):
            role = _role_for(part)
            if role:
                break
        is_outline = 'outline' in joined or 'contorno' in joined or 'stroke' in joined
        if 'swatch' in joined:
            swatches.append(hx)
        elif role and is_outline:
            outlines.setdefault(role, hx)
        elif role:
            roles.setdefault(role, hx)
    missing = [r for r in ROLES if r not in roles]
    if missing:
        raise ValueError('Token senza i ruoli: ' + ', '.join(missing) +
                         '. Servono background, water, green, built, accent, roads (o sinonimi).')
    label = name or 'Token importati'
    pid = re.sub(r'[^a-z0-9]+', '_', label.lower()).strip('_') or 'token_palette'
    if not pid[0].isalpha():
        pid = 't_' + pid
    order = ('water', 'green', 'built', 'accent', 'roads')
    swatches = (swatches or [roles[r] for r in order])[:5]
    while len(swatches) < 5:
        swatches.append(roles[order[len(swatches)]])
    entry = {'id': pid[:60], 'name': label, 'short': label[:24], 'map_roles': roles,
             'swatches': [{'hex': h, 'order': i + 1} for i, h in enumerate(swatches)],
             'water_scheme': 'adriatic', 'use': 'Palette importata da design token.', 'avoid': '',
             'keywords': [], 'provenance': 'design_tokens', 'classification': 'basemap_design_only',
             'sectors': ['custom'], 'group': 'mie_palette'}
    if outlines:
        entry['outlines'] = outlines
    return entry


def _scan_maplibre(value, where, prop, out):
    if isinstance(value, str):
        hx = to_hex(value)
        if hx:
            out.append({'where': where, 'property': prop, 'raw': value, 'hex': hx})
    elif isinstance(value, list):
        for v in value:
            _scan_maplibre(v, where, prop, out)
    elif isinstance(value, dict):
        for k, v in value.items():
            _scan_maplibre(v, where, f'{prop}.{k}' if prop else k, out)


MAX_STYLE_BYTES = 5_000_000


def _safe_xml(text):
    """Refuse what XML attacks need (DTDs, entities) before parsing.

    SLD/SE documents never need a DOCTYPE or entity declarations; rejecting
    them blocks entity-expansion ("billion laughs") and external entities.
    """
    if len(text) > MAX_STYLE_BYTES:
        raise ValueError('Stile troppo grande (oltre 5 MB).')
    head = text.upper()
    if '<!DOCTYPE' in head or '<!ENTITY' in head:
        raise ValueError('XML con DOCTYPE o entità non accettato per motivi di sicurezza.')
    return ET.fromstring(text)  # nosec B314 - input validated by the checks above


def extract_style_colors(text):
    """Colours in a MapLibre/Mapbox GL style or an SLD/SE document."""
    text = text.strip()
    if len(text) > MAX_STYLE_BYTES:
        raise ValueError('Stile troppo grande (oltre 5 MB).')
    out = []
    if text.startswith('{'):
        style = json.loads(text)
        if 'layers' not in style:
            raise ValueError('JSON senza "layers": non sembra uno stile MapLibre.')
        for layer in style['layers']:
            for section in ('paint', 'layout'):
                for prop, val in (layer.get(section) or {}).items():
                    if 'color' in prop:
                        _scan_maplibre(val, layer.get('id', '?'), prop, out)
        return 'maplibre', out
    root = _safe_xml(text)
    def local(tag):
        return tag.rsplit('}', 1)[-1]
    current = {'layer': '?', 'rule': ''}
    def visit(node, layer, rule):
        tag = local(node.tag)
        if tag == 'NamedLayer':
            name = next((c.text for c in node if local(c.tag) == 'Name'), None)
            layer = name or layer
        if tag == 'Rule':
            name = next((c.text for c in node if local(c.tag) in ('Name', 'Title')), None)
            rule = name or rule
        if tag in ('CssParameter', 'SvgParameter'):
            prop = node.get('name', '')
            hx = to_hex((node.text or '').strip())
            if hx and prop in ('fill', 'stroke'):
                out.append({'where': f'{layer} / {rule}'.strip(' /'), 'property': prop,
                            'raw': (node.text or '').strip(), 'hex': hx})
        for child in node:
            visit(child, layer, rule)
    visit(root, current['layer'], current['rule'])
    return 'sld', out


def token_colors(entry):
    toks = {f'ruolo:{r}': clean_hex(h) for r, h in entry['map_roles'].items()}
    toks.update({f'contorno:{r}': clean_hex(h) for r, h in (entry.get('outlines') or {}).items()})
    toks.update({f'campione:{i + 1}': clean_hex(s['hex']) for i, s in enumerate(entry.get('swatches', []))})
    return toks


def drift_report(style_text, entry):
    """Compare every colour of a published style with the palette tokens."""
    fmt, colours = extract_style_colors(style_text)
    toks = token_colors(entry)
    rows = []
    for c in colours:
        name, hx = min(toks.items(), key=lambda kv: distance(kv[1], c['hex']))
        d = distance(hx, c['hex'])
        status = 'ok' if d < EXACT else 'vicino' if d < CLOSE else 'deriva'
        rows.append({**c, 'token': name, 'token_hex': hx, 'distance': round(d, 4), 'status': status})
    rows.sort(key=lambda r: -r['distance'])
    counts = {s: sum(r['status'] == s for r in rows) for s in ('ok', 'vicino', 'deriva')}
    return {'format': fmt, 'palette': entry.get('name', entry['id']), 'colours': len(rows),
            **counts, 'rows': rows,
            'note': 'Distanza Oklab dal token più vicino: < 0.01 identico, < 0.03 vicino, oltre = deriva.'}


def drift_html(report):
    def chip(h):
        return f'<span style="display:inline-block;width:22px;height:14px;background:{escape(h)};border:1px solid #555"></span>'
    rows = ''.join(
        f'<tr><td>{escape(r["status"].upper())}</td><td>{escape(r["where"])}</td><td>{escape(r["property"])}</td>'
        f'<td>{chip(r["hex"])} {escape(r["hex"])}</td><td>{chip(r["token_hex"])} {escape(r["token"])}</td>'
        f'<td>{r["distance"]:.3f}</td></tr>' for r in report['rows'])
    return ('<!doctype html><html lang="it"><head><meta charset="utf-8"><title>EnviroStyle - controllo token</title>'
            '<style>body{font:15px/1.5 system-ui,sans-serif;max-width:1000px;margin:32px auto;padding:0 20px;color:#1f3238}'
            'table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #dde;padding:6px 8px;text-align:left}</style>'
            f'</head><body><h1>Stile {escape(report["format"])} contro la palette "{escape(report["palette"])}"</h1>'
            f'<p>{report["colours"]} colori: <b>{report["ok"]}</b> identici, <b>{report["vicino"]}</b> vicini, '
            f'<b>{report["deriva"]}</b> in deriva. {escape(report["note"])}</p>'
            '<table><thead><tr><th>Esito</th><th>Layer / regola</th><th>Proprietà</th><th>Colore nello stile</th>'
            f'<th>Token più vicino</th><th>Distanza</th></tr></thead><tbody>{rows}</tbody></table></body></html>')
