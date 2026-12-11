"""Deterministic GIS context analysis and 3 explainable, accessible design proposals.

No QGIS dependency. No data leaves this function. Unknown contexts are preserved.
Numerical class boundaries and legal thresholds are NEVER generated.
"""
from __future__ import annotations

from datetime import datetime, timezone
from .semantic import interpret_prompt
from .matching import contrast_ratio
from .accessibility import audit_palette, enhance_essential_contrast
from .makeover import makeover_presets
from .core import normalize

SECTOR_HINTS = {
    'water': ('fium', 'fluv', 'river', 'stream', 'water', 'lake', 'canal', 'lagoon',
              'acqua', 'idrografia', 'bacino', 'torrente', 'mare', 'hydrography'),
    'nature': ('forest', 'vegetazione', 'green', 'forestale', 'parco', 'park',
               'flora', 'habitat', 'nature', 'giardino', 'bosco', 'ecologia'),
    'urban': ('urban', 'residenziale', 'citt', 'building', 'edific', 'landuse',
              'land use', 'quartiere', 'zoning', 'housing', 'plan'),
    'transport': ('mobilita', 'traffico', 'traffic', 'road', 'transport',
                  'ferrovia', 'rail', 'bike', 'bus', 'pedon'),
    'public_health': ('ospedal', 'hospital', 'salute', 'health', 'clinic',
                      'malatt', 'disease', 'medic', 'epidem'),
    'hazard': ('rischio', 'risk', 'flood', 'incend', 'wildfire', 'hazard',
               'erosion', 'vulnerab'),
    'climate': ('temperatur', 'heat', 'climat', 'precipit', 'rain', 'lst', 'uhi'),
    'population': ('demograf', 'population', 'abitanti', 'density', 'densita',
                   'reddito', 'income', 'census', 'istat'),
    'heritage': ('heritage', 'patrimonio', 'storico', 'cultur', 'archaeolog', 'turismo'),
}
NUMERIC_HINTS = ('int', 'float', 'double', 'real', 'decimal', 'number', 'numeric')


def _field_spec(raw):
    if isinstance(raw, dict):
        return {'name': str(raw.get('name') or '')[:128],
                'type': str(raw.get('type') or '')[:48]}
    return {'name': str(raw)[:128], 'type': ''}


def analyze_context(layer_descriptors):
    """Describe roles with confidence and warn on unreviewed thematic layers.

    descriptors contain id,name,geometry,renderer,fields,optional units. No
    sample values or arbitrary numeric breaks are required to make proposals.
    """
    outcome=[]
    for layer in layer_descriptors[:150]:
        name = str(layer.get('name') or '')[:200]
        fields = [_field_spec(f) for f in (layer.get('field_specs') or layer.get('fields', ()) )][:100]
        field_names = [f['name'] for f in fields]
        haystack = normalize(name + ' ' + ' '.join(field_names))
        scores = {key: sum(1 for word in words if word in haystack)
                  for key, words in SECTOR_HINTS.items()}
        top = sorted(scores.items(), key=lambda item:(-item[1], item[0]))
        sector = top[0][0] if top and top[0][1] else 'unknown'
        high = len(top)>1 and top[0][1] >= 2 and top[0][1] > top[1][1]
        confidence = 'high' if high else 'medium' if sector != 'unknown' else 'unknown'
        thematic = str(layer.get('renderer') or '') in ('categorized', 'graduated', 'rule-based')
        numeric = thematic and str(layer.get('renderer')) == 'graduated'
        numeric = numeric or any(any(t in f['type'].lower() for t in NUMERIC_HINTS)
                                for f in fields)
        candidates = [k for k,v in top if v and k != sector][:3]
        cautions = []
        if sector == 'unknown':
            cautions.append('Role not established: preserve source symbols until reviewed.')
        if thematic:
            cautions.append('Preserve classification fields, classes, bounds, labels and NoData.')
        if numeric:
            cautions.append('Do not infer units, thresholds or numerical class boundaries.')
        if layer.get('renderer') not in ('single','categorized','graduated'):
            cautions.append('Unsupported or data-defined renderer: use unchanged context.')
        outcome.append({
            'layer_id':str(layer.get('id') or ''), 'name':name,
            'geometry':str(layer.get('geometry') or 'unknown'),
            'sector':sector,'confidence':confidence,'alternatives':candidates,
            'renderer':str(layer.get('renderer') or 'unknown'),
            'thematic':thematic,'numeric':numeric,
            'fields_considered':field_names,'warnings':cautions,
        })
    return {'schema':'envirostyle.context.v1','layers':outcome,
            'sectors':sorted({x['sector'] for x in outcome if x['sector'] != 'unknown'}),
            'unknown_count':sum(x['sector']=='unknown' for x in outcome)}


