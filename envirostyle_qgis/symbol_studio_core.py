"""EnviroStyle Symbol Studio catalog and self-contained pack format.

This module intentionally has no QGIS/Qt imports. A pack is a ZIP containing
manifest.json and symbols.json only. No code, files, remote links or extraction.
A sign imported from an SVG file is text inside symbols.json: plain shapes only (check_svg).
"""
from __future__ import annotations

import json
import math
import os
import re
import uuid
import xml.etree.ElementTree as ET  # nosec B405 - texts with a DTD are refused in check_svg()
import zipfile
from functools import lru_cache
from pathlib import Path

FORMAT = 'envirostyle-symbol-pack/1'
KINDS = ('point', 'line', 'polygon')
# drawn for EnviroStyle: (plate, sign) on a 100 x 100 square; the sign is cut out of nothing, so it needs no file
_PLATE = '<rect x="6" y="6" width="88" height="88" rx="16"'
ICONS = {
    'icon_school': (_PLATE, 'M50 25 L87 42 L50 59 L13 42 Z M29 54 L50 63.5 L71 54 V67 Q50 80 29 67 Z M79 47 H83.5 V68 H79 Z'),
    'icon_stop': ('<circle cx="50" cy="50" r="44"', 'M36 23 H64 Q72 23 72 31 V67 H67 V74 H59 V67 H41 V74 H33 V67 H28 V31 Q28 23 36 23 Z '
                  'M34 33 V48 H66 V33 Z M34 55 V61 H41 V55 Z M59 55 V61 H66 V55 Z'),
    'icon_parking': (_PLATE, 'M34 22 H55 A17.5 17.5 0 0 1 55 57 H46 V78 H34 Z M46 33 V46 H54 A6.5 6.5 0 0 0 54 33 Z'),
    # the H of the road signs: a red cross, or a white one on red, is a protected emblem
    'icon_hospital': (_PLATE, 'M27 22 H40 V43.5 H60 V22 H73 V78 H60 V55.5 H40 V78 H27 Z'),
    'icon_station': (_PLATE, 'M40 18 H60 Q72 18 72 31 V57 Q72 66 63 66 H37 Q28 66 28 57 V31 Q28 18 40 18 Z M36 29 V44 H47.5 V29 Z '
                     'M52.5 29 V44 H64 V29 Z M36 52 V58 H42 V52 Z M58 52 V58 H64 V52 Z M37 70 H45 L36 83 H27 Z M55 70 H63 L73 83 H64 Z'),
    'icon_monument': (_PLATE, 'M50 18 L83 36 V42 H17 V36 Z M24 46 H33 V68 H24 Z M45.5 46 H54.5 V68 H45.5 Z M67 46 H76 V68 H67 Z M17 72 H83 V80 H17 Z'),
    # geology, landslides and civil protection: drawn here too, on the blue plates of the national and UN symbols
    'icon_borehole': ('<circle cx="50" cy="50" r="42"', 'M50 50 V11 A39 39 0 0 1 89 50 Z M50 50 V89 A39 39 0 0 1 11 50 Z'),
    # the long side is the strike, the short one points where the bed goes down: north until a field turns it
    'icon_bedding': ('<path d="M6 45 H45 V22 H55 V45 H94 V55 H6 Z"', ''),
    'icon_landslide': (_PLATE, 'M14 84 V24 H28 Q36 62 86 72 V84 Z M40 32 a8 8 0 1 0 16 0 a8 8 0 1 0 -16 0 Z M59 50 a7 7 0 1 0 14 0 a7 7 0 1 0 -14 0 Z M39 52 a5 5 0 1 0 10 0 a5 5 0 1 0 -10 0 Z'),
    'icon_assembly': (_PLATE, 'M20 36 a7 7 0 1 0 14 0 a7 7 0 1 0 -14 0 Z M17 56 Q17 46 27 46 Q37 46 37 56 V79 H17 Z M66 36 a7 7 0 1 0 14 0 a7 7 0 1 0 -14 0 Z M63 56 Q63 46 73 46 Q83 46 83 56 V79 H63 Z M41 27 a9 9 0 1 0 18 0 a9 9 0 1 0 -18 0 Z M39 50 Q39 39 50 39 Q61 39 61 50 V86 H39 Z'),
    'icon_camp': (_PLATE, 'M50 21 L85 72 H60 L50 54 L40 72 H15 Z M13 77 H87 V83 H13 Z'),
    'icon_staging': (_PLATE, 'M12 32 H57 V62 H12 Z M61 41 H75 L88 53 V62 H61 Z M20 72 a8 8 0 1 0 16 0 a8 8 0 1 0 -16 0 Z M65 72 a8 8 0 1 0 16 0 a8 8 0 1 0 -16 0 Z'),
    'icon_gate': (_PLATE, 'M12 32 H88 V50 H12 Z M22 47 L34 35 H42 L30 47 Z M43 47 L55 35 H63 L51 47 Z M64 47 L76 35 H84 L72 47 Z '
                  'M22 54 H29 V80 H22 Z M71 54 H78 V80 H71 Z'),
    'icon_hydrant': (_PLATE, 'M37 31 Q37 17 50 17 Q63 17 63 31 Z M33 34 H67 V40 H33 Z M38 43 H62 V73 H38 Z M44 56 a6 6 0 1 0 12 0 a6 6 0 1 0 -12 0 Z '
                     'M26 49 H35 V63 H26 Z M65 49 H74 V63 H65 Z M31 76 H69 V83 H31 Z'),
    # farms and archaeology
    'icon_farm': (_PLATE, 'M50 15 L85 34 V82 H65 V53 H35 V82 H15 V34 Z M40 58 H60 V82 H40 Z'),
    'icon_livestock': (_PLATE, 'M35 33 H65 L62 66 Q60 83 50 83 Q40 83 38 66 Z M13 36 Q23 29 32 37 L33 47 Q19 48 13 36 Z M87 36 Q77 29 68 37 L67 47 Q81 48 87 36 Z '
                       'M35 30 Q23 26 25 13 Q33 22 45 23 V30 Z M65 30 Q77 26 75 13 Q67 22 55 23 V30 Z M40 49 a3 3 0 1 0 6 0 a3 3 0 1 0 -6 0 Z M54 49 a3 3 0 1 0 6 0 a3 3 0 1 0 -6 0 Z'),
    'icon_beehive': (_PLATE, 'M36 20 Q50 10 64 20 L67 28 H33 Z M30 32 H70 L74 44 H26 Z M24 48 H76 L79 60 H21 Z M19 64 H81 V79 H58 A8 8 0 0 0 42 79 H19 Z'),
    'icon_trowel': (_PLATE, 'M43 15 Q43 11 50 11 Q57 11 57 15 V35 H43 Z M47 38 H53 V47 Q64 47 72 51 L50 89 L28 51 Q36 47 47 47 Z'),
    'icon_amphora': (_PLATE, 'M41 14 H59 V20 H56 V32 Q71 40 69 56 Q67 72 55 81 V87 H45 V81 Q33 72 31 56 Q29 40 44 32 V20 H41 Z '
                     'M41 23 Q22 24 27 46 L32 42 Q30 30 41 29 Z M59 23 Q78 24 73 46 L68 42 Q70 30 59 29 Z'),
    'icon_tomb': (_PLATE, 'M30 74 V40 A20 20 0 0 1 70 40 V74 Z M18 78 H82 V85 H18 Z M40 40 H60 V46 H40 Z M40 52 H60 V58 H40 Z'),
    'icon_hut': (_PLATE, 'M50 14 L88 56 H12 Z M22 61 H78 V83 H58 V68 H42 V83 H22 Z'),
    'icon_dolmen': (_PLATE, 'M14 27 L85 22 L90 38 L12 43 Z M23 47 H38 V83 H19 Z M62 46 H79 L83 83 H64 Z'),
    'icon_tower': (_PLATE, 'M26 16 H38 V26 H44 V16 H56 V26 H62 V16 H74 V41 H68 V84 H58 V66 H42 V84 H32 V41 H26 Z'),
    # ecology and sea
    'icon_fauna': (_PLATE, 'M50 46.2 Q62.6 47.6 68.9 63 Q72.4 78.4 58.4 75.6 Q50 72.1 41.6 75.6 Q27.6 78.4 31.1 63 Q37.4 47.6 50 46.2 Z M17.8 44.1 a6.3 8.4 0 1 0 12.6 0 a6.3 8.4 0 1 0 -12.6 0 Z M33.2 28.7 a7 9.8 0 1 0 14 0 a7 9.8 0 1 0 -14 0 Z M52.8 28.7 a7 9.8 0 1 0 14 0 a7 9.8 0 1 0 -14 0 Z M69.6 44.1 a6.3 8.4 0 1 0 12.6 0 a6.3 8.4 0 1 0 -12.6 0 Z'),
    'icon_flora': (_PLATE, 'M42.4 21 a7.6 7.6 0 1 0 15.2 0 a7.6 7.6 0 1 0 -15.2 0 Z M55.7 30.7 a7.6 7.6 0 1 0 15.2 0 a7.6 7.6 0 1 0 -15.2 0 Z M50.6 46.3 a7.6 7.6 0 1 0 15.2 0 a7.6 7.6 0 1 0 -15.2 0 Z M34.2 46.3 a7.6 7.6 0 1 0 15.2 0 a7.6 7.6 0 1 0 -15.2 0 Z M29.1 30.7 a7.6 7.6 0 1 0 15.2 0 a7.6 7.6 0 1 0 -15.2 0 Z M45.5 35 a4.5 4.5 0 1 0 9 0 a4.5 4.5 0 1 0 -9 0 Z M47 58 H53 V70 Q60 60 74 60 Q70 76 53 78 V86 H47 V78 Q30 76 26 60 Q40 60 47 70 Z'),
    'icon_nest': (_PLATE, 'M23 39 a8 11 0 1 0 16 0 a8 11 0 1 0 -16 0 Z M42 36 a8 11 0 1 0 16 0 a8 11 0 1 0 -16 0 Z M61 39 a8 11 0 1 0 16 0 a8 11 0 1 0 -16 0 Z M12 54 H88 V60 H12 Z M16 64 H84 Q80 73 71 77 H29 Q20 73 16 64 Z'),
    'icon_invasive': ('<path d="M50 7 L95 89 H5 Z" stroke-linejoin="round"', 'M47 82 V62 Q30 62 27 48 Q42 46 48 55 Q50 36 68 34 Q70 52 53 58 V82 Z'),
    'icon_crossing': (_PLATE, 'M50 33.2 Q58.3 34.1 62.4 44.2 Q64.7 54.3 55.5 52.5 Q50 50.2 44.5 52.5 Q35.3 54.3 37.6 44.2 Q41.7 34.1 50 33.2 Z M28.8 31.8 a4.1 5.5 0 1 0 8.3 0 a4.1 5.5 0 1 0 -8.3 0 Z M39 21.7 a4.6 6.4 0 1 0 9.2 0 a4.6 6.4 0 1 0 -9.2 0 Z M51.8 21.7 a4.6 6.4 0 1 0 9.2 0 a4.6 6.4 0 1 0 -9.2 0 Z M62.9 31.8 a4.1 5.5 0 1 0 8.3 0 a4.1 5.5 0 1 0 -8.3 0 Z M10 62 H90 V84 H10 Z M18 71 H32 V75 H18 Z M43 71 H57 V75 H43 Z M68 71 H82 V75 H68 Z'),
    'icon_camera': (_PLATE, 'M14 33 H31 L38 23 H62 L69 33 H86 V77 H14 Z M33 54 a17 17 0 1 0 34 0 a17 17 0 1 0 -34 0 Z M41 54 a9 9 0 1 0 18 0 a9 9 0 1 0 -18 0 Z'),
    'icon_mooring': (_PLATE, 'M42 21 a8 8 0 1 0 16 0 a8 8 0 1 0 -16 0 Z M46 21 a4 4 0 1 0 8 0 a4 4 0 1 0 -8 0 Z M25 55 A25 25 0 0 1 75 55 Z M12 66 Q21 56 31 64 T50 64 T69 64 T88 64 V73 Q79 65 69 73 T50 73 T31 73 T12 74 Z'),
    'icon_whale': (_PLATE, 'M50 39 Q40 23 11 21 Q19 46 43 52 Q46 63 40 74 H60 Q54 63 57 52 Q81 46 89 21 Q60 23 50 39 Z M14 78 H86 V84 H14 Z'),
    'icon_turtle': (_PLATE, 'M30 55 a20 24 0 1 0 40 0 a20 24 0 1 0 -40 0 Z M42 20 a8 9 0 1 0 16 0 a8 9 0 1 0 -16 0 Z M50 40 L60 46 V62 L50 69 L40 62 V46 Z M33 35 Q17 24 10 44 Q20 47 29 47 Z M67 35 Q83 24 90 44 Q80 47 71 47 Z '
                    'M32 72 L19 86 L39 80 Z M68 72 L81 86 L61 80 Z'),
    # town planning and tourism
    'icon_crane': (_PLATE, 'M28 82 V31 H15 V23 H28 V13 H36 V23 H86 V31 H76 V45 H70 V31 H36 V82 Z M61 49 H85 V64 H61 Z M17 82 H62 V88 H17 Z'),
    # a photo or a view: the cone looks north until a field turns it
    'icon_view': ('<path d="M50 50 L22 5 Q50 -7 78 5 Z" fill="param(fill) #3F6FB0" fill-opacity=".55" stroke="param(outline) #FFFFFF" stroke-width="3"/>'
                  '<circle cx="50" cy="50" r="13"', ''),
    'icon_signpost': (_PLATE, 'M46 10 H54 V17 H46 Z M20 19 H74 L87 29 L74 39 H20 Z M80 45 V65 H26 L13 55 L26 45 Z M46 67 H54 V89 H46 Z'),
    'icon_backpack': (_PLATE, 'M36 27 V21 Q36 12 50 12 Q64 12 64 21 V27 H56 V21 H44 V27 Z M30 30 H70 Q79 30 79 42 V84 H21 V42 Q21 30 30 30 Z M32 53 V73 H68 V53 Z '
                      'M32 40 V45 H68 V40 Z M12 50 H17 V78 H12 Z M83 50 H88 V78 H83 Z'),
    'icon_spa': (_PLATE, 'M24 14 Q16 23 24 31 Q32 40 24 49 H31 Q39 40 31 31 Q23 23 31 14 Z M46.5 14 Q38.5 23 46.5 31 Q54.5 40 46.5 49 H53.5 Q61.5 40 53.5 31 Q45.5 23 53.5 14 Z M69 14 Q61 23 69 31 Q77 40 69 49 H76 Q84 40 76 31 Q68 23 76 14 Z M12 57 H88 Q84 82 66 82 H34 Q16 82 12 57 Z'),
    'icon_wine': (_PLATE, 'M31 13 H69 Q73 48 54 54 V77 H67 V85 H33 V77 H46 V54 Q27 48 31 13 Z M39 21 L38 31 H62 L61 21 Z'),
    'icon_gondola': (_PLATE, 'M16.6 23.6 L83.4 17.6 V22.9 L53 25.9 V35.8 H69.8 Q77.4 35.8 77.4 44.9 V69.2 Q77.4 78.4 68.2 78.4 H31.8 Q22.6 78.4 22.6 69.2 V44.9 Q22.6 35.8 30.2 35.8 H47 V26.7 L16.6 29 Z M30.2 44.9 V58.6 H46.2 V44.9 Z M53.8 44.9 V58.6 H69.8 V44.9 Z'),
    'icon_canoe': (_PLATE, 'M9 52 Q50 68 91 52 Q82 75 50 75 Q18 75 9 52 Z M26 18 Q36 12 42 20 L62 48 L56 52 L37 26 Q27 28 26 18 Z M14 81 H86 V86 H14 Z'),
    'icon_stars': (_PLATE, 'M52 15 A35 35 0 1 0 86 63 A29 29 0 0 1 52 15 Z M74 18 L78 30 L90 34 L78 38 L74 50 L70 38 L58 34 L70 30 Z'),
}


