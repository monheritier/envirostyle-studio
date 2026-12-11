"""Zoom-dependent visibility rules (pure, no QGIS)."""
import pytest

from envirostyle_qgis.envirostyle.scale_rules import (
    SCALE_STEPS, describe, nearest_step, rule_from_stored, stored_scale, suggest_max_scale, zoom_for_scale,
)


@pytest.mark.parametrize('name, geometry, expected', [
    ('buildings', 'polygon', 25000), ('Edifici', 'polygon', 25000),
    ('numeri civici', 'point', 10000), ('sentieri', 'line', 25000),
    ('strade secondarie', 'line', 50000), ('roads', 'line', 100000),
    ('rail', 'line', 250000), ('Ferrovie', 'line', 250000),
    ('parchi', 'polygon', 100000), ('green_spaces', 'polygon', 100000),
    ('water', 'polygon', None), ('fiumi', 'line', None),
    ('districts', 'polygon', None), ('Confini comunali', 'polygon', None), ('autostrade', 'line', None),
    ('Stazioni di monitoraggio ARPA', 'point', None),   # the subject of the map stays visible
    ('poi', 'point', 25000), ('uso del suolo', 'polygon', None), ('zone', None, None),
])
def test_suggestions_follow_the_kind_of_layer(name, geometry, expected):
    assert suggest_max_scale(name, geometry) == expected


def test_every_suggestion_is_a_step_offered_in_the_studio():
    names = ['buildings', 'civici', 'sentieri', 'strade secondarie', 'roads', 'rail', 'parchi', 'poi', 'alberi']
    assert all(suggest_max_scale(n, 'point') in SCALE_STEPS for n in names)


def test_describe_and_nearest_step():
    assert describe(25000) == '1:25\u202f000' and describe(None) is None
    assert nearest_step(30000) == 25000 and nearest_step(800000) == 1000000 and nearest_step(0) is None


def test_zoom_levels_match_web_mercator_scales():
    # OGC well-known scale set: zoom 14 is about 1:34 000, zoom 10 about 1:546 000
    assert zoom_for_scale(34123.67) == pytest.approx(14, abs=0.01)
    assert zoom_for_scale(545978.77) == pytest.approx(10, abs=0.01)
    assert zoom_for_scale(25000) > zoom_for_scale(100000)


def test_stored_scale_includes_the_scale_itself():
    # QGIS hides a layer at its minimum scale, and pixel rounding moves the scale a little:
    # a rule for 1:25 000 must still show the layer at 1:25 000
    assert stored_scale(25000) == 25250 and stored_scale(None) is None
    assert all(rule_from_stored(stored_scale(step)) == step for step in SCALE_STEPS)
    assert rule_from_stored(30000) == 30000 and rule_from_stored(0) is None   # set by hand in QGIS


def test_web_legend_assets_ship_with_the_plugin():
    from pathlib import Path
    assets = Path(__file__).resolve().parents[1] / 'envirostyle_qgis' / 'web_legend'
    js = (assets / 'envirostyle-legend.js').read_text(encoding='utf-8')
    for api in ('leaflet:', 'openlayers:', 'maplibre:', 'create:'):
        assert api in js
    # same rule as SLD: MinScaleDenominator inclusive, MaxScaleDenominator exclusive
    assert '(max == null || scale < max) && (min == null || scale >= min)' in js
    for name in ('envirostyle-legend.css', 'demo.html', 'README.md'):
        assert (assets / name).is_file()
    for forbidden in ('fetch(', 'XMLHttpRequest', 'eval('):
        assert forbidden not in js           # no network, no dynamic code
