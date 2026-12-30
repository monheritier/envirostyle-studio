"""Thematic GIS domains: recognise the meaning of a category field and colour it well.

Pure Python (no QGIS). Each domain knows the values it understands (Italian,
English, the usual codes), the order of its classes and how to colour them:

- ``standard``: classes with colours fixed by a norm (Water Framework Directive
  status classes, CORINE Land Cover groups). The hue required by the norm is
  kept; only lightness and chroma are refined, so maps stay readable for ARPA
  and Regione reports while looking calmer than the raw RGB of the tables.
- ``ordinal``: ordered levels (risk R1-R4, hazard P1-P4, low...very high): a
  single warm ramp from pale yellow to deep red, never a rainbow.
- ``nominal``: categories with an established meaning (energy sources, water
  body types, contaminated sites): recognisable hues, toned to the palette.

Any other text field with a few values gets palette colours (generic_colors).
Nothing here changes data, class breaks or labels chosen by the user.
"""
from __future__ import annotations

import re
from collections import Counter
import unicodedata

from .matching import _make_oklch, clean_hex, to_oklch

def _calm(value):
    """A colour of an official table with its hue, lighter and less loud: a ground for the sign drawn on it."""
    light, chroma, hue = to_oklch(value)
    return light + (0.95 - light) * 0.5, chroma * 0.5, hue


