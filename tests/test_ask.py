"""«Chiedi»: questions find their page, requests become changes, protected layers stay out."""
import importlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for folder in (ROOT / 'envirostyle_qgis', ROOT / 'scripts'):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
from envirostyle.assistant.ask import answer, load                       # noqa: E402

LAYERS = [{'id': 'r', 'name': 'strade', 'role': 'road', 'include': True, 'optional': False, 'protected': False},
          {'id': 'w', 'name': 'fiume', 'role': 'water', 'include': True, 'optional': False, 'protected': False},
          {'id': 'k', 'name': 'rischio_idraulico', 'role': 'risk', 'include': False, 'optional': False, 'protected': True}]


def test_unseen_questions_find_their_page():
    from ask_phrases import HELD_OUT_QUESTIONS, QUESTIONS
    known = {q.lower() for group in QUESTIONS.values() for q in group}
    assert not [q for q, _t in HELD_OUT_QUESTIONS if q.lower() in known]      # really unseen
    ranked = [([t for t, _p in load().topics(q)], topic) for q, topic in HELD_OUT_QUESTIONS]
    assert sum(topics[0] == t for topics, t in ranked) / len(ranked) >= .8
    assert sum(t in topics[:3] for topics, t in ranked) / len(ranked) >= .9


def test_a_request_changes_only_the_layers_named_and_never_protected_ones():
    assert answer('fiume #2B7FB8', LAYERS)['ops'] and '#2B7FB8' in str(answer('fiume #2B7FB8', LAYERS)['ops']).upper()
    for text in ('rischio idraulico verde', 'fai il rischio blu'):
        refused = answer(text, LAYERS)
        assert not refused['ops'] and refused['refused'] == ['rischio_idraulico'], text
    assert answer('come esporto la legenda?', LAYERS)['question'] and not answer('come esporto la legenda?', LAYERS)['ops']
    assert not answer('qwerty zxcv', LAYERS)['ops']
    for text in ('come aggiungo la griglia delle coordinate?', '¿cómo agrego la grilla de proyección?', 'how do I add a coordinate grid?'):
        assert answer(text)['topics'][0] == 'legend', text


def test_the_assistant_is_found_by_its_name():
    for text in ('cos’è l’assistente?', 'attiva l’assistente', 'what does the assistant do?', '¿qué es el asistente?'):
        assert answer(text, LAYERS)['topics'][0] == 'assistant' and not answer(text, LAYERS)['ops'], text


def test_guide_and_tools_are_complete_and_translated():
    source = (ROOT / 'envirostyle_qgis' / 'guide_topics.py').read_text(encoding='utf-8')
    space = {}
    exec(compile(source, 'guide_topics.py', 'exec'), space)                  # data only: no QGIS needed
    topics = space['TOPICS']
    assert {t for t, _p in load().topics('legenda')} - {'other'} <= set(topics)
    texts = {t for _i, title, line, _go, steps in topics.values() for t in (title, line, *(s for _w, s in steps))}
    from i18n_catalog import EN
    from i18n_langs import catalog
    tables = [importlib.import_module('i18n_langs.' + n).TRANSLATIONS
              for n in ('ui_108', 'ui_109', 'ui_110', 'ui_atlas', 'ui_map_first', 'ui_words')]
    for code in ('en', 'de', 'fr', 'es', 'pt'):
        known = set(EN if code == 'en' else catalog(code)).union(*(t.get(code, {}) for t in tables))
        same = {'Palette', 'Fibonacci', 'Map Critic', 'Accessibility Passport', 'Publication Kit'}
        assert not sorted(texts - known - same), code
    pictures = {p.stem for p in (ROOT / 'envirostyle_qgis' / 'guide').glob('*.jpg')}
    assert pictures <= set(topics) and len(pictures) >= 20
    assert not re.search(r"'kit_btn'", source)


def test_legend_areas_follow_the_words_of_the_layer_names():
    from envirostyle.sheet_tools import area_of, grid_step
    wanted = {'hydrology': 'rios quebradas red_hidrica Flüsse pozzi', 'fauna': 'AVES fauna', 'urban': 'obras_urbanas edifici',
              'vegetation': 'cobertura_vegetal aree_verdi parchi', 'mobility': 'parcheggi vialidad roads',
              'networks': 'acquedotto alcantarillado', 'risk': 'rischio_idraulico', 'other': 'layer1'}
    for area, names in wanted.items():
        assert {area_of(n) for n in names.split()} == {area}, names
    assert (grid_step(1234), round(grid_step(.3, True) * 60, 6), grid_step(0)) == (200, 5, 0)


def test_a_negated_request_is_never_turned_round():
    from envirostyle.assistant.request_words import settle
    for text in ('non includere il rumore', 'do not include flood risk', 'n’inclus pas le bruit', 'Lärm nicht einbeziehen',
                 'no incluyas el ruido', 'não incluas o ruído'):
        assert settle(text, 'include', .9)[0] == 'exclude', text
        assert load().predict_intent(text)[0] in ('exclude', 'unknown'), text
    for text in ('non escludere i comuni', 'don’t leave the parks out', 'Gemeinden nicht weglassen', 'no excluyas los barrios'):
        assert settle(text, 'exclude', .9)[0] == 'include', text
    assert settle('no, togli il rumore', 'exclude', .9)[0] == 'exclude'
    assert settle('anche il rumore', 'include', .9)[0] == 'include'


def test_too_and_less_turn_the_meaning_round():
    model = load()
    for text, intent in (('più calda', 'warmer'), ('troppo calda', 'cooler'), ('algo más frío', 'cooler'), ('nicht so bunt', 'muted'),
                         ('trop sombre', 'lighter'), ('less dark', 'lighter'), ('é muito escuro', 'lighter'), ('switch to another palette', 'palette')):
        assert model.predict_intent(text)[0] == intent, text
