"""Bridge EnviroStyle palettes to QGIS' own style system.

* install_palettes()  -> Style Manager: colour ramps + fill/line symbols,
                          tagged "EnviroStyle" and by palette name;
* register_color_schemes() -> palettes appear in every QGIS colour button;
* export_style_xml()  -> standard QGIS style XML (Style Manager import);
* export_resource_sharing_repo() -> a ready-to-publish QGIS Resource Sharing
  repository (metadata.ini + collections/<id>/symbol + preview + license).

Everything uses the public QGIS API: users edit installed items with the
native Style Manager, and nothing depends on EnviroStyle being installed.
"""
from __future__ import annotations

from pathlib import Path
import re
import shutil

from qgis.PyQt.QtGui import QColor
from qgis.core import (QgsApplication, QgsFillSymbol, QgsGradientColorRamp, QgsLineSymbol,
                       QgsPresetSchemeColorRamp, QgsSimpleLineSymbolLayer, QgsStyle,
                       QgsUserColorScheme)

from .envirostyle.tokens import ROLE_LABELS, OUTLINE_WIDTH_MM, ROAD_WIDTH_MM, to_gpl

TAG = 'EnviroStyle'
AREA_ROLES = ('water', 'green', 'built', 'accent')


def _name(palette, suffix):
    return f"EnviroStyle · {palette['name']} · {suffix}"


def fill_symbol(fill, outline=None):
    symbol = QgsFillSymbol.createSimple({'color': fill, 'outline_style': 'no'})
    if outline:
        line = QgsSimpleLineSymbolLayer(QColor(outline), OUTLINE_WIDTH_MM)
        symbol.appendSymbolLayer(line)
    return symbol


def line_symbol(color):
    return QgsLineSymbol.createSimple({'line_color': color, 'line_width': str(ROAD_WIDTH_MM),
                                       'line_width_unit': 'MM', 'capstyle': 'round',
                                       'joinstyle': 'round'})


def tag_enabled():
    """The "EnviroStyle" tag on installed items is optional (on by default, the choice is remembered)."""
    from qgis.PyQt.QtCore import QSettings
    return str(QSettings('EnviroStyle', 'Studio').value('style_manager_tag', True)).lower() in ('true', '1')


def set_tag_enabled(on):
    from qgis.PyQt.QtCore import QSettings
    QSettings('EnviroStyle', 'Studio').setValue('style_manager_tag', bool(on))


def palette_items(palette, tag=True):
    """Yield (kind, name, object, tags) for one vocabulary entry."""
    tags = ([TAG] if tag else []) + [palette['name']]
    if palette.get('variant') == 'high_contrast':
        tags.append('alto contrasto')
    roles = palette['map_roles']
    outlines = palette.get('outlines') or {}
    swatches = [QColor(s['hex']) for s in palette.get('swatches', [])]
    if swatches:
        yield ('ramp', _name(palette, 'campioni'),
               _preset_ramp([(c, c.name().upper()) for c in swatches]), tags + ['campioni'])
        ordered = sorted(swatches, key=lambda c: c.lightnessF(), reverse=True)
        yield ('ramp', _name(palette, 'gradiente'),
               QgsGradientColorRamp(ordered[0], ordered[-1], False,
                                    [_stop(i / (len(ordered) - 1), c) for i, c in enumerate(ordered)][1:-1]
                                    if len(ordered) > 2 else []), tags + ['gradiente'])
    role_colors = [(QColor(roles[r]), ROLE_LABELS.get(r, r)) for r in roles]
    yield ('ramp', _name(palette, 'ruoli'), _preset_ramp(role_colors), tags + ['ruoli'])
    for role in AREA_ROLES:
        if role in roles:
            yield ('symbol', _name(palette, ROLE_LABELS[role]), fill_symbol(roles[role], outlines.get(role)),
                   tags + [ROLE_LABELS[role]])
    if 'roads' in roles:
        yield ('symbol', _name(palette, ROLE_LABELS['roads']), line_symbol(roles['roads']),
               tags + [ROLE_LABELS['roads']])


def _preset_ramp(named_colors):
    ramp = QgsPresetSchemeColorRamp([c for c, _ in named_colors])
    ramp.setColors(named_colors)   # keeps role names visible in the ramp
    return ramp


def _stop(offset, color):
    from qgis.core import QgsGradientStop
    return QgsGradientStop(offset, color)


