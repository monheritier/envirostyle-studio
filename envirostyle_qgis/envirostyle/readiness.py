"""Map Readiness Check: one verdict from Map Doctor and data-quality findings.

QGIS-independent. Each item is ready, review or blocking and names the Studio
section that fixes it. It never edits layers; it is a preflight, not a
certification.
"""
from __future__ import annotations

ORDER = ('blocking', 'review', 'ready')
VERDICTS = {
    'blocking': 'Non ancora pronta: correggi i punti bloccanti prima di pubblicare.',
    'review': 'Quasi pronta: rivedi i punti segnalati.',
    'ready': 'Pronta per la pubblicazione, nei limiti dei controlli automatici.',
}


def _item(status, title, section, layer_id='', explanation='', fix=None, code='', other=None, color=None):
    return {'status': status, 'title': title, 'section': section, 'layer_id': layer_id,
            'explanation': explanation, 'fix': fix, 'code': code, 'other': other,
            'color': color}


def readiness_items(doctor_findings, quality_by_layer=()):
    """doctor_findings: diagnose_layers() output (already localised).
    quality_by_layer: [{id, name, missing, invalid, empty}] from quick_quality.
    Returns {'status', 'items', 'counts'}; items are sorted blocking first."""
    items = []
    for f in doctor_findings or ():
        if f.get('code') == 'no_issues':
            continue
        status = 'blocking' if f.get('code') == 'missing_crs' else 'review'
        items.append(_item(status, f['title'], 'colors', f.get('layer_id', ''),
                           f.get('explanation', ''), f.get('fix'), f.get('code', ''), f.get('other'), f.get('color')))
    for q in quality_by_layer or ():
        broken = int(q.get('invalid', 0)) + int(q.get('empty', 0))
        if broken:
            items.append(_item('blocking', ('{name}: {n} geometrie non valide o vuote', {'name': q['name'], 'n': broken}),
                               'quality', q.get('id', '')))
        if q.get('missing'):
            items.append(_item('review', ('{name}: {n} valori mancanti', {'name': q['name'], 'n': q['missing']}),
                               'quality', q.get('id', '')))
    items.sort(key=lambda x: ORDER.index(x['status']))
    counts = {s: sum(x['status'] == s for x in items) for s in ORDER}
    status = 'blocking' if counts['blocking'] else 'review' if counts['review'] else 'ready'
    return {'status': status, 'items': items, 'counts': counts}


def item_title(item, translate=lambda text: text):
    """Titles are plain (already localised) text or a (template, params) pair."""
    title = item['title']
    if isinstance(title, tuple):
        template, params = title
        return translate(template).format(**params)
    return title
