"""Fixed independent-call A/S1/S2 replay, never a production cache scheduler.

No module-level product import, process, pool, solver call, or fixture creation.
Every real execution requires a separately pinned parent clearance.
"""
from __future__ import annotations
import argparse
import json
import math
import multiprocessing as mp
from multiprocessing.connection import wait
import os
from pathlib import Path
import struct
import sys
import threading
from time import monotonic_ns, process_time_ns, thread_time_ns
import traceback
from types import SimpleNamespace

from common import (CONTRACT, HERE, RAW, SOURCE, checked, digest, encode,
                    original, pin, read, runtime_descriptor, save, source_pins)
from clock_affinity import overlap_lower, pin_current, qpc, qpf
from native_return import NativeReturn


class Terminal(Exception):
    pass


def need(condition, reason):
    if not condition:
        raise Terminal(reason)


def geometry_sha(task):
    pieces = []
    for side in ('left', 'right'):
        obj = task[side]
        need(obj.get('vertices_dtype', '<f8') == '<f8', 'non_binary64_vertices')
        need(obj.get('faces_dtype', '<i4') == '<i4', 'non_native_int32_faces')
        vertices, faces = obj['vertices'], obj['faces']
        need(vertices and faces, 'empty_original_operand')
        for row in vertices:
            need(len(row) == 3 and all(type(x) in (int, float) and math.isfinite(x) for x in row),
                 'invalid_vertex_source')
        for row in faces:
            need(len(row) == 3 and all(type(x) is int and 0 <= x < len(vertices) for x in row),
                 'invalid_native_face_source')
        pieces.extend((b''.join(struct.pack('<3d', *r) for r in vertices),
                       b''.join(struct.pack('<3i', *r) for r in faces)))
    return digest(b''.join(pieces))


def validate_task(task):
    need(type(task['task_id']) is str and task['task_id'], 'invalid_task_id')
    need(type(task['ordinal']) is int and task['ordinal'] > 0, 'invalid_ordinal')
    options = task['options']
    need(set(options) <= {'retain_exact_rank', 'retain_witness_triangles'},
         'unsupported_original_option_or_stateful_operand')
    need(options.get('retain_exact_rank') is True, 'original_exact_rank_required')
    need(all(type(v) is bool for v in options.values()), 'non_boolean_option')
    n, m = (len(task[s]['faces']) for s in ('left', 'right'))
    # This first harness is deliberately confined to stock032 cold invocations.
    # Its outer _mesh_cache is never forwarded by the final049 wrapper; all
    # prepared pair/tree/contact/holder state must actually be absent.
    need(n*m > 16384 and n+m <= 4096, 'outside_frozen_stock032_domain')
    kwargs = task['original_options_descriptor']
    need(kwargs.get('prepared_state_absent') is True, 'shared_preparation_not_independent')
    need(kwargs.get('selected_solver_path') == '032', 'actual_path_not_032')
    cache = kwargs.get('_mesh_cache')
    need(type(cache) is dict and cache.get('present') is True
         and cache.get('ignored_by_selected_032') is True,
         'original_query_mesh_cache_provenance_missing')
    need(task.get('geometry_sha256', geometry_sha(task)) == geometry_sha(task),
         'geometry_hash_mismatch')
    result = task['expected_result']
    need(type(result) is dict and result.get('work', {}).get('solver_path') == '032',
         'original_full_return_missing')
    need(result.get('measurement_valid') is True, 'only_original_known_cold_calls_frozen')
    need('_exact_distance_sq' in result, 'missing_original_exact_rank')
    if 'result_sha256' in task:
        need(task['result_sha256'] == digest(encode(result)), 'expected_return_hash_mismatch')


def validate_bundle(bundle):
    need(bundle['schema'] == 'm6-r3-pair-parallel-frozen-v1', 'unrecognized_bundle')
    need(bundle['runtime']['source_sha256'] == SOURCE, 'wrong_product_source')
    need(bundle.get('offline_independent_authorized') is True, 'offline_authorization_not_recorded')
    need(bundle['request_deadline_s'] == 30, 'original_deadline_changed')
    tasks = bundle['tasks']
    need(2 <= len(tasks) <= 11, 'not_a_frozen_G508_residual_call_list')
    need(len({t['task_id'] for t in tasks}) == len(tasks), 'duplicate_task')
    need([t['ordinal'] for t in tasks] == sorted({t['ordinal'] for t in tasks}),
         'original_order_changed')
    for task in tasks:
        validate_task(task)
    mapping = bundle['S2']['workers']
    flat = mapping['0'] + mapping['1']
    need(mapping['0'] and mapping['1'] and len(flat) == len(set(flat)) == len(tasks)
         and set(flat) == {t['task_id'] for t in tasks}, 'invalid_static_assignment')
    for lane in ('0', '1'):
        need(mapping[lane] == [t['task_id'] for t in tasks if t['task_id'] in mapping[lane]],
             'lane_does_not_restore_original_order')


