"""An SVG file of the user becomes a sign of Symbol Studio: only plain shapes, written again from scratch.

Nothing of the file is kept as it is. Shapes, transforms and colours are read and written in a new, small SVG that
travels inside the QGIS style; scripts, links, images, fonts and everything unknown stay out. No QGIS or Qt here.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET  # nosec B405 - files with entities are read in _text_of(), never by the parser

from .symbol_studio_core import MAX_SVG, SVG_NUMBERS, SVG_SHAPES, check_svg

MAX_FILE = 2 * 1024 * 1024
_MOST = 2000                    # shapes, after the copies made by <use>
_PAINT = ('fill', 'stroke')
_INHERITED = (*_PAINT, 'fill-rule', 'fill-opacity', 'stroke-opacity', 'stroke-width', 'stroke-linecap', 'stroke-linejoin', 'stroke-miterlimit',
              'stroke-dasharray', 'visibility')
_SILENT = {'title', 'desc', 'metadata', 'defs', 'style', 'namedview', 'lineargradient', 'radialgradient'}
# what is left out, in the words of the panel (translated there)
_LEFT_OUT = {'text': 'testi', 'image': 'immagini', 'script': 'script', 'clippath': 'ritagli', 'mask': 'maschere', 'filter': 'filtri'}
_COLOURS = {'black': '#000000', 'white': '#FFFFFF', 'red': '#FF0000', 'green': '#008000', 'blue': '#0000FF', 'yellow': '#FFFF00',
            'orange': '#FFA500', 'gray': '#808080', 'grey': '#808080', 'currentcolor': '#000000'}
_PARAM = re.compile(r'param\((fill|outline|stroke)[a-z-]*\)\s*(.*)', re.S)


def _text_of(raw):
    if len(raw) > MAX_FILE:
        raise ValueError('Il file SVG è troppo grande.')
    for coding in ('utf-16',) if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else ('utf-8-sig', 'latin-1'):
        try:
            text = raw.decode(coding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError('Il file non è un SVG leggibile.')
    text = re.sub(r'^\s*<\?xml.*?\?>', '', text, count=1, flags=re.S)
    text = re.sub(r'<!DOCTYPE[^\[<>]*>', '', text, count=1)        # the plain one of many drawing programs is harmless
    # old Illustrator files give names to pieces of text: put back here, only plain ones, and never more than a file's worth
    names = re.match(r'\s*(?:<!--.*?-->\s*)*<!DOCTYPE[^\[<>]*\[((?:\s*<!ENTITY\s+[\w.-]+\s+"[^"&<%]{0,500}"\s*>)*)\s*\]\s*>', text, re.S)
    if names:
        text = text[names.end():]
        pieces = re.findall(r'<!ENTITY\s+([\w.-]+)\s+"([^"]*)"', names.group(1))
        if sum(text.count(f'&{name};') * len(value) for name, value in pieces) > MAX_FILE:
            raise ValueError('Il file SVG è troppo grande.')
        for name, value in pieces:
            text = text.replace(f'&{name};', value)
    if '<!DOCTYPE' in text.upper() or '<!ENTITY' in text.upper():
        raise ValueError('Il file contiene dichiarazioni non ammesse: salvalo come «SVG semplice» e riprova.')
    return text


def _local(tag):
    return tag.rsplit('}', 1)[-1].lower() if isinstance(tag, str) else ''


def _declarations(text):
    out = {}
    for part in re.sub(r'/\*.*?\*/', '', text or '', flags=re.S).split(';'):
        name, colon, value = part.partition(':')
        if colon:
            out[name.strip().lower()] = value.replace('!important', '').strip()
    return out


class _Reader:
    def __init__(self, root, named):
        self.named, self.count, self.left_out, self.used = named, 0, set(), {}
        self.ids = {e.get('id'): e for e in root.iter() if e.get('id')}
        self.classes = {}
        for sheet in (e for e in root.iter() if _local(e.tag) == 'style'):
            for names, body in re.findall(r'([^{}]+)\{([^{}]*)\}', re.sub(r'/\*.*?\*/', '', sheet.text or '', flags=re.S)):
                for name in names.split(','):
                    if re.fullmatch(r'\.[\w-]+', name.strip()):
                        self.classes.setdefault(name.strip()[1:], {}).update(_declarations(body))

    def colour(self, value):
        """'none', '#RRGGBB' or 'param(fill) #RRGGBB'."""
        value = (value or '').strip()
        param = _PARAM.match(value)
        if param:
            base = self.colour(param.group(2) or 'black')
            return f"param({'fill' if param.group(1) == 'fill' else 'outline'}) {'#000000' if base == 'none' else base}"
        low = value.lower()
        if low in ('none', 'transparent', ''):
            return 'none'
        if low.startswith('url('):
            self.left_out.add('sfumature')
            return self._first_stop(low)
        if re.fullmatch(r'#[0-9a-f]{3,4}', low):
            return '#' + ''.join(c * 2 for c in low[1:4]).upper()
        if re.fullmatch(r'#[0-9a-f]{6}([0-9a-f]{2})?', low):
            return low[:7].upper()
        numbers = re.fullmatch(r'rgba?\(([^)]*)\)', low)
        if numbers:
            parts = re.findall(r'(\d+\.?\d*)(%?)', numbers.group(1))[:3]
            if len(parts) == 3:
                return '#' + ''.join(f'{min(255, round(float(n) * (2.55 if percent else 1))):02X}' for n, percent in parts)
        found = _COLOURS.get(low) or (self.named(low) if self.named else None)
        return found.upper() if found and re.fullmatch(r'#[0-9a-fA-F]{6}', found) else '#808080'

    def _first_stop(self, value, depth=0):
        target = self.ids.get(value[4:].strip(' )"\'').lstrip('#')) if value.startswith('url(') else self.ids.get(value.lstrip('#'))
        if target is None:                    # the ids were written in lower case above: look again, whatever the case
            wanted = re.sub(r'^url\(|[)"\'# ]', '', value)
            target = next((e for i, e in self.ids.items() if i.lower() == wanted), None)
        if target is None:
            return '#808080'
        for stop in target.iter():
            if _local(stop.tag) == 'stop':
                return self.colour({**dict(stop.attrib), **_declarations(stop.get('style'))}.get('stop-color', 'black'))
        link = next((v for k, v in target.attrib.items() if _local(k) == 'href'), '')
        return self._first_stop(link.lower(), depth + 1) if link and depth < 5 else '#808080'

    def style(self, element):
        out = {k: v for k, v in element.attrib.items() if k in _INHERITED or k in ('opacity', 'display')}
        for name in (element.get('class') or '').split():
            out.update(self.classes.get(name, {}))
        out.update(_declarations(element.get('style')))
        return out

    def _number(self, name, value):
        param = re.match(r'param\([a-z-]*\)\s*(.*)', value or '')
        value = (param.group(1) if param else value or '').strip()
        return f' {name}="{value}"' if value and SVG_NUMBERS.fullmatch(value) and 'url' not in value.lower() else ''

    def walk(self, element, above, depth=0):
        """The SVG text of an element, or '' when nothing of it can be drawn."""
        tag = _local(element.tag)
        if tag in _SILENT or not tag:
            return ''
        if depth > 40 or self.count > _MOST:
            raise ValueError('Il disegno è troppo complesso per un simbolo: semplificalo e riprova.')
        own = self.style(element)
        if own.get('display') == 'none':
            return ''
        if own.get('clip-path') or element.get('clip-path') or own.get('mask') or element.get('mask'):
            self.left_out.add('ritagli')
        style = {**above, **{k: v for k, v in own.items() if k in _INHERITED and v != 'inherit'}}
        moved = self._number('transform', element.get('transform')) + self._number('opacity', own.get('opacity'))
        if tag == 'use':
            link = next((v for k, v in element.attrib.items() if _local(k) == 'href'), '')
            target = self.ids.get(link[1:]) if link.startswith('#') else None
            if target is None or _local(target.tag) not in {'g', *SVG_SHAPES}:
                self.left_out.add('elementi collegati')
                return ''
            inside = self.walk(target, style, depth + 1)
            step = self._number('transform', f"translate({element.get('x') or 0} {element.get('y') or 0})")
            return f'<g{moved}><g{step}>{inside}</g></g>' if inside else ''
        if tag in ('g', 'a', 'switch', 'svg'):
            inside = ''.join(self.walk(child, style, depth + 1) for child in element)
            return f'<g{moved}>{inside}</g>' if inside else ''
        if tag not in SVG_SHAPES:
            self.left_out.add(_LEFT_OUT.get(tag, 'altri elementi'))
            return ''
        if style.get('visibility') in ('hidden', 'collapse'):
            return ''
        paint = {k: self.colour(style.get(k, 'black' if k == 'fill' else 'none')) for k in _PAINT}
        if tag == 'line':
            paint['fill'] = 'none'
        if set(paint.values()) == {'none'}:
            return ''
        self.count += 1
        out = f'<{tag}{moved}'
        for name in SVG_SHAPES[tag]:
            out += self._number(name, element.get(name))
        for name in _PAINT:
            out += f' {name}="{paint[name]}"'
            if paint[name] != 'none':
                self.used[paint[name]] = self.used.get(paint[name], 0) + 1
        for name in _INHERITED[2:-1]:
            if name.startswith('fill') or paint['stroke'] != 'none':
                out += self._number(name, style.get(name))
        return out + '/>'


def _frame(root):
    box = [float(n) for n in re.findall(r'-?\d+\.?\d*(?:e-?\d+)?', root.get('viewBox') or '')]
    if len(box) != 4:
        sides = [re.match(r'\s*(\d+\.?\d*)\s*(px|pt|mm|cm|in)?\s*$', root.get(k) or '') for k in ('width', 'height')]
        box = [0, 0, *(float(m.group(1)) for m in sides if m)]
    if len(box) != 4 or min(box[2:]) <= 0:
        raise ValueError('Il file non dice quanto è grande il disegno (manca «viewBox»).')
    return box


def framed(box, body):
    """The new file: these shapes in this frame."""
    x, y, w, h = (f'{n:.6g}' for n in box)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {w} {h}" width="{w}" height="{h}">{body}</svg>'


def read_svg(raw, named=None):
    """bytes of an SVG file -> {'svg', 'box', 'body', 'color', 'outline_color', 'follows', 'left_out'}.

    A drawing of one colour, alone or with white, follows the palette; one of more colours keeps its own, which often
    mean something. named(name) turns a colour name into '#RRGGBB'. ValueError, in the words of the panel, when it cannot be used."""
    try:
        root = ET.fromstring(_text_of(raw))  # nosec B314 - no entities, limited size
    except ET.ParseError:
        raise ValueError('Il file non è un SVG leggibile.') from None
    if _local(root.tag) != 'svg':
        raise ValueError('Il file non è un SVG leggibile.')
    box, reader = _frame(root), _Reader(root, named)
    top = reader.style(root)
    style = {k: v for k, v in top.items() if k in _INHERITED}
    body = ''.join(reader.walk(child, style) for child in root)
    if not body:
        raise ValueError('Nel file non ci sono forme da disegnare: converti testi e immagini in tracciati e riprova.')
    params = [c for c in reader.used if c.startswith('param(')]
    plain = sorted((c for c in reader.used if not c.startswith('param(')), key=lambda c: (-reader.used[c], c))
    white = [c for c in plain if all(int(c[i:i + 2], 16) >= 0xF0 for i in (1, 3, 5))]
    strong = [c for c in plain if c not in white]
    follows = bool(params) or len(strong) <= 1
    main, second = (strong or plain or ['#3F6FB0'])[0], '#FFFFFF'
    if params:
        main = next((c[-7:] for c in params if c.startswith('param(fill)')), main)
        second = next((c[-7:] for c in params if c.startswith('param(outline)')), second)
    elif follows:
        for colour in plain:
            role = 'fill' if colour == main or not strong else 'outline'
            body = body.replace(f'="{colour}"', f'="param({role}) {colour}"')
    svg = framed(box, body)
    if len(svg) > MAX_SVG:
        raise ValueError('Il disegno è troppo complesso per un simbolo: semplificalo e riprova.')
    return {'svg': check_svg(svg), 'box': box, 'body': body, 'color': main, 'outline_color': second, 'follows': follows,
            'left_out': sorted(reader.left_out)}
