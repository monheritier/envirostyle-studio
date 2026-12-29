"""SVG files of the user: what is kept, what never gets in."""
import pytest

from envirostyle_qgis.svg_import import read_svg
from envirostyle_qgis.symbol_studio_core import BUILTIN, MAX_SYMBOLS, check_svg, normalize, read_pack, unique_ids, write_pack


def svg(body, head='viewBox="0 0 24 24"'):
    return (f'<?xml version="1.0"?><!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/x.dtd">'
            f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" {head}>{body}</svg>').encode()


def own(drawing, name='Mio'):
    return normalize({**BUILTIN[0], 'id': 'mio', 'name': name, 'shape': 'icon_own', 'svg': drawing['svg'], 'color': drawing['color']})


def test_one_colour_follows_the_palette_and_many_colours_stay():
    one = read_svg(svg('<style>.a{fill:#1d1d1b}</style><g transform="translate(2 2)"><path class="a" d="M0 0h9v9z"/></g>'
                       '<circle cx="5" cy="5" r="2" style="fill:#fff"/>'))
    assert one['follows'] and one['color'] == '#1D1D1B'
    assert 'fill="param(fill) #1D1D1B"' in one['svg'] and 'fill="param(outline) #FFFFFF"' in one['svg'] and 'translate(2 2)' in one['svg']
    many = read_svg(svg('<path fill="red" d="M0 0h9v9z"/><path fill="rgb(0, 0, 255)" d="M9 9h9v9z"/>'))
    assert not many['follows'] and 'param(' not in many['svg'] and '#FF0000' in many['svg'] and '#0000FF' in many['svg']
    line = read_svg(svg('<path d="M20 6 9 17"/>', 'width="24" height="24" fill="none" stroke="currentColor" stroke-width="2"'))
    assert 'fill="none" stroke="param(fill) #000000"' in line['svg'] and 'stroke-width="2"' in line['svg']


def test_nothing_but_shapes_gets_in():
    drawing = read_svg(svg('<script>alert(1)</script><path onclick="x()" d="M0 0h9v9z"/><image xlink:href="http://x.example/a.png"/>'
                           '<text>ciao</text><use xlink:href="other.svg#a"/><path d="url(http://x.example)" />'))
    assert not any(word in drawing['svg'] for word in ('script', 'onclick', 'x.example', 'ciao', 'href', 'url'))
    assert drawing['left_out'] == ['elementi collegati', 'immagini', 'script', 'testi']
    shape = b'<svg viewBox="0 0 9 9"><g style="&a;"><path d="M0 0h9v9z"/></g></svg>'
    assert '#FF0000' in read_svg(b'<!DOCTYPE svg [<!ENTITY a "fill:#f00">]>' + shape)['svg']           # old Illustrator files
    for bad in (b'<!DOCTYPE svg [<!ENTITY b "x"><!ENTITY a "&b;&b;">]>' + shape, b'<!DOCTYPE svg [<!ENTITY a SYSTEM "file:///c:/x">]>' + shape,
                b'<!DOCTYPE svg [<!ENTITY a "' + b'x' * 500 + b'">]>' + shape.replace(b'&a;', b'&a;' * 9000), svg('<text>solo testo</text>'), b'<html/>', b'\x00\x01',
                svg('<path d="M0 0h9v9z"/>', ''), svg('<g>' * 60 + '<path d="M0 0h9v9z"/>' + '</g>' * 60)):
        with pytest.raises(ValueError):
            read_svg(bad)
    for bad in ('<svg xmlns="http://www.w3.org/2000/svg"><image/></svg>', '<svg xmlns="http://www.w3.org/2000/svg"><path d="M0" onload="x"/></svg>',
                '<svg xmlns="http://www.w3.org/2000/svg"><path fill="url(#a)"/></svg>'):
        with pytest.raises(ValueError):
            check_svg(bad)


def test_the_drawing_travels_in_a_pack_and_the_symbols_of_the_plugin_do_not_fill_the_library(tmp_path):
    mine = own(read_svg(svg('<path d="M0 0h9v9z"/>')))
    write_pack(tmp_path / 'a.envirostylepack', 'Prova', 'Io', 'CC0-1.0', [mine])
    _manifest, symbols = read_pack(tmp_path / 'a.envirostylepack')
    assert symbols[0]['svg'] == mine['svg']
    taken = {s['id'] for s in BUILTIN}
    assert len(taken) > MAX_SYMBOLS and len(unique_ids(symbols, [mine], taken)) == 2
    assert unique_ids([BUILTIN[0]], [], taken)[0]['id'] == BUILTIN[0]['id'] + '-2'
    with pytest.raises(ValueError):
        normalize({**mine, 'svg': mine['svg'].replace('<path', '<script')})
