"""House style rules and coherent map series, checked on QGIS project files (pure Python).

A rules file (JSON) says which colour each meaning must have, the least contrast for lines,
points and labels, and the colour proportion a map should keep. The same reading of the
projects also compares a series: one meaning, one colour, on every map.

A finding carries its remedy: ``targets`` (which symbol of which layer) and ``color`` (what it should
be, or None when a person has to choose). recolor() applies it to a style, corrected_copy() to a saved
project, always as a new file beside the original, which is never written.

Projects (.qgs, .qgz) are read without opening them in QGIS, so a whole folder can be checked in a
moment, also without QGIS:

    python -m envirostyle.style_rules rules.json folder_with_projects

What cannot be read is reported as "not verified": it never counts as passed.
"""
from __future__ import annotations

import io
import json
import re
import xml.etree.ElementTree as ET  # nosec B405 - files with DTD entities are refused in _parse()
import zipfile
from html import escape
from pathlib import Path

from .colour_balance import SCHEMES, against
from .core import normalize
from .matching import _make_oklch, _oklab, clean_hex, contrast_ratio, to_oklch

SCHEMA = 'envirostyle.rules.v1'
TOLERANCE = .04            # Oklab distance under which two colours count as the same
MAX_XML = 300 * 1024 * 1024
ERROR, WARNING, UNVERIFIED = 'error', 'warning', 'unverified'
MARKS = {ERROR: '⛔', WARNING: '⚠', UNVERIFIED: '?'}
# words that mean something only together with their layer: "alto" for risk is not "alto" for noise
GENERIC = {'', 'si', 'no', 'yes', 'alto', 'alta', 'medio', 'media', 'basso', 'bassa', 'molto alto', 'molto basso', 'high',
           'medium', 'low', 'very high', 'very low', 'altro', 'altri', 'altre', 'other', 'others', 'nessuno', 'none',
           'true', 'false', 'presente', 'assente', 'nd', 'n d', 'null'}

TEXTS = {
    'color': '«{label}» ({layer}) è {found}, la regola «{rule}» chiede {wanted}.',
    'line_contrast': '«{label}» ({layer}): contrasto {found}:1 con lo sfondo, minimo {wanted}:1.',
    'label_contrast': 'Etichette di {layer}: contrasto {found}:1, minimo {wanted}:1.',
    'proportion': 'Proporzioni {shares}: {score}/100 rispetto a {scheme}, minimo {wanted}.',
    'proportion_unknown': 'Proporzioni non verificate: la mappa non si può disegnare o misurare.',
    'renderer': '{layer}: tipo di simbologia non verificabile.',
    'unreadable': 'Progetto non leggibile: {why}',
    'absent': 'Nessun colore obbligatorio trovato in questa mappa.',
    'series_reference': '«{meaning}» si discosta: {where}. Nelle altre mappe è {reference}.',
    'series_tie': '«{meaning}» ha colori diversi: {where}.',
    'series_same_color': '{same} indica cose diverse: {where}.',
}


# ------------------------------------------------------------------ reading projects
def _parse(text):
    head = text if isinstance(text, bytes) else text.encode('utf-8')
    if b'<!ENTITY' in head:
        raise ValueError('XML con entità non ammesso')
    return ET.fromstring(head)  # nosec B314


def _hex(value):
    parts = str(value or '').split(',')
    try:
        return '#%02X%02X%02X' % tuple(max(0, min(255, int(p))) for p in parts[:3]) if len(parts) >= 3 else None
    except ValueError:
        return None


def _props(node):
    """Symbol layer properties, in the current (<Option>) and in the older (<prop>) spelling."""
    out = {p.get('k'): p.get('v') for p in node.findall('prop')}
    for option in node.findall('./Option/Option'):
        out[option.get('name')] = option.get('value')
    return out


