"""Local-LLM style proposals: the model interprets, EnviroStyle draws (pure Python, no network)."""
import json

import pytest

from envirostyle_qgis.envirostyle import style_llm
from envirostyle_qgis.envirostyle.matching import to_oklch

VALUES = ['Torbiera', 'Prateria alpina', 'Ghiacciaio', 'Area degradata', 'Da verificare']


def _post(answer, seen=None):
    def post(url, payload, timeout):
        if seen is not None:
            seen.update(url=url, payload=payload)
        return {'response': json.dumps(answer)}
    return post


def test_only_loopback_and_only_names_and_values_are_sent():
    seen = {}
    style_llm.ask_local_llm('habitat_alpini', 'habitat', VALUES, post=_post({'classes': []}, seen))
    assert seen['url'].startswith('http://127.0.0.1:11434/')
    prompt = seen['payload']['prompt']
    assert 'habitat_alpini' in prompt and 'Torbiera' in prompt and seen['payload']['format']['type'] == 'object'


def test_invented_values_and_families_are_dropped():
    answer = {'theme': 'Habitat', 'ordered': False, 'classes': [
        {'value': 'Torbiera', 'family': 'water', 'rank': 0, 'uncertain': False},
        {'value': 'Vulcano inventato', 'family': 'danger', 'rank': 0, 'uncertain': False},
        {'value': 'Ghiacciaio', 'family': 'rainbow', 'rank': 0, 'uncertain': False},
        {'value': 'Da verificare', 'family': 'neutral', 'rank': 0, 'uncertain': True},
    ]}
    result = style_llm.validate(answer, VALUES)
    assert set(result['classes']) == {'Torbiera', 'Ghiacciaio', 'Da verificare'}
    assert result['classes']['Ghiacciaio']['family'] == 'neutral'
    drawn = style_llm.styles(result, VALUES, {'accent': '#C8644E'})
    assert drawn['Da verificare']['dash'] and not drawn['Torbiera']['dash']
    assert 200 < to_oklch(drawn['Torbiera']['fill'])[2] < 270


def test_ordered_answers_become_one_ramp():
    values = ['nullo', 'debole', 'forte', 'estremo']
    answer = {'theme': 'Erosione', 'ordered': True, 'classes': [
        {'value': v, 'family': 'danger', 'rank': i, 'uncertain': False} for i, v in enumerate(values)]}
    drawn = style_llm.styles(style_llm.validate(answer, values), values)
    lightness = [to_oklch(drawn[v]['fill'])[0] for v in values]
    assert lightness == sorted(lightness, reverse=True)


def test_one_family_many_values_stay_distinct():
    values = ['Faggeta', 'Pecceta', 'Lariceto', 'Castagneto']
    answer = {'theme': 'Boschi', 'ordered': False, 'classes': [
        {'value': v, 'family': 'vegetation', 'rank': 0, 'uncertain': False} for v in values]}
    drawn = style_llm.styles(style_llm.validate(answer, values), values)
    assert len({d['fill'] for d in drawn.values()}) == 4


@pytest.mark.parametrize('model', ['', 'bad model;rm', 'x' * 80])
def test_model_names_are_checked(model):
    with pytest.raises(ValueError):
        style_llm.ask_local_llm('a', 'b', ['c'], post=_post({}), model=model)
