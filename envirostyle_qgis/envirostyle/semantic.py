"""Offline, explainable text/HEX-to-cartographic-design planning."""
from __future__ import annotations
import re
from .core import detect_role, normalize
from .matching import clean_hex, match_palettes
from .vocabulary import list_design_palettes
from .accessibility import audit_palette

_HEX_SEARCH = re.compile(r'(?<![A-Fa-f0-9])#?[A-Fa-f0-9]{6}(?![A-Fa-f0-9])')
_KEYWORDS = (
    ('temperature_anomaly',('anomalia temperatura','anomalia termica','temperature anomaly','thermal anomaly','heat anomaly','isola di calore','urban heat island','uhi')),
    ('temperature',('temperatura','temperature','lst','heat','calore')),
    ('pollution',('contaminazione','inquinamento','pm2 5','pm25','nitrati','nitrogen','pollution','ozone','ozono')),
    ('vegetation_index',('ndvi','evi','indice vegetazione')),
    ('mobility',('mobilita','traffico','traffic','mobility','trasporto','transit','transport')),
    ('population',('popolazione','densita abitativa','demografia','population','demographic')),
    ('risk',('rischio','hazard','flood risk','alluvione','incendio','wildfire','risk')),
)
_ROLE_SEEDS = {'water':'#337F98','green':'#6F9255','built':'#C28B6B'}


def interpret_prompt(prompt: str, *, locked_hex=None):
    raw = str(prompt or '').strip()
    if len(raw) > 400:
        raise ValueError('Prompt troppo lungo (massimo 400 caratteri).')
    if not raw and not locked_hex:
        raise ValueError('Scrivi una parola o inserisci un colore HEX.')
    match = _HEX_SEARCH.search(raw)
    seed = clean_hex(locked_hex or match.group()) if (locked_hex or match) else None
    clean = _HEX_SEARCH.sub(' ', raw)
    norm = normalize(clean)
    intent = next((name for name, words in _KEYWORDS if any(w in norm for w in words)), None)
    role = detect_role(norm, partial=True)
    if 'residenzial' in norm or 'residential' in norm:
        role = 'residential'
    # The design vocabulary also supports public services and heritage, not
    # only environmental layers; they are contextual symbols, not diagnoses.
    if not role and any(w in norm for w in ('ospedal','hospital','clinica','clinic',
            'scuola','school','universit','cultur','muse','heritage','patrimonio')):
        role = 'civic_institutions'
    if not role:
        if intent == 'vegetation_index': role = 'open_space'
        elif intent == 'mobility': role = 'rail_infrastructure'
        elif intent == 'population': role = 'residential'
    target = 'water' if role == 'water' else ('green' if role in ('open_space','parks','sports_grounds') else 'built')
    if not role and not intent and not seed:
        raise ValueError('Contesto non riconosciuto: usa parole come fiume, parco, edifici, NDVI o temperatura.')
    scientific = intent in {'temperature_anomaly','temperature','pollution','vegetation_index','risk','population'}
    return {
        'prompt': raw, 'intent': intent or role or 'custom_hex', 'role': role,
        'target': target, 'locked_hex': seed,
        'suggested_hex': seed or _ROLE_SEEDS[target],
        'mode': ('diverging' if intent == 'temperature_anomaly' else 'sequential') if scientific else 'basemap_design',
        'scientific': scientific,
        'confidence': 'explicit' if (role or intent) else 'hex_only',
        'explanation': ('Visualizzazione quantitativa: palette proposta solo per esplorazione; '
            'non cambiare soglie, unità, classi o significato scientifico.' if scientific else
            'Stile cartografico orientato al ruolo semantico; verifica leggibilità e base cartografica.'),
    }


def propose_from_prompt(prompt: str, *, locked_hex=None, background='#F4F7F8'):
    plan = interpret_prompt(prompt, locked_hex=locked_hex)
    proposals = []
    for proposal in match_palettes(plan['suggested_hex'], plan['target']):
        p = dict(proposal)
        p['semantic'] = plan
        if plan['scientific']:
            p['warnings'] = list(p['warnings']) + [
                'NON applicare la palette come classificazione scientifica senza validare dati, unità e legenda.']
        p['accessibility'] = audit_palette(p['colors'], background=p['colors']['background'],
             essential_roles=(plan['target'],), context='map_design_preview')
        proposals.append(p)
    return {'semantic': plan, 'proposals': proposals,
            'scientific_scale': scientific_scale_suggestion(plan['intent']) if plan['scientific'] else None}


def recommended_vocabulary(prompt: str, *, limit=6):
    tokens = set(normalize(prompt).split())
    scores = []
    for p in list_design_palettes():
        doc = normalize(' '.join([p.get('name',''), p.get('description',''), p.get('use_case','')]+ p.get('sectors', [])))
        score = len(tokens.intersection(doc.split()))
        if score:
            scores.append((score, p['id'], p))
    scores.sort(key=lambda t:(-t[0], t[1]))
    return [entry for _,_,entry in scores[:limit]]

# Scientific scales are **illustrations** until the user supplies units,
# analytical extent and a defensible classification method. They are never
# automatically applied to a quantitative renderer by EnviroMatch.
_SCIENTIFIC_RAMPS = {
    'temperature_anomaly': ('diverging', ('#2166AC','#92C5DE','#F7F7F7','#F4A582','#B2182B'),
                            'Punto centrale zero SOLO per anomalie realmente riferite a zero.'),
    'temperature': ('sequential', ('#FFF7BC','#FEC44F','#FE9929','#EC7014','#B10026'),
                    'Classi e unita non desumibili dal nome del layer.'),
    'pollution': ('sequential', ('#FEEBE2','#FBB4B9','#F768A1','#C51B8A','#7A0177'),
                  'Nessuna soglia sanitaria o normativa implicita; verificare unita e sostanza.'),
    'vegetation_index': ('sequential', ('#F7FCF5','#C7E9C0','#74C476','#31A354','#006D2C'),
                         'Valida solo per parte positiva, NoData e valori negativi richiedono trattamento esplicito.'),
    'population': ('sequential', ('#F7FBFF','#C6DBEF','#6BAED6','#2171B5','#08306B'),
                   'Classificazione e denominatore devono essere espliciti.'),
    'risk': ('sequential', ('#FFFFCC','#C2E699','#78C679','#31A354','#006837'),
             'Classi di rischio devono essere definite dalle fonti del progetto.'),
}


def scientific_scale_suggestion(intent):
    """Return a conservative, unapplied suggestion for quantitative cartography.

    Never infers class breaks, units, legal thresholds, uncertainty or NoData.
    """
    if intent not in _SCIENTIFIC_RAMPS:
        return None
    method, stops, note = _SCIENTIFIC_RAMPS[intent]
    return {
        'intent': intent, 'method': method, 'hex_stops': list(stops),
        'units': None, 'class_breaks': None, 'no_data_rule': None,
        'requires_expert_validation': True, 'auto_apply_allowed': False,
        'note': note,
    }
