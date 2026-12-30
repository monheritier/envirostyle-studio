"""«Describe the map»: ordinary words, in six languages, give three fitting and readable palettes."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'envirostyle_qgis' / 'i18n_langs'))
from envirostyle_qgis.envirostyle import describe as d  # noqa: E402
from envirostyle_qgis.envirostyle.matching import contrast_ratio, to_oklch  # noqa: E402


def names(text, **kw):
    return [p['name'] for p in d.propose(text, **kw)['proposals']]


def test_words_choose_the_palette_made_for_them():
    first = {'Centro storico': 'Pietra calcarea', 'fiumi naturali': 'Delta', 'parchi': 'Abetaia', 'piste ciclabili': 'Reti e mobilità',
             'mare e spiagge': 'Litorale', 'rischio alluvione': 'Base per il rischio', 'città di notte': 'Notte',
             'vigneti in autunno': 'Vigna d’autunno', 'mappa turistica di Vienna': 'Austria', 'parcheggi': 'Reti e mobilità',
             'centro storcio': 'Pietra calcarea', 'Altstadt': 'Pietra calcarea', 'casco antiguo': 'Pietra calcarea', 'Uliveto': 'Uliveto'}
    assert {text: names(text)[0] for text in first} == first
    assert 'Notte' not in names('strade, non di notte')
    assert d.propose('densità di popolazione')['scientific'] and not d.propose('parchi')['scientific']


def test_unknown_words_follow_the_map_and_say_so():
    plan = d.propose('xyzzy', 'mobility')
    assert not plan['found']['known'] and len(plan['proposals']) == 3
    assert names('xyzzy', goal='mobility') != names('xyzzy', goal='environment')
    with pytest.raises(ValueError):
        d.propose('   ')


def test_moods_and_colours_change_the_palettes_and_stay_readable():
    for text in ('centro storico di notte', 'toni pastello', 'blu e oro', 'mappa rosa', 'bianco e nero', 'laghi in inverno', 'colori vivaci'):
        for p in d.propose(text)['proposals']:
            c = p['colors']
            assert contrast_ratio(c['roads'], c['background']) >= 3, (text, p['name'])
    assert all(to_oklch(p['colors']['background'])[0] < .35 for p in d.propose('centro storico di notte')['proposals'])
    grey = d.propose('bianco e nero')['proposals'][0]['colors']
    assert all(to_oklch(v)[1] < .02 for v in grey.values())
    assert len({grey['water'][i:i + 2] for i in (1, 3, 5)}) == 1            # black and white: the water too
    for text in ('mappa grigia', 'grey map', 'graue Karte', 'toni di grigio'):
        p = d.propose(text)['proposals'][0]
        assert (p['name'], p['colors']['water']) == ('Grigio bugiardo', '#9B9B9B') and p['entry'], text
    exact = d.propose('parchi #24B3A7')['proposals']
    assert exact[0]['colors']['green'] == '#24B3A7' and exact[1]['harmony']['main'] == '#24B3A7'


def test_examples_and_texts_work_in_six_languages():
    from ui_words import ROWS
    fields = re.compile(r'{[^{}]*}')
    rows = {row[0]: row for row in ROWS}
    assert all(len(r) == 6 and all(sorted(fields.findall(t)) == sorted(fields.findall(r[0])) for t in r) for r in ROWS)
    for example in d.EXAMPLES:
        first = {code: names(text)[0] for code, text in zip(('it', 'en', 'de', 'fr', 'es', 'pt'), rows[example])}
        assert len(set(first.values())) == 1, (example, first)
