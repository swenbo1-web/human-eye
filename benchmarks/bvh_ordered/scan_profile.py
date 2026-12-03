"""Replay indexed native full scans and time disjoint outcome classes on a pinned installation."""
import argparse
from collections import Counter
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import runpy
import statistics
import sys
from time import perf_counter_ns
from unittest.mock import patch


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def load_fixture(archive, index, summary, case, window):
    from human_eye_plugin.scene_residency import SceneDeltaDecoder
    def read(path):
        data = (archive / path).read_bytes()
        check(hashlib.sha256(data).hexdigest() == index[path], 'frozen input ' + path)
        return data
    folder = f'field/{case}/{window}'
    slot = folder + '/' + json.loads(read(folder + '/accepted.json'))['attempt']
    setup = json.loads(read(slot + '/result.json'))
    arm = 'candidate'
    first = 1 + 4 * setup['order'].index(arm)
    wire = []
    for i in range(first, first + 3):
        raw = read(f'{slot}/native/call_{i}/stdout.txt')
        check(raw.startswith(b'HUMAN_EYE_BLENDER_MCP:'), 'native envelope')
        wire.append(json.loads(raw.split(b':', 1)[1])['result'])
    check(wire[-1]['capture']['protocol'] == 'single-read-surface-scan-v1' and
          wire[-1]['capture']['binding']['host_source_sha256'] == summary['installs'][arm]['host'], 'scan host')
    expected = json.loads(read(f'{slot}/{arm}/answers.json'))['scan_first']
    work = [evt['task_work'] for raw in read(f'{slot}/{arm}/audit.jsonl').splitlines()
            if (evt:=json.loads(raw))['event'] == 'observe'][2]
    decoder = SceneDeltaDecoder()
    for data in wire:
        captured = decoder.apply(data)
    return captured, decoder.surface_scan_dependencies(captured), expected, work


def replay(fixture, identity, mode):
    from human_eye_plugin import scene_cache, surface_scan, surface_proximity as s, task_query, surface_geometry
    packet, dependencies, original, audit = fixture
    pair_function = task_query._surface_pair_measurement
    measured = {}
    active = {}
    depths = Counter()
    records = []
    names = {tuple(r['object_ids']): r for r in audit['dispositions']}
    def pair(left, right, cache, checkpoint, **kwargs):
        nonlocal active
        ids = (left.object_id, right.object_id)
        active = dict(ns=Counter(), calls=Counter())
        signature = hashlib.sha256()
        if mode == 'parity':
            def stamp(stage):
                signature.update(stage.encode() + b'\0')
        else:
            stamp = checkpoint
        start = perf_counter_ns()
        result = pair_function(left, right, cache, stamp, **kwargs)
        elapsed = perf_counter_ns() - start
        entry = names[ids]
        valid = result['measurement_valid']
        check(valid and result['distance_m'] == entry['distance_m'], 'real pair distance')
        category = ('zero' if result['distance_m'] == 0 else 'positive') if entry['status']=='measured_match' else 'nonmatch'
        check(category != 'nonmatch' or entry['status']=='measured_nonmatch', 'resolved scan')
        key = json.dumps(ids, separators=(',', ':'))
        work = kwargs['diagnostics']['surface_work']
        check(work == audit['pairs'][key]['surface_work'], 'all charged pair counts')
        result_hash = digest(result)
        if mode == 'parity':
            measured[key] = [result_hash, signature.hexdigest()]
        records.append(dict(category=category, route=work['solver_path'], elapsed_ns=elapsed,
                            ns=active['ns'], calls=active['calls'], counts={k:v for k,v in work.items()
                            if k in ('mesh_cache_hits','mesh_cache_misses','mesh_cache_tree_builds',
                                     'mesh_cache_tree_reuses','work_units','narrow_phase_pairs')}))
        return result

    def timer(fn, name):
        def timed(*args, **kwargs):
            if depths[name]:
                return fn(*args, **kwargs)
            depths[name] += 1
            start = perf_counter_ns()
            try:
                return fn(*args, **kwargs)
            finally:
                elapsed = perf_counter_ns() - start
                depths[name] -= 1
                active['ns'][name] += elapsed
                active['calls'][name] += 1
        return timed

    cache = scene_cache.SpatialSceneCache(max_bytes=2*1024*1024)
    work = {}
    with ExitStack() as stack:
        stack.enter_context(patch.object(task_query,'_surface_pair_measurement',pair))
        targets = []
        if mode == 'coarse':
            targets = [(s,n) for n in ('_pair_from_mesh_cache','_nearest_tree','_nearest_linear','_publish_points',
                       '_build_fast_triangles','_translate_triangles','_translate_bvh','_compile_bvh_node')]
            targets.append((surface_geometry, '_bvh_from_flat_bounds'))
        if mode == 'narrow':
            targets = [(s,n) for n in ('_nearest_pair','_intersection_with_planes','_plane_slice','_clip_coplanar',
                                         '_point_edges','_point_faces','_edge_edges')]
        for owner, name in targets:
            stack.enter_context(patch.object(owner, name, timer(getattr(owner, name), name)))
        start = perf_counter_ns()
        result = surface_scan.surface_scan_result(packet, cache, lambda stage: None, diagnostics=work,
                                                  _identity=identity, _dependencies=dependencies)
        total = perf_counter_ns()-start
    # Service attaches its loaded-generation status and transport trace outside the reducer.
    expected = {k:v for k,v in original.items() if k!='trace_id'}
    expected['binding'] = {k:v for k,v in expected['binding'].items() if k in result['binding']}
    expected['binding']['runtime_source_sha256'] = identity['source_sha256']
    check(result == expected and work['dispositions'] == audit['dispositions'], 'full archived response and dispositions')
    check(len(records) == audit['kernel_calls'] == work['kernel_calls'] and work['cache_hits']==0, 'pair completeness')
    classes = {}
    for row in records:
        bucket = classes.setdefault(row['category'], dict(pairs=0, ns=0, routes=Counter(),
                    phases_ns=Counter(), calls=Counter(), counts=Counter()))
        bucket['pairs'] += 1
        bucket['ns'] += row['elapsed_ns']
        bucket['routes'][row['route']] += 1
        bucket['phases_ns'].update(row['ns'])
        bucket['calls'].update(row['calls'])
        bucket['counts'].update(row['counts'])
    return dict(mode=mode, reducer_ns=total, classes=classes, pair_signatures=measured)


