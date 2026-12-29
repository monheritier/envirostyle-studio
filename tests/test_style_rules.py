"""House style rules, coherent series and the space-time geometry (pure)."""
import json
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'envirostyle_qgis'))

from envirostyle.matching import contrast_ratio, to_oklch  # noqa: E402
from envirostyle.spacetime import corners, stack_geometry, time_slices, to_date  # noqa: E402
from envirostyle.style_rules import (  # noqa: E402
    SCHEMA, _dist, corrected_copy, project_files, without_replaced, check_folder, check_project, clean_rules, load_rules, main, read_project, rules_from_project, save_rules)

DEMO = Path(__file__).resolve().parents[1] / 'sample_data' / 'envirostyle_demo.qgs'


def codes(findings):
    return [f['code'] for f in findings]


def test_rules_made_from_a_map_pass_on_it_and_catch_a_changed_colour(tmp_path):
    project = read_project(DEMO)
    assert {e['layer'] for lyr in project['layers'] for e in lyr['entries']} >= {'fiume', 'strade'}
    rules = rules_from_project(project)
    assert 'color' not in codes(check_project(project, rules))
    save_rules(rules, tmp_path / 'r.json')
    assert load_rules(tmp_path / 'r.json') == rules

    river = next(e for lyr in project['layers'] for e in lyr['entries'] if e['layer'] == 'fiume')
    r, g, b = (int(river['color'][i:i + 2], 16) for i in (1, 3, 5))
    text = DEMO.read_text(encoding='utf-8').replace(f'value="{r},{g},{b},', 'value="200,30,30,')
    for name in ('b', 'c'):
        (tmp_path / f'{name}.qgs').write_text(DEMO.read_text(encoding='utf-8'), encoding='utf-8')
    (tmp_path / 'a.qgs').write_text(text, encoding='utf-8')
    (tmp_path / 'broken.qgz').write_bytes(b'not a zip')
    report = check_folder(sorted(tmp_path.glob('*.qg*')), rules)
    by_name = {row['name']: codes(row['findings']) for row in report['projects']}
    assert 'color' in by_name['a.qgs'] and 'color' not in by_name['b.qgs']
    assert by_name['broken.qgz'] == ['unreadable']           # never counted as passed
    assert not [f for f in report['series'] if f['params'].get('meaning') == 'fiume']   # the rule reports it, once
    deviates = [f for f in check_folder(sorted(tmp_path.glob('*.qgs')))['series'] if f['params'].get('meaning') == 'fiume']
    assert deviates[0]['code'] == 'series_reference' and deviates[0]['params']['where'].startswith('a › ')
    assert main([str(tmp_path / 'r.json'), str(tmp_path)]) == 1

    # the remedy: a corrected copy passes the same check, the original is left alone
    before = (tmp_path / 'a.qgs').read_bytes()
    row = next(r for r in report['projects'] if r['name'] == 'a.qgs')
    changes = [dict(t, color=f['color']) for f in row['findings'] if f['color'] for t in f['targets']]
    copy = corrected_copy(tmp_path / 'a.qgs', changes)
    assert copy.name == 'a_corretto.qgs' and (tmp_path / 'a.qgs').read_bytes() == before
    assert 'color' not in codes(check_project(read_project(copy), rules))
    files, replaced = without_replaced(project_files(tmp_path))
    assert copy in files and [p.name for p in replaced] == ['a.qgs']


def test_contrast_proportions_and_bad_files(tmp_path):
    entry = {'layer': 'sentieri', 'label': 'sentieri', 'color': '#EEEEEE', 'geometry': 'line', 'classified': False}
    project = {'name': 'm', 'background': '#FFFFFF', 'layers': [
        {'name': 'sentieri', 'entries': [entry], 'readable': True, 'label': {'color': '#777777', 'halo': None}}]}
    rules = clean_rules({'schema': SCHEMA, 'min_contrast': {'lines': 3, 'labels': 4.5},
                         'proportions': {'scheme': '60/30/10', 'min_score': 90}})
    found = check_project(project, rules)
    assert codes(found) == ['line_contrast', 'label_contrast', 'proportion_unknown']
    assert contrast_ratio(found[0]['color'], '#FFFFFF') >= 3 and contrast_ratio(found[1]['color'], '#FFFFFF') >= 4.5
    # classes: each keeps its hue, becomes readable and stays apart from the others; an ordered scale is left to a person
    pins = ['#80B7D1', '#8DB2D8', '#CFA483', '#C99EC0', '#B9B4AA', '#278291']
    layer = project['layers'][0]
    layer['entries'] = [dict(entry, label=f'tipo {c}', color=c, geometry='marker', classified=True) for c in pins]
    fixes = [f for f in check_project(project, rules) if f['code'] == 'line_contrast']
    assert [f['targets'][0]['was'] for f in fixes] == pins[:5]
    new = [f['color'] for f in fixes] + pins[5:]
    assert all(contrast_ratio(c, '#FFFFFF') >= 3 for c in new)
    assert all(_dist(a, b) >= .05 for i, a in enumerate(new) for b in new[i + 1:])
    assert all(abs((to_oklch(a)[2] - to_oklch(b)[2] + 180) % 360 - 180) < 12 for a, b in zip(pins, new))
    layer['entries'] = [dict(entry, label=text, classified=True) for text in ('alto', '2')]
    assert [f['color'] for f in check_project(project, rules) if f['code'] == 'line_contrast'] == [None, None]
    layer['entries'] = [entry]
    balance = {'shares': [.95, .04, .01], 'weights': [.9, .05, .05], 'colors': [[], [], []]}
    assert codes(check_project(project, rules, balance))[-1] == 'proportion'
    (tmp_path / 'x.json').write_text(json.dumps({'schema': 'other'}), encoding='utf-8')
    with pytest.raises(ValueError):
        load_rules(tmp_path / 'x.json')


def test_time_slices_and_stack():
    assert to_date(2021) == date(2021, 1, 1) and to_date('2021-03-04T10:00') == date(2021, 3, 4)
    assert to_date(12) is None and to_date('Bosco') is None and to_date('') is None
    years = [date(y, 5, 1) for y in range(2000, 2020)]
    slices = time_slices(years)
    assert 2 <= len(slices) <= 6 and slices[0][0].startswith('2000')
    assert all(sum(inside(d) for _l, inside in slices) == 1 for d in years)      # each date in exactly one plate
    assert [label for label, _f in time_slices([date(2020, 1, 1), date(2022, 1, 1)])] == ['2020', '2022']
    assert time_slices([date(2020, 1, 1)]) == []
    geometry = stack_geometry(5, 800, 600, .7)
    points = [p for level in range(5) for p in corners(geometry, level)]
    assert all(-1 <= x <= 801 and -1 <= y <= 601 for x, y in points)
    assert geometry['origins'][0][1] > geometry['origins'][4][1]                  # time runs upwards


def test_atlas_and_rules_texts_keep_their_placeholders_in_every_language():
    import re
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / 'envirostyle_qgis' / 'i18n_langs'))
    from ui_atlas import ROWS
    from envirostyle.style_rules import TEXTS
    fields = re.compile(r'{[^{}]*}')
    for row in ROWS:
        assert len(row) == 6 and all(sorted(fields.findall(t)) == sorted(fields.findall(row[0])) for t in row), row[0]
    assert set(TEXTS.values()) <= {row[0] for row in ROWS}
