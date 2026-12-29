"""Is this map qualitative or quantitative? (pure Python, no QGIS)

Adjacency colouring is meant for *qualitative* areas (neighbourhoods,
parcels, administrative units, zones without numeric order). It must never
silently replace colours that encode a value: risk, hazard, temperature,
concentration, density, elevation, classes such as R1-R4 or "alto/medio/basso".

Design:
* deterministic rules decide (renderer type, layer/field names, the values
  of the classification field);
* an optional local LLM (Ollama on 127.0.0.1, Lab) is advisory and may only
  make the verdict MORE cautious: it can turn "uncertain" or "qualitative"
  into "quantitative", never the opposite;
* "uncertain" always requires an explicit user confirmation.
"""
from __future__ import annotations

import json
import re
import unicodedata

QUALITATIVE, QUANTITATIVE, UNCERTAIN = 'qualitative', 'quantitative', 'uncertain'

# Translation hook: the QGIS plugin sets this to its tr(); stays identity here.
TRANSLATE = None


def _t(text):
    return TRANSLATE(text) if TRANSLATE else text

QUANT_WORDS = (
    'rischio', 'risk', 'pericolosita', 'hazard', 'vulnerabilita', 'vulnerability', 'suscettibilita',
    'temperatura', 'temperature', 'lst', 'uhi', 'isola di calore', 'heat', 'ndvi', 'ndwi', 'ndbi',
    'indice', 'index', 'concentrazione', 'concentration', 'pm10', 'pm2', 'no2', 'o3', 'co2',
    'inquinamento', 'pollution', 'densita', 'density', 'popolazione', 'population', 'abitanti',
    'tasso', 'rate', 'percentuale', 'percent', 'pct', 'valore', 'value', 'quota', 'elevation',
    'altitudine', 'dem', 'dtm', 'profondita', 'depth', 'precipitazion', 'rainfall', 'pioggia',
    'velocita', 'speed', 'portata', 'flow', 'reddito', 'income', 'prezzo', 'price', 'costo',
    'score', 'punteggio', 'classe di rischio', 'pai', 'frane', 'alluvion', 'flood', 'sismic',
    'seismic', 'pga', 'magnitudo', 'contamina', 'superamento', 'exceed', 'anomalia', 'anomaly',
    'rumore', 'noise', 'db', 'consumo', 'emission', 'dose', 'livello', 'level', 'intensita')
QUAL_WORDS = (
    'quartier', 'neighbourhood', 'neighborhood', 'comune', 'comuni', 'municipio', 'municipality',
    'provincia', 'regione', 'region', 'distretto', 'district', 'circoscrizione', 'lotto', 'lotti',
    'particella', 'particelle', 'parcel', 'catasto', 'cadastr', 'sezione di censimento', 'sezioni',
    'census', 'zona', 'zone', 'zonizzazione', 'zoning', 'uso suolo', 'land use', 'landuse',
    'destinazione', 'admin', 'amministrativ', 'confini', 'boundar', 'ambito', 'comparto', 'isolato',
    'isolati', 'blocks', 'ward', 'collegio', 'bacino', 'catchment', 'proprieta', 'ownership')
# how sure or precise the record is: high / medium / low here says nothing about the places on the map
RECORD_WORDS = ('confiden', 'affidabil', 'attendibil', 'reliab', 'certezza', 'certainty', 'accura', 'precision', 'geocod', 'match qual',
                'zuverlass', 'genauig', 'sicherheit der', 'fiabil', 'exactitud', 'confianz', 'confianc', 'certeza', 'certitud')
ORDINAL_VALUE = re.compile(
    r'^(?:[rphm]\s?-?\s?[0-5]|classe\s*[0-9ivx]+|class\s*[0-9ivx]+|livello\s*[0-9]+|'
    r'molto\s+alt[oa]|molto\s+bass[oa]|alt[oa]|medi[oa]|bass[oa]|elevat[oa]|moderat[oa]|nullo|null[oa]|'
    r'very\s+high|high|medium|moderate|low|very\s+low|none|severe|minor|major|critical|critico)$', re.I)


def _norm(text):
    text = unicodedata.normalize('NFKD', str(text or '')).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'[^a-z0-9%]+', ' ', text.lower()).strip()


def _has(words, text):
    t = f' {_norm(text)} '
    return [w for w in words if f' {w}' in t]


