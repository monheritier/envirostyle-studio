"""Palette Harmony Builder: a palette by colour roles from one Main colour (pure Python)."""
import pytest

from envirostyle_qgis.envirostyle import harmony_builder as hb
from envirostyle_qgis.envirostyle.adjacency import audit_pairs
from envirostyle_qgis.envirostyle.matching import contrast_ratio, to_oklch
from envirostyle_qgis.envirostyle.vocabulary import _validate_entry

MAINS = ['#24B3A7', '#C8644E', '#2E5AAC', '#E8C547', '#777777', '#7A3E9D', '#1B1B1B', '#FAFAFA']


def test_the_classic_recipe_turquoise_gives_an_orange_accent():
    h = hb.harmony('#24B3A7')
    assert abs(hb.hsb(h['accent'])[0] - 37.5) < 4            # 175° - 137.5° on the HSB wheel
    assert abs(to_oklch(h['light'])[2] - to_oklch(h['main'])[2]) < 12
    assert abs(to_oklch(h['dark'])[2] - to_oklch(h['main'])[2]) < 12


@pytest.mark.parametrize('main', MAINS)
def test_contrast_promises_hold_for_any_main(main):
    h = hb.harmony(main)
    assert contrast_ratio(h['dark'], h['light']) >= 7.0
    assert contrast_ratio(h['accent'], h['light']) >= 3.0
    assert all(ok for _code, ok, _r in hb.checks(h, hb.map_roles(h)))


@pytest.mark.parametrize('main', ['#E8C547', '#2E5AAC'])
def test_light_and_dark_have_the_same_perceived_lightness_whatever_the_hue(main):
    h = hb.harmony(main)
    assert abs(to_oklch(h['light'])[0] - 0.93) < 0.02 and to_oklch(h['dark'])[0] < 0.36


@pytest.mark.parametrize('main', MAINS)
def test_map_roles_keep_their_meaning(main):
    roles = hb.map_roles(hb.harmony(main))
    assert 190 < to_oklch(roles['water'])[2] < 260                 # water stays blue
    assert 100 < to_oklch(roles['green'])[2] < 175                 # green stays green
    assert to_oklch(roles['background'])[0] > 0.96
    assert len(set(roles.values())) == 6


def test_the_two_golden_angle_sides_differ():
    assert hb.harmony('#24B3A7', accent_side=1)['accent'] != hb.harmony('#24B3A7')['accent']


def test_saved_harmony_must_be_hex():
    base = {'id': 'p_x', 'name': 'X', 'group': 'mie_palette', 'classification': 'basemap_design_only',
            'sectors': ['custom'], 'swatches': [{'hex': '#AABBCC'}] * 5,
            'map_roles': hb.map_roles(hb.harmony('#24B3A7'))}
    _validate_entry(dict(base, harmony=hb.harmony('#24B3A7')))
    with pytest.raises(ValueError):
        _validate_entry(dict(base, harmony={'main': 'red'}))


@pytest.mark.parametrize('main', MAINS)
def test_areas_that_touch_stay_distinguishable_also_for_colour_blind_readers(main):
    from envirostyle_qgis.envirostyle.adjacency import audit_pairs
    roles = hb.map_roles(hb.harmony(main))
    assert all(row['status'] == 'ok' for row in audit_pairs(roles, hb.TYPICAL_PAIRS)), main


def test_photo_palettes_include_the_harmony_of_the_most_vivid_tone():
    from envirostyle_qgis.envirostyle.photo_palette import photo_presets_from_swatches
    swatches = ['#2E4A62', '#8FA9B8', '#D9CBB0', '#C8502D', '#556B2F']
    presets = photo_presets_from_swatches(swatches)
    assert [p['id'] for p in presets] == ['photo_1', 'photo_harmony', 'photo_2', 'photo_3']
    tuned = presets[1]
    assert tuned['harmony']['main'] == hb.most_vivid(swatches) == '#C8502D'
    assert set(tuned['colors']) == {'background', 'water', 'green', 'built', 'accent', 'roads'}
    assert all(row['status'] == 'ok' for row in audit_pairs(tuned['colors'], hb.TYPICAL_PAIRS))


def test_a_hex_seed_also_gives_its_harmony():
    from envirostyle_qgis.envirostyle.makeover import makeover_presets
    plain = makeover_presets()
    seeded = makeover_presets('#24B3A7', 'water')
    assert len(plain) == 3 and len(seeded) == 4
    assert seeded[1]['harmony'] == hb.harmony('#24B3A7') and seeded[1]['warnings']
    assert seeded[0]['colors']['water'] == '#24B3A7'          # the matched proposals keep the lock


def test_a_description_with_a_colour_brings_the_harmony():
    from envirostyle_qgis.envirostyle.intelligence import compose_three
    plan = compose_three('fiumi naturali #24B3A7')
    tuned = [p for p in plan['proposals'] if 'harmony' in p]
    assert len(tuned) == 1 and len(tuned[0]['swatches']) == 4