def _buoy(top, *bands, stripes=False):
    """A sea mark in its own colours (IALA buoyage system, region A): the topmark, the mast and the painted body."""
    left, right, high, low = 37, 63, 46, 90

    def edge(y):                                                  # the body is wider at the water
        return (y - high) / (low - high) * 6

    body, step = '', (right - left if stripes else low - high) / len(bands)
    for i, color in enumerate(bands):
        if stripes:
            x, y = left + i * step, left + (i + 1) * step
            wide = 1 + 12 / (right - left)
            points = (x, high), (y, high), (50 + (y - 50) * wide, low), (50 + (x - 50) * wide, low)
        else:
            a, b = high + i * step, high + (i + 1) * step
            points = (left - edge(a), a), (right + edge(a), a), (right + edge(b), b), (left - edge(b), b)
        body += '<path d="M' + ' L'.join(f'{x:.1f} {y:.1f}' for x, y in points) + f' Z" fill="{color}"/>'
    outline = f'M{left} {high} H{right} L{right + 6} {low} H{left - 6} Z'
    color, sign = top
    return (None, f'<path d="M49 6 H51 V46 H49 Z {outline} {sign}" fill="#FFFFFF" stroke="#FFFFFF" stroke-width="9" stroke-linejoin="round"/>'
            f'<path d="M48.5 6 H51.5 V46 H48.5 Z" fill="#1A1A1A"/>{body}<path d="{outline}" fill="none" stroke="#1A1A1A" stroke-width="2"/>'
            f'<path d="{sign}" fill="{color}" stroke="#1A1A1A" stroke-width="1.5"/>')


_RED, _GREEN, _YELLOW, _BLACK = '#D8232A', '#1E9E4A', '#F7D117', '#1A1A1A'
_CONE = 'M50 {} L63 {} H37 Z'
_CONES = {'north': ((4, 20), (23, 39)), 'east': ((3, 19), (39, 23)), 'south': ((20, 4), (39, 23)), 'west': ((20, 4), (22, 38))}     # (point, base)
_BALL = 'M{} {} a{r} {r} 0 1 0 {d} 0 a{r} {r} 0 1 0 -{d} 0 Z'
ICONS.update({f'icon_buoy_{side}': _buoy((_BLACK, ' '.join(_CONE.format(*cone) for cone in _CONES[side])), *bands) for side, bands in (
    ('north', (_BLACK, _YELLOW)), ('east', (_BLACK, _YELLOW, _BLACK)), ('south', (_YELLOW, _BLACK)), ('west', (_YELLOW, _BLACK, _YELLOW)))})
ICONS.update({
    'icon_buoy_port': _buoy((_RED, 'M39 10 H61 V34 H39 Z'), _RED),
    'icon_buoy_starboard': _buoy((_GREEN, 'M50 8 L65 34 H35 Z'), _GREEN),
    'icon_buoy_danger': _buoy((_BLACK, _BALL.format(41, 11, r=9, d=18) + ' ' + _BALL.format(41, 31, r=9, d=18)), _BLACK, _RED, _BLACK),
    'icon_buoy_safe': _buoy((_RED, _BALL.format(38, 24, r=12, d=24)), _RED, '#FFFFFF', _RED, '#FFFFFF', _RED, stripes=True),
    'icon_buoy_special': _buoy((_YELLOW, 'M36 12 L42 6 L50 16 L58 6 L64 12 L56 21 L64 30 L58 36 L50 26 L42 36 L36 30 L44 21 Z'), _YELLOW),
})
SHAPES = ('circle', 'square', 'diamond', 'triangle', 'star', 'cross', 'cross2', 'pentagon', *ICONS)
# rail: white dashes on top; cased: a road with its border; dual: the same with a line in the middle; ticks: tram sleepers
# one-sided signs stand on the right of the direction the line was drawn in, the rule of the geological maps ("left" turns them)
ONE_SIDED = ('barbs', 'teeth', 'comb', 'push')
LINE_STYLES = ('solid', 'dash', 'dot', 'dash dot', 'rail', 'cased', 'dual', 'ticks', *ONE_SIDED, *(f'{s} left' for s in ONE_SIDED),
               'dextral', 'sinistral', 'bank', 'arrows', 'section', 'hedge', 'stones', 'double dash',
               'paws', 'crosses', 'transect', 'cable', 'pipe', 'blocks', 'lane',
               'planned', 'view', 'front', 'greenway', 'boots', 'horseshoe', 'grapes', 'paddle', 'pluses', 'tracks', 'gondola')
# hatch: coloured lines on a veil of the same colour; debris: small triangles; waves: water that goes and comes; flames: ground the fire went over
FILL_STYLES = ('solid', 'b_diagonal', 'f_diagonal', 'cross', 'dense3', 'hatch', 'debris', 'waves', 'flames',
               'furrows', 'vine', 'olive', 'orchard', 'rice', 'grass', 'grid', 'drops', 'shards', 'bricks', 'grave', 'amphora',
               'dots', 'leaf', 'flower', 'dune', 'mud', 'rocks', 'pebbles', 'seagrass', 'coral', 'fish', 'no_anchor',
               'houses', 'temple', 'factory', 'bag', 'landscape', 'renew', 'no_build', 'snow', 'umbrella', 'tent', 'compass', 'wide')
SIGNED = FILL_STYLES[5:]        # drawn by symbol_studio_qgis, not by a Qt brush
# signs drawn for EnviroStyle and repeated along a line or over an area (100 x 100, one colour)
SIGNS = {
    'dextral': 'M10 36 H90 L62 14 V28 H10 Z M90 64 H10 L38 86 V72 H90 Z',
    'sinistral': 'M90 36 H10 L38 14 V28 H90 Z M10 64 H90 L62 86 V72 H10 Z',
    'waves': 'M4 30 Q20 10 35 26 T66 26 T96 26 V38 Q81 22 66 38 T35 38 T4 42 Z M4 66 Q20 46 35 62 T66 62 T96 62 V74 Q81 58 66 74 T35 74 T4 78 Z',
    'vine': 'M46 8 H54 V30 H46 Z M57 14 Q74 3 86 20 Q70 34 57 24 Z M15 44 a11 11 0 1 0 22 0 a11 11 0 1 0 -22 0 Z M39 44 a11 11 0 1 0 22 0 a11 11 0 1 0 -22 0 Z M63 44 a11 11 0 1 0 22 0 a11 11 0 1 0 -22 0 Z M27 65 a11 11 0 1 0 22 0 a11 11 0 1 0 -22 0 Z M51 65 a11 11 0 1 0 22 0 a11 11 0 1 0 -22 0 Z M39 86 a11 11 0 1 0 22 0 a11 11 0 1 0 -22 0 Z',
    'olive': 'M10 88 Q44 62 86 10 L92 16 Q50 70 16 94 Z M38 60 Q14 54 12 26 Q38 32 44 54 Z M58 40 Q42 24 48 4 Q68 14 66 32 Z M59 56 a13 13 0 1 0 26 0 a13 13 0 1 0 -26 0 Z M39 80 a11 11 0 1 0 22 0 a11 11 0 1 0 -22 0 Z',
    'grass': 'M46 90 Q44 50 50 10 Q56 50 54 90 Z M37 90 Q30 60 10 40 Q38 50 44 90 Z M56 90 Q62 50 90 40 Q70 60 63 90 Z',
    'rice': 'M46 68 Q44 36 50 4 Q56 36 54 68 Z M37 68 Q30 44 12 28 Q38 36 44 68 Z M56 68 Q62 36 88 28 Q70 44 63 68 Z M4 74 H96 V81 H4 Z M20 88 H80 V95 H20 Z',
    'drops': 'M50 6 Q82 48 82 64 A32 32 0 0 1 18 64 Q18 48 50 6 Z M34 62 H42 Q42 76 54 80 V87 Q34 84 34 62 Z',
    'shards': 'M8 32 L38 12 L54 38 L26 54 Z M60 54 L88 42 L94 76 L70 88 Z M18 76 L40 66 L46 92 Z',
    'bricks': 'M0 0 H100 V6 H0 Z M0 50 H100 V56 H0 Z M22 6 H28 V50 H22 Z M72 56 H78 V100 H72 Z',
    'amphora': 'M38 4 H62 V12 H58 V28 Q80 38 76 58 Q72 78 56 88 V96 H44 V88 Q28 78 24 58 Q20 38 42 28 V12 H38 Z',
    'grave': 'M28 80 V42 A22 22 0 0 1 72 42 V80 Z M14 84 H86 V92 H14 Z',
    # ecology and sea
    'paw': 'M50 46 Q68 48 77 70 Q82 92 62 88 Q50 83 38 88 Q18 92 23 70 Q32 48 50 46 Z M4 43 a9 12 0 1 0 18 0 a9 12 0 1 0 -18 0 Z M26 21 a10 14 0 1 0 20 0 a10 14 0 1 0 -20 0 Z M54 21 a10 14 0 1 0 20 0 a10 14 0 1 0 -20 0 Z M78 43 a9 12 0 1 0 18 0 a9 12 0 1 0 -18 0 Z',
    'leaf': 'M12 92 L20 78 Q8 26 88 10 Q92 78 30 84 L20 96 Z M30 74 L66 34 L70 38 L36 76 Z',
    'flower': 'M35 23 a15 15 0 1 0 30 0 a15 15 0 1 0 -30 0 Z M60.7 41.7 a15 15 0 1 0 30 0 a15 15 0 1 0 -30 0 Z M50.9 71.8 a15 15 0 1 0 30 0 a15 15 0 1 0 -30 0 Z M19.1 71.8 a15 15 0 1 0 30 0 a15 15 0 1 0 -30 0 Z M9.3 41.7 a15 15 0 1 0 30 0 a15 15 0 1 0 -30 0 Z M42 50 a8 8 0 1 0 16 0 a8 8 0 1 0 -16 0 Z',
    'dune': 'M2 78 Q34 70 54 26 Q58 66 98 78 Z M13 34 a5 5 0 1 0 10 0 a5 5 0 1 0 -10 0 Z M75 28 a5 5 0 1 0 10 0 a5 5 0 1 0 -10 0 Z M27 14 a5 5 0 1 0 10 0 a5 5 0 1 0 -10 0 Z',
    'mud': 'M6 14 H62 V23 H6 Z M38 45 H94 V54 H38 Z M6 76 H62 V85 H6 Z',
    'rocks': 'M4 82 L18 46 L42 36 L60 62 L54 84 Z M56 40 L70 18 L92 30 L94 54 L68 58 Z',
    'pebbles': 'M4 32 a26 19 0 1 0 52 0 a26 19 0 1 0 -52 0 Z M13 32 a17 11 0 1 0 34 0 a17 11 0 1 0 -34 0 Z M42 72 a26 19 0 1 0 52 0 a26 19 0 1 0 -52 0 Z M51 72 a17 11 0 1 0 34 0 a17 11 0 1 0 -34 0 Z M69 24 a11 8 0 1 0 22 0 a11 8 0 1 0 -22 0 Z M7 80 a11 8 0 1 0 22 0 a11 8 0 1 0 -22 0 Z',
    'seagrass': 'M46 96 Q34 72 45 50 Q54 28 44 2 Q64 24 55 52 Q46 74 54 96 Z M28 96 Q10 74 20 54 Q28 40 18 22 Q38 38 30 58 Q24 76 38 96 Z M62 96 Q74 76 68 60 Q62 42 82 22 Q74 42 80 56 Q88 76 72 96 Z',
    'coral': 'M45 96 V70 L18 50 V20 H28 V44 L45 57 V6 H55 V48 L72 36 V16 H82 V42 L55 61 V96 Z',
    'fish': 'M4 50 Q34 14 68 43 L94 22 V78 L68 57 Q34 86 4 50 Z M21 46 a5 5 0 1 0 10 0 a5 5 0 1 0 -10 0 Z',
    'no_anchor': 'M39 17 a11 11 0 1 0 22 0 a11 11 0 1 0 -22 0 Z M45 17 a5 5 0 1 0 10 0 a5 5 0 1 0 -10 0 Z M46 30 H54 V38 H68 V46 H54 V80 Q68 77 74 64 L82 68 Q74 90 50 91 Q26 90 18 68 L26 64 Q32 77 46 80 V46 H32 V38 H46 Z',
    'cable': 'M4 52 Q20 28 35 44 T66 44 T96 44 V56 Q81 38 66 56 T35 56 T4 64 Z',
    # town planning and tourism
    'houses': 'M4 48 L23 29 L42 48 V84 H4 Z M18 62 V84 H28 V62 Z M46 40 L70 15 L95 40 V84 H46 Z M57 46 H66 V56 H57 Z M75 46 H84 V56 H75 Z M64 66 H76 V84 H64 Z',
    'temple': 'M50 8 L94 32 V40 H6 V32 Z M14 46 H26 V76 H14 Z M44 46 H56 V76 H44 Z M74 46 H86 V76 H74 Z M6 82 H94 V92 H6 Z',
    'factory': 'M6 88 V44 L32 60 V44 L58 60 V44 L68 50 V10 H84 V88 Z M18 70 H28 V79 H18 Z M42 70 H52 V79 H42 Z',
    'bag': 'M18 34 H82 L88 92 H12 Z M32 32 V28 A18 18 0 0 1 68 28 V32 H59 V28 A9 9 0 0 0 41 28 V32 Z',
    'landscape': 'M4 86 L36 34 L54 62 L66 46 L96 86 Z M63 22 a11 11 0 1 0 22 0 a11 11 0 1 0 -22 0 Z',
    'renew': 'M50 10 A40 40 0 0 1 90 50 H100 L83 72 L66 50 H76 A26 26 0 0 0 50 24 Z M50 90 A40 40 0 0 1 10 50 H0 L17 28 L34 50 H24 A26 26 0 0 0 50 76 Z',
    'no_build': 'M50 12 L93 50 H80 V88 H20 V50 H7 Z',
    'snow': 'M62.4 52.5 L72.8 58.5 L83 52.9 L86.2 59.3 L80.6 63 L91.8 69.5 L87.8 76.5 L76.6 70 L76.2 76.7 L69 77.1 L68.8 65.5 L58.4 59.5 Z M54 62 L54 74 L64 80 L60 86 L54 83 L54 96 L46 96 L46 83 L40 86 L36 80 L46 74 L46 62 Z M41.6 59.5 L31.2 65.5 L31 77.1 L23.8 76.7 L23.4 70 L12.2 76.5 L8.2 69.5 L19.4 63 L13.8 59.3 L17 52.9 L27.2 58.5 L37.6 52.5 Z M37.6 47.5 L27.2 41.5 L17 47.1 L13.8 40.7 L19.4 37 L8.2 30.5 L12.2 23.5 L23.4 30 L23.8 23.3 L31 22.9 L31.2 34.5 L41.6 40.5 Z M46 38 L46 26 L36 20 L40 14 L46 17 L46 4 L54 4 L54 17 L60 14 L64 20 L54 26 L54 38 Z M58.4 40.5 L68.8 34.5 L69 22.9 L76.2 23.3 L76.6 30 L87.8 23.5 L91.8 30.5 L80.6 37 L86.2 40.7 L83 47.1 L72.8 41.5 L62.4 47.5 Z M43 50 a7 7 0 1 0 14 0 a7 7 0 1 0 -14 0 Z',
    'umbrella': 'M50 8 A44 44 0 0 1 94 52 Q83 41 72 52 Q62 42 54 50 V84 H46 V50 Q38 42 28 52 Q17 41 6 52 A44 44 0 0 1 50 8 Z M28 87 H72 V94 H28 Z',
    'tent': 'M50 14 L95 86 H63 L50 62 L37 86 H5 Z',
    'compass': 'M50 2 L61 39 L98 50 L61 61 L50 98 L39 61 L2 50 L39 39 Z M43 50 a7 7 0 1 0 14 0 a7 7 0 1 0 -14 0 Z',
    'boots': 'M58 21 Q58 31 45 31 Q36 31 27 27 L27 15 Q36 11 45 11 Q58 11 58 21 Z M24 16 L24 27 L15 27 Q6 27 6 22 Q6 16 15 16 Z M96 73 Q96 83 83 83 Q74 83 65 79 L65 67 Q74 63 83 63 Q96 63 96 73 Z M62 68 L62 79 L53 79 Q44 79 44 74 Q44 68 53 68 Z',
    'horseshoe': 'M20 10 H38 Q29 30 29 50 A21 22 0 0 0 71 50 Q71 30 62 10 H80 Q92 34 89 54 A39 39 0 0 1 11 54 Q8 34 20 10 Z',
    'gondola': 'M6 14 L94 6 V13 L54 17 V30 H76 Q86 30 86 42 V74 Q86 86 74 86 H26 Q14 86 14 74 V42 Q14 30 24 30 H46 V18 L6 21 Z M24 42 V60 H45 V42 Z M55 42 V60 H76 V42 Z',
    'paddle': 'M12 4 Q34 6 33 30 L72 69 Q95 69 97 92 Q74 97 66 76 L26 37 Q4 30 12 4 Z',
    'flames': 'M52 4 Q60 26 74 40 Q90 58 80 78 Q70 96 50 96 Q30 96 20 78 Q12 58 28 42 Q30 54 38 56 Q36 26 52 4 Z '
              'M50 62 Q38 72 40 82 Q43 90 50 90 Q58 90 61 82 Q62 72 50 62 Z',
}
LICENSES = ('CC0-1.0', 'CC-BY-4.0', 'CC-BY-SA-4.0', 'All-Rights-Reserved')
MAX_PACK_BYTES = 2 * 1024 * 1024
MAX_SYMBOLS = 100
MAX_SVG = 100_000            # characters of an imported drawing
OWN_ICON = 'icon_own'        # the shape of a symbol that carries its own drawing in 'svg'
SVG_SHAPES = {'path': ('d',), 'rect': ('x', 'y', 'width', 'height', 'rx', 'ry'), 'circle': ('cx', 'cy', 'r'), 'ellipse': ('cx', 'cy', 'rx', 'ry'),
              'line': ('x1', 'y1', 'x2', 'y2'), 'polyline': ('points',), 'polygon': ('points',)}
