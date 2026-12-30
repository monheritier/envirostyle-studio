"""Road hierarchy: classes, field detection and palette-derived styles (pure Python)."""
import pytest

from envirostyle_qgis.envirostyle import road_classes as rc
from envirostyle_qgis.envirostyle.matching import contrast_ratio, to_oklch


@pytest.mark.parametrize('value, cls', [
    ('motorway', 'motorway'), ('motorway_link', 'motorway'), ('Autostrada A1', 'motorway'),
    ('trunk', 'trunk'), ('Strada Statale', 'trunk'), ('SUPERSTRADA', 'trunk'), ('tangenziale', 'trunk'),
    ('primary', 'primary'), ('principale', 'primary'), ('regionale', 'primary'),
    ('secondary', 'secondary'), ('Strada Provinciale', 'secondary'),
    ('tertiary', 'tertiary'), ('comunale', 'tertiary'),
    ('residential', 'local'), ('living_street', 'local'), ('unclassified', 'local'), ('strada locale', 'local'),
    ('pedestrian', 'pedestrian'), ('area pedonale', 'pedestrian'),
    ('service', 'service'), ('track_grade3', 'track'), ('strada sterrata', 'track'), ('strada bianca', 'track'),
    ('cycleway', 'cycleway'), ('pista ciclabile', 'cycleway'),
    ('footway', 'path'), ('steps', 'path'), ('sentiero', 'path'), ('mulattiera', 'path'),
    ('strada storica', 'historic'), ('Via consolare romana', 'historic'), ('tratturo', 'historic'),
    (None, None), ('', None), ('xyz', None),
])
def test_classify(value, cls):
    assert rc.classify(value) == cls


def test_a_thrust_fault_is_not_a_road():
    assert rc.classify('Sovrascorrimento') is None and rc.classify('Strada di scorrimento') == 'tertiary'


def test_type_field_is_found_among_others():
    samples = {'name': ['Ringstraße', 'Kärntner Straße', 'Praterstraße'],
               'class': ['residential', 'secondary', 'motorway', 'primary'],
               'surface': ['paved', 'paving_stones', 'paved']}
    assert rc.find_type_field(samples)[0] == 'class'
    assert rc.find_type_field({'name': ['a', 'b']}) == (None, 0.0)
    # Italian data with one type only, in a field called "tipo"
    assert rc.find_type_field({'tipo': ['principale'] * 6})[0] == 'tipo'


def test_historic_surfaces():
    assert rc.is_historic_surface('paving_stones') and rc.is_historic_surface('Sampietrini')
    assert not rc.is_historic_surface('asphalt') and not rc.is_historic_surface(None)


@pytest.mark.parametrize('roles', [None,
                                   {'background': '#F4F1EA', 'roads': '#7F7A71', 'accent': '#D17465'},
                                   {'background': '#EEF3F4', 'roads': '#6E7A80', 'accent': '#3D7FA6'},
                                   {'background': '#F3EBE4', 'roads': '#635851', 'accent': '#D75A20', 'water': '#9B9B9B'},
                                   {'background': '#1E2226', 'roads': '#8C9196', 'accent': '#E0A25E'}])
def test_styles_read_as_a_hierarchy(roles):
    styles = rc.road_styles(roles)
    assert set(styles) == set(rc.ORDER)
    order = ['motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'local']
    widths = [styles[c]['width'] for c in order]
    assert widths == sorted(widths, reverse=True)                     # bigger road, wider line
    passes = [styles[c]['order'] for c in order]
    assert passes == sorted(passes, reverse=True)                     # bigger road drawn on top
    for cls in order:
        st = styles[cls]
        assert st['casing_width'] > st['width']
        assert contrast_ratio(st['casing'], st['fill']) >= 1.8         # the edge is visible
    if roles is None or to_oklch(roles['background'])[0] > 0.5:
        light = [to_oklch(styles[c]['fill'])[0] for c in order[:4]]
        assert light == sorted(light)                                  # motorway darkest, then lighter
    assert styles['historic']['dots'] and styles['track']['dash'] and styles['path']['dash']
    assert styles['motorway']['centre']
    if roles and roles.get('water') == '#9B9B9B':                     # a palette of greys has grey roads, cycleways too
        assert max(to_oklch(v[k])[1] for v in styles.values() for k in ('fill', 'casing') if v[k]) < .03


def test_railways_are_not_roads():
    tags = ['{"railway:track_type":"minor"}', '{"frequency":"0","cycleway":"no"}'] * 3
    assert rc.find_type_field({'railway': ['tram', 'rail'] * 3, 'other_tags': tags}) == (None, 0.0)
    assert rc.find_type_field({'other_tags': tags}) == (None, 0.0)
    # an OpenStreetMap road table keeps an almost empty 'railway' column
    assert rc.find_type_field({'railway': [None] * 5 + ['tram'], 'highway': ['primary', 'track'] * 3})[0] == 'highway'
