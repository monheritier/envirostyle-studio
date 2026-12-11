"""Thematic domains: recognising category fields and colouring them (pure Python)."""
import pytest

from envirostyle_qgis.envirostyle import thematic_domains as td
from envirostyle_qgis.envirostyle.matching import to_oklch


@pytest.mark.parametrize('domain, value, cls', [
    ('water_ecological', 'Elevato', 'high'), ('water_ecological', 'SUFFICIENTE', 'moderate'),
    ('water_ecological', 'Not classified', 'unknown'),
    ('water_chemical', 'Non buono', 'failing'), ('water_chemical', 'buono', 'good'),
    ('contamination', 'Potenzialmente contaminato', 'potential'), ('contamination', 'Contaminato', 'contaminated'),
    ('contamination', 'In bonifica', 'remediation'), ('contamination', 'Bonificato', 'remediated'),
    ('contamination', 'procedimento_concluso', 'clean'),
    ('risk', 'R4', 'l4'), ('risk', 'r1 - moderato', 'l1'), ('risk', 'P3', 'l3'), ('risk', 'Molto elevato', 'l5'),
    ('risk', 'H2', 'l2'),
    ('energy', 'Fotovoltaico', 'solar'), ('energy', 'solar_pv', 'solar'), ('energy', 'Eolico', 'wind'),
    ('energy', 'Gas naturale', 'fossil'), ('energy', 'Biogas', 'biomass'),
    ('power_lines', '380 kV', 'ehv'), ('power_lines', 'Media tensione', 'mv'), ('power_lines', '132000', 'hv'),
    ('corine', '112', 'artificial'), ('corine', 311, 'forest'), ('corine', '5', 'water'),
    ('water_body', 'Acque di transizione', 'transitional'), ('water_body', 'GW', 'groundwater'),
])
def test_values_are_classified(domain, value, cls):
    assert td.match_value(td.BY_ID[domain], value) == cls


def test_unknown_values_are_not_forced():
    assert td.match_value(td.BY_ID['energy'], 'Ufficio postale') is None
    assert td.match_value(td.BY_ID['risk'], 'Via Roma') is None


def test_the_right_domain_and_field_are_found():
    eco = ['Buono', 'Sufficiente', 'Elevato', 'Scarso', 'Buono', 'Cattivo']
    found = td.find_domain({'nome': ['Po', 'Adige', 'Brenta', 'Piave', 'Tevere', 'Arno'], 'stato_eco': eco},
                           'corsi_acqua_arpa')
    assert found[:2] == ('water_ecological', 'stato_eco')
    # 'elevato' alone is high risk on a hazard map, not high water status
    risk = td.find_domain({'classe': ['R1', 'R2', 'R3', 'R4', 'R2', 'R3']}, 'pai_rischio_frane')
    assert risk[:2] == ('risk', 'classe')
    sites = td.find_domain({'stato_proc': ['Contaminato', 'Bonificato', 'Potenzialmente contaminato',
                                           'In bonifica']}, 'siti_contaminati')
    assert sites[:2] == ('contamination', 'stato_proc')
    energy = td.find_domain({'fonte': ['Fotovoltaico', 'Eolico', 'Idroelettrico', 'Biomasse']}, 'impianti_fer')
    assert energy[:2] == ('energy', 'fonte')
    assert td.find_domain({'nome': ['Mario', 'Anna', 'Luca']}, 'persone')[0] is None


def test_plain_numbers_are_corine_only_when_the_names_say_so():
    assert td.find_domain({'n': ['1', '2', '3', '4']}, 'misure')[0] != 'corine'
    assert td.find_domain({'code_18': ['112', '211', '311', '512']}, 'clc_2018')[:2] == ('corine', 'code_18')


def test_power_lines_only_on_lines():
    samples = {'tensione': ['380 kV', '132 kV', 'Media tensione']}
    assert td.find_domain(samples, 'elettrodotti', geometry='line')[0] == 'power_lines'
    assert td.find_domain(samples, 'elettrodotti', geometry='polygon')[0] != 'power_lines'


def test_water_status_keeps_the_hues_required_by_the_directive():
    styles = td.class_styles('water_ecological', {'accent': '#999999', 'background': '#FFFFFF'})
    hue = {k: to_oklch(s['fill'])[2] for k, s in styles.items() if k != 'unknown'}
    assert 220 < hue['high'] < 270 and 120 < hue['good'] < 165 and 80 < hue['moderate'] < 115
    assert 35 < hue['poor'] < 70 and (hue['bad'] < 40 or hue['bad'] > 350)
    assert styles['unknown']['dash']


@pytest.mark.parametrize('present', [None, ['l2', 'l4'], ['l1', 'l2', 'l3', 'l4']])
def test_risk_ramp_darkens_with_the_level(present):
    styles = td.class_styles('risk', {'accent': '#C8644E'}, present)
    keys = present or [k for k, *_ in td.BY_ID['risk']['classes']]
    lightness = [to_oklch(styles[k]['fill'])[0] for k in keys]
    assert lightness == sorted(lightness, reverse=True) and lightness[0] - lightness[-1] > 0.3


def test_generic_colors_start_from_the_palette_and_are_distinct():
    roles = {'accent': '#C8644E', 'water': '#4C9DB5', 'green': '#7FA66A', 'background': '#F4F1EA'}
    colours = td.generic_colors(7, roles)
    assert len(colours) == len(set(colours)) == 7
    assert abs(to_oklch(colours[0])[2] - to_oklch('#C8644E')[2]) < 15


def test_values_are_ordered_by_class():
    assert td.order_values('water_ecological', ['Cattivo', 'Buono', 'Elevato', 'boh']) == \
        ['Elevato', 'Buono', 'Cattivo', 'boh']
