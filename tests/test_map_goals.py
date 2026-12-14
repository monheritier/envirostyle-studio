"""Smart Map Makeover: goal-driven proposals and the "why this proposal" panel (pure Python)."""
import pytest

from envirostyle_qgis.envirostyle import map_goals as mg
from envirostyle_qgis.envirostyle.makeover import makeover_presets
from envirostyle_qgis.envirostyle.matching import contrast_ratio

GOALS = [g for g in mg.GOAL_IDS if g != 'generic']


def test_generic_keeps_the_three_original_styles():
    presets, total = mg.goal_presets('generic')
    assert total == 3
    assert [p['name'] for p in presets] == [p['name'] for p in makeover_presets()]


@pytest.mark.parametrize('goal_id', GOALS)
def test_every_goal_offers_three_distinct_palettes_from_its_sectors(goal_id):
    presets, total = mg.goal_presets(goal_id)
    assert len(presets) == 3 and total >= 3
    assert len({p['vocabulary_id'] for p in presets}) == 3
    # never a palette next to its own high-contrast variant on the first page
    bases = {p['vocabulary_id'].removesuffix('_hc') for p in presets}
    assert len(bases) == 3
    sectors = set(mg.goal(goal_id)['sectors'])
    assert all(sectors.intersection(p['matched_sectors']) for p in presets)


@pytest.mark.parametrize('goal_id', GOALS)
def test_strong_roles_reach_contrast_and_quieting_adds_no_look_alikes(goal_id):
    spec = mg.goal(goal_id)
    for preset in mg.goal_presets(goal_id)[0]:
        colors = preset['colors']
        for role in spec['strong']:
            if role in colors:
                assert contrast_ratio(colors[role], colors['background']) >= 3.0
        quieted = {c['role'] for c in preset['emphasis'] if c['kind'] == 'quiet'}
        assert quieted <= set(spec['quiet'])


def test_a_locked_hex_survives_the_goal_emphasis():
    for goal_id in GOALS:
        presets, _ = mg.goal_presets(goal_id, '#C0392B', 'roads')
        assert all(p['colors']['roads'] == '#C0392B' for p in presets)
        assert all(c['role'] != 'roads' for p in presets for c in p['emphasis'])


def test_pages_walk_through_further_palettes():
    first, total = mg.goal_presets('urban_planning', page=0)
    second, _ = mg.goal_presets('urban_planning', page=1)
    assert total > 3
    assert not {p['id'] for p in first} & {p['id'] for p in second}
    with pytest.raises(ValueError):
        mg.goal_presets('urban_planning', page=-1)


def test_unknown_goal_is_refused():
    with pytest.raises(ValueError):
        mg.goal_presets('astrology')


@pytest.mark.parametrize('sectors, expected', [
    (['transport'], 'mobility'),
    (['transport', 'urban'], 'urban_planning'),   # a tie keeps the list order
    (['transport', 'transport', 'water'], 'mobility'),   # one sector per layer: more layers win
    (['water', 'nature'], 'environment'),
    (['public_health'], 'healthcare'),
    (['urban', 'population'], 'urban_planning'),
    ([], 'generic'),
    (['heritage'], 'generic'),
])
def test_suggested_goal_follows_the_project_layers(sectors, expected):
    assert mg.suggest_goal(sectors) == expected


def test_why_panel_names_goal_provenance_contrast_and_what_stays_untouched():
    preset = mg.goal_presets('environment')[0][0]
    why = mg.explain_proposal(preset, 'environment', ['water'])
    text = '\n'.join(mg.format_lines(why))
    assert 'Ambiente' in text
    assert 'Palette originale EnviroStyle' in text
    assert 'Contrasto con lo sfondo' in text
    assert 'confermano' in text
    assert mg.PROTECTED_NOTE in text
    assert why['status'] in ('ok', 'review')


def test_why_panel_reports_review_when_contrast_is_missing():
    preset = {'name': 'Pale', 'colors': {'water': '#F0F0F0', 'roads': '#EEEEEE', 'background': '#FFFFFF',
                                         'green': '#3C8D2F', 'built': '#555555', 'accent': '#B03A2E'}}
    why = mg.explain_proposal(preset, 'generic')
    assert why['status'] == 'review'
    assert 'Stile curato EnviroStyle' in '\n'.join(mg.format_lines(why))


def test_why_lines_are_translatable_templates():
    preset = mg.goal_presets('mobility')[0][0]
    why = mg.explain_proposal(preset, 'mobility')
    seen = []
    mg.format_lines(why, translate=lambda t: seen.append(t) or t)
    assert seen == [template for template, _params in why['lines']]
    assert all('{' not in line for line in mg.format_lines(why))