def _locked_role(semantic):
    return semantic['target'] if semantic['target'] in ('water','green','built') else 'built'


def compose_three(prompt, *, locked_hex=None, background='#F4F7F9',
                  legibility_first=True, project_context=None):
    """One text/HEX entry, 3 proposals, evidence-linked preflight.

    Uses deterministic palettes, not a local model. Local LLM may propose a
    role separately but cannot bypass guards or alter threshold definitions.
    """
    semantic = interpret_prompt(prompt, locked_hex=locked_hex)
    role = _locked_role(semantic)
    seed = semantic['suggested_hex']
    presets = makeover_presets(seed=seed, locked_role=role)
    result=[]
    for i, preset in enumerate(presets):
        p = {**preset, 'colors':dict(preset['colors'])}
        is_locked = semantic['locked_hex'] is not None
        fixed = {'colors':p['colors'],'changes':[],'warnings':[]}
        if legibility_first:
            fixed = enhance_essential_contrast(p['colors'],
                background=p['colors']['background'],
                essential_roles=('water','roads','accent'),
                locked=[role] if is_locked and 'harmony' not in p else ())
        p['colors'] = fixed['colors']
        audit = audit_palette(p['colors'],
            background=p['colors']['background'],
            essential_roles=(role,),
            text_alternative=None,redundant_encoding=None,
            context='design_proposal_not_final_map')
        notes = [semantic['explanation']]
        if is_locked and 'harmony' not in p and contrast_ratio(seed,p['colors']['background']) < 3:
            notes.append('Locked HEX kept exactly; visible outline or alternate encoding needed.')
        if semantic['scientific']:
            notes.append('Quantitative intent: no thresholds, unit conversions or numeric breaks applied.')
        result.append({
            'rank':i+1, 'name':p['name'], 'id':p['id'],
            'colors':p['colors'], 'locked_hex':semantic['locked_hex'],
            'locked_role':role if is_locked else None,
            'changes':fixed['changes'],
            'warnings':p.get('warnings', []) + fixed['warnings'] + notes,
            'accessibility':audit,
            'science_guard': 'manual_validation_required' if semantic['scientific'] else 'cartographic_design',
            **({'swatches': list(p['swatches']), 'harmony': dict(p['harmony'])} if 'harmony' in p else {}),
        })
    return {'schema':'envirostyle.smart_design.v1',
            'generated_utc':datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'prompt':str(prompt), 'semantic':semantic,
            'context':project_context if project_context is not None else {},
            'proposals':result,
            'notice':'Design suggestions, not accessibility certification or scientific classification.'}


def palette_review_decision(proposal, *, scale_checked=False, legend_checked=False,
                            alternatives_checked=False, user_tested=False):
    """Publication preflight gate; never returns automated regulatory compliance."""
    report=proposal['accessibility']
    counted=report['summary']
    missing=[]
    for done,label in ((scale_checked,'test legibility at relevant map scales'),
                       (legend_checked,'inspect final legends and labels'),
                       (alternatives_checked,'provide text/data alternatives and redundant marks'),
                       (user_tested,'test with representative people and assistive technology')):
        if not done:missing.append(label)
    return {'state':'needs_manual_review' if missing or counted['warning'] or counted['review'] else 'preflight_complete_not_certified',
            'warnings':counted['warning'],'reviews':counted['review'],
            'manual_actions':missing,
            'certified':False,
            'note':'Automated palette checks cannot certify a QGIS project or public service.'}
