"""Small current-reducer controls. No private score file, GUI, or model use."""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
from pathlib import Path
import sys
import time
from types import SimpleNamespace


HERE = Path(__file__).resolve().parent
VERIFICATION = HERE.parents[1]
RUN = Path('D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002/candidate')
BASE_PINS = RUN.parents[1] / 'M6-049-R3-FINAL-REPLACEMENT/candidate/PINS.json'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def boot_arm(arm):
    pins = json.loads((BASE_PINS if arm == 'A' else RUN / 'PINS.json').read_bytes())
    bootstrap = load('_bound_nearest_control', pins['arm']['command_prefix'][-1])
    proof = bootstrap.validate_binding(expected_python=sys.executable)
    sys.path.insert(0, proof['module_root'])
    identity, _ = bootstrap.verify_imported_runtime(proof)
    assert identity['source_sha256'] == pins['source_sha256']
    return bootstrap, proof, identity


def main(arm, folder):
    folder.mkdir(parents=True, exist_ok=False)
    fixture = load('_nearest_control_fixture', VERIFICATION / 'm6_nearest_windows_spawn_038/admission_controls.py')
    bootstrap, proof, identity = boot_arm(arm)
    from human_eye_plugin import auto_router, live_service, scene_cache, task_query
    is_candidate = arm == 'B'

    def reduce(items, check=lambda stage: None, cache=None):
        work = {}
        packet = fixture.packet(identity, items)
        if cache is None:
            cache = scene_cache.SpatialSceneCache()
        result = task_query.surface_nearest_result(packet, cache, check, diagnostics=work, _identity=identity)
        return {'result': result, 'work': work, 'input': packet}

    rows = {}
    z_near = math.nextafter(1., math.inf)
    assert format(z_near * 1000, '.3f') == format(1000., '.3f')
    branch = [fixture.mesh('F'), fixture.mesh('P', 1.), fixture.mesh('Q', 1.),
              fixture.mesh('R', z_near), fixture.mesh('S', 2.)]
    row = rows['true_ties_adjacent_non_tie'] = reduce(branch)
    assert row['result']['nearest_ids'] == ['P', 'Q']
    assert row['result']['distance_m'] == 1.
    assert row['result']['coverage'] == {'targets_excluding_focal': 4,
        'distance_valid': 2 if is_candidate else 4, 'strictly_excluded': 2 if is_candidate else 0,
        'unresolved': 0}
    assert row['work']['kernel_calls'] == (2 if is_candidate else 4)
    if is_candidate:
        proofs = row['work']['preproof']['certificates']
        assert [value['excluded_object_id'] for value in proofs] == ['R', 'S']
        assert all(value['proof_kind'] == 'pretree_root_aabb' for value in proofs)

    def oblique(oid, displacement):
        item = fixture.mesh(oid)
        item['vertices'] = [[x + displacement, y, z + displacement]
                            for x, y, z in [(-1., 0., 1.), (1., 0., -1.), (-1., 1., 1.)]]
        item['pivot_world'] = [displacement, 0., displacement]
        return item

    row = rows['overlapping_aabbs_exact_axis_proof'] = reduce(
        [oblique('F', 0.), oblique('P', 0.0625), oblique('Q', 0.125)])
    assert row['result']['nearest_ids'] == ['P']
    if is_candidate:
        assert row['work']['preproof']['certificates'][0]['proof_kind'] == 'pretree_root_axis'
        assert row['result']['coverage']['strictly_excluded'] == 1

    row = rows['possibly_closer_unsupported_candidate'] = reduce(
        [fixture.mesh('F'), fixture.mesh('P', 1.), fixture.mesh('Q', .5, faces=4096),
         fixture.mesh('R', 2.)])
    assert row['result']['status'] == 'partial'
    assert row['result']['nearest_ids'] is None and row['result']['best_known_ids'] == ['P']
    assert row['result']['unresolved'] == {'Q': 'surface_geometry_work_limit'}
    assert row['result']['coverage']['strictly_excluded'] == (1 if is_candidate else 0)

    cache = scene_cache.SpatialSceneCache()
    row = rows['strict_exclusion_followed_by_current_named_pair'] = reduce(branch, cache=cache)
    _, meshes, _ = auto_router._validated_scene(row['input']['capture'],
            _surface_nearest_capture=True, _annotate_scene=False)
    by_id = {m.object_id: m for m in meshes}
    exact, work = fixture.pair({'task': task_query}, by_id['F'], by_id['R'], cache)
    assert exact['distance_m'] == z_near and exact['measurement_valid']
    assert work['surface_pair_cache_hit'] is (not is_candidate)
    row['named_pair_return'] = exact
    row['named_pair_work'] = work

    # A local allowance decision uses a fixture return; it must keep all pairs
    # on their original path, independently of the same real elapsed budget test.
    row = rows['optional_allowance_fallback'] = reduce(branch, check=lambda stage: .01)
    assert row['result']['coverage']['distance_valid'] == 4
    assert row['result']['coverage']['strictly_excluded'] == 0
    if is_candidate:
        assert row['work']['preproof']['deferrals']['parent_budget_reserve'] == 4

    config = dict(schema_version='1.0', enabled=True, observe_on_prompt=False,
        project_root=proof['module_root'], state_file=str(folder/'state.json'),
        audit_file=str(folder/'audit.jsonl'), request_budget_s=.12)
    fixture.save(folder/'CONFIG.json', config)
    service = live_service.LiveSpatialService(folder/'CONFIG.json', host=SimpleNamespace())
    work, observed = {}, {}
    boundary = ('surface_nearest_preproof_candidate_proof' if is_candidate
                 else 'before_surface_nearest_pair')
    calls = 0
    def deadline_checkpoint(stage):
        nonlocal calls
        if stage == boundary:
            calls += 1
            if calls == (1 if is_candidate else 2):
                while service._remaining_request_budget() > 0:
                    time.sleep(min(.007, service._remaining_request_budget()))
        return service._check_request_budget(stage)

    with service._request_budget() as budget:
        deadline = budget['deadline']
        try:
            task_query.surface_nearest_result(fixture.packet(identity, branch), scene_cache.SpatialSceneCache(),
                deadline_checkpoint, diagnostics=work, _identity=identity)
        except live_service.RequestBudgetError as exc:
            observed = dict(type=type(exc).__name__, detail=exc.diagnostic,
                            same_deadline=budget['deadline'] == deadline, completed_kernel_calls=work['kernel_calls'])
        else:
            raise AssertionError('original deadline refused to expire')
    assert observed['same_deadline'] and work['kernel_calls'] == 1
    if is_candidate:
        assert not work['preproof']['certificates']
    rows['real_elapsed_original_deadline_no_result'] = dict(observed=observed, work=work)

    for key, row in rows.items():
        fixture.save(folder/(key+'.json'), row)
    bootstrap.verify_imported_runtime(proof)
    receipt = fixture.save(folder/'RESULTS.json', dict(status='pass', cases=list(rows),
        source_sha256=identity['source_sha256'], source_files=len(identity['source_files']),
        scope='synthetic source-equivalent reducer controls; no live/production performance claim'))
    print(json.dumps(receipt))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('arm', choices=('A','B'))
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    if not args.folder.resolve().is_relative_to(RUN.resolve()):
        raise ValueError('output outside current private candidate run')
    main(args.arm, args.folder)