# A class: key, Italian legend label, Oklch (L, C, H) of its colour, extra style
# keys (dash: dashed outline for uncertain states; width: line width in mm).
DOMAINS = (
    {'id': 'water_ecological', 'label': 'Stato ecologico delle acque', 'kind': 'standard',
     'fields': ('stato_eco', 'stato_ecologico', 'ecological_status', 'eco_status', 'seq', 'stato_ecol',
                'classe_eco', 'stato', 'status', 'classe', 'giudizio', 'liveco', 'limeco'),
     'layers': ('acqu', 'water', 'fium', 'corsi', 'lagh', 'river', 'lake', 'stazion', 'wfd', 'arpa', 'qualit'),
     'classes': (
         ('high', 'Elevato', (0.60, 0.12, 248), {}),
         ('good', 'Buono', (0.68, 0.14, 145), {}),
         ('moderate', 'Sufficiente', (0.87, 0.15, 98), {}),
         ('poor', 'Scarso', (0.72, 0.15, 55), {}),
         ('bad', 'Cattivo', (0.56, 0.17, 27), {}),
         ('unknown', 'Non classificato', (0.80, 0.0, 0), {'dash': True}),
     ),
     'values': {
         'high': ('elevato', 'ottimo', 'high', 'very good'),
         'good': ('buono', 'good'),
         'moderate': ('sufficiente', 'moderato', 'moderate', 'mediocre'),
         'poor': ('scarso', 'scadente', 'poor'),
         'bad': ('cattivo', 'pessimo', 'bad'),
         'unknown': ('non classificato', 'non determinato', 'nd', 'n.d.', 'n.c.', 'unknown', 'not classified',
                     'non valutato', 'not assessed'),
     }},
    {'id': 'water_chemical', 'label': 'Stato chimico delle acque', 'kind': 'standard',
     'fields': ('stato_chim', 'stato_chimico', 'chemical_status', 'chem_status', 'sca', 'scas', 'stato',
                'status', 'classe', 'giudizio'),
     'layers': ('acqu', 'water', 'fium', 'lagh', 'falda', 'sotterran', 'groundwater', 'chim', 'chem', 'arpa'),
     'classes': (
         ('good', 'Buono', (0.60, 0.12, 248), {}),
         ('failing', 'Non buono', (0.56, 0.17, 27), {}),
         ('unknown', 'Non classificato', (0.80, 0.0, 0), {'dash': True}),
     ),
     'values': {
         'good': ('buono', 'good', 'conforme'),
         'failing': ('non buono', 'scarso', 'failing to achieve good', 'not good', 'failing', 'poor',
                     'non conforme'),
         'unknown': ('non classificato', 'non determinato', 'nd', 'n.d.', 'unknown', 'non valutato'),
     }},
    {'id': 'water_body', 'label': 'Tipo di corpo idrico', 'kind': 'nominal',
     'fields': ('categoria', 'tipo', 'tipologia', 'type', 'category', 'cat_ci', 'tipo_ci'),
     'layers': ('corpi', 'corpo', 'idric', 'water', 'acqu'),
     'classes': (
         ('river', 'Corso d’acqua', (0.62, 0.11, 232), {}),
         ('lake', 'Lago / invaso', (0.72, 0.09, 218), {}),
         ('transitional', 'Acque di transizione', (0.70, 0.08, 190), {}),
         ('coastal', 'Acque marino-costiere', (0.50, 0.10, 252), {}),
         ('groundwater', 'Acque sotterranee', (0.78, 0.05, 275), {'dash': True}),
     ),
     'values': {
         'river': ('fiume', 'fiumi', 'corso d acqua', 'corsi d acqua', 'torrente', 'canale', 'river', 'rw', 'cw_fiume'),
         'lake': ('lago', 'laghi', 'invaso', 'invasi', 'lake', 'lw', 'reservoir'),
         'transitional': ('acque di transizione', 'transizione', 'laguna', 'lagune', 'transitional', 'tw'),
         'coastal': ('marino costiere', 'marino-costiere', 'acque marino costiere', 'costiere', 'coastal', 'cw', 'mare'),
         'groundwater': ('sotterranee', 'acque sotterranee', 'falda', 'acquifero', 'groundwater', 'gw'),
     }},
    {'id': 'contamination', 'label': 'Siti contaminati', 'kind': 'nominal',
     'fields': ('stato', 'stato_proc', 'stato_procedimento', 'iter', 'fase', 'status', 'stato_sito',
                'contaminazione', 'classe'),
     'layers': ('contamin', 'bonific', 'siti', 'sin', 'sir', 'inquin', 'suolo', 'sottosuolo', 'falda'),
     'classes': (
         ('contaminated', 'Contaminato', (0.55, 0.17, 25), {}),
         ('potential', 'Potenzialmente contaminato', (0.80, 0.14, 72), {'dash': True}),
         ('investigation', 'In caratterizzazione / indagine', (0.70, 0.14, 50), {'dash': True}),
         ('remediation', 'In bonifica / messa in sicurezza', (0.60, 0.11, 305), {}),
         ('remediated', 'Bonificato / certificato', (0.70, 0.10, 168), {}),
         ('clean', 'Non contaminato / procedimento concluso', (0.82, 0.07, 145), {}),
     ),
     'values': {
         'contaminated': ('contaminato', 'contaminata', 'sito contaminato', 'contaminated', 'csr superate'),
         'potential': ('potenzialmente contaminato', 'potenzialmente contaminata', 'potentially contaminated',
                       'csc superate', 'superamento csc', 'sospetto'),
         'investigation': ('in caratterizzazione', 'caratterizzazione', 'indagine', 'indagini preliminari',
                           'analisi di rischio', 'in istruttoria', 'investigation', 'under investigation'),
         'remediation': ('in bonifica', 'bonifica in corso', 'messa in sicurezza', 'misp', 'miso', 'mise',
                         'intervento in corso', 'under remediation', 'remediation'),
         'remediated': ('bonificato', 'bonificata', 'certificato', 'certificata', 'bonifica conclusa',
                        'certificazione', 'remediated'),
         'clean': ('non contaminato', 'non contaminata', 'procedimento concluso', 'concluso', 'archiviato',
                   'not contaminated', 'closed'),
     }},
    {'id': 'risk', 'label': 'Rischio / pericolosità', 'kind': 'ordinal',
     'fields': ('rischio', 'risk', 'pericolosita', 'pericolosità', 'hazard', 'classe', 'class', 'livello',
                'level', 'grado', 'categoria', 'per', 'ris', 'cl_rischio'),
     'layers': ('rischi', 'risk', 'pericol', 'hazard', 'pai', 'pgra', 'frane', 'alluvion', 'flood', 'idrogeol',
                'sism', 'incend', 'vulnerab', 'suscettib'),
     'classes': (
         ('l1', 'Molto basso / R1', None, {}),
         ('l2', 'Basso / R2', None, {}),
         ('l3', 'Medio / R3', None, {}),
         ('l4', 'Elevato / R4', None, {}),
         ('l5', 'Molto elevato', None, {}),
     ),
     'values': {
         'l1': ('molto basso', 'molto bassa', 'very low', 'trascurabile', 'nullo'),
         'l2': ('basso', 'bassa', 'low', 'moderato', 'moderata', 'scarso'),
         'l3': ('medio', 'media', 'medium', 'moderate', 'intermedio'),
         'l4': ('alto', 'alta', 'elevato', 'elevata', 'high'),
         'l5': ('molto alto', 'molto alta', 'molto elevato', 'molto elevata', 'very high', 'estremo'),
     }},
    {'id': 'energy', 'label': 'Fonti energetiche', 'kind': 'nominal',
     'fields': ('fonte', 'source', 'tipo', 'tipologia', 'type', 'tecnologia', 'technology', 'plant_source',
                'generator_source', 'power_source', 'fuel', 'combustibile', 'impianto', 'categoria'),
     'layers': ('energ', 'impiant', 'power', 'fer', 'rinnovab', 'renewab', 'fotovolt', 'eolic', 'centrali',
                'generator', 'plant'),
     'classes': (
         ('solar', 'Solare / fotovoltaico', (0.82, 0.16, 85), {}),
         ('wind', 'Eolico', (0.70, 0.10, 210), {}),
         ('hydro', 'Idroelettrico', (0.56, 0.13, 248), {}),
         ('biomass', 'Biomasse / biogas', (0.63, 0.12, 128), {}),
         ('geothermal', 'Geotermico', (0.60, 0.13, 38), {}),
         ('waste', 'Termovalorizzatore / rifiuti', (0.48, 0.07, 55), {}),
         ('storage', 'Accumulo / batterie', (0.62, 0.09, 185), {}),
         ('nuclear', 'Nucleare', (0.52, 0.13, 312), {}),
         ('fossil', 'Termoelettrico / fossile', (0.46, 0.02, 260), {}),
     ),
     'values': {
         'solar': ('solare', 'fotovoltaico', 'fotovoltaica', 'fv', 'pv', 'solar', 'photovoltaic', 'solar_pv',
                   'termodinamico', 'solare termico'),
         'wind': ('eolico', 'eolica', 'wind', 'wind turbine', 'aerogeneratore'),
         'hydro': ('idroelettrico', 'idroelettrica', 'idrico', 'hydro', 'water', 'hydroelectric', 'mini idro'),
         'biomass': ('biomassa', 'biomasse', 'biogas', 'bioliquidi', 'biomass', 'biofuel', 'gas di discarica',
                     'biometano'),
         'geothermal': ('geotermico', 'geotermica', 'geothermal'),
         'waste': ('termovalorizzatore', 'rifiuti', 'waste', 'inceneritore', 'cdr', 'css'),
         'storage': ('accumulo', 'batterie', 'battery', 'storage', 'pompaggio'),
         'nuclear': ('nucleare', 'nuclear'),
         'fossil': ('termoelettrico', 'termoelettrica', 'gas', 'gas naturale', 'metano', 'carbone', 'coal',
                    'oil', 'petrolio', 'olio combustibile', 'diesel', 'gasolio', 'fossile', 'cogenerazione',
                    'turbogas', 'ciclo combinato'),
     }},
    {'id': 'power_lines', 'label': 'Linee elettriche', 'kind': 'ordinal',
     'fields': ('tensione', 'voltage', 'livello', 'classe', 'tipo', 'kv', 'tension'),
     'layers': ('elettr', 'power', 'linee', 'line', 'elettrodott', 'rete', 'terna', 'enel', 'grid'),
     'geometry': 'line',
     'classes': (
         ('ehv', 'Altissima tensione (≥ 220 kV)', (0.42, 0.13, 22), {'width': 1.05}),
         ('hv', 'Alta tensione (60–150 kV)', (0.58, 0.15, 42), {'width': 0.8}),
         ('mv', 'Media tensione', (0.74, 0.13, 75), {'width': 0.55}),
         ('lv', 'Bassa tensione', (0.70, 0.02, 80), {'width': 0.35}),
     ),
     'values': {
         'ehv': ('altissima tensione', 'aat', 'extra high voltage', 'ehv', '380 kv', '380kv', '380000', '220 kv',
                 '220kv', '220000', '400 kv', '400000'),
         'hv': ('alta tensione', 'at', 'high voltage', 'hv', '132 kv', '132kv', '132000', '150 kv', '150kv',
                '150000', '110000', '60000'),
         'mv': ('media tensione', 'mt', 'medium voltage', 'mv', '15 kv', '15000', '20 kv', '20000', '10000'),
         'lv': ('bassa tensione', 'bt', 'low voltage', 'lv', '400 v', '380 v', '230 v', '400', '230'),
     }},
    {'id': 'corine', 'label': 'Uso del suolo (CORINE)', 'kind': 'standard', 'codes': True,
     'fields': ('clc', 'code_18', 'code_12', 'code_06', 'code_00', 'corine', 'clc_code', 'uso_suolo', 'uds',
                'cod_uso', 'codice', 'livello_1', 'liv1'),
     'layers': ('corine', 'clc', 'uso', 'land', 'copertura', 'suolo'),
     'classes': (
         ('artificial', 'Superfici artificiali', (0.60, 0.16, 15), {}),
         ('agricultural', 'Superfici agricole', (0.90, 0.11, 98), {}),
         ('forest', 'Territori boscati e seminaturali', (0.62, 0.12, 140), {}),
         ('wetland', 'Zone umide', (0.74, 0.08, 285), {}),
         ('water', 'Corpi idrici', (0.68, 0.10, 232), {}),
     ),
     'values': {
         'artificial': ('superfici artificiali', 'artificial surfaces', 'urbanizzato', 'artificiale'),
         'agricultural': ('superfici agricole', 'superfici agricole utilizzate', 'agricultural areas', 'agricolo'),
         'forest': ('territori boscati e ambienti semi-naturali', 'territori boscati', 'forest and semi natural areas',
                    'bosco', 'boschi', 'forest'),
         'wetland': ('zone umide', 'wetlands', 'zona umida'),
         'water': ('corpi idrici', 'water bodies', 'acque'),
     }},
    {'id': 'noise_zoning', 'label': 'Classificazione acustica', 'kind': 'standard', 'needs_hint': True,
     # colours of the UNI 9884 convention; some regional guidelines use another set
     'fields': ('classe', 'classe_ac', 'classe_acustica', 'cl_acust', 'zona', 'noise_class', 'class'),
     'layers': ('acustic', 'rumore', 'noise', 'zonizz', 'pca', 'pcca'),
     'pattern': r'^(?:classe\s*)?(vi|iv|v|i{1,3}|[1-6])$',
     'pattern_map': {'i': 'c1', '1': 'c1', 'ii': 'c2', '2': 'c2', 'iii': 'c3', '3': 'c3', 'iv': 'c4', '4': 'c4',
                     'v': 'c5', '5': 'c5', 'vi': 'c6', '6': 'c6'},
     'classes': (
         ('c1', 'Classe I · aree protette', (0.86, 0.10, 140), {}),
         ('c2', 'Classe II · prevalentemente residenziali', (0.66, 0.13, 145), {}),
         ('c3', 'Classe III · di tipo misto', (0.88, 0.14, 98), {}),
         ('c4', 'Classe IV · intensa attività umana', (0.74, 0.15, 58), {}),
         ('c5', 'Classe V · prevalentemente industriali', (0.58, 0.18, 27), {}),
         ('c6', 'Classe VI · esclusivamente industriali', (0.52, 0.13, 255), {}),
     ),
     'values': {'c1': ('aree particolarmente protette',), 'c2': ('aree prevalentemente residenziali',),
                'c3': ('aree di tipo misto',), 'c4': ('aree di intensa attivita umana',),
                'c5': ('aree prevalentemente industriali',), 'c6': ('aree esclusivamente industriali',)}},
    {'id': 'zoning', 'label': 'Zone omogenee del piano', 'kind': 'nominal', 'needs_hint': True,
     'fields': ('zona', 'zto', 'zona_omog', 'zona_prg', 'zone', 'zoning', 'destinazione', 'dest_uso', 'sigla'),
     'layers': ('prg', 'pgt', 'puc', 'pug', 'piano', 'zoniz', 'zoning', 'urbanist', 'azzonament'),
     'pattern': r'^(?:zona\s*|zto\s*)?([a-f])(?:\s?\d{0,2}[a-z]?)(?:\s.*)?$',
     'pattern_map': {'a': 'a', 'b': 'b', 'c': 'c', 'd': 'd', 'e': 'e', 'f': 'f'},
     'classes': (
         ('a', 'Zona A · centro storico', (0.52, 0.10, 35), {}),
         ('b', 'Zona B · completamento', (0.74, 0.12, 50), {}),
         ('c', 'Zona C · espansione', (0.86, 0.12, 85), {}),
         ('d', 'Zona D · produttiva', (0.62, 0.11, 305), {}),
         ('e', 'Zona E · agricola', (0.84, 0.09, 130), {}),
         ('f', 'Zona F · servizi e attrezzature', (0.70, 0.09, 235), {}),
     ),
     'values': {'a': ('centro storico', 'nucleo storico'), 'b': ('completamento', 'residenziale di completamento'),
                'c': ('espansione', 'residenziale di espansione'), 'd': ('produttiva', 'industriale', 'artigianale'),
                'e': ('agricola', 'zona agricola'), 'f': ('servizi', 'attrezzature', 'servizi pubblici')}},
    {'id': 'land_take', 'label': 'Consumo di suolo', 'kind': 'nominal',
     'fields': ('classe', 'consumo', 'stato', 'tipo', 'land_take'),
     'layers': ('consumo', 'ispra', 'impermeab', 'land take', 'sealing'),
     'classes': (
         ('permanent', 'Consumo permanente', (0.48, 0.09, 25), {}),
         ('reversible', 'Consumo reversibile', (0.74, 0.12, 60), {}),
         ('free', 'Suolo non consumato', (0.90, 0.06, 128), {}),
     ),
     'values': {'permanent': ('consumo permanente', 'consumato permanente', 'permanente', 'impermeabilizzato',
                              'suolo consumato permanente'),
                'reversible': ('consumo reversibile', 'consumato reversibile', 'reversibile'),
                'free': ('non consumato', 'suolo non consumato', 'libero')}},
    {'id': 'protected', 'label': 'Aree protette e Natura 2000', 'kind': 'nominal', 'needs_hint': True,
     # Natura 2000 site types: A = ZPS, B = ZSC/SIC, C = both
     'pattern': r'^([abc])$', 'pattern_map': {'a': 'spa', 'b': 'sac', 'c': 'both'},
     'fields': ('tipo', 'tipologia', 'tipo_sito', 'sitetype', 'site_type', 'categoria', 'tipo_area', 'designazione',
                'classe'),
     'layers': ('natura', 'n2000', 'sic', 'zps', 'zsc', 'protett', 'parch', 'parco', 'riserv', 'euap',
                'protected', 'wdpa'),
     'classes': (
         ('sac', 'ZSC / SIC (Direttiva Habitat)', (0.66, 0.12, 145), {}),
         ('spa', 'ZPS (Direttiva Uccelli)', (0.64, 0.09, 220), {'dash': True}),
         ('both', 'ZSC / ZPS coincidenti', (0.62, 0.10, 180), {}),
         ('national_park', 'Parco nazionale', (0.50, 0.11, 150), {}),
         ('regional_park', 'Parco regionale', (0.62, 0.11, 132), {}),
         ('reserve', 'Riserva naturale', (0.58, 0.10, 115), {}),
         ('marine', 'Area marina protetta', (0.58, 0.10, 240), {}),
         ('other_protected', 'Altra area protetta', (0.76, 0.07, 140), {}),
     ),
     'values': {'sac': ('zsc', 'sic', 'psic', 'site of community importance', 'special area of conservation',
                        'sito di importanza comunitaria', 'zona speciale di conservazione'),
                'spa': ('zps', 'special protection area', 'zona di protezione speciale'),
                'both': ('sic zps', 'zsc zps', 'sic/zps', 'zsc/zps', 'zsc-zps', 'sic-zps'),
                'national_park': ('parco nazionale', 'pnz', 'national park'),
                'regional_park': ('parco regionale', 'parco naturale regionale', 'pnr', 'regional park',
                                  'parco interregionale'),
                'reserve': ('riserva naturale', 'riserva naturale statale', 'riserva naturale regionale', 'rns',
                            'rnr', 'nature reserve', 'riserva'),
                'marine': ('area marina protetta', 'amp', 'marine protected area', 'parco sommerso'),
                'other_protected': ('altra area protetta', 'oasi', 'monumento naturale', 'zona umida ramsar',
                                    'ramsar', 'plis', 'parco locale')}},
    {'id': 'air_quality', 'label': 'Qualità dell’aria', 'kind': 'standard',
     # European Air Quality Index levels (EEA), colours softened
     'fields': ('indice', 'iqa', 'aqi', 'eaqi', 'qualita', 'livello', 'classe', 'giudizio', 'level', 'index'),
     'layers': ('aria', 'air', 'aqi', 'iqa', 'pm10', 'pm2', 'no2', 'ozono', 'ozone'),
     'classes': (
         ('good', 'Buona', (0.86, 0.10, 190), {}),
         ('fair', 'Discreta', (0.76, 0.10, 165), {}),
         ('moderate', 'Moderata', (0.88, 0.14, 100), {}),
         ('poor', 'Scadente', (0.64, 0.17, 25), {}),
         ('very_poor', 'Molto scadente', (0.42, 0.14, 10), {}),
         ('extreme', 'Estremamente scadente', (0.38, 0.12, 320), {}),
     ),
     'values': {'good': ('buona', 'ottima', 'good'), 'fair': ('discreta', 'accettabile', 'fair'),
                'moderate': ('moderata', 'mediocre', 'moderate'), 'poor': ('scadente', 'poor', 'cattiva'),
                'very_poor': ('molto scadente', 'very poor', 'pessima'),
                'extreme': ('estremamente scadente', 'extremely poor')}},
    {'id': 'seismic', 'label': 'Zone sismiche', 'kind': 'standard', 'needs_hint': True,
     'fields': ('zona', 'zona_sism', 'zs', 'classe', 'zona_sismica', 'seismic_zone', 'zone'),
     'layers': ('sism', 'seism', 'terremot', 'earthquake', 'opcm'),
     'pattern': r'^(?:zona\s*)?([1-4])\s*[abs]?$',
     'pattern_map': {'4': 'z4', '3': 'z3', '2': 'z2', '1': 'z1'},
     'classes': (
         ('z4', 'Zona 4 · sismicità molto bassa', (0.94, 0.06, 95), {}),
         ('z3', 'Zona 3 · sismicità bassa', (0.85, 0.12, 80), {}),
         ('z2', 'Zona 2 · sismicità media', (0.68, 0.15, 48), {}),
         ('z1', 'Zona 1 · sismicità alta', (0.48, 0.16, 22), {}),
     ),
     'values': {}},
    {'id': 'landslide', 'label': 'Tipologie di frana (IFFI)', 'kind': 'nominal',
     'fields': ('tipo', 'tipologia', 'tipo_movim', 'movimento', 'tipo_frana', 'type', 'landslide_type'),
     'layers': ('fran', 'iffi', 'dissest', 'landslide'),
     'classes': (
         ('fall', 'Crollo / ribaltamento', (0.50, 0.14, 28), {}),
         ('slide', 'Scivolamento rotazionale / traslativo', (0.66, 0.12, 55), {}),
         ('spread', 'Espansione', (0.76, 0.10, 85), {}),
         ('slow_flow', 'Colamento lento', (0.66, 0.08, 120), {}),
         ('fast_flow', 'Colamento rapido', (0.58, 0.12, 330), {}),
         ('sinkhole', 'Sprofondamento', (0.46, 0.06, 280), {}),
         ('complex', 'Complesso', (0.60, 0.07, 15), {}),
         ('dgpv', 'Deformazione gravitativa profonda', (0.68, 0.05, 250), {'dash': True}),
         ('diffuse', 'Aree con frane diffuse', (0.82, 0.05, 60), {'dash': True}),
     ),
     'values': {'fall': ('crollo', 'ribaltamento', 'crollo ribaltamento', 'crollo/ribaltamento', 'fall', 'topple',
                         'rockfall'),
                'slide': ('scivolamento', 'scivolamento rotazionale', 'scivolamento traslativo',
                          'scivolamento rotazionale/traslativo', 'slide'),
                'spread': ('espansione', 'spread'), 'slow_flow': ('colamento lento', 'slow flow'),
                'fast_flow': ('colamento rapido', 'debris flow', 'colata detritica', 'fast flow'),
                'sinkhole': ('sprofondamento', 'sinkhole'), 'complex': ('complesso', 'complex'),
                'dgpv': ('dgpv', 'deformazione gravitativa profonda di versante'),
                'diffuse': ('aree con crolli diffusi', 'aree con frane superficiali diffuse',
                            'aree soggette a crolli/ribaltamenti diffusi', 'aree soggette a frane superficiali diffuse',
                            'aree soggette a sprofondamenti diffusi')}},
    {'id': 'lithology', 'label': 'Litologia', 'kind': 'nominal',
     'fields': ('litologia', 'lito', 'litotipo', 'lithology', 'rock_type', 'formazione', 'descr', 'descrizione', 'tipo'),
     'layers': ('geolog', 'litolog', 'lithol', 'carg', 'geology'),
     'classes': (
         ('alluvial', 'Depositi alluvionali e quaternari', (0.93, 0.07, 95), {}),
         ('clay', 'Argille e marne', (0.80, 0.05, 110), {}),
         ('sandstone', 'Arenarie e conglomerati', (0.82, 0.09, 70), {}),
         ('limestone', 'Calcari e dolomie', (0.76, 0.08, 235), {}),
         ('evaporite', 'Gessi ed evaporiti', (0.84, 0.06, 300), {}),
         ('volcanic', 'Rocce vulcaniche', (0.62, 0.14, 25), {}),
         ('intrusive', 'Rocce intrusive', (0.78, 0.09, 355), {}),
         ('metamorphic', 'Rocce metamorfiche', (0.66, 0.09, 315), {}),
     ),
     'values': {'alluvial': ('depositi alluvionali', 'alluvioni', 'alluvionale', 'depositi quaternari', 'ghiaie',
                             'sabbie', 'depositi', 'detrito', 'depositi glaciali', 'morene', 'alluvium',
                             'quaternary deposits'),
                'clay': ('argille', 'argilla', 'marne', 'marna', 'argilliti', 'clay', 'marl', 'flysch'),
                'sandstone': ('arenarie', 'arenaria', 'conglomerati', 'conglomerato', 'sandstone', 'conglomerate'),
                'limestone': ('calcari', 'calcare', 'dolomie', 'dolomia', 'calcareniti', 'limestone', 'dolomite'),
                'evaporite': ('gessi', 'gesso', 'evaporiti', 'anidriti', 'gypsum', 'evaporite'),
                'volcanic': ('vulcaniti', 'rocce vulcaniche', 'basalti', 'basalto', 'tufi', 'tufo', 'lave', 'lava',
                             'ignimbriti', 'piroclastiti', 'volcanic', 'basalt', 'tuff'),
                'intrusive': ('graniti', 'granito', 'rocce intrusive', 'plutoniti', 'granodioriti', 'dioriti',
                              'granite', 'intrusive'),
                'metamorphic': ('scisti', 'gneiss', 'filladi', 'micascisti', 'marmi', 'marmo', 'quarziti',
                                'rocce metamorfiche', 'metamorphic', 'schist', 'marble')}},
    {'id': 'utility_networks', 'label': 'Reti dei sottoservizi', 'kind': 'standard',
     # the usual marker colours of underground networks
     'fields': ('tipo', 'rete', 'tipo_rete', 'servizio', 'network', 'utility', 'type', 'categoria', 'uso'),
     'layers': ('rete', 'reti', 'sottoserv', 'condott', 'tubaz', 'utility', 'network', 'fogn', 'acquedott', 'gas'),
     'geometry': 'line',
     'classes': (
         ('water', 'Acquedotto', (0.56, 0.13, 250), {'width': 0.7}),
         ('foul', 'Fognatura nera', (0.46, 0.08, 50), {'width': 0.7}),
         ('storm', 'Fognatura bianca / meteorica', (0.72, 0.09, 225), {'width': 0.6}),
         ('combined', 'Fognatura mista', (0.50, 0.08, 330), {'width': 0.7}),
         ('gas', 'Gas', (0.84, 0.15, 92), {'width': 0.6}),
         ('heating', 'Teleriscaldamento', (0.66, 0.15, 45), {'width': 0.6}),
         ('electric', 'Elettricità', (0.52, 0.17, 20), {'width': 0.5}),
         ('telecom', 'Telecomunicazioni / fibra', (0.62, 0.13, 150), {'width': 0.45}),
         ('lighting', 'Illuminazione pubblica', (0.82, 0.10, 75), {'width': 0.4}),
     ),
     'values': {'water': ('acquedotto', 'acqua potabile', 'idrica', 'rete idrica', 'water supply',
                          'adduzione', 'distribuzione idrica'),
                'foul': ('fognatura nera', 'acque nere', 'nera', 'reflue', 'foul', 'sewer', 'sanitary'),
                'storm': ('fognatura bianca', 'acque bianche', 'bianca', 'meteoriche', 'acque meteoriche',
                          'storm', 'stormwater'),
                'combined': ('fognatura mista', 'mista', 'acque miste', 'combined'),
                'gas': ('gas', 'gasdotto', 'metanodotto', 'rete gas', 'gas naturale', 'metano'),
                'heating': ('teleriscaldamento', 'district heating'),
                'electric': ('elettrica', 'elettricita', 'energia elettrica', 'electric', 'electricity'),
                'telecom': ('telecomunicazioni', 'fibra', 'fibra ottica', 'tlc', 'telefonia', 'telecom', 'fiber'),
                'lighting': ('illuminazione', 'illuminazione pubblica', 'street lighting', 'lighting')}},
    {'id': 'waste', 'label': 'Impianti di gestione rifiuti', 'kind': 'nominal',
     'fields': ('tipo', 'tipologia', 'tipo_impianto', 'attivita', 'operazione', 'categoria', 'type'),
     'layers': ('rifiut', 'waste', 'discaric', 'ecocentr', 'raccolta'),
     'classes': (
         ('landfill', 'Discarica', (0.50, 0.08, 55), {}),
         ('incinerator', 'Termovalorizzatore / inceneritore', (0.46, 0.12, 25), {}),
         ('mbt', 'Trattamento meccanico-biologico', (0.70, 0.11, 80), {}),
         ('compost', 'Compostaggio / digestione anaerobica', (0.62, 0.12, 135), {}),
         ('recovery', 'Recupero e riciclo', (0.62, 0.10, 190), {}),
         ('collection', 'Centro di raccolta / isola ecologica', (0.70, 0.10, 165), {}),
         ('storage', 'Stoccaggio / trasferenza', (0.66, 0.02, 250), {}),
     ),
     'values': {'landfill': ('discarica', 'discariche', 'landfill'),
                'incinerator': ('termovalorizzatore', 'inceneritore', 'incenerimento', 'incinerator'),
                'mbt': ('tmb', 'trattamento meccanico biologico', 'selezione', 'mbt'),
                'compost': ('compostaggio', 'digestione anaerobica', 'compost', 'composting'),
                'recovery': ('recupero', 'riciclo', 'recupero materia', 'recycling'),
                'collection': ('centro di raccolta', 'isola ecologica', 'ecocentro', 'piattaforma ecologica',
                               'collection'),
                'storage': ('stoccaggio', 'trasferenza', 'messa in riserva', 'deposito preliminare',
                            'storage', 'transfer')}},
    {'id': 'monitoring', 'label': 'Stazioni di monitoraggio', 'kind': 'nominal',
     'fields': ('rete', 'tipo', 'tipologia', 'matrice', 'tipo_stazione', 'network', 'type', 'categoria'),
     'layers': ('stazion', 'monitor', 'centralin', 'punti', 'sensor', 'station', 'arpa'),
     'geometry': 'point',
     'classes': (
         ('air', 'Qualità dell’aria', (0.68, 0.10, 285), {}),
         ('surface_water', 'Acque superficiali', (0.60, 0.12, 240), {}),
         ('groundwater', 'Acque sotterranee', (0.52, 0.09, 270), {}),
         ('weather', 'Meteo / idrometria', (0.66, 0.09, 200), {}),
         ('noise', 'Rumore', (0.70, 0.14, 55), {}),
         ('soil', 'Suolo', (0.56, 0.08, 60), {}),
         ('radiation', 'Radioattività / campi elettromagnetici', (0.60, 0.14, 340), {}),
         ('pollen', 'Pollini', (0.80, 0.12, 110), {}),
     ),
     'values': {'air': ('aria', 'qualita dell aria', 'air', 'air quality', 'atmosfera'),
                'surface_water': ('acque superficiali', 'fiumi', 'laghi', 'corsi d acqua', 'surface water', 'fiume'),
                'groundwater': ('acque sotterranee', 'falda', 'pozzi', 'piezometri', 'groundwater', 'sotterranee'),
                'weather': ('meteo', 'idrometrica', 'idrometro', 'pluviometro', 'pluviometrica', 'meteorologica',
                            'weather', 'idrometeo'),
                'noise': ('rumore', 'acustica', 'fonometro', 'noise'),
                'soil': ('suolo', 'suoli', 'soil'),
                'radiation': ('radioattivita', 'radiazioni', 'campi elettromagnetici', 'cem', 'radon', 'emf',
                              'radiation'),
                'pollen': ('pollini', 'aerobiologia', 'pollen')}},
    {'id': 'seveso', 'label': 'Stabilimenti a rischio di incidente rilevante', 'kind': 'ordinal',
     'fields': ('soglia', 'classe', 'tipo', 'categoria', 'stato', 'threshold', 'tier'),
     'layers': ('seveso', 'rir', 'incidente rilevante', 'stabiliment'),
     'classes': (
         ('lower', 'Soglia inferiore', (0.76, 0.14, 62), {}),
         ('upper', 'Soglia superiore', (0.52, 0.17, 25), {}),
     ),
     'values': {'lower': ('soglia inferiore', 'inferiore', 'lower tier', 'lower', 'art 13', 'art. 13'),
                'upper': ('soglia superiore', 'superiore', 'upper tier', 'upper', 'art 15', 'art. 15')}},
    {'id': 'wells', 'label': 'Pozzi e sorgenti', 'kind': 'nominal',
     'fields': ('tipo', 'tipologia', 'uso', 'type', 'categoria', 'natura', 'stato'),
     'layers': ('pozz', 'sorgent', 'captaz', 'well', 'spring', 'piezometr', 'derivaz'),
     'geometry': 'point',
     'classes': (
         ('drinking', 'Pozzo idropotabile', (0.56, 0.13, 250), {}),
         ('well', 'Pozzo', (0.66, 0.10, 230), {}),
         ('spring', 'Sorgente', (0.74, 0.10, 200), {}),
         ('piezometer', 'Piezometro', (0.60, 0.10, 290), {}),
         ('disused', 'Pozzo dismesso / chiuso', (0.74, 0.01, 250), {'dash': True}),
     ),
     'values': {'drinking': ('pozzo idropotabile', 'idropotabile', 'potabile', 'uso potabile', 'drinking water'),
                'well': ('pozzo', 'pozzi', 'well', 'irriguo', 'domestico'),
                'spring': ('sorgente', 'sorgenti', 'spring', 'fontanile'),
                'piezometer': ('piezometro', 'piezometri', 'piezometer'),
                'disused': ('dismesso', 'chiuso', 'pozzo dismesso', 'abbandonato', 'disused', 'cementato')}},
    {'id': 'energy_label', 'label': 'Classe energetica degli edifici', 'kind': 'standard', 'needs_hint': True,
     # the colours of the European energy label
     'fields': ('classe', 'classe_en', 'classe_energ', 'classe_energetica', 'ape', 'energy_class', 'epc', 'cl_ape'),
     'layers': ('ape', 'energ', 'edific', 'epc', 'certific', 'building'),
     'pattern': r'^(?:classe\s*)?(a[1-4]|a\+{0,3}|[b-g])$',
     'pattern_map': {'a4': 'a4', 'a3': 'a3', 'a2': 'a2', 'a1': 'a1', 'a': 'a1', 'a+': 'a2', 'a++': 'a3',
                     'a+++': 'a4', 'b': 'b', 'c': 'c', 'd': 'd', 'e': 'e', 'f': 'f', 'g': 'g'},
     'classes': (
         ('a4', 'A4', (0.48, 0.13, 150), {}),
         ('a3', 'A3', (0.54, 0.14, 148), {}),
         ('a2', 'A2', (0.60, 0.15, 145), {}),
         ('a1', 'A1', (0.66, 0.16, 140), {}),
         ('b', 'B', (0.74, 0.17, 130), {}),
         ('c', 'C', (0.84, 0.17, 115), {}),
         ('d', 'D', (0.90, 0.16, 100), {}),
         ('e', 'E', (0.82, 0.15, 75), {}),
         ('f', 'F', (0.70, 0.17, 50), {}),
         ('g', 'G', (0.56, 0.19, 27), {}),
     ),
     'values': {}},
    {'id': 'geologic_age', 'label': 'Età geologica', 'kind': 'standard', 'needs_hint': True, 'exact': True, 'stems': True,
     # the colours of the International Chronostratigraphic Chart (Commission for the Geological Map of the World);
     # names only: a bare T is Triassic for some maps and Tertiary for others
     'fields': ('eta', 'age', 'periodo', 'period', 'sistema', 'system', 'era', 'cronostrat', 'chronostrat', 'epoca', 'epoch', 'alter', 'edad',
                'idade', 'zeitalter', 'stratigraf'),
     'layers': ('geolog', 'strat', 'carg', 'litolog', 'lithol', 'tetton', 'tecton'),
     'classes': (
         ('quaternary', 'Quaternario', to_oklch('#F9F97F'), {}),
         ('neogene', 'Neogene', to_oklch('#FFE619'), {}),
         ('paleogene', 'Paleogene', to_oklch('#FD9A52'), {}),
         ('cretaceous', 'Cretaceo', to_oklch('#7FC64E'), {}),
         ('jurassic', 'Giurassico', to_oklch('#34B2C9'), {}),
         ('triassic', 'Triassico', to_oklch('#812B92'), {}),
         ('permian', 'Permiano', to_oklch('#F04028'), {}),
         ('carboniferous', 'Carbonifero', to_oklch('#67A599'), {}),
         ('devonian', 'Devoniano', to_oklch('#CB8C37'), {}),
         ('silurian', 'Siluriano', to_oklch('#B3E1B6'), {}),
         ('ordovician', 'Ordoviciano', to_oklch('#009270'), {}),
         ('cambrian', 'Cambriano', to_oklch('#7FA056'), {}),
         ('precambrian', 'Precambriano', to_oklch('#F74370'), {}),
         ('cenozoic', 'Cenozoico', to_oklch('#F2F91D'), {}),
         ('mesozoic', 'Mesozoico', to_oklch('#67C5CA'), {}),
         ('paleozoic', 'Paleozoico', to_oklch('#99C08D'), {}),
     ),
     'values': {
         'quaternary': ('quaternari', 'quaternary', 'quartar', 'quaternaire', 'cuaternari', 'pleistocen', 'holocen', 'olocen'),
         'neogene': ('neogen', 'miocen', 'pliocen'),
         'paleogene': ('paleogen', 'paleocen', 'eocen', 'oligocen'),
         'cretaceous': ('cretace', 'cretaci', 'cretacic', 'kreide', 'oberkreide', 'unterkreide'),
         'jurassic': ('giurassic', 'jurassi', 'jurasic', 'jura', 'oberjura', 'mitteljura', 'unterjura', 'lias', 'dogger', 'malm'),
         'triassic': ('triassi', 'triasic', 'trias', 'obertrias', 'untertrias'),
         'permian': ('permian', 'permien', 'permic', 'perm'),
         'carboniferous': ('carbonifer', 'karbon', 'carbonifere'),
         'devonian': ('devonian', 'devonien', 'devonic', 'devon'),
         'silurian': ('silurian', 'silurien', 'siluric', 'silur'),
         'ordovician': ('ordovician', 'ordovicien', 'ordovicic', 'ordoviz'),
         'cambrian': ('cambrian', 'cambrien', 'cambric', 'kambrium'),
         'precambrian': ('precambrian', 'precambrien', 'precambric', 'prakambrium', 'proterozo', 'arche', 'archa', 'arcaic', 'arqueano'),
         'cenozoic': ('cenozoi', 'kanozoi', 'terziari', 'tertiar', 'tertiaire', 'terciari'),
         'mesozoic': ('mesozoi',),
         'paleozoic': ('paleozoi', 'palaozoi', 'palaeozoi'),
     }},
    {'id': 'fault_type', 'label': 'Tipo di faglia', 'kind': 'nominal', 'needs_layer': True, 'geometry': 'line',
     'fields': ('tipo', 'type', 'cinematica', 'kinematic', 'movimento', 'slip', 'sense', 'typ', 'descr'),
     'layers': ('fagl', 'fault', 'tetton', 'tecton', 'tekton', 'faille', 'falla', 'falha', 'verwerfung', 'struttural', 'structur', 'struktur'),
     'classes': (
         ('normal', 'Faglia diretta', (0.44, 0.10, 255), {'symbol': 'normal_fault'}),
         ('thrust', 'Faglia inversa o sovrascorrimento', (0.50, 0.17, 27), {'symbol': 'thrust'}),
         ('dextral', 'Faglia trascorrente destra', (0.50, 0.10, 150), {'symbol': 'dextral_fault'}),
         ('sinistral', 'Faglia trascorrente sinistra', (0.50, 0.13, 320), {'symbol': 'sinistral_fault'}),
         ('strike_slip', 'Faglia trascorrente', (0.52, 0.09, 80), {'symbol': 'fault'}),
         ('inferred', 'Faglia incerta o presunta', (0.55, 0.02, 60), {'symbol': 'inferred_fault'}),
     ),
     'values': {
         'normal': ('diretta', 'normale', 'normal', 'faglia diretta', 'faglia normale', 'normal fault', 'faille normale', 'falla normal',
                    'falha normal', 'estensionale', 'extensional', 'abschiebung'),
         'thrust': ('inversa', 'faglia inversa', 'sovrascorrimento', 'thrust', 'reverse', 'reverse fault', 'thrust fault', 'faille inverse',
                    'inverse', 'falla inversa', 'falha inversa', 'chevauchement', 'cabalgamiento', 'cavalgamento', 'uberschiebung', 'aufschiebung',
                    'compressiva'),
         'dextral': ('trascorrente destra', 'faglia trascorrente destra', 'destra', 'destrale', 'dextral', 'right lateral', 'right-lateral',
                     'dextre', 'dextral strike slip', 'dextral strike-slip'),
         'sinistral': ('trascorrente sinistra', 'faglia trascorrente sinistra', 'sinistra', 'sinistrale', 'sinistral', 'left lateral',
                       'left-lateral', 'senestre', 'sinistral strike slip', 'sinistral strike-slip'),
         'strike_slip': ('trascorrente', 'faglia trascorrente', 'strike slip', 'strike-slip', 'decrochement', 'desgarre', 'transcorrente',
                         'blattverschiebung', 'seitenverschiebung'),
         'inferred': ('incerta', 'presunta', 'faglia incerta', 'faglia presunta', 'probabile', 'inferred', 'uncertain', 'concealed', 'sepolta',
                      'ignota', 'unknown', 'indeterminata', 'non determinata')}},
    {'id': 'emergency_areas', 'label': 'Aree di emergenza', 'kind': 'standard', 'needs_layer': True,
     # green, yellow, red: Allegato B (2024) of the Italian civil protection; the letters of the types vary, the words do not
     'fields': ('tipo', 'tipologia', 'funzione', 'type', 'area', 'uso', 'categoria', 'classe', 'descr'),
     'layers': ('emergenz', 'emergency', 'protezione civile', 'protezione_civile', 'civil protection', 'protciv', 'aree attesa', 'cle'),
     'classes': (
         ('assembly', 'Area di attesa', to_oklch('#3FA687'), {'symbol': {'point': 'assembly_point', 'polygon': 'assembly_zone'}}),
         ('staging', 'Area di ammassamento soccorsi', to_oklch('#E3B92F'), {'symbol': {'point': 'staging_point', 'polygon': 'staging_zone'}}),
         ('camp', 'Area di assistenza (tendopoli)', to_oklch('#E0705F'), {'symbol': {'point': 'camp', 'polygon': 'camp_zone'}}),
     ),
     'values': {
         'assembly': ('attesa', 'area di attesa', 'aree di attesa', 'assembly', 'assembly point', 'meeting point', 'sammelplatz'),
         'staging': ('ammassamento', 'area di ammassamento', 'aree di ammassamento', 'staging', 'staging area', 'bereitstellungsraum'),
         'camp': ('assistenza', 'accoglienza', 'ricovero', 'area di assistenza', 'area di accoglienza', 'area di ricovero', 'aree di accoglienza',
                  'aree di ricovero', 'tendopoli', 'shelter', 'camp')}},
    {'id': 'flood_hazard', 'label': 'Pericolosità idraulica', 'kind': 'standard', 'needs_layer': True, 'share': 1,
     # pale blue to dark blue, as in Allegato B (2024): only the three classes of the flood plans, P1 the rarest;
     # with a P4 the scale is another one and the usual ramp of the hazard takes it
     'fields': ('pericolosita', 'peric', 'hazard', 'classe', 'class', 'livello', 'level', 'scenario', 'per'),
     'layers': ('idraulic', 'alluvion', 'flood', 'pgra', 'esond', 'inond', 'allagab', 'uberschwemm', 'inundac', 'inundab'),
     'pattern': r'^(?:classe\s*)?(p[1-3]|lph|mph|hph)$',
     'pattern_map': {'p1': 'p1', 'p2': 'p2', 'p3': 'p3', 'lph': 'p1', 'mph': 'p2', 'hph': 'p3'},
     'classes': (
         ('p1', 'P1 · alluvioni rare', to_oklch('#BDE8FF'), {}),
         ('p2', 'P2 · alluvioni poco frequenti', to_oklch('#046DFD'), {}),
         ('p3', 'P3 · alluvioni frequenti', to_oklch('#024DA4'), {}),
     ),
     'values': {}},
    {'id': 'crops', 'label': 'Colture agricole', 'kind': 'standard', 'share': 0.8,
     # the hues of the agricultural classes of CORINE Land Cover, calmer; the crop sign tells the yellows apart
     'fields': ('coltura', 'colture', 'crop', 'uso', 'classe', 'tipo', 'descr', 'kultur', 'culture', 'cultivo', 'qualita', 'land_use'),
     'layers': ('agric', 'coltur', 'coltiv', 'crop', 'farm', 'vignet', 'campi', 'kultur', 'cultiv'),
     'classes': (
         ('arable', 'Seminativo', _calm('#FFFFA8'), {'symbol': {'polygon': 'arable'}}),
         ('irrigated', 'Seminativo irriguo', _calm('#FFFF00'), {'symbol': {'polygon': 'irrigated_area'}}),
         ('rice', 'Risaia', _calm('#E6E600'), {'symbol': {'polygon': 'rice_field'}}),
         ('vineyard', 'Vigneto', _calm('#E68000'), {'symbol': {'polygon': 'vineyard'}}),
         ('orchard', 'Frutteto', _calm('#F2A64D'), {'symbol': {'polygon': 'orchard'}}),
         ('olive', 'Oliveto', _calm('#E6A600'), {'symbol': {'polygon': 'olive_grove'}}),
         ('pasture', 'Prato o pascolo', _calm('#E6E64D'), {'symbol': {'polygon': 'pasture'}}),
         ('mixed', 'Sistemi colturali misti', _calm('#FFE64D'), {}),
         ('agroforestry', 'Colture agrarie con spazi naturali', _calm('#F2CCA6'), {}),
         ('greenhouse', 'Serra agricola', _calm('#A8C8C8'), {'symbol': {'polygon': 'greenhouse'}}),
     ),
     'values': {
         'arable': ('seminativo', 'farmland', 'seminativi', 'seminativo semplice', 'seminativo asciutto', 'cereali', 'grano', 'frumento', 'mais', 'orzo',
                    'ortive', 'orticole', 'arable', 'arable land', 'cropland', 'cereals', 'wheat', 'maize', 'barley', 'ackerland',
                    'terres arables', 'tierra arable', 'cultivos herbaceos', 'terra aravel', 'foraggere'),
         'irrigated': ('seminativo irriguo', 'seminativi irrigui', 'colture irrigue', 'irrigated', 'permanently irrigated land',
                       'irrigated arable', 'regadio'),
         'rice': ('risaia', 'risaie', 'riso', 'rice', 'rice fields', 'rice field', 'paddy', 'reis', 'reisfelder', 'riz', 'rizieres', 'arroz',
                  'arrozales', 'arrozais'),
         'vineyard': ('vigneto', 'vigneti', 'vite', 'vigna', 'uva da vino', 'vineyard', 'vineyards', 'grapes', 'vines', 'weinberg', 'rebflache',
                      'rebflachen', 'wein', 'vigne', 'vignes', 'vignoble', 'vignobles', 'vinedo', 'vinedos', 'vid', 'vinha', 'vinhas'),
         'orchard': ('frutteto', 'frutteti', 'frutteti e frutti minori', 'frutta', 'agrumeto', 'agrumeti', 'noccioleto', 'noccioleti',
                     'mandorleto', 'orchard', 'orchards', 'fruit trees', 'fruit trees and berry plantations', 'citrus', 'obst', 'obstbau',
                     'obstanlage', 'verger', 'vergers', 'frutales', 'pomar', 'pomares'),
         'olive': ('oliveto', 'oliveti', 'uliveto', 'uliveti', 'olivo', 'olive', 'olives', 'olive grove', 'olive groves', 'olivenhain',
                   'oliveraie', 'oliveraies', 'olivar', 'olivares', 'olival', 'olivais'),
         'pasture': ('prato', 'prati', 'prati stabili', 'prato stabile', 'pascolo', 'pascoli', 'prato pascolo', 'prati pascoli', 'pasture',
                     'pastures', 'meadow', 'meadows', 'grassland', 'grunland', 'wiese', 'weide', 'prairie', 'prairies', 'pasto', 'pastizal',
                     'prado', 'prados', 'pastagem', 'pastagens'),
         'mixed': ('sistemi colturali e particellari complessi', 'sistemi colturali complessi', 'colture miste',
                   'colture temporanee associate a colture permanenti', 'complex cultivation patterns', 'mixed crops', 'mixed farming'),
         'agroforestry': ('aree prevalentemente occupate da colture agrarie', 'colture agrarie con spazi naturali', 'aree agroforestali',
                          'agro-forestry areas', 'agroforestry', 'dehesa', 'montado', 'land principally occupied by agriculture'),
         'greenhouse': ('serra', 'serre', 'colture protette', 'greenhouse', 'greenhouses', 'gewachshaus', 'gewachshauser', 'serre agricole',
                        'serres', 'invernadero', 'invernaderos', 'estufa', 'estufas'),
     }},
    {'id': 'land_capability', 'label': 'Capacità d’uso dei suoli', 'kind': 'standard', 'needs_layer': True,
     # Land Capability Classification: the colours of the maps of the US soil service, in a calmer tone
     'fields': ('classe', 'class', 'lcc', 'capacita', 'cap_uso', 'capability'),
     'layers': ('capacita d uso', 'capacita uso', 'capacita di uso', 'land capab', 'capability', 'lcc'),
     'pattern': r'^(?:classe\s*|class\s*)?(viii|vii|vi|iv|v|iii|ii|i|[1-8])(?:\s?[swec]{1,3}\d?)?$',
     'pattern_map': {'1': 'i', '2': 'ii', '3': 'iii', '4': 'iv', '5': 'v', '6': 'vi', '7': 'vii', '8': 'viii', 'i': 'i', 'ii': 'ii',
                     'iii': 'iii', 'iv': 'iv', 'v': 'v', 'vi': 'vi', 'vii': 'vii', 'viii': 'viii'},
     'classes': (
         ('i', 'Classe I · quasi nessuna limitazione', to_oklch('#8CCB7A'), {}),
         ('ii', 'Classe II · limitazioni moderate', to_oklch('#FBF08A'), {}),
         ('iii', 'Classe III · limitazioni severe', to_oklch('#E8705F'), {}),
         ('iv', 'Classe IV · limitazioni molto severe', to_oklch('#6FA8D8'), {}),
         ('v', 'Classe V · non arabile, poca erosione', to_oklch('#3F7D4F'), {}),
         ('vi', 'Classe VI · pascolo e bosco', to_oklch('#F2A54A'), {}),
         ('vii', 'Classe VII · pascolo e bosco con cautela', to_oklch('#A5754A'), {}),
         ('viii', 'Classe VIII · solo natura e paesaggio', to_oklch('#A783B8'), {}),
     ),
     'values': {}},
    {'id': 'arch_period', 'label': 'Periodo archeologico', 'kind': 'nominal', 'needs_hint': True, 'stems': True,
     # the periods of the Italian National Geoportal for Archaeology (GNA), from the darkest earth to the present
     'fields': ('dtr', 'periodo', 'period', 'cronolog', 'chronolog', 'epoca', 'eta', 'datazione', 'fase', 'dating', 'datierung', 'epoche', 'zeit'),
     'layers': ('archeo', 'archaeo', 'archao', 'arqueo', 'mosi'),
     'classes': (
         ('paleolithic', 'Paleolitico', (0.36, 0.05, 55), {}),
         ('mesolithic', 'Mesolitico', (0.45, 0.06, 60), {}),
         ('neolithic', 'Neolitico', (0.54, 0.08, 65), {}),
         ('copper', 'Età del rame', (0.62, 0.11, 55), {}),
         ('bronze', 'Età del bronzo', (0.7, 0.12, 75), {}),
         ('iron', 'Età del ferro', (0.5, 0.08, 250), {}),
         ('archaic', 'Età arcaica', (0.62, 0.09, 230), {}),
         ('classical', 'Età classica ed ellenistica', (0.72, 0.08, 210), {}),
         ('republican', 'Età romana repubblicana', (0.72, 0.12, 35), {}),
         ('roman', 'Età romana', (0.56, 0.17, 28), {}),
         ('late_antique', 'Età tardoantica', (0.48, 0.13, 350), {}),
         ('early_medieval', 'Età altomedievale', (0.5, 0.12, 310), {}),
         ('medieval', 'Età medievale', (0.64, 0.11, 300), {}),
         ('modern', 'Età moderna', (0.74, 0.08, 150), {}),
         ('contemporary', 'Età contemporanea', (0.84, 0.03, 150), {}),
     ),
     'values': {
         'paleolithic': ('paleolit', 'palaeolit', 'palaolith', 'altsteinzeit'),
         'mesolithic': ('mesolit', 'mittelsteinzeit'),
         'neolithic': ('neolit', 'jungsteinzeit'),
         'copper': ('rame', 'eneolit', 'calcolit', 'chalcolit', 'chalkolit', 'copper', 'kupferzeit', 'cobre', 'metalli'),
         'bronze': ('bronzo', 'bronze', 'bronce'),
         'iron': ('ferro', 'iron', 'eisenzeit', 'hallstatt', 'la tene', 'hierro', 'du fer', 'villanovian'),
         'archaic': ('arcaic', 'archaic', 'archaisch', 'etrusc', 'orientalizzant'),
         'classical': ('classic', 'clasic', 'klassisch', 'ellenistic', 'hellenistic', 'hellenistisch', 'greca', 'greek'),
         'republican': ('romano repubblican', 'romana repubblican', 'repubblican', 'roman republican', 'republican', 'republikanisch'),
         'roman': ('roman', 'romisch', 'romain', 'gallo-romain', 'gallo romain', 'imperial', 'kaiserzeit'),
         'late_antique': ('tardoantic', 'tardo antic', 'tardoroman', 'tardo roman', 'late antique', 'late roman', 'spatantik',
                          'antiquite tardive', 'tardoantigu', 'bajo imperi'),
         'early_medieval': ('altomedieval', 'alto medioev', 'alto medieval', 'early medieval', 'fruhmittelalter', 'haut moyen age',
                            'alta edad media', 'longobard', 'bizantin', 'byzantin'),
         'medieval': ('medieval', 'medioev', 'bassomedieval', 'basso medioev', 'pienomedieval', 'tardomedieval', 'late medieval', 'mittelalter',
                      'moyen age', 'edad media', 'idade media'),
         'modern': ('modern', 'prima eta modern', 'post medieval', 'postmedieval', 'post-medieval', 'neuzeit', 'rinasciment'),
         'contemporary': ('contempor', 'zeitgenoss', 'xix', 'xx sec', 'novecent', 'ottocent'),
     }},
    {'id': 'arch_potential', 'label': 'Potenziale e rischio archeologico', 'kind': 'standard', 'needs_layer': True,
     # the legend of the archaeological risk map in the GNA template
     'fields': ('vrps', 'vrds', 'potenziale', 'rischio', 'grado', 'livello', 'classe', 'potential', 'risk', 'sintesi'),
     'layers': ('archeo', 'archaeo', 'archao', 'arqueo', 'vrp', 'vrd', 'viarch'),
     'classes': (
         ('high', 'Alto', to_oklch('#D7191C'), {}),
         ('medium', 'Medio', to_oklch('#FDAE61'), {}),
         ('low', 'Basso', to_oklch('#FFFFC0'), {}),
         ('none', 'Nullo', to_oklch('#F4F1EC'), {}),
         ('unknown', 'Non valutabile', (0.80, 0.0, 0), {'dash': True}),
     ),
     'values': {
         'high': ('alto', 'potenziale alto', 'rischio alto', 'alta', 'high', 'elevato'),
         'medium': ('medio', 'potenziale medio', 'rischio medio', 'media', 'medium', 'moderate'),
         'low': ('basso', 'potenziale basso', 'rischio basso', 'bassa', 'low'),
         'none': ('nullo', 'potenziale nullo', 'rischio nullo', 'none'),
         'unknown': ('non valutabile', 'potenziale non valutabile', 'rischio non valutabile', 'non determinabile', 'not assessable')}},
    {'id': 'arch_site', 'label': 'Tipo di sito archeologico', 'kind': 'nominal', 'needs_layer': True,
     'fields': ('ogd', 'ogt', 'tipo', 'tipologia', 'definizione', 'categoria', 'type', 'funzione', 'classe', 'typ'),
     'layers': ('archeo', 'archaeo', 'archao', 'arqueo', 'mosi'),
     'classes': (
         ('burial', 'Area funeraria', (0.45, 0.06, 330), {'symbol': {'point': 'burial', 'polygon': 'burial_area'}}),
         ('settlement', 'Insediamento o abitazione', (0.6, 0.11, 60), {'symbol': {'point': 'ancient_settlement'}}),
         ('fort', 'Fortificazione', (0.45, 0.1, 30), {'symbol': {'point': 'ancient_fort'}}),
         ('cult', 'Luogo di culto', (0.52, 0.12, 300), {'symbol': {'point': 'monument'}}),
         ('road', 'Infrastruttura viaria', (0.62, 0.1, 85), {}),
         ('water', 'Infrastruttura idrica', (0.58, 0.1, 235), {'symbol': {'point': 'spring_well'}}),
         ('production', 'Luogo di attività produttiva', (0.68, 0.14, 45), {'symbol': {'point': 'infrastructure'}}),
         ('finds', 'Reperti o frammenti', (0.62, 0.12, 25), {'symbol': {'point': 'arch_find', 'polygon': 'sherd_area'}}),
         ('megalith', 'Struttura megalitica', (0.55, 0.02, 80), {'symbol': {'point': 'megalith'}}),
         ('unknown', 'Sito non identificato', (0.56, 0.03, 70), {'symbol': {'point': 'arch_site'}}),
         ('none', 'Nessuna traccia', (0.9, 0.01, 90), {}),
     ),
     'values': {
         'burial': ('area a destinazione funeraria', 'area ad uso funerario', 'area funeraria', 'necropoli', 'tomba', 'tombe', 'sepoltura',
                    'sepolture', 'sepolcreto', 'mausoleo', 'burial', 'cemetery', 'necropolis', 'tomb', 'grave', 'graves', 'grab', 'graberfeld',
                    'necropole'),
         'settlement': ('insediamento', 'struttura abitativa', 'abitato', 'abitazione', 'villaggio', 'villa', 'domus', 'centro urbano',
                        'settlement', 'village', 'dwelling', 'siedlung', 'habitat', 'asentamiento', 'povoado'),
         'fort': ('struttura di fortificazione', 'fortificazione', 'castelliere', 'castello', 'cinta fortificativa', 'torre', 'fortification',
                  'hillfort', 'fort', 'befestigung', 'fortificacion', 'oppidum'),
         'cult': ('struttura per il culto', 'luogo di culto', 'santuario', 'tempio', 'chiesa', 'deposito votivo', 'sanctuary', 'temple',
                  'sanctuaire', 'heiligtum'),
         'road': ('infrastruttura viaria', 'strada', 'ponte', 'viabilita', 'road', 'bridge', 'voie', 'strasse'),
         'water': ('infrastruttura idrica', 'acquedotto', 'cisterna', 'pozzo', 'impianto termale', 'terme', 'aqueduct', 'cistern', 'baths', 'well'),
         'production': ('luogo di attivita produttiva', 'impianto produttivo', 'fornace', 'officina', 'cava', 'kiln', 'workshop',
                        'production site', 'quarry'),
         'finds': ('luogo con rinvenimento sporadico', 'luogo con ritrovamento sporadico', 'rinvenimento sporadico', 'area di materiale mobile',
                   'area di frammenti fittili', 'frammenti fittili', 'materiale sporadico', 'stray find', 'finds', 'sherd scatter',
                   'pottery scatter', 'fund', 'einzelfund'),
         'megalith': ('dolmen', 'menhir', 'megalite', 'struttura megalitica', 'megalith', 'tumulo', 'tumulus'),
         'unknown': ('sito non identificato', 'sito pluristratificato', 'unidentified', 'unknown'),
         'none': ('area priva di tracce archeologiche', 'priva di tracce', 'esito negativo', 'no evidence'),
     }},
    {'id': 'habitats', 'label': 'Habitat naturali', 'kind': 'nominal', 'needs_layer': True, 'share': 0.8,
     # the nine groups of Annex I of the Habitats Directive (6210*, 91E0) and the letters of EUNIS (G1.6, T17); no colours are fixed for them
     'fields': ('habitat', 'cod', 'eunis', 'annex', 'allegato', 'tipo', 'type', 'classe', 'descr', 'natura'),
     'layers': ('habitat', 'eunis', 'biotop', 'carta della natura', 'lebensraum'),
     'pattern': r'^(?!10|20|30|50|60|70|80)([1-9](?=[0-6][0-9a-z]{2}\s?\*?(?!\w))|[a-jmnp-v](?=[a-z]?\d))',
     'pattern_map': {'1': 'coast', '2': 'dunes', '3': 'fresh', '4': 'heath', '5': 'scrub', '6': 'grass', '7': 'mire', '8': 'rock', '9': 'forest',
                     'a': 'coast', 'm': 'coast', 'b': 'dunes', 'n': 'dunes', 'c': 'fresh', 'p': 'fresh', 'd': 'mire', 'q': 'mire',
                     'e': 'grass', 'r': 'grass', 'f': 'heath', 's': 'heath', 'g': 'forest', 't': 'forest', 'h': 'rock', 'u': 'rock',
                     'i': 'tilled', 'v': 'tilled', 'j': 'built'},
     'classes': (
         ('coast', 'Mare e coste', (0.66, 0.09, 235), {}),
         ('dunes', 'Dune e litorali sabbiosi', (0.88, 0.09, 92), {}),
         ('fresh', 'Acque dolci', (0.76, 0.09, 215), {}),
         ('heath', 'Lande e brughiere', (0.62, 0.1, 335), {}),
         ('scrub', 'Macchia e matorral', (0.62, 0.09, 110), {}),
         ('grass', 'Praterie', (0.83, 0.11, 118), {}),
         ('mire', 'Torbiere e paludi', (0.58, 0.08, 190), {}),
         ('rock', 'Rocce, ghiaioni e grotte', (0.68, 0.03, 50), {}),
         ('forest', 'Foreste', (0.5, 0.1, 148), {}),
         ('tilled', 'Coltivi e vegetazione artificiale', (0.9, 0.05, 75), {}),
         ('built', 'Aree costruite', (0.74, 0.01, 60), {}),
     ),
     'values': {
         'coast': ('habitat costieri', 'habitat marini', 'habitat marino costieri', 'coastal habitats', 'marine habitats',
                   'coastal and halophytic habitats', 'kustenlebensraume', 'habitats cotiers', 'habitats costeros', 'habitats costeiros'),
         'dunes': ('dune', 'dune marittime', 'dune costiere', 'dunes', 'coastal sand dunes', 'dunen', 'dunas'),
         'fresh': ('acque dolci', 'habitat d acqua dolce', 'acque interne', 'acque correnti', 'acque stagnanti', 'freshwater',
                   'freshwater habitats', 'inland waters', 'susswasser', 'eaux douces', 'agua dulce', 'agua doce'),
         'heath': ('lande', 'brughiere', 'brughiera', 'lande e arbusteti temperati', 'heath', 'heathland', 'temperate heath and scrub', 'heiden',
                   'landes', 'brezales', 'charnecas'),
         'scrub': ('macchia', 'macchia mediterranea', 'matorral', 'garighe', 'gariga', 'arbusteti', 'sclerophyllous scrub', 'scrub',
                   'hartlaubgebusche', 'maquis', 'garrigue', 'matorrales', 'matos'),
         'grass': ('praterie', 'prateria', 'prati', 'praterie naturali e seminaturali', 'grassland', 'grasslands',
                   'natural and semi-natural grassland formations', 'grunland', 'prairies', 'pelouses', 'pastizales', 'pradarias'),
         'mire': ('torbiere', 'torbiera', 'paludi', 'torbiere e paludi', 'canneti', 'mires', 'raised bogs and mires and fens', 'bogs', 'fens',
                  'moore', 'tourbieres', 'turberas', 'turfeiras'),
         'rock': ('rocce', 'ghiaioni', 'grotte', 'habitat rocciosi', 'habitat rocciosi e grotte', 'rocky habitats', 'rocky habitats and caves',
                  'scree', 'felsen', 'habitats rocheux', 'habitats rocosos', 'habitats rochosos'),
         'forest': ('foreste', 'foresta', 'boschi', 'forest', 'forests', 'woodland', 'walder', 'wald', 'forets', 'bosques', 'florestas'),
         'tilled': ('coltivi', 'aree coltivate', 'arable land', 'cultivated habitats', 'regularly or recently cultivated habitats'),
         'built': ('aree costruite', 'urbano', 'constructed habitats', 'constructed industrial and other artificial habitats'),
     }},
    {'id': 'conservation_status', 'label': 'Stato di conservazione', 'kind': 'standard', 'needs_layer': True, 'share': 0.8,
     # Article 17 reports: green, amber, red, grey; a trend may follow the code (U1-, U2+)
     'fields': ('conserv', 'stato', 'status', 'cs', 'giudizio', 'valutazione', 'assessment', 'erhaltung', 'etat', 'estado'),
     'layers': ('conserva', 'habitat', 'specie', 'species', 'art17', 'art 17', 'articolo 17', 'article 17', 'biotop', 'lebensraum', 'erhaltungszust'),
     'pattern': r'^(fv|u1|u2|xx)(?:$|[^a-z0-9])', 'pattern_map': {'fv': 'fv', 'u1': 'u1', 'u2': 'u2', 'xx': 'xx'},
     'classes': (
         ('fv', 'Favorevole', (0.66, 0.13, 146), {}),
         ('u1', 'Sfavorevole, inadeguato', (0.8, 0.14, 78), {}),
         ('u2', 'Sfavorevole, cattivo', (0.56, 0.18, 27), {}),
         ('xx', 'Sconosciuto', (0.8, 0.0, 0), {'dash': True}),
     ),
     'values': {
         'fv': ('favorevole', 'favourable', 'favorable', 'gunstig', 'favoravel'),
         'u1': ('inadeguato', 'sfavorevole inadeguato', 'sfavorevole-inadeguato', 'unfavourable inadequate', 'unfavourable-inadequate',
                'inadequate', 'ungunstig unzureichend', 'ungunstig-unzureichend', 'defavorable inadequat', 'defavorable-inadequat',
                'desfavorable inadecuado', 'desfavorable-inadecuado', 'desfavoravel inadequado'),
         'u2': ('cattivo', 'sfavorevole cattivo', 'sfavorevole-cattivo', 'unfavourable bad', 'unfavourable-bad', 'ungunstig schlecht',
                'ungunstig-schlecht', 'defavorable mauvais', 'defavorable-mauvais', 'desfavorable malo', 'desfavorable-malo', 'desfavoravel mau'),
         'xx': ('sconosciuto', 'unknown', 'unbekannt', 'inconnu', 'desconocido', 'desconhecido'),
     }},
    {'id': 'red_list', 'label': 'Categorie della Lista Rossa', 'kind': 'standard', 'needs_hint': True, 'share': 0.9,
     # the codes are those of the IUCN; the shades are ours, from green to red as in its charts
     'fields': ('iucn', 'red_list', 'redlist', 'lista_rossa', 'lr_', 'cat_iucn', 'categoria_iucn', 'minaccia', 'threat', 'rote_liste', 'liste_rouge',
                'lista_roja', 'lista_vermelha'),
     'layers': ('specie', 'species', 'fauna', 'flora', 'iucn', 'lista rossa', 'red list', 'rote liste', 'liste rouge', 'lista roja'),
     'pattern': r'^(ex|ew|re|cr|en|vu|nt|lc|dd|ne|na)(?:$|\s?[(:-])',
     'pattern_map': {'ex': 'ex', 'ew': 'ew', 're': 'ew', 'cr': 'cr', 'en': 'en', 'vu': 'vu', 'nt': 'nt', 'lc': 'lc', 'dd': 'dd', 'ne': 'ne', 'na': 'ne'},
     'classes': (
         ('ex', 'Estinta', (0.22, 0.0, 0), {}),
         ('ew', 'Estinta in natura o nella regione', (0.38, 0.1, 320), {}),
         ('cr', 'In pericolo critico', (0.52, 0.19, 27), {}),
         ('en', 'In pericolo', (0.68, 0.16, 50), {}),
         ('vu', 'Vulnerabile', (0.88, 0.15, 98), {}),
         ('nt', 'Quasi minacciata', (0.84, 0.14, 122), {}),
         ('lc', 'Minor preoccupazione', (0.64, 0.13, 146), {}),
         ('dd', 'Dati insufficienti', (0.72, 0.0, 0), {}),
         ('ne', 'Non valutata', (0.92, 0.0, 0), {'dash': True}),
     ),
     'values': {
         'ex': ('estinta', 'extinct', 'ausgestorben', 'eteinte', 'extinta'),
         'ew': ('estinta in natura', 'estinta in ambiente selvatico', 'estinta nella regione', 'extinct in the wild', 'regionally extinct'),
         'cr': ('in pericolo critico', 'gravemente minacciata', 'critically endangered', 'vom aussterben bedroht', 'en danger critique',
                'en peligro critico', 'criticamente em perigo'),
         'en': ('in pericolo', 'minacciata', 'endangered', 'stark gefahrdet', 'en danger', 'en peligro', 'em perigo'),
         'vu': ('vulnerabile', 'vulnerable', 'gefahrdet', 'vulneravel'),
         'nt': ('quasi minacciata', 'near threatened', 'potenziell gefahrdet', 'vorwarnliste', 'quasi menacee', 'casi amenazada', 'quase ameacada'),
         'lc': ('minor preoccupazione', 'minima preoccupazione', 'least concern', 'ungefahrdet', 'nicht gefahrdet', 'preoccupation mineure',
                'preocupacion menor', 'pouco preocupante'),
         'dd': ('dati insufficienti', 'carente di dati', 'data deficient', 'daten unzureichend', 'donnees insuffisantes', 'datos insuficientes',
                'dados insuficientes'),
         'ne': ('non valutata', 'non applicabile', 'not evaluated', 'not applicable', 'nicht bewertet', 'non evaluee', 'no evaluada',
                'nao avaliada'),
     }},
    {'id': 'eco_network', 'label': 'Rete ecologica', 'kind': 'nominal', 'needs_layer': True,
     'fields': ('tipo', 'elemento', 'classe', 'categoria', 'funzione', 'type', 'element', 'typ', 'descr'),
     'layers': ('rete ecol', 'reti ecol', 'ecologic', 'connession', 'corridoi', 'biotopverbund', 'trame verte', 'tvb', 'red ecol', 'rede ecol',
                'green infrastr', 'infrastrutture verdi'),
     'classes': (
         ('core', 'Area nucleo', (0.5, 0.11, 148), {'symbol': {'polygon': 'core_area'}}),
         ('corridor', 'Corridoio ecologico', (0.68, 0.12, 130), {'symbol': {'line': 'eco_corridor'}}),
         ('stepping', 'Isola di passaggio', (0.78, 0.1, 112), {'symbol': {'polygon': 'stepping_stone'}}),
         ('buffer', 'Fascia tampone', (0.9, 0.05, 125), {'symbol': {'polygon': 'buffer_zone'}}),
         ('restore', 'Area da riqualificare', (0.8, 0.1, 75), {'dash': True}),
         ('gap', 'Varco o barriera', (0.6, 0.16, 35), {}),
     ),
     'values': {
         'core': ('area nucleo', 'aree nucleo', 'nodo', 'nodi', 'nodo ecologico', 'core area', 'core areas', 'core', 'area centrale',
                  'aree centrali', 'matrice naturale primaria', 'kernflache', 'kernflachen', 'reservoir de biodiversite',
                  'reservoirs de biodiversite', 'area nucleo primaria', 'gangli', 'ganglio'),
         'corridor': ('corridoio', 'corridoi', 'corridoio ecologico', 'corridoi ecologici', 'corridoio primario', 'corridoio secondario',
                      'corridor', 'ecological corridor', 'wildlife corridor', 'verbindungsflache', 'verbundachse', 'corridor ecologique',
                      'corredor', 'corredor ecologico'),
         'stepping': ('stepping stone', 'stepping stones', 'isola di passaggio', 'isola di biodiversita', 'isole di biodiversita', 'trittstein',
                      'trittsteine', 'en pas japonais'),
         'buffer': ('fascia tampone', 'fasce tampone', 'zona tampone', 'zone tampone', 'area tampone', 'aree tampone', 'zona cuscinetto',
                    'zone cuscinetto', 'buffer', 'buffer zone', 'buffer zones', 'pufferzone', 'zone tampon', 'zona de amortiguamiento',
                    'zona de amortecimento'),
         'restore': ('area di riqualificazione', 'aree di riqualificazione', 'area di restauro', 'area di ripristino', 'aree di ripristino',
                     'area da riqualificare', 'restoration area', 'nature restoration', 'entwicklungsflache', 'zone a restaurer',
                     'zona de restauracion'),
         'gap': ('varco', 'varchi', 'varco da mantenere', 'varco da deframmentare', 'barriera', 'punto critico', 'barrier', 'pinch point',
                 'barriere', 'obstacle', 'barrera', 'barreira'),
     }},
    {'id': 'seabed', 'label': 'Substrato del fondale', 'kind': 'standard', 'needs_layer': True, 'stems': True, 'geometry': 'polygon',
     # the Folk classes with the hues of the EMODnet Geology seabed substrate map, calmer; seagrass and coral are ours
     'fields': ('folk', 'substrat', 'sediment', 'tipo', 'type', 'classe', 'litolog', 'biocenosi', 'fondale', 'descr', 'habitat'),
     'layers': ('fondal', 'fondi marin', 'seabed', 'sea bed', 'seafloor', 'substrat', 'sedimenti marin', 'marine sediment', 'emodnet', 'biocenos',
                'meeresboden', 'fonds marins', 'fondo marin', 'fundo marin', 'benthic', 'bentonic'),
     'classes': (
         ('mud', 'Fango', _calm('#6677CD'), {'symbol': {'polygon': 'mud_bottom'}}),
         ('sandy_mud', 'Fango sabbioso', _calm('#66CDAB'), {'symbol': {'polygon': 'mud_bottom'}}),
         ('mud_mix', 'Da fango a sabbia fangosa', _calm('#92DDFA'), {'symbol': {'polygon': 'mud_bottom'}}),
         ('muddy_sand', 'Sabbia fangosa', _calm('#CDF57A'), {'symbol': {'polygon': 'sand_bottom'}}),
         ('sand', 'Sabbia', _calm('#F7F27C'), {'symbol': {'polygon': 'sand_bottom'}}),
         ('coarse', 'Sedimento grossolano', _calm('#CFCB67'), {'symbol': {'polygon': 'gravel_bottom'}}),
         ('mixed', 'Sedimento misto', _calm('#DBB09F'), {}),
         ('rock', 'Roccia e massi', _calm('#7E0004'), {'symbol': {'polygon': 'rock_bottom'}}),
         ('seagrass', 'Prateria di Posidonia', (0.62, 0.11, 155), {'symbol': {'polygon': 'seagrass'}}),
         ('coral', 'Coralligeno o barriera corallina', (0.68, 0.13, 25), {'symbol': {'polygon': 'coral'}}),
         ('no_data', 'Nessun dato', _calm('#D4CAE1'), {'dash': True}),
     ),
     'values': {
         'mud': ('fango', 'fanghi', 'fangos', 'mud', 'argill', 'limo', 'pelit', 'schlick', 'schlamm', 'vase', 'vases', 'fango marin', 'lama',
                 'lodo'),
         'sandy_mud': ('fango sabbios', 'fanghi sabbios', 'sandy mud', 'sandiger schlick', 'vase sableuse', 'vases sableuses', 'fango arenos',
                       'lodo arenos'),
         'mud_mix': ('mud to muddy sand', 'da fango a sabbia fangosa'),
         'muddy_sand': ('sabbia fangos', 'sabbie fangos', 'muddy sand', 'schlickiger sand', 'sable vaseux', 'sables vaseux', 'arena fangos',
                        'areia lodos'),
         'sand': ('sabbia', 'sabbie', 'sabbios', 'sand', 'sable', 'sables', 'arena', 'arenas', 'areia'),
         'coarse': ('grossolan', 'sedimento grossolano', 'ghiaia', 'ghiaie', 'ghiaios', 'ciottol', 'coarse', 'gravel', 'kies', 'grobsediment',
                    'gravier', 'graviers', 'sediment grossier', 'sediments grossiers', 'grava', 'cascalho', 'sedimento grueso'),
         'mixed': ('sedimento misto', 'sedimenti misti', 'misto', 'mixed sediment', 'mixed', 'mischsediment', 'sediments mixtes',
                   'sedimento mixto'),
         'rock': ('roccia', 'rocce', 'roccios', 'massi', 'rock', 'boulder', 'fels', 'roche', 'roches', 'roca', 'rocha'),
         'seagrass': ('posidonia', 'prateria', 'praterie', 'cymodocea', 'zostera', 'fanerogam', 'seagrass', 'seegras', 'herbier', 'pradera',
                      'pradaria'),
         'coral': ('corallig', 'corall', 'coral', 'korall', 'corail'),
         'no_data': ('nessun dato', 'no data', 'dato assente', 'keine daten', 'pas de donnees', 'sin datos'),
     }},
    {'id': 'buoys', 'label': 'Segnalamento marittimo', 'kind': 'standard', 'needs_layer': True, 'geometry': 'point',
     # IALA buoyage system, region A (Europe, Africa, most of Asia); in region B red and green change side
     'fields': ('tipo', 'type', 'categoria', 'category', 'seamark', 'segnal', 'boa', 'classe', 'typ', 'descr', 'mark'),
     'layers': ('boe', 'boa', 'buoy', 'segnalament', 'seamark', 'iala', 'bojen', 'tonnen', 'seezeichen', 'balis', 'boya', 'boia', 'navigation mark',
                'aids to navigation', 'aton'),
     'classes': (
         ('port', 'Laterale, lato sinistro', to_oklch('#D8232A'), {'symbol': {'point': 'buoy_port'}}),
         ('starboard', 'Laterale, lato dritto', to_oklch('#1E9E4A'), {'symbol': {'point': 'buoy_starboard'}}),
         ('north', 'Cardinale nord', (0.88, 0.17, 95), {'symbol': {'point': 'buoy_north'}}),
         ('east', 'Cardinale est', (0.8, 0.15, 85), {'symbol': {'point': 'buoy_east'}}),
         ('south', 'Cardinale sud', (0.72, 0.14, 80), {'symbol': {'point': 'buoy_south'}}),
         ('west', 'Cardinale ovest', (0.64, 0.12, 75), {'symbol': {'point': 'buoy_west'}}),
         ('danger', 'Pericolo isolato', (0.36, 0.1, 25), {'symbol': {'point': 'buoy_danger'}}),
         ('safe', 'Acque sicure', (0.72, 0.13, 20), {'symbol': {'point': 'buoy_safe'}}),
         ('special', 'Segnale speciale', (0.9, 0.16, 102), {'symbol': {'point': 'buoy_special'}}),
         ('mooring', 'Ormeggio', (0.5, 0.1, 240), {'symbol': {'point': 'mooring'}}),
     ),
     'values': {
         'port': ('port', 'port hand', 'port side', 'lateral port', 'laterale sinistra', 'laterale sinistro', 'laterale rossa',
                  'boa laterale sinistra', 'sinistra', 'sinistro', 'backbord', 'babord', 'laterale babord', 'babor', 'bombordo'),
         'starboard': ('starboard', 'starboard hand', 'starboard side', 'lateral starboard', 'laterale dritta', 'laterale destra',
                       'laterale verde', 'boa laterale dritta', 'boa laterale destra', 'dritta', 'destra', 'steuerbord', 'tribord',
                       'laterale tribord', 'estribor', 'estibordo', 'boreste'),
         'north': ('cardinale nord', 'boa cardinale nord', 'nord', 'north', 'north cardinal', 'cardinal north', 'n', 'kardinal nord', 'norte',
                   'cardinal norte'),
         'east': ('cardinale est', 'boa cardinale est', 'est', 'east', 'east cardinal', 'cardinal east', 'e', 'kardinal ost', 'ost', 'este',
                  'cardinal este', 'cardinal est'),
         'south': ('cardinale sud', 'boa cardinale sud', 'sud', 'south', 'south cardinal', 'cardinal south', 's', 'kardinal sud', 'cardinal sud',
                   'sur', 'cardinal sur', 'sul', 'cardinal sul'),
         'west': ('cardinale ovest', 'boa cardinale ovest', 'ovest', 'west', 'west cardinal', 'cardinal west', 'w', 'kardinal west', 'ouest',
                  'cardinal ouest', 'oeste', 'cardinal oeste'),
         'danger': ('pericolo isolato', 'boa di pericolo isolato', 'isolated danger', 'buoy isolated danger', 'beacon isolated danger',
                    'einzelgefahr', 'danger isole', 'peligro aislado', 'perigo isolado'),
         'safe': ('acque sicure', 'acqua sicura', 'boa di acque sicure', 'safe water', 'buoy safe water', 'mitte schifffahrtsweg', 'eaux saines',
                  'aguas navegables', 'aguas seguras'),
         'special': ('speciale', 'segnale speciale', 'boa speciale', 'special', 'special mark', 'special purpose', 'buoy special purpose',
                     'sonderzeichen', 'marque speciale', 'marca especial', 'especial'),
         'mooring': ('ormeggio', 'gavitello', 'gavitello di ormeggio', 'boa di ormeggio', 'mooring', 'mooring buoy', 'ankerboje', 'corps-mort',
                     'corps mort', 'fondeo', 'amarre', 'amarracao'),
     }},
    {'id': 'bathing_water', 'label': 'Qualità delle acque di balneazione', 'kind': 'standard', 'needs_layer': True, 'share': 0.8,
     # the blues, red and grey of the European Environment Agency maps
     'fields': ('qualita', 'quality', 'classe', 'class', 'giudizio', 'stato', 'status', 'qualitat', 'qualite', 'calidad', 'qualidade'),
     'layers': ('balnea', 'bathing', 'badegew', 'badestell', 'baignade', 'acque di bagno', 'aguas de bano', 'spiagge', 'beach'),
     'classes': (
         ('excellent', 'Qualità eccellente', (0.4, 0.12, 262), {}),
         ('good', 'Qualità buona', (0.62, 0.13, 250), {}),
         ('sufficient', 'Qualità sufficiente', (0.82, 0.07, 232), {}),
         ('poor', 'Qualità scarsa', (0.57, 0.19, 27), {}),
         ('unknown', 'Non classificato', (0.76, 0.0, 0), {'dash': True}),
     ),
     'values': {
         'excellent': ('eccellente', 'excellent', 'ausgezeichnet', 'excellente', 'excelente', '1'),
         'good': ('buona', 'buono', 'good', 'gut', 'bonne', 'buena', 'boa', '2'),
         'sufficient': ('sufficiente', 'sufficient', 'ausreichend', 'suffisante', 'suficiente', 'aceitavel', '3'),
         'poor': ('scarsa', 'scarso', 'poor', 'mangelhaft', 'insuffisante', 'insuficiente', 'ma', '4'),
         'unknown': ('non classificata', 'non classificato', 'not classified', 'nicht eingestuft', 'non classee', 'sin calificar',
                     'nao classificada', '0'),
     }},
    {'id': 'shoreline', 'label': 'Tendenza della linea di costa', 'kind': 'standard', 'needs_layer': True, 'geometry': 'line',
     # no arrows here: their side depends on how the line was drawn, and a wrong arrow is worse than none
     'fields': ('tendenza', 'evoluzione', 'trend', 'stato', 'dinamica', 'tipo', 'classe', 'change', 'variazione', 'evolution'),
     'layers': ('costa', 'coste', 'costier', 'spiagg', 'litoral', 'shore', 'coast', 'kuste', 'trait de cote', 'battigia'),
     'classes': (
         ('retreat', 'Tratto in arretramento', (0.56, 0.17, 30), {'width': 1.0}),
         ('stable', 'Tratto stabile', (0.7, 0.02, 80), {'width': 0.8}),
         ('advance', 'Tratto in avanzamento', (0.58, 0.11, 185), {'width': 1.0}),
         ('artificial', 'Tratto artificiale o protetto', (0.42, 0.03, 280), {'width': 0.8}),
     ),
     'values': {
         'retreat': ('arretramento', 'in arretramento', 'erosione', 'in erosione', 'erosion', 'eroding', 'retreat', 'ruckgang', 'recul',
                     'en recul', 'erosion costera', 'retroceso', 'em erosao', 'erosao', 'recuo'),
         'stable': ('stabile', 'stabili', 'in equilibrio', 'stable', 'stabil', 'estable', 'estavel'),
         'advance': ('avanzamento', 'in avanzamento', 'in accrescimento', 'accrescimento', 'ripascimento', 'accretion', 'accreting', 'advance',
                     'zuwachs', 'avancee', 'en avancee', 'acrecion', 'avance', 'acrecao', 'avanco'),
         'artificial': ('artificiale', 'protetta', 'protetto', 'opere di difesa', 'artificial', 'protected', 'armoured', 'kunstlich',
                        'artificialise', 'artificiel'),
     }},
    {'id': 'marine_zones', 'label': 'Zone delle aree marine protette', 'kind': 'nominal', 'needs_layer': True, 'share': 0.9,
     # zone A, B, C, D of the Italian marine reserves; each decree draws its own map and no colour is common to all
     'fields': ('zona', 'zone', 'zonazione', 'zoning', 'tutela', 'livello', 'classe', 'tipo', 'nome'),
     'layers': ('area marina', 'aree marine', 'riserva marina', 'riserve marine', 'parco marin', 'zonazione marin', 'zonazione mare', 'marine protected',
                'marine reserve', 'marine park'),
     'pattern': r'^(?:zona\s|zone\s)?m?([abcd])s?(?![a-z0-9])', 'pattern_map': {'a': 'a', 'b': 'b', 'c': 'c', 'd': 'd'},
     'classes': (
         ('a', 'Zona A · riserva integrale', (0.42, 0.13, 262), {}),
         ('b', 'Zona B · riserva generale', (0.6, 0.12, 240), {}),
         ('c', 'Zona C · riserva parziale', (0.76, 0.09, 220), {}),
         ('d', 'Zona D · protezione', (0.89, 0.05, 205), {}),
     ),
     'values': {
         'a': ('riserva integrale', 'no take', 'no-take zone', 'integral reserve'),
         'b': ('riserva generale', 'general reserve'),
         'c': ('riserva parziale', 'partial reserve'),
         'd': ('zona di protezione', 'protezione', 'protection zone'),
     }},
    {'id': 'plan_zones_fr', 'label': 'Zone del PLU francese', 'kind': 'standard', 'needs_layer': True, 'share': 0.95,
     # the hues of the QGIS styles published by the CNIG for the French plans, calmer
     'fields': ('typezone', 'type_zone', 'zone', 'zonage', 'libelle', 'libelong', 'destdomi'),
     'layers': ('plu', 'zonage', 'zone urba', 'zones urba', 'document d urbanisme', 'gpu'),
     'pattern': r'^(1auc?|auc|aus|2au|au|u|a|n)(?=[a-z0-9 ]{0,6}$)',
     'pattern_map': {'u': 'u', 'au': 'auc', '1au': 'auc', '1auc': 'auc', 'auc': 'auc', '2au': 'aus', 'aus': 'aus', 'a': 'a', 'n': 'n'},
     'classes': (
         ('u', 'Zona U · urbana', _calm('#B00006'), {}),
         ('auc', 'Zona AUc · da urbanizzare, aperta', _calm('#D40006'), {'dash': True}),
         ('aus', 'Zona AUs · da urbanizzare, riserva', _calm('#E88766'), {'dash': True}),
         ('a', 'Zona A · agricola', _calm('#FFF000'), {}),
         ('n', 'Zona N · naturale e forestale', _calm('#23A600'), {}),
     ),
     'values': {
         'u': ('zone urbaine', 'zones urbaines'),
         'auc': ('zone a urbaniser', 'zones a urbaniser'),
         'aus': ('zone a urbaniser stricte', 'zone a urbaniser fermee'),
         'a': ('zone agricole', 'zones agricoles'),
         'n': ('zone naturelle', 'zones naturelles', 'zone naturelle et forestiere'),
     }},
    {'id': 'plan_zones_de', 'label': 'Superfici dei piani tedeschi', 'kind': 'standard', 'needs_layer': True, 'share': 0.8,
     # Planzeichenverordnung: the colours the German law names for each kind of area, as calm grounds
     'fields': ('art', 'nutzung', 'gebiet', 'baugebiet', 'besondereart', 'allgart', 'zweck', 'typ', 'type', 'bezeichnung', 'kuerzel'),
     'layers': ('bebauungsplan', 'bebauungsplane', 'bplan', 'b plan', 'baugebiet', 'bauflach', 'flachennutzung', 'fnp', 'bauleitplan', 'xplan'),
     'classes': (
         ('housing', 'Abitazioni (rosso)', (0.76, 0.12, 25), {}),
         ('mixed', 'Uso misto (marrone)', (0.68, 0.08, 58), {}),
         ('business', 'Produttivo (grigio)', (0.74, 0.01, 280), {}),
         ('special', 'Speciale (arancio)', (0.78, 0.14, 62), {}),
         ('public', 'Uso pubblico (carminio)', (0.7, 0.12, 2), {}),
         ('traffic', 'Traffico (ocra dorata)', (0.85, 0.12, 88), {}),
         ('rail', 'Ferrovia (viola)', (0.68, 0.1, 310), {}),
         ('supply', 'Reti e rifiuti (giallo chiaro)', (0.95, 0.09, 105), {}),
         ('green', 'Verde (verde)', (0.74, 0.12, 140), {}),
         ('water', 'Acqua (blu)', (0.76, 0.09, 235), {}),
         ('farm', 'Agricoltura (giallo verde)', (0.91, 0.1, 118), {}),
         ('forest', 'Bosco (verde azzurro)', (0.66, 0.08, 172), {}),
     ),
     'values': {
         'housing': ('w', 'ws', 'wr', 'wa', 'wb', 'wohnbauflache', 'wohnbauflachen', 'wohngebiet', 'reines wohngebiet', 'allgemeines wohngebiet',
                     'besonderes wohngebiet', 'kleinsiedlungsgebiet'),
         'mixed': ('m', 'md', 'mdw', 'mi', 'mu', 'mk', 'gemischte bauflache', 'gemischte bauflachen', 'mischgebiet', 'dorfgebiet', 'kerngebiet',
                   'urbanes gebiet', 'dorfliches wohngebiet'),
         'business': ('g', 'ge', 'gi', 'gewerbliche bauflache', 'gewerbliche bauflachen', 'gewerbegebiet', 'industriegebiet'),
         'special': ('s', 'so', 'soe', 'sonderbauflache', 'sonderbauflachen', 'sondergebiet', 'sonstiges sondergebiet', 'sondergebiet erholung'),
         'public': ('gemeinbedarf', 'gemeinbedarfsflache', 'flache fur den gemeinbedarf', 'flachen fur den gemeinbedarf'),
         'traffic': ('verkehrsflache', 'verkehrsflachen', 'strassenverkehrsflache', 'verkehr', 'verkehrsflache besonderer zweckbestimmung'),
         'rail': ('bahnanlage', 'bahnanlagen', 'bahnflache'),
         'supply': ('versorgungsflache', 'versorgungsanlagen', 'flachen fur versorgungsanlagen', 'abwasser', 'abfall'),
         'green': ('grunflache', 'grunflachen', 'offentliche grunflache', 'private grunflache', 'parkanlage'),
         'water': ('wasserflache', 'wasserflachen', 'wasser'),
         'farm': ('landwirtschaft', 'flache fur die landwirtschaft', 'flachen fur die landwirtschaft', 'landwirtschaftliche flache'),
         'forest': ('wald', 'flache fur wald', 'flachen fur wald', 'waldflache'),
     }},
    {'id': 'constraints', 'label': 'Vincoli e fasce di rispetto', 'kind': 'nominal', 'needs_layer': True, 'stems': True,
     'fields': ('tipo', 'vincolo', 'categoria', 'descr', 'norma', 'type', 'constraint', 'classe', 'oggetto', 'categorie', 'servitude'),
     'layers': ('vincol', 'constraint', 'servitu', 'rispetto', 'restriction', 'tutele', 'servidumbre', 'afecciones'),
     'classes': (
         ('landscape', 'Paesaggistico', (0.68, 0.11, 145), {'symbol': {'polygon': 'landscape_constraint'}}),
         ('heritage', 'Beni culturali', (0.62, 0.12, 40), {}),
         ('arch', 'Archeologico', (0.7, 0.1, 70), {'symbol': {'polygon': 'arch_area'}}),
         ('hydrogeology', 'Idrogeologico', (0.62, 0.07, 75), {}),
         ('water', 'Fiumi, coste e pozzi', (0.68, 0.09, 235), {}),
         ('cemetery', 'Cimiteriale', (0.6, 0.05, 330), {}),
         ('transport', 'Strade e ferrovie', (0.72, 0.09, 25), {}),
         ('networks', 'Elettrodotti e condotte', (0.78, 0.12, 95), {}),
         ('airport', 'Aeroportuale', (0.7, 0.08, 280), {}),
         ('military', 'Militare', (0.5, 0.06, 125), {}),
     ),
     'values': {
         'landscape': ('paesagg', 'paesist', 'landscape', 'paysag', 'paisaj', 'paisag', '42 2004 art 136', 'art 142'),
         'heritage': ('monumental', 'architettonic', 'beni cultural', 'storico artist', 'heritage', 'listed', 'monument', 'patrimonio cultural'),
         'arch': ('archeolog', 'archaeolog', 'arqueolog'),
         'hydrogeology': ('idrogeolog', 'hydrogeolog', 'hidrogeolog', 'r d 3267', 'forestal'),
         'water': ('fluvial', 'idraulic', 'fiumi', 'corsi d acqua', 'costier', 'pozzi', 'captazion', 'wells', 'river', 'hydraul', 'fluviale',
                   'coste', 'laghi', 'cours d eau', 'cauce'),
         'cemetery': ('cimiter', 'cemeter', 'cimetiere', 'cementerio', 'cemiterio'),
         'transport': ('strad', 'ferrov', 'autostrad', 'road', 'rail', 'routier', 'route', 'ferroviaire', 'carretera', 'ferrocarril'),
         'networks': ('elettrodott', 'metanodott', 'gasdott', 'oleodott', 'acquedott', 'power line', 'pipeline', 'electric', 'gazoduc',
                      'gasoduct', 'canalisation'),
         'airport': ('aeroport', 'airport', 'aeronaut', 'aeropuert'),
         'military': ('militar', 'demanio milit', 'military'),
     }},
    {'id': 'plan_state', 'label': 'Stato di attuazione', 'kind': 'nominal', 'needs_layer': True, 'share': 0.8,
     'fields': ('stato', 'attuazione', 'fase', 'status', 'state', 'stand', 'etat', 'avancement', 'estado', 'progress'),
     'layers': ('attuativ', 'attuaz', 'lottizz', 'trasformaz', 'comparti', 'piani', 'piano', 'cantier', 'development', 'planning', 'opere pubbl', 'lavori',
                'progett', 'bebauungs', 'project', 'projet', 'proyect', 'projeto'),
     'classes': (
         ('done', 'Attuato', (0.6, 0.1, 150), {}),
         ('running', 'In corso', (0.76, 0.14, 70), {}),
         ('approved', 'Approvato, da attuare', (0.7, 0.1, 235), {}),
         ('planned', 'In progetto', (0.86, 0.06, 235), {'dash': True}),
         ('dropped', 'Decaduto o annullato', (0.74, 0.0, 0), {'dash': True}),
     ),
     'values': {
         'done': ('attuato', 'attuata', 'realizzato', 'realizzata', 'completato', 'completata', 'concluso', 'ultimato',
                  'convenzionato e attuato', 'completed', 'built', 'implemented', 'abgeschlossen', 'realise', 'termine', 'ejecutado',
                  'terminado', 'concluido', 'executado'),
         'running': ('in corso', 'in attuazione', 'parzialmente attuato', 'in costruzione', 'in esecuzione', 'in progress', 'under construction',
                     'ongoing', 'partially built', 'im bau', 'en cours', 'en construction', 'en ejecucion', 'en curso', 'em curso', 'em execucao'),
         'approved': ('approvato', 'adottato', 'autorizzato', 'non attuato', 'da attuare', 'approved', 'permitted', 'adopted', 'genehmigt',
                      'rechtskraftig', 'approuve', 'autorise', 'aprobado', 'aprovado'),
         'planned': ('previsto', 'in progetto', 'programmato', 'proposto', 'planned', 'proposed', 'pending', 'geplant', 'in aufstellung',
                     'prevu', 'projete', 'en projet', 'previsto en proyecto', 'planificado', 'em projeto', 'planeado'),
         'dropped': ('decaduto', 'annullato', 'revocato', 'sospeso', 'scaduto', 'cancelled', 'withdrawn', 'expired', 'refused', 'rejected',
                     'aufgehoben', 'annule', 'abandonne', 'anulado', 'caducado', 'cancelado'),
     }},
    {'id': 'public_facilities', 'label': 'Servizi e standard urbanistici', 'kind': 'nominal', 'needs_layer': True,
     # the four groups of the Italian decree on planning standards (D.M. 1444/1968, art. 3), and the wider services
     'fields': ('tipo', 'categoria', 'servizio', 'standard', 'classe', 'destinazione', 'uso', 'type', 'category', 'descr'),
     'layers': ('standard', 'servizi', 'attrezzatur', 'dotazioni', 'facilit', 'gemeinbedarf', 'equipement', 'equipamient', 'equipament'),
     'classes': (
         ('school', 'Istruzione', (0.8, 0.13, 85), {}),
         ('common', 'Interesse comune', (0.62, 0.13, 20), {'symbol': {'polygon': 'public_services'}}),
         ('green', 'Verde, gioco e sport', (0.72, 0.13, 140), {}),
         ('parking', 'Parcheggi', (0.62, 0.08, 255), {}),
         ('health', 'Salute e assistenza', (0.68, 0.12, 345), {}),
         ('utility', 'Impianti e reti', (0.74, 0.03, 280), {}),
     ),
     'values': {
         'school': ('istruzione', 'scuola', 'scuole', 'attrezzature scolastiche', 'scolastico', 'asilo nido', 'education', 'school', 'schools',
                    'schule', 'enseignement', 'scolaire', 'educacion', 'educativo', 'ensino', 'educacao'),
         'common': ('interesse comune', 'attrezzature di interesse comune', 'attrezzature civiche', 'culturale', 'religioso', 'sociale',
                    'amministrativo', 'community', 'civic', 'cultural', 'social', 'kultur', 'equipement culturel', 'equipement administratif',
                    'administrativo', 'cultura'),
         'green': ('verde', 'verde pubblico', 'verde attrezzato', 'gioco e sport', 'sport', 'impianti sportivi',
                   'spazi pubblici attrezzati a parco', 'parco', 'green', 'open space', 'sports', 'grunflache', 'espaces verts', 'zona verde',
                   'zonas verdes', 'deportivo', 'espaco verde', 'desporto'),
         'parking': ('parcheggio', 'parcheggi', 'parcheggi pubblici', 'parking', 'car park', 'car parks', 'parkplatz', 'stationnement',
                     'aparcamiento', 'estacionamento'),
         'health': ('sanitario', 'sanitarie', 'attrezzature sanitarie', 'ospedaliero', 'salute', 'assistenza', 'health', 'healthcare',
                    'gesundheit', 'sante', 'sanidad', 'saude'),
         'utility': ('impianti tecnologici', 'servizi tecnologici', 'attrezzature tecnologiche', 'utilities', 'utility', 'versorgung', 'reseaux',
                     'infraestructuras', 'infraestruturas'),
     }},
    {'id': 'ski_difficulty', 'label': 'Difficoltà delle piste da sci', 'kind': 'standard', 'needs_layer': True, 'share': 0.8,
     # the colours of the European pistes
     'fields': ('difficolta', 'difficulty', 'piste', 'colore', 'color', 'grado', 'schwierigkeit', 'difficulte', 'dificultad', 'classe', 'tipo'),
     'layers': ('sci', 'ski', 'esqui', 'neve', 'piste sci', 'pista sci'),
     'classes': (
         ('novice', 'Campo scuola (verde)', (0.62, 0.15, 148), {'width': 0.9}),
         ('easy', 'Facile (blu)', (0.52, 0.15, 255), {'width': 0.9}),
         ('medium', 'Media (rossa)', (0.56, 0.2, 27), {'width': 0.9}),
         ('hard', 'Difficile (nera)', (0.24, 0.0, 0), {'width': 0.9}),
         ('free', 'Fuoripista o itinerario', (0.76, 0.15, 65), {'width': 0.9, 'dash': True}),
     ),
     'values': {
         'novice': ('verde', 'campo scuola', 'molto facile', 'green', 'novice', 'beginner', 'grun', 'verte', 'tres facile', 'muy facil',
                    'principiante'),
         'easy': ('blu', 'blue', 'azzurra', 'facile', 'easy', 'blau', 'leicht', 'bleue', 'bleu', 'azul', 'facil'),
         'medium': ('rossa', 'rosso', 'media', 'medio', 'red', 'intermediate', 'rot', 'mittel', 'rouge', 'difficile medio', 'roja', 'rojo',
                    'vermelha'),
         'hard': ('nera', 'nero', 'difficile', 'black', 'advanced', 'expert', 'schwarz', 'schwer', 'noire', 'noir', 'negra', 'negro', 'preta',
                  'dificil', 'dificile'),
         'free': ('fuoripista', 'fuori pista', 'itinerario sciistico', 'freeride', 'off piste', 'skiroute', 'hors piste', 'itineraire',
                  'fuera de pista', 'gialla', 'yellow', 'orange'),
     }},
    {'id': 'trail_difficulty', 'label': 'Difficoltà dei sentieri (CAI)', 'kind': 'standard', 'needs_layer': True, 'share': 0.8,
     # the letters are those of the Italian Alpine Club (T, E, EE, EEA) and of OpenStreetMap (sac_scale); the colours are ours, easy to hard
     'fields': ('difficolta', 'difficulty', 'cai_scale', 'cai', 'sac_scale', 'grado', 'schwierigkeit', 'difficulte', 'dificultad', 'classe', 'diff'),
     'layers': ('sentier', 'trail', 'escurs', 'hiking', 'wander', 'randon', 'sender', 'cai', 'cammin', 'percors', 'path', 'ferrat'),
     'pattern': r'^(eea|ee|e|t)(?:$|[ :-])', 'pattern_map': {'t': 't', 'e': 'e', 'ee': 'ee', 'eea': 'eea'},
     'classes': (
         ('t', 'T · turistico', (0.68, 0.13, 145), {'width': 0.7}),
         ('e', 'E · escursionistico', (0.74, 0.15, 80), {'width': 0.7}),
         ('ee', 'EE · escursionisti esperti', (0.57, 0.18, 30), {'width': 0.7}),
         ('eea', 'EEA · con attrezzatura', (0.36, 0.1, 330), {'width': 0.7}),
     ),
     'values': {
         't': ('turistico', 'facile', 'easy', 'hiking', 'leicht', 'facil', 't1'),
         'e': ('escursionistico', 'medio', 'media', 'moderate', 'mountain hiking', 'mittel', 'moyen', 'moderado', 't2'),
         'ee': ('escursionisti esperti', 'per escursionisti esperti', 'difficile', 'difficult', 'demanding mountain hiking', 'schwer', 'dificil',
                't3'),
         'eea': ('escursionisti esperti con attrezzatura', 'per escursionisti esperti con attrezzatura', 'via ferrata', 'alpine hiking',
                 'demanding alpine hiking', 'difficult alpine hiking', 'klettersteig', 't4', 't5', 't6'),
     }},
    {'id': 'accommodation', 'label': 'Strutture ricettive', 'kind': 'nominal', 'needs_layer': True, 'stems': True,
     'fields': ('tipo', 'tipologia', 'categoria', 'class', 'tourism', 'type', 'category', 'typ', 'descr', 'struttura'),
     'layers': ('ricettiv', 'allogg', 'alloggi', 'accommodat', 'tourism', 'turis', 'beherberg', 'heberg', 'alojam', 'hotel', 'ospitalit', 'lodging', 'unterk'),
     'classes': (
         ('hotel', 'Alberghi', (0.52, 0.12, 20), {}),
         ('rooms', 'B&B e affittacamere', (0.7, 0.13, 45), {}),
         ('flat', 'Case e appartamenti per vacanze', (0.82, 0.11, 80), {}),
         ('farm', 'Agriturismi', (0.62, 0.11, 135), {}),
         ('camping', 'Campeggi e villaggi', (0.7, 0.11, 165), {}),
         ('hostel', 'Ostelli', (0.62, 0.11, 250), {}),
         ('hut', 'Rifugi e bivacchi', (0.42, 0.07, 60), {}),
     ),
     'values': {
         'hotel': ('hotel', 'albergh', 'alberg', 'motel', 'pension', 'resort', 'hostal'),
         'rooms': ('b&b', 'bed and breakfast', 'bed & breakfast', 'affittacamere', 'guest house', 'guest_house', 'guesthouse', 'chambre',
                   'zimmer', 'casa de huespedes', 'camere'),
         'flat': ('casa vacanz', 'case vacanz', 'case e appartamenti', 'cav', 'appartament', 'apartment', 'holiday home', 'ferienwohnung',
                  'ferienhaus', 'gite', 'meuble', 'vivienda', 'apartamento', 'alojamento local', 'residence', 'chalet'),
         'farm': ('agriturism', 'farm stay', 'farmstay', 'bauernhof', 'gite rural', 'casa rural', 'turismo rural', 'agroturism'),
         'camping': ('campegg', 'camping', 'camp site', 'campsite', 'camp_site', 'caravan', 'villaggio turis', 'villaggi turis', 'glamping',
                     'campingplatz', 'parque de campismo'),
         'hostel': ('ostell', 'hostel', 'jugendherberg', 'auberge de jeunesse', 'albergue', 'pousada de juventude'),
         'hut': ('rifugi', 'bivacc', 'alpine hut', 'alpine_hut', 'wilderness hut', 'mountain hut', 'schutzhutte', 'berghutte', 'refuge',
                 'refugio', 'gite d etape'),
     }},
    {'id': 'beach_use', 'label': 'Uso delle spiagge', 'kind': 'nominal', 'needs_layer': True, 'share': 0.8,
     'fields': ('tipo', 'uso', 'destinazione', 'concessione', 'stato', 'classe', 'use', 'type', 'usage', 'categoria'),
     'layers': ('spiagg', 'arenil', 'demanio maritt', 'beach', 'strand', 'plage', 'playa', 'praia', 'litoral', 'concessioni'),
     'classes': (
         ('free', 'Spiaggia libera', (0.9, 0.09, 92), {}),
         ('equipped', 'Libera attrezzata', (0.8, 0.12, 72), {'symbol': {'polygon': 'beach_concession'}}),
         ('concession', 'In concessione', (0.68, 0.15, 42), {'symbol': {'polygon': 'beach_concession'}}),
         ('forbidden', 'Accesso o balneazione vietati', (0.55, 0.17, 27), {}),
         ('dogs', 'Animali ammessi', (0.66, 0.1, 150), {}),
     ),
     'values': {
         'free': ('libera', 'spiaggia libera', 'free', 'public', 'free beach', 'public beach', 'frei', 'plage libre', 'libre', 'publique',
                  'playa libre', 'livre', 'publica'),
         'equipped': ('libera attrezzata', 'spiaggia libera attrezzata', 'sla', 'equipped free beach', 'libre equipada'),
         'concession': ('in concessione', 'concessione', 'stabilimento', 'stabilimento balneare', 'concession', 'private', 'private beach',
                        'beach club', 'konzession', 'concedee', 'plage concedee', 'privee', 'concesion', 'concessionada', 'privada'),
         'forbidden': ('vietata', 'interdetta', 'balneazione vietata', 'non accessibile', 'accesso vietato', 'forbidden', 'closed',
                       'no swimming', 'gesperrt', 'verboten', 'interdite', 'fermee', 'prohibida', 'cerrada', 'proibida', 'interdita'),
         'dogs': ('animali ammessi', 'cani ammessi', 'dog beach', 'dogs allowed', 'spiaggia per cani', 'hundestrand', 'plage pour chiens',
                  'playa canina', 'playa para perros', 'praia para caes'),
     }},
)
BY_ID = {d['id']: d for d in DOMAINS}
MIN_SHARE = 0.6
MAX_GENERIC = 24
_RISK_CODE = re.compile(r'^(?:classe\s*)?([rphvemi])\s*-?\s*([0-5])\b')
_CLC_CODE = re.compile(r'^([1-5])(\d{0,2})$')


