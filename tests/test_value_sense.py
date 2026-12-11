"""Built-in interpreter of category values (pure Python, offline, deterministic)."""
import pytest

from envirostyle_qgis.envirostyle import value_sense as vs
from envirostyle_qgis.envirostyle.style_llm import styles


@pytest.mark.parametrize('value, family', [
    ('Torbiera', 'water'), ('Ghiacciaio', 'water'), ('Corso d acqua', 'water'), ('Lake shore', 'water'),
    ('Faggeta', 'vegetation'), ('Pecceta', 'vegetation'), ('Lariceto', 'vegetation'), ('Bosco ceduo', 'vegetation'),
    ('Oliveto', 'agriculture'), ('Vigneto', 'agriculture'), ('Seminativo irriguo', 'agriculture'),
    ('Tessuto residenziale', 'urban'), ('Area industriale', 'industry'), ('Cava', 'industry'),
    ('Contaminato', 'danger'), ('Area degradata', 'danger'), ('Bonificato', 'safe'), ('In bonifica', 'warning'),
    ('Impianto fotovoltaico', 'energy'), ('Depositi ghiaiosi', 'earth'), ('Area tutelata', 'protected'),
    ('Strada comunale', 'infrastructure'), ('Scuola primaria', 'culture'), ('Emissioni in atmosfera', 'air'),
    ('Altro', 'neutral'),
])
def test_families(value, family):
    assert vs.family_of(value)[0] == family


@pytest.mark.parametrize('value, rank', [
    ('Basso', 2), ('Medio', 3), ('Alto', 4), ('Molto alto', 5), ('Molto forte', 5), ('Estremamente alta', 6),
    ('Nulla', 0), ('Classe 3', 3), ('III', 3), ('R2', 2), ('> 50', 50.0), ('Livello IV', 4),
])
def test_levels(value, rank):
    assert vs.level_of(value) == rank


def test_levels_become_one_ramp_in_the_colour_of_the_subject():
    erosion = vs.interpret('erosione_costiera', 'classe', ['Nulla', 'Debole', 'Moderata', 'Forte', 'Molto forte'])
    assert erosion['ordered'] and {c['family'] for c in erosion['classes'].values()} == {'danger'}
    assert [erosion['classes'][v]['rank'] for v in ('Nulla', 'Debole', 'Moderata', 'Forte', 'Molto forte')] == \
        [0, 1, 2, 3, 4]
    plain = vs.interpret('copertura', 'classe', ['Classe 1', 'Classe 2', 'Classe 3'])
    assert {c['family'] for c in plain['classes'].values()} == {'scale'}       # no meaning: not red


def test_uncertain_states_are_marked():
    sites = vs.interpret('siti', 'stato', ['Sospetta contaminazione', 'Contaminato', 'Bonificato'])
    assert sites['classes']['Sospetta contaminazione']['uncertain']
    assert not sites['classes']['Contaminato']['uncertain']
    drawn = styles(sites, list(sites['classes']))
    assert drawn['Sospetta contaminazione']['dash']


def test_names_are_not_interpreted():
    people = vs.interpret('censimento', 'nome', ['Mario', 'Anna', 'Luigi', 'Giulia'])
    assert not vs.usable(people)


def test_a_mixed_land_use_field_is_understood():
    values = ['Seminativo', 'Oliveto', 'Vigneto', 'Bosco ceduo', 'Tessuto residenziale', 'Area industriale',
              'Cava', 'Corso d acqua', 'Altro']
    result = vs.interpret('uso_suolo_comunale', 'uso', values)
    assert vs.usable(result) and result['coverage'] == 1.0 and not result['ordered']
    drawn = styles(result, values, {'accent': '#C8644E'})
    assert len({d['fill'] for d in drawn.values()}) == len(values)            # every class its own colour


def test_same_answer_every_time():
    values = ['Torbiera', 'Faggeta', 'Cava', 'Mistero']
    assert vs.interpret('a', 'b', values) == vs.interpret('a', 'b', values)