def allocate(tasks, costs):
    """LPT on already sealed serial costs; never learns from any S2 sample."""
    need(set(costs) == {t['task_id'] for t in tasks}, 'serial_cost_domain_mismatch')
    need(all(type(c) is int and c >= 0 for c in costs.values()), 'invalid_serial_cost')
    loads = [0, 0]
    lanes = {}
    for task in sorted(tasks, key=lambda t: (-costs[t['task_id']], t['ordinal'], t['task_id'])):
        lane = min(range(2), key=lambda i: (loads[i], i))
        lanes[task['task_id']] = lane
        loads[lane] += costs[task['task_id']]
    return {'rule': 'sealed serial kernel ns descending, original ordinal then ID; lighter lane then lower lane; lane restores original order',
            'workers': {str(i): [t['task_id'] for t in tasks if lanes[t['task_id']] == i]
                        for i in range(2)}, 'estimated_load_ns': loads,
            'serial_cost_ns': costs, 'reassignment_after_S2_forbidden': True}


def prepare(export_path, costs_path, topology_path, folder):
    """Bind completed serial exports only. No product import or geometry solve."""
    mark, cpu = monotonic_ns(), process_time_ns()
    export_ref, costs_ref = pin(export_path), pin(costs_path)
    data, costs = read(export_path), read(costs_path)
    tasks = data['tasks']
    for task in tasks:
        task['geometry_sha256'] = geometry_sha(task)
        task['result_sha256'] = digest(encode(task['expected_result']))
    bundle = {'schema': 'm6-r3-pair-parallel-frozen-v1', 'contract': CONTRACT,
              'family': 'G508', 'runtime': runtime_descriptor(), 'tasks': tasks,
              'expected_rank': data['expected_rank'], 'request': data['request'],
              'request_deadline_s': data['request_deadline_s'],
              'offline_independent_authorized': data['offline_independent_authorized'],
              'S2': allocate(tasks, costs['task_kernel_ns']),
              'topology': pin(topology_path),
              'upstream_export': export_ref, 'serial_costs': costs_ref,
              'sources': source_pins(), 'preparation_wall_ns': monotonic_ns()-mark,
              'preparation_CPU_ns': process_time_ns()-cpu,
              'publication': False, 'cache_writes': 0,
              'production_order_admission_claimed': False}
    validate_bundle(bundle)
    return save(Path(folder)/'BUNDLE.json', bundle)


def check_clearance(plan, arm):
    gate = read(checked(plan['clearance']))
    need(gate.get('status') == 'pass' and gate.get('purpose') == 'offline_spawn',
         'no_parent_offline_clearance')
    need(arm in gate['allowed_arms'] and gate['bundle_sha256'] == plan['bundle']['sha256'],
         'clearance_arm_or_bundle_mismatch')
    need(gate['sources'] == source_pins(), 'clearance_source_mismatch')
    for ref in plan['sources']:
        checked(ref)


def checkpoint(deadline, where):
    if monotonic_ns() >= deadline:
        raise Terminal('absolute_request_deadline:' + where)


def operand(row):
    import numpy as np
    vertices = np.asarray(row['vertices'], dtype='<f8')
    faces = np.asarray(row['faces'], dtype='<i4')
    vertices.setflags(write=False)
    faces.setflags(write=False)
    return SimpleNamespace(name=row['name'], object_id=row['object_id'],
                           vertices=vertices, faces=faces)