LONGEST = 300       # characters: a longer text is a note or packed data, never a category


def normalise(value):
    """'Potenzialmente  Contaminato' -> 'potenzialmente contaminato'; accents, '_' and '-' removed."""
    if value is None:
        return ''
    text = unicodedata.normalize('NFKD', str(value)[:LONGEST]).encode('ascii', 'ignore').decode('ascii')
    text = re.sub(r"[_'’`]+", ' ', text.lower())
    text = re.sub(r'\s+', ' ', text.replace(' - ', ' ').strip())
    return text[:-2] if text.endswith('.0') and text[:-2].isdigit() else text


def _vocabulary(domain):
    """[(phrase, class)] from the longest phrase: 'non buono' before 'buono'."""
    cached = domain.get('_vocab')
    if cached is None:
        cached = sorted(((normalise(p), cls) for cls, phrases in domain['values'].items() for p in phrases),
                        key=lambda item: -len(item[0]))
        domain['_vocab'] = cached
    return cached


def match_value(domain, value):
    """The class of value in domain, or None."""
    text = normalise(value)
    if not text:
        return None
    if domain['id'] == 'risk':
        code = _RISK_CODE.match(text)
        if code:
            level = int(code.group(2))
            return f'l{min(5, max(1, level))}' if level else 'l1'
    if domain.get('pattern'):
        found = re.match(domain['pattern'], text)
        if found:
            key = domain['pattern_map'].get(found.group(1))
            if key:
                return key
    if domain.get('codes'):
        code = _CLC_CODE.match(text)
        if code:
            return domain['classes'][int(code.group(1)) - 1][0]
    if domain.get('stems'):
        # "Upper Jurassic", "Giurassico sup. - Cretaceo": the first name written in the text decides
        found = [(m.start(), -len(p), cls) for p, cls in _vocabulary(domain) if (m := re.search(r'(?<![a-z])' + re.escape(p), text))]
        return min(found)[2] if found else None
    for phrase, cls in _vocabulary(domain):
        if text == phrase:
            return cls
    for phrase, cls in _vocabulary(domain):
        # short codes ('at', 'gw', '2') only as the whole value; phrases also as a prefix
        if len(phrase) > 3 and (text.startswith(phrase + ' ') or text.startswith(phrase + ':')):
            return cls
    return None


