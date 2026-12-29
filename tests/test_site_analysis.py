"""Site analyses: which ones a map can carry, and how values become classes (no QGIS)."""
from envirostyle import site_analysis as sa
from envirostyle.matching import to_oklch


def row(name, theme, geometry='polygon', **more):
    return {'id': name, 'name': name, 'theme': theme, 'geometry': geometry, 'year': None, 'potential': None, 'count': 10, **more}


def test_only_the_analyses_with_their_data_are_proposed():
    ready, missing = sa.propose([row('Case', 'built'), row('Fiume', 'water', 'line')], 'urban_planning')
    assert {a['id'] for a in ready} == {'density', 'green_blue'}
    assert set(missing) == {'age', 'mobility', 'potential'}
    assert sa.propose([], 'urban_planning')[0] == []


def test_years_and_densities_become_classes():
    assert sa.year_of('1946-1960') == 1946 and sa.year_of('n.d.') is None
    assert len({sa.age_class(y) for y in (1900, 1970, 2023)}) == 3
    assert [sa.density_class(v) for v in (70, 40, 10)] == ['high', 'medium', 'low']
    # one building of 7500 m2 alone in 150 x 150 m covers a third of the ground
    assert round(sa.coverage([(1, 25, 25, 7500)])[1]) == 33


def test_the_classes_of_an_analysis_can_be_told_apart():
    for key, analysis in sa.ANALYSES.items():
        colours = [to_oklch(c) for _k, _label, c in analysis['classes']]
        for i, a in enumerate(colours):
            for b in colours[i + 1:]:
                assert sum((x - y) ** 2 for x, y in zip(a[:2], b[:2])) ** .5 > .02 or abs(a[2] - b[2]) > 20, key


def test_the_reading_of_the_assistant_comes_before_the_lists_of_words():
    from envirostyle.site_analysis import subject
    row = {'id': 'a', 'name': 'tracciati 2024', 'theme': 'roads', 'geometry': 'line', 'count': 5}
    assert subject(row) == {'mobility': 'car'}
    assert subject({**row, 'part': 'cycle'}) == {'mobility': 'cycle'}
    assert subject({**row, 'name': 'piste ciclabili'}) == {'mobility': 'cycle'}        # no model: the words
