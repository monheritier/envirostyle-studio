"""Project-level colour preflight of actual PREVIEW renderers, not source data.

Renderer colours are samples, not sampled composite pixels. Real backdrop,
translucency, labels, overlaps, screen sizes and alt text need human QA.
"""
from __future__ import annotations
from html import escape
import json
from pathlib import Path
from .envirostyle.accessibility import audit_palette, REFERENCES
from .envirostyle.core import detect_role
from .envirostyle.matching import contrast_ratio


def _get_symbols(renderer):
    if renderer is None: return []
    # categories()/ranges() return temporary copies: clone the symbols, or
    # they would dangle once the temporaries are garbage collected (crash).
    def own(symbol):
        return symbol.clone() if symbol is not None else None
    if hasattr(renderer,'categories'):
        items = renderer.categories()
        return [(str(i.label()), own(i.symbol())) for i in items]
    if hasattr(renderer,'ranges'):
        items = renderer.ranges()
        return [(str(i.label()), own(i.symbol())) for i in items]
    if hasattr(renderer,'symbol'):
        return [('Layer', own(renderer.symbol()))]
    return []


def _outline_of(symbol):
    """Colour of a trailing boundary line added to a fill symbol, if any."""
    try:
        if symbol.symbolLayerCount() > 1:
            last = symbol.symbolLayer(symbol.symbolLayerCount() - 1)
            if last.layerType() == 'SimpleLine':
                return last.color().name().upper()
    except (AttributeError, RuntimeError):
        pass
    return None


def _category_pairs(clone, keys_by_value):
    """Real adjacency between classes of a categorised polygon clone."""
    try:
        from .adjacency_qgis import category_adjacency
        edges = category_adjacency(clone, max_features=15000)
    except (ValueError, RuntimeError, ImportError):
        return None
    return [(keys_by_value[a], keys_by_value[b], w) for (a, b), w in edges.items()
            if a in keys_by_value and b in keys_by_value]


ROLE_FAMILY = {'water': 'water', 'parks': 'green', 'open_space': 'green', 'sports_grounds': 'green',
               'base_buildings': 'built', 'residential': 'built', 'industrial': 'built',
               'commercial': 'built', 'site': 'accent'}


def map_adjacency(bundle):
    """Which preset roles really touch across the previewed layers."""
    from .adjacency_qgis import role_adjacency
    from .envirostyle.adjacency import audit_pairs, summary
    by_role = {}
    for lid, (source, clone) in bundle.styled.items():
        role = ROLE_FAMILY.get(detect_role(source.name(), partial=True))
        if role:
            by_role.setdefault(role, []).append(clone)
    colors = {k: v for k, v in bundle.preset.get('colors', {}).items() if k in ('water', 'green', 'built', 'accent')}
    try:
        pairs = role_adjacency(by_role, sample=2000)
    except Exception:
        return None
    rows = audit_pairs(colors, {(a, b): w for a, b, w in pairs})
    return {'pairs': rows, 'summary': summary(rows)}


