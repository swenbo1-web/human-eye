"""Recompute live candidate exclusions using Fraction and frozen native-array digests."""

from __future__ import annotations

import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from struct import pack


RAW = Path('D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002')
PRIOR = RAW.parent / 'M6-R3-PAIR-PARALLEL-001'
SOURCE_SHAS = {
    'G508': '8af298a58b9f84527852fc2536289507757f53484c9bdce54989c8d109d76b04',
    'D48': 'e603dad8d0f47e5d5983d54698d282416348153b4278bb9a43af978be91c69bb',
}
FAMILIES = ('G508', 'D48', 'B02')


def require(ok, label):
    if not ok:
        raise ValueError(label)


def load(path):
    return json.loads(path.read_bytes())


def pin(path):
    blob = path.read_bytes()
    return {'path': path.resolve().as_posix(), 'bytes': len(blob), 'sha256': sha256(blob).hexdigest()}


def packed(rows, fmt):
    digest = sha256()
    for row in rows:
        digest.update(pack(fmt, *row))
    return digest.hexdigest()


def native(family):
    if family in SOURCE_SHAS:
        source = PRIOR / 'serial/exports' / (family + '_NEAREST_TASKS.json')
        require(pin(source)['sha256'] == SOURCE_SHAS[family], 'native_source_identity')
        rows = {}
        for call in load(source)['tasks']:
            for side in ('left', 'right'):
                mesh = call[side]
                candidate = dict(name=mesh['name'], verts=mesh['vertices'], faces=mesh['faces'])
                oid = mesh['object_id']
                require(oid not in rows or rows[oid] == candidate, 'changed_archive_geometry')
                rows[oid] = candidate
    else:
        archive = RAW.parent / 'M6-038-NEAREST-WINDOWS-SPAWN/archive/ASSEMBLY_FROZEN.json'
        prior = load(archive)['source_refs']['actual_native_original']
        source = Path(prior['path'])
        require(all(pin(source)[k] == prior[k] for k in ('bytes', 'sha256')), 'native_assembly_identity')
        rows = {m['object_id']: dict(name=m['name'], verts=m['evaluated']['vertices_world_m'],
                                  faces=m['evaluated']['triangles']) for m in load(source)['objects']}
    return source, rows


def archived_bindings(family):
    if family in SOURCE_SHAS:
        old = PRIOR / 'serial/attempt_001' / family
        packet = old / 'diagnostic/client/DIAGNOSTIC/PACKET_001.json'
        return old / 'BEFORE.json', load(packet)['packet']['binding'], packet
    old = RAW.parent / 'M6-049-R3-FINAL-REPLACEMENT/g60_b02'
    snapshot = load(old / 'PLAN.json')['cases']['B02']['old_actual_before']
    binding = old / 'B02/main_001/G01-AF/F/CELL.json'
    return Path(snapshot['path']), load(binding)['rows'][0]['result']['binding'], binding


def bind_native(snapshot, reference, source_rows, family):
    geometry = load(snapshot)
    require(geometry['main_thread'] and not geometry['background'], 'actual_live_native_read')
    expected = geometry['geometry']
    old = load(reference)
    keys = ('local_sha256', 'world_sha256', 'triangles_sha256', 'matrix', 'visible')
    world_order_discrepancy = []
    for mesh in source_rows.values():
        ref = expected[mesh['name']]
        vertices, faces = mesh['verts'], mesh['faces']
        require(len(vertices) == ref['vertices'] and len(faces) == ref['triangles'], 'native_size')
        require(all(ref[key] == old['geometry'][mesh['name']][key] for key in keys),
                'fresh_vs_archived_native_scene_changed')
        require(packed(faces, '<iii') == ref['triangles_sha256'], 'native_triangles_changed')
        if packed(vertices, '<ddd') != ref['world_sha256']:
            world_order_discrepancy.append(mesh['name'])
    if family == 'B02':
        require(not world_order_discrepancy, 'assembly_world_array_changed')
    points = {
        oid: tuple(tuple(map(Fraction, mesh['verts'][j])) for j in sorted({i for f in mesh['faces'] for i in f}))
        for oid, mesh in source_rows.items()
    }
    return points, world_order_discrepancy