def _hint(name, words):
    name = normalise(name)
    return any(name == w or name.startswith(w) for w in words)


def find_domain(samples, layer_name='', geometry=None):
    """Best (domain_id, field, share) for {field: [values]} or (None, None, 0).

    A field is recognised when most of its values belong to one domain and they
    cover at least two classes (one is enough when the field name says so)."""
    best = (0.0, None, None, 0.0)
    layer_hit = {d['id']: _hint(layer_name, d['layers']) or any(w in normalise(layer_name) for w in d['layers'])
                 for d in DOMAINS}
    for field, values in samples.items():
        # every different value is read once, then weighed by how often it occurs: a layer has thousands
        # of features and a handful of values, and reading them all froze QGIS for many seconds
        distinct = Counter()
        for raw, times in Counter(str(v) for v in values if v is not None).items():
            text = normalise(raw)
            if text:
                distinct[text] += times
        if not distinct or len(distinct) > 60:
            continue
        present = sum(distinct.values())
        for domain in DOMAINS:
            if domain.get('geometry') and geometry and geometry != domain['geometry']:
                continue
            classes = {v: match_value(domain, v) for v in distinct}
            share = sum(times for v, times in distinct.items() if classes[v] is not None) / present
            if share < domain.get('share', MIN_SHARE):
                continue
            found = set(c for c in classes.values() if c)
            field_hit = _hint(field, domain['fields'])
            if len(found) < 2 and not field_hit:
                continue
            if domain['id'] == 'energy' and set(distinct) <= {'water', 'idrico'} and not layer_hit['energy']:
                continue   # OpenStreetMap lakes, natural=water: a lake is not a hydroelectric plant
            if (domain.get('codes') or domain.get('needs_hint')) and not (field_hit or layer_hit[domain['id']]):
                continue   # letters and small numbers mean something only when the names say so
            if domain.get('needs_layer') and not layer_hit[domain['id']]:
                continue
            score = share + (0.1 if domain.get('needs_layer') else 0) + (0.25 if field_hit else 0) + (0.2 if layer_hit[domain['id']] else 0) \
                + 0.02 * len(found)
            if score > best[0]:
                best = (score, domain['id'], field, share)
    return (best[1], best[2], best[3]) if best[1] else (None, None, 0.0)