def install_palettes(palettes, style=None, *, update=True, tag=True):
    """Add palettes to a QgsStyle (default: the user's Style Manager)."""
    style = style or QgsStyle.defaultStyle()
    counts = {'ramps': 0, 'symbols': 0}
    for palette in palettes:
        for kind, name, obj, tags in palette_items(palette, tag):
            if kind == 'ramp':
                if name in style.colorRampNames():
                    if not update:
                        continue
                    style.removeColorRamp(name)
                ok = style.addColorRamp(name, obj, False) and style.saveColorRamp(name, obj, False, tags)
                counts['ramps'] += bool(ok)
            else:
                if name in style.symbolNames():
                    if not update:
                        continue
                    style.removeSymbol(name)
                ok = style.addSymbol(name, obj, False) and style.saveSymbol(name, obj, False, tags)
                counts['symbols'] += bool(ok)
    return counts


def uninstall_palettes(style=None):
    """Remove every item tagged EnviroStyle, or installed without the tag (their names start with
    "EnviroStyle · "). Returns the number removed."""
    style = style or QgsStyle.defaultStyle()
    removed = 0
    for name in [n for n in style.symbolNames() if n.startswith('EnviroStyle · ')]:
        removed += bool(style.removeSymbol(name))
    for name in [n for n in style.colorRampNames() if n.startswith('EnviroStyle · ')]:
        removed += bool(style.removeColorRamp(name))
    for name in list(style.symbolsWithTag(QgsStyle.StyleEntity.SymbolEntity, style.tagId(TAG))):
        removed += bool(style.removeSymbol(name))
    for name in list(style.symbolsWithTag(QgsStyle.StyleEntity.ColorrampEntity, style.tagId(TAG))):
        removed += bool(style.removeColorRamp(name))
    return removed


def _safe(text):
    return re.sub(r'[^A-Za-z0-9 _.-]+', '', str(text)).strip() or 'palette'


def register_color_schemes(palettes):
    """Write .gpl palettes to the profile and show them in colour buttons."""
    registry = QgsApplication.colorSchemeRegistry()
    existing = {s.schemeName(): s for s in registry.schemes()}
    added = []
    for palette in palettes:
        scheme_name = f"EnviroStyle - {palette['name']}"
        if scheme_name in existing:
            scheme = existing[scheme_name]
        else:
            scheme = QgsUserColorScheme(_safe(scheme_name) + '.gpl')
            scheme.setName(scheme_name)
            registry.addColorScheme(scheme)
        colors = [(QColor(hx), ROLE_LABELS.get(role, role)) for role, hx in palette['map_roles'].items()]
        colors += [(QColor(hx), f'{ROLE_LABELS.get(role, role)} contorno')
                   for role, hx in (palette.get('outlines') or {}).items()]
        scheme.setColors(colors)
        if hasattr(scheme, 'setShowSchemeInMenu'):
            scheme.setShowSchemeInMenu(True)
        added.append(scheme_name)
    return added


def _memory_style(palettes):
    style = QgsStyle()
    style.createMemoryDatabase()
    install_palettes(palettes, style)
    return style


def export_style_xml(palettes, filename):
    """Export a standard QGIS style XML (Style Manager > Import)."""
    style = _memory_style(palettes)
    if not style.exportXml(str(filename)):
        raise RuntimeError(f'Esportazione XML non riuscita: {style.errorString()}')
    return Path(filename)


