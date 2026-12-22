import json, sys, xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'envirostyle_qgis'))
import pytest
from envirostyle import accessibility as acc, adjacency as adj, tokens
from envirostyle.matching import contrast_ratio
import importlib; voc = importlib.import_module("envirostyle.vocabulary")
from envirostyle.makeover import makeover_presets

@pytest.fixture(autouse=True)
def isolated_user_store(tmp_path, monkeypatch):
    monkeypatch.setenv('ENVIROSTYLE_USER_VOCABULARY', str(tmp_path / 'packs.json'))
    voc.vocabulary.cache_clear(); yield; voc.vocabulary.cache_clear()

def base_palettes():
    return [p for p in voc.vocabulary()['palettes'] if p.get('variant') != 'high_contrast']

def test_every_palette_has_hc_variant_meeting_3_to_1():
    pals = base_palettes(); assert len(pals) == 30   # 10 originals + 3 Aqua 2027 (1.0.8) + 10 flags + 7 combinations (1.1)
    by_id = {p['id']: p for p in voc.vocabulary()['palettes']}
    for p in pals:
        v = by_id[p['id'] + '_hc']; bg = v['map_roles']['background']
        for role, out in v['outlines'].items():
            assert contrast_ratio(out, bg) >= 3.0, (p['id'], role)
            assert contrast_ratio(out, v['map_roles'][role]) >= 3.0, (p['id'], role)
        for r in ('water', 'green', 'built', 'accent'):
            assert r in v['outlines'] or contrast_ratio(v['map_roles'][r], bg) >= 3.0
        assert contrast_ratio(v['map_roles']['roads'], bg) >= 3.0
        # fills of areas are untouched: the basemap stays quiet
        for r in ('water', 'green', 'built', 'accent'):
            assert v['map_roles'][r] == p['map_roles'][r].upper()

def test_hc_passport_passes_essential_checks():
    v = voc.get_design_palette('es_litorale_hc')
    rep = acc.audit_palette(v['map_roles'], essential_roles=['water', 'green', 'built', 'roads'],
                            outlines=v['outlines'])
    ess = [c for c in rep['checks'] if c['code'].startswith('essential_')]
    assert ess and all(c['status'] == 'pass' for c in ess)
    orig = voc.get_design_palette('es_litorale')
    rep0 = acc.audit_palette(orig['map_roles'], essential_roles=['water', 'green', 'built'])  # pale fills
    assert all(c['status'] == 'warning' for c in rep0['checks'] if c['code'].startswith('essential_'))

def test_hc_collection_and_presets_carry_outlines():
    assert 'high_contrast' in voc.list_palette_collections()
    presets = makeover_presets(collection='high_contrast')
    assert len(presets) == 3 and all(p['outlines'] for p in presets)
    locked = makeover_presets(seed='#1F77B4', locked_role='water', collection='high_contrast')
    assert locked[0]['colors']['water'] == '#1F77B4'
    bg = locked[0]['colors']['background']
    assert 'water' not in locked[0]['outlines'] and contrast_ratio('#1F77B4', bg) >= 3
    pale = makeover_presets(seed='#BFE3EA', locked_role='water', collection='high_contrast')
    assert contrast_ratio(pale[0]['outlines']['water'], bg) >= 3

def test_adjacency_audit_only_real_pairs():
    colors = {'a': '#E8E4E0', 'b': '#E6E2DE', 'c': '#1F4E79'}
    rows = adj.audit_pairs(colors, {('a', 'c'): 10})
    assert len(rows) == 1 and rows[0]['status'] == 'ok'
    rows = adj.audit_pairs(colors, {('a', 'b'): 3, ('b', 'a'): 2})
    assert rows[0]['status'] == 'critical' and rows[0]['weight'] == 5

def test_cvd_red_green_detected():
    # red/green of equal lightness: fine for normal vision, poor for deutan
    rows = adj.audit_pairs({'r': '#C0504D', 'g': '#6E8B3D'}, {('r', 'g'): 1})
    assert rows[0]['worst_vision'] in ('protan', 'deutan')
    assert rows[0]['per_vision']['normal'] > rows[0]['worst_distance']

