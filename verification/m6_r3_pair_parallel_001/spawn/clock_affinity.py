"""Read-only topology freeze, per-run affinity, QPC and conservative CPU proof.

No system tracing, privilege changes, or OS calls occur on import.
"""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
import struct

from common import RAW, checked, digest, pin, read, save


def api():
    k = C.WinDLL('kernel32', use_last_error=True)
    defs = {
        'GetLogicalProcessorInformationEx': (W.BOOL, (C.c_int, C.c_void_p, C.POINTER(W.DWORD))),
        'GetCurrentProcess': (W.HANDLE, ()),
        'GetCurrentThread': (W.HANDLE, ()),
        'GetProcessAffinityMask': (W.BOOL, (W.HANDLE, C.POINTER(C.c_size_t), C.POINTER(C.c_size_t))),
        'SetProcessAffinityMask': (W.BOOL, (W.HANDLE, C.c_size_t)),
        'SetThreadAffinityMask': (C.c_size_t, (W.HANDLE, C.c_size_t)),
        'GetThreadGroupAffinity': (W.BOOL, (W.HANDLE, C.c_void_p)),
        'QueryPerformanceCounter': (W.BOOL, (C.POINTER(C.c_longlong),)),
        'QueryPerformanceFrequency': (W.BOOL, (C.POINTER(C.c_longlong),))}
    for name, (ret, args) in defs.items():
        f = getattr(k, name)
        f.restype, f.argtypes = ret, args
    return k


def ok(value):
    if not value:
        raise C.WinError(C.get_last_error())
    return value


def qpc():
    out = C.c_longlong()
    ok(api().QueryPerformanceCounter(C.byref(out)))
    return out.value


def qpf():
    out = C.c_longlong()
    ok(api().QueryPerformanceFrequency(C.byref(out)))
    return out.value


def masks():
    a, b = C.c_size_t(), C.c_size_t()
    k = api()
    ok(k.GetProcessAffinityMask(k.GetCurrentProcess(), C.byref(a), C.byref(b)))
    return {'process_mask': a.value, 'system_mask': b.value}


def topology():
    """The original039 relation0 raw structure and parse, bounds checked."""
    k, size = api(), W.DWORD()
    if k.GetLogicalProcessorInformationEx(0, None, C.byref(size)) or C.get_last_error() != 122:
        raise ValueError('unexpected_topology_probe')
    buf = C.create_string_buffer(size.value)
    ok(k.GetLogicalProcessorInformationEx(0, buf, C.byref(size)))
    raw, offset, cores, flat = buf.raw[:size.value], 0, [], []
    while offset < len(raw):
        if offset+32 > len(raw):
            raise ValueError('truncated_processor_relationship')
        rel, length = struct.unpack_from('<II', raw, offset)
        count = struct.unpack_from('<H', raw, offset+30)[0]
        if rel != 0 or length < 32+16*count or offset+length > len(raw):
            raise ValueError('invalid_processor_relationship')
        groups = []
        for i in range(count):
            mask, group = struct.unpack_from('<QH', raw, offset+32+16*i)
            groups.append({'group': group, 'mask': mask})
            for logical in range(64):
                if mask >> logical & 1:
                    flat.append({'group': group, 'logical_processor': logical,
                                 'physical_core_id': len(cores)})
        cores.append({'physical_core_id': len(cores), 'flags': raw[offset+8],
                      'efficiency_class': raw[offset+9], 'groups': groups})
        offset += length
    if offset != len(raw) or {r['group'] for r in flat} != {0}:
        raise ValueError('first_harness_requires_single_processor_group')
    return raw, {'cores': cores, 'topology': flat}


def freeze(folder):
    folder = Path(folder).resolve()
    if not folder.is_relative_to(RAW.resolve()):
        raise ValueError('topology_output_outside_owned_directory')
    folder.mkdir(parents=True, exist_ok=False)
    raw, data = topology()
    rawpath = folder/'TOPOLOGY.bin'
    with rawpath.open('xb') as out:
        out.write(raw)
    allowed = masks()
    selected = []
    for row in data['topology']:
        if (allowed['process_mask'] >> row['logical_processor'] & 1
                and row['physical_core_id'] not in {r['physical_core_id'] for r in selected}):
            selected.append({**row, 'mask': 1 << row['logical_processor']})
        if len(selected) == 2:
            break
    if len(selected) != 2:
        raise ValueError('two_distinct_allowed_physical_cores_unavailable')
    return save(folder/'TOPOLOGY.json', {'schema': 'm6-r3-pair-parallel-topology-v1',
        'status': 'pass', 'raw': pin(rawpath), **data, 'allowed': allowed,
        'qpf': qpf(), 'lanes': {'0': selected[0], '1': selected[1]},
        'rule': 'lowest allowed logical processor of first two distinct physical cores, relation0 native record order',
        'A_S1_lane': 0, 'actual_worker_samples': 0,
        'source': pin(__file__), '039_parser_source': pin(Path(__file__).parents[2]/'m6_independent_pair_dual_spawn_039/recovery_trace_api.py')})


def pin_current(topology_ref, lane):
    frozen = read(checked(topology_ref))
    raw, _ = topology()
    checked(frozen['raw'])
    if digest(raw) != frozen['raw']['sha256'] or qpf() != frozen['qpf']:
        raise ValueError('frozen_topology_or_clock_changed')
    target = frozen['lanes'][str(lane)]
    before = masks()
    if target['group'] != 0 or before['process_mask'] & target['mask'] != target['mask']:
        raise ValueError('frozen_core_not_in_current_allowed_mask')
    k = api()
    ok(k.SetProcessAffinityMask(k.GetCurrentProcess(), target['mask']))
    old_thread_mask = ok(k.SetThreadAffinityMask(k.GetCurrentThread(), target['mask']))
    after = masks()
    # GROUP_AFFINITY is native ULONG_PTR Mask, WORD Group, WORD Reserved[3].
    group = C.create_string_buffer(16)
    ok(k.GetThreadGroupAffinity(k.GetCurrentThread(), C.byref(group)))
    thread_mask, thread_group = struct.unpack_from('<QH', group.raw)
    if after['process_mask'] != target['mask'] or thread_mask != target['mask'] or thread_group != 0:
        raise ValueError('actual_process_or_execution_thread_affinity_differs')
    return {'requested': target, 'before': before, 'after': after,
            'actual_thread_mask': thread_mask, 'actual_thread_group': thread_group,
            'previous_thread_mask': old_thread_mask,
            'topology': topology_ref}


def overlap_lower(left, right, frequency):
    """Positive only with separately verified distinct physical affinity.

    CPU counter reads are enclosed by each QPC envelope. Conservatively spend
    all wall time outside the intersection on CPU before crediting any inside.
    Ceil every subtracted duration, retaining an integer-nanosecond lower bound.
    """
    def ns_up(ticks):
        return (ticks*1_000_000_000+frequency-1)//frequency
    a0, a1 = left['start_qpc'], left['end_qpc']
    b0, b1 = right['start_qpc'], right['end_qpc']
    if not (frequency > 0 and a1 >= a0 and b1 >= b0):
        raise ValueError('invalid_QPC_interval')
    common = min(a1, b1)-max(a0, b0)
    if common <= 0:
        return 0
    ca = max(0, left['execution_thread_cpu_ns']-ns_up(a1-a0-common))
    cb = max(0, right['execution_thread_cpu_ns']-ns_up(b1-b0-common))
    return max(0, ca+cb-ns_up(common))