def exact(kernel, task, deadline):
    opened = monotonic_ns()
    start_qpc, frequency = qpc(), qpf()
    cpu, thread_cpu = process_time_ns(), thread_time_ns()
    checkpoint(deadline, 'before_operand_decode')
    left, right = operand(task['left']), operand(task['right'])
    decoded = monotonic_ns()
    counts = {}
    from human_eye_plugin import _surface_proximity_032 as old
    with NativeReturn(old._nearest_tree) as observed:
        value = kernel.measure_surface_proximity(left, right,
                lambda stage: checkpoint(deadline, stage), diagnostics=counts, **task['options'])
    solved = monotonic_ns()
    checkpoint(deadline, 'after_kernel')
    need(value.get('work') == counts, 'diagnostic_full_work_mismatch')
    expected_native = [{'native_pair': row['native_pair'], 'integer_best': row['integer_best']}
                       for row in task['expected_native_returns']]
    need(encode(observed.rows) == encode(expected_native), 'original_native_pair_or_exact_return_changed')
    process_delta = process_time_ns()-cpu
    thread_delta = thread_time_ns()-thread_cpu
    end_qpc = qpc()
    closed = monotonic_ns()
    return value, {'pid': os.getpid(), 'tid': threading.get_native_id(),
                   'start_ns': opened, 'decoded_ns': decoded, 'kernel_end_ns': solved,
                   'end_ns': closed,
                   'operand_assembly_ns': decoded-opened, 'kernel_ns': solved-decoded,
                   'cpu_ns': process_delta, 'execution_thread_cpu_ns': thread_delta,
                   'start_qpc': start_qpc, 'end_qpc': end_qpc, 'qpf': frequency,
                   'native_returns': observed.rows,
                   'cpu_counter_interval': 'counter reads strictly enclosed by start_ns/end_ns; process counter includes all process threads; execution counter is this native thread only'}


def send(pipe, value):
    opened = monotonic_ns()
    payload = encode(value)
    encoded = monotonic_ns()
    pipe.send_bytes(payload)
    return {'bytes': len(payload), 'encode_ns': encoded-opened,
            'send_ns': monotonic_ns()-encoded}


def receive(pipe):
    opened = monotonic_ns()
    payload = pipe.recv_bytes(32*1024*1024)
    received = monotonic_ns()
    value = json.loads(payload)
    return value, {'bytes': len(payload), 'receive_ns': received-opened,
                   'decode_ns': monotonic_ns()-received}


def worker(pipe, lane, runtime, topology_ref):
    entered, cpu = monotonic_ns(), process_time_ns()
    try:
        kernel, identity = original(runtime)
        affinity = pin_current(topology_ref, lane)
        send(pipe, {'kind': 'ready', 'lane': lane, 'identity': identity,
                    'entered_ns': entered, 'ready_ns': monotonic_ns(),
                    'pid': os.getpid(), 'tid': threading.get_native_id(),
                    'affinity': affinity,
                    'parent_pid': mp.parent_process().pid, 'start_method': mp.get_start_method()})
        while True:
            msg, rx = receive(pipe)
            if msg['kind'] == 'stop':
                send(pipe, {'kind': 'closed', 'pid': os.getpid(), 'tid': threading.get_native_id(),
                            'at_ns': monotonic_ns(), 'process_cpu_ns': process_time_ns()-cpu})
                return
            need(msg['kind'] == 'pair', 'unsupported_worker_command')
            binding, task = msg['binding'], msg['task']
            need(binding['input_sha256'] == digest(encode(task)) and binding['source'] == SOURCE,
                 'worker_input_binding_changed')
            try:
                value, clock = exact(kernel, task, binding['deadline_ns'])
                send(pipe, {'kind': 'result', 'binding': binding, 'payload': value,
                            'clock': clock, 'rx': rx, 'sent_ns': monotonic_ns()})
            except BaseException as error:
                send(pipe, {'kind': 'fault', 'binding': binding,
                            'reason': type(error).__name__ + ':' + str(error)})
                return
    except (OSError, EOFError):
        pass
    finally:
        pipe.close()


class Log:
    def __init__(self, folder):
        self.file = (folder/'EVENTS.jsonl').open('xb')

    def add(self, event, **data):
        self.file.write(encode({'event': event, 'at_ns': monotonic_ns(), **data})+b'\n')
        self.file.flush()

    def close(self):
        self.file.close()


def verify_result(task, result):
    need(digest(encode(result)) == task['result_sha256'],
         'full_original_return_changed:' + task['task_id'])


