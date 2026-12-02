"""Compare two source roots on unmodified Blender capture_nearest_candidates packets.

Run with --base ROOT --candidate ROOT --packets DIR --output NEW_DIR. Each
scene is DIR/scene-name/capture.json. Timings start before validation and
normalization, with fresh measurement caches. Exact pair audits are untimed.
"""
import argparse
import hashlib
import json
from fractions import Fraction
from pathlib import Path
import statistics
import subprocess
import sys
import time


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                                      separators=(',', ':')).encode()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf8')


def square(key):
    return Fraction(key[0], key[1]) * Fraction(2) ** key[2]


def worker(source):
    sys.path.insert(0, str(source.resolve()))
    from human_eye_plugin import surface_proximity, task_query
    from human_eye_plugin.auto_router import _validated_scene
    from human_eye_plugin.runtime_identity import runtime_identity
    from human_eye_plugin.scene_cache import SpatialSceneCache
    require(Path(task_query.__file__).resolve().is_relative_to(source.resolve()), 'mixed source')
    identity = runtime_identity()
    host_sha = next(f['sha256'] for f in identity['source_files'] if f['path'] == 'human_eye_plugin/blender_host.py')
    print(json.dumps({'runtime': identity['source_sha256'], 'host': host_sha, 'files': len(identity['source_files'])}),
          flush=True)
    for line in sys.stdin:
        request = json.loads(line)
        packet = json.loads(Path(request['packet']).read_bytes())
        work = {}
        checkpoint = lambda stage: None
        if request['audit']:
            _, meshes, _ = _validated_scene(packet['capture'], _surface_nearest_capture=True, _annotate_scene=False)
            by_id = {m.object_id: m for m in meshes}
            focal = by_id.pop(packet['focal_id'])
            pairs = {}
            for oid, peer in sorted(by_id.items()):
                res = surface_proximity.measure_surface_proximity(focal, peer, checkpoint, retain_exact_rank=True,
                                                                 retain_witness_triangles=True)
                pairs[oid] = dict(key=res.get('_exact_distance_sq'), full_sha256=digest(res),
                                  solver=res['work']['solver_path'])
        start = time.perf_counter_ns()
        result = task_query.surface_nearest_result(packet, SpatialSceneCache(), checkpoint,
                                                  diagnostics=work, _identity=identity)
        ns = time.perf_counter_ns() - start
        output = dict(ns=ns, answer=digest(result), kernels=work['kernel_calls'])
        if request['audit']:
            output.update(result=result, pairs=pairs, proofs=work.get('pretree_exclusions', {}))
        print(json.dumps(output, allow_nan=False), flush=True)


def raw_lower(a, b, proof):
    def points(mesh):
        used = {i for face in mesh['faces'] for i in face}
        return [tuple(map(Fraction, mesh['vertices'][i])) for i in used]
    sides = points(a), points(b)
    def gap(axis):
        vals = [[sum(x*y for x, y in zip(axis, pt)) for pt in side] for side in sides]
        return max(0, min(vals[0])-max(vals[1]), min(vals[1])-max(vals[0]))
    if proof['method'] == 'referenced_aabb':
        return sum(gap(axis)**2 for axis in ((1,0,0), (0,1,0), (0,0,1)))
    axis = proof['axis']
    require(proof['method'] == 'witness_axis' and any(axis), 'invalid axis proof')
    return gap(axis)**2 / Fraction(sum(x*x for x in axis))


def audit(packet, a, b, host_sources=None):
    require(a['pairs'] == b['pairs'], 'exact per-pair result or full work ledger changed')
    old, new, proofs = a['result'], b['result'], b['proofs']
    require(old.keys() == new.keys(), 'result field set')
    for k in old.keys() - {'binding', 'coverage', 'excluded'}:
        require(old[k] == new[k], 'public field changed: ' + k)
    bindings = [dict(v['binding'], runtime_source_sha256=None) for v in (old, new)]
    if host_sources is not None:
        require([v.pop('host_source_sha256') for v in bindings] == host_sources, 'runtime host sources')
    require(bindings[0] == bindings[1], 'source binding')
    require(all(proofs.get(oid) == value for oid, value in a['proofs'].items()), 'existing proof changed')
    added = proofs.keys() - a['proofs'].keys()
    c, d = old['coverage'], new['coverage']
    require(d == dict(c, distance_valid=c['distance_valid']-len(added),
                      strictly_excluded=c['strictly_excluded']+len(added)), 'coverage delta')
    require(d['targets_excluding_focal'] == d['strictly_excluded']+d['distance_valid']+d['unresolved'],
            'coverage accounting')
    require([row for row in new['excluded'] if row['object_id'] not in added] == old['excluded'],
            'existing exclusions changed')
    require({row['object_id'] for row in new['excluded']} ==
            set(proofs) | {row['object_id'] for row in old['excluded']}, 'exclusion IDs')
    by_id = {m['object_id']: m for m in packet['capture']['meshes']}
    for oid, proof in proofs.items():
        lower, upper = square(proof['lower_sq_key']), square(proof['upper_sq_key'])
        require(proof['upper_peer_id'] not in proofs and
                upper == square(a['pairs'][proof['upper_peer_id']]['key']), 'incumbent identity')
        require(oid not in old['best_known_ids'] and
                square(a['pairs'][oid]['key']) >= lower > upper, 'strict inequality')
        require(raw_lower(by_id[packet['focal_id']], by_id[oid], proof) == lower, 'raw vertex oracle')


