"""Pure-Python, explainable map-design heuristics.

Input contains explicit metadata collected by a host (e.g. PyQGIS). The engine
never accesses data providers, rewrites data, enforces legal thresholds or claims
to validate a scientific map. Returns suggestions, not autonomous edits.
"""

from __future__ import annotations
from .matching import clean_hex, contrast_ratio, distance


def _result(level, code, layer_id, title, explanation, fix=None, other=None, color=None):
    return {'level': level, 'code': code, 'layer_id': layer_id,
            'title': title, 'explanation': explanation, 'fix': fix,
            'color': color, 'other': other}    # the colour seen, and the one it is mistaken for (or the background)


def diagnose_layers(layers, background='#F4F7F8'):
    """Inspect simple structured layer descriptions without any QGIS imports.

    layers: [{id,name,role,geometry,color,category_count,crs_valid,visible}]
    The contrast threshold is only a cartographic heuristic; WCAG 3:1 is not
    automatically a certification of a geographic visualization.
    """
    bg = clean_hex(background)
    findings = []
    seen = []
    for layer in layers:
        if not layer.get('visible', True):
            continue
        lid = str(layer.get('id', ''))
        name = str(layer.get('name', 'unnamed'))
        role = layer.get('role')
        geom = layer.get('geometry')
        raw = layer.get('color')
        if layer.get('crs_valid') is False:
            findings.append(_result('warning','missing_crs',lid,
                f'{name}: CRS mancante o non valido',
                'Controlla il CRS originale: il plugin non puo determinarlo senza informazioni.', None))
        category_count = layer.get('category_count')
        if isinstance(category_count, int) and category_count > 12:
            findings.append(_result('tip','many_categories',lid,
                f'{name}: {category_count} categorie',
                'Valuta raggruppamenti tematici solo se il significato dei dati lo consente.',None))
        if not raw:
            continue
        try:
            color = clean_hex(raw)
        except ValueError:
            continue
        if geom == 'line' and contrast_ratio(color, bg) < 3:
            findings.append(_result('warning','thin_line_contrast',lid,
                f'{name}: contrasto potenzialmente basso',
                'La simbologia lineare ha poco contrasto rispetto allo sfondo. '
                'Verifica a scala di stampa e sul progetto reale.',
                'water_gradient' if role == 'water' else None, bg, color))
        if role in {'water', 'open_space', 'parks', 'base_buildings'}:
            for previous in seen:
                if previous['role'] != role and distance(color, previous['color']) < .060:
                    findings.append(_result('tip','similar_roles',lid,
                        f'{name}: colore simile a {previous["name"]}',
                        'Due categorie territoriali differenti risultano poco distinguibili.',
                        'water_gradient' if role == 'water' else None, previous['color'], color))
                    break
            seen.append({'role': role,'color': color,'name': name})
    if not findings:
        findings.append(_result('info','no_issues','',
            'Nessun problema rilevato dai controlli disponibili',
            'Sono controlli euristici limitati: non sostituiscono una revisione cartografica.',None))
    return findings