def audit_bundle(bundle):
    results = []
    background = bundle.preset.get('colors',{}).get('background','#F4F7F9')
    for lid, (source, clone) in bundle.styled.items():
        palette = {'background':background}
        classes = []
        outlines = {}
        keys_by_value = {}
        renderer = clone.renderer()
        values = [str('' if c.value() is None else c.value()) for c in renderer.categories()] \
            if hasattr(renderer, 'categories') else []
        for idx,(label,symbol) in enumerate(_get_symbols(renderer)):
            if symbol is None or not hasattr(symbol, 'color'):
                continue   # rule without symbol: nothing to audit
            color = symbol.color().name().upper()
            key = f'class_{idx+1}'
            if idx < len(values):
                keys_by_value[values[idx]] = key
            outline = _outline_of(symbol)
            if outline:
                outlines[key] = outline
            palette[key] = color
            classes.append({'label':label,'hex':color,'contrast_vs_flat_background':round(contrast_ratio(color,background),3)})
        if len(palette)==1:
            # Raster pseudocolor/paletted legend entries are a *visual sample*.
            # Do not silently omit newly recoloured thematic rasters from Passport.
            try:
                from .raster_adapter import raster_kind
                mode=raster_kind(clone)
                renderer=clone.renderer()
                if mode=='raster_pseudocolor':
                    entries=renderer.shader().rasterShaderFunction().colorRampItemList()
                    chips=[(str(x.label),x.color.name().upper()) for x in entries]
                elif mode=='raster_paletted':
                    chips=[(str(x.label),x.color.name().upper()) for x in renderer.classes()]
                else:
                    chips=[]
                for i,(label,color) in enumerate(chips):
                    palette[f'class_{i+1}']=color
                    classes.append({'label':label,'hex':color,
                        'contrast_vs_flat_background':round(contrast_ratio(color,background),3)})
            except (ImportError,RuntimeError,ValueError,TypeError,AttributeError):
                pass
        if len(palette)==1:
            continue
        from .envirostyle.context_scope import semantic_role
        role = detect_role(source.name(),partial=True) or semantic_role(source.name())
        # Only mark a graphical feature as potentially essential if declared
        # semantic content; unknown layers never receive a fabricated verdict.
        essential = [f'class_{i+1}' for i in range(len(classes))] if role in ('water','site') else ()
        pairs = _category_pairs(clone, keys_by_value) if keys_by_value else None
        report = audit_palette(palette, background=background,essential_roles=essential,
            context='qgis_renderer_color_sample',redundant_encoding=None,text_alternative=None,
            outlines=outlines, adjacent_pairs=pairs)
        results.append({'layer':source.name(), 'layer_id':lid, 'role':role,
            'renderer_type':bundle.styled_types.get(lid),'classes':classes,'assessment':report})
    return {'schema':'envirostyle.qgis_accessibility.v2',
       'preset':bundle.preset.get('name',''), 'background':background,
       'map_adjacency': map_adjacency(bundle),
       'layers':results,'skipped_layers':list(bundle.skipped),
       'references':list(REFERENCES),
       'disclaimer':('Preflight sui colori dei renderer della proposta, non verifica del rendering completo; '
           'non certifica WCAG, AgID o EN 301 549. I colori sono estratti dai simboli ma '
           'non verificano contrasto reale in presenza di texture, trasparenze, basemap, '
           'etichette, adiacenze e dimensioni di stampa. Richiesta validazione manuale e con utenti.')}


_STATUS_COLOURS = (('#2E7D4F', ('pass', 'ok')), ('#B3261E', ('warning', 'critical')), ('#9A6700', ('review',)))


def _status_label(status):
    from .i18n import tr
    labels = ((('pass',), 'Superato'), (('ok',), 'OK'), (('warning',), 'Attenzione'),
              (('critical',), 'Critico'), (('review',), 'Da verificare'))
    key = str(status).lower()
    return next((tr(text) for names, text in labels if key in names), str(status).upper())


_ROLE_NAMES = {
    'water': 'Acque', 'open_space': 'Aree verdi', 'green': 'Verde', 'parks': 'Parchi',
    'sports_grounds': 'Impianti sportivi', 'rail_infrastructure': 'Ferrovie', 'roads': 'Strade',
    'base_buildings': 'Edifici', 'built': 'Edificato', 'residential': 'Residenziale',
    'residential_light': 'Residenziale', 'residential_low': 'Residenziale', 'residential_mid': 'Residenziale',
    'high_density_mixed': 'Uso misto', 'commercial': 'Commerciale', 'office_commercial': 'Uffici e commercio',
    'commercial_public': 'Commercio e servizi', 'civic_education': 'Scuole', 'civic_institutions': 'Istituzioni',
    'industrial': 'Industriale', 'site': 'Area studio', 'accent': 'Accento', 'background': 'Sfondo',
}


def _role_label(role):
    """A role as people say it, in the interface language ('rail_infrastructure' -> 'Railways')."""
    from .i18n import tr
    if not role:
        return tr('non riconosciuto')
    name = _ROLE_NAMES.get(str(role))
    return tr(name) if name else str(role).replace('_', ' ')


def _vision_label(vision):
    from .i18n import tr
    return tr('visione tipica') if vision == 'normal' else str(vision)


def _check_text(check, kind):
    """Title or explanation of a check in the interface language."""
    from .i18n import tr
    template = check.get(kind + '_tpl')
    if template:
        args = dict(check.get(kind + '_args') or {})
        if 'vision' in args:
            args['vision'] = _vision_label(args['vision'])
        try:
            return tr(template).format(**args)
        except (KeyError, IndexError, ValueError):
            return template.format(**args)
    return tr(check[kind])