def run_child(slot, plan_path, arm, mark):
    """One direct coordinator, zero/one/two short-lived spawn workers."""
    slot, plan = Path(slot).resolve(), read(plan_path)
    need(slot.is_relative_to(RAW.resolve()), 'invalid_slot')
    check_clearance(plan, arm)
    deadline = mark+30_000_000_000
    bundle = read(checked(plan['bundle']))
    validate_bundle(bundle)
    checkpoint(deadline, 'after_bundle_read')
    log = Log(slot)
    facts, clocks, processes, pipes, outstanding = {}, {}, {}, {}, {}
    affinities, worker_threads, overlap_proof = {}, {}, None
    success, failure, merged, merged_ns = False, None, None, None
    cleanup = None
    try:
        kernel, identity = original(bundle['runtime'])
        log.add('parent_ready', pid=os.getpid(), tid=threading.get_native_id(), identity=identity)
        tasks, by_id = bundle['tasks'], {t['task_id']: t for t in bundle['tasks']}
        if arm == 'A':
            affinities['A'] = pin_current(bundle['topology'], 0)
            for task in tasks:
                checkpoint(deadline, 'before_direct_pair')
                if (slot/'CANCEL_SIGNAL.json').exists():
                    raise Terminal('supervisor_cancellation')
                value, clock = exact(kernel, task, deadline)
                verify_result(task, value)
                facts[task['task_id']], clocks[task['task_id']] = value, clock
                log.add('accepted', task_id=task['task_id'], lane='A', clock=clock)
        else:
            count = 1 if arm == 'S1' else 2
            ctx = mp.get_context('spawn')
            queues = ({0: iter(tasks)} if count == 1 else
                      {i: iter([by_id[t] for t in bundle['S2']['workers'][str(i)]]) for i in range(2)})
            ready = set()
            for lane in range(count):
                parent, child = ctx.Pipe(duplex=True)
                proc = ctx.Process(target=worker, args=(child, lane, bundle['runtime'], bundle['topology']),
                                   name='r3-pair-' + str(lane))
                processes[lane], pipes[lane] = proc, parent
                try:
                    proc.start()
                finally:
                    child.close()
                log.add('spawned', lane=lane, pid=proc.pid)
            owners = {pipe: lane for lane, pipe in pipes.items()}

            def dispatch(lane):
                need(lane not in outstanding, 'more_than_one_outstanding_per_lane')
                task = next(queues[lane], None)
                if task is None:
                    return
                checkpoint(deadline, 'before_dispatch')
                binding = {'request': plan['request_id'], 'source': SOURCE,
                           'task_id': task['task_id'], 'lane': lane, 'deadline_ns': deadline,
                           'input_sha256': digest(encode(task))}
                outstanding[lane] = binding
                tx = send(pipes[lane], {'kind': 'pair', 'binding': binding, 'task': task})
                log.add('dispatched', lane=lane, task_id=task['task_id'], binding=binding, tx=tx)

            while len(facts) < len(tasks):
                checkpoint(deadline, 'parent_collect')
                if (slot/'CANCEL_SIGNAL.json').exists():
                    raise Terminal('supervisor_cancellation')
                for pipe in wait(list(owners), timeout=.005):
                    lane = owners[pipe]
                    msg, rx = receive(pipe)
                    if msg['kind'] == 'ready':
                        proc = processes[lane]
                        need(lane not in ready and msg['pid'] == proc.pid
                             and msg['parent_pid'] == os.getpid() and msg['start_method'] == 'spawn'
                             and msg['identity'] == identity, 'wrong_owned_worker_identity')
                        ready.add(lane)
                        need(msg['affinity']['requested'] == read(checked(bundle['topology']))['lanes'][str(lane)],
                             'worker_affinity_does_not_match_frozen_core')
                        affinities[str(lane)] = msg['affinity']
                        worker_threads[lane] = msg['tid']
                        log.add('ready', lane=lane, message=msg, rx=rx)
                        if len(ready) == count:
                            for i in sorted(ready):
                                dispatch(i)
                        continue
                    need(msg.get('binding') == outstanding.get(lane), 'stale_or_foreign_result')
                    need(msg['kind'] == 'result', 'worker_fault:' + str(msg.get('reason')))
                    checkpoint(deadline, 'before_accept')
                    need(msg['clock']['pid'] == processes[lane].pid and
                         msg['clock']['tid'] == worker_threads[lane], 'result_execution_thread_changed')
                    task_id = msg['binding']['task_id']
                    verify_result(by_id[task_id], msg['payload'])
                    checkpoint(deadline, 'after_result_validation')
                    facts[task_id], clocks[task_id] = msg['payload'], msg['clock']
                    del outstanding[lane]
                    log.add('accepted', lane=lane, task_id=task_id, clock=msg['clock'], rx=rx,
                            worker_rx=msg['rx'])
                    dispatch(lane)
        checkpoint(deadline, 'before_merge')
        # Use the exact installed reducer, including equality and unknown rules.
        measurements = {t['right']['object_id']: facts[t['task_id']] for t in tasks}
        merge_start = monotonic_ns()
        merged = kernel._rank_surface_results(measurements, lambda s: checkpoint(deadline, s))
        need(encode(merged) == encode(bundle['expected_rank']), 'original_rank_or_ties_changed')
        merged_ns = monotonic_ns()
        checkpoint(deadline, 'after_merge')
        if arm == 'S2':
            topo = read(checked(bundle['topology']))
            need(topo['lanes']['0']['physical_core_id'] != topo['lanes']['1']['physical_core_id'],
                 'affinities_are_SMT_siblings')
            lower_rows = []
            for left_id in bundle['S2']['workers']['0']:
                for right_id in bundle['S2']['workers']['1']:
                    a, b = clocks[left_id], clocks[right_id]
                    need(a['qpf'] == b['qpf'] == topo['qpf'], 'execution_clock_frequency_changed')
                    amount = overlap_lower(a, b, topo['qpf'])
                    if amount:
                        lower_rows.append({'tasks': [left_id, right_id], 'lower_ns': amount})
            overlap_proof = {'status': 'positive_lower_bound' if lower_rows else 'unmeasured',
                'different_physical_core_overlap_lower_ns': sum(r['lower_ns'] for r in lower_rows),
                'rows': lower_rows, 'affinities': affinities, 'topology': bundle['topology'],
                'method': 'QPC envelopes enclose native execution-thread CPU reads; deduct maximum CPU capacity outside each intersection; positive residual sum minus intersection wall proves overlap; lane tasks disjoint'}
        log.add('merged', merge_ns=merged_ns-merge_start, merged=merged)
        success = True
    except BaseException as error:
        failure = {'reason': type(error).__name__+':'+str(error), 'traceback': traceback.format_exc()}
        log.add('terminal', **failure)
    finally:
        cleanup = monotonic_ns()
        save(slot/'CLEANUP_START.json', {'at_ns': cleanup, 'normal': success})
        # No result or cache commit occurs here. Pending results are discarded.
        until = min(mark+35_000_000_000, cleanup+4_500_000_000)
        for lane, pipe in pipes.items():
            try:
                send(pipe, {'kind': 'stop'})
            except (OSError, EOFError):
                log.add('stop_unavailable', lane=lane)
        pending = {pipe: lane for lane, pipe in pipes.items()}
        while pending and monotonic_ns() < until:
            for pipe in wait(list(pending), timeout=.005):
                lane = pending[pipe]
                try:
                    msg, rx = receive(pipe)
                    if msg['kind'] == 'closed':
                        log.add('closed_ack', lane=lane, message=msg, rx=rx)
                        del pending[pipe]
                    else:
                        log.add('discard_during_cleanup', lane=lane, kind=msg.get('kind'), rx=rx)
                except (OSError, EOFError, ValueError):
                    del pending[pipe]
        alive = []
        for lane, pipe in pipes.items():
            pipe.close()
            proc = processes[lane]
            if proc.pid is not None:
                proc.join(max(0., (until-monotonic_ns())/1e9))
                row = {'pid': proc.pid, 'alive': proc.is_alive(), 'exit_code': proc.exitcode}
                log.add('reaped', lane=lane, **row)
                if row['alive']:
                    alive.append(lane)
                else:
                    proc.close()
        if alive:
            success = False
            failure = failure or {'reason': 'worker_cleanup_incomplete', 'lanes': alive}
        # The supervisor accepts this only after Job.active_processes becomes0.
        save(slot/'BATCH_STATE.json', {'status': 'validated_before_cleanup' if success else 'failed',
             'arm': arm, 'merged_ns': merged_ns, 'merged': merged, 'clocks': clocks,
             'ordered_results': [{'task_id': t['task_id'], 'result': facts[t['task_id']]}
                                 for t in bundle['tasks'] if t['task_id'] in facts],
             'failure': failure, 'discarded_on_failure': [] if success else list(facts),
             'affinities': affinities, 'physical_overlap_proof': overlap_proof,
             'publication': False, 'cache_writes': 0, 'retries': 0, 'residual_work_claimed': False,
             'deadline_ns': deadline, 'cleanup_start_ns': cleanup})
        log.close()
    return int(not success)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    prep = sub.add_parser('prepare')
    prep.add_argument('--export', required=True, type=Path)
    prep.add_argument('--costs', required=True, type=Path)
    prep.add_argument('--out', required=True, type=Path)
    prep.add_argument('--topology', required=True, type=Path)
    child = sub.add_parser('_child')
    child.add_argument('slot', type=Path)
    child.add_argument('plan', type=Path)
    child.add_argument('arm', choices=('A', 'S1', 'S2'))
    child.add_argument('mark', type=int)
    a = parser.parse_args()
    if a.action == 'prepare':
        print(prepare(a.export, a.costs, a.topology, a.out), flush=True)
        return 0
    sys.stdout = (a.slot/'COORDINATOR.stdout').open('x', encoding='utf8', buffering=1)
    sys.stderr = (a.slot/'COORDINATOR.stderr').open('x', encoding='utf8', buffering=1)
    return run_child(a.slot, a.plan, a.arm, a.mark)


if __name__ == '__main__':
    mp.freeze_support()
    raise SystemExit(main())
