"""Evidence-linked, conservative cartographic accessibility preflight.

This is NOT a certification. WCAG criteria apply in their respective web / ICT
contexts and cannot be extrapolated to all printed GIS maps. Unknown spatial
adjacency, labels and alternative encodings are reported as REVIEW, never PASS.
"""
from __future__ import annotations

from datetime import datetime, timezone
from itertools import combinations
from html import escape
import json
from .matching import clean_hex, contrast_ratio, distance

REFERENCES = (
    {'id': 'WCAG-1.4.1', 'title': 'WCAG 2.2 - Use of Color', 'url': 'https://www.w3.org/TR/WCAG22/#use-of-color',
     'scope': 'Web content; principle can inform map design.'},
    {'id': 'WCAG-1.4.3', 'title': 'WCAG 2.2 - Contrast (Minimum)', 'url': 'https://www.w3.org/TR/WCAG22/#contrast-minimum',
     'scope': 'Text with applicable exceptions.'},
    {'id': 'WCAG-1.4.11', 'title': 'WCAG 2.2 - Non-text Contrast', 'url': 'https://www.w3.org/TR/WCAG22/#non-text-contrast',
     'scope': 'Essential graphical objects in web/ICT content, with exceptions.'},
    {'id': 'GOVUK-MAPS', 'title': 'GOV.UK - Map accessibility', 'url': 'https://brand.design-system.service.gov.uk/data/maps/',
     'scope': 'Public-service cartographic design guidance.'},
    {'id': 'AGID', 'title': 'AgID - Linee guida accessibilita strumenti informatici',
     'url': 'https://www.agid.gov.it/it/linee-guida',
     'scope': 'Italian digital accessibility regulatory context; depends on product and publication.'},
    {'id': 'EN301549', 'title': 'EN 301 549 - Accessibility requirements for ICT',
     'url': 'https://www.etsi.org/deliver/etsi_en/301500_301599/301549/',
     'scope': 'ICT requirements; relevant clauses depend on web/software/document.'},
)


def _t(template, **params):
    """A text as (Italian template, parameters): the UI translates the template."""
    return template, params


def _finding(code, status, title, explanation, *, criterion='GOVUK-MAPS', ratio=None,
             threshold=None, recommendation=None):
    title_tpl, title_args = title if isinstance(title, tuple) else (title, {})
    expl_tpl, expl_args = explanation if isinstance(explanation, tuple) else (explanation, {})
    return {'code': code, 'status': status, 'title': title_tpl.format(**title_args),
            'explanation': expl_tpl.format(**expl_args),
            'title_tpl': title_tpl, 'title_args': title_args,
            'explanation_tpl': expl_tpl, 'explanation_args': expl_args, 'criterion': criterion,
            'ratio': round(ratio, 3) if ratio is not None else None,
            'threshold': threshold, 'recommendation': recommendation}


def _simulated_rgb(color, deficiency):
    """Approximate full-deficiency display for triage, NOT a clinical simulation.

    Linear sRGB transformation matrices adapted from established color-vision
    deficiency approximations; uses relative threshold only as a heuristic.
    """
    from .matching import _rgb, _to_linear, _to_srgb
    matrices = {
        'protan': ((.152286, 1.052583, -.204868), (.114503, .786281, .099216), (-.003882, -.048116, 1.051998)),
        'deutan': ((.367322, .860646, -.227968), (.280085, .672501, .047413), (-.011820, .042940, .968881)),
        'tritan': ((1.255528, -.076749, -.178779), (-.078411, .930809, .147602), (.004733, .691367, .303900)),
    }
    linear = tuple(_to_linear(v) for v in _rgb(clean_hex(color)))
    values = [max(0., min(1., sum(a * b for a, b in zip(row, linear)))) for row in matrices[deficiency]]
    return '#' + ''.join(f'{max(0, min(255, round(_to_srgb(v)*255))):02X}' for v in values)


