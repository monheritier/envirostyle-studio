"""Layer Doctor reconstruction rules (pure Python, no QGIS)."""
from envirostyle_qgis.layer_doctor.engine import reconstruct as rc

F, R = rc.FieldInfo, rc.Record


def by_key(fills):
    return {(f.fid, f.field): f for f in fills}


def test_area_field_rebuilt_from_geometry_ratio():
    # Field stored in hectares: ratio 1e-4 to the measured area.
    recs = [R(i, {'area_ha': round(a * 1e-4, 4)}, {'area': a, 'perimeter': 4 * a ** .5})
            for i, a in enumerate([12000.0, 55000.0, 8000.0, 31000.0])]
    recs.append(R(9, {'area_ha': None}, {'area': 20000.0, 'perimeter': 565.0}))
    fills, unresolved = rc.plan_fills([F('area_ha', numeric=True)], recs)
    fill = by_key(fills)[(9, 'area_ha')]
    assert fill.value == 2.0 and fill.method == 'geometry' and fill.confidence == rc.HIGH
    assert not unresolved


def test_empty_area_column_uses_its_name_with_medium_confidence():
    recs = [R(i, {'sup_mq': None}, {'area': 100.0 * (i + 1)}) for i in range(3)]
    fills, _ = rc.plan_fills([F('sup_mq', numeric=True)], recs)
    assert [f.value for f in fills] == [100.0, 200.0, 300.0]
    assert {f.confidence for f in fills} == {rc.MEDIUM}


def test_real_values_not_following_geometry_are_not_overwritten_by_name():
    recs = [R(i, {'area': v}, {'area': 1000.0 + i}) for i, v in enumerate([3, 70, 12, 5])]
    recs.append(R(9, {'area': None}, {'area': 999.0}))
    fills, unresolved = rc.plan_fills([F('area', numeric=True, integer=True)], recs)
    assert all(f.method != 'geometry' for f in fills)


def test_dependency_code_to_name():
    rows = [('058091', 'Roma'), ('058091', 'Roma'), ('015146', 'Milano'), ('015146', 'Milano'), ('001272', 'Torino')]
    recs = [R(i, {'cod': c, 'comune': n}) for i, (c, n) in enumerate(rows)]
    recs.append(R(10, {'cod': '015146', 'comune': None}))
    recs.append(R(11, {'cod': '001272', 'comune': ''}))
    fills, unresolved = rc.plan_fills([F('cod'), F('comune')], recs)
    got = by_key(fills)
    assert got[(10, 'comune')].value == 'Milano' and got[(10, 'comune')].confidence == rc.HIGH
    assert got[(11, 'comune')].value == 'Torino' and got[(11, 'comune')].confidence == rc.MEDIUM
    assert not unresolved


def test_conflicting_mapping_is_not_a_dependency():
    rows = [('A', 'x'), ('A', 'y'), ('B', 'z'), ('B', 'z')]
    recs = [R(i, {'k': k, 'v': v}) for i, (k, v) in enumerate(rows)] + [R(9, {'k': 'A', 'v': None})]
    fills, unresolved = rc.plan_fills([F('k'), F('v')], recs)
    assert not any(f.method == 'dependency' for f in fills)
    assert (9, 'v') in unresolved


def test_numeric_and_text_identifiers_continue_the_sequence():
    recs = [R(i, {'id': i + 1, 'codice': 'P-{:03d}'.format(i + 1)}) for i in range(4)]
    recs += [R(20, {'id': None, 'codice': None}), R(21, {'id': None, 'codice': None})]
    fills, _ = rc.plan_fills([F('id', numeric=True, integer=True), F('codice')], recs)
    got = by_key(fills)
    assert (got[(20, 'id')].value, got[(21, 'id')].value) == (5, 6)
    assert (got[(20, 'codice')].value, got[(21, 'codice')].value) == ('P-005', 'P-006')


def test_non_unique_id_like_field_is_not_numbered():
    recs = [R(i, {'cod_uso': v}) for i, v in enumerate([1, 1, 2, 2])] + [R(9, {'cod_uso': None})]
    fills, _ = rc.plan_fills([F('cod_uso', numeric=True, integer=True)], recs)
    assert all(f.method != 'sequence' for f in fills)


def test_category_from_touching_neighbours():
    recs = [R(1, {'uso': 'bosco'}), R(2, {'uso': 'bosco'}), R(3, {'uso': 'prato'}),
            R(4, {'uso': None}, neighbours=[(1, 10), (2, 12), (3, 30)])]
    fills, _ = rc.plan_fills([F('uso')], recs)
    fill = by_key(fills)[(4, 'uso')]
    assert fill.value == 'bosco' and fill.method == 'neighbours' and fill.confidence == rc.MEDIUM