def _shown(node):
    """(symbol layer, property name, colour) of the colour that shows, from the topmost readable layer."""
    kind, best = node.get('type', ''), (None, None, None)
    for layer in node.findall('layer'):
        if layer.get('enabled', '1') == '0':
            continue
        props = _props(layer)
        if kind == 'line':
            names = ('line_color', 'color')
        elif props.get('style') == 'no':
            names = ('outline_color',) if props.get('outline_style') != 'no' else ()
        else:
            names = ('color', 'line_color')
        name = next((n for n in names if _hex(props.get(n))), None)
        if name and (kind == 'line' or best[0] is None or layer.get('class') in ('SimpleFill', 'SimpleMarker')):
            best = (layer, name, _hex(props[name]))
    return best


def _symbol(node):
    return node.get('type', ''), _shown(node)[2]


def _rgba(color, old):
    """``color`` in QGIS' spelling, with the transparency the old value had."""
    parts = str(old or '').split(',')
    alpha = parts[3] if len(parts) > 3 and parts[3].strip().isdigit() else '255'
    return ','.join(str(int(color[i:i + 2], 16)) for i in (1, 3, 5)) + ',' + alpha


def recolor(node, change):
    """Apply {'symbol': key or None, 'color': hex} to a style document; symbol None is the label text.

    Returns whether something changed. Classes, thresholds, widths and transparency stay as they are."""
    color = clean_hex(change['color'])
    if change['symbol'] is None:
        text = node.find('labeling//text-style')
        if text is None:
            return False
        text.set('textColor', _rgba(color, text.get('textColor')))
        return True
    renderer = node.find('renderer-v2')
    symbol = next((s for s in renderer.findall('./symbols/symbol') if s.get('name') == change['symbol']), None) \
        if renderer is not None else None
    if symbol is None:
        return False
    layer, name, _color = _shown(symbol)
    if layer is None:
        return False
    for prop in layer.findall('prop'):
        if prop.get('k') == name:
            prop.set('v', _rgba(color, prop.get('v')))
    for option in layer.findall('./Option/Option'):
        if option.get('name') == name:
            option.set('value', _rgba(color, option.get('value')))
    return True


def _rules(node):
    for rule in node.findall('rule'):
        yield rule
        yield from _rules(rule)


def read_style(node, name, layer_id=''):
    """One layer from its style XML (a <maplayer> or a <qgis> style document)."""
    out = {'name': name, 'id': layer_id, 'entries': [], 'readable': True, 'label': None}
    renderer = node.find('renderer-v2')
    if renderer is None:                  # rasters, services, tables: no colour of ours to judge
        out['readable'] = node.find('pipe') is None and node.get('type') != 'raster'
        return out
    kind = renderer.get('type')
    symbols = {s.get('name'): _symbol(s) for s in renderer.findall('./symbols/symbol')}

    def add(label, key):
        geometry, color = symbols.get(key, ('', None))
        if color:
            out['entries'].append({'layer': name, 'layer_id': layer_id, 'symbol': key, 'label': label or name, 'color': color, 'geometry': geometry,
                                   'classified': kind != 'singleSymbol', 'ordered': kind == 'graduatedSymbol'})

    if kind == 'singleSymbol':
        add(name, next(iter(symbols), None))
    elif kind == 'categorizedSymbol':
        for item in renderer.findall('./categories/category'):
            if item.get('render') != 'false':
                add(item.get('label') or item.get('value'), item.get('symbol'))
    elif kind == 'graduatedSymbol':
        for item in renderer.findall('./ranges/range'):
            if item.get('render') != 'false':
                add(item.get('label'), item.get('symbol'))
    elif kind == 'RuleRenderer' and renderer.find('rules') is not None:
        for rule in _rules(renderer.find('rules')):
            if rule.get('checkstate') != '0' and rule.get('symbol') is not None:
                add(rule.get('label') or rule.get('filter'), rule.get('symbol'))
    else:
        out['readable'] = kind == 'nullSymbol'
    labelling = node.find('labeling')
    if node.get('labelsEnabled') == '1' and labelling is not None and labelling.get('type') == 'simple':
        style = labelling.find('.//text-style')
        if style is not None:
            buffer = labelling.find('.//text-buffer')
            halo = _hex(buffer.get('bufferColor')) if buffer is not None and buffer.get('bufferDraw') == '1' else None
            out['label'] = {'color': _hex(style.get('textColor')), 'halo': halo}
    return out


