"""Check ordinary authorization, strict no-write and unchanged optics before posting."""
from intake101 import Path, ROOT, OLD, checked, read, pin, save


def forecast(path):
    q = read(path/'FORECAST.json')['value']
    c = q['protection_choice']
    assert q['read_only'] and q['writes'] == 0 and q['trial_unused']
    assert c['selected'] is None and not c['trial_started']
    assert not q['colour_edit_authorized'] and not q['strict_photo_constraint']
    assert c['conditions']['material_and_improvement']['met'] is True
    assert c['conditions']['exact_photo']['met'] is False
    out = c['original_lighting_outside_box']
    measurement = q['surround_reference']
    assert out['closer_only'] == out['changed_pixels'] > 0
    assert not measurement['cache_hit'] and measurement['renders_completed'] == 6
    return measurement


def summary():
    cases = []
    for pos, (trial, strict, cold) in enumerate((('p1','s1','s01'), ('e2','p2','s02'), ('pf','sf','full'))):
        paths = [ROOT / f'engineering/b_{arm}_001/texture' for arm in (trial,strict)]
        m, n = map(forecast, paths)
        assert m['views'] == n['views'] and m['material'] == n['material']
        assert m['selected_photo_box'] == n['selected_photo_box']
        if pos < 2:
            once = read(ROOT/'intake/BASELINE.json')['original_effect'][cold]['rows'][-1]
            assert once['actual_arguments']['box'] == m['selected_photo_box']
        else:
            old = read(OLD/'engineering/b_f_005/texture/FORECAST.json')['value']['surround_reference']
            for key in ('views','material','selected_photo_box','inline_image_bytes','linked_image_bytes','renders_completed'):
                assert old[key] == m[key]
        selection = read(paths[1]/'STRICT_DECISION.json')['value']
        assert selection['trial_unused'] and not selection['temporary_live_colour_write'] and not selection['writes']
        assert selection['strict_photo_constraint'] and selection['reason'] == 'original_light_pixels_changed_outside_box'
        result = read(paths[0]/'RESULT.json')
        assert result['status'] == ('trial_reverted' if pos else 'trial_saved_verified')
        assert len(read(paths[0]/'DRAFT_ORIGINALS.json')['value']['originals_delivery']['files']) == 4
        path = ROOT / f'fixture/E_{cold}_001/COLD_CHECK.json'
        proof = read(path)
        assert proof['all_actual_owners_inside'] and proof['same_state_and_active_layer_pixels_exact']
        assert proof['native_changed'] == m['material']['proposed_texels']
        assert not any(proof['zero_bounce_and_base_only_outside'].values())
        cases.append(dict(selection=m['selected_photo_box'], original_effect=m['views']['front']['regions']['outside_box'],
                          identity=pin(path), actual_terminal=result['status'],strict=selection,
                          receipts=[pin(d/'RESULT.json') for d in paths]))
    app = ROOT/'consumer/QUALIFICATION.json'
    records = read(app)
    assert records['identical_visible_catalogue_except_opaque_session_id']
    probes = []
    for i, row in enumerate(records['verified']):
        checked(row)
        path = Path(row['path']).with_name('APP_ZERO_MODEL_ATTESTATION.json')
        a = read(path)
        assert a['fs_sandbox'] == 'read-only' and a['query_only']
        assert ('commit' in a['editable_ops']) == (i != 1)
        assert a['strict_selected'] == bool(i)
        assert a['closes']['app']['exit_code'] == 0
        if i == 0:
            assert [k['status'] for k in a['actual_business']] == [
                'appearance_gallery','appearance_assessed','previewed','preview_view','reviewed','saved','verified']
            assert a['actual_business'][3]['actual_png_blocks'] == 4
            checked(a['delivery'])
        else:
            assert [k['status'] for k in a['actual_business']] == [
                'appearance_gallery','appearance_assessed','colour_preview_refused']
            assert not a['delivery']
        probes.append(pin(path))
    return {'three_boxes':cases, 'independent_apps':probes, 'qualification':pin(app),
            'policy_control':pin(ROOT/'fixture/SIGNED_POLICY_001.json'),
            'app_cold_check':pin(ROOT/'fixture/APP_001/COLD_CHECK.json'),
            'controller_regressions':pin(ROOT/'intake/CLIENT_GUARDS.json')}


if __name__ == '__main__':
    save(summary(), 'ORDINARY_AND_APP.json')
