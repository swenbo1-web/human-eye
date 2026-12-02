"""Independent read-only 034 native/custody audit and optimistic 036 lower bound."""
from __future__ import annotations

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np


ROOT = Path('D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034')
CONTRACT_BLOB = '1ad3e28de48444c69dcb2f76b4719c5d97c99c71'
ALIGNMENT_MM = 0.002
EDGE_FRACTION = 0.55
POINT_CAP_RADIUS_FRACTION = 0.12


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def pin(path):
    with path.open('rb') as source:
        digest = file_digest(source, 'sha256').hexdigest()
    return {'path': str(path), 'sha256': digest, 'bytes': path.stat().st_size}


def digest(*arrays):
    signature = sha256()
    for array in arrays:
        signature.update(repr((array.dtype.str, array.shape)).encode('ascii'))
        signature.update(array.tobytes(order='C'))
    return signature.hexdigest()


def mask(indices, size):
    result = np.zeros(size, dtype=bool)
    result[indices] = True
    return result


def relax(values, pairs, edge_cost):
    """Synchronous edge relaxation computes the minimum upper bound over all paths."""
    i, j = pairs.T
    for iteration in range(1, len(i) + 2):
        updated = values.copy()
        np.minimum.at(updated, i, values[j] + edge_cost)
        np.minimum.at(updated, j, values[i] + edge_cost)
        if np.array_equal(values, updated):
            return updated, iteration
        values = updated
    raise ValueError('simple-path convergence failed')


def reachable(pairs, seeds, admissible, *, terminals=None):
    """Independent mask flood over native edges. Read-only hard vertices are terminal."""
    i, j = pairs[admissible[pairs].all(axis=1)].T
    visited = mask(seeds, len(admissible)) & admissible
    while True:
        frontier = visited if terminals is None else visited & ~terminals
        next_visit = visited.copy()
        next_visit[i[frontier[j]]] = True
        next_visit[j[frontier[i]]] = True
        if np.array_equal(next_visit, visited):
            return visited
        visited = next_visit


def visible_native(world, triangles, point_rows, ray, scale_mm):
    """Independent orthogonal reduction of the parallel oblique rays to 2D triangles.

    The archived native Blender scene rays cover the selected point/center on both
    endpoints. This independent check also scans the full native skin (including any
    nearer lobe of the same object) for every requested point at both endpoints.
    """
    front = -np.asarray(ray['direction_world'])
    front /= np.linalg.norm(front)
    basis = np.eye(3)[np.argmin(np.abs(front))]
    right = np.cross(front, basis)
    right /= np.linalg.norm(right)
    up = np.cross(front, right)
    coords = world @ np.stack((right, up, front), axis=1)
    t = coords[triangles]
    low, high = t[:, :, :2].min(axis=1), t[:, :, :2].max(axis=1)
    a, b, c = t.transpose(1, 0, 2)
    q, r = b - a, c - a
    determinant = q[:, 0] * r[:, 1] - q[:, 1] * r[:, 0]
    regular = np.abs(determinant) > 1e-20
    max_gaps = []
    seen = []
    for point in point_rows:
        x, y, z = point @ np.stack((right, up, front), axis=1)
        selection = np.flatnonzero(regular & (low[:, 0] <= x + 1e-11) & (high[:, 0] >= x - 1e-11)
                                   & (low[:, 1] <= y + 1e-11) & (high[:, 1] >= y - 1e-11))
        dx, dy = x - a[selection, 0], y - a[selection, 1]
        s = (dx * r[selection, 1] - dy * r[selection, 0]) / determinant[selection]
        g = (q[selection, 0] * dy - q[selection, 1] * dx) / determinant[selection]
        inside = (s >= -1e-8) & (g >= -1e-8) & (s + g <= 1 + 1e-8)
        zhit = a[selection, 2] + s * q[selection, 2] + g * r[selection, 2]
        gap = (zhit[inside] - z) * scale_mm
        reference_hit = np.any(np.abs(gap) <= 1e-7)
        foremost = float(gap.max()) if gap.size else None
        max_gaps.append(foremost)
        seen.append(bool(reference_hit and foremost <= ALIGNMENT_MM))
    return np.asarray(seen), max_gaps


def capacity(cost, allowance):
    return int(np.searchsorted(np.cumsum(np.sort(cost)), allowance, side='right'))