def test_assign_colors_beats_naive_and_respects_fixed():
    # 3x3 grid of districts: rook adjacency
    cats = [f'z{i}' for i in range(9)]
    edges = {}
    for i in range(9):
        r, c = divmod(i, 3)
        if c < 2: edges[(f'z{i}', f'z{i+1}')] = 1
        if r < 2: edges[(f'z{i}', f'z{i+3}')] = 1
    pal = voc.get_design_palette('es_uliveto')
    pool = adj.expand_candidates([s['hex'] for s in pal['swatches']], minimum=9,
                                 background=pal['map_roles']['background'])
    naive = {c: pool[i % len(pool)] for i, c in enumerate(cats)}
    res = adj.assign_colors(cats, edges, pool, fixed={'z4': pool[0]})
    assert res['colors']['z4'] == pool[0]
    assert set(res['colors']) == set(cats)
    assert res['summary']['worst_distance'] >= adj.summary(adj.audit_pairs(naive, edges))['worst_distance']
    assert res == adj.assign_colors(cats, edges, pool, fixed={'z4': pool[0]})  # deterministic

def test_assign_reuses_only_non_adjacent():
    cats = ['a', 'b', 'c', 'd']; edges = {('a', 'b'): 1, ('c', 'd'): 1}
    res = adj.assign_colors(cats, edges, ['#1F4E79', '#F2C14E'])
    c = res['colors']; assert c['a'] != c['b'] and c['c'] != c['d']

def test_passport_with_adjacency():
    roles = voc.get_design_palette('es_nebbia_urbana')['map_roles']
    rep = acc.audit_palette(roles, essential_roles=['water'], adjacent_pairs=[('water', 'green', 4.0)])
    assert rep['adjacency_based'] is True
    assert not any(c['code'].startswith('cvd_') for c in rep['checks'])
    assert any(c['code'] == 'adjacency_scope' for c in rep['checks'])

def test_tokens_all_formats(tmp_path):
    v = voc.get_design_palette('es_delta_hc')
    paths = tokens.export_all(v, tmp_path)
    assert {p.suffix for p in paths} >= {'.json', '.css', '.gpl', '.sld'}
    ET.parse(tmp_path / 'es-delta-hc.sld')
    style = json.loads((tmp_path / 'es-delta-hc.maplibre.json').read_text())
    assert style['version'] == 8 and style['layers'][0]['type'] == 'background'
    assert any(l['id'] == 'es-water-outline' for l in style['layers'])
    dt = json.loads((tmp_path / 'es-delta-hc.tokens.json').read_text())
    assert dt['envirostyle']['es_delta_hc']['water']['$value'] == v['map_roles']['water']
    gpl = (tmp_path / 'es-delta-hc.gpl').read_text()
    assert gpl.startswith('GIMP Palette') and 'contorno' in gpl

def test_user_palette_save_update_and_guard():
    p = voc.get_design_palette('es_pietra_calcarea'); p['id'] = 'ente_comune_bari'; p['name'] = 'Comune'
    p.pop('outlines', None)
    saved = voc.save_user_palette(p)
    assert saved['user_authored'] and 'ente_comune_bari_hc' in {x['id'] for x in voc.vocabulary()['palettes']}
    p['map_roles']['water'] = '#336699'; voc.save_user_palette(p)
    assert voc.get_design_palette('ente_comune_bari')['map_roles']['water'] == '#336699'
    assert sum(x['id'] == 'ente_comune_bari' for x in voc.vocabulary()['palettes']) == 1
    with pytest.raises(ValueError):
        q = voc.get_design_palette('es_pietra_calcarea'); voc.save_user_palette(q)


# ---------------- 1.5: per-feature colouring and token sync ----------------
from envirostyle import graph_coloring as gc, token_sync as ts


def _triangulated_grid(n):
    """n x n grid with one diagonal per cell: a maximal-planar-like hard case."""
    idx = lambda r, c: r * n + c
    edges = set()
    for r in range(n):
        for c in range(n):
            if c + 1 < n: edges.add((idx(r, c), idx(r, c + 1)))
            if r + 1 < n: edges.add((idx(r, c), idx(r + 1, c)))
            if r + 1 < n and c + 1 < n: edges.add((idx(r, c), idx(r + 1, c + 1)))
    return list(range(n * n)), edges


def test_graph_coloring_no_conflicts_with_four_colours():
    nodes, edges = _triangulated_grid(30)
    pool = gc.pool_from_palette(voc.get_design_palette('es_uliveto'), 4)
    res = gc.color_graph(nodes, edges, pool)
    rep = res['report']
    assert rep['conflicts'] == 0 and rep['edges'] == len(edges)
    assert all(res['assignment'][a] != res['assignment'][b] for a, b in edges)
    assert res == gc.color_graph(nodes, edges, pool)  # deterministic