def audit_palette(colors: dict, *, background=None, essential_roles=('water',),
                  small_text=None, large_text=None, redundant_encoding=None,
                  text_alternative=None, layer_geometry=None, context='web_map',
                  outlines=None, adjacent_pairs=None):
    """Evaluate known HEX/role relationships, always noting applicability limits.

    `essential_roles` declares features actually needed to interpret the map.
    Pass None or [] for no individually assessed essential objects. `None`
    in redundancy or text alternatives means NOT INSPECTED (not an automatic fail).

    ``outlines`` maps role -> outline HEX: a boundary >= 3:1 against the
    background satisfies the non-text contrast check for that area even when
    the fill itself is pale (WCAG 1.4.11 concerns the object's boundary).
    ``adjacent_pairs`` is an iterable of (role_a, role_b) that really touch
    on the map (e.g. from the QGIS adjacency analysis). When given, colour
    separability is checked only on those pairs, with worst-case CVD vision.
    """
    if not isinstance(colors, dict) or not colors:
        raise ValueError('Provide non-empty color role -> HEX mapping.')
    roles = {str(role): clean_hex(hex_code) for role, hex_code in colors.items()}
    bg = clean_hex(background or roles.get('background') or '#FFFFFF')
    outlines = {str(k): clean_hex(v) for k, v in (outlines or {}).items()}
    checks = []
    for role in essential_roles:
        if role not in roles:
            checks.append(_finding('essential_missing_' + str(role), 'review',
                _t('Ruolo {role}: colore non indicato', role=role), 'Impossibile valutare l’oggetto grafico.',
                criterion='WCAG-1.4.11'))
            continue
        ratio = contrast_ratio(roles[role], bg)
        status = 'pass' if ratio >= 3.0 else 'warning'
        outline = outlines.get(role)
        if status == 'warning' and outline:
            o_bg = contrast_ratio(outline, bg)
            o_fill = contrast_ratio(outline, roles[role])
            if o_bg >= 3.0 and o_fill >= 3.0:
                checks.append(_finding(f'essential_{role}_outline', 'pass',
                    _t('{role}: contorno leggibile', role=role),
                    _t('Riempimento tenue ({ratio}:1) ma contorno {outline} a {o_bg}:1 sullo sfondo e '
                       '{o_fill}:1 sul riempimento. Verificare lo spessore sul rendering reale.',
                       ratio=f'{ratio:.2f}', outline=outline, o_bg=f'{o_bg:.2f}', o_fill=f'{o_fill:.2f}'),
                    criterion='WCAG-1.4.11', ratio=min(o_bg, o_fill), threshold=3.0))
                continue
        checks.append(_finding(f'essential_{role}_background', status,
            _t('{role}: contrasto con lo sfondo', role=role),
            'Rapporto calcolato su HEX, non su pixel renderizzati; la rilevanza dello '
            'stacco dipende dall’uso effettivo del layer e dalle adiacenze.',
            criterion='WCAG-1.4.11', ratio=ratio, threshold=3.0,
            recommendation=('Aggiungere un contorno scuro, aumentare contrasto o spessore; ricontrollare sul rendering reale.'
                            if status == 'warning' else None)))
    for label, h in (small_text or {}).items():
        ratio = contrast_ratio(h, bg)
        checks.append(_finding(f'text_{label}', 'pass' if ratio >= 4.5 else 'warning',
            _t('Testo: {label}', label=label), '4,5:1 per testo ordinario, salve eccezioni WCAG.',
            criterion='WCAG-1.4.3', ratio=ratio, threshold=4.5,
            recommendation=None if ratio >= 4.5 else 'Usa etichette con maggiore contrasto.'))
    for label, h in (large_text or {}).items():
        ratio = contrast_ratio(h, bg)
        checks.append(_finding(f'large_text_{label}', 'pass' if ratio >= 3 else 'warning',
            _t('Testo grande: {label}', label=label), '3:1 per testo grande, salve eccezioni WCAG.',
            criterion='WCAG-1.4.3', ratio=ratio, threshold=3))
    if redundant_encoding is True:
        checks.append(_finding('redundancy','pass','Codifica alternativa dichiarata',
            'Pattern, simboli, etichette o altre codifiche sono dichiarati; verifica il rendering.',
            criterion='WCAG-1.4.1'))
    elif redundant_encoding is False:
        checks.append(_finding('redundancy','warning','Informazione affidata al solo colore',
            'Una categorizzazione cromatica essenziale richiede altre codifiche.',
            criterion='WCAG-1.4.1', recommendation='Aggiungere etichette, pattern o simboli.'))
    else:
        checks.append(_finding('redundancy','review','Codifica alternativa da verificare',
            'Il file della palette non può dimostrare la presenza di etichette o pattern.',
            criterion='WCAG-1.4.1'))
    if text_alternative is True:
        status = 'pass'; msg = 'Una descrizione o tabella accessibile è stata dichiarata.'
    elif text_alternative is False:
        status = 'warning'; msg = 'Inserire una descrizione testuale o un’alternativa tabellare.'
    else:
        status = 'review'; msg = 'Non sappiamo se la mappa pubblicata includerà testo alternativo o dati tabellari.'
    checks.append(_finding('text_alternative',status,'Alternativa testuale',msg,criterion='GOVUK-MAPS'))
    pairs = [(r, c) for r, c in roles.items() if r not in ('background','roads')]
    if adjacent_pairs is not None:
        from .adjacency import audit_pairs
        edges = {tuple(p[:2]): (p[2] if len(p) > 2 else 1.0) for p in adjacent_pairs}
        rows = audit_pairs(roles, edges)
        for row in rows:
            if row['status'] == 'ok':
                continue
            checks.append(_finding(f"adjacent_{row['a']}_{row['b']}",
                'warning' if row['status'] == 'critical' else 'review',
                _t('{a} / {b}: confinanti poco distinguibili', a=row['a'], b=row['b']),
                _t('Distanza Oklab peggiore {d} ({vision}); le due aree si toccano davvero sulla mappa.',
                   d=f"{row['worst_distance']:.3f}", vision=row['worst_vision']),
                criterion='WCAG-1.4.1',
                recommendation='Separare in luminosità, aggiungere un contorno o usare la colorazione per adiacenza.'))
        checks.append(_finding('adjacency_scope', 'pass' if all(r['status'] == 'ok' for r in rows) else 'review',
            'Separabilità valutata sulle adiacenze reali',
            _t('{n} coppie confinanti analizzate; le coppie che non si toccano sono ignorate.', n=len(rows)),
            criterion='GOVUK-MAPS'))
        pairs = []
    for (r1,c1),(r2,c2) in combinations(pairs,2):
        if distance(c1,c2) < .045:
            checks.append(_finding(f'similar_{r1}_{r2}', 'review', _t('{a} / {b}: colori vicini', a=r1, b=r2),
                'Distanza Oklab bassa: valutare la separabilità cartografica.',
                criterion='GOVUK-MAPS', recommendation='Valuta contorni, variazione di luminosità e texture.'))
    # CVD is a TRIAGE heuristic, not a normative threshold or medically validated simulation.
    for deficiency in ('protan', 'deutan', 'tritan'):
        for (r1, c1), (r2, c2) in combinations(pairs, 2):  # empty when adjacency is known
            if distance(_simulated_rgb(c1, deficiency), _simulated_rgb(c2, deficiency)) < .036:
                checks.append(_finding(f'cvd_{deficiency}_{r1}_{r2}', 'review',
                    _t('{a} / {b}: possibile confusione ({vision})', a=r1, b=r2, vision=deficiency),
                    'Simulazione cromatica approssimata, da verificare con persone e strumenti appropriati.',
                    criterion='GOVUK-MAPS'))
    counts = {s: sum(x['status'] == s for x in checks) for s in ('pass','warning','review')}
    return {
        'schema': 'envirostyle.accessibility.v1',
        'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'context': context,
        'background': bg,
        'roles': roles,
        'outlines': outlines,
        'adjacency_based': adjacent_pairs is not None,
        'layer_geometry': layer_geometry,
        'checks': checks,
        'summary': counts,
        'conclusion': 'PRELIMINARY_ONLY',
        'disclaimer': ('Controllo preliminare basato su HEX e metadati dichiarati; non certifica '
            'conformita WCAG, AgID, EN 301 549, accessibilita della mappa finale o rispetto '
            'di eventuali norme specifiche dell’ente. Controllare rendering, adiacenze, '
            'etichette, scale, legende e alternative testuali.'),
        'references': list(REFERENCES),
    }


