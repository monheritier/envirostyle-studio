"""The atlas proposed from the facts of a map, and what the user's edits become."""
import random

from envirostyle.assistant import memory as design_memory
from envirostyle.atlas_plan import (add_new, changed_kinds, clean, dense_window, groups, new_page, palette_look, propose, words)
from envirostyle.matching import contrast_ratio


def fact(key, theme='other', count=10, inside=None, classes=0, quiet=False, dates=(), window=None, top=()):
    return {'id': key, 'name': key, 'theme': theme, 'geometry': 'point', 'count': count, 'inside': count if inside is None else inside,
            'classes': classes, 'quiet': quiet, 'dates': list(dates), 'window': window, 'measure': '', 'top': list(top)}


def test_the_proposal_follows_the_whole_map_and_says_why():
    rng = random.Random(4)
    points = [(rng.gauss(20, 2), rng.gauss(30, 2)) for _ in range(80)] + [(rng.uniform(0, 100), rng.uniform(0, 100)) for _ in range(12)]
    window, share, area = dense_window(points, (0, 0, 100, 100))
    assert window[0] < 20 < window[2] and window[1] < 30 < window[3] and share >= .7 and area < .1
    assert dense_window([(rng.uniform(0, 100), rng.uniform(0, 100)) for _ in range(300)], (0, 0, 100, 100)) is None

    facts = [fact('musei', 'poi', 92, classes=3, window=(window, share, area), dates=['anno'], top=[('arte', '#112233', 60, 1), ('storia', '#445566', 32, 0)]),
             fact('fiumi', 'water'), fact('parchi', 'green'), fact('boschi', 'green'), fact('strade', 'roads', 40, inside=0),
             fact('confini', 'boundary', 23, classes=23, quiet=True)]
    pages = propose(facts, 'environment')
    on = [(p['kind'], p['layers']) for p in pages if p['on']]
    assert on == [('cover', []), ('map', []), ('theme', ['fiumi']), ('theme', ['parchi', 'boschi']), ('theme', ['musei']), ('zoom', ['musei']),
                  ('layers', []), ('compare', []), ('time', ['musei']), ('numbers', [])]
    assert [p['layers'] for p in pages if not p['on']] == [['strade'], ['confini']]      # nothing in the frame, nothing to add
    assert all(p['why'][0].format(**p['why'][1]) for p in pages)
    assert groups(facts, 'mobility')[0][0] == 'roads' and groups(facts, 'environment')[0][0] == 'water'
    zoom = next(p for p in pages if p['kind'] == 'zoom')
    said = [t.format(**v) for t, v in words(zoom, [facts[0]])]
    assert any('«arte», 60 su 92' in s for s in said)

    pages[2]['on'] = False
    pages = add_new(pages, facts + [fact('pozzi', 'water')], [f['id'] for f in facts])
    assert [p['layers'] for p in pages if p['kind'] == 'theme'][-1] == ['pozzi'] and not pages[2]['on']      # the edits stay
    assert len({p['id'] for p in pages}) == len(pages)
    assert clean({'pages': pages}) == pages and clean({'pages': 'x'}) is None
    assert clean({'pages': [{'kind': 'zoom', 'extent': [3, 0, 1, 1], 'context': 'x'}, {'kind': '?'}]})[0]['extent'] is None


def test_the_plates_taken_out_are_remembered_for_the_next_atlas():
    first = propose([fact(k, t) for k, t in (('a', 'water'), ('b', 'green'), ('c', 'roads'), ('d', 'built'))])
    final = [{**p, 'on': p['on'] and p['kind'] != 'compare'} for p in first]
    assert changed_kinds(first, final) == ({'compare'}, set())
    memory = design_memory.empty()
    for _ in range(2):
        design_memory.record_atlas(memory, 'generic', *changed_kinds(first, final))
    memory = design_memory.clean(memory)
    assert design_memory.avoided_plates(memory, 'generic') == {'compare'} and not design_memory.avoided_plates(memory, 'mobility')
    again = propose([fact(k, t) for k, t in (('a', 'water'), ('b', 'green'), ('c', 'roads'), ('d', 'built'))], avoided={'compare'})
    assert not next(p for p in again if p['kind'] == 'compare')['on']
    statement = next(s for s in design_memory.statements(memory) if s['kind'] == 'plate')
    assert 'Layer affiancati' in design_memory.describe(statement)
    assert not design_memory.avoided_plates(design_memory.forget(memory, statement['id']), 'generic')


def test_the_look_from_the_palette_keeps_the_titles_readable():
    look = palette_look({'background': '#F3EBD8', 'water': '#A6D8F0', 'accent': '#F2C14E'})
    assert contrast_ratio(look['accent'], look['paper']) >= 5.5
    assert new_page('theme')['on']
