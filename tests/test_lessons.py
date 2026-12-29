"""What the user says in words is learned, can be read and can be forgotten (envirostyle/assistant/lessons.py)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'envirostyle_qgis'))
from envirostyle.assistant import lessons                               # noqa: E402
from envirostyle.assistant.ask import guesses, load                     # noqa: E402
from envirostyle.assistant.assistant import Assistant                   # noqa: E402
from envirostyle.assistant.manifest import VERSION                      # noqa: E402

BASE = json.loads((ROOT / 'models' / f'envirostyle-assistant-{VERSION}.json').read_text(encoding='utf-8'))


def layer(name, geometry='line'):
    return {'name': name, 'geometry': geometry, 'kind': 'vector', 'renderer': 'single', 'fields': []}


def cycle(name):
    return lessons.layer_lesson(layer(name), role='roads', part='cycle', kind='cycle')


def test_a_correction_holds_for_that_layer_and_grows_only_with_a_second_one():
    a = Assistant(BASE)
    others = [layer(n, g) for n, g in (('strade', 'line'), ('edifici', 'polygon'), ('fiumi', 'line'), ('marciapiedi', 'line'))]
    before = [(a.predict_role(d)[2], a.predict_part(d)) for d in others]
    a.teach([cycle('sentieri_2023')])
    assert a.predict_part(layer('Sentieri 2026')) == 'cycle'                  # the year is not the name
    assert a.predict_part(layer('sentieri_montani')) == 'foot'                # one layer is not a rule
    a.teach([cycle('sentieri collina')])
    assert a.predict_part(layer('sentieri_montani')) == 'cycle'               # two are
    assert [(a.predict_role(d)[2], a.predict_part(d)) for d in others] == before
    a.teach([lessons.layer_lesson(layer('zona_7', 'polygon'), role='green', part='none', kind='green')])
    assert a.predict_role(layer('zona_7', 'polygon'))[2] == 'green' != a.predict_role(layer('zona_8', 'polygon'))[2]


def test_lessons_survive_the_file_and_leave_no_trace_when_forgotten():
    a = Assistant(BASE)
    a.teach([cycle('sentieri'), lessons.request_lesson('mettici più sprint', 'vivid')])
    b = Assistant(BASE, json.loads(json.dumps(a.local_dict())))
    assert b.predict_part(layer('sentieri')) == 'cycle' and len(b.lessons) == 2
    sent = b.contribution()
    assert [e['part'] for e in sent['examples']] == ['cycle'] and sent['requests'] == [{'text': 'mettici più sprint', 'intent': 'vivid'}]
    for row in list(b.lessons):
        b.forget_lesson(lessons.key_of(row))
    assert b.predict_part(layer('sentieri')) == 'foot' and not b.taught and not b.contribution()['examples']


def test_a_guess_nobody_checked_teaches_nothing():
    a = Assistant(BASE)
    a.learn({'layers': [{'desc': layer('xyz', 'polygon'), 'role': 'green', 'applied': True, 'role_set': False}],
             'goal': 'mobility', 'goal_changed': False, 'descs': [layer('xyz')], 'roles': ['green']})
    assert not a.lessons and not a.local['goal'].weights


def test_a_phrase_takes_the_meaning_the_user_gives_it():
    model, a = load(), Assistant(BASE)
    phrase = 'mettici più sprint'
    others = ['più calda', 'troppo scura', 'che ore sono', 'mettici più calore']
    before = [model.predict_intent(t)[0] for t in others]
    a.teach([lessons.request_lesson(phrase, 'vivid')])
    model.taught = a.taught['intent']
    try:
        assert model.predict_intent(phrase)[0] == 'vivid' and model.predict_intent('Serve sprint!')[0] == 'vivid'
        assert [model.predict_intent(t)[0] for t in others] == before
    finally:
        model.taught = None
    assert 'emphasize' not in guesses('mettila meglio') and len(guesses('mettila meglio')) == 3
