"""Before/after report of "Migliora la mia mappa": one account of decisions and outcomes (pure Python).

It does not run checks of its own. It compares the checks that already exist,
taken before and after Apply:

* the Map Readiness Check, which looks at the whole project, so it is always comparable;
* the Map Critic, which looks at one view. It is compared only when both runs
  looked at the same view with the same criteria; otherwise the report says it
  could not verify and declares nothing resolved.

A problem is "resolved" only when it was found before, was checked again after,
and is gone. Layers are reported as changed, protected, to review or left out,
each with its reason; the Design Memory preferences that shaped the proposal are
listed, including the ones the user ignored for this map.
"""
from __future__ import annotations

from html import escape

from .smart_workflow import NEEDS_REVIEW, PROPOSED, PROTECTED, ROLE_LABELS, describe_reason


def readiness_entries(report, translate=lambda s: s):
    """[{'key', 'text'}] from a readiness_items() result; [] when there is none."""
    from .readiness import item_title
    out = []
    for item in (report or {}).get('items', ()):
        title = item['title']
        base = title[0] if isinstance(title, tuple) else title
        out.append({'key': (item.get('layer_id', ''), str(base)), 'text': item_title(item, translate)})
    return out


def critic_entries(findings, describe, translate=lambda s: s):
    """[{'key', 'text'}] from Map Critic findings; ``describe`` is critic.describe."""
    return [{'key': (f['check'], tuple(sorted(f['layers']))), 'text': describe(f, translate)[0]} for f in findings]


def compare(before, after):
    """Entries found before and gone after (resolved), in both (remaining), only after (new)."""
    after_keys, before_keys = {e['key'] for e in after}, {e['key'] for e in before}
    return {'resolved': [e['text'] for e in before if e['key'] not in after_keys],
            'remaining': [e['text'] for e in after if e['key'] in before_keys],
            'new': [e['text'] for e in after if e['key'] not in before_keys]}


def _section(before, after, why_not=None):
    if before is None or after is None or why_not:
        return {'verified': False, 'why_not': why_not, 'resolved': [], 'new': [],
                'remaining': [e['text'] for e in (after or ())]}
    out = compare(before, after)
    out.update(verified=True, why_not=None)
    return out


def layer_outcomes(plan, applied_ids, translate=lambda s: s):
    """Which layers changed, were protected, need review or were left out, each with its reason."""
    out = {'changed': [], 'protected': [], 'review': [], 'excluded': []}
    for row in plan['layers']:
        why = describe_reason(row['reason'], translate)
        entry = {'name': row['name'], 'why': why}
        if row['id'] in applied_ids:
            entry['role'] = translate(ROLE_LABELS.get(row['role'], row['role']))
            out['changed'].append(entry)
        elif row['status'] == PROTECTED:
            out['protected'].append(entry)
        elif row['status'] == NEEDS_REVIEW:
            out['review'].append(entry)
        else:
            if row['status'] == PROPOSED:      # proposed, then taken out by the user
                entry['why'] = translate('Lo hai escluso tu.')
            out['excluded'].append(entry)
    return out


def build_report(plan, applied_ids, *, readiness_before=None, readiness_after=None,
                 critic_before=None, critic_after=None, memory=(), scheme=None, translate=lambda s: s):
    """critic_before / critic_after: {'entries', 'extent', 'error', 'balance'} or None; memory: [{'text', 'ignored'}];
    scheme: the colour proportion the user chose, None for the closest."""
    from .colour_balance import before_after
    why_not = None
    if critic_before is None or critic_after is None:
        why_not = translate('Il controllo della vista non era pronto prima o dopo l’applicazione.')
    elif critic_before.get('error') or critic_after.get('error'):
        why_not = translate('Il controllo della vista non è riuscito.')
    elif critic_before['extent'] != critic_after['extent']:
        why_not = translate('Prima e dopo non sono state controllate sulla stessa inquadratura.')
    report = {
        'readiness': _section(readiness_before, readiness_after),
        'critic': _section(None if critic_before is None else critic_before['entries'],
                           None if critic_after is None else critic_after['entries'], why_not),
        'balance': None if why_not else before_after(critic_before.get('balance'), critic_after.get('balance'), scheme),
        'layers': layer_outcomes(plan, set(applied_ids), translate),
        'memory': list(memory),
        'goal': plan['goal'], 'palette': plan['preset']['name'],
    }
    return report