def _mood(roles):
    """How much colour the palette carries: quiet palettes get quieter classes."""
    try:
        _l, c, _h = to_oklch(clean_hex((roles or {}).get('accent') or '#C8644E'))
    except ValueError:
        return 1.0
    return max(0.8, min(1.08, c / 0.12)) if c > 0.02 else 0.85


def _dark(roles):
    try:
        return to_oklch(clean_hex((roles or {}).get('background') or '#F4F1EA'))[0] < 0.5
    except ValueError:
        return False


def _ramp(n):
    """Pale yellow to deep red, monotone in lightness (n ordered levels)."""
    out = []
    for i in range(n):
        t = i / max(1, n - 1)
        out.append((0.93 - 0.46 * t, 0.075 + 0.105 * t, 95 - 72 * t))
    return out


def class_styles(domain_id, roles=None, classes=None):
    """{class: {'fill', 'stroke', 'label', 'dash', 'width', 'symbol'}} for the domain.

    classes: the ordinal classes present (their ramp then spans just those)."""
    domain = BY_ID[domain_id]
    mood = 1.0 if domain['kind'] == 'standard' else _mood(roles)
    dark = _dark(roles)
    entries = list(domain['classes'])
    if domain['kind'] == 'ordinal' and all(e[2] is None for e in entries):
        used = [e for e in entries if classes is None or e[0] in classes] or entries
        ramp = dict(zip([e[0] for e in used], _ramp(len(used))))
        entries = [(k, lab, ramp.get(k, (0.8, 0.0, 0)), extra) for k, lab, _c, extra in entries]
    styles = {}
    for key, label, (L, C, H), extra in entries:
        if dark and not domain.get('exact'):
            L = min(0.86, L + 0.04)
        fill = _make_oklch(L, C * mood, H)
        stroke = _make_oklch(max(0.2, L - 0.22), min(0.14, C * mood * 0.9), H) if not dark \
            else _make_oklch(min(0.95, L + 0.16), C * 0.6, H)
        styles[key] = {'fill': fill, 'stroke': stroke, 'label': label,
                       'dash': bool(extra.get('dash')), 'width': extra.get('width'), 'symbol': extra.get('symbol')}
    return styles