def _texts(report):
    """Every fixed text of the Passport, translated once."""
    from .i18n import tr
    adj = report.get('map_adjacency') or {}
    return {
        'title': tr('Accessibility Passport'),
        'subtitle': tr('Controllo preliminare dei soli colori. Non è una certificazione.'),
        'summary': tr('Palette: {p} · layer verificati: {n} · esclusi: {s}').format(
            p=report['preset'], n=len(report['layers']), s=len(report['skipped_layers'])),
        'adjacency': tr('Adiacenze tra layer'),
        'adjacency_intro': tr('Solo i ruoli che si toccano o si sovrappongono sulla mappa; distanza Oklab nel caso '
                              'peggiore tra visione tipica, protan, deutan, tritan.'),
        'no_adjacency': tr('Nessuna coppia di ruoli confinanti rilevata.'),
        'pairs': adj.get('pairs') or [],
        'result': tr('Esito'), 'pair': tr('Coppia'), 'distance': tr('Distanza'),
        'check': tr('Controllo'), 'rationale': tr('Motivazione'),
        'role': tr('Ruolo: {role} · renderer: {renderer}'),
        'limits': tr('Limiti'), 'disclaimer': tr(report['disclaimer']),
        'references': tr('Riferimenti pubblici'),
    }


def project_html(report):
    from .i18n import active_language
    t = _texts(report)
    li = []
    for entry in report['layers']:
        swatches = ''.join(f'<span class="swatch" style="background:{escape(c["hex"])}" title="{escape(c["label"])}: {escape(c["hex"])}"></span>' for c in entry['classes'])
        rows = ''.join(f'<tr><th>{escape(_status_label(x["status"]))}</th><td>{escape(_check_text(x, "title"))}</td>'
                       f'<td>{escape(_check_text(x, "explanation"))}</td></tr>' for x in entry['assessment']['checks'])
        role = t['role'].format(role=_role_label(entry['role']), renderer=entry['renderer_type'] or '—')
        li.append(f'<section><h2>{escape(entry["layer"])}</h2><p>{escape(role)}</p><div>{swatches}</div><table><thead><tr>'
                  f'<th>{escape(t["result"])}</th><th>{escape(t["check"])}</th><th>{escape(t["rationale"])}</th></tr></thead>'
                  f'<tbody>{rows}</tbody></table></section>')
    refs=''.join(f'<li><a href="{escape(r["url"],quote=True)}">{escape(r["title"])}</a></li>' for r in report['references'])
    return (f'<!doctype html><html lang="{escape(active_language())}"><head><meta charset="utf-8"><meta name="viewport" '
        f'content="width=device-width, initial-scale=1"><title>EnviroStyle {escape(t["title"])}</title>'
        '<style>body{font:16px/1.5 system-ui,sans-serif;max-width:980px;margin:40px auto;padding:0 24px;color:#21353b}'
        'a{color:#24667f}h1{font-size:2rem}section{border-top:1px solid #d5dddf;padding:20px 0}'
        'table{border-collapse:collapse;width:100%;margin:16px 0}td,th{padding:9px 12px;border-bottom:1px solid #dbe3e5;text-align:left;vertical-align:top}'
        '.swatch{display:inline-block;width:54px;height:40px;border:1px solid #667;margin:3px}p{max-width:85ch}</style></head><body>'
        f'<h1>{escape(t["title"])}</h1><p><strong>{escape(t["subtitle"])}</strong></p><p>{escape(t["summary"])}</p>'
        + _adjacency_html(t) + ''.join(li) + f'<h2>{escape(t["limits"])}</h2><p>{escape(t["disclaimer"])}</p>'
        f'<h2>{escape(t["references"])}</h2><ul>{refs}</ul></body></html>')


def _adjacency_html(t):
    if not t['pairs']:
        return f'<section><h2>{escape(t["adjacency"])}</h2><p>{escape(t["no_adjacency"])}</p></section>'
    rows = ''.join(f'<tr><th>{escape(_status_label(r["status"]))}</th><td>{escape(_role_label(r["a"]))} / {escape(_role_label(r["b"]))}</td>'
                   f'<td>{r["worst_distance"]:.3f} ({escape(_vision_label(r["worst_vision"]))})</td></tr>' for r in t['pairs'])
    return (f'<section><h2>{escape(t["adjacency"])}</h2><p>{escape(t["adjacency_intro"])}</p>'
            f'<table><thead><tr><th>{escape(t["result"])}</th><th>{escape(t["pair"])}</th><th>{escape(t["distance"])}</th>'
            f'</tr></thead><tbody>{rows}</tbody></table></section>')