SVG_NUMBERS = re.compile(r'[\w\s.,#%()+-]*')
_SVG_LOOK = {'fill', 'stroke', 'fill-rule', 'fill-opacity', 'stroke-opacity', 'stroke-width', 'stroke-linecap', 'stroke-linejoin', 'stroke-miterlimit',
             'stroke-dasharray', 'transform', 'opacity'}
HEX = re.compile(r'^#[0-9a-fA-F]{6}$')
ID = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9._-]{0,80}$')


def _base(identifier, name, kind, category, color, outline='#243A3E', **extras):
    out = {'id':identifier, 'name':name, 'kind':kind, 'category':category,
           'color':color, 'outline_color':outline,
           'shape':'circle', 'size':3.3, 'width':0.55,
           'outline_width':0.22, 'line_style':'solid', 'fill_style':'solid'}
    out.update(extras)
    return out


BUILTIN = tuple(_base(*args, **kw) for args, kw in (
    (('monitoring', 'Stazione di monitoraggio', 'point', 'Ambiente', '#277F8E'), {'shape':'circle', 'size':3.8}),
    (('hospital', 'Presidio sanitario', 'point', 'Sanità', '#B84C50'), {'shape':'icon_hospital', 'size':5.0, 'outline':'#FFFFFF'}),
    (('tree', 'Alberatura', 'point', 'Vegetazione', '#4E8B5C'), {'shape':'star', 'size':3.7}),
    (('infrastructure', 'Infrastruttura', 'point', 'Infrastrutture', '#D09A39'), {'shape':'square'}),
    (('barrier', 'Punto non accessibile', 'point', 'Mobilità', '#6C0820'),
     {'shape':'cross2', 'size':3.6, 'outline':'#6C0820', 'outline_width':0.8}),
    (('school', 'Scuola', 'point', 'Servizi', '#8A5FA0'), {'shape':'icon_school', 'size':5.0, 'outline':'#FFFFFF'}),
    (('parking', 'Parcheggio', 'point', 'Mobilità', '#3F6FB0'), {'shape':'icon_parking', 'size':4.6, 'outline':'#FFFFFF'}),
    (('stop', 'Fermata', 'point', 'Trasporti', '#2F7F86'), {'shape':'icon_stop', 'size':4.8, 'outline':'#FFFFFF'}),
    (('station', 'Stazione', 'point', 'Trasporti', '#3E4247'), {'shape':'icon_station', 'size':5.0, 'outline':'#FFFFFF'}),
    (('monument', 'Monumento o museo', 'point', 'Cultura', '#94603A'), {'shape':'icon_monument', 'size':5.0, 'outline':'#FFFFFF'}),
    (('spring_well', 'Pozzo o sorgente', 'point', 'Idrografia', '#3F9CC9'), {'size':2.8, 'outline':'#1F5C7A', 'outline_width':0.4}),
    (('watercourse', 'Corso d\'acqua', 'line', 'Idrografia', '#3289B4'), {'width':0.85}),
    (('road', 'Viabilità principale', 'line', 'Trasporti', '#C26452'), {'width':0.90}),
    (('railway', 'Ferrovia', 'line', 'Trasporti', '#3E4247'), {'width':1.0, 'line_style':'rail'}),
    (('motorway', 'Autostrada', 'line', 'Strade', '#E57158'), {'width':1.45, 'line_style':'dual', 'outline':'#681403', 'outline_width':0.17}),
    (('trunk_road', 'Strada statale / superstrada', 'line', 'Strade', '#F5974E'),
     {'width':1.25, 'line_style':'cased', 'outline':'#824612', 'outline_width':0.17}),
    (('secondary_road', 'Strada provinciale', 'line', 'Strade', '#F1E79E'),
     {'width':0.95, 'line_style':'cased', 'outline':'#8F8852', 'outline_width':0.17}),
    (('local_road', 'Strada locale', 'line', 'Strade', '#FFFDFA'),
     {'width':0.62, 'line_style':'cased', 'outline':'#A39E95', 'outline_width':0.15}),
    (('dirt_road', 'Strada sterrata / interpoderale', 'line', 'Strade', '#926741'), {'width':0.42, 'line_style':'dash'}),
    (('tram', 'Linea tram', 'line', 'Trasporti', '#8C3B4A'), {'width':0.45, 'line_style':'ticks'}),
    (('metro', 'Linea metropolitana', 'line', 'Trasporti', '#3D5A98'), {'width':1.1, 'line_style':'cased', 'outline':'#FFFFFF', 'outline_width':0.25}),
    (('bus_line', 'Linea bus', 'line', 'Trasporti', '#2F7F86'), {'width':0.7}),
    (('ferry', 'Traghetto', 'line', 'Trasporti', '#3289B4'), {'width':0.45, 'line_style':'dash'}),
    (('water_network', 'Acquedotto o fognatura', 'line', 'Infrastrutture', '#2E6F95'), {'width':0.5, 'line_style':'dash dot'}),
    (('power_line', 'Linea elettrica', 'line', 'Infrastrutture', '#6A5B7B'), {'width':0.35, 'line_style':'dash dot'}),
    (('contour', 'Curva di livello', 'line', 'Ambiente', '#B08D6A'), {'width':0.2}),
    (('trail', 'Sentiero', 'line', 'Trasporti', '#7F9361'), {'width':0.55, 'line_style':'dash'}),
    (('car_street', 'Strada carrabile', 'line', 'Mobilità', '#9BD5E4'), {'width':1.5}),
    (('pedestrian', 'Rete pedonale', 'line', 'Mobilità', '#4B78C2'), {'width':0.6, 'line_style':'dash'}),
    (('cycleway', 'Rete ciclabile', 'line', 'Mobilità', '#EE8FA8'), {'width':0.7}),
    (('boundary', 'Confine amministrativo', 'line', 'Amministrazione', '#6D6786'), {'width':0.4, 'line_style':'dot'}),
    (('fault', 'Faglia', 'line', 'Geologia', '#3A3533'), {'width':0.5}),
    (('normal_fault', 'Faglia diretta', 'line', 'Geologia', '#3A3533'), {'width':0.45, 'line_style':'barbs'}),
    (('thrust', 'Faglia inversa o sovrascorrimento', 'line', 'Geologia', '#3A3533'), {'width':0.45, 'line_style':'teeth'}),
    (('dextral_fault', 'Faglia trascorrente destra', 'line', 'Geologia', '#3A3533'), {'width':0.45, 'line_style':'dextral'}),
    (('sinistral_fault', 'Faglia trascorrente sinistra', 'line', 'Geologia', '#3A3533'), {'width':0.45, 'line_style':'sinistral'}),
    (('inferred_fault', 'Faglia incerta o presunta', 'line', 'Geologia', '#6B6460'), {'width':0.45, 'line_style':'dash'}),
    (('section_trace', 'Traccia di sezione', 'line', 'Geologia', '#3A3533'), {'width':0.4, 'line_style':'section'}),
    (('scarp', 'Orlo di scarpata o nicchia di frana', 'line', 'Frane', '#8A5A3C'), {'width':0.4, 'line_style':'comb'}),
    (('levee', 'Argine', 'line', 'Idrografia', '#7A6248'), {'width':0.25, 'line_style':'bank'}),
    (('flow', 'Corso d’acqua con verso di scorrimento', 'line', 'Idrografia', '#3289B4'), {'width':0.6, 'line_style':'arrows'}),
    (('evacuation', 'Via di fuga', 'line', 'Protezione civile', '#2E8B57'), {'width':1.1, 'line_style':'arrows'}),
    (('bedding', 'Giacitura degli strati', 'point', 'Geologia', '#3A3533'), {'shape':'icon_bedding', 'size':5.0, 'outline':'#FFFFFF'}),
    (('borehole', 'Sondaggio geognostico', 'point', 'Geologia', '#3A3533'), {'shape':'icon_borehole', 'size':4.2, 'outline':'#FFFFFF'}),
    (('landslide_point', 'Frana', 'point', 'Frane', '#8A5A3C'), {'shape':'icon_landslide', 'size':5.0, 'outline':'#FFFFFF'}),
    (('assembly_point', 'Area di attesa', 'point', 'Protezione civile', '#0F6DB5'), {'shape':'icon_assembly', 'size':5.4, 'outline':'#FFFFFF'}),
    (('camp', 'Area di assistenza (tendopoli)', 'point', 'Protezione civile', '#0F6DB5'), {'shape':'icon_camp', 'size':5.4, 'outline':'#FFFFFF'}),
    (('staging_point', 'Area di ammassamento soccorsi', 'point', 'Protezione civile', '#0F6DB5'),
     {'shape':'icon_staging', 'size':5.4, 'outline':'#FFFFFF'}),
    (('gate', 'Cancello di protezione civile', 'point', 'Protezione civile', '#0F6DB5'), {'shape':'icon_gate', 'size':5.0, 'outline':'#FFFFFF'}),
    (('hydrant', 'Idrante', 'point', 'Protezione civile', '#0F6DB5'), {'shape':'icon_hydrant', 'size':4.6, 'outline':'#FFFFFF'}),
    (('landslide_area', 'Corpo di frana', 'polygon', 'Frane', '#EAD3B4'), {'outline':'#8A5A3C', 'fill_style':'debris'}),
    (('flood_area', 'Area allagabile', 'polygon', 'Rischio', '#D3E8F2'), {'outline':'#3F84AE', 'fill_style':'waves'}),
    (('burnt_area', 'Area percorsa dal fuoco', 'polygon', 'Rischio', '#EFD2C0'), {'outline':'#A8452F', 'fill_style':'flames'}),
    # green, yellow, red: the areas of the Italian civil protection plans (Allegato B, 2024)
    (('assembly_zone', 'Area di attesa (superficie)', 'polygon', 'Protezione civile', '#3FA687'),
     {'outline':'#4A5A55', 'outline_width':0.3, 'fill_style':'hatch'}),
    (('staging_zone', 'Area di ammassamento (superficie)', 'polygon', 'Protezione civile', '#E3B92F'),
     {'outline':'#5F5A45', 'outline_width':0.3, 'fill_style':'hatch'}),
    (('camp_zone', 'Area di assistenza (superficie)', 'polygon', 'Protezione civile', '#E0705F'),
     {'outline':'#5F4A46', 'outline_width':0.3, 'fill_style':'hatch'}),
    (('arable', 'Seminativo', 'polygon', 'Agricoltura', '#F1E8B4'), {'outline':'#A08F45', 'fill_style':'furrows'}),
    (('vineyard', 'Vigneto', 'polygon', 'Agricoltura', '#F0D9B8'), {'outline':'#8A4A6B', 'fill_style':'vine'}),
    (('olive_grove', 'Oliveto', 'polygon', 'Agricoltura', '#E4E3B4'), {'outline':'#6F7A35', 'fill_style':'olive'}),
    (('orchard', 'Frutteto', 'polygon', 'Agricoltura', '#F2DDB2'), {'outline':'#9A6A2F', 'fill_style':'orchard'}),
    (('rice_field', 'Risaia', 'polygon', 'Agricoltura', '#DDE8C4'), {'outline':'#4F8A78', 'fill_style':'rice'}),
    (('pasture', 'Prato o pascolo', 'polygon', 'Agricoltura', '#DDE7B2'), {'outline':'#6E8F3E', 'fill_style':'grass'}),
    (('greenhouse', 'Serra agricola', 'polygon', 'Agricoltura', '#E3ECEA'), {'outline':'#5E8588', 'fill_style':'grid'}),
    (('irrigated_area', 'Area irrigua', 'polygon', 'Agricoltura', '#E3ECD2'), {'outline':'#3F84AE', 'fill_style':'drops'}),
    (('hedgerow', 'Siepe o filare', 'line', 'Agricoltura', '#5F8F4E'), {'width':0.35, 'line_style':'hedge'}),
    (('dry_wall', 'Muretto a secco', 'line', 'Agricoltura', '#7C756B'), {'width':0.2, 'line_style':'stones'}),
    (('canal', 'Canale irriguo', 'line', 'Agricoltura', '#A9D4E6'), {'width':0.7, 'line_style':'cased', 'outline':'#2F7FA6', 'outline_width':0.2}),
    (('farm', 'Azienda agricola', 'point', 'Agricoltura', '#6E8A3A'), {'shape':'icon_farm', 'size':5.0, 'outline':'#FFFFFF'}),
    (('livestock', 'Allevamento', 'point', 'Agricoltura', '#8A6A3C'), {'shape':'icon_livestock', 'size':5.0, 'outline':'#FFFFFF'}),
    (('beehive', 'Apiario', 'point', 'Agricoltura', '#B07A1E'), {'shape':'icon_beehive', 'size':5.0, 'outline':'#FFFFFF'}),
    (('arch_site', 'Sito o scavo archeologico', 'point', 'Archeologia', '#9A5B3C'), {'shape':'icon_trowel', 'size':5.0, 'outline':'#FFFFFF'}),
    (('arch_find', 'Reperto o frammenti', 'point', 'Archeologia', '#9A5B3C'), {'shape':'icon_amphora', 'size':5.0, 'outline':'#FFFFFF'}),
    (('burial', 'Sepoltura', 'point', 'Archeologia', '#6A5560'), {'shape':'icon_tomb', 'size':5.0, 'outline':'#FFFFFF'}),
    (('ancient_settlement', 'Insediamento antico', 'point', 'Archeologia', '#A8702F'), {'shape':'icon_hut', 'size':5.0, 'outline':'#FFFFFF'}),
    (('megalith', 'Dolmen o menhir', 'point', 'Archeologia', '#6E6A62'), {'shape':'icon_dolmen', 'size':5.0, 'outline':'#FFFFFF'}),
    (('ancient_fort', 'Fortificazione antica', 'point', 'Archeologia', '#7A4A3A'), {'shape':'icon_tower', 'size':5.0, 'outline':'#FFFFFF'}),
    (('old_wall', 'Struttura muraria', 'line', 'Archeologia', '#5A4638'), {'width':0.25, 'line_style':'stones'}),
    (('hypothesis', 'Struttura ipotetica', 'line', 'Archeologia', '#7A6A5E'), {'width':0.25, 'line_style':'double dash'}),
    (('ancient_road', 'Strada antica', 'line', 'Archeologia', '#A0643A'), {'width':0.35, 'line_style':'double dash'}),
    (('dig_cut', 'Taglio o fossa', 'line', 'Archeologia', '#5A4638'), {'width':0.3, 'line_style':'comb'}),
    (('dig_limit', 'Limite di scavo', 'line', 'Archeologia', '#A33B2A'), {'width':0.5, 'line_style':'dash dot'}),
    (('dig_area', 'Area di scavo', 'polygon', 'Archeologia', '#B5673F'), {'outline':'#7A3E22', 'outline_width':0.3, 'fill_style':'hatch'}),
    (('sherd_area', 'Area di frammenti fittili', 'polygon', 'Archeologia', '#F0DCC8'), {'outline':'#A85A36', 'fill_style':'shards'}),
    (('masonry', 'Muratura in pianta', 'polygon', 'Archeologia', '#EBDDCB'), {'outline':'#7A5A44', 'outline_width':0.3, 'fill_style':'bricks'}),
    (('burial_area', 'Necropoli', 'polygon', 'Archeologia', '#E6DEDF'), {'outline':'#6A5560', 'fill_style':'grave'}),
    (('arch_area', 'Area di interesse archeologico', 'polygon', 'Archeologia', '#F1E2BF'),
     {'outline':'#94601F', 'outline_width':0.4, 'fill_style':'amphora'}),
    (('fauna_sighting', 'Osservazione di fauna', 'point', 'Ecologia', '#5E7F3A'), {'shape':'icon_fauna', 'size':5.0, 'outline':'#FFFFFF'}),
    (('flora_station', 'Stazione di flora rara', 'point', 'Ecologia', '#A0568C'), {'shape':'icon_flora', 'size':5.0, 'outline':'#FFFFFF'}),
    (('nest', 'Nido o sito riproduttivo', 'point', 'Ecologia', '#8A6A3C'), {'shape':'icon_nest', 'size':5.0, 'outline':'#FFFFFF'}),
    (('invasive', 'Specie invasiva', 'point', 'Ecologia', '#C0532E'), {'shape':'icon_invasive', 'size':5.4, 'outline':'#FFFFFF'}),
    (('wildlife_crossing', 'Attraversamento per la fauna', 'point', 'Ecologia', '#4F7A5A'), {'shape':'icon_crossing', 'size':5.2, 'outline':'#FFFFFF'}),
    (('camera_trap', 'Fototrappola', 'point', 'Ecologia', '#4A5A55'), {'shape':'icon_camera', 'size':4.8, 'outline':'#FFFFFF'}),
    (('eco_corridor', 'Corridoio ecologico', 'line', 'Ecologia', '#4E8B5C'), {'width':0.45, 'line_style':'paws'}),
    (('fauna_barrier', 'Barriera per la fauna', 'line', 'Ecologia', '#8A5A3C'), {'width':0.35, 'line_style':'crosses'}),
    (('transect', 'Transetto di rilievo', 'line', 'Ecologia', '#5A5048'), {'width':0.35, 'line_style':'transect'}),
    (('core_area', 'Area nucleo', 'polygon', 'Ecologia', '#4E8B5C'), {'outline':'#2F5F3C', 'outline_width':0.4, 'fill_style':'hatch'}),
    (('buffer_zone', 'Fascia tampone', 'polygon', 'Ecologia', '#E4EED8'), {'outline':'#6E9A5A', 'fill_style':'dots'}),
    (('stepping_stone', 'Isola di passaggio', 'polygon', 'Ecologia', '#CFE3BE'), {'outline':'#4F7F46', 'fill_style':'leaf'}),
    (('habitat_area', 'Habitat di interesse', 'polygon', 'Ecologia', '#E3EBCF'), {'outline':'#A0568C', 'fill_style':'flower'}),
    (('dune', 'Duna costiera', 'polygon', 'Ecologia', '#F3E6C0'), {'outline':'#A88A45', 'fill_style':'dune'}),
    # IALA region A: its colours never follow the palette
    (('buoy_port', 'Boa laterale, lato sinistro (regione A)', 'point', 'Mare', '#D8232A'), {'shape':'icon_buoy_port', 'size':7.0, 'outline':'#FFFFFF'}),
    (('buoy_starboard', 'Boa laterale, lato dritto (regione A)', 'point', 'Mare', '#1E9E4A'),
     {'shape':'icon_buoy_starboard', 'size':7.0, 'outline':'#FFFFFF'}),
    (('buoy_north', 'Boa cardinale nord', 'point', 'Mare', '#F7D117'), {'shape':'icon_buoy_north', 'size':7.0, 'outline':'#FFFFFF'}),
    (('buoy_east', 'Boa cardinale est', 'point', 'Mare', '#F7D117'), {'shape':'icon_buoy_east', 'size':7.0, 'outline':'#FFFFFF'}),
    (('buoy_south', 'Boa cardinale sud', 'point', 'Mare', '#F7D117'), {'shape':'icon_buoy_south', 'size':7.0, 'outline':'#FFFFFF'}),
    (('buoy_west', 'Boa cardinale ovest', 'point', 'Mare', '#F7D117'), {'shape':'icon_buoy_west', 'size':7.0, 'outline':'#FFFFFF'}),
    (('buoy_danger', 'Boa di pericolo isolato', 'point', 'Mare', '#D8232A'), {'shape':'icon_buoy_danger', 'size':7.0, 'outline':'#FFFFFF'}),
    (('buoy_safe', 'Boa di acque sicure', 'point', 'Mare', '#D8232A'), {'shape':'icon_buoy_safe', 'size':7.0, 'outline':'#FFFFFF'}),
    (('buoy_special', 'Boa speciale', 'point', 'Mare', '#F7D117'), {'shape':'icon_buoy_special', 'size':7.0, 'outline':'#FFFFFF'}),
    (('mooring', 'Gavitello di ormeggio', 'point', 'Mare', '#2E6F95'), {'shape':'icon_mooring', 'size':5.0, 'outline':'#FFFFFF'}),
    (('cetacean', 'Avvistamento di cetacei', 'point', 'Mare', '#2C5F7F'), {'shape':'icon_whale', 'size':5.0, 'outline':'#FFFFFF'}),
    (('sea_turtle', 'Tartaruga marina: avvistamento o nido', 'point', 'Mare', '#3B8074'), {'shape':'icon_turtle', 'size':5.0, 'outline':'#FFFFFF'}),
    (('isobath', 'Isobata', 'line', 'Mare', '#5E9CC0'), {'width':0.2}),
    (('sea_cable', 'Cavo sottomarino', 'line', 'Mare', '#8A3F7A'), {'width':0.3, 'line_style':'cable'}),
    (('sea_pipe', 'Condotta sottomarina', 'line', 'Mare', '#5A5F66'), {'width':0.4, 'line_style':'pipe'}),
    (('shore_erosion', 'Costa in arretramento', 'line', 'Mare', '#B8402E'), {'width':0.5, 'line_style':'push'}),
    (('shore_advance', 'Costa in avanzamento', 'line', 'Mare', '#2F7F6E'), {'width':0.5, 'line_style':'push left'}),
    (('breakwater', 'Scogliera o pennello', 'line', 'Mare', '#6B6460'), {'width':0.3, 'line_style':'blocks'}),
    (('sea_lane', 'Canale navigabile o rotta', 'line', 'Mare', '#7A5B95'), {'width':0.25, 'line_style':'lane'}),
    (('seagrass', 'Prateria di Posidonia', 'polygon', 'Mare', '#CFE6CC'), {'outline':'#2F7A55', 'fill_style':'seagrass'}),
    (('coral', 'Coralligeno o barriera corallina', 'polygon', 'Mare', '#F3D6CF'), {'outline':'#B5473A', 'fill_style':'coral'}),
    (('sand_bottom', 'Fondale sabbioso', 'polygon', 'Mare', '#F7F2C4'), {'outline':'#A3944A', 'fill_style':'dots'}),
    (('mud_bottom', 'Fondale fangoso', 'polygon', 'Mare', '#D5DBEE'), {'outline':'#5A68A8', 'fill_style':'mud'}),
    (('gravel_bottom', 'Fondale ghiaioso', 'polygon', 'Mare', '#E8E5BE'), {'outline':'#85813A', 'fill_style':'pebbles'}),
    (('rock_bottom', 'Fondale roccioso', 'polygon', 'Mare', '#E6D2CC'), {'outline':'#7E2A22', 'fill_style':'rocks'}),
    (('aquaculture', 'Impianto di acquacoltura', 'polygon', 'Mare', '#D2E6EA'), {'outline':'#2C6F86', 'outline_width':0.35, 'fill_style':'fish'}),
    (('no_anchor', 'Divieto di ancoraggio', 'polygon', 'Mare', '#F6E3EC'), {'outline':'#A83A72', 'outline_width':0.35, 'fill_style':'no_anchor'}),
    (('photo_point', 'Punto di ripresa o cono visivo', 'point', 'Urbanistica', '#B8402E'), {'shape':'icon_view', 'size':8.0, 'outline':'#FFFFFF'}),
    (('building_site', 'Cantiere', 'point', 'Urbanistica', '#C97A1E'), {'shape':'icon_crane', 'size':5.0, 'outline':'#FFFFFF'}),
    # red and blue: the building lines of the German regulation on plan symbols
    (('plan_limit', 'Limite di piano', 'line', 'Urbanistica', '#3A3533'), {'width':1.0, 'line_style':'dash'}),
    (('building_line', 'Allineamento obbligatorio', 'line', 'Urbanistica', '#C8342B'), {'width':0.5, 'line_style':'dash dot'}),
    (('building_limit', 'Limite di edificabilità', 'line', 'Urbanistica', '#2F6FB0'), {'width':0.5, 'line_style':'dash dot'}),
    (('planned_road', 'Strada di progetto', 'line', 'Urbanistica', '#C26452'), {'width':0.3, 'line_style':'planned'}),
    (('view_axis', 'Asse visuale', 'line', 'Urbanistica', '#8A5FA0'), {'width':0.45, 'line_style':'view'}),
    (('active_front', 'Fronte commerciale o attivo', 'line', 'Urbanistica', '#C0532E'), {'width':0.5, 'line_style':'front'}),
    (('green_link', 'Connessione verde di progetto', 'line', 'Urbanistica', '#4E8B5C'), {'width':0.45, 'line_style':'greenway'}),
    (('historic_centre', 'Centro storico', 'polygon', 'Urbanistica', '#EFD6C6'), {'outline':'#9A4A33', 'outline_width':0.35, 'fill_style':'houses'}),
    (('public_services', 'Attrezzature pubbliche', 'polygon', 'Urbanistica', '#F1D3DA'), {'outline':'#A8324F', 'fill_style':'temple'}),
    (('productive_area', 'Area produttiva', 'polygon', 'Urbanistica', '#DEDCE2'), {'outline':'#66606F', 'fill_style':'factory'}),
    (('commercial_area', 'Area commerciale', 'polygon', 'Urbanistica', '#F6DDBE'), {'outline':'#B06A1E', 'fill_style':'bag'}),
    (('regeneration', 'Ambito di rigenerazione urbana', 'polygon', 'Urbanistica', '#E2E4C8'), {'outline':'#5F7A3A', 'outline_width':0.35, 'fill_style':'renew'}),
    (('implementing_plan', 'Piano attuativo', 'polygon', 'Urbanistica', '#8A6FA8'), {'outline':'#4F3F66', 'outline_width':0.45, 'fill_style':'hatch'}),
    (('landscape_constraint', 'Vincolo paesaggistico', 'polygon', 'Urbanistica', '#DCE8D2'), {'outline':'#4B7F58', 'outline_width':0.35, 'fill_style':'landscape'}),
    (('no_build', 'Area inedificabile', 'polygon', 'Urbanistica', '#F3E4DE'), {'outline':'#B8402E', 'outline_width':0.3, 'fill_style':'no_build'}),
    (('respect_area', 'Fascia di rispetto', 'polygon', 'Urbanistica', '#EFEAF3'), {'outline':'#75629A', 'outline_width':0.3, 'fill_style':'wide'}),
    (('trailhead', 'Inizio del percorso', 'point', 'Turismo', '#4F7A5A'), {'shape':'icon_signpost', 'size':5.0, 'outline':'#FFFFFF'}),
    (('stage', 'Tappa di un cammino', 'point', 'Turismo', '#A0643A'), {'shape':'icon_backpack', 'size':5.0, 'outline':'#FFFFFF'}),
    (('spa', 'Terme', 'point', 'Turismo', '#2E7F93'), {'shape':'icon_spa', 'size':5.0, 'outline':'#FFFFFF'}),
    (('winery', 'Cantina o degustazione', 'point', 'Turismo', '#8A2F4F'), {'shape':'icon_wine', 'size':5.0, 'outline':'#FFFFFF'}),
    (('cable_station', 'Stazione di funivia', 'point', 'Turismo', '#3E4247'), {'shape':'icon_gondola', 'size':5.0, 'outline':'#FFFFFF'}),
    (('canoe_launch', 'Imbarco per canoe', 'point', 'Turismo', '#2E6F95'), {'shape':'icon_canoe', 'size':5.0, 'outline':'#FFFFFF'}),
    (('stargazing', 'Osservazione del cielo', 'point', 'Turismo', '#3F4A7A'), {'shape':'icon_stars', 'size':5.0, 'outline':'#FFFFFF'}),
    (('walking_route', 'Cammino a tappe', 'line', 'Turismo', '#A0643A'), {'width':0.45, 'line_style':'boots'}),
    (('horse_trail', 'Ippovia', 'line', 'Turismo', '#7A5A3A'), {'width':0.4, 'line_style':'horseshoe'}),
    (('wine_route', 'Strada del vino e dei sapori', 'line', 'Turismo', '#8A2F4F'), {'width':0.6, 'line_style':'grapes'}),
    (('scenic_road', 'Strada panoramica', 'line', 'Turismo', '#FFF6D8'), {'width':0.8, 'line_style':'cased', 'outline':'#3F9A4E', 'outline_width':0.35}),
    (('canoe_route', 'Percorso in canoa', 'line', 'Turismo', '#2E6F95'), {'width':0.4, 'line_style':'paddle'}),
    (('via_ferrata', 'Via ferrata', 'line', 'Turismo', '#8C3B4A'), {'width':0.3, 'line_style':'pluses'}),
    (('ski_run', 'Pista da sci', 'line', 'Turismo', '#2F6FB0'), {'width':0.8, 'line_style':'arrows'}),
    (('nordic_ski', 'Pista di sci di fondo', 'line', 'Turismo', '#4F7FB5'), {'width':0.25, 'line_style':'tracks'}),
    (('cableway', 'Funivia o seggiovia', 'line', 'Turismo', '#3E4247'), {'width':0.3, 'line_style':'gondola'}),
    (('ski_area', 'Comprensorio sciistico', 'polygon', 'Turismo', '#E4EEF6'), {'outline':'#4F7FB5', 'outline_width':0.35, 'fill_style':'snow'}),
    (('beach_concession', 'Spiaggia attrezzata', 'polygon', 'Turismo', '#FBEBC4'), {'outline':'#C2702E', 'fill_style':'umbrella'}),
    (('campsite_area', 'Campeggio o villaggio turistico', 'polygon', 'Turismo', '#DDE8C8'), {'outline':'#55803F', 'fill_style':'tent'}),
    (('tourist_district', 'Distretto turistico', 'polygon', 'Turismo', '#F3DED2'), {'outline':'#B0573A', 'outline_width':0.4, 'fill_style':'compass'}),
    (('vegetation', 'Copertura vegetale', 'polygon', 'Vegetazione', '#A1C497'), {'outline':'#4F7C58'}),
    (('residential', 'Edificato', 'polygon', 'Urbanistica', '#DCCAB4'), {'outline':'#877667'}),
    (('risk', 'Area di attenzione', 'polygon', 'Rischio', '#E4AA6B'), {'outline':'#A94B44', 'fill_style':'b_diagonal'}),
    (('future_park', 'Possibile parco pubblico', 'polygon', 'Urbanistica', '#B0C59C'), {'outline':'#4A4752', 'outline_width':0.35}),
    (('future_housing', 'Possibili abitazioni', 'polygon', 'Urbanistica', '#A9ABC6'), {'outline':'#4A4752', 'outline_width':0.35}),
    (('lake', 'Lago o specchio d’acqua', 'polygon', 'Idrografia', '#A9CFE0'), {'outline':'#4B8FB0'}),
    (('farmland', 'Campo coltivato', 'polygon', 'Agricoltura', '#E6DDA8'), {'outline':'#A89A55'}),
    (('parcel', 'Particella catastale', 'polygon', 'Catasto', '#F6F1E7'), {'outline':'#9A8F80', 'outline_width':0.15}),
    (('protected', 'Area protetta', 'polygon', 'Ambiente', '#C4DBC4'), {'outline':'#4B8F71', 'fill_style':'cross'}),
))


