"""Understand category values nobody wrote rules for: an in-plugin, offline interpreter.

Pure Python, no download, no network, always the same answer for the same data.
For each value it finds a colour family (water, vegetation, danger...), an order
when the values are levels of one scale, and whether a state is uncertain. The
output has the same shape as the local-LLM interpretation (style_llm.validate),
so colours, widths and legends are built by the same code.

How it reads a value, from the strongest evidence to the weakest:
1. a multilingual lexicon of words and stems (it, en, de, fr, es);
2. Italian word endings (-eto/-eta: a wood; oliveto, vigneto: farmland);
3. a small character n-gram classifier trained on the lexicon at import time,
   for words never seen (accepted only when clearly confident);
4. levels: low/medium/high in five languages, Roman numerals, "class 3", R2...
The name of the layer and of the field give context (a ramp's colour, ties).
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

from .thematic_domains import normalise

# family -> words or stems (stems end with '*': prefix match, at least 4 letters)
LEXICON = {
    'water': (
        'acqua', 'acque', 'fium*', 'torrent*', 'rio', 'rii', 'rogg*', 'canal*', 'lago', 'laghi', 'lacustr*',
        'stagn*', 'palud*', 'torb*', 'laguna', 'lagun*', 'mare', 'marin*', 'costier*', 'sorgent*',
        'falda', 'acquifer*', 'idric*', 'idrograf*', 'alve*', 'golen*', 'invas*', 'bacin*', 'diga', 'dighe',
        'ghiacc*', 'nevai*', 'fontanil*', 'risorgiv*', 'foce', 'estuar*', 'delta', 'cascat*', 'pozz*', 'umid*',
        'water', 'river*', 'stream*', 'lake*', 'pond*', 'marsh*', 'swamp*', 'wetland*', 'bog', 'peat*', 'sea',
        'coast*', 'spring*', 'aquifer*', 'reservoir*', 'glacier*', 'estuary', 'lagoon*', 'canal', 'ditch*',
        'wasser', 'fluss', 'bach', 'see', 'moor', 'eau', 'rivier*', 'fleuve', 'agua', 'rio', 'embalse*',
    ),
    'vegetation': (
        'bosc*', 'fores*', 'selv*', 'albero', 'alberi', 'alberat*', 'arbust*', 'cespugl*', 'macchi*', 'garig*',
        'prat*', 'pascol*', 'brughier*', 'vegetaz*', 'verde', 'verdi', 'parco', 'parchi', 'giardin*', 'faggi*',
        'querc*', 'leccet*', 'pinet*', 'abetin*', 'larici*', 'castagn*', 'robini*', 'ontan*', 'pioppet*',
        'saliceto', 'cedui*', 'fustai*', 'rimboschiment*', 'radur*', 'siepi', 'siepe', 'filari*', 'erbace*',
        'habitat', 'flora', 'natural*', 'seminatural*', 'aiuol*',
        'wood*', 'forest*', 'tree*', 'shrub*', 'scrub*', 'grass*', 'meadow*', 'heath*', 'park', 'parks',
        'garden*', 'green', 'vegetation', 'beech*', 'oak*', 'pine*', 'spruce*', 'fir', 'larch*', 'chestnut*',
        'wald', 'baum', 'wiese*', 'bois', 'foret', 'prairie', 'bosque*', 'arbol*', 'pradera*',
    ),
    'agriculture': (
        'agric*', 'agrari*', 'semin*', 'colti*', 'coltur*', 'orto', 'orti', 'oliv*', 'vign*', 'vitic*',
        'frutt*', 'agrum*', 'nocciol*', 'mandorl*', 'risaia', 'risaie', 'mais', 'grano', 'frumento', 'cereal*',
        'foragger*', 'erbai*', 'serra', 'serre', 'vivai*', 'zootecn*', 'allevament*', 'stalla', 'stalle',
        'fienil*', 'arativ*', 'irrig*', 'podere', 'cascina', 'masseria', 'azienda agricola',
        'farm*', 'crop*', 'arable', 'vineyard*', 'orchard*', 'olive*', 'cereal', 'wheat', 'maize', 'rice',
        'pasture', 'greenhouse*', 'livestock', 'acker*', 'weinberg*', 'culture*', 'verger*', 'cultivo*',
        'vinedo*', 'olivar*',
    ),
    'urban': (
        'urban*', 'abitat*', 'residenz*', 'resident*', 'edific*', 'fabbricat*', 'casa', 'case', 'abitazion*',
        'condomin*', 'villa', 'ville', 'villini', 'centro', 'storic*', 'borgo', 'borghi', 'quartier*',
        'insediam*', 'tessuto', 'urbanizz*', 'costruit*', 'piazz*', 'lotto', 'lotti', 'isolat*',
        'urban', 'residential', 'housing', 'building*', 'house*', 'settlement*', 'downtown', 'built',
        'wohn*', 'gebaude', 'logement*', 'batiment*', 'vivienda*', 'edificio*',
    ),
    'industry': (
        'industr*', 'produtt*', 'artigian*', 'capannon*', 'fabbric*', 'stabiliment*', 'opific*', 'manifatt*',
        'logistic*', 'magazzin*', 'deposit*', 'commerc*', 'terziar*', 'uffic*', 'direzional*', 'cantier*',
        'estratt*', 'miniera', 'minier*', 'cava', 'cave', 'discaric*', 'rifiut*', 'depurat*', 'inceneri*',
        'industrial', 'factory', 'factories', 'plant', 'warehouse*', 'commercial', 'office*', 'retail',
        'quarry', 'quarries', 'mine', 'mines', 'landfill*', 'gewerbe*', 'usine*', 'fabrica*',
    ),
    'danger': (
        'pericol*', 'rischi*', 'grave', 'gravi', 'critic*', 'emergenz*', 'contamin*', 'inquin*', 'tossic*',
        'nociv*', 'incendi*', 'esplos*', 'frana', 'frane', 'franos*', 'crollo', 'crolli', 'alluvion*',
        'esondaz*', 'allagam*', 'erosion*', 'dissest*', 'vietat*', 'interdett*', 'divieto', 'danno', 'danni',
        'superament*', 'fuori norma', 'non conforme', 'allarme', 'sinistr*', 'incident*', 'degradat*',
        'degrado', 'vulnerab*', 'suscettib*', 'pericolosit*', 'sorgente di pericolo',
        'danger*', 'hazard*', 'risk*', 'severe', 'critical', 'polluted', 'pollution', 'toxic', 'fire*',
        'flood*', 'landslide*', 'collapse*', 'forbidden', 'damage*', 'gefahr*', 'danger', 'peligro*',
    ),
    'warning': (
        'attenzion*', 'cautel*', 'moderat*', 'medio', 'media', 'sorveglianz*', 'vigilanz*', 'preallerta',
        'allerta', 'avviso', 'vincol*', 'limitaz*', 'soglia', 'buffer', 'fascia', 'rispetto', 'tutela',
        'bonific*', 'messa in sicurezza', 'in corso', 'caratterizzaz*', 'monitoragg*',
        'warning', 'caution', 'alert', 'watch', 'restricted', 'restriction*', 'constraint*',
    ),
    'safe': (
        'sicur*', 'conform*', 'idone*', 'buono', 'buona', 'ottim*', 'adeguat*', 'regolar*', 'bonificat*',
        'risanat*', 'ripristinat*', 'recuperat*', 'favorevol*', 'stabil*', 'assente', 'nessun', 'negativ*',
        'safe', 'compliant', 'good', 'suitable', 'stable', 'restored', 'remediated', 'none', 'negative',
        'sicher', 'sur', 'seguro',
    ),
    'energy': (
        'energ*', 'elettric*', 'fotovolt*', 'solare', 'solar*', 'eolic*', 'idroelettr*', 'turbin*',
        'centrale', 'centrali', 'cabina', 'cabine', 'sottostaz*', 'elettrodott*', 'tralicc*', 'biomass*',
        'biogas', 'geoterm*', 'metanodott*', 'gasdott*', 'teleriscald*', 'cogeneraz*',
        'power', 'electric*', 'photovolt*', 'wind', 'hydro*', 'substation*', 'pylon*', 'grid',
        'strom', 'energie', 'electrique', 'eolien*', 'energia',
    ),
    'earth': (
        'suolo', 'suoli', 'terren*', 'roccia', 'rocce', 'roccios*', 'detrit*', 'ghiai*', 'sabbi*', 'argill*',
        'limo', 'limos*', 'calcar*', 'marn*', 'arenari*', 'grani*', 'dolomi*', 'gess*', 'tufo', 'tufi',
        'basalt*', 'morena', 'moren*', 'conoide', 'sterrat*', 'nudo', 'nuda', 'affioram*', 'versant*',
        'calanch*', 'dun*', 'spiaggi*', 'arenile',
        'soil*', 'rock*', 'sand*', 'gravel*', 'clay*', 'bare', 'scree', 'dune*', 'beach*', 'limestone',
        'boden', 'fels*', 'sable', 'roche*', 'suelo*', 'roca*', 'arena*',
    ),
    'protected': (
        'protett*', 'tutelat*', 'riserv*', 'natura 2000', 'zsc', 'zps', 'sic', 'oasi', 'parco nazionale',
        'parco regionale', 'monumento naturale', 'conservaz*', 'protected', 'reserve*', 'sanctuary',
        'conservation', 'schutz*', 'protege*', 'protegid*',
    ),
    'infrastructure': (
        'strad*', 'viabil*', 'autostrad*', 'ferrov*', 'binari*', 'stazion*', 'aeroport*', 'porto', 'porti',
        'portual*', 'parcheggi*', 'svincol*', 'ponte', 'ponti', 'galleri*', 'infrastrutt*', 'impiant*',
        'rete', 'reti', 'condott*', 'tubaz*', 'fognat*', 'acquedott*', 'piste', 'pista',
        'road*', 'street*', 'highway*', 'rail*', 'station*', 'airport*', 'harbour', 'harbor', 'port',
        'parking', 'bridge*', 'tunnel*', 'infrastructure', 'network*', 'pipe*', 'sewer*',
        'strasse*', 'bahn*', 'route*', 'gare*', 'carretera*', 'ferrocarril*',
    ),
    'culture': (
        'cultur*', 'archeolog*', 'monument*', 'chies*', 'castell*', 'museo', 'musei', 'teatro', 'teatri',
        'cimiter*', 'scuol*', 'istruz*', 'universit*', 'ospedal*', 'sanitar*', 'servizi', 'servizio',
        'pubblic*', 'municipi*', 'sport*', 'religios*', 'patrimoni*', 'beni culturali',
        'heritage', 'archaeolog*', 'church*', 'castle*', 'museum*', 'school*', 'hospital*', 'cemetery',
        'public', 'sport', 'kirche*', 'schule*', 'eglise*', 'ecole*', 'iglesia*', 'escuela*',
    ),
    'air': (
        'aria', 'atmosfer*', 'emission*', 'emiss*', 'camin*', 'fumi', 'polver*', 'pm10', 'pm2', 'ozono',
        'odor*', 'rumor*', 'acustic*', 'vibraz*', 'elettromagnet*', 'radon',
        'air', 'emission*', 'stack*', 'dust', 'ozone', 'odour*', 'odor', 'noise', 'luft', 'bruit', 'ruido',
    ),
    'neutral': (
        'altro', 'altri', 'altra', 'altre', 'vario', 'vari', 'varie', 'misto', 'mista', 'misti', 'generico',
        'non classificat*', 'non definit*', 'non noto', 'non nota', 'indefinit*', 'nd', 'n d', 'n a',
        'other', 'others', 'mixed', 'misc*', 'unclassified', 'undefined', 'unknown', 'none', 'null',
        'sonstig*', 'autre*', 'otro*',
    ),
}
UNCERTAIN = ('potenzial*', 'presunt*', 'sospett*', 'da verific*', 'da accert*', 'probabil*', 'incert*',
             'ipotet*', 'non determinat*', 'sconosciut*', 'in valutazione', 'in istruttoria', 'da definire',
             'potential*', 'suspect*', 'probable', 'uncertain', 'unknown', 'pending', 'to be checked',
             'unverified', 'possibl*', 'vermut*', 'potentiel*', 'potencial*')
# levels of one scale, in five languages (rank: 0 none ... 5 extreme)
LEVELS = (
    ('molto basso', 1), ('molto bassa', 1), ('molto bassi', 1), ('very low', 1), ('sehr gering', 1),
    ('tres faible', 1), ('muy bajo', 1), ('molto alto', 5), ('molto alta', 5), ('molto elevato', 5),
    ('molto elevata', 5), ('very high', 5), ('sehr hoch', 5), ('tres eleve', 5), ('muy alto', 5),
    ('molto grave', 5), ('estremo', 5), ('estrema', 5), ('extreme', 5), ('massimo', 5), ('massima', 5),
    ('nullo', 0), ('nulla', 0), ('assente', 0), ('none', 0), ('nil', 0), ('kein', 0), ('aucun', 0), ('nulo', 0),
    ('trascurabile', 1), ('minimo', 1), ('minima', 1), ('negligible', 1), ('minimal', 1),
    ('basso', 2), ('bassa', 2), ('bassi', 2), ('low', 2), ('lieve', 2), ('lievi', 2), ('debole', 2),
    ('scarso', 2), ('scarsa', 2), ('limitato', 2), ('limitata', 2), ('slight', 2), ('minor', 2), ('weak', 2),
    ('gering', 2), ('niedrig', 2), ('faible', 2), ('bas', 2), ('bajo', 2), ('baja', 2), ('leve', 2),
    ('medio', 3), ('media', 3), ('medi', 3), ('moderato', 3), ('moderata', 3), ('intermedio', 3),
    ('medium', 3), ('moderate', 3), ('mittel', 3), ('moyen', 3), ('moyenne', 3), ('modere', 3), ('moderado', 3),
    ('alto', 4), ('alta', 4), ('alti', 4), ('elevato', 4), ('elevata', 4), ('forte', 4), ('grave', 4),
    ('intenso', 4), ('intensa', 4), ('severo', 4), ('severa', 4), ('high', 4), ('strong', 4), ('severe', 4),
    ('major', 4), ('hoch', 4), ('stark', 4), ('eleve', 4), ('elevee', 4), ('fort', 4), ('alto', 4),
)
# 'molto forte' is one step above 'forte', 'estremamente alta' two
_MODIFIERS = (('estremamente', 2), ('extremely', 2), ('eccezionalmente', 2), ('molto', 1), ('very', 1),
              ('sehr', 1), ('tres', 1), ('muy', 1), ('assai', 1), ('altamente', 1), ('highly', 1))
_ROMAN = {'i': 1, 'ii': 2, 'iii': 3, 'iv': 4, 'v': 5, 'vi': 6, 'vii': 7, 'viii': 8}
_CODE = re.compile(r'^(?:classe|class|livello|level|grado|zona|categoria|cat|stufe|niveau|nivel)?\s*'
                   r'([a-z](?=\s*-?\s*\d))?\s*-?\s*(\d{1,2}|iv|vi{0,3}|i{1,3}|v)\b')
_RANGE = re.compile(r'^\s*(?:[<>]=?|da|from|oltre|over|fino a|up to)?\s*(-?\d+(?:[.,]\d+)?)')
_WORD = re.compile(r'[a-z]+')
MIN_COVERAGE = 0.5


def _entries():
    for family, words in LEXICON.items():
        for word in words:
            yield family, normalise(word.rstrip('*')), word.endswith('*')


_EXACT, _STEMS, _PHRASES = {}, [], []
for _family, _text, _stem in _entries():
    if ' ' in _text:
        _PHRASES.append((_text, _family))
    elif _stem:
        _STEMS.append((_text, _family))
    else:
        _EXACT.setdefault(_text, _family)
_STEMS.sort(key=lambda item: -len(item[0]))
_PHRASES.sort(key=lambda item: -len(item[0]))
_UNCERTAIN = [(normalise(w.rstrip('*')), w.endswith('*')) for w in UNCERTAIN]
_LEVELS = sorted(((normalise(w), r) for w, r in LEVELS), key=lambda item: -len(item[0]))
# container words ('impianto fotovoltaico', 'depositi ghiaiosi'): the other word says more
_GENERIC = {'impiant', 'deposit', 'servizi', 'servizio', 'rete', 'reti', 'pubblic', 'centrale'}
_AGRI_ENDINGS = ('oliveto', 'vigneto', 'frutteto', 'agrumeto', 'noccioleto', 'mandorleto', 'pescheto',
                 'meleto', 'ficheto', 'carciofeto', 'canapeto', 'risaia')


# ---- character n-gram classifier, trained on the lexicon itself -------------------------
def _grams(word):
    padded = f'^{word}$'
    return [padded[i:i + n] for n in (3, 4) for i in range(len(padded) - n + 1)]


_COUNTS = defaultdict(Counter)
for _family, _text, _stem in _entries():
    for _part in _text.split():
        if len(_part) >= 4:
            _COUNTS[_family].update(_grams(_part)[:-1] if _stem else _grams(_part))
_TOTALS = {f: sum(c.values()) for f, c in _COUNTS.items()}
_VOCAB = len({g for c in _COUNTS.values() for g in c})


def _ngram_family(word):
    """(family, margin) of an unknown word, or (None, 0)."""
    grams = _grams(word)
    if len(word) < 5 or not grams:
        return None, 0.0
    scores = {}
    for family, counts in _COUNTS.items():
        total = _TOTALS[family] + _VOCAB
        scores[family] = sum(math.log((counts[g] + 1) / total) for g in grams) / len(grams)
    ranked = sorted(scores.items(), key=lambda item: -item[1])
    margin = ranked[0][1] - ranked[1][1]
    return (ranked[0][0], margin) if margin > 0.35 else (None, margin)


# ---- one value --------------------------------------------------------------------------
def _uncertain(text):
    return any((text.startswith(w) or (' ' + w) in text) if stem else
               (re.search(r'\b' + re.escape(w) + r'\b', text) is not None) for w, stem in _UNCERTAIN)


def level_of(value):
    """Rank of value on a scale of levels, or None."""
    text = normalise(value)
    if not text:
        return None
    for phrase, rank in _LEVELS:
        found = re.search(r'\b' + re.escape(phrase) + r'\b', text)
        if found:
            before = text[:found.start()].split()
            step = next((s for word, s in _MODIFIERS if before and before[-1] == word), 0)
            return min(7, rank + step) if ' ' not in phrase else rank
    code = _CODE.match(text)
    if code and code.group(2):
        token = code.group(2)
        return int(token) if token.isdigit() else _ROMAN.get(token)
    number = _RANGE.match(text)
    if number and re.fullmatch(r'[\s<>=\-\d.,%a-z/]*', text) and any(ch.isdigit() for ch in text):
        try:
            return float(number.group(1).replace(',', '.'))
        except ValueError:
            return None
    return None


def family_of(value, context=None):
    """(family, why) for a value, or (None, '').  context: family suggested by layer/field names."""
    text = normalise(value)
    if not text:
        return None, ''
    for phrase, family in _PHRASES:
        if re.search(r'\b' + re.escape(phrase) + r'\b', text):
            return family, phrase
    votes, why = Counter(), {}
    for word in _WORD.findall(text):
        if word in _EXACT:
            votes[_EXACT[word]] += 1.0
            why.setdefault(_EXACT[word], word)
            continue
        if word in _AGRI_ENDINGS or (word.endswith(('eto', 'eti')) and word[:-3] + 'eto' in _AGRI_ENDINGS):
            votes['agriculture'] += 0.9
            why.setdefault('agriculture', word)
            continue
        stem = next(((s, f) for s, f in _STEMS if len(s) >= 3 and word.startswith(s)), None)
        if stem:
            votes[stem[1]] += 0.35 if stem[0] in _GENERIC else 0.8
            why.setdefault(stem[1], stem[0])
            continue
        if len(word) >= 6 and word.endswith(('eta', 'eto', 'ete', 'eti')):
            votes['vegetation'] += 0.6       # faggeta, pecceta, lariceto: a wood
            why.setdefault('vegetation', '-' + word[-3:])
            continue
        guess, _margin = _ngram_family(word)
        if guess:
            votes[guess] += 0.4
            why.setdefault(guess, '≈ ' + word)
    if not votes:
        return None, ''
    if context and context in votes:
        votes[context] += 0.3
    family, _score = votes.most_common(1)[0]
    return family, why.get(family, '')


def context_family(layer_name, field=''):
    family, _why = family_of(f'{layer_name} {field}'.replace('_', ' '))
    return family if family != 'neutral' else None


# ---- a whole field ----------------------------------------------------------------------
def interpret(layer_name, field, values):
    """{'theme', 'ordered', 'classes': {str(value): {'family', 'rank', 'uncertain', 'why'}},
    'coverage', 'source': 'rules'}  (same shape as style_llm.validate)."""
    values = [v for v in values if normalise(v)]
    context = context_family(layer_name, field)
    ranks = {str(v): level_of(v) for v in values}
    ranked = [r for r in ranks.values() if r is not None]
    ordered = len(values) >= 2 and len(set(ranked)) >= 2 and len(ranked) >= 0.6 * len(values)
    classes = {}
    for value in values:
        family, why = family_of(value, context)
        rank = ranks[str(value)]
        if ordered and rank is not None:
            # the scale takes the colour of what the layer is about; a plain scale stays neutral
            family = context if context not in (None, 'neutral') else 'scale'
            why = why or str(value)
        if family is None:
            continue
        classes[str(value)] = {'family': family, 'rank': 0 if rank is None else rank,
                               'uncertain': _uncertain(normalise(value)), 'why': why}
    if ordered:
        # one family along the whole scale, so the ramp reads as one
        families = Counter(c['family'] for c in classes.values())
        common = families.most_common(1)[0][0] if families else 'scale'
        for info in classes.values():
            info['family'] = common
        # rank on 0..n positions, values without a level go to the bottom
        order = sorted({c['rank'] for c in classes.values()})
        for info in classes.values():
            info['rank'] = order.index(info['rank'])
    coverage = len(classes) / len(values) if values else 0.0
    theme = ' '.join(str(layer_name).replace('_', ' ').split())[:60]
    return {'theme': theme, 'ordered': ordered, 'classes': classes, 'coverage': round(coverage, 2),
            'source': 'rules'}


def usable(result):
    """True when the interpretation is worth using instead of plain palette colours."""
    return result['coverage'] >= MIN_COVERAGE and len(result['classes']) >= 2