def squared_from_key(key):
    n, d, e = key
    return Fraction(n, d) * Fraction(2) ** e


def interval(points, axis):
    values = [sum(value * component for value, component in zip(point, axis)) for point in points]
    return min(values), max(values)


def gap(a, b):
    return max(Fraction(0), b[0] - a[1], a[0] - b[1])


def mathematical_bound(kind, receipt, a, b, seed):
    scale = Fraction(2) ** receipt['common_exp']
    if kind == 'pretree_root_aabb':
        aa = [interval(a, axis) for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
        bb = [interval(b, axis) for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
        require(tuple(aa) == tuple(tuple(map(Fraction, row)) for row in receipt['box_a'])
                and tuple(bb) == tuple(tuple(map(Fraction, row)) for row in receipt['box_b']),
                'independent_AABB_mismatch')
        bound = sum(gap(x, y) ** 2 for x, y in zip(aa, bb))
        require(bound == receipt['aabb_gap_sq_int'] * scale ** 2, 'independent_aabb_gap')
        return bound
    require(kind == 'pretree_root_axis', 'unknown_proof_kind')
    axis = receipt['axis']
    squared = sum(component * component for component in axis)
    require(squared == receipt['axis_norm_sq'] > 0, 'independent_axis_norm')
    # Validate the selected direction independently from the displayed points.
    # Its components do not supply the exact upper distance in this reducer.
    delta = [Fraction(y) - Fraction(x) for x, y in zip(seed['point_a_world'], seed['point_b_world'])]
    require(any(delta) and all(axis[i] * delta[j] == axis[j] * delta[i]
                              for i, j in ((0, 1), (0, 2), (1, 2))),
            'axis_not_from_current_witness')
    ai, bi = interval(a, axis), interval(b, axis)
    require(ai == tuple(v * scale for v in receipt['target_interval'])
            and bi == tuple(v * scale for v in receipt['peer_interval']), 'independent_interval')
    measured_gap = gap(ai, bi)
    require(measured_gap == receipt['gap_int'] * scale, 'independent_projection_gap')
    return measured_gap ** 2 / squared


def row_audit(path, row, source_rows, points, old_binding):
    body = row['result']
    audit = path.parent / 'client/AUDIT.jsonl'
    events = [json.loads(line) for line in audit.read_bytes().splitlines()]
    matches = [e for e in events if e['event'] == 'observe' and e.get('trace_id') == body['trace_id']]
    require(len(matches) == 1, 'live_business_trace_binding')
    event, = matches
    diag = event['task_work']
    proof_log = diag['preproof']
    binding = body['binding']
    require(all(binding[k] == old_binding[k] for k in ('host_source_sha256', 'directory_sha256')),
            'source_or_directory_exclusion_staging_changed')
    runtime = event['runtime_identity']['build_id']
    require(runtime == 'sha256:' + binding['runtime_source_sha256'], 'runtime_binding')
    require(proof_log['source_binding'] == {k: binding[k] for k in ('scene_fingerprint', 'directory_sha256')},
            'geometry_binding')
    proofs = proof_log['certificates']
    require(len(proofs) == proof_log['certified_strictly_excluded']
            and len(proofs) + proof_log['catalog_strictly_excluded'] == body['coverage']['strictly_excluded'],
            'coverage')
    ids = {p['excluded_object_id'] for p in proofs}
    require(len(ids) == len(proofs) and set(diag['pairs']).isdisjoint(ids), 'proof_count_or_measured_as_excluded')
    focal = body['focal']['id']
    require(source_rows[focal]['name'] == body['focal']['name'], 'focal_identity')
    rows = []
    for value in proofs:
        cert = value['proof_receipt']
        inc, excluded = value['incumbent_object_id'], value['excluded_object_id']
        epoch = value['axis_epoch']
        require(1 <= epoch <= len(proof_log['current_incumbents']), 'missing_current_incumbent')
        seed = proof_log['current_incumbents'][epoch - 1]
        require(seed['measured_object_id'] == inc and seed['upper_bound_sq_key'] == cert['upper_bound_sq_key'],
                'incumbent_receipt')
        require(inc < excluded and diag['pairs'][inc]['surface_pair_count'] == 1
                and not diag['pairs'][inc]['surface_pair_cache_hit']
                and diag['pairs'][inc]['surface_work']['work_units'] > 0, 'incumbent_not_current_prior_exact_work')
        require(cert['strict_inequality_verified'] is True, 'certificate_not_strict')
        kind = value['proof_kind']
        if kind == 'pretree_root_axis':
            require(cert['axis_epoch'] == epoch and cert['axis_source_peer_id'] == inc, 'axis_epoch_mismatch')
        upper = squared_from_key(cert['upper_bound_sq_key'])
        lower = mathematical_bound(kind, cert, points[focal], points[excluded], seed)
        require(lower > upper >= 0, 'strict_guard_independent_failure')
        rows.append(dict(excluded=excluded, excluded_name=source_rows[excluded]['name'],
                         incumbent=inc, incumbent_name=source_rows[inc]['name'],
                         proof_kind=kind, exact_lower_sq=str(lower), exact_upper_sq=str(upper)))
    return dict(cold_reply=pin(path), audit=pin(audit), trace_id=event['trace_id'],
                source_binding=proof_log['source_binding'], native_scope_objects=len(points),
                proofs=rows, count=len(rows))


def main(args):
    result = {'status': 'pass', 'rows': {}, 'sources': {},
              'upper_scope': 'exact stock key in current trace bound to a prior actual measured pair; no stock solver rerun',
              'geometry_scope': 'archived actual ordered host arrays use the same host source and directory. Fresh QA world/local/matrix and triangulation digests match archived same-path QA native snapshots. The 036 QA ordered multiply/add and ordinary host sum() can round differently on rotated coordinates; mismatched direct world digest rows are explicit. All actual proof intervals are recomputed over archived ordinary host operands (G508/D48) or exact direct matched world rows (B02).'}
    families = ('G508',) if args.control else FAMILIES
    for family in families:
        source, meshes = native(family)
        result['sources'][family] = pin(source)
        group = args.main / family if not args.control else args.main
        snapshot = group / 'BEFORE.json'
        old_snapshot, old_binding, old_binding_file = archived_bindings(family)
        points, differences = bind_native(snapshot, old_snapshot, meshes, family)
        slots = ([group / 'B' / 'CELL.json'] if args.control else
                 [group / f'round_{i:02d}' / 'B' / 'CELL.json' for i in range(1, 5)])
        records = []
        for path in slots:
            cell = load(path)
            if not args.control:
                require(cell['valid'], 'missing_live_primary_cell')
            label = 'nearest' if args.control else 'cold'
            row, = [r for r in cell['rows'] if r['label'] == label]
            records.append(row_audit(path, row, meshes, points, old_binding))
        result['rows'][family] = {'snapshot': pin(snapshot), 'archived_native_QA_snapshot': pin(old_snapshot),
                                  'archived_ordinary_capture_binding': pin(old_binding_file),
                                  'separately_ordered_world_arithmetic_direct_digest_difference': differences,
                                  'records': records,
                                  'proof_count': sum(r['count'] for r in records)}
    result['total_certificates'] = sum(r['proof_count'] for r in result['rows'].values())
    with args.output.open('x', encoding='utf8', newline='\n') as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)
        stream.write('\n')
    print(json.dumps({'receipt': pin(args.output), 'certificates': result['total_certificates']}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('main', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--control', action='store_true')
    a = parser.parse_args()
    require(a.main.resolve().is_relative_to(RAW.resolve())
            and a.output.resolve().is_relative_to((RAW / 'candidate').resolve()), 'scope')
    main(a)