def summary_text(report, translate=lambda s: s):
    resolved = len(report['readiness']['resolved']) + len(report['critic']['resolved'])
    remaining = len(report['readiness']['remaining']) + len(report['critic']['remaining'])
    new = len(report['readiness']['new']) + len(report['critic']['new'])
    text = translate('{r} problemi risolti e verificati · {k} ancora presenti · {n} nuovi').format(r=resolved, k=remaining, n=new)
    if not (report['readiness']['verified'] and report['critic']['verified']):
        text += ' · ' + translate('verifica incompleta')
    return text


def balance_line(balance, name, translate=lambda s: s):
    side = balance[name]
    text = translate('Prima: {shares}, {score}/100 rispetto a {scheme}; l’accento attira il {weight} dell’attenzione.'
                     if name == 'before' else
                     'Dopo: {shares}, {score}/100 rispetto a {scheme}; l’accento attira il {weight} dell’attenzione.')
    return text.format(shares=' / '.join(f'{100 * s:.0f}' for s in side['shares']), score=side['score'],
                       scheme=balance['scheme'], weight=f'{side["weights"][2]:.0%}')


def report_html(report, translate=lambda s: s):
    """The same account as a small page, for the window and for the Publication Kit."""
    def ul(items):
        return '<ul>' + ''.join(f'<li>{escape(i)}</li>' for i in items) + '</ul>' if items else \
            f'<p><i>{escape(translate("Nessuno."))}</i></p>'

    def layers(title, rows, role=False):
        return f'<h4>{escape(translate(title))} ({len(rows)})</h4>' + ul(
            [f'{r["name"]}' + (f' ({r["role"]})' if role and r.get('role') else '') + f': {r["why"]}' for r in rows])

    parts = [f'<h3>{escape(translate("Resoconto: prima e dopo"))}</h3>',
             f'<p>{escape(summary_text(report, translate))}</p>',
             f'<h4>{escape(translate("Problemi risolti, verificati prima e dopo"))}</h4>',
             ul(report['readiness']['resolved'] + report['critic']['resolved']),
             f'<h4>{escape(translate("Problemi ancora presenti"))}</h4>',
             ul(report['readiness']['remaining'] + report['critic']['remaining'])]
    new = report['readiness']['new'] + report['critic']['new']
    if new:
        parts += [f'<h4>{escape(translate("Comparsi dopo la modifica"))}</h4>', ul(new)]
    for name in ('readiness', 'critic'):
        section = report[name]
        if not section['verified']:
            label = translate('Controllo del progetto') if name == 'readiness' else translate('Controllo della vista')
            parts.append(f'<p><i>{escape(label)}: {escape(translate("non verificato"))}'
                         + (f' — {escape(section["why_not"])}' if section.get('why_not') else '') + '.</i></p>')
    balance = report.get('balance')
    if balance:
        parts.append(f'<h4>{escape(translate("Bilanciamento colori"))}</h4>'
                     + ul([balance_line(balance, name, translate) for name in ('before', 'after')]))
    lay = report['layers']
    parts += [layers('Layer modificati', lay['changed'], role=True), layers('Layer protetti', lay['protected']),
              layers('Layer da rivedere', lay['review']), layers('Layer esclusi', lay['excluded'])]
    used = [m['text'] for m in report['memory'] if not m.get('ignored')]
    ignored = [m['text'] for m in report['memory'] if m.get('ignored')]
    parts.append(f'<h4>{escape(translate("Preferenze della memoria usate"))}</h4>' + ul(used))
    if ignored:
        parts.append(f'<h4>{escape(translate("Preferenze ignorate per questa mappa"))}</h4>' + ul(ignored))
    return '\n'.join(parts)
