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
    assert td.find_domain({'tipo': ['water'] * 9}, 'acqua')[0] is None               # a lake, not a hydroelectric plant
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


@pytest.mark.parametrize('samples, layer, geometry, expected', [
    ({'classe': ['I', 'II', 'III', 'IV', 'V', 'VI']}, 'zonizzazione_acustica', None, ('noise_zoning', 'classe')),
    ({'zto': ['A', 'B1', 'B2', 'C1', 'D', 'E', 'F']}, 'prg_azzonamento', None, ('zoning', 'zto')),
    ({'sitetype': ['A', 'B', 'C', 'B']}, 'natura2000', None, ('protected', 'sitetype')),
    ({'tipo': ['ZSC', 'ZPS', 'Parco regionale', 'Riserva naturale']}, 'aree_protette', None, ('protected', 'tipo')),
    ({'iqa': ['Buona', 'Discreta', 'Moderata', 'Scadente']}, 'qualita_aria_pm10', None, ('air_quality', 'iqa')),
    ({'zona_sism': ['1', '2', '3', '4', '2A']}, 'classificazione_sismica', None, ('seismic', 'zona_sism')),
    ({'tipo_movim': ['Crollo/ribaltamento', 'Scivolamento rotazionale/traslativo', 'Colamento rapido',
                     'Complesso']}, 'iffi_frane', None, ('landslide', 'tipo_movim')),
    ({'litologia': ['Calcari', 'Argille', 'Depositi alluvionali', 'Arenarie']}, 'carta_geologica', None,
     ('lithology', 'litologia')),
    ({'tipo_rete': ['Acquedotto', 'Fognatura nera', 'Fognatura bianca', 'Gas']}, 'sottoservizi', 'line',
     ('utility_networks', 'tipo_rete')),
    ({'tipologia': ['Discarica', 'Compostaggio', 'Centro di raccolta', 'Termovalorizzatore']}, 'impianti_rifiuti',
     None, ('waste', 'tipologia')),
    ({'matrice': ['Aria', 'Acque superficiali', 'Acque sotterranee', 'Rumore']}, 'stazioni_arpa', 'point',
     ('monitoring', 'matrice')),
    ({'soglia': ['Soglia superiore', 'Soglia inferiore']}, 'stabilimenti_seveso', None, ('seveso', 'soglia')),
    ({'tipo': ['Pozzo', 'Sorgente', 'Piezometro', 'Pozzo idropotabile']}, 'pozzi', 'point', ('wells', 'tipo')),
    ({'classe_en': ['A4', 'B', 'C', 'G', 'E']}, 'edifici_ape', None, ('energy_label', 'classe_en')),
    ({'consumo': ['Consumo permanente', 'Consumo reversibile', 'Suolo non consumato']}, 'consumo_suolo_ispra',
     None, ('land_take', 'consumo')),
])
def test_more_themes_are_recognised(samples, layer, geometry, expected):
    assert td.find_domain(samples, layer, geometry)[:2] == expected


def test_letters_and_small_numbers_need_a_name_that_explains_them():
    assert td.find_domain({'cod': ['A', 'B', 'C', 'D']}, 'tabella')[0] is None
    assert td.find_domain({'n': ['1', '2', '3', '4']}, 'conteggi')[0] is None


def test_every_domain_has_distinct_colours_and_labels():
    for domain in td.DOMAINS:
        styles = td.class_styles(domain['id'], {'accent': '#C8644E'})
        fills = [s['fill'] for s in styles.values()]
        assert len(fills) == len(set(fills)), domain['id']
        assert len({s['label'] for s in styles.values()}) == len(styles), domain['id']


def test_generic_colors_use_the_palette_rule_categories():
    from envirostyle_qgis.envirostyle.fibonacci import fibonacci_palette
    fib = fibonacci_palette('#24B3A7', 8)['colors']
    roles = {'accent': '#C9895F', 'categories': fib}
    assert td.generic_colors(5, roles) == fib[:5]
    # more values than the rule's colours: the usual palette-derived colours
    assert len(td.generic_colors(9, roles)) == 9


def test_a_large_layer_is_read_by_its_different_values():
    """Thousands of features with few values froze QGIS for many seconds when every feature was read."""
    calls, real = [], td.match_value
    td.match_value = lambda domain, value: calls.append(value) or real(domain, value)
    try:
        found = td.find_domain({'stato_proc': ['Contaminato', 'Bonificato', 'Potenzialmente contaminato'] * 1000}, 'siti')
    finally:
        td.match_value = real
    assert found[1] == 'stato_proc'
    assert len(calls) <= 3 * len(td.DOMAINS)