def _checked_layers(tree):
    for node in tree:
        if node.get('checked', 'Qt::Checked') == 'Qt::Unchecked':
            continue
        if node.tag == 'layer-tree-layer':
            yield node.get('id')
        elif node.tag == 'layer-tree-group':
            yield from _checked_layers(node)


def _load(path):
    """The project document of a .qgs or .qgz file."""
    try:
        if path.suffix.lower() == '.qgz':
            with zipfile.ZipFile(path) as archive:
                info = next(i for i in archive.infolist() if i.filename.lower().endswith('.qgs'))
                if info.file_size > MAX_XML:
                    raise ValueError('file troppo grande')
                data = archive.read(info)
        else:
            if path.stat().st_size > MAX_XML:
                raise ValueError('file troppo grande')
            data = path.read_bytes()
        return _parse(data)
    except (OSError, StopIteration, zipfile.BadZipFile, ET.ParseError) as exc:
        raise ValueError(str(exc) or type(exc).__name__) from exc


COPY = '_corretto'
CLASS_APART = .05  # the same between classes of one layer: less, so each stays close to the colour it had
APART = .07       # Oklab distance that keeps two layers apart, a little more than the Map Doctor asks


def corrected_copy(path, changes, overwrite=False):
    """Write the corrected project beside the original, under a new name; returns the new path.

    ``overwrite`` updates ``path`` itself: only for a copy written here a moment ago.

    changes: [{'layer_id', 'symbol', 'color'}]. It stays in the same folder because QGIS projects
    point to their data with relative paths."""
    path = Path(path)
    root = _load(path)
    nodes = {n.findtext('id'): n for n in root.findall('./projectlayers/maplayer')}
    if not sum(recolor(nodes[c['layer_id']], c) for c in changes if c['layer_id'] in nodes):
        raise ValueError('nessuna modifica applicabile')
    target, number = path if overwrite else path.with_name(f'{path.stem}{COPY}{path.suffix}'), 2
    while target.exists() and not overwrite:
        target = path.with_name(f'{path.stem}{COPY}{number}{path.suffix}')
        number += 1
    data = b"<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>\n" + ET.tostring(root, encoding='utf-8')
    if path.suffix.lower() != '.qgz':
        target.write_bytes(data)
        return target
    packed = io.BytesIO()       # written at the end: the source may be the file being updated
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(packed, 'w', zipfile.ZIP_DEFLATED) as archive:
        for info in source.infolist():
            name = info.filename
            if name.startswith(path.stem + '.'):      # the project and its auxiliary storage follow the file name
                name = target.stem + name[len(path.stem):]
            archive.writestr(name, data if info.filename.lower().endswith('.qgs') else source.read(info))
    target.write_bytes(packed.getvalue())
    return target


def read_project(path):
    """{'name', 'path', 'background', 'layers'} with the layers that are switched on; ValueError when unreadable."""
    path = Path(path)
    root = _load(path)
    tree = root.find('layer-tree-group')
    shown = list(_checked_layers(tree)) if tree is not None else None
    nodes = {n.findtext('id'): n for n in root.findall('./projectlayers/maplayer')}
    layers = [read_style(nodes[i], nodes[i].findtext('layername') or i, i)
              for i in (nodes if shown is None else shown) if i in nodes]
    rgb = [root.findtext(f'./properties/Gui/CanvasColor{c}Part', '255') for c in ('Red', 'Green', 'Blue')]
    return {'name': path.stem, 'path': str(path), 'background': _hex(','.join(rgb)) or '#FFFFFF', 'layers': layers}


def project_files(folder):
    return sorted(p for p in Path(folder).rglob('*') if p.is_file() and p.suffix.lower() in ('.qgs', '.qgz'))


def without_replaced(files):
    """(files to check, originals left out because a newer corrected copy stands beside them)."""
    names = {p: p.stat().st_mtime for p in files}
    replaced = [p for p in files if any(
        q.parent == p.parent and q.suffix == p.suffix and re.fullmatch(re.escape(p.stem + COPY) + r'\d*', q.stem)
        and names[q] >= names[p] for q in files)]
    return [p for p in files if p not in replaced], replaced