def _all_templates():
    from envirostyle_qgis.envirostyle.vocabulary import get_design_palette
    from envirostyle_qgis.envirostyle.makeover import design_entry_preset
    presets = [p for g in mg.GOAL_IDS for p in mg.goal_presets(g)[0]]
    presets += [design_entry_preset(get_design_palette('es_aqua_2027_coastal')),
                {'id': 'photo_0', 'colors': presets[0]['colors']},
                {'id': 'w', 'semantic': {'intent': 'x'}, 'colors': presets[0]['colors']},
                {'id': 'x', 'vocabulary_id': 'missing', 'colors': {'water': '#123456'}}]
    found = set()
    for preset in presets:
        for goal_id in mg.GOAL_IDS:
            found |= {t for t, _p in mg.explain_proposal(preset, goal_id, ['water', 'transport'])['lines']}
    found.add('Contrasto non calcolabile: colori incompleti.')
    found.add('In primo piano: {strong}.')
    found |= {g['label'] for g in mg.GOALS} | {g['description'] for g in mg.GOALS}
    found |= set(mg.ROLE_LABELS.values()) | set(mg.SECTOR_LABELS.values()) | set(mg.CONTEXT_LABELS.values())
    found |= {'Obiettivo della mappa', 'Altre 3 proposte', 'Altre palette per lo stesso obiettivo',
              'Perché questa proposta?', 'Pronta', 'Da rivedere'}
    return found


def test_every_smart_makeover_text_has_six_languages_with_the_same_placeholders():
    import re
    from envirostyle_qgis.i18n_langs.ui_109 import TRANSLATIONS
    missing = sorted(t for t in _all_templates() if t not in TRANSLATIONS['it'])
    assert not missing, missing
    for language, table in TRANSLATIONS.items():
        assert set(table) == set(TRANSLATIONS['it'])
        for source, text in table.items():
            assert text, (language, source)
            assert sorted(re.findall(r'\{\w+\}', text)) == sorted(re.findall(r'\{\w+\}', source)), (language, source)


def test_the_why_panel_reads_fully_in_english():
    from envirostyle_qgis.i18n_langs.ui_109 import TRANSLATIONS
    en = TRANSLATIONS['en']
    preset = mg.goal_presets('environment')[0][0]
    why = mg.explain_proposal(preset, 'environment', ['water'], lambda t: en.get(t, t))
    text = ' '.join(mg.format_lines(why, lambda t: en.get(t, t)))
    assert 'Goal “Environment”' in text and 'To the fore: green, water' in text
    assert 'acque' not in text and 'Ambiente' not in text


def test_readiness_verdict_blocking_first_and_every_text_translated():
    from envirostyle_qgis.envirostyle.readiness import readiness_items, item_title, VERDICTS
    from envirostyle_qgis.i18n_langs.ui_109 import TRANSLATIONS
    doctor = [{'code': 'missing_crs', 'layer_id': 'a', 'title': 'a: CRS', 'explanation': '', 'fix': None},
              {'code': 'thin_line_contrast', 'layer_id': 'b', 'title': 'b: low', 'explanation': '', 'fix': None}]
    quality = [{'id': 'c', 'name': 'zone', 'missing': 4, 'invalid': 1, 'empty': 0}]
    report = readiness_items(doctor, quality)
    assert report['status'] == 'blocking' and report['counts'] == {'blocking': 2, 'review': 2, 'ready': 0}
    assert [i['status'] for i in report['items']] == ['blocking', 'blocking', 'review', 'review']
    assert {i['section'] for i in report['items']} == {'colors', 'quality'}
    assert item_title(report['items'][1]) == 'zone: 1 geometrie non valide o vuote'
    assert readiness_items([{'code': 'no_issues', 'title': 'ok'}])['status'] == 'ready'
    templates = set(VERDICTS.values()) | {'{name}: {n} geometrie non valide o vuote', '{name}: {n} valori mancanti'}
    assert templates <= set(TRANSLATIONS['it'])


@pytest.mark.parametrize('count', [5, 8])
@pytest.mark.parametrize('seed', ['#24B3A7', '#C8644E'])
def test_fibonacci_palette_golden_hues_distinct_and_texts_translated(count, seed):
    from envirostyle_qgis.envirostyle.fibonacci import fibonacci_palette, golden_hue, MIN_DISTANCE
    from envirostyle_qgis.i18n_langs.ui_109 import TRANSLATIONS
    assert golden_hue(10, 2) == pytest.approx((10 + 2 * 137.507764) % 360)
    result = fibonacci_palette(seed, count)
    assert len(set(result['colors'])) == count and result['min_distance'] >= MIN_DISTANCE
    assert all(w in TRANSLATIONS['it'] for w in fibonacci_palette(seed, 13, 'matcha')['warnings'])
    with pytest.raises(ValueError):
        fibonacci_palette(seed, 7)