def continuation(fixture, identity, limits=(0,1,17,512)):
    from human_eye_plugin.scene_cache import SpatialSceneCache
    from human_eye_plugin.surface_scan import surface_scan_result
    packet,dependencies,original,audit=fixture
    progress={}
    cache=SpatialSceneCache(max_bytes=2*1024*1024)
    rows=[]
    for limit in limits:
        signature=hashlib.sha256()
        def checkpoint(stage):
            signature.update(stage.encode()+b'\0')
        diagnostics={}
        result=surface_scan_result(packet,cache,checkpoint,diagnostics=diagnostics,_identity=identity,
                                  _dependencies=dependencies,_progress=progress,max_new_pairs=limit)
        summarized=dict(result,binding=dict(result['binding'],runtime_source_sha256=None))
        check(diagnostics['kernel_calls']<=limit,'budget ceiling')
        rows.append(dict(limit=limit,status=result['status'],coverage=result['coverage'],
                         result_sha256=digest(summarized),checkpoints_sha256=signature.hexdigest(),
                         new_calls=diagnostics['kernel_calls'],continuation_hits=diagnostics['continuation_hits']))
    check([r['status'] for r in rows]==['partial']*(len(limits)-1)+['complete'] and
          result['matches']==original['matches'] and result['coverage']==original['coverage']
          and sum(r['new_calls'] for r in rows)==audit['kernel_calls'],'partial through completion')
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('archive','release','output'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--source',required=True)
    parser.add_argument('--modes',nargs='+',default=['plain','coarse','narrow','parity'])
    parser.add_argument('--continuation',action='store_true')
    args=parser.parse_args()
    launcher=runpy.run_path(str(args.release/'admin/target_runtime_entry.py'))
    binding=launcher['validate_binding'](expected_python=sys.executable)
    sys.path.insert(0,binding['module_root'])
    identity,_=launcher['verify_imported_runtime'](binding)
    check(identity['source_sha256']==args.source and len(identity['source_files'])==147,'pinned installation')
    receipt=Path(__file__).with_name('055_RESULTS.json')
    summary=json.loads(receipt.read_bytes())
    index_bytes=(args.archive/summary['raw']['index']).read_bytes()
    check(hashlib.sha256(index_bytes).hexdigest()==summary['raw']['field_index_sha256'],'055 input seals')
    index=json.loads(index_bytes)
    result=dict(source=args.source,archive_sha256=summary['raw']['field_index_sha256'],cases={})
    for case in ('G60_scan','Assembly_scan'):
        groups=[]
        result['cases'][case]=groups
        for i in range(4):
            fixture=load_fixture(args.archive,index,summary,case,i+1)
            if args.continuation:
                groups.append(dict(window=i+1,continuation=continuation(fixture,identity)))
                continue
            modes=args.modes[i%len(args.modes):]+args.modes[:i%len(args.modes)]
            rows=[replay(fixture,identity,mode) for mode in modes]
            groups.append(dict(window=i+1, rows=rows))
        for mode in ([] if args.continuation else args.modes):
            r=[next(x for x in g['rows'] if x['mode']==mode) for g in groups]
            print(case,mode,round(statistics.median(x['reducer_ns'] for x in r)/1e6,2),
                  {k:round(statistics.median(x['classes'][k]['ns'] for x in r)/1e6,2) for k in r[0]['classes']},flush=True)
    args.output.write_bytes((json.dumps(result,indent=2,allow_nan=False)+'\n').encode())


if __name__=='__main__':
    main()