def _is_number(v):
    try:
        float(str(v).replace(',', '.'))
        return True
    except (TypeError, ValueError):
        return False


def classify(descriptor):
    """``descriptor`` keys (all optional):
    name, geometry ('polygon'|'line'|'point'|'raster'), renderer
    ('single'|'categorized'|'graduated'|'rule_based'|'raster_pseudocolor'|...),
    class_field, class_field_type ('number'|'string'), values (list),
    fields (list of names), field_values ({field: [distinct values]}),
    style_known (False when only the data are available, e.g. a Processing
    source without its layer style).
    Returns {nature, confidence, reasons, ordinal}.
    """
    d = descriptor or {}
    reasons, quant, qual = [], 0, 0
    renderer = d.get('renderer') or ''
    if renderer in ('graduated', 'raster_pseudocolor', 'raster_gray', 'heatmap'):
        reasons.append(_t('Renderer graduato/continuo: il colore rappresenta un valore.'))
        quant += 3
    name_hits_q = _has(QUANT_WORDS, d.get('name', ''))
    name_hits_l = _has(QUAL_WORDS, d.get('name', ''))
    field = d.get('class_field') or ''
    field_hits_q = _has(QUANT_WORDS, field)
    field_hits_l = _has(QUAL_WORDS, field)
    if name_hits_q:
        reasons.append(_t('Nome del layer che indica una grandezza: {w}.').format(w=', '.join(name_hits_q[:3])))
        quant += 2
    if field_hits_q:
        reasons.append(_t('Campo di classificazione che indica una grandezza: {w}.').format(w=', '.join(field_hits_q[:3])))
        quant += 2
    if name_hits_l:
        reasons.append(_t('Nome del layer da unità areali qualitative: {w}.').format(w=', '.join(name_hits_l[:3])))
        qual += 2
    if field_hits_l:
        reasons.append(_t('Campo di classificazione qualitativo: {w}.').format(w=', '.join(field_hits_l[:3])))
        qual += 1
    values = [v for v in (d.get('values') or []) if v not in (None, '')]
    ordinal = False
    if values:
        numeric = sum(_is_number(v) for v in values)
        ordered = sum(bool(ORDINAL_VALUE.match(_norm(v))) for v in values)
        if ordered >= max(2, 0.6 * len(values)):
            reasons.append(_t('Valori ordinali (es. R1-R4, alto/medio/basso): l’ordine va mantenuto.'))
            quant += 3
            ordinal = True
        elif numeric == len(values) and len(values) >= 3 and d.get('class_field_type') != 'id':
            reasons.append(_t('Classi numeriche: potrebbero rappresentare un ordine o una misura.'))
            quant += 1
            ordinal = True
        elif numeric < len(values) * 0.3:
            qual += 1
    elif d.get('class_field_type') == 'number' and renderer == 'categorized':
        quant += 1
    # any attribute holding ordered classes (R1-R4, alto/medio/basso) is a strong
    # signal, whatever the current style: a risk map may arrive without its style
    for fname, fvals in (d.get('field_values') or {}).items():
        if fname != field and _has(RECORD_WORDS, fname):
            continue
        fvals = [v for v in fvals if v not in (None, '')]
        if len(fvals) >= 2 and sum(bool(ORDINAL_VALUE.match(_norm(v))) for v in fvals) >= max(2, 0.6 * len(fvals)):
            reasons.append(_t('Il campo "{f}" contiene classi ordinate (es. {v}).').format(f=fname, v=', '.join(map(str, fvals[:3]))))
            quant += 3
            ordinal = True
            break
    style_known = d.get('style_known', True)
    if not style_known:
        reasons.append(_t('Stile del layer non disponibile: valutati solo nome e dati.'))
        if _has(QUANT_WORDS, ' '.join(map(str, d.get('fields') or []))):
            quant += 1
    if renderer == 'single' and not name_hits_q and style_known:
        qual += 1   # one colour for all areas: nothing numeric is encoded yet
    if renderer in ('categorized',) and not values:
        reasons.append(_t('Classi non lette: verificare.'))
    if ordinal and quant >= 3:
        nature, confidence = QUANTITATIVE, 'high'   # ordered classes always win over a generic name
    elif quant >= 2 and quant > qual:
        nature, confidence = QUANTITATIVE, 'high' if quant >= 3 else 'medium'
    elif qual >= 2 and quant == 0:
        nature, confidence = QUALITATIVE, 'high' if qual >= 3 else 'medium'
    elif qual >= 1 and quant == 0 and style_known:
        nature, confidence = QUALITATIVE, 'low'
    else:
        nature, confidence = UNCERTAIN, 'low'
    if nature == UNCERTAIN and not reasons:
        reasons.append(_t('Nessun indizio affidabile dal nome, dai campi o dai valori.'))
    return {'nature': nature, 'confidence': confidence, 'reasons': reasons, 'ordinal': ordinal,
            'source': 'rules'}