def paired(rows):
    savings = [100*(1 - r['candidate']/r['base']) for r in rows]
    return dict(base_ms=statistics.median(r['base'] for r in rows)/1e6,
                candidate_ms=statistics.median(r['candidate'] for r in rows)/1e6,
                paired_reduction_pct=statistics.median(savings), faster=sum(s > 0 for s in savings),
                rounds=len(rows))


def compare_captures(packets, host_sources):
    normalized = []
    for packet, host_sha in zip(packets, host_sources):
        require(packet['binding']['host_source_sha256'] == host_sha, 'captured host source')
        scene = packet['capture']
        if 'capture_state' in scene:
            state = dict(scene['capture_state'])
            instance = state.pop('instance_id')
            require(type(instance) is str and len(instance) == 32 and all(c in '0123456789abcdef' for c in instance),
                    'resident instance identity')
            scene = dict(scene, capture_state=state)
        normalized.append(dict(packet, binding=dict(packet['binding'], host_source_sha256=None),
                               capture=scene))
    require(normalized[0] == normalized[1], 'native geometry, directory or capture metadata changed')


def compare(args):
    args.output.mkdir(parents=True, exist_ok=False)
    children = {}
    identities, scenes = {}, {}
    def call(arm, path, audit_pairs=False):
        p = children[arm]
        p.stdin.write(json.dumps(dict(packet=str(path.resolve()), audit=audit_pairs)) + '\n')
        p.stdin.flush()
        ans = p.stdout.readline()
        require(ans, f'{arm} worker exited while evaluating {path}')
        return json.loads(ans)
    try:
        for arm, root in [('base', args.base), ('candidate', args.candidate)]:
            p = subprocess.Popen([sys.executable, '-I', '-B', '-u', str(Path(__file__).resolve()),
                                  '--worker', str(root.resolve())], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 text=True, encoding='utf8')
            children[arm] = p
            identities[arm] = json.loads(p.stdout.readline())
        require(identities['base']['runtime'] == args.base_sha256, 'baseline source identity')
        if args.candidate_sha256:
            require(identities['candidate']['runtime'] == args.candidate_sha256, 'candidate source identity')
        packets = sorted(args.packets.glob('*/capture.json'))
        require(packets and args.rounds > 0, 'supply at least one capture and one pair')
        for path in packets:
            label = path.parent.name
            other = args.candidate_packets / label / 'capture.json' if args.candidate_packets else path
            paths = {'base': path, 'candidate': other}
            packet = json.loads(path.read_bytes())
            host_sources = [identities[k]['host'] for k in paths]
            if args.candidate_packets:
                compare_captures((packet, json.loads(other.read_bytes())), host_sources)
            a, b = call('base', path, True), call('candidate', other, True)
            save(args.output / (label + '-audit.json'), dict(base=a, candidate=b))
            audit(packet, a, b, host_sources)
            raw = []
            for i in range(args.rounds):
                order = ['base', 'candidate'] if i % 2 == 0 else ['candidate', 'base']
                row = dict(order=order)
                for arm in order:
                    value = call(arm, paths[arm])
                    expected = a if arm == 'base' else b
                    require(value['answer'] == expected['answer'] and value['kernels'] == expected['kernels'],
                            'repeated result or kernel count drifted')
                    row[arm] = value['ns']
                raw.append(row)
            scenes[label] = dict(packet_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), raw_ns=raw,
                                 candidate_packet_sha256=hashlib.sha256(other.read_bytes()).hexdigest(),
                                 timing=paired(raw), baseline_kernels=a['kernels'], candidate_kernels=b['kernels'],
                                 pair_parity=len(a['pairs']), proofs=len(b['proofs']))
            save(args.output / 'comparison.json', dict(identity=identities, scenes=scenes))
            print(label, scenes[label]['timing'], flush=True)
    finally:
        for p in children.values():
            p.stdin.close()
            try:
                status = p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
                raise
            require(status == 0, 'worker did not close cleanly')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', type=Path)
    parser.add_argument('--base', type=Path)
    parser.add_argument('--candidate', type=Path)
    parser.add_argument('--packets', type=Path)
    parser.add_argument('--candidate-packets', type=Path, help='Matching captures acquired from the candidate host itself.')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--rounds', type=int, default=12)
    parser.add_argument('--base-sha256', default='589f9fdc068fcf1607caba4dbf4acc7e9122be4ee44852548fc2a03b38828288')
    parser.add_argument('--candidate-sha256')
    options = parser.parse_args()
    if options.worker:
        worker(options.worker)
    else:
        compare(options)