def test_graph_coloring_maximises_distance_with_spare_colours():
    nodes, edges = _triangulated_grid(20)
    pool = gc.pool_from_palette(voc.get_design_palette('es_delta'), 7, intensity='medio')
    rep = gc.color_graph(nodes, edges, pool)['report']
    assert rep['conflicts'] == 0
    assert rep['worst_distance'] >= rep['pool_min_distance']


def test_pool_avoids_water_hue_and_respects_intensity():
    pal = voc.get_design_palette('es_litorale')
    from envirostyle.matching import to_oklch
    wh = to_oklch(pal['map_roles']['water'])[2]
    for c in gc.pool_from_palette(pal, 6):
        _, ch, h = to_oklch(c)
        assert not (ch > 0.035 and abs(((h - wh) + 180) % 360 - 180) < 40)
    tenue = gc.pool_from_palette(pal, 6, intensity='tenue')
    deciso = gc.pool_from_palette(pal, 6, intensity='deciso')
    assert min(to_oklch(c)[0] for c in tenue) >= min(to_oklch(c)[0] for c in deciso)


def test_to_hex_variants():
    assert ts.to_hex('#abc') == '#AABBCC'
    assert ts.to_hex('#11223380') == '#112233'
    assert ts.to_hex('rgb(255, 0, 128)') == '#FF0080'
    assert ts.to_hex('rgba(0,0,0,0.5)') == '#000000'
    assert ts.to_hex('hsl(0, 100%, 50%)') == '#FF0000'
    assert ts.to_hex('nope') is None


def test_tokens_round_trip_dtcg_and_css(tmp_path):
    from envirostyle import tokens
    src = voc.get_design_palette('es_litorale_hc')
    dt = ts.parse_tokens(json.dumps(tokens.to_dtcg(src)), name='Ente')
    assert dt['map_roles'] == {k: v.upper() for k, v in src['map_roles'].items()}
    assert dt['outlines'] == src['outlines']
    css = ts.parse_tokens(tokens.to_css(src), name='Ente CSS')
    assert css['map_roles'] == dt['map_roles']
    saved = voc.save_user_palette(dt)
    assert saved['id'] == 'ente'


def test_tokens_generic_style_dictionary_with_synonyms():
    sd = {'color': {'map': {'sfondo': {'value': '#F7F4EE'}, 'acqua': {'value': '#7FB3D5'},
                            'vegetazione': {'value': '#B9D3A0'}, 'edifici': {'value': '#DDD3C7'},
                            'highlight': {'value': '#C0392B'}, 'strade': {'value': 'rgb(150,140,130)'}}}}
    e = ts.parse_tokens(json.dumps(sd), name='ARPA')
    assert e['map_roles']['roads'] == '#968C82' and e['map_roles']['accent'] == '#C0392B'
    with pytest.raises(ValueError):
        ts.parse_tokens('{"a": {"$value": "#000000"}}')


def test_drift_maplibre_and_sld():
    from envirostyle import tokens
    pal = voc.get_design_palette('es_reti')
    style = tokens.to_maplibre(pal)
    rep = ts.drift_report(json.dumps(style), pal)
    assert rep['format'] == 'maplibre' and rep['deriva'] == 0 and rep['ok'] == rep['colours']
    style['layers'][1]['paint']['fill-color'] = ['match', ['get', 'class'], 'lake', '#0000FF', 'rgba(10,200,10,1)']
    rep = ts.drift_report(json.dumps(style), pal)
    assert rep['deriva'] >= 2 and rep['rows'][0]['status'] == 'deriva'
    sld = tokens.to_sld(pal).replace(pal['map_roles']['water'].upper(), '#FF00FF')
    rep = ts.drift_report(sld, pal)
    assert rep['format'] == 'sld' and rep['deriva'] == 1
    assert 'water' in rep['rows'][0]['where']
    assert '<table>' in ts.drift_html(rep)


# ---------------- 1.7: qualitative vs quantitative ----------------
from envirostyle import data_nature as dn


