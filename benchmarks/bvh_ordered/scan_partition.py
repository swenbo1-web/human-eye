"""Time alternative partitions of already independent BVH jobs on real Windows processes."""
import argparse
from contextlib import ExitStack
import ctypes
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns
from unittest.mock import patch
import _winapi

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from adaptive_pool import Pool, bind, check, digest, merge, solve
from adaptive_router import bucket, split
from adaptive_study import Archive, rotating, write
from field import monitored
from scan_admission_study import fresh_cache, observe, verify_native, weighted_blocks
from scan_profile import load_fixture


def layout(name, tickets, width, meshes, costs):
    if name == 'two_pairs':
        lanes = [[] for _ in range(width)]
        for start in range(0, len(tickets), 2):
            lanes[(start//2) % width].extend(tickets[start:start+2])
        return lanes
    if name == 'continuous':
        weights = [costs[bucket(meshes, ticket)] for ticket in tickets]
        return weighted_blocks(tickets, weights, min(width, len(tickets)))
    check(name == 'round_robin', 'known partition')
    return split(tickets, width)


def panel_fixture(root, pin):
    from human_eye_plugin.scene_residency import SceneDeltaDecoder
    hashes = json.loads((root/'HOLDOUT_INDEX.json').read_bytes())
    def read(name):
        raw = (root/'holdout'/name).read_bytes()
        check(hashlib.sha256(raw).hexdigest() == hashes[name], name)
        return raw
    decoder = SceneDeltaDecoder()
    for idx in range(1,4):
        wire = read(f'native/call_{idx}/stdout.txt')
        check(wire.startswith(b'HUMAN_EYE_BLENDER_MCP:'), 'native envelope')
        packet = decoder.apply(json.loads(wire.split(b':',1)[1])['result'])
    check(packet['binding']['host_source_sha256'] == pin['host'], 'held-out host binding')
    answers = json.loads(read('base/answers.json'))
    audit = [v['task_work'] for line in read('base/audit.jsonl').splitlines()
             if (v := json.loads(line))['event'] == 'observe'][2]
    return packet, decoder.surface_scan_dependencies(packet), answers['scan_first'], audit


def batch(fixture, identity):
    from human_eye_plugin.auto_router import _validated_scene
    run = observe(fixture, identity, fresh_cache(), {})
    verify_native(fixture, run)
    _, objects, _ = _validated_scene(fixture[0]['capture'], _surface_scan_capture=True, _annotate_scene=False)
    return dict(meshes={obj.object_id:obj for obj in objects}, tickets=[(i,*p) for i,p in enumerate(run.started)],
                expected=[run.completed[p] for p in run.started])


class Memory(ctypes.Structure):
    _fields_ = [('size',ctypes.c_ulong), ('faults',ctypes.c_ulong)] + [(name,ctypes.c_size_t) for name in
        ('peak','working','peak_paged','paged','peak_nonpaged','nonpaged','pagefile','peak_pagefile')]


def peak(handle):
    mem = Memory()
    mem.size = ctypes.sizeof(mem)
    check(ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(handle),ctypes.byref(mem),mem.size), 'peak RSS')
    return mem.peak


def cpu(handle):
    stamps = [ctypes.c_ulonglong() for _ in range(4)]
    check(ctypes.windll.kernel32.GetProcessTimes(ctypes.c_void_p(handle),*(ctypes.byref(t) for t in stamps)),
          'process CPU clock')
    return (stamps[2].value + stamps[3].value) * 100


def child_handles(pool, stack):
    values = []
    for worker in pool.ready:
        handle = _winapi.OpenProcess(0x0410, False, worker['pid'])
        stack.callback(_winapi.CloseHandle, handle)
        values.append(handle)
    return values


def trial(plan, case, width, policy, costs, shared=None):
    tickets = case['tickets']
    deadline = perf_counter_ns() + 60_000_000_000
    owned = None
    with ExitStack() as stack:
        handles = child_handles(shared, stack) if shared else []
        cpu_before = sum(map(cpu, handles))
        parent_before = process_time_ns()
        start = perf_counter_ns()
        try:
            if width == 1:
                rows, metrics = solve(case['meshes'], tickets, deadline)
                messages = [dict(rows=rows, metrics=metrics)]
            else:
                if shared is None:
                    owned = Pool(plan, width, deadline)
                    handles = child_handles(owned, stack)
                lanes = layout(policy, tickets, width, case['meshes'], costs)
                messages = (owned or shared).query(lanes, case['meshes'], deadline)
            ordered = merge(tickets, messages)
            receipt = perf_counter_ns() - start
            peaks = list(map(peak, handles))
        finally:
            if owned is not None:
                owned.close()
        closed = perf_counter_ns() - start
        cpu_ns = process_time_ns()-parent_before + sum(map(cpu, handles))-cpu_before
    check([digest(v) for v, _ in ordered] == case['expected'], 'complete ordered results, witnesses and work')
    metrics = [msg['metrics'] for msg in messages]
    return dict(receipt_ns=receipt, close_ns=closed if owned else None, cpu_ns=cpu_ns,
                worker_peaks_bytes=peaks, ranks=len(ordered), slowest_ns=max(m['end_ns']-m['start_ns'] for m in metrics),
                tx_bytes=sum(m.get('tx_bytes',0) for m in metrics), rx_bytes=sum(m.get('rx_bytes',0) for m in metrics),
                returncodes=owned.returncodes if owned else [])


def tree_counts(cases, costs):
    from human_eye_plugin import surface_geometry
    build = surface_geometry._bvh_from_flat_bounds
    counts = {}
    for case_name, case in cases.items():
        for width in (1,2,4):
            for policy in (('round_robin',) if width == 1 else ('round_robin','two_pairs','continuous')):
                lanes = layout(policy, case['tickets'], width, case['meshes'], costs)
                with patch.object(surface_geometry, '_bvh_from_flat_bounds', wraps=build) as spy:
                    for lane in lanes:
                        rows, _ = solve(case['meshes'], lane, perf_counter_ns()+60_000_000_000)
                        check(all(digest(v) == case['expected'][i] for i,_,_,v,_ in rows), 'tree-count parity')
                counts[f'{case_name}/{width}/{policy}'] = spy.call_count
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    previous = json.loads((HERE/'057_RESULTS.json').read_bytes())
    plan = previous['plan']
    spec = root/'POOL_PLAN.json'
    arms = ['round_robin','two_pairs','continuous']
    settings = dict(release=plan['release'], installed=plan['installed'], arms=arms, windows=8,
                    primary='ready/4, >=5% paired versus round_robin and >=6/8 for both G60 and Assembly',
                    light='Panels and one-pair control, max(2 ms, 5%) paired overhead',
                    checks='ready and new process lifecycles, 1/2/4, ordered whole result digests')
    if not spec.exists():
        write(spec, settings)
    check(json.loads(spec.read_bytes()) == settings, 'frozen pool plan')
    identity = bind(plan['release'], plan['installed'])
    archive = Archive(plan)
    baseline = json.loads((HERE/'056_RESULTS.json').read_bytes())
    cases = {name:batch(load_fixture(archive.root,archive.hashes,baseline,case,5),identity)
             for name,case in [('G60','G60_first'),('Assembly','Assembly_first')]}
    cases['Panels'] = batch(panel_fixture(root, plan['installed']), identity)
    cases['One'] = dict(cases['Assembly'], tickets=cases['Assembly']['tickets'][:1],
                        expected=cases['Assembly']['expected'][:1])
    costs = previous['model']['bucket_ms']
    if not (root/'BUILDS.json').exists():
        write(root/'BUILDS.json', tree_counts(cases,costs))
    for i in range(settings['windows']):
        out = root/f'pool_{i+1:02d}.json'
        if out.exists():
            continue
        attempt = 0
        while not out.exists():
            attempt += 1
            folder = root/'pool'/f'{i+1}_{attempt}'
            if folder.exists():
                continue
            folder.mkdir(parents=True)
            trials, closes = {}, []
            with monitored(root, folder) as samples:
                for width in rotating([1,2,4],i):
                    for thermal in (rotating(['ready','cold'],i) if width > 1 else ['direct']):
                        pool = Pool(spec,width,perf_counter_ns()+60_000_000_000) if thermal == 'ready' else None
                        try:
                            for j, name in enumerate(rotating(list(cases),i+width)):
                                for policy in (rotating(arms,i+j) if width > 1 else ['round_robin']):
                                    key = f'{thermal}/{width}/{name}/{policy}'
                                    trials[key] = trial(spec,cases[name],width,policy,costs,pool)
                        finally:
                            if pool:
                                pool.close()
                                closes.append(pool.returncodes)
            row = dict(trials=trials, ready_closes=closes, occupancy=str(folder.relative_to(root)),
                       oracles={k:digest(v['expected']) for k,v in cases.items()})
            write(folder/'result.json', row)
            if not any(s['external'] for s in samples):
                write(out, row)
                print('Verified pool window',i+1,flush=True)


if __name__ == '__main__':
    main()