def report_markdown(report):
    lines = ['# EnviroStyle - Map Accessibility Passport', '',
             f"**Result:** {report['conclusion']} - not a certification", '',
             f"**Context:** {report['context']}  |  **Background:** {report['background']}", '',
             '## Checks', '']
    for item in report['checks']:
        ratio = f" | contrast {item['ratio']:.2f}:1 (target {item['threshold']}:1)" if item['ratio'] is not None else ''
        lines.append(f"- **{item['status'].upper()}** - {item['title']} [{item['criterion']}]{ratio}. {item['explanation']}")
        if item['recommendation']:
            lines.append(f"  - Suggested action: {item['recommendation']}")
    lines += ['', '## Limitations', report['disclaimer'], '', '## Public references']
    lines += [f"- [{r['id']}]({r['url']}) - {r['scope']}" for r in report['references']]
    return '\n'.join(lines) + '\n'


def report_html(report):
    items = []
    for c in report['checks']:
        ratio = f" ({c['ratio']:.2f}:1 / {c['threshold']}:1)" if c['ratio'] is not None else ''
        items.append(f"<li><strong>{escape(c['status'].upper())}: {escape(c['title'])}</strong>" +
                     escape(ratio) + f"<p>{escape(c['explanation'])}</p></li>")
    refs = ''.join(f'<li><a href="{escape(x["url"],quote=True)}">{escape(x["title"])}</a></li>' for x in report['references'])
    swatches = ''.join(f'<span title="{escape(k)} {escape(v)}" style="background:{escape(v)};display:inline-block;width:90px;height:40px;margin:4px;border:1px solid #444"></span>' for k,v in report['roles'].items())
    return ('<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width, initial-scale=1"><title>EnviroStyle Accessibility Passport</title>'
        '<style>body{font:17px/1.6 system-ui,Arial,sans-serif;max-width:860px;margin:45px auto;padding:0 24px;color:#142c35}'
        'h1,h2{line-height:1.2}li{margin:12px 0}a{color:#145779}strong{font-weight:700}</style></head><body>'
        '<h1>Map Accessibility Passport</h1><p><strong>Preliminary assessment — NOT a certification.</strong></p>'
        f'<p>Context: {escape(report["context"])} | Background: {escape(report["background"])}</p>'
        f'<div aria-label="Palette swatches">{swatches}</div><h2>Findings</h2><ol>{"".join(items)}</ol>'
        f'<h2>Limits</h2><p>{escape(report["disclaimer"])}</p><h2>References</h2><ul>{refs}</ul></body></html>')