def _preview_png(palettes, filename, size=96):
    """Swatch strip (one row per palette) for the Resource Sharing preview."""
    from qgis.PyQt.QtGui import QImage, QPainter
    rows = palettes[:12]
    image = QImage(size * 6, max(1, len(rows)) * (size // 3), QImage.Format.Format_ARGB32)
    image.fill(QColor('#FFFFFF'))
    painter = QPainter(image)
    for r, palette in enumerate(rows):
        for c, hx in enumerate(list(palette['map_roles'].values())[:6]):
            painter.fillRect(c * size, r * (size // 3), size, size // 3, QColor(hx))
    painter.end()
    image.save(str(filename))
    return Path(filename)


def export_resource_sharing_repo(palettes, folder, *, collection_id='envirostyle_palettes',
                                 name='EnviroStyle palettes', author='', email='',
                                 description='', license_name='CC BY 4.0',
                                 license_text=None, qgis_minimum_version='3.34'):
    """Create a QGIS Resource Sharing repository on disk.

    Push the folder to GitHub/GitLab (or serve it) and colleagues add its URL in
    Plugins > Resource Sharing > Settings. Updates reach them with "Reload".
    """
    if not author.strip():
        raise ValueError('Indica un autore: Resource Sharing lo richiede nei metadati.')
    if not re.fullmatch(r'[a-z][a-z0-9_]{2,63}', collection_id):
        raise ValueError('ID collezione: minuscole, numeri e underscore.')
    root = Path(folder)
    coll = root / 'collections' / collection_id
    if coll.exists():
        shutil.rmtree(coll)
    (coll / 'symbol').mkdir(parents=True)
    (coll / 'preview').mkdir()
    (coll / 'palettes').mkdir()
    export_style_xml(palettes, coll / 'symbol' / f'{collection_id}.xml')
    _preview_png(palettes, coll / 'preview' / 'swatches.png')
    for palette in palettes:
        (coll / 'palettes' / f"{_safe(palette['id'])}.gpl").write_text(to_gpl(palette), encoding='utf-8')
    (coll / 'license.txt').write_text(license_text or (
        f'{name} - {author}\nLicenza: {license_name}\n'
        'Palette di design per mappe di base: non sono scale scientifiche.\n'), encoding='utf-8')
    desc = description or (f'{len(palettes)} palette EnviroStyle come simboli e color ramp '
                           'per lo Style Manager di QGIS, con varianti ad alto contrasto.')
    tags = 'cartography,palettes,color ramps,accessibility,EnviroStyle'
    meta = root / 'metadata.ini'
    sections = {}
    if meta.exists():  # keep other collections already in the repository
        import configparser
        cp = configparser.ConfigParser(interpolation=None)
        cp.read(meta, encoding='utf-8')
        sections = {s: dict(cp[s]) for s in cp.sections()}
    ids = [i.strip() for i in sections.get('general', {}).get('collections', '').split(',') if i.strip()]
    if collection_id not in ids:
        ids.append(collection_id)
    sections['general'] = {'collections': ','.join(ids)}
    entry = {'name': name, 'author': author, 'tags': tags, 'description': desc.replace('\n', ' '),
             'qgis_minimum_version': qgis_minimum_version, 'preview': 'preview/swatches.png',
             'license': license_name, 'license_file': 'license.txt'}
    if email:
        entry['email'] = email
    sections[collection_id] = entry
    lines = []
    for section in ['general'] + [s for s in sections if s != 'general']:
        lines.append(f'[{section}]')
        lines += [f'{k}={v}' for k, v in sections[section].items()]
        lines.append('')
    meta.write_text('\n'.join(lines), encoding='utf-8')
    readme = root / 'README.md'
    if not readme.exists():
        readme.write_text(
            f'# {name}\n\nRepository QGIS Resource Sharing generato da EnviroStyle Studio.\n\n'
            '1. Pubblica questa cartella su GitHub/GitLab.\n'
            '2. In QGIS: Plugin > Resource Sharing > Impostazioni > Aggiungi repository (URL del repo).\n'
            f'3. Installa la collezione "{name}": simboli e color ramp compaiono nello Style Manager.\n',
            encoding='utf-8')
    return root


def export_qml(palette, folder):
    """One QGIS layer style (.qml) per role: load it from Layer Properties >
    Style > Load Style, or with layer.loadNamedStyle(path)."""
    from qgis.core import QgsSingleSymbolRenderer, QgsVectorLayer
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    roles = palette['map_roles']
    outlines = palette.get('outlines') or {}
    base = _safe(palette['id'])
    paths = []
    for role in AREA_ROLES + ('roads',):
        if role not in roles:
            continue
        if role == 'roads':
            layer = QgsVectorLayer('LineString?crs=EPSG:4326', role, 'memory')
            symbol = line_symbol(roles[role])
        else:
            layer = QgsVectorLayer('Polygon?crs=EPSG:4326', role, 'memory')
            symbol = fill_symbol(roles[role], outlines.get(role))
        layer.setRenderer(QgsSingleSymbolRenderer(symbol))
        path = folder / f'{base}_{role}.qml'
        message, ok = layer.saveNamedStyle(str(path))
        if not ok:
            raise RuntimeError(f'QML non salvato ({role}): {message}')
        paths.append(path)
    return paths