# ------------------------------------------------------------------ the rules file
def clean_rules(data):
    """Validated copy of a rules document; ValueError says what is wrong."""
    if not isinstance(data, dict) or data.get('schema') != SCHEMA:
        raise ValueError('Non è un file di regole EnviroStyle.')
    colors, seen = [], set()
    for row in data.get('colors') or ():
        meaning = str(row.get('meaning') or '').strip()
        if not meaning:
            raise ValueError('Una regola di colore non ha il significato.')
        names = [str(n).strip() for n in row.get('names') or () if str(n).strip()]
        for name in [meaning] + names:
            if normalize(name) in seen:
                raise ValueError('Lo stesso nome compare in due regole.')
            seen.add(normalize(name))
        colors.append({'meaning': meaning, 'names': names, 'color': clean_hex(row.get('color') or '').upper()})
    contrast = {}
    for key in ('lines', 'labels'):
        value = float((data.get('min_contrast') or {}).get(key) or 0)
        if not 0 <= value <= 21:
            raise ValueError('Il contrasto minimo va da 1 a 21.')
        contrast[key] = value
    proportions = data.get('proportions') or None
    if proportions:
        if proportions.get('scheme') not in SCHEMES:
            raise ValueError('Proporzione non riconosciuta.')
        proportions = {'scheme': proportions['scheme'], 'min_score': max(0, min(100, int(proportions.get('min_score', 80))))}
    return {'schema': SCHEMA, 'name': str(data.get('name') or '').strip(), 'colors': colors,
            'min_contrast': contrast, 'proportions': proportions}


def load_rules(path):
    try:
        return clean_rules(json.loads(Path(path).read_text(encoding='utf-8-sig')))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError('Non è un file di regole EnviroStyle.') from exc


