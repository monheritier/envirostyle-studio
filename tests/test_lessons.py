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


def test_the_green_line_is_not_a_park():
    """A colour in the name of a line or of its stops is not its subject; greenery still is, and so is what the user says."""
    import json
    from pathlib import Path
    from envirostyle.assistant import Assistant
    from envirostyle.assistant.lessons import layer_lesson
    from envirostyle.assistant.manifest import VERSION
    from envirostyle.makeover import makeover_layer_plan
    model = Path(__file__).resolve().parents[1] / 'models' / f'envirostyle-assistant-{VERSION}.json'
    assistant = Assistant(json.loads(model.read_text(encoding='utf-8')))

    def read(name, geometry='line'):
        desc = {'id': name, 'name': name, 'geometry': geometry, 'kind': 'vector', 'renderer': 'single', 'fields': []}
        _role, sure, said = assistant.predict_role(desc)
        return said if sure >= assistant.threshold('role') else None, makeover_layer_plan(desc)['role']

    for name in ('BRT Green', 'BRT linea verde', 'Green Line', 'GreenLineExt', 'Gr\u00fcne Linie U4', 'Ligne verte', 'Percorso verde'):
        assert 'green' not in read(name), name
    assert read('Fermate linea verde', 'point')[0] == 'poi' and read('Metro verde M2')[0] == 'rail'
    assert read('Fiume Verde') == ('water', 'water')
    for name, geometry in (('Filari alberati', 'line'), ('Corridoi verdi', 'line'), ('Verde lineare', 'line'), ('Aree verdi', 'polygon')):
        assert read(name, geometry)[0] == 'green', name
    assistant.teach([layer_lesson({'name': 'BRT Green', 'geometry': 'line', 'fields': []}, role='green')])
    assert read('BRT Green')[0] == 'green' and read('Green Line')[0] != 'green'       # the user has the last word, on that name


def test_the_model_finds_the_sign_when_the_words_are_not_in_the_lists():
    from envirostyle_qgis.symbol_studio_core import BUILTIN
    signs = {(kind, sign) for ids in BASE['signs'].values() for kind, sign in ids.items()}
    assert signs <= {(s['kind'], s['id']) for s in BUILTIN} and len(signs) > 130          # every sign but one has its words
    model = Assistant(BASE)
    for name, geometry, sign in (('mouvements_de_terrain_2019', 'point', 'landslide_point'), ('mouvements_de_terrain_2019', 'polygon', 'landslide_area'),
                                 ('HERBIERS_POSIDONIE', 'polygon', 'seagrass'), ('Ruchers declares', 'point', 'beehive'), ('Export_1', 'polygon', None)):
        assert model.predict_symbol({'name': name, 'geometry': geometry, 'fields': ['id', 'nome']})[0] == sign, name
    assert Assistant({**BASE, 'tasks': {k: v for k, v in BASE['tasks'].items() if k != 'symbol'}}).predict_symbol({'name': 'Frane', 'geometry': 'point'}) == (None, 0.0)