def merge_with_llm(rule_verdict, llm_verdict):
    """The LLM may only add caution: qualitative/uncertain -> quantitative."""
    out = dict(rule_verdict)
    if not llm_verdict:
        return out
    if llm_verdict.get('nature') == QUANTITATIVE and rule_verdict['nature'] != QUANTITATIVE:
        out['nature'] = QUANTITATIVE if rule_verdict['nature'] == UNCERTAIN else UNCERTAIN
        out['reasons'] = list(rule_verdict['reasons']) + [
            _t('AI locale: possibile grandezza misurata ({r}).').format(r=llm_verdict.get('reason', '')[:140])]
        out['source'] = 'rules+local_llm'
    elif llm_verdict.get('nature') == QUALITATIVE and rule_verdict['nature'] == UNCERTAIN:
        # never upgrade to qualitative: the user still has to confirm
        out['reasons'] = list(rule_verdict['reasons']) + [
            _t('AI locale: probabilmente qualitativo ({r}). Conferma richiesta.').format(r=llm_verdict.get('reason', '')[:140])]
        out['source'] = 'rules+local_llm'
    return out


def llm_prompt(descriptor):
    d = descriptor or {}
    sample = [str(v)[:40] for v in (d.get('values') or [])[:20]]
    return ('Layer name: ' + str(d.get('name', ''))[:120] + '\n' +
            'Classification field: ' + str(d.get('class_field', ''))[:60] + '\n' +
            'Other fields: ' + ', '.join(str(f)[:30] for f in (d.get('fields') or [])[:25]) + '\n' +
            'Sample class values: ' + ', '.join(sample))


def classify_with_local_llm(descriptor, *, model='llama3.2:3b', timeout=8, post=None):
    """Ask a local Ollama model whether colours encode a measured value.

    Loopback only; only layer/field names and up to 20 class values are sent.
    ``post`` is the HTTP transport (qgis_http.post_json inside QGIS).
    Returns {'nature', 'reason'} or raises on any connection problem.
    """
    if post is None:
        raise RuntimeError('No HTTP transport: call through the QGIS plugin.')
    if not model or len(model) > 70 or not all(c.isalnum() or c in '.-:_/' for c in model):
        raise ValueError('Invalid local model name.')
    schema = {'type': 'object', 'properties': {
        'nature': {'type': 'string', 'enum': [QUALITATIVE, QUANTITATIVE, UNCERTAIN]},
        'reason': {'type': 'string'}}, 'required': ['nature', 'reason'], 'additionalProperties': False}
    prompt = ('You review a GIS polygon layer before its colours are reassigned so that neighbours differ. '
              'Answer "quantitative" if colours may encode a measured or ordered value (risk, hazard, '
              'temperature, concentration, density, classes like R1-R4 or high/medium/low). Answer '
              '"qualitative" only for nominal areas (neighbourhoods, parcels, municipalities, zones). '
              'If unsure answer "uncertain". Respond only JSON.\n' + llm_prompt(descriptor))
    payload = post('http://127.0.0.1:11434/api/generate',
                   {'model': model, 'stream': False, 'format': schema, 'prompt': prompt}, timeout)
    answer = json.loads(payload.get('response', '{}'))
    nature = answer.get('nature')
    if nature not in (QUALITATIVE, QUANTITATIVE, UNCERTAIN):
        nature = UNCERTAIN
    return {'nature': nature, 'reason': str(answer.get('reason', ''))[:240]}


def explain(verdict):
    head = {QUALITATIVE: _t('Mappa qualitativa: adatta alla colorazione delle aree confinanti.'),
            QUANTITATIVE: _t('Mappa quantitativa o ordinata: i colori rappresentano valori e non vengono sostituiti.'),
            UNCERTAIN: _t('Natura dei dati incerta: conferma che le aree non rappresentano valori.')}[verdict['nature']]
    return head + (' ' + ' '.join(verdict['reasons'][:3]) if verdict['reasons'] else '')