def save_rules(rules, path):
    Path(path).write_text(json.dumps(clean_rules(rules), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def _is_generic(label):
    key = normalize(label)
    return key in GENERIC or len(key) < 2 or not re.search('[a-z]{2}', key)


def meaning_key(entry):
    """What an entry stands for, comparable between maps. Years in names are left out ("strade_2021")."""
    layer = re.sub(r'\b(1[5-9]|20|21)\d\d\b', '', normalize(entry['layer'])).strip()
    layer = re.sub(r' +', ' ', layer)
    if not entry['classified']:
        return layer or normalize(entry['layer'])
    label = normalize(entry['label'])
    return f'{layer} | {label or entry["label"]}' if entry.get('ordered') or _is_generic(entry['label']) else label


def meaning_label(entry):
    if entry['classified'] and (entry.get('ordered') or _is_generic(entry['label'])):
        return f'{entry["layer"]}: {entry["label"]}'
    return entry['label']


def rules_from_project(project, name=''):
    """A first rules file from a map that already looks right: one mandatory colour per meaning."""
    colors, seen = [], set()
    for layer in project['layers']:
        for entry in layer['entries']:
            meaning = meaning_label(entry)
            if normalize(meaning) and normalize(meaning) not in seen:
                seen.add(normalize(meaning))
                colors.append({'meaning': meaning, 'names': [], 'color': entry['color']})
    return clean_rules({'schema': SCHEMA, 'name': name or project['name'], 'colors': colors,
                        'min_contrast': {'lines': 3, 'labels': 4.5}, 'proportions': None})


def _dist(a, b):
    return sum((x - y) ** 2 for x, y in zip(_oklab(a), _oklab(b))) ** .5


def _rule_for(entry, rules):
    """The most specific rule whose name appears, as whole words, in what the entry stands for."""
    full = f' {normalize(meaning_label(entry))} '
    best = None
    for rule in rules['colors']:
        for name in [rule['meaning']] + rule['names']:
            key = normalize(name)
            if key and f' {key} ' in full and (best is None or len(key) > best[0]):
                best = (len(key), rule)
    return best[1] if best else None


def _finding(level, code, targets=(), color=None, **params):
    """targets: what a correction touches; color: the right colour, None when a person has to choose it."""
    return {'level': level, 'code': code, 'params': params, 'targets': list(targets), 'color': color}


def _target(entry, path=''):
    return {'path': path, 'layer_id': entry.get('layer_id', ''), 'symbol': entry.get('symbol'), 'was': entry.get('color')}


def readable_color(color, ground, wanted):
    """Same hue, lightness moved only as far as the contrast with ``ground`` asks for."""
    light, chroma, hue = to_oklch(color)
    found = []
    for direction in (-1, 1):
        for step in range(1, 100):
            level = light + direction * step * .01
            if not 0 <= level <= 1:
                break
            candidate = _make_oklch(level, chroma, hue)
            if contrast_ratio(candidate, ground) >= wanted:
                found.append((step, candidate))
                break
    if found:
        return min(found)[1]
    return max(('#000000', '#FFFFFF'), key=lambda c: contrast_ratio(c, ground))


def describe(finding, tr=lambda s: s):
    return tr(TEXTS[finding['code']]).format(**finding['params'])


# ------------------------------------------------------------------ checks
def distinct_color(color, others, ground=None, wanted=0, apart=APART):
    """Same hue, lightness moved until ``color`` is apart from ``others`` and reads on ``ground``; None if it cannot be."""
    light, chroma, hue = to_oklch(color)
    for step in range(1, 60):
        for direction in (-1, 1):
            level = light + direction * step * .01
            if not .12 <= level <= .97:
                continue
            candidate = _make_oklch(level, chroma, hue)
            if all(_dist(candidate, other) >= apart for other in others) and (
                    not wanted or contrast_ratio(candidate, ground) >= wanted):
                return candidate
    return None


def _suggested(entry, siblings, ground, wanted):
    """A readable colour of the same hue for one class, apart from the other classes; None when the lightness of
    the classes is a scale (numbers, high/medium/low): moving one of them would change what the map says."""
    if entry.get('ordered') or (entry['classified'] and _is_generic(entry['label'])):
        return None
    return distinct_color(entry['color'], siblings, ground, wanted, CLASS_APART) or readable_color(entry['color'], ground, wanted)


def color_remedy(project, layer_id, code, shown, other, rules=None):
    """The change that solves a Map Doctor finding on colour, or [] when a person has to choose.

    Only for a layer drawn with one symbol: a class has a meaning among its neighbours. Not for gradients
    (the colour that shows is not the one that would change) nor where the house rules decide."""
    layer = next((lyr for lyr in project['layers'] if lyr.get('id') == layer_id), None)
    if layer is None or not layer['readable'] or len(layer['entries']) != 1 or not shown:
        return []
    entry = layer['entries'][0]
    if entry['classified'] or (rules and _rule_for(entry, rules)) or _dist(entry['color'], shown) > TOLERANCE:
        return []
    ground, wanted = project['background'], 3 if entry['geometry'] == 'line' else 0
    if code == 'thin_line_contrast':
        color = readable_color(entry['color'], ground, 3)
    else:
        others = [e['color'] for lyr in project['layers'] if lyr is not layer for e in lyr['entries']]
        color = distinct_color(entry['color'], others, ground, wanted) or distinct_color(entry['color'], [other], ground, wanted)
    return [dict(_target(entry), color=color)] if color else []


def check_project(project, rules, balance=None):
    """Findings of one map against the rules. balance: colour_balance.measure() of the drawn map, or None."""
    out, matched, path = [], False, project.get('path', '')
    for layer in project['layers']:
        if not layer['readable']:
            out.append(_finding(UNVERIFIED, 'renderer', layer=layer['name']))
        colors = [entry['color'] for entry in layer['entries']]     # as they will be once corrected
        for place, entry in enumerate(layer['entries']):
            rule = _rule_for(entry, rules)
            if rule:
                matched = True
                if _dist(entry['color'], rule['color']) > TOLERANCE:
                    out.append(_finding(ERROR, 'color', [_target(entry, path)], rule['color'], label=entry['label'], layer=layer['name'], found=entry['color'],
                                        rule=rule['meaning'], wanted=rule['color']))
            wanted = rules['min_contrast']['lines']
            if wanted and entry['geometry'] in ('line', 'marker'):
                ratio = contrast_ratio(entry['color'], project['background'])
                if ratio < wanted:
                    if rule:       # its colour is decided by the rule: no other colour can be proposed
                        color = rule['color'] if contrast_ratio(rule['color'], project['background']) >= wanted else None
                    else:
                        color = _suggested(entry, colors[:place] + colors[place + 1:], project['background'], wanted)
                    colors[place] = color or entry['color']
                    out.append(_finding(ERROR, 'line_contrast', [_target(entry, path)], color, label=entry['label'], layer=layer['name'],
                                        found=f'{ratio:.1f}', wanted=f'{wanted:g}', rule=rule['meaning'] if rule else ''))
        label, wanted = layer['label'], rules['min_contrast']['labels']
        if wanted and label and label['color']:
            ground = label['halo'] or project['background']
            ratio = contrast_ratio(label['color'], ground)
            if ratio < wanted:
                out.append(_finding(ERROR, 'label_contrast', [_target({'layer_id': layer.get('id', ''), 'color': label['color']}, path)],
                                    readable_color(label['color'], ground, wanted), layer=layer['name'], found=f'{ratio:.1f}', wanted=f'{wanted:g}'))
    if rules['colors'] and not matched:
        out.append(_finding(WARNING, 'absent'))
    if rules['proportions']:
        if balance is None:
            out.append(_finding(UNVERIFIED, 'proportion_unknown'))
        else:
            scored = against(balance, rules['proportions']['scheme'])
            if scored['score'] < rules['proportions']['min_score']:
                out.append(_finding(ERROR, 'proportion', shares=' / '.join(f'{100 * s:.0f}' for s in scored['shares']),
                                    score=scored['score'], scheme=scored['scheme'], wanted=rules['proportions']['min_score']))
    return out


def check_series(projects, rules=None):
    """One meaning, one colour, on every map. The colour most maps use is the reference; the others deviate.

    Meanings with a mandatory colour are left to check_project(), so nothing is reported twice."""
    uses, labels, paths = {}, {}, {}
    for project in projects:
        for layer in project['layers']:
            for entry in layer['entries']:
                key = meaning_key(entry)
                labels.setdefault(key, meaning_label(entry))
                if rules and _rule_for(entry, rules):
                    continue
                uses.setdefault(key, []).append((project['name'], entry))
                paths[id(entry)] = project.get('path', '')
    out = []

    def places(items):
        return '; '.join(dict.fromkeys(f'{name} › {e["layer"]} {e["color"]}' for name, e in items))

    def targets(items):
        return [_target(e, paths[id(e)]) for _name, e in items]

    for key, items in uses.items():
        groups = []
        for item in items:
            for group in groups:
                if _dist(group[0][1]['color'], item[1]['color']) <= TOLERANCE:
                    group.append(item)
                    break
            else:
                groups.append([item])
        if len(groups) < 2:
            continue
        groups.sort(key=lambda g: -len({name for name, _e in g}))
        most, second = (len({name for name, _e in g}) for g in groups[:2])
        if most > second:
            reference = groups[0][0][1]['color']
            deviating = [i for g in groups[1:] for i in g]
            out.append(_finding(ERROR, 'series_reference', targets(deviating), reference, meaning=labels[key], reference=reference,
                                where=places(deviating)))
        else:
            out.append(_finding(ERROR, 'series_tie', targets(items), None, meaning=labels[key], where=places(items)))
    # the opposite slip: the same (not neutral) colour for different classes on different maps
    flat = [(name, key, e) for key, items in uses.items() for name, e in items
            if e['classified'] and not e.get('ordered') and to_oklch(e['color'])[1] > .04]
    by_color = {}
    for name, key, entry in flat:
        by_color.setdefault(entry['color'], []).append((name, key, entry))
    for color, items in by_color.items():
        keys = {key for _n, key, _e in items}
        shared = set.intersection(*({n for n, k, _e in items if k == key} for key in keys)) if len(keys) > 1 else set()
        if len(keys) > 1 and len({n for n, _k, _e in items}) > 1 and not shared:
            one = min(keys, key=lambda k: (sum(key == k for _n, key, _e in items), k))   # the rarest takes another colour
            out.append(_finding(WARNING, 'series_same_color', targets([(n, e) for n, k, e in items if k == one]),
                                distinct_color(color, by_color),
                                meaning=labels[one], same=color,
                                where='; '.join(dict.fromkeys(f'{n}: {labels[k]}' for n, k, _e in items))))
    return out


def check_folder(files, rules=None, measure=None):
    """The whole folder: every map against the rules, then the maps against each other.

    measure: function(path) -> colour balance, or None where maps cannot be drawn (no QGIS)."""
    rows, projects = [], []
    for path in files:
        try:
            project = read_project(path)
        except ValueError as exc:
            rows.append({'name': Path(path).name, 'findings': [_finding(UNVERIFIED, 'unreadable', why=str(exc))]})
            continue
        projects.append(project)
        balance = measure(path) if measure and rules and rules['proportions'] else None
        rows.append({'name': Path(path).name, 'findings': check_project(project, rules, balance) if rules else []})
    return {'rules': (rules or {}).get('name') if rules else None, 'projects': rows, 'series': check_series(projects, rules),
            'compared': len(projects)}


def summary(report, tr=lambda s: s):
    found = [f for row in report['projects'] for f in row['findings']] + report['series']
    n = {level: sum(f['level'] == level for f in found) for level in (ERROR, WARNING, UNVERIFIED)}
    return tr('Mappe controllate: {maps} · differenze: {e} · avvisi: {w} · punti non verificati: {u}').format(
        maps=len(report['projects']), e=n[ERROR], w=n[WARNING], u=n[UNVERIFIED])


def report_html(report, tr=lambda s: s):
    def ul(findings):
        return '<ul>' + ''.join(f'<li>{MARKS[f["level"]]} {escape(describe(f, tr))}</li>' for f in findings) + '</ul>' \
            if findings else f'<p>✓ {escape(tr("Nessuna differenza trovata."))}</p>'
    parts = ['<!DOCTYPE html><html><head><meta charset="utf-8"><title>EnviroStyle</title>'
             '<style>body{font:15px/1.5 sans-serif;max-width:900px;margin:40px auto;color:#1f2328}</style></head><body>',
             f'<h1>{escape(tr("Regole di stile e serie coerente"))}</h1>', f'<p>{escape(summary(report, tr))}</p>']
    if report['rules'] is not None:
        parts.append(f'<h2>{escape(tr("Regole"))}: {escape(report["rules"])}</h2>')
        parts += [f'<h3>{escape(row["name"])}</h3>' + ul(row['findings']) for row in report['projects']]
    else:
        parts += [f'<h3>{escape(row["name"])}</h3>' + ul(row['findings']) for row in report['projects'] if row['findings']]
    parts.append(f'<h2>{escape(tr("Serie coerente"))} ({report["compared"]})</h2>' + ul(report['series']))
    parts.append('<p><small>' + escape(tr('Controlla i colori dichiarati nei layer accesi, senza trasparenze ed effetti. '
                                          'I progetti non vengono modificati.')) + '</small></p></body></html>')
    return '\n'.join(parts)


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog='python -m envirostyle.style_rules', description='Check QGIS projects against style rules.')
    parser.add_argument('rules', help='rules file (.json)')
    parser.add_argument('path', help='a .qgs/.qgz project or a folder')
    args = parser.parse_args(argv)
    target = Path(args.path)
    report = check_folder(project_files(target) if target.is_dir() else [target], load_rules(args.rules))
    for row in report['projects'] + [{'name': 'series', 'findings': report['series']}]:
        print(row['name'])
        for finding in row['findings']:
            print('  ', finding['level'].upper(), describe(finding))
    print(summary(report))
    found = [f for row in report['projects'] for f in row['findings']] + report['series']
    return 1 if not report['projects'] or any(f['level'] != WARNING for f in found) else 0


if __name__ == '__main__':
    raise SystemExit(main())