def builtin_display_name(entry, translate):
    """Built-in names are translated for the UI; names of the user's own symbols never are."""
    builtin = next((s for s in BUILTIN if s['id'] == entry.get('id')), None)
    if builtin is not None and entry.get('name') == builtin['name']:
        return translate(builtin['name'])
    return entry.get('name', '')



# what makes "provinciali" a road and not a boundary
_ROAD = re.compile(r'strad|stras|road|route|carreter|estrad|viabil|street|highway')
# the only ones a field name may suggest: a column called "tram", "parking" or "wells" is in every OpenStreetMap export
_BY_FIELDS = {'monitoring', 'hospital', 'tree', 'barrier', 'watercourse', 'road', 'railway', 'trail', 'pedestrian', 'cycleway', 'vegetation',
              'residential', 'risk', 'future_park', 'protected'}


def _found(term, text):
    """A piece of a word; "bus!" is the whole word; "&provincial" counts only when the name also speaks of a road."""
    if term.startswith('&'):
        return term[1:] in text and bool(_ROAD.search(text))
    if term.endswith('!'):
        return re.search(rf'(?<![^\W\d_]){re.escape(term[:-1])}(?![^\W\d_])', text) is not None
    return term in text


def icon_svg(shape):
    """The icon as SVG text; QGIS puts the two colours of the symbol in place of the parameters."""
    plate, sign = ICONS[shape]
    if plate is None:                    # a sea mark: its colours are fixed
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="100" height="100">{sign}</svg>'
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="100" height="100">'
            f'{plate} fill="param(fill) #3F6FB0" stroke="param(outline) #FFFFFF" stroke-width="5"/>'
            f'<path d="{sign}" fill="param(outline) #FFFFFF" fill-rule="evenodd"/></svg>')


