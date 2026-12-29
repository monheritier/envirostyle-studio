"""«Cosa non ti torna?»: what is written about an analysis becomes a correction, or a question."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'envirostyle_qgis'))
from envirostyle import site_analysis as sa                                             # noqa: E402
from envirostyle.assistant.analysis_talk import adjust, understand                      # noqa: E402


def row(lid, name, theme, geometry, part='none', **more):
    return {'id': lid, 'name': name, 'theme': theme, 'geometry': geometry, 'part': part, 'count': 10, 'year': None, 'potential': None, **more}


ROWS = [row('t', 'tracciati_2024', 'roads', 'line'), row('p', 'parchi urbani', 'green', 'polygon'), row('f', 'fiumi', 'water', 'line'),
        row('b', 'edifici', 'built', 'polygon', year='anno'), row('a', 'alberature', 'green', 'point', 'trees'),
        row('x', 'aree_sosta', 'poi', 'polygon')]


def test_what_a_layer_is():
    for text, lid, kind in (('i tracciati sono piste ciclabili', 't', 'cycle'), ('tracciati non sono strade ma sentieri', 't', 'foot'),
                            ('togli i parchi urbani', 'p', 'other'), ('i fiumi non c’entrano', 'f', 'other'), ('leave out the rivers', 'f', 'other'),
                            ('manca il layer aree sosta', 'x', 'green'), ('parchi urbani è un parcheggio, non un parco', 'p', 'poi'),
                            ('die Tracciati sind Radwege', 't', 'cycle'), ('i parchi urbani sono aree dismesse', 'p', 'reuse')):
        ops = understand(text, ROWS, 'green_blue')['ops']
        assert [(op['id'], op['kind']) for op in ops] == [(lid, kind)], (text, ops)
    rows = sa.corrected(ROWS, adjust({}, understand('i tracciati sono piste ciclabili', ROWS, 'mobility')['ops']))
    ready, _missing = sa.propose(rows)
    assert next(a for a in ready if a['id'] == 'mobility')['layers'] == {'t': 'cycle'}


def test_half_a_sentence_is_a_question_not_a_guess():
    for text, why, ids in (('i parchi non sono verde', 'what', ['p']), ('tracciati', 'what', ['t']), ('the lines are cycle paths', 'which', ['t', 'f']),
                           ('i fiumi sono alberi', 'shape', ['f']), ('non mi torna', 'lost', [r['id'] for r in ROWS])):
        found = understand(text, ROWS, 'mobility')
        assert not found['ops'] and (found['ask']['why'], found['ask']['ids']) == (why, ids), (text, found)


def test_limits_colours_and_sizes():
    fixes = adjust({}, understand('alta oltre il 40%', ROWS, 'density')['ops'])
    one = sa.tuned('density', fixes)
    assert sa.density_class(45, one['limits']) == 'high' and sa.density_class(45) == 'medium'
    assert sa.say(one['classes'][0][1]) == 'Alta (oltre il 40 % del suolo)'
    assert understand('alta sopra 20', ROWS, 'density')['ask']['why'] == 'limits'            # below the medium: refused
    ages = sa.tuned('age', adjust({}, understand('classi 1900, 1945 e 1980', ROWS, 'age')['ops']))
    assert [start for start, _cls in ages['limits']] == [1980, 1945, 1900, 0]
    assert understand('usa il campo EPOCA', ROWS, 'age', fields={'b': ['EPOCA']})['ops'][0]['field'] == 'EPOCA'
    colours = adjust({}, understand('le ciclabili in rosso', ROWS, 'mobility')['ops'])['colours']['mobility']
    assert colours == {'cycle': '#C0392B'}
    assert adjust({}, understand('linee troppo sottili', ROWS, 'mobility')['ops'])['size']['mobility'] > 1
    assert not adjust({}, [])['layers']


def test_the_examples_shown_are_understood_in_every_language():
    from i18n_langs.ui_words import TRANSLATIONS
    from envirostyle.assistant.ask import load
    ways = {'it': 'sentieri', 'en': 'trails', 'de': 'wege', 'fr': 'sentiers', 'es': 'senderos', 'pt': 'trilhos'}
    for lang, table in TRANSLATIONS.items():
        rows = ROWS + [row('w', ways[lang], 'roads', 'line', 'foot')]
        for text, key, op in (('alta oltre il 40 %', 'density', 'limits'), ('classi 1900, 1945 e 1980', 'age', 'limits'),
                              ('acqua più scura', 'green_blue', 'shade'), ('le strade non si vedono', 'mobility', 'size'),
                              ('colori più scuri', 'density', 'shade'), ('i sentieri sono ciclabili', 'mobility', 'is'),
                              ('togli i parchi', 'green_blue', 'is')):
            found = understand(table[text], rows, key, intent=load().predict_intent)
            assert found['ops'] and found['ops'][0]['op'] == op, (lang, table[text], found)
            if op == 'is':
                assert found['ops'][0]['id'] == ('w' if 'cycl' in str(found['ops'][0]['kind']) else 'p'), (lang, table[text], found)
