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
import unicodedata

from .matching import _make_oklch, clean_hex, to_oklch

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
         'high': ('elevato', 'ottimo', 'high', 'very good', '1'),
         'good': ('buono', 'good', '2'),
         'moderate': ('sufficiente', 'moderato', 'moderate', 'mediocre', '3'),
         'poor': ('scarso', 'scadente', 'poor', '4'),
         'bad': ('cattivo', 'pessimo', 'bad', '5'),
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
)
BY_ID = {d['id']: d for d in DOMAINS}
MIN_SHARE = 0.6
MAX_GENERIC = 24
_RISK_CODE = re.compile(r'^(?:classe\s*)?([rphvemi])\s*-?\s*([0-5])\b')
_CLC_CODE = re.compile(r'^([1-5])(\d{0,2})$')


def normalise(value):
    """'Potenzialmente  Contaminato' -> 'potenzialmente contaminato'; accents, '_' and '-' removed."""
    if value is None:
        return ''
    text = unicodedata.normalize('NFKD', str(value)).encode('ascii', 'ignore').decode('ascii')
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
    if domain.get('codes'):
        code = _CLC_CODE.match(text)
        if code:
            return domain['classes'][int(code.group(1)) - 1][0]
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
        present = [v for v in values if normalise(v)]
        if not present:
            continue
        distinct = set(normalise(v) for v in present)
        if len(distinct) > 60:
            continue
        for domain in DOMAINS:
            if domain.get('geometry') and geometry and geometry != domain['geometry']:
                continue
            classes = [match_value(domain, v) for v in present]
            share = sum(c is not None for c in classes) / len(present)
            if share < MIN_SHARE:
                continue
            found = set(c for c in classes if c)
            field_hit = _hint(field, domain['fields'])
            if len(found) < 2 and not field_hit:
                continue
            if domain.get('codes') and not (field_hit or layer_hit[domain['id']]):
                continue   # plain numbers 1-5 are CORINE only when the names say so
            score = share + (0.25 if field_hit else 0) + (0.2 if layer_hit[domain['id']] else 0) \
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
    """{class: {'fill', 'stroke', 'label', 'dash', 'width'}} for the domain.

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
        if dark:
            L = min(0.86, L + 0.04)
        fill = _make_oklch(L, C * mood, H)
        stroke = _make_oklch(max(0.2, L - 0.22), min(0.14, C * mood * 0.9), H) if not dark \
            else _make_oklch(min(0.95, L + 0.16), C * 0.6, H)
        styles[key] = {'fill': fill, 'stroke': stroke, 'label': label,
                       'dash': bool(extra.get('dash')), 'width': extra.get('width')}
    return styles


def generic_colors(count, roles=None):
    """Palette colours for count categories without a known meaning.

    Starts from the palette's own colours (accent, water, green, built...),
    then fills in harmonious hues at a calm, even lightness."""
    roles = roles or {}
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