def sign_svg(name):
    """A sign of one colour, to repeat along a line or over an area."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="100" height="100">'
            f'<path d="{SIGNS[name]}" fill="param(fill) #3A3533" fill-rule="evenodd"/></svg>')


_DIP_DIRECTION = ('immersione', 'immers', 'dip dir', 'dipdir', 'dip azim', 'dipazim', 'fallrichtung', 'dir buz', 'dir imm')
_STRIKE = ('strike', 'direzione', 'streich', 'rumbo')
_DIP = ('inclinazione', 'inclinaz', 'inclin', 'dip', 'einfall', 'fallwinkel', 'pendage', 'buzamiento', 'buzam', 'mergulho')


def bedding_fields(fields):
    """(field, degrees to add, dip field) that turn the bedding symbol, from the names of the number fields; None where unknown.

    Strike follows the right-hand rule: the bed goes down 90 degrees clockwise of it. A bare "azimut" may be
    either, so it is left alone: a symbol turned the wrong way is worse than one that does not turn."""
    names = [(str(f), str(f).casefold().replace('_', ' ').strip()) for f in fields]

    def first(words):
        return next((f for word in words for f, text in names if text.startswith(word)), None)
    direction, turn = first(_DIP_DIRECTION), 0
    if direction is None:
        direction, turn = first(_STRIKE), 90
    dip = next((f for word in _DIP for f, text in names if text.startswith(word) and f != direction
                and not text.startswith(_DIP_DIRECTION)), None)
    return direction, turn if direction else 0, dip


_LOOKING = ('direction', 'direzione', 'heading', 'azimut', 'azimuth', 'orientament', 'orientation', 'bearing', 'angolo', 'angle', 'rotazione', 'rotation',
            'richtung', 'blickricht', 'orientacion', 'rumbo', 'direccion', 'direcao')


def looking_field(fields):
    """The number field that says where a photo looks; "direction" is the name QGIS gives it when it imports geotagged photos."""
    names = [(str(f), str(f).casefold().replace('_', ' ').strip()) for f in fields]
    return next((f for word in _LOOKING for f, text in names if text.startswith(word)), None)


def recommend_symbol(kind, layer_name, fields=()):
    """Return a safe starting preset, its evidence and its confidence.

    This is a deterministic UI suggestion, NEVER an instruction to restyle data.
    Confidence is based on whether matching vocabulary appeared in the layer
    name or only in field names. A fallback is explicitly marked as generic.
    """
    name = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', str(layer_name)).casefold().replace('_', ' ')      # BusStops, bus_stops
    if re.fullmatch(r'\W*(catasto|kataster)[\W\d]*', name):      # alone it is the land register; "catasto sentieri" is a register of trails
        name = 'catasto terreni'
    field_names = ' '.join(str(f) for f in fields).casefold()
    candidates = (
        ('point', ('punti di ripresa', 'punto di ripresa', 'punti fotografic', 'coni visiv', 'cono visiv', 'coni ottic', 'photo point', 'geotagged',
                  'viewpoint photo', 'fotostandort', 'fotopunkt', 'points de vue photo', 'puntos de vista fotogr'), 'photo_point'),
        ('point', ('cantier', 'construction site', 'building site', 'baustell', 'chantier', 'obras en curso', 'estaleir'), 'building_site'),
        ('point', ('inizio sentier', 'punti di partenza', 'trailhead', 'trail head', 'wandereinstieg', 'départ de rando', 'départs de rando',
                  'inicio de sendero'), 'trailhead'),
        ('point', ('tappe!', 'tappa!', 'stage point', 'etappenort', 'étapes!', 'etapas!'), 'stage'),
        ('point', ('terme!', 'termale!', 'termali!', 'thermal bath', 'thermalb', 'spa!', 'spas!', 'thermes!', 'balneario!', 'balnearios!', 'termas!'), 'spa'),
        ('point', ('cantine!', 'cantina!', 'degustaz', 'enotec', 'winer', 'wine cellar', 'weingüter', 'weinkeller', 'caves viticoles', 'bodegas', 'adegas'), 'winery'),
        ('point', ('stazioni funiv', 'stazione funiv', 'cable car station', 'gondola station', 'seilbahnstation', 'bergstation', 'talstation',
                  'gares de téléph', 'estaciones de telef'), 'cable_station'),
        ('point', ('imbarchi canoa', 'imbarco canoa', 'canoe launch', 'canoe access', 'kanu einst', 'embarcadères canoë'), 'canoe_launch'),
        ('point', ('osservazione del cielo', 'osservazioni astronom', 'stargaz', 'dark sky', 'sternenpark', 'astrotur'), 'stargazing'),
        ('point', ('attraversamenti faun', 'attraversamento faun', 'sottopassi faun', 'sottopasso faun', 'ecodott', 'wildlife crossing', 'wildlife overpass',
                   'wildbrück', 'grünbrück', 'passage à faune', 'passages à faune', 'paso de fauna', 'pasos de fauna', 'passagens de fauna'), 'wildlife_crossing'),
        ('point', ('fototrappol', 'camera trap', 'wildkamera', 'pièges photo', 'fototramp', 'armadilhas fotogr'), 'camera_trap'),
        ('point', ('tartarug', 'turtle', 'caretta', 'schildkröt', 'tortues', 'tortugas', 'tartarugas'), 'sea_turtle'),
        ('point', ('cetace', 'delfini!', 'balene!', 'whale', 'dolphin', 'cétacé', 'cetáce'), 'cetacean'),
        ('point', ('nidi di ', 'nidificaz', 'siti riproduttiv', 'nesting', 'nest site', 'nests!', 'brutplätz', 'nidification', 'nidificac', 'nidificaç'), 'nest'),
        ('point', ('invasiv', 'alloctone', 'alien species', 'neophyt', 'espèces exotiques', 'especies exóticas', 'espécies exóticas'), 'invasive'),
        ('point', ('flora!', 'orchide', 'floristic', 'specie vegetali', 'plant record'), 'flora_station'),
        ('point', ('fauna!', 'faunistic', 'wildlife', 'sightings', 'tierbeobacht', 'faune!', 'osservazioni natural', 'mammiferi'), 'fauna_sighting'),
        ('point', ('ormegg', 'gavitell', 'mooring', 'ankerboje', 'corps-morts', 'amarre', 'amarraç'), 'mooring'),
        ('point', ('boe!', 'boa!', 'buoy', 'bojen', 'bouées', 'boyas', 'bóias'), 'buoy_special'),
        ('point', ('barrier', 'inaccess', 'non access', 'ostacol'), 'barrier'),
        ('point', ('aree di attesa', 'area di attesa', 'aree attesa', 'area attesa', 'assembly point', 'assembly area', 'sammelpl', 'sammelstell',
                   'de rassemblement', 'de encuentro', 'de encontro'), 'assembly_point'),
        ('point', ('ammassament', 'staging area', 'bereitstellungsr'), 'staging_point'),
        ('point', ('aree di accoglienza', 'area di accoglienza', 'aree accoglienza', 'aree di ricovero', 'area di ricovero', 'aree ricovero',
                   'aree di assistenza', 'area di assistenza', 'tendopol', 'attendament', 'emergency shelter', 'emergency camp', 'notunterk'), 'camp'),
        ('point', ('cancelli!', 'cancello!', 'roadblock', 'road block', 'straßensperr', 'strassensperr'), 'gate'),
        ('point', ('idrant', 'hydrant', 'hidrant', 'poteaux incendie', 'bouches d\'incendie'), 'hydrant'),
        ('point', ('giacitur', 'strike', 'bedding', 'dips!', 'schichtlager', 'pendages', 'buzamient'), 'bedding'),
        ('point', ('sondagg', 'sondagen', 'sondagem', 'sondeos!', 'sondeo!', 'borehole', 'bohrung', 'bohrloch', 'bohrlöch', 'forages!', 'forage!',
                   'carotagg'), 'borehole'),
        ('point', ('frana!', 'frane!', 'landslide', 'erdrutsch', 'rutschung', 'glissements de terrain', 'deslizam'), 'landslide_point'),
        ('point', ('scuol', 'school', 'schul', 'école', 'ecole', 'escuel', 'escola', 'asili'), 'school'),
        ('point', ('parchegg', 'parking', 'car park', 'parkpl', 'aparcam', 'estacionam', 'stationnement'), 'parking'),
        ('point', ('fermat', 'haltestell', 'parada', 'paragem', 'paragens', 'arrêt', 'arret!', 'arrets!', 'stop!', 'stops!'), 'stop'),
        ('point', ('stazioni ferrov', 'stazione ferrov', 'stazioni metro', 'stazioni treni', 'railway station', 'rail station', 'train station',
                   'metro station', 'subway station', 'transit station', 'bahnhof', 'bahnhöf', 'gare!', 'gares!'), 'station'),
        ('point', ('monument', 'museo!', 'musei!', 'museum', 'musée', 'museos!', 'museus!', 'denkmal', 'denkmäl'), 'monument'),
        ('point', ('necropol', 'tomba!', 'tombe!', 'tombs!', 'sepoltur', 'sepolcr', 'burial', 'graves!', 'gräber', 'sépultur', 'sepultur', 'enterramient'), 'burial'),
        ('point', ('dolmen', 'menhir', 'megalit'), 'megalith'),
        ('point', ('frammenti fittil', 'reperti!', 'reperto!', 'ritrovament', 'rinveniment', 'sherd', 'pottery', 'fundstell'), 'arch_find'),
        ('point', ('fortificazioni antich', 'castellier', 'hillfort', 'hill fort', 'oppid'), 'ancient_fort'),
        ('point', ('insediamenti antich', 'insediamento antic', 'abitati antich', 'ancient settlement'), 'ancient_settlement'),
        ('point', ('archeolog', 'archaeolog', 'archéolog', 'archäolog', 'arqueolog', 'nuragh', 'excavation'), 'arch_site'),
        ('point', ('aziende agric', 'azienda agric', 'agriturism', 'masserie!', 'masseria!', 'farm!', 'farms!', 'bauernh', 'exploitations agricoles',
                   'granjas', 'quintas!'), 'farm'),
        ('point', ('allevament', 'zootecn', 'livestock', 'stalle!', 'élevage', 'elevage', 'viehbetrieb', 'ganader', 'pecuári'), 'livestock'),
        ('point', ('apiar', 'alveari', 'beehive', 'apicolt', 'bienenst', 'rucher', 'colmen'), 'beehive'),
        ('point', ('pozzi!', 'pozzo!', 'sorgent', 'well!', 'wells!', 'springs!', 'brunnen', 'puits', 'pozos!', 'poços!', 'manantial'), 'spring_well'),
        ('point', ('hospital', 'ospedal', 'clinic', 'sanitari'), 'hospital'),
        ('point', ('alber', 'tree', 'arbore'), 'tree'),
        ('point', ('sensor', 'monitor', 'centralin', 'stazioni meteo', 'stazione meteo', 'stazioni arpa', 'pluviomet', 'idrometr', 'piezomet', 'weather station',
                   'gauging', 'gauges!', 'messstat', 'messstell', 'stations de mesure', 'stations météo', 'estaciones met', 'estações met'), 'monitoring'),
        ('line', ('strade di progetto', 'strada di progetto', 'viabilità di progetto', 'viabilita di progetto', 'viabilità previst', 'planned road',
                 'proposed road', 'geplante straße', 'voies projetées', 'voirie projetée', 'viario previsto'), 'planned_road'),
        ('line', ('allineament', 'baulinie', 'build to line', 'alignements obligat', 'alineacion'), 'building_line'),
        ('line', ('limite di edificab', 'limiti di edificab', 'limite edificab', 'filo edilizio', 'baugrenze', 'building limit', 'setback line',
                 'recul obligatoire', 'marge de recul'), 'building_limit'),
        ('line', ('limite di piano', 'limiti di piano', 'perimetro di piano', 'perimetro del piano', 'plan boundary', 'plan limit', 'geltungsbereich',
                 'périmètre du plu', 'ámbito del plan'), 'plan_limit'),
        ('line', ('assi visual', 'asse visual', 'assi prospettic', 'sight line', 'view axis', 'view corridor', 'sichtachse', 'axes visuels',
                 'ejes visual'), 'view_axis'),
        ('line', ('fronti commercial', 'fronte commercial', 'fronti attiv', 'fronte attiv', 'active frontage', 'shopping frontage', 'retail frontage',
                 'linéaires commerciaux', 'linéaire commercial', 'ejes comerc'), 'active_front'),
        ('line', ('connessioni verdi', 'connessione verde', 'cinture verdi', 'green link', 'grünverbindung', 'grünzug', 'liaisons vertes',
                 'corredores verdes'), 'green_link'),
        ('line', ('ippovi', 'horse trail', 'bridleway', 'reitweg', 'sentiers équestres', 'pistes équestres', 'rutas ecuestres'), 'horse_trail'),
        ('line', ('strade del vino', 'strada del vino', 'strade dei sapori', 'wine route', 'wine road', 'weinstraße', 'route des vins', 'rutas del vino',
                 'ruta del vino', 'rota dos vinhos'), 'wine_route'),
        ('line', ('strade panoramic', 'strada panoramic', 'strade scenic', 'scenic road', 'scenic route', 'panoramastraße', 'routes panoramiques',
                 'route panoramique', 'carreteras panorám'), 'scenic_road'),
        ('line', ('percorsi in canoa', 'percorso in canoa', 'percorsi fluviali', 'canoe route', 'canoe trail', 'kayak', 'kanuroute', 'kanustreck',
                 'parcours canoë', 'rutas en canoa'), 'canoe_route'),
        ('line', ('vie ferrate', 'via ferrata', 'ferrate!', 'klettersteig'), 'via_ferrata'),
        ('line', ('sci di fondo', 'cross country ski', 'nordic ski', 'langlauf', 'loipe', 'ski de fond', 'esquí de fondo'), 'nordic_ski'),
        ('line', ('piste da sci', 'pista da sci', 'piste sci', 'ski run', 'ski slope', 'ski piste', 'skipiste', 'skiabfahrt', 'pistes de ski',
                 'pistas de esquí', 'pistas de esqui'), 'ski_run'),
        ('line', ('funivi', 'seggiovi', 'cabinovi', 'sciovi', 'impianti di risalita', 'cable car', 'cableway', 'chairlift', 'ski lift', 'seilbahn',
                 'skilift', 'téléphérique', 'télésiège', 'remontées mécan', 'teleféric', 'telesilla'), 'cableway'),
        ('line', ('via francigena', 'cammino di', 'cammini!', 'cammino!', 'pilgrim', 'pilgerweg', 'jakobsweg', 'chemins de saint', 'camino de santiago',
                 'caminos de santiago', 'fernwanderweg', 'long distance path', 'grande randonnée'), 'walking_route'),
        ('line', ('corridoi ecol', 'corridoio ecol', 'corridoi faun', 'corridoio faun', 'ecological corridor', 'wildlife corridor', 'biotopverbund',
                  'corridors écol', 'corridor écol', 'corredores ecol', 'corredor ecol'), 'eco_corridor'),
        ('line', ('barriere faun', 'barriera faun', 'barriere per la fauna', 'barriere anfibi', 'amphibian fence', 'wildlife fence', 'amphibienzaun',
                  'wildzaun'), 'fauna_barrier'),
        ('line', ('transett', 'transect', 'transekt'), 'transect'),
        ('line', ('isobat', 'isobath', 'batimetr', 'bathymetr', 'bathymétr', 'tiefenlin', 'depth contour'), 'isobath'),
        ('line', ('cavi sottomarin', 'cavo sottomarin', 'submarine cable', 'undersea cable', 'seekabel', 'câbles sous', 'cables submarin', 'cabos submarin'), 'sea_cable'),
        ('line', ('condotte sottomarin', 'condotta sottomarin', 'condotte a mare', 'submarine pipe', 'offshore pipe', 'conduites sous-marin'), 'sea_pipe'),
        ('line', ('costa in avanz', 'coste in avanz', 'avanzamento della costa', 'avanzamento cost', 'shoreline accretion', 'coastal accretion'), 'shore_advance'),
        ('line', ('erosione cost', 'erosione della costa', 'coste in eros', 'costa in eros', 'arretramento', 'coastal erosion', 'shoreline retreat', 'küstenerosion',
                  'érosion côti', 'recul du trait de côte', 'erosión coster', 'erosão costeira'), 'shore_erosion'),
        ('line', ('scoglier', 'pennelli!', 'frangiflutt', 'breakwater', 'groyne', 'wellenbrecher', 'buhnen', 'brise-lames', 'rompeolas', 'quebra-mar'), 'breakwater'),
        ('line', ('rotte!', 'canali navigab', 'canale navigab', 'shipping lane', 'navigation channel', 'fairway', 'fahrwasser', 'chenal', 'chenaux',
                  'canal navegab'), 'sea_lane'),
        ('line', ('sovrascorr', 'thrust', 'überschieb', 'ueberschieb', 'chevauch', 'cabalgam', 'cavalgam', 'faglie inverse', 'faglia inversa',
                  'reverse fault', 'faille inverse', 'failles inverses', 'falla inversa', 'fallas inversas', 'falha inversa', 'falhas inversas'), 'thrust'),
        ('line', ('faglia diretta', 'faglie dirette', 'faglie normali', 'normal fault', 'abschiebung', 'faille normale', 'failles normales',
                  'falla normal', 'fallas normales', 'falha normal', 'falhas normais'), 'normal_fault'),
        ('line', ('trascorrenti destr', 'trascorrente destr', 'dextral', 'right lateral', 'right-lateral'), 'dextral_fault'),
        ('line', ('trascorrenti sinistr', 'trascorrente sinistr', 'sinistral', 'left lateral', 'left-lateral'), 'sinistral_fault'),
        ('line', ('faglie incert', 'faglia incert', 'faglie presunt', 'faglia presunt', 'inferred fault', 'concealed fault'), 'inferred_fault'),
        ('line', ('faglia!', 'faglie!', 'fault!', 'faults!', 'verwerfung', 'faille!', 'failles!', 'falla!', 'fallas!', 'falha!', 'falhas!'), 'fault'),
        ('line', ('traccia di sezion', 'tracce di sezion', 'traccia sezion', 'tracce sezion', 'section line', 'section trace', 'cross section',
                  'cross-section', 'profilspur', 'schnittlin', 'traces de coupe', 'trace de coupe'), 'section_trace'),
        ('line', ('scarpat', 'orlo di', 'orli di', 'nicchia di', 'nicchie di', 'scarp!', 'scarps!', 'escarp', 'geländekant'), 'scarp'),
        ('line', ('argine!', 'argini!', 'arginat', 'levee', 'embankment', 'deich', 'digues!', 'digue!', 'diques!', 'dique!'), 'levee'),
        ('line', ('evacua', 'évacua', 'vie di fuga', 'via di fuga', 'allontanament', 'escape route', 'fluchtweg'), 'evacuation'),
        ('line', ('direzione di flusso', 'direzione flusso', 'direzione di deflusso', 'verso di scorr', 'flow direction', 'fließricht'), 'flow'),
        ('line', ('limite di scavo', 'limiti di scavo', 'limite scavo', 'excavation limit', 'excavation edge', 'grabungsgrenze'), 'dig_limit'),
        ('line', ('strutture murarie', 'struttura muraria', 'murature', 'muratura', 'muri antich', 'masonry'), 'old_wall'),
        ('line', ('ipotesi ricostr', 'strutture ipotetic', 'struttura ipotetic', 'hypothetical'), 'hypothesis'),
        ('line', ('us negativ', 'unità negativ', 'tagli archeolog'), 'dig_cut'),
        ('line', ('centuriaz', 'viabilità antic', 'viabilita antic', 'viabilità roman', 'viabilita roman', 'strade antich', 'strada antic', 'strade roman',
                  'via romana', 'vie romane', 'roman road', 'ancient road', 'römerstr', 'voies romaines', 'calzadas'), 'ancient_road'),
        ('line', ('siepi!', 'siepe!', 'filari!', 'filare!', 'hedge', 'tree row', 'hecken', 'haies!', 'setos!', 'sebes!'), 'hedgerow'),
        ('line', ('muretti', 'muretto', 'muri a secco', 'terrazzament', 'dry stone', 'drystone', 'trockenmauer', 'pierre sèche', 'piedra seca',
                  'pedra seca'), 'dry_wall'),
        ('line', ('canali irrig', 'canale irrig', 'canali di bonific', 'rete irrigu', 'irrigation', 'bewässerung', 'acequia'), 'canal'),
        ('line', ('curve di livello', 'curva di livello', 'contour', 'isoips', 'höhenlin', 'hoehenlin', 'courbes de niveau', 'curvas de niv'), 'contour'),
        ('line', ('acquedott', 'fognat', 'fognar', 'sewer', 'water main', 'kanalis', 'assainiss', 'alcantarill', 'saneam', 'esgot'), 'water_network'),
        ('line', ('elettrodott', 'linee elettr', 'linea elettr', 'power line', 'powerline', 'alta tension', 'hochspannung', 'haute tension'), 'power_line'),
        ('line', ('traghett', 'ferry', 'ferries', 'fährlin'), 'ferry'),
        ('line', ('tram!', 'trams!', 'tramway', 'tramvi', 'tranvi', 'straßenbahn', 'strassenbahn', 'streetcar', 'light rail'), 'tram'),
        ('line', ('autobus', 'bus!', 'buses!', 'buslin', 'busline'), 'bus_line'),
        ('line', ('autostrad', 'motorway', 'freeway', 'autobahn', 'autoroute', 'autopista', 'autoestrada'), 'motorway'),
        ('line', ('superstrad', 'tangenzial', '&statal', '&trunk', 'expressway', 'bundesstr', 'route nationale', 'routes nationales', 'autovía', 'autovia'), 'trunk_road'),
        ('line', ('&provincial', '&secondar', 'landesstr', 'landstr', 'kreisstr', '&départementale', '&departementale', '&secundari'), 'secondary_road'),
        ('line', ('sterrat', 'interpoder', 'carrarecc', '&vicinal', '&campestr', '&forestal', 'dirt road', 'unpaved', 'feldweg'), 'dirt_road'),
        ('line', ('&comunal', '&local', '&residen', '&quartier', '&minor', 'gemeindestr'), 'local_road'),
        ('line', ('fium', 'river', 'stream', 'hydro', 'idrograf'), 'watercourse'),
        ('line', ('cicl', 'cycl', 'bike'), 'cycleway'),
        ('line', ('pedon', 'pedestrian', 'footway', 'marciap'), 'pedestrian'),
        ('line', ('sentier', 'trail', 'footpath', 'path'), 'trail'),
        ('line', ('metro!', 'metros!', 'subway', 'u-bahn', 'ubahn', 'linea metropolitana', 'linee metropolitane'), 'metro'),
        ('line', ('ferrov', 'rail', 'tram', 'metro!', 'bahn', 'treni'), 'railway'),
        ('line', ('strad', 'road', 'highway', 'viabil', 'street', 'strass', 'straß', 'calles!', 'carreter', 'estrada'), 'road'),
        ('polygon', ('hazard', 'risk', 'rischi', 'pericol', 'gefahr', 'aléa', 'riesgo', 'peligro', 'perigo'), 'risk'),
        ('polygon', ('centro storic', 'centri storic', 'nuclei storic', 'nucleo storic', 'historic centre', 'historic center', 'conservation area',
                    'altstadt', 'centre historique', 'centres anciens', 'centro histór', 'cascos históric', 'casco históric'), 'historic_centre'),
        ('polygon', ('vincolo paesagg', 'vincoli paesagg', 'beni paesagg', 'bene paesagg', 'landscape constraint', 'landscape protection',
                    'sites inscrits', 'sites classés', 'paisaje protegido'), 'landscape_constraint'),
        ('polygon', ('inedificab', 'non aedificand', 'unbuildable', 'no build', 'bauverbot', 'inconstructib', 'no edificab'), 'no_build'),
        ('polygon', ('fasce di rispetto', 'fascia di rispetto', 'zone di rispetto', 'zona di rispetto', 'rispetto cimiter', 'setback area', 'easement',
                    'schutzstreifen', 'marges de recul', 'servidumbre'), 'respect_area'),
        ('polygon', ('piani attuativ', 'piano attuativ', 'piani di lottizz', 'lottizzazion', 'piani particolareggiat', 'programmi integrati',
                    'master plan', 'masterplan', 'vorhabenbezogen', 'zac!', 'planes parciales', 'plan parcial'), 'implementing_plan'),
        ('polygon', ('rigenerazion', 'riqualificazione urban', 'urban regeneration', 'urban renewal', 'stadtumbau', 'sanierungsgebiet',
                    'renouvellement urbain', 'rénovation urbaine', 'regeneración urb', 'reabilitação urb'), 'regeneration'),
        ('polygon', ('attrezzature pubbl', 'servizi pubblic', 'standard urbanist', 'aree a standard', 'aree per servizi', 'public facilit', 'gemeinbedarf',
                    'équipements publics', 'equipamientos', 'equipamentos coletivos'), 'public_services'),
        ('polygon', ('aree produttiv', 'area produttiv', 'insediamenti produttiv', 'aree industrial', 'zone industrial', 'zona industrial',
                    'industrial area', 'industrial zone', 'gewerbegebiet', 'industriegebiet', "zones d'activité", 'zones industrielles',
                    'polígonos industr'), 'productive_area'),
        ('polygon', ('aree commercial', 'area commercial', 'centri commercial', 'commercial area', 'retail park', 'shopping area', 'einkaufszent',
                    'zones commerciales', 'zonas comercial'), 'commercial_area'),
        ('polygon', ('comprensori sciist', 'comprensorio sciist', 'area sciab', 'aree sciab', 'ski area', 'ski resort', 'skigebiet', 'domaines skiables',
                    'domaine skiable', 'estaciones de esquí'), 'ski_area'),
        ('polygon', ('stabilimenti baln', 'stabilimento baln', 'concessioni baln', 'concessioni demanial', 'spiagge attrezzat', 'beach concession',
                    'strandbad', 'plages concéd', 'concessions de plage', 'concesiones de playa'), 'beach_concession'),
        ('polygon', ('campegg', 'villaggi turistic', 'campsite', 'camp site', 'campingpl', 'terrains de camping', 'campings!', 'parques de campismo'),
                    'campsite_area'),
        ('polygon', ('distretti turist', 'distretto turist', 'ambiti turist', 'tourist area', 'tourism area', 'tourismusgebiet', 'tourismusregion',
                    'zones touristiques', 'zonas turístic'), 'tourist_district'),
        ('polygon', ('posidon', 'fanerogam', 'seagrass', 'seegras', 'herbiers', 'praderas marin', 'pradarias marin', 'cymodocea', 'zostera'), 'seagrass'),
        ('polygon', ('corallig', 'corall', 'coral', 'korallen', 'corail', 'coraux'), 'coral'),
        ('polygon', ('fondali sabb', 'fondale sabb', 'fondi sabb', 'sandy seabed', 'sandy bottom'), 'sand_bottom'),
        ('polygon', ('fondali fang', 'fondale fang', 'fondi fang', 'muddy seabed', 'muddy bottom'), 'mud_bottom'),
        ('polygon', ('fondali ghiai', 'fondale ghiai', 'gravel seabed'), 'gravel_bottom'),
        ('polygon', ('fondali rocc', 'fondale rocc', 'fondi rocc', 'rocky seabed', 'rocky bottom', 'rocky reef'), 'rock_bottom'),
        ('polygon', ('acquacolt', 'itticolt', 'mitilicolt', 'maricolt', 'allevamenti ittic', 'fish farm', 'aquacult', 'aquakult', 'acuicult', 'aquicult'), 'aquaculture'),
        ('polygon', ('divieto di ancor', 'divieto ancor', 'no anchor', 'anchoring prohib', 'ankerverbot', 'mouillage interdit', 'fondeo prohib'), 'no_anchor'),
        ('polygon', ('aree nucleo', 'area nucleo', 'core area', 'nodi ecolog', 'nodi della rete ecolog', 'réservoirs de biodiv', 'réservoir de biodiv',
                     'áreas núcleo', 'biotopverbund kern'), 'core_area'),
        ('polygon', ('zone tampone', 'aree tampone', 'fasce tampone', 'fascia tampone', 'buffer zone', 'pufferzone', 'zones tampon', 'amortiguam',
                     'amortecim'), 'buffer_zone'),
        ('polygon', ('stepping stone', 'isole di biodiv', 'isole di passaggio', 'trittstein'), 'stepping_stone'),
        ('polygon', ('dune!', 'dunes!', 'dünen', 'dunas!', 'duna!'), 'dune'),
        ('polygon', ('habitat', 'biotop', 'lebensraumtyp'), 'habitat_area'),
        ('polygon', ('frana!', 'frane!', 'landslide', 'erdrutsch', 'rutschung', 'glissements de terrain', 'deslizam'), 'landslide_area'),
        ('polygon', ('allagab', 'allagat', 'inondab', 'inondat', 'esondab', 'esondaz', 'alluvioni!', 'alluvione!', 'flood', 'überschwemm',
                     'ueberschwemm', 'inundab', 'inundaci', 'inundaç'), 'flood_area'),
        ('polygon', ('percorse dal fuoco', 'percorsa dal fuoco', 'incendi', 'incêndi', 'burnt', 'burned', 'wildfire', 'waldbrand', 'brandfläch',
                     'quemad', 'ardida'), 'burnt_area'),
        ('polygon', ('aree di attesa', 'area di attesa', 'aree attesa', 'assembly area', 'sammelpl', 'de rassemblement', 'de encuentro',
                     'de encontro'), 'assembly_zone'),
        ('polygon', ('ammassament', 'staging area', 'bereitstellungsr'), 'staging_zone'),
        ('polygon', ('aree di accoglienza', 'area di accoglienza', 'aree accoglienza', 'aree di ricovero', 'area di ricovero', 'aree ricovero',
                     'aree di assistenza', 'area di assistenza', 'tendopol', 'attendament', 'emergency shelter', 'emergency camp'), 'camp_zone'),
        ('polygon', ('fran', 'flood', 'hazard', 'risk', 'rischio'), 'risk'),
        ('polygon', ('potenzial', 'potential', 'trasformaz', 'dismess', 'brownfield'), 'future_park'),
        ('polygon', ('necropol', 'sepoltur', 'aree funerar', 'area funerar', 'burial', 'sépultur', 'sepultur'), 'burial_area'),
        ('polygon', ('frammenti fittil', 'materiale mobile', 'materiali mobili', 'sherd', 'pottery'), 'sherd_area'),
        ('polygon', ('strutture murarie', 'struttura muraria', 'murature', 'muratura', 'masonry'), 'masonry'),
        ('polygon', ('aree di scavo', 'area di scavo', 'saggi di scavo', 'saggio di scavo', 'scavi archeolog', 'saggi archeolog', 'excavation', 'fouilles!',
                     'grabungsfl'), 'dig_area'),
        ('polygon', ('archeolog', 'archaeolog', 'archéolog', 'archäolog', 'arqueolog'), 'arch_area'),
        ('polygon', ('vignet', 'vigne!', 'vineyard', 'weinberg', 'weinbau', 'vignoble', 'viñed', 'vinhas!'), 'vineyard'),
        ('polygon', ('olivet', 'ulivet', 'olive grove', 'olive orchard', 'oliveraie', 'olivar', 'olivais', 'olivenh'), 'olive_grove'),
        ('polygon', ('frutteto', 'frutteti', 'agrumet', 'nocciolet', 'mandorlet', 'orchard', 'obstbau', 'vergers!', 'frutales', 'pomares'), 'orchard'),
        ('polygon', ('risaia', 'risaie', 'rice field', 'rice!', 'paddy', 'paddies', 'reisfeld', 'rizière', 'arrozal', 'arrozai'), 'rice_field'),
        ('polygon', ('pascol', 'prati!', 'prato!', 'praterie', 'pasture', 'meadow', 'grassland', 'grünland', 'weideland', 'prairie', 'pastizal',
                     'pastagen'), 'pasture'),
        ('polygon', ('serre!', 'serra agric', 'greenhouse', 'gewächsh', 'serres!', 'invernadero', 'estufas'), 'greenhouse'),
        ('polygon', ('irrigu', 'irrigat', 'bewässer', 'regadío', 'regadio'), 'irrigated_area'),
        ('polygon', ('seminativ', 'arable', 'ackerland', 'terres arables', 'terras aráveis'), 'arable'),
        ('polygon', ('particell', 'catastal', 'catastral', 'catasto terreni', 'catasto dei terreni', 'catasto fabbricati', 'catasto urbano', 'cadast', 'parcel',
                     'flurst', 'liegenschaftskat', 'katasterpar', 'katasterkart'), 'parcel'),
        ('polygon', ('laghi!', 'lago!', 'lagos!', 'lake', 'lacs!', 'waterbod', 'reservoir', 'specchi d', 'stausee', 'embalse', 'étang'), 'lake'),
        ('polygon', ('agricol', 'coltiv', 'coltur', 'farmland', 'cropland', 'cultivo'), 'farmland'),
        ('polygon', ('edific', 'building', 'urban', 'residen'), 'residential'),
        ('polygon', ('bosch', 'forest', 'veget', 'landcover'), 'vegetation'),
        ('polygon', ('protected', 'protett', 'national park', 'nationalpark', 'naturpark', 'nature reserve', 'parchi naz', 'parco naz', 'parchi reg', 'parco reg',
                     'parchi natur', 'parco natur', 'parc natur', 'parcs natur', 'parque nac', 'parques nac', 'parque natur', 'parques natur'), 'protected'),
        ('polygon', ('park!', 'parks!', 'parchi urban', 'giardin', 'garden', 'aree verdi', 'verde pubbl', 'green space', 'grünfl', 'espaces verts', 'zonas verdes'), 'vegetation'),
    )
    for geometry, terms, symbol_id in candidates:
        if geometry != kind:
            continue
        matched = next((term.strip('&!') for term in terms if _found(term, name)), None)
        if matched:
            return {'id': symbol_id, 'confidence': 'context',
                    'reason': 'layer name', 'matched': matched}
    for geometry, terms, symbol_id in candidates:
        if geometry != kind or symbol_id not in _BY_FIELDS:
            continue
        matched = next((term for term in terms if term in field_names), None)
        if matched:
            return {'id': symbol_id, 'confidence': 'field',
                    'reason': 'field names', 'matched': matched}
    return {'id': {'point':'monitoring', 'line':'boundary',
                   'polygon':'vegetation'}.get(kind),
            'confidence': 'generic', 'reason': 'geometry only', 'matched': None}


def recommend_symbol_id(kind, layer_name, fields=()):
    """Legacy API retained for callers of the original Symbol Studio catalog."""
    return recommend_symbol(kind, layer_name, fields)['id']


@lru_cache(maxsize=256)
def check_svg(text):
    """The text itself when it holds nothing but plain shapes, else ValueError. svg_import.py writes such texts; a pack may hold anything."""
    if not isinstance(text, str) or not 1 <= len(text) <= MAX_SVG or '<!' in text or '<?' in text:
        raise ValueError('Unsupported SVG drawing.')
    try:
        root = ET.fromstring(text)  # nosec B314 - no DTD or entities, limited size
    except ET.ParseError:
        raise ValueError('Corrupted SVG drawing.') from None
    space = '{http://www.w3.org/2000/svg}'
    for element in root.iter():
        tag = element.tag[len(space):] if str(element.tag).startswith(space) else ''
        known = {'viewBox', 'width', 'height'} if element is root else _SVG_LOOK | set(SVG_SHAPES.get(tag, ()))
        if (tag != 'svg' if element is root else tag != 'g' and tag not in SVG_SHAPES) or not set(element.attrib) <= known or (element.text or '').strip():
            raise ValueError('Unsupported SVG drawing.')
        if any(not SVG_NUMBERS.fullmatch(v) or 'url' in v.lower() for v in element.attrib.values()):
            raise ValueError('Unsupported SVG drawing.')
    return text


def slug(value):
    out = re.sub(r'[^a-z0-9._-]+', '-', str(value).strip().lower()).strip('.-_')
    return out[:48] or 'symbol'


def _text(value, label, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f'{label}: required text (max {limit} characters).')
    if any(ord(x) < 32 for x in value):
        raise ValueError(f'{label}: control characters are not allowed.')
    return value.strip()


def _number(value, label, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f'{label}: invalid number.')
    result = float(value)
    if not math.isfinite(result) or not low <= result <= high:
        raise ValueError(f'{label}: expected {low} through {high}.')
    return round(result, 3)


def normalize(symbol):
    if not isinstance(symbol, dict):
        raise ValueError('Symbol must be a JSON object.')
    if not set(symbol).issubset(set(BUILTIN[0]) | {'native_xml', 'svg'}):
        raise ValueError('Unsupported symbol fields.')
    kind = symbol.get('kind')
    if kind not in KINDS:
        raise ValueError('Unsupported symbol geometry.')
    identifier = _text(symbol.get('id'), 'id', 81)
    if not ID.fullmatch(identifier):
        raise ValueError('Invalid symbol id.')
    result = dict(symbol)
    result['id'] = identifier
    result['kind'] = kind
    result['name'] = _text(result.get('name'), 'name', 96)
    result['category'] = _text(result.get('category', 'Generale'), 'category', 48)
    for key, default in (('color', '#639C80'), ('outline_color', '#243A3E')):
        value = result.get(key, default)
        if not isinstance(value, str) or not HEX.fullmatch(value):
            raise ValueError(f'{key}: expected a six-digit HEX color.')
        result[key] = value.upper()
    for key, low, high, default in (
        ('size', 0.5, 40, 3.3), ('width', 0.1, 15, 0.55),
        ('outline_width', 0, 10, 0.22)):
        result[key] = _number(result.get(key, default), key, low, high)
    for key, opts, default in (
        ('shape', SHAPES, 'circle'), ('line_style', LINE_STYLES, 'solid'),
        ('fill_style', FILL_STYLES, 'solid')):
        value = result.get(key, default)
        if value not in opts and not (key == 'shape' and value == OWN_ICON and 'svg' in result):
            raise ValueError(f'Unsupported {key}.')
        result[key] = value
    if 'svg' in result:
        if kind != 'point' or result['shape'] != OWN_ICON:
            raise ValueError('Unsupported SVG drawing.')
        check_svg(result['svg'])
    xml = result.get('native_xml')
    if xml is not None:
        if not isinstance(xml, str) or not 1 <= len(xml) <= 150000:
            raise ValueError('QGIS symbol XML is too large or invalid.')
        upper = xml.upper()
        if any(s in upper for s in ('<!DOCTYPE', '<!ENTITY', '<?XML-STYLESHEET', '<SCRIPT')):
            raise ValueError('Unsafe XML declaration.')
        if '<symbol ' not in xml and '<symbol>' not in xml:
            raise ValueError('Missing QGIS XML symbol node.')
    return result


def validate_collection(symbols):
    if not isinstance(symbols, list) or not 1 <= len(symbols) <= MAX_SYMBOLS:
        raise ValueError('Pack must contain 1 to 100 symbols.')
    normalized = [normalize(s) for s in symbols]
    ids = [s['id'] for s in normalized]
    if len(set(ids)) != len(ids):
        raise ValueError('Duplicate symbol identifiers in a pack.')
    return normalized


def _json_bytes(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True).encode('utf-8')


def write_pack(destination, title, author, license_id, symbols):
    title = _text(title, 'title', 120)
    author = _text(author, 'author', 120)
    if license_id not in LICENSES:
        raise ValueError('Choose a supported pack license.')
    normalized = validate_collection(list(symbols))
    manifest = {'format':FORMAT, 'title':title, 'author':author,
                'license':license_id, 'count':len(normalized), 'version':'1.0.0',
                'notes':'Created in EnviroStyle. SVG/external resources are not bundled.'}
    assets = {'manifest.json': _json_bytes(manifest),
              'symbols.json': _json_bytes(normalized)}
    if sum(map(len, assets.values())) > MAX_PACK_BYTES:
        raise ValueError('Pack exceeds the maximum size.')
    dest = Path(destination)
    if dest.suffix.lower() not in ('.envirostylepack', '.zip'):
        raise ValueError('Use the .envirostylepack file extension.')
    # No extraction of pack contents; no executable files are ever included.
    with zipfile.ZipFile(dest, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for name, value in assets.items():
            z.writestr(name, value)
    return manifest


def read_pack(source):
    path = Path(source)
    if path.stat().st_size > MAX_PACK_BYTES:
        raise ValueError('Pack is too large.')
    with zipfile.ZipFile(path, 'r') as z:
        infos = z.infolist()
        if len(infos) != 2 or {x.filename for x in infos} != {'manifest.json', 'symbols.json'}:
            raise ValueError('Invalid pack contents; only manifest.json and symbols.json are allowed.')
        if any(x.file_size > MAX_PACK_BYTES for x in infos):
            raise ValueError('Uncompressed pack content is too large.')
        if sum(x.file_size for x in infos) > MAX_PACK_BYTES:
            raise ValueError('Uncompressed pack exceeds the maximum size.')
        # Bounded reads, regardless of compressed size.
        manifest = json.loads(z.read('manifest.json').decode('utf-8'))
        symbols = json.loads(z.read('symbols.json').decode('utf-8'))
    if not isinstance(manifest, dict) or manifest.get('format') != FORMAT:
        raise ValueError('Unsupported EnviroStyle pack version.')
    if set(manifest) != {'format', 'title', 'author', 'license', 'count', 'version', 'notes'}:
        raise ValueError('Invalid pack manifest.')
    _text(manifest.get('title'), 'title', 120)
    _text(manifest.get('author'), 'author', 120)
    if manifest.get('license') not in LICENSES:
        raise ValueError('Unsupported license.')
    normalized = validate_collection(symbols)
    if manifest.get('count') != len(normalized):
        raise ValueError('Manifest count mismatch.')
    return manifest, normalized


def read_library(path):
    p = Path(path)
    if not p.exists():
        return []
    if p.stat().st_size > MAX_PACK_BYTES:
        raise ValueError('Symbol library is too large.')
    content = json.loads(p.read_text(encoding='utf-8'))
    if not isinstance(content, list):
        raise ValueError('Invalid symbol library.')
    if not content:
        return []
    return validate_collection(content)


def save_library(path, symbols):
    p = Path(path)
    data = validate_collection(list(symbols)) if symbols else []
    content = _json_bytes(data)
    if len(content) > MAX_PACK_BYTES:              # read_library would refuse it at the next start
        raise ValueError('Symbol library is too large.')
    p.parent.mkdir(parents=True, exist_ok=True)
    # One atomic replace prevents partial writes if QGIS exits during a save.
    temp = p.with_name(p.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        temp.write_bytes(content)
        os.replace(str(temp), str(p))
    finally:
        if temp.exists():
            temp.unlink()
    return len(data)


def unique_ids(incoming, existing, taken=()):
    """Keep both previous and imported symbols, without clobbering user styles. taken: ids of the symbols of the plugin."""
    previous = [normalize(s) for s in existing]
    used = {s['id'] for s in previous} | set(taken)
    for raw in incoming:
        symbol = normalize(raw)
        base = slug(symbol['id'])
        candidate = base
        idx = 2
        while candidate in used:
            candidate = f'{base}-{idx}'
            idx += 1
        symbol['id'] = candidate
        used.add(candidate)
        previous.append(symbol)
        if len(previous) > MAX_SYMBOLS:
            raise ValueError('Symbol library is full (maximum 100).')
    return previous