@pytest.mark.parametrize('desc, expected', [
    ({'name': 'Quartieri di Bari', 'renderer': 'single'}, 'qualitative'),
    ({'name': 'particelle catastali', 'renderer': 'single'}, 'qualitative'),
    ({'name': 'uso suolo', 'renderer': 'categorized', 'class_field': 'uso',
      'values': ['residenziale', 'parco', 'industriale', 'commerciale']}, 'qualitative'),
    ({'name': 'comuni', 'renderer': 'categorized', 'class_field': 'nome',
      'values': ['Bari', 'Modugno', 'Bitonto', 'Triggiano']}, 'qualitative'),
    ({'name': 'PAI', 'renderer': 'categorized', 'class_field': 'classe',
      'values': ['R1', 'R2', 'R3', 'R4']}, 'quantitative'),
    ({'name': 'aree', 'renderer': 'categorized', 'class_field': 'liv',
      'values': ['alto', 'medio', 'basso']}, 'quantitative'),
    ({'name': 'LST luglio 2024', 'renderer': 'graduated', 'class_field': 'lst_c'}, 'quantitative'),
    ({'name': 'temperatura superficiale', 'renderer': 'single'}, 'quantitative'),
    ({'name': 'zone', 'renderer': 'categorized', 'class_field': 'pm10_media',
      'values': ['1', '2', '3', '4']}, 'quantitative'),
    ({'name': 'layer_17', 'renderer': 'categorized', 'class_field': 'c', 'values': ['1', '2', '3']}, 'uncertain'),
    ({'name': 'layer_17', 'renderer': 'other'}, 'uncertain'),
    # style unknown (Processing source, file without its style)
    ({'name': 'zone', 'renderer': 'unknown', 'style_known': False,
      'field_values': {'livello': ['alto', 'basso', 'medio']}}, 'quantitative'),
    ({'name': 'quartieri', 'renderer': 'unknown', 'style_known': False,
      'field_values': {'nome': ['Carrassi', 'Japigia', 'Murat']}}, 'qualitative'),
    ({'name': 'layer_17', 'renderer': 'unknown', 'style_known': False, 'fields': ['cod']}, 'uncertain'),
    ({'name': 'Quartieri', 'renderer': 'single',
      'field_values': {'rischio': ['R1', 'R2', 'R3', 'R4']}}, 'quantitative'),
])
def test_data_nature_rules(desc, expected):
    assert dn.classify(desc)['nature'] == expected, dn.classify(desc)


def test_llm_can_only_add_caution():
    qual = dn.classify({'name': 'quartieri', 'renderer': 'single'})
    assert dn.merge_with_llm(qual, {'nature': 'quantitative', 'reason': 'x'})['nature'] == 'uncertain'
    unc = dn.classify({'name': 'layer_17', 'renderer': 'other'})
    assert dn.merge_with_llm(unc, {'nature': 'qualitative', 'reason': 'x'})['nature'] == 'uncertain'
    assert dn.merge_with_llm(unc, {'nature': 'quantitative', 'reason': 'x'})['nature'] == 'quantitative'
    quant = dn.classify({'name': 'rischio frane', 'renderer': 'single'})
    assert dn.merge_with_llm(quant, {'nature': 'qualitative', 'reason': 'x'})['nature'] == 'quantitative'
    assert 'non vengono sostituiti' in dn.explain(quant)


def test_style_check_rejects_xml_attacks():
    bomb = ('<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;">]>'
            '<StyledLayerDescriptor><NamedLayer><Name>&lol2;</Name></NamedLayer></StyledLayerDescriptor>')
    with pytest.raises(ValueError):
        ts.extract_style_colors(bomb)
    with pytest.raises(ValueError):
        ts.extract_style_colors('<a>' + 'x' * 5_000_001 + '</a>')


def test_public_palettes_are_original_and_validated():
    """Only rights-confirmed, rule-based palettes ship; each passes the design checks."""
    import subprocess  # nosec B404 - runs our own script in the test suite
    pals = base_palettes()
    assert all(p.get('rights_confirmed') is True for p in pals)
    # the 1.0.8 Aqua 2027 palettes are original Oklch designs that only take a named colour as cue
    assert all(p['provenance'] in ('original_envirostyle_rule_based',
                                   'original_envirostyle_oklch_inspired_by_named_pantone_color',
                                   'original_envirostyle_flag_hues',
                                   'original_envirostyle_named_colour_hues') for p in pals)
    assert all(not p.get('source_images') for p in pals)
    script = Path(__file__).resolve().parents[1] / 'scripts' / 'design_original_palettes.py'
    out = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, check=True)  # nosec
    generated = {p['id']: p['map_roles'] for p in json.loads(out.stdout)}
    originals = {p['id']: p['map_roles'] for p in pals if p['group'] == 'envirostyle_originali'}
    assert generated == originals   # vocabulary == reproducible design


def test_review_pack_is_importable_but_not_public(tmp_path):
    pack = Path(__file__).resolve().parents[1] / 'private' / 'palette_pack_in_review.json'
    if not pack.exists():
        pytest.skip('private review pack not present (expected on public clones)')
    res = voc.import_palette_pack(pack)
    assert res['added'] == 20
    assert all(p.get('rights_confirmed') is False for p in json.loads(pack.read_text())['palettes'])