def generic_colors(count, roles=None):
    """Palette colours for count categories without a known meaning.

    Starts from the palette's own colours (accent, water, green, built...),
    then fills in harmonious hues at a calm, even lightness."""
    roles = roles or {}
    own = []
    for value in roles.get('categories') or ():
        try:
            own.append(clean_hex(value))
        except (ValueError, TypeError):
            continue
    if own and count <= len(own):
        # a palette built with a rule (Fibonacci) carries its categorical colours: use them as they are
        return own[:count]
    seeds = []
    for key in ('accent', 'water', 'green', 'park', 'built', 'buildings', 'land', 'roads'):
        value = roles.get(key)
        if not value:
            continue
        try:
            L, C, H = to_oklch(clean_hex(value))
        except ValueError:
            continue
        if C < 0.03:
            continue
        colour = _make_oklch(min(0.78, max(0.56, L)), max(0.07, min(C, 0.14)), H)
        if all(abs(((H - h) + 180) % 360 - 180) > 24 for _c, h in seeds):
            seeds.append((colour, H))
    out = [c for c, _h in seeds][:count]
    hue = seeds[0][1] if seeds else 200.0
    i = 0
    while len(out) < count:
        i += 1
        h = (hue + 137.507764 * i) % 360
        if any(abs(((h - s) + 180) % 360 - 180) < 18 for _c, s in seeds):
            continue
        out.append(_make_oklch(0.70 + (0.05 if i % 2 else -0.06), 0.085 * _mood(roles), h))
    return out[:count]


def order_values(domain_id, values):
    """Values sorted by class order (then alphabetically), unknown ones last."""
    domain = BY_ID[domain_id]
    rank = {key: i for i, (key, *_rest) in enumerate(domain['classes'])}
    return sorted(values, key=lambda v: (rank.get(match_value(domain, v), 99), normalise(v)))
