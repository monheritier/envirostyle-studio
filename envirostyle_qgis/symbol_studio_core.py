"""EnviroStyle Symbol Studio catalog and self-contained pack format.

This module intentionally has no QGIS/Qt imports. A pack is a ZIP containing
manifest.json and symbols.json only. No code, SVG, remote links or extraction.
"""
from __future__ import annotations

import json
import math
import os
import re
import uuid
import zipfile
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
}
SHAPES = ('circle', 'square', 'diamond', 'triangle', 'star', 'cross', 'cross2', 'pentagon', *ICONS)
# rail: white dashes on top; cased: a road with its border; dual: the same with a line in the middle; ticks: tram sleepers
# one-sided signs stand on the right of the direction the line was drawn in, the rule of the geological maps ("left" turns them)
ONE_SIDED = ('barbs', 'teeth', 'comb')
LINE_STYLES = ('solid', 'dash', 'dot', 'dash dot', 'rail', 'cased', 'dual', 'ticks', *ONE_SIDED, *(f'{s} left' for s in ONE_SIDED),
               'dextral', 'sinistral', 'bank', 'arrows', 'section')
# hatch: coloured lines on a veil of the same colour; debris: small triangles; waves: water that goes and comes; flames: ground the fire went over
FILL_STYLES = ('solid', 'b_diagonal', 'f_diagonal', 'cross', 'dense3', 'hatch', 'debris', 'waves', 'flames')
# signs drawn for EnviroStyle and repeated along a line or over an area (100 x 100, one colour)
SIGNS = {
    'dextral': 'M10 36 H90 L62 14 V28 H10 Z M90 64 H10 L38 86 V72 H90 Z',
    'sinistral': 'M90 36 H10 L38 14 V28 H90 Z M10 64 H90 L62 86 V72 H10 Z',
    'waves': 'M4 30 Q20 10 35 26 T66 26 T96 26 V38 Q81 22 66 38 T35 38 T4 42 Z M4 66 Q20 46 35 62 T66 62 T96 62 V74 Q81 58 66 74 T35 74 T4 78 Z',
    'flames': 'M52 4 Q60 26 74 40 Q90 58 80 78 Q70 96 50 96 Q30 96 20 78 Q12 58 28 42 Q30 54 38 56 Q36 26 52 4 Z '
              'M50 62 Q38 72 40 82 Q43 90 50 90 Q58 90 61 82 Q62 72 50 62 Z',
}
LICENSES = ('CC0-1.0', 'CC-BY-4.0', 'CC-BY-SA-4.0', 'All-Rights-Reserved')
MAX_PACK_BYTES = 2 * 1024 * 1024
MAX_SYMBOLS = 100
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
# known only from the layer name: a column called "tram" or "parking" is in every OpenStreetMap export
_BY_NAME = {'motorway', 'trunk_road', 'secondary_road', 'local_road', 'dirt_road', 'tram', 'metro', 'bus_line', 'ferry', 'water_network',
            'power_line', 'contour', 'fault', 'normal_fault', 'thrust', 'dextral_fault', 'sinistral_fault', 'inferred_fault', 'section_trace',
            'scarp', 'levee', 'flow', 'evacuation', 'bedding', 'borehole', 'landslide_point', 'assembly_point', 'camp', 'staging_point', 'gate',
            'hydrant', 'landslide_area', 'flood_area', 'burnt_area', 'assembly_zone', 'staging_zone', 'camp_zone', 'school', 'parking', 'stop', 'station', 'monument', 'spring_well', 'lake', 'farmland', 'parcel'}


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


def recommend_symbol(kind, layer_name, fields=()):
    """Return a safe starting preset, its evidence and its confidence.

    This is a deterministic UI suggestion, NEVER an instruction to restyle data.
    Confidence is based on whether matching vocabulary appeared in the layer
    name or only in field names. A fallback is explicitly marked as generic.
    """
    name = str(layer_name).casefold().replace('_', ' ')
    field_names = ' '.join(str(f) for f in fields).casefold()
    candidates = (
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
                   'metro station', 'subway station', 'bahnhof', 'bahnhöf', 'gare!', 'gares!'), 'station'),
        ('point', ('monument', 'museo!', 'musei!', 'museum', 'musée', 'museos!', 'museus!', 'denkmal', 'denkmäl', 'archeolog', 'archaeolog'), 'monument'),
        ('point', ('pozzi!', 'pozzo!', 'sorgent', 'well!', 'wells!', 'springs!', 'brunnen', 'puits', 'pozos!', 'poços!', 'manantial'), 'spring_well'),
        ('point', ('hospital', 'ospedal', 'clinic', 'sanitari'), 'hospital'),
        ('point', ('alber', 'tree', 'arbore'), 'tree'),
        ('point', ('sensor', 'stazion', 'monitor', 'station'), 'monitoring'),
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
        ('line', ('strad', 'road', 'highway', 'viabil'), 'road'),
        ('polygon', ('hazard', 'risk', 'rischi', 'pericol', 'gefahr', 'aléa', 'riesgo', 'peligro', 'perigo'), 'risk'),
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
        ('polygon', ('particell', 'catast', 'cadast', 'parcel', 'flurst', 'kataster'), 'parcel'),
        ('polygon', ('laghi!', 'lago!', 'lagos!', 'lake', 'lacs!', 'waterbod', 'reservoir', 'specchi d', 'stausee', 'embalse', 'étang'), 'lake'),
        ('polygon', ('agricol', 'coltiv', 'coltur', 'vignet', 'olivet', 'farmland', 'cropland', 'vineyard', 'ackerland', 'cultivo'), 'farmland'),
        ('polygon', ('edific', 'building', 'urban', 'residen'), 'residential'),
        ('polygon', ('bosch', 'forest', 'veget', 'landcover'), 'vegetation'),
        ('polygon', ('park', 'protected', 'protett'), 'protected'),
    )
    for geometry, terms, symbol_id in candidates:
        if geometry != kind:
            continue
        matched = next((term.strip('&!') for term in terms if _found(term, name)), None)
        if matched:
            return {'id': symbol_id, 'confidence': 'context',
                    'reason': 'layer name', 'matched': matched}
    for geometry, terms, symbol_id in candidates:
        if geometry != kind or symbol_id in _BY_NAME:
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
    if not set(symbol).issubset(set(BUILTIN[0]) | {'native_xml'}):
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
        if value not in opts:
            raise ValueError(f'Unsupported {key}.')
        result[key] = value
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
    p.parent.mkdir(parents=True, exist_ok=True)
    # One atomic replace prevents partial writes if QGIS exits during a save.
    temp = p.with_name(p.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        temp.write_bytes(_json_bytes(data))
        os.replace(str(temp), str(p))
    finally:
        if temp.exists():
            temp.unlink()
    return len(data)


def unique_ids(incoming, existing):
    """Keep both previous and imported symbols, without clobbering user styles."""
    previous = [normalize(s) for s in existing]
    used = {s['id'] for s in previous}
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