def test_new_palettes_meet_their_declared_rules():
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location('dop', pathlib.Path(__file__).resolve().parents[1] / 'scripts' / 'design_original_palettes.py')
    dop = importlib.util.module_from_spec(spec); spec.loader.exec_module(dop)
    by_id = {p['id']: p for p in voc.vocabulary()['palettes']}
    for d in dop.DESIGNS:
        entry = dop.design(*d)
        assert dop.validate(entry) == [], d[0]
        assert by_id[d[0]]['map_roles'] == entry['map_roles']   # vocabulary in sync with the script
    ink = by_id['es_inchiostro']['map_roles']
    assert contrast_ratio(ink['roads'], ink['background']) >= 4.5


def test_dark_theme_high_contrast_lightens():
    v = {p['id']: p for p in voc.vocabulary()['palettes']}['es_notte_hc']
    bg = v['map_roles']['background']
    for role, out in v['outlines'].items():
        assert contrast_ratio(out, bg) >= 3.0, role
        assert out.upper() not in ('#000000',)


def test_design_memory_says_what_it_influenced_and_can_be_ignored_for_one_map():
    from envirostyle_qgis.envirostyle.assistant import memory as dm
    quiet = {'name': 'Quiet', 'colors': {'water': '#9DB4C0', 'roads': '#D8D4CC', 'background': '#F4F1EA'}}
    other = {'name': 'Other', 'colors': {'water': '#9DB4C0', 'roads': '#D8D4CC', 'background': '#F4F1EA'}}
    mem = dm.empty()
    for _ in range(3):
        dm.record(mem, 'environment', quiet)
    kinds = {s['kind'] for s in dm.influences(mem, quiet, 'environment')}
    assert 'favourite' in kinds and 'roads_quiet' in kinds
    assert 'favourite' not in {s['kind'] for s in dm.influences(mem, other, 'environment')}   # only what really pushed
    fav = next(s for s in dm.influences(mem, quiet, 'environment') if s['kind'] == 'favourite')
    assert 'Quiet' in dm.describe_influence(fav)
    before = dm.score(mem, quiet, 'environment')
    ignored = dm.masked(mem, {s['id'] for s in dm.statements(mem)})
    assert dm.score(ignored, quiet, 'environment') == 0.0 < before
    assert mem['off'] == []        # ignoring for one map deletes and switches off nothing


def test_change_report_declares_resolved_only_when_checked_before_and_after_on_the_same_view():
    from envirostyle_qgis.envirostyle import change_report as cr
    from envirostyle_qgis.envirostyle.smart_workflow import PROPOSED, PROTECTED
    plan = {'goal': 'environment', 'preset': {'name': 'Quiet'}, 'layers': [
        {'id': 'a', 'name': 'strade', 'status': PROPOSED, 'role': 'roads', 'reason': ('Riconosciuto come {role}: nuovo stile proposto.', {'role': 'strade'})},
        {'id': 'b', 'name': 'rischio', 'status': PROTECTED, 'role': 'classified', 'reason': ('I colori rappresentano valori (classi, soglie, rampe): protetto.', {})}]}
    e = lambda k, t: {'key': k, 'text': t}
    before = {'extent': (0, 0, 1, 1), 'entries': [e(('lines', ('a',)), 'strade troppo evidenti'), e(('labels', ('b',)), 'etichette illeggibili')], 'error': None}
    after = {'extent': (0, 0, 1, 1), 'entries': [e(('labels', ('b',)), 'etichette illeggibili'), e(('areas', ('a',)), 'aree simili')], 'error': None}
    rep = cr.build_report(plan, {'a'}, critic_before=before, critic_after=after,
                          readiness_before=[], readiness_after=[], memory=[{'text': 'x', 'ignored': True}])
    assert rep['critic']['verified'] and rep['critic']['resolved'] == ['strade troppo evidenti']
    assert rep['critic']['remaining'] == ['etichette illeggibili'] and rep['critic']['new'] == ['aree simili']
    assert [r['name'] for r in rep['layers']['changed']] == ['strade'] and [r['name'] for r in rep['layers']['protected']] == ['rischio']
    # another view, or no baseline: nothing may be declared resolved
    for other in ({**after, 'extent': (0, 0, 2, 2)}, None):
        rep = cr.build_report(plan, {'a'}, critic_before=before if other else None, critic_after=other or after)
        assert not rep['critic']['verified'] and rep['critic']['resolved'] == []
    html = cr.report_html(rep)
    assert 'non verificato' in html and 'verifica incompleta' in cr.summary_text(rep)