def test_tied_vote_is_low_confidence():
    recs = [R(1, {'uso': 'a'}), R(2, {'uso': 'b'}), R(3, {'uso': None}, neighbours=[(1, 1), (2, 1)])]
    fills, _ = rc.plan_fills([F('uso')], recs)
    assert by_key(fills)[(3, 'uso')].confidence == rc.LOW


def test_numeric_inverse_distance_mean():
    recs = [R(1, {'quota': 100.0}), R(2, {'quota': 110.0}), R(3, {'quota': 104.5}),
            R(4, {'quota': None}, neighbours=[(1, 1.0), (2, 1.0), (3, 1.0)])]
    fills, _ = rc.plan_fills([F('quota', numeric=True)], recs)
    fill = by_key(fills)[(4, 'quota')]
    assert abs(fill.value - 104.8) < 0.01 and fill.confidence == rc.MEDIUM


def test_chain_of_missing_neighbours_filled_in_later_pass_as_low():
    recs = [R(1, {'zona': 'A'}), R(2, {'zona': None}, neighbours=[(1, 1)]),
            R(3, {'zona': None}, neighbours=[(2, 1)])]
    fills, unresolved = rc.plan_fills([F('zona')], recs)
    got = by_key(fills)
    assert got[(2, 'zona')].value == 'A' and got[(3, 'zona')].value == 'A'
    assert got[(3, 'zona')].confidence == rc.LOW and not unresolved


def test_no_evidence_stays_empty_never_invented():
    recs = [R(1, {'note': 'x'}), R(2, {'note': None})]   # no neighbours, no rule
    fills, unresolved = rc.plan_fills([F('note')], recs)
    assert fills == [] and unresolved == [(2, 'note')]


def test_integer_fields_get_integers_and_summary_counts():
    recs = [R(1, {'piani': 3}), R(2, {'piani': 3}), R(3, {'piani': 4}),
            R(4, {'piani': None}, neighbours=[(1, 1), (2, 1), (3, 1)])]
    fills, unresolved = rc.plan_fills([F('piani', numeric=True, integer=True)], recs)
    assert isinstance(fills[0].value, int)
    s = rc.summarize(fills, unresolved)
    assert s['filled'] == 1 and s['unresolved'] == 0


def test_missing_detection():
    assert rc.is_missing(None) and rc.is_missing('  ') and rc.is_missing(float('nan'))
    assert not rc.is_missing(0) and not rc.is_missing('0') and not rc.is_missing(False)


def test_optional_attributes_are_left_alone():
    # an OSM-like tag filled in 2 features out of 12: not an error, nothing to rebuild
    recs = [R(i, {'bridge': 'yes' if i < 2 else None, 'tipo': 'rail'}, neighbours=[(0, 1)]) for i in range(12)]
    fields = [F('bridge'), F('tipo')]
    assert rc.optional_fields(fields, recs) == ['bridge']
    fills, unresolved = rc.plan_fills(fields, recs)
    assert fills == [] and unresolved == []


def test_empty_measure_column_is_not_optional():
    recs = [R(i, {'area_mq': None}, {'area': 10.0 + i}) for i in range(12)]
    assert rc.optional_fields([F('area_mq', numeric=True)], recs) == []


def test_names_and_codes_are_never_copied_from_neighbours():
    names = [R(i, {'nome': f'Quartiere {i:02d}'}) for i in range(1, 6)]
    names.append(R(9, {'nome': None}, neighbours=[(1, 1), (2, 1)]))
    fills, unresolved = rc.plan_fills([F('nome')], names)
    assert fills == [] and unresolved == [(9, 'nome')]
    codes = [R(i, {'cad': c}) for i, c in enumerate(['A6B00E0001080000', 'A6B00E0001080000', 'AE8B1D0001080000',
                                                      '9FD3100001080000B', '9FD3100001080000B'])]
    codes.append(R(9, {'cad': None}, neighbours=[(0, 1), (1, 1), (2, 1)]))
    fills, _ = rc.plan_fills([F('cad')], codes)
    assert fills == []


def test_osm_and_overture_tags_mostly_filled_are_still_optional():
    # 'name' on 8 of 12 railway segments: normal in OpenStreetMap, not 4 errors
    recs = [R(i, {'osm_id': i, 'railway': 'rail', 'name': 'Westbahn' if i < 8 else None}) for i in range(12)]
    fields = [F('osm_id', numeric=True), F('railway'), F('name')]
    assert rc.open_data_schema(f.name for f in fields)
    assert rc.optional_fields(fields, recs) == ['name']
    # the same column in an ordinary layer is a real gap
    plain = [R(i, {'tipo': 'rail', 'name': 'Westbahn' if i < 8 else None}) for i in range(12)]
    assert rc.optional_fields([F('tipo'), F('name')], plain) == []
    assert rc.open_data_schema(['id', 'subtype', 'class', 'source', 'num_floors'])      # Overture buildings
    assert not rc.open_data_schema(['id', 'nome', 'classe'])