def _status_cell(status):
    colour = next((c for c, names in _STATUS_COLOURS if str(status).lower() in names), '#4A5A60')
    return f'<td width="90" nowrap><b><font color="{colour}">{escape(_status_label(status))}</font></b></td>'


def print_html(report):
    """The Passport as HTML that QTextDocument lays out well on paper:
    tables instead of CSS boxes, colour cells instead of inline-block swatches."""
    t = _texts(report)
    table = ('<table width="100%" cellspacing="0" cellpadding="4" border="0" '
             'style="border-collapse:collapse;margin-top:6px;margin-bottom:10px">')
    head = '<tr bgcolor="#E8EEF0"><th align="left">{}</th><th align="left">{}</th><th align="left">{}</th></tr>'
    parts = [f'<h1 style="color:#21353b">{escape(t["title"])}</h1>',
             f'<p><b>{escape(t["subtitle"])}</b></p>', f'<p>{escape(t["summary"])}</p>',
             f'<h2>{escape(t["adjacency"])}</h2>']
    if t['pairs']:
        parts.append(f'<p>{escape(t["adjacency_intro"])}</p>')
        rows = ''.join(f'<tr>{_status_cell(r["status"])}<td>{escape(_role_label(r["a"]))} / {escape(_role_label(r["b"]))}</td>'
                       f'<td>{r["worst_distance"]:.3f} ({escape(_vision_label(r["worst_vision"]))})</td></tr>'
                       for r in t['pairs'])
        parts.append(table + head.format(escape(t['result']), escape(t['pair']), escape(t['distance'])) + rows + '</table>')
    else:
        parts.append(f'<p>{escape(t["no_adjacency"])}</p>')
    for entry in report['layers']:
        role = t['role'].format(role=_role_label(entry['role']), renderer=entry['renderer_type'] or '—')
        parts.append(f'<h2>{escape(entry["layer"])}</h2><p>{escape(role)}</p>')
        if entry['classes']:
            chips = ''.join(f'<tr><td width="34" bgcolor="{escape(c["hex"])}">&nbsp;</td>'
                            f'<td>{escape(str(c["label"]))}</td><td width="80" nowrap>{escape(c["hex"])}</td></tr>'
                            for c in entry['classes'])
            parts.append('<table cellspacing="2" cellpadding="3" border="0">' + chips + '</table>')
        rows = ''.join(f'<tr>{_status_cell(x["status"])}<td>{escape(_check_text(x, "title"))}</td>'
                       f'<td>{escape(_check_text(x, "explanation"))}</td></tr>' for x in entry['assessment']['checks'])
        parts.append(table + head.format(escape(t['result']), escape(t['check']), escape(t['rationale'])) + rows + '</table>')
    parts.append(f'<h2>{escape(t["limits"])}</h2><p>{escape(t["disclaimer"])}</p><h2>{escape(t["references"])}</h2><ul>')
    parts.extend(f'<li>{escape(r["title"])} &mdash; {escape(r["url"])}</li>' for r in report['references'])
    parts.append('</ul>')
    return ('<html><body style="font-size:9pt;color:#21353b">'
            + ''.join(parts) + '</body></html>')


def passport_document(html):
    from qgis.PyQt.QtGui import QFont, QTextDocument
    doc = QTextDocument()
    font = QFont('Arial' if QFont('Arial').exactMatch() else QFont().family(), 9)
    doc.setDefaultFont(font)
    doc.setHtml(html)
    return doc


def write_pdf(html, filename):
    """A4 PDF from print-friendly HTML (QTextDocument, Qt5 and Qt6)."""
    from qgis.PyQt.QtCore import QMarginsF
    from qgis.PyQt.QtGui import QPageLayout, QPageSize, QPdfWriter
    writer = QPdfWriter(str(filename))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)
    writer.setTitle('EnviroStyle Accessibility Passport')
    writer.setCreator('EnviroStyle Studio')
    doc = passport_document(html)
    print_document = getattr(doc, 'print_', None) or getattr(doc, 'print')  # PyQt5 / PyQt6
    print_document(writer)


def export_bundle_report(bundle, filename):
    report=audit_bundle(bundle)
    target=Path(filename)
    suffix=target.suffix.lower()
    if suffix=='.json':
        target.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    elif suffix=='.html':
        target.write_text(project_html(report),encoding='utf-8')
    elif suffix=='.pdf':
        write_pdf(print_html(report), target)
    else:
        raise ValueError('Export report as .pdf, .html or .json.')
    return report