def export_report(report, path):
    from pathlib import Path
    p = Path(path)
    if p.suffix.lower() == '.json':
        p.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    elif p.suffix.lower() == '.html':
        p.write_text(report_html(report), encoding='utf-8')
    elif p.suffix.lower() == '.md':
        p.write_text(report_markdown(report), encoding='utf-8')
    else:
        raise ValueError('Supported exports: .json, .html, .md')
    return p


def enhance_essential_contrast(colors: dict, *, background=None, essential_roles=('water','roads'), locked=None,
                               minimum=3.0):
    """Optional legibility variant, contrast-target heuristic, never certification.

    If a role is locked, its HEX is never changed; a warning recommends an
    outline/halo or another redundant encoding instead.
    """
    from .matching import to_oklch, _make_oklch
    result = {k: clean_hex(v) for k,v in colors.items()}
    bg = clean_hex(background or result.get('background') or '#FFFFFF')
    locked = set(locked or ())
    warnings=[]
    modifications=[]
    for key in essential_roles:
        if key not in result:
            continue
        original = result[key]
        if contrast_ratio(original,bg) >= minimum:
            continue
        if key in locked:
            warnings.append(f'{key}: HEX bloccato; aggiungi contorno o halo leggibile.')
            continue
        l,c,h = to_oklch(original)
        # choose direction that can achieve contrast without hue shift
        darken = contrast_ratio('#000000',bg) >= contrast_ratio('#FFFFFF',bg)
        candidate=original
        for i in range(1,101):
            ll = l + (-1 if darken else 1) * (i/100)
            if not (0 < ll < 1):
                continue
            attempt=_make_oklch(ll,c,h)
            if contrast_ratio(attempt,bg) >= minimum + .05:
                candidate=attempt
                break
        if candidate == original:
            warnings.append(f'{key}: impossibile migliorare il contrasto entro il gamut sRGB.')
        else:
            result[key]=candidate
            modifications.append({'role':key,'before':original,'after':candidate,
                'contrast_before':round(contrast_ratio(original,bg),2),
                'contrast_after':round(contrast_ratio(candidate,bg),2)})
    return {'colors':result,'changes':modifications,'warnings':warnings,
            'note':'Variante di contrasto colore; non certifica leggibilita del rendering finale.'}
