"""Normalize completed actual G508 feed, no kernel imports or geometry solves."""
from __future__ import annotations
import argparse
from pathlib import Path
from time import monotonic_ns, process_time_ns
import sys

from common import RAW, checked, digest, encode, pin, read, save
from clock_affinity import freeze
from harness import prepare, need


FEED_SHA = '599b49f419e83d31fb9c20763a23fe021664d77c68c277686c898b38a8dfcb42'
SCREEN_SHA = '2d06173b703ee07a9b5179df010eb14fbb3cbea6ca06ab95198ab2f872267d2d'


def main():
    import numpy as np
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--feed', type=Path, required=True)
    parser.add_argument('--screen', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    a = parser.parse_args()
    started, cpu = monotonic_ns(), process_time_ns()
    need(pin(a.feed)['sha256'] == FEED_SHA and pin(a.screen)['sha256'] == SCREEN_SHA,
         'fixed_completed_feed_or_screen_changed')
    feed, screen = read(a.feed), read(a.screen)
    actual = [t for t in feed['tasks'] if t['request_label'] == 'nearest']
    need(len(actual) == 11 and len(feed['ranks']) == 1 and not feed['errors'],
         'original_nearest_scope_or_feed_error')
    screen_row = next(r for r in screen['requests'] if r['request_label'] == 'nearest')
    need([t['task_id'] for t in actual] == [t['task_id'] for t in screen_row['pairs']],
         'screen_call_domain_changed')
    tasks = []
    with np.load(checked(feed['arrays']), allow_pickle=False) as arrays:
        for source in actual:
            task = {key: source[key] for key in ('task_id', 'options', 'expected_result')}
            task['ordinal'] = source['ordinal']+1
            task['original_zero_based_ordinal'] = source['ordinal']
            task['expected_native_returns'] = source['native_tree_returns']
            for side in ('left', 'right'):
                desc = source[side]
                vertices = arrays[desc['array_key']+'_vertices']
                faces = arrays[desc['array_key']+'_faces']
                need(vertices.dtype.str == '<f8' and faces.dtype.str == '<i8', 'unexpected_original_archive_encoding')
                need(digest(vertices.tobytes()) == desc['vertices_f64_sha256'] and
                     digest(faces.tobytes()) == desc['faces_i64_sha256'], 'actual_array_bytes_mismatch')
                need(faces.min() >= 0 and faces.max() < len(vertices), 'source_indices_outside_original_vertices')
                task[side] = {'name': desc['name'], 'object_id': desc['object_id'],
                    'vertices': vertices.tolist(), 'faces': faces.tolist(),
                    'vertices_dtype': '<f8', 'faces_dtype': '<i4',
                    'actual_feed_descriptor': desc,
                    'normalization': 'archive i64 index values losslessly cast to readonlyi32, no source-row change; binary64 world bytes unchanged; wrapper032 has no dtype/cache path distinction'}
            entry = source['entry_option_state']
            absent = all(k not in entry for k in ('_prepared_pair', '_prepared_trees', '_boundary_contact', '_prepared_holder'))
            task['original_options_descriptor'] = {
                'prepared_state_absent': absent, 'selected_solver_path': source['expected_result']['work']['solver_path'],
                '_mesh_cache': {'present': '_mesh_cache' in entry, 'ignored_by_selected_032': True,
                                'actual_entry': entry.get('_mesh_cache')},
                'actual_entry_option_state': entry, 'actual_post_call_options': source['original_options_descriptor']}
            task['source_refs'] = {'completed_feed': pin(a.feed), 'array_archive': feed['arrays'],
                                   'source_task_id': source['task_id']}
            tasks.append(task)
    export = {'tasks': tasks, 'expected_rank': feed['ranks'][0]['result'],
        'request': feed['requests']['nearest'], 'request_deadline_s': feed['original_budget_s'],
        'offline_independent_authorized': True, 'diagnostic_only_source': feed['identity'],
        'original_feed': pin(a.feed), 'screen': pin(a.screen)}
    export_ref = save(a.out/'EXPORT.json', export)
    costs_ref = save(a.out/'COSTS.json', {'task_kernel_ns': {t['task_id']: t['wall_ns'] for t in actual},
        'source': pin(a.feed), 'meaning': 'already sealed diagnostic original measure wall; no S2 input'})
    topology_ref = freeze(a.out/'topology')
    bundle_ref = prepare(export_ref['path'], costs_ref['path'], topology_ref['path'], a.out)
    need(not any(n.startswith('human_eye') for n in sys.modules), 'product_import_during_preparation')
    print(save(a.out/'PREPARATION.json', {'status': 'pass', 'bundle': bundle_ref,
        'export': export_ref, 'costs': costs_ref, 'topology': topology_ref,
        'source': pin(__file__), 'wall_ns': monotonic_ns()-started,
        'CPU_ns': process_time_ns()-cpu, 'kernel_calls': 0, 'processes_started': 0,
        'OS_jobs_created': 0, 'actual_scheduling_samples': 0}), flush=True)


if __name__ == '__main__':
    main()