@pytest.mark.parametrize('samples,layer,geometry,expected', [
    ({'eta': ['Giurassico superiore', 'Cretaceo - Paleocene', 'Miocene']}, 'Carta geologica', 'polygon', 'geologic_age'),
    ({'age': ['Upper Jurassic', 'Oberkreide', 'Crétacé']}, 'Geology', 'polygon', 'geologic_age'),
    ({'regione': ['Devon', 'Jura', 'Cornwall']}, 'Counties', 'polygon', None),
    ({'peric': ['P1', 'P2', 'P3']}, 'PGRA alluvioni', 'polygon', 'flood_hazard'),
    ({'peric': ['P1', 'P2', 'P3', 'P4']}, 'PAI pericolosita idraulica', 'polygon', 'risk'),
    ({'peric': ['P1', 'P2', 'P3']}, 'PAI frane', 'polygon', 'risk'),
    ({'tipo': ['Diretta', 'Inversa', 'Presunta']}, 'Faglie', 'line', 'fault_type'),
    ({'tipo': ['Attesa', 'Ammassamento']}, 'Aree di emergenza', 'point', 'emergency_areas'),
    ({'cod': ['6210*', '91E0', '1120']}, 'Habitat', 'polygon', 'habitats'),
    ({'anno': [1998, 2004, 2019]}, 'Habitat', 'polygon', None),
    ({'cs': ['FV', 'U1-', 'XX']}, 'Specie art. 17', 'polygon', 'conservation_status'),
    ({'iucn': ['CR', 'EN (B1)', 'LC']}, 'Fauna', 'point', 'red_list'),
    ({'prov': ['CR', 'EN', 'LC', 'MI', 'TO']}, 'Fauna 2020', 'point', None),
    ({'tipo': ['Area nucleo', 'Corridoio primario']}, 'Rete ecologica', 'polygon', 'eco_network'),
    ({'folk': ['1.2 sandy Mud', '2. Sand', '5. Rock & Boulders']}, 'Seabed substrate', 'polygon', 'seabed'),
    ({'type': ['North', 'buoy_isolated_danger', 'port']}, 'Boe', 'point', 'buoys'),
    ({'q': ['Eccellente', 'Sufficiente', 'Scarsa']}, 'Acque di balneazione', 'point', 'bathing_water'),
    ({'tendenza': ['In erosione', 'Stabile']}, 'Linea di costa', 'line', 'shoreline'),
    ({'zona': ['A', 'Bs', 'C']}, 'Area marina protetta', 'polygon', 'marine_zones'),
    ({'typezone': ['U', 'AUc', '2AU', 'A', 'N']}, 'Zone_urba', 'polygon', 'plan_zones_fr'),
    ({'zona': ['A', 'B1', 'C', 'D', 'E']}, 'Zone PRG', 'polygon', 'zoning'),
    ({'art': ['WA', 'MI', 'GE']}, 'Bebauungsplan 12', 'polygon', 'plan_zones_de'),
    ({'tipo': ['Vincolo paesaggistico', 'Rispetto cimiteriale']}, 'Vincoli', 'polygon', 'constraints'),
    ({'stato': ['Attuato', 'Non attuato', 'In corso']}, 'Piani attuativi', 'polygon', 'plan_state'),
    ({'tipo': ['Istruzione', 'Parcheggi', 'Verde pubblico']}, 'Standard urbanistici', 'polygon', 'public_facilities'),
    ({'difficolta': ['blu', 'rossa', 'nera']}, 'Piste da sci', 'line', 'ski_difficulty'),
    ({'color': ['blue', 'red', 'black']}, 'Lines', 'line', None),
    ({'sac_scale': ['hiking', 'mountain_hiking', 'alpine_hiking']}, 'Trails', 'line', 'trail_difficulty'),
    ({'cai': ['T', 'E', 'EE', 'EEA']}, 'Sentieri', 'line', 'trail_difficulty'),
    ({'tourism': ['hotel', 'guest_house', 'camp_site']}, 'Tourism', 'point', 'accommodation'),
    ({'uso': ['Libera', 'In concessione']}, 'Spiagge', 'polygon', 'beach_use'),
    ({'coltura': ['Vigneto', 'Oliveto', 'Seminativo irriguo', 'Prato stabile']}, 'Particelle 2026', 'polygon', 'crops'),
    ({'classe': ['I', 'IIs', 'IIIw', 'IVes', 'VIII']}, "Capacità d'uso dei suoli", 'polygon', 'land_capability'),
    ({'classe': ['I', 'II', 'III', 'IV']}, 'Zonizzazione acustica', 'polygon', 'noise_zoning'),
    ({'DTR': ['Età del Bronzo', 'Età Romano repubblicana', 'Neolitico']}, 'MOSI', 'polygon', 'arch_period'),
    ({'VRPS': ['potenziale alto', 'potenziale nullo']}, 'VRP potenziale', 'polygon', 'arch_potential'),
    ({'livello': ['alto', 'medio', 'basso']}, 'Rischio frane', 'polygon', 'risk'),
    ({'OGD': ['struttura abitativa', 'area a destinazione funeraria']}, 'Siti archeologici', 'point', 'arch_site'),
])
def test_geology_floods_and_emergency_plans(samples, layer, geometry, expected):
    assert td.find_domain(samples, layer, geometry)[0] == expected


def test_the_more_precise_period_wins():
    period = td.BY_ID['arch_period']
    assert [td.match_value(period, v) for v in ('Età Romana', 'Età Romano repubblicana', 'Età Bassomedievale', 'Età Altomedievale', 'Late Roman')] == \
        ['roman', 'republican', 'medieval', 'early_medieval', 'late_antique']