def verify(case):
    begin = perf_counter_ns()
    p = ROOT / 'engineering' / 'candidate_001' / f'{case}_open'
    inputs = [p / f'{state}_ARRAYS.npz' for state in ('ORIGINAL_NATIVE', 'SELECTED_MEDIUM', 'ACTUAL_TRIAL')]
    snapshots = []
    for path in inputs:
        with np.load(path, allow_pickle=False) as data:
            snapshots.append(dict(data))
    raw, medium, trial = snapshots
    for native in snapshots:
        matrix = native['matrix']
        assert np.array_equal(native['world'], native['evaluated'] @ matrix[:3, :3].T + matrix[:3, 3])
        assert not native['foreground_world'].size
        for key in ('matrix', 'source_matrix', 'triangles', 'loops', 'polygons', 'source', 'object_frame'):
            assert np.array_equal(native[key], raw[key])
        for key in ('triangles', 'loops', 'polygons'):
            assert np.array_equal(native[key], native[f'source_{key}'])

    config_path = p / 'LIVE_CENTER_TRANSITION_032.json'
    config = read(config_path)['local_refine']
    measure = config['measurement']
    registration = config['registration']
    permission = config['center_permission']
    input_blend = pin(Path(config['input_blend']))
    reference_pin = pin(Path(measure['reference']['path']))
    reference_blend = pin(Path(measure['reference']['source_blend']))
    ref = read(Path(reference_pin['path']))
    assert reference_pin['sha256'] == measure['reference']['sha256']
    assert reference_blend['sha256'] == ref['source_blend_sha256']
    assert input_blend['sha256'] == config['input_sha256']
    assert ref['schema'] == 'human-eye-dent-reference-v1'
    assert ref['correspondence'] == 'same_source_native_vertex' and ref['layer'] == 'evaluated_main_skin'
    assert np.array_equal(ref['matrix_world'], raw['matrix'])
    assert ref['frame'] == raw['object_frame'].tolist() == registration['frame']
    assert ref['units_m'] == registration['units_m']
    assert ref['object_name'] == registration['object_name'] and not ref['pose_keys']
    assert not json.loads(raw['key_metadata'].item())
    assert ref['topology_sha256'] == digest(raw['triangles'], raw['loops'], raw['polygons'])

    triangles = raw['triangles']
    original, chosen, actual = (data['world'] for data in snapshots)
    reference = np.asarray(ref['positions_world'])
    assert reference.shape == original.shape and np.isfinite(reference).all()
    n = len(original)
    triangle_index = registration['source_triangle']
    seed = triangles[triangle_index]
    assert seed.tolist() == registration['source_vertices']
    assert raw['loops'][triangle_index].tolist() == registration['source_corner_loops']
    assert raw['polygons'][triangle_index].item() == registration['source_polygon']
    bary = np.asarray(registration['barycentric'])
    axis = np.asarray(registration['view_direction_outward'])
    axis /= np.linalg.norm(axis)
    a, b, c = reference[seed]
    outward_normal = np.cross(b - a, c - a)
    assert outward_normal @ axis >= .25 * np.linalg.norm(outward_normal) > 0
    scale_mm = registration['units_m'] * 1000
    registered = mask(registration['transition_vertices'], n)
    inspect = mask(permission['inspection_vertices'], n)
    permitted = mask(permission['vertices'], n)
    protections = {role: mask(ids, n) for role, ids in registration['hard_regions'].items()}
    hard = np.logical_or.reduce(list(protections.values()))
    assert not (registered & hard).any()
    inside_inspection = inspect & registered & ~hard
    ids = np.flatnonzero(inside_inspection)
    edges = np.unique(np.sort(triangles[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0)
    lengths = np.linalg.norm(original[edges[:, 0]] - original[edges[:, 1]], axis=1) * scale_mm
    enrolled_pairs = registered[edges].all(axis=1)
    boundary = mask(edges[registered[edges].sum(axis=1) == 1].ravel(), n) & registered
    initial_geodesic = np.full(n, np.inf)
    anchor = np.asarray(registration['point_world'])
    initial_geodesic[seed] = np.linalg.norm(original[seed] - anchor, axis=1) * scale_mm
    assert np.linalg.norm(anchor - bary @ original[seed]) * scale_mm <= ALIGNMENT_MM
    distance, geodesic_iterations = relax(initial_geodesic, edges[enrolled_pairs], lengths[enrolled_pairs])
    radius = registration['max_radius_m'] * 1000
    support = registered & ~boundary & (distance < radius)

    reference_dist = np.linalg.norm(reference - bary @ reference[seed], axis=1) * scale_mm
    connected = reachable(edges, seed, reference_dist <= measure['read_radius_mm'], terminals=hard)
    within_write_radius = registered & ~hard & (reference_dist <= radius)
    upper_cut = measure['tolerance_mm'] + measure['evidence_error_mm'] + ALIGNMENT_MM
    lower_cut = measure['tolerance_mm'] - measure['evidence_error_mm'] - ALIGNMENT_MM
    thresholds = {'tolerance': measure['tolerance_mm'], 'confirmed_outside': upper_cut,
                  'confirmed_within': lower_cut}
    residuals = []
    qualifies = []
    visibility = []
    center_depth = []
    witness_pins = []
    for positions, ray_name in ((chosen, 'ACTUAL_SELECTED_MEDIUM_RAY_DECODED.json'),
                                (actual, 'ACTUAL_TRIAL_RAY_DECODED.json')):
        ray_path = p / ray_name
        witness_pins.append(pin(ray_path))
        scene_ray = read(ray_path)
        probes = np.vstack((positions[ids], bary @ positions[seed]))
        visible, gaps = visible_native(positions, triangles, probes, registration['visibility_ray'], scale_mm)
        assert visible[-1], 'analytical native center lacks source hit'
        for name, target in (('center', bary @ positions[seed]), ('target', positions[scene_ray['target_vertex']])):
            witness = scene_ray[name]
            assert witness['owner'] == registration['object_name']
            assert witness['polygon'] in witness['expected_native_polygons']
            assert np.allclose(witness['point_world'], target, atol=1e-14, rtol=0)
            assert witness['position_mismatch_mm'] <= ALIGNMENT_MM
        delta = (reference - positions) * scale_mm
        signed = delta @ axis
        lateral = np.linalg.norm(delta - signed[:, None] * axis, axis=1)
        native_comparable = inside_inspection & connected & within_write_radius & (lateral <= measure['lateral_limit_mm'])
        qualifies.append(native_comparable & mask(ids[visible[:-1]], n))
        residuals.append(signed)
        center_depth.append(float(bary @ signed[seed]))
        visibility.append({'native_visible_points': int(visible[:-1].sum()), 'foremost_gap_mm_max': max(v for v in gaps if v is not None),
                           'scene_ray_center_and_target': scene_ray})

    old_signed, current_signed = residuals
    old_ok, current_ok = qualifies
    both = old_ok & current_ok
    # Every potential writer in these frozen fixtures has a baseline visibility row.
    # If a future input lacks coverage here, the source must not narrow its envelope.
    write_nominal = permitted & support & within_write_radius & connected
    assert not (write_nominal & ~inside_inspection).any(), 'permissions extend beyond sampled inspection'
    write_connected = reachable(edges, seed, write_nominal & old_ok)
    writable = write_connected & (old_signed > upper_cut)

    old_vector = (chosen - original) * scale_mm
    new_vector = (actual - chosen) * scale_mm
    total_vector = old_vector + new_vector
    old_dose = old_vector @ axis
    new_dose = new_vector @ axis
    new_movement = np.linalg.norm(new_vector, axis=1)
    total_movement = np.linalg.norm(total_vector, axis=1)
    moved = np.any(trial['evaluated'] != medium['evaluated'], axis=1)
    budget = float(permission['extra_total_mm'])
    cap = POINT_CAP_RADIUS_FRACTION * radius
    i, j = edges.T
    max_gradient = float((np.linalg.norm(total_vector[i] - total_vector[j], axis=1)
                          / np.maximum(lengths, 1e-9)).max())
    assert not (moved & ~writable).any() and not (moved & ~inside_inspection).any()
    assert new_movement.sum() <= budget and new_movement.max() <= cap and total_movement.max() <= 2 * cap
    assert max_gradient <= EDGE_FRACTION and new_dose.min() >= 0

    # Projection is a safe relaxation of the vector-displacement rules. Ceilings
    # disregard overshoot and the requested half-center constraint; omitting a
    # constraint can only increase hypothetical reach. A 2 μm outward slack is
    # added to adjustable ceilings and final proof bounds, while required movement
    # is rounded toward zero. Fixed points retain their exact archived dose.
    ceiling = old_dose.copy()
    ceiling[writable] = np.minimum(old_dose[writable] + cap, 2 * cap) + ALIGNMENT_MM
    incident = writable[edges].any(axis=1)
    upper, iterations = relax(ceiling, edges[incident], EDGE_FRACTION * np.maximum(lengths[incident], 1e-9))
    optimistic = np.maximum(0.0, upper - old_dose + ALIGNMENT_MM)
    formerly_outside = both & (old_signed > upper_cut)
    required = np.maximum(0.0, old_signed - upper_cut - ALIGNMENT_MM)
    proof_impossible = formerly_outside & (required > optimistic)
    remaining_possibilities = formerly_outside & ~proof_impossible
    possible_budget = capacity(required[remaining_possibilities], budget)
    minimum_remaining = int(formerly_outside.sum()) - possible_budget
    actual_remaining = int((both & (current_signed > upper_cut)).sum())
    # A second, looser proof independently checks the sensitivity to widening
    # every native-edge bound rather than only padding each final point bound.
    loose_upper, _ = relax(ceiling + (~writable) * ALIGNMENT_MM, edges[incident],
                           EDGE_FRACTION * np.maximum(lengths[incident], 1e-9) + ALIGNMENT_MM)
    loose_impossible = formerly_outside & (~writable | (required > loose_upper - old_dose))
    loose_possible = capacity(required[formerly_outside & ~loose_impossible], budget + ALIGNMENT_MM)
    every_edge_padded_minimum = int(formerly_outside.sum()) - loose_possible
    assert 0 <= every_edge_padded_minimum <= actual_remaining
    assert not (proof_impossible & (current_signed <= upper_cut)).any()
    assert not (loose_impossible & (current_signed <= upper_cut)).any()
    assert 0 <= minimum_remaining <= actual_remaining
    algebra_complete_ns = perf_counter_ns()

    # Ordinary receipt correlation is separate from deriving this independent bound.
    live = read(p / 'READ_DETECTION_POINTS.json')['result']['transition_detection']
    live_preview = read(p / 'ACTUAL_TRANSITION_PREVIEW.json')['result']['transition']
    assert np.flatnonzero(writable).tolist() == live_preview['writable_vertices']
    assert abs(live_preview['actual_extra_mm'] - new_movement.sum()) < 1e-12
    assert live_preview['extra_total_limit_mm'] == budget
    assert live_preview['extra_peak_cap_mm'] == cap and live_preview['cumulative_peak_cap_mm'] == 2 * cap
    for row in live['points']:
        idx = row['source_vertex']
        assert (row['before_signed_residual_mm'] is not None) == old_ok[idx]
        assert (row['signed_residual_mm'] is not None) == current_ok[idx]
        if old_ok[idx]:
            assert abs(row['before_signed_residual_mm'] - old_signed[idx]) < 1e-9
        if current_ok[idx]:
            assert abs(row['signed_residual_mm'] - current_signed[idx]) < 1e-9
        assert row['within_authorized_write_support'] == bool(writable[idx] and both[idx])
    assert sorted(v['source_vertex'] for v in live['points']) == ids.tolist()
    assert abs(center_depth[0] - live['center']['before_target_depth_mm']) < 1e-9
    assert abs(center_depth[1] - live['center']['target_depth_mm']) < 1e-9
    assert actual_remaining == live['residual_counts']['remaining_dent']
    assert int(both.sum()) == live['inspection_counts']['both_qualified']
    assert int(moved.sum()) == live['motion']['moved_vertices']
    confirmed = both & ((np.abs(old_signed) - np.abs(current_signed)) > 2 * (upper_cut - measure['tolerance_mm']))
    assert int(confirmed.sum()) == live['residual_counts']['confirmed_improved']

    reopen_path = p / 'PRODUCT_REOPEN.json'
    reopen = read(reopen_path)
    native_path = Path(reopen['verification']['readback_record'])
    reopened = read(native_path)
    saved = pin(Path(reopen['save_receipt']['path']))
    assert reopen['verified'] and reopen['saved_file_unchanged']
    assert saved['sha256'] == reopen['saved_file']['sha256'] == reopen['save_receipt']['saved_sha256']
    assert reopened['pid'] != reopen['save_receipt']['saved_host_pid'] and all(reopened['checks'].values())
    position_pins = reopened['last_stroke']['evaluated_positions_sha256_by_weight']
    for choice, native in zip(('0/0', '1/0', '1/1'), snapshots, strict=True):
        assert position_pins[choice] == sha256(native['evaluated'].tobytes(order='C')).hexdigest()
    assert position_pins['restored_1/1'] == position_pins['1/1']
    states = reopened['last_stroke']['geometry_by_weight']
    assert states['1/0'] == live['binding']['selected_geometry_sha256'] == permission['selected_geometry_sha256']
    assert states['1/1'] == live['binding']['evaluated_geometry_sha256']
    assert live['binding']['approved_reference_sha256'] == reference_pin['sha256']
    assert live['binding']['file_sha256'] == input_blend['sha256']

    upper_chunks = {str(int(idx)): {'before_mm': float(old_signed[idx]), 'trial_mm': float(current_signed[idx]),
                                   'min_extra_to_threshold_mm': float(required[idx]),
                                   'max_optimistic_extra_mm': float(optimistic[idx]),
                                   'independent_writable': bool(writable[idx]),
                                   'impossible_by_ceiling': bool(proof_impossible[idx])}
                    for idx in np.flatnonzero(both)}
    return {'status': 'pass', 'case': case, 'counts': {'inside': len(ids), 'both_qualified': int(both.sum()),
            'before_only': int((old_ok & ~current_ok).sum()), 'current_only': int((current_ok & ~old_ok).sum()),
            'neither_qualified': int((inside_inspection & ~(old_ok | current_ok)).sum()),
            'before_dent': int(formerly_outside.sum()), 'after_dent': actual_remaining,
            'after_within_tolerance': int((current_ok & (abs(current_signed) <= lower_cut)).sum()),
            'after_overshoot': int((current_ok & (current_signed < -upper_cut)).sum()),
            'confirmed_improved': int(confirmed.sum()), 'moved': int(moved.sum()),
            'outside_permission_motion': int((moved & ~writable).sum()),
            'outside_inspection_motion': int((moved & ~inside_inspection).sum()),
            'protected_motion': {key: int((moved & protected).sum()) for key, protected in protections.items()},
            'writable': int(writable.sum()), 'original_geodesic_support': int(support.sum())},
            'center_depth_mm': center_depth, 'native_visibility': visibility, 'thresholds_mm': thresholds,
            'actual_motion': {'total_mm': float(new_movement.sum()), 'peak_mm': float(new_movement.max()),
                              'cumulative_peak_mm': float(total_movement.max()), 'native_edge_gradient': max_gradient},
            'lower_bound': {'minimum_remaining_points': minimum_remaining,
                            'minimum_remaining_points_with_every_edge_also_padded': every_edge_padded_minimum,
                            'minimum_remaining_points_budget_only': int(formerly_outside.sum()) - capacity(required[formerly_outside], budget),
                            'min_total_move_mm_no_rounding_slack': float((old_signed[formerly_outside] - upper_cut).sum()),
                            'min_total_move_mm_rounded_down': float(required[formerly_outside].sum()),
                            'additional_total_permission_mm': budget, 'per_step_cap_mm': cap, 'cumulative_cap_mm': 2 * cap,
                            'physical_axial_gradient_max': EDGE_FRACTION, 'outward_relaxation_mm': ALIGNMENT_MM,
                            'impossible_by_scope_caps_and_edges': int(proof_impossible.sum()),
                            'impossible_fixed': int((proof_impossible & ~writable).sum()),
                            'possible_point_cap_from_leftover_relaxed_subset': possible_budget,
                            'joint_feasibility_of_other_points': 'unknown',
                            'same_budget_replanned_from': 'saved medium 1/0, not chosen stroke 1/1',
                            'rows_on_both_endpoint_scope_only': upper_chunks},
            'custody': {'pose': ref['frame'], 'signed_axis_world': axis.tolist(), 'matrix': raw['matrix'].tolist(),
                        'native_geometry_digests_by_weight': states, 'saved_file': saved,
                        'write_pid': reopen['save_receipt']['saved_host_pid'], 'actual_independent_reopened_pid': reopened['pid'],
                        'input_blend': input_blend, 'reference': reference_pin, 'reference_blend': reference_blend,
                        'basis': [pin(path) for path in (*inputs, config_path, reopen_path, native_path,
                                  p / 'READ_DETECTION_POINTS.json', p / 'ACTUAL_TRANSITION_PREVIEW.json')],
                        'independent_scene_rays': witness_pins},
            'time': {'all_in_ns': perf_counter_ns() - begin,
                     'row_math_and_native_projection_with_input_load_ns': algebra_complete_ns - begin,
                     'synchronous_geodesic_iterations': geodesic_iterations, 'synchronous_envelope_iterations': iterations}}


def controls():
    runs = ROOT.parent
    run23 = runs / 'M6-PLUGIN-DENT-MEASURE-AND-VIEW-023' / 'runtime' / 'measure_003'
    run24 = runs / 'M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024'
    run33 = runs / 'M6-PLUGIN-REFINE-POINT-VISIBILITY-033'

    def receipt(leaf, filename, wire_check):
        path = leaf / filename
        rx = leaf / 'ordinary' / 'RX.jsonl'
        tx = leaf / 'ordinary' / 'TX.jsonl'
        raw = read(path)
        payload = raw.get('result', raw.get('business', raw.get('body', raw)))
        reply_ids = []
        for line in rx.read_text(encoding='utf-8-sig').splitlines():
            if wire_check not in line:
                continue
            message = json.loads(line)
            for row in message.get('result', {}).get('content', ()):
                if row['type'] != 'text':
                    continue
                try:
                    business = json.loads(row['text'])
                except json.JSONDecodeError:
                    continue
                if business == payload:
                    reply_ids.append(message['id'])
        assert reply_ids, path
        sent = [json.loads(line) for line in tx.read_text(encoding='utf-8-sig').splitlines()]
        calls = [row for row in sent if row.get('id') in reply_ids]
        assert len(calls) == len(reply_ids) and all(row.get('method') == 'tools/call' for row in calls), path
        return payload, {'receipt': pin(path), 'ordinary_rx': pin(rx), 'ordinary_tx': pin(tx),
                         'ordinary_jsonrpc_ids': reply_ids}

    normal = {}
    for name in ('face_s86_samepose', 'richie_s40_samepose'):
        value, evidence = receipt(run23 / name, 'MEASURE.json', 'classification_threshold_mm')
        region = value['statistics']['permitted_write_region']
        assert value['status'] == 'measured' and value['writes'] == 0 and value['target_depth_mm'] == 0
        assert region['known'] == region['within_tolerance'] and region['remaining_dent'] == region['overshoot'] == 0
        normal[name] = {**evidence, 'center_mm': value['target_depth_mm'], 'region': region}

    overshoot = {}
    for leaf in (run23 / 'richie_s37_samepose', run24 / 'runtime' / 'archive_replay_001' / 'known_over'):
        value, evidence = receipt(leaf, 'MEASURE.json', 'classification_threshold_mm')
        region = value['statistics']['permitted_write_region']
        assert value['status'] == 'measured' and value['writes'] == 0 and value['target_depth_mm'] < 0
        assert region['known'] == region['overshoot'] == 4 and region['remaining_dent'] == 0
        overshoot[leaf.name] = {**evidence, 'center_mm': value['target_depth_mm'], 'region': region}

    wind_path = run24 / 'wind_engineering_001'
    wind, wind_evidence = receipt(wind_path, 'SELECTED_MEASURE.json', 'no_authorized_corresponding_reference')
    preview, preview_evidence = receipt(wind_path, 'SELECTED_PREVIEW.json', wind['evaluated_geometry_sha256'])
    review, review_evidence = receipt(wind_path, 'SELECTED_REVIEW.json', wind['evaluated_geometry_sha256'])
    assert wind['status'] == 'target_depth_unknown' and wind['target_depth_mm'] is None
    assert wind['writes'] == wind['coverage_known'] == 0
    assert wind['preview_ref'] == preview['preview_ref'] == review['preview_ref']
    assert wind['evaluated_geometry_sha256'] == preview['evaluated_geometry_sha256'] == review['evaluated_geometry_sha256']
    checks = review['checks']
    assert checks['status'] == 'pass' and preview['affected_control_vertices'] == checks['actual_changed_vertices']
    assert checks['outside_support_changes'] == 0 and all(x == 0 for x in checks['hard_position_changes'].values())
    wind_summary = {'measure': wind_evidence, 'preview': preview_evidence, 'review': review_evidence,
                    'status': wind['status'], 'reason': wind['reason'], 'target_depth_mm': None,
                    'verified_motion': {key: checks[key] for key in ('actual_changed_vertices', 'actual_max_mm',
                                                                     'hard_position_changes', 'outside_support_changes')}}

    static, static_evidence = receipt(run33 / 'engineering' / 'candidate_verified' / 'face_point_only',
                                      'READ_DETECTION_POINTS.json', 'foreground_native_surface')
    stat = static['transition_detection']
    assert stat['inspection_counts']['both_qualified'] == 209 and stat['inspection_counts']['neither_qualified'] == 1
    missing = [row for row in stat['points'] if row['classification'] == 'unknown']
    assert len(missing) == 1 and missing[0]['before_signed_residual_mm'] is None
    assert missing[0]['signed_residual_mm'] is None and not missing[0]['within_authorized_write_support']
    static_summary = {**static_evidence, 'inspection': stat['inspection_counts'], 'unqualified_point': missing[0]}

    wrong, wrong_evidence = receipt(ROOT / 'engineering' / 'regressions_001' / 'face_wrong_layer', 'WRONG_LAYER.json',
                                    'local_refine_bind_requires_registered_shape_key_and_protections')
    assert wrong['status'] == 'error' and not wrong['host_mutation_started']

    rejected = {}
    for name in ('face', 'richie'):
        leaf = ROOT / 'engineering' / 'candidate_001' / f'{name}_fixed_on_trial_ray'
        result, re = receipt(leaf, 'ACTUAL_TRANSITION_PREVIEW.json', 'local_refine_transition_actual_write_visibility_unverified')
        old, oe = receipt(leaf, 'REJECTED_REVIEW.json', 'local_refine_preview_reference_expired')
        remain, me = receipt(leaf, 'READ_RETAINED_MEDIUM.json', 'accepted_draft')
        revert, ve = receipt(leaf, 'REVERT_RETAINED_MEDIUM.json', 'base_evaluated_geometry_exact')
        assert result['status'] == 'no_repair' and result['selected_draft_restored_exactly']
        historical = result['rejected_trial']
        assert historical['transiently_written'] and not historical['is_current']
        assert historical['preview_ref'] != result['preview_ref'] == remain['preview_ref'] == revert['preview_ref']
        assert old['status'] == 'error' and 'local_refine_preview_reference_expired' in old['error']
        assert remain['evaluated_geometry_sha256'] == result['evaluated_geometry_sha256']
        assert remain['transition_detection']['binding']['phase'] == 'accepted_draft'
        assert remain['transition_detection']['motion']['moved_vertices'] == 0
        assert revert['status'] == 'reverted' and revert['base_evaluated_geometry_exact']
        rejected[name] = {'ordinary_rejection': re, 'expired_preview_refusal': oe, 'accepted_read': me, 'revert': ve,
                          'rejected_preview_ref': historical['preview_ref'], 'accepted_preview_ref': remain['preview_ref'],
                          'rejected_reason': result['reason'], 'rejected_geometry': historical['evaluated_geometry_sha256'],
                          'restored_accepted_geometry': remain['evaluated_geometry_sha256'],
                          'reverted_base_geometry': revert['evaluated_geometry_sha256']}

    history = run33 / 'history_001'
    historic = {}
    for name in ('face', 'richie'):
        value, evidence = receipt(history / f'ordinary_B_{name}', 'ACTUAL_HISTORICAL_REVIEW.json',
                                  'exact_endpoint_visibility_unavailable')
        case = value['transition_detection']
        center = case['center']
        assert case['read_only'] and case['writes'] == 0 and case['binding']['historical_trial']
        assert center['classification'] == center['before_classification'] == 'unknown'
        assert center['target_depth_mm'] is None and center['before_target_depth_mm'] is None
        historic[name] = {**evidence, 'binding': case['binding'], 'center': center}
    return {'normal': normal, 'signed_overshoot': overshoot, 'fengchi_no_reference': wind_summary,
            'statically_occluded_point': static_summary, 'wrong_layer': {**wrong_evidence, 'error': wrong['error']},
            'after_write_rejection_and_restore': rejected, 'historical_read_only': historic}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--controls', action='store_true')
    args = parser.parse_args()
    assert args.output.parent.is_dir() and not args.output.exists()
    result = {'status': 'pass', 'contract_git_blob': CONTRACT_BLOB}
    if args.controls:
        result['controls'] = controls()
    else:
        result['cases'] = {case: verify(case) for case in ('face', 'richie')}
    with args.output.open('x', encoding='utf-8') as sink:
        json.dump(result, sink, indent=2)
        sink.write('\n')


if __name__ == '__main__':
    main()
