"""Replay 056 scans to measure admission boundaries and tree locality for the 059 plan."""
import argparse
from dataclasses import dataclass
from hashlib import sha256
from itertools import accumulate, groupby
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adaptive_pool import bind, check, digest, encode, solve
from adaptive_router import bucket, split
from adaptive_study import Archive
from scan_profile import load_fixture


class Interrupted(Exception):
    pass


@dataclass
class Observation:
    result: dict | None
    work: dict
    started: list
    completed: dict
    reservation_checks: int
    stopped_at: str | None


def observe(fixture, identity, cache, progress, budget=512, stop=None):
    from human_eye_plugin import surface_scan, task_query

    packet, dependencies, _, _ = fixture
    started, completed, work = [], {}, {}
    checks = 0
    inside = False
    kernel = task_query.measure_surface_proximity

    def tracked(left, right, *args, **kwargs):
        nonlocal inside
        ids = (left.object_id, right.object_id)
        started.append(ids)
        inside = True
        try:
            value = kernel(left, right, *args, **kwargs)
            completed[ids] = digest(value)
            return value
        finally:
            inside = False

    def checkpoint(stage):
        nonlocal checks
        if stage == 'surface_scan_before_new_pair':
            checks += 1
            if stop == 'before_fourth' and checks == 4:
                raise Interrupted(stage)
        if stop == 'inside_second' and inside and len(started) == 2:
            raise Interrupted(stage)

    stopped_at = None
    with patch.object(task_query, 'measure_surface_proximity', tracked):
        try:
            result = surface_scan.surface_scan_result(
                packet, cache, checkpoint, _dependencies=dependencies, _identity=identity,
                max_new_pairs=budget, _progress=progress, diagnostics=work)
        except Interrupted as exc:
            result, stopped_at = None, str(exc)
    check(len(started) == work['kernel_calls'], 'physical starts vs budget charges')
    return Observation(result, work, started, completed, checks, stopped_at)


def ordered_rows(fixture, identity):
    from human_eye_plugin.surface_scan import _packet
    _, rows, _, _, _, _ = _packet(fixture[0], lambda stage: None, identity)
    return sorted(rows, key=lambda row: (row['lower_bound_m'], row['object_ids']))


def retained(rows):
    return [tuple(row['object_ids']) for row in rows if row['disposition'] == 'retained']


def miss_runs(rows, missed):
    flags = (tuple(row['object_ids']) in missed for row in rows)
    return [sum(1 for _ in group) for flag, group in groupby(flags) if flag]


def verify_native(fixture, run):
    _, _, archived, audit = fixture
    expected = {k: v for k, v in archived.items() if k != 'trace_id'}
    expected['binding'] = {k: v for k, v in expected['binding'].items()
                           if k not in ('source_status', 'disk_status', 'source_check_scope')}
    check(run.result == expected and run.work['dispositions'] == audit['dispositions'],
          'archived public result and every disposition')
    for name in ('kernel_calls', 'cache_hits', 'continuation_hits', 'pair_calls'):
        check(run.work[name] == audit[name], 'archived ' + name)
    native_starts = []
    for row in audit['dispositions']:
        ids = tuple(row['object_ids'])
        key = json.dumps(ids, separators=(',', ':'))
        original = audit['pairs'].get(key, {})
        if original.get('surface_pair_count') == 1:
            native_starts.append(ids)
            check(original['surface_work'] == run.work['pairs'][key]['surface_work'],
                  'archived charged geometry work')
    check(run.started == native_starts, 'archived physical start order')


def fresh_cache(capacity=256):
    from human_eye_plugin.scene_cache import SpatialSceneCache
    return SpatialSceneCache(max_bytes=2 * 1024 * 1024, max_measurements=capacity)


def fresh_study(fixture, identity):
    rows = ordered_rows(fixture, identity)
    predicted = retained(rows)
    cache, progress = fresh_cache(), {}
    full = observe(fixture, identity, cache, progress)
    verify_native(fixture, full)
    check(predicted == full.started and len(set(predicted)) == len(predicted),
          'empty cache and empty progress input-only prediction')
    warm = observe(fixture, identity, cache, {}, budget=0)
    resumed = observe(fixture, identity, cache, progress, budget=0)
    check(warm.result == resumed.result == full.result and not warm.started and not resumed.started
          and warm.work['cache_hits'] == resumed.work['continuation_hits'] == len(predicted),
          'pair cache vs completed progress')
    budgets = []
    for limit in (0, 1, 2, 4, 8, 17, 512):
        partial = full if limit == 512 else observe(fixture, identity, fresh_cache(), {}, limit)
        prefix = predicted[:limit]
        deferred = len(predicted) - len(prefix)
        prefix_ids = set(prefix)
        matches = [row for row in full.result['matches']
                   if tuple(o['id'] for o in row['objects']) in prefix_ids]
        check(partial.started == prefix and partial.result['coverage']['deferred'] == deferred
              and partial.result['matches'] == matches
              and partial.result['status'] == ('partial' if deferred else 'complete'), 'budget prefix')
        budgets.append(dict(limit=limit, starts=len(prefix), deferred=deferred,
                            reservation_checks=partial.reservation_checks, result_sha256=digest(partial.result)))
    interrupts = {}
    for stage, starts, saved in [('before_fourth', 3, 3), ('inside_second', 2, 1)]:
        cache, progress = fresh_cache(), {}
        cut = observe(fixture, identity, cache, progress, stop=stage)
        check(cut.result is None and cut.stopped_at and cut.started == predicted[:starts]
              and list(progress['measured']) == predicted[:saved]
              and len(cache._measurements) == saved, 'interrupted cache/progress prefix')
        finish = observe(fixture, identity, cache, progress)
        check(finish.started == predicted[saved:] and finish.result == full.result,
              'resume from actual completed prefix')
        interrupts[stage] = dict(stopped_at=cut.stopped_at, starts=starts, saved=saved,
                                 continuation_hits=finish.work['continuation_hits'],
                                 resume_starts=len(finish.started))
    # An initial hit near the tail can be evicted by earlier misses in this same request.
    tiny = fresh_cache(1)
    filled = observe(fixture, identity, tiny, {})
    resident = [ids for ids in predicted if filled.work['pairs'][json.dumps(ids, separators=(',', ':'))]
                ['surface_dependency_key'] in tiny._measurements]
    check(resident == predicted[-1:], 'last exact ordered key initially resident')
    progress = {}
    tight = observe(fixture, identity, tiny, progress, len(predicted) - 1)
    check(tight.started == predicted[:-1] and tight.work['cache_hits'] == 0
          and tight.result['coverage']['deferred'] == 1, 'snapshot hit lost before use')
    finish = observe(fixture, identity, tiny, progress, 1)
    check(finish.started == resident and finish.result == full.result, 'evicted tail resumed once')
    result = dict(objects=full.result['coverage']['objects'], directory_pairs=len(rows),
                  retained=len(predicted), miss_runs=miss_runs(rows, set(predicted)),
                  full_result_sha256=digest(full.result), start_order_sha256=digest(predicted),
                  zero_budget_pair_hits=warm.work['cache_hits'], zero_budget_progress_hits=resumed.work['continuation_hits'],
                  budgets=budgets, interruptions=interrupts,
                  eviction=dict(capacity=1, initial_tail_hits=len(resident), budget=len(predicted)-1,
                                actual_hits=tight.work['cache_hits'], deferred=1, resume_starts=len(finish.started)))
    return result, predicted, full.completed


def edit_fixtures(archive, case, window):
    from human_eye_plugin.scene_residency import SceneDeltaDecoder
    folder = f'field/{case}/{window}'
    slot = folder + '/' + json.loads(archive.read(folder + '/accepted.json'))['attempt']
    setup = json.loads(archive.read(slot + '/result.json'))
    sequences = setup['sequences']
    prefix = slot + '/native/call_'
    # Editing consumes a sequence number without emitting a captured packet.
    captures = sorted(int(name[len(prefix):].split('/')[0]) for name in archive.hashes
                      if name.startswith(prefix) and name.endswith('/stdout.txt'))
    check(len(captures) == sum(map(len, sequences)), 'edited native sequence')
    answers = json.loads(archive.read(slot + '/candidate/answers.json'))
    audits = [e['task_work'] for raw in archive.read(slot + '/candidate/audit.jsonl').splitlines()
              if (e := json.loads(raw))['event'] == 'observe']
    decoder = SceneDeltaDecoder()
    fixtures = []
    offset = 0
    for seq, name, audit in zip(sequences[:2], ('before', 'after_first'), audits[:2], strict=True):
        call = captures[offset + seq.index('candidate')]
        line = archive.read(f'{slot}/native/call_{call}/stdout.txt')
        check(line.startswith(b'HUMAN_EYE_BLENDER_MCP:'), 'edited native envelope')
        packet = decoder.apply(json.loads(line.split(b':', 1)[1])['result'])
        deps = decoder.surface_scan_dependencies(packet)
        check(deps is not None and packet['binding']['host_source_sha256'] == archive.host, 'edited binding')
        fixtures.append((packet, deps, answers[name], audit))
        offset += len(seq)
    return fixtures


def edit_study(before, after, identity):
    cache, progress = fresh_cache(), {}
    seed = observe(before, identity, cache, progress)
    verify_native(before, seed)
    rows = ordered_rows(after, identity)
    pairs = retained(rows)
    prior = set(seed.completed)
    changed = {oid for oid, token in after[1].objects.items() if before[1].objects.get(oid) != token}
    # Uses the new input and completed prior request only. Eviction is tested separately.
    predicted = [pair for pair in pairs if pair not in prior or changed.intersection(pair)]
    runs = miss_runs(rows, set(predicted))
    edited = observe(after, identity, cache, progress)
    verify_native(after, edited)
    check(edited.started == predicted and edited.work['continuation_hits'] == 0,
          'resource change or newly retained pair vs actual starts')
    return dict(changed_endpoints=len(changed), retained=len(pairs), starts=len(predicted),
                hits=edited.work['cache_hits'], miss_runs=runs, pairs_in_runs_of_four=sum(n for n in runs if n >= 4),
                full_result_sha256=digest(edited.result), start_order_sha256=digest(predicted))


def weighted_blocks(tickets, weights, width):
    prefix = [0, *accumulate(weights)]
    cuts = [0]
    for lane in range(1, width):
        choices = range(cuts[-1] + 1, len(tickets) - (width - lane) + 1)
        target = prefix[-1] * lane / width
        cuts.append(min(choices, key=lambda i: abs(prefix[i] - target)))
    cuts.append(len(tickets))
    return [tickets[a:b] for a, b in zip(cuts, cuts[1:])]


def serial_clocks(previous):
    raw = previous['raw']
    root = Path(raw['directory'])
    index_bytes = (root / 'INDEX.json').read_bytes()
    check(sha256(index_bytes).hexdigest() == raw['index_sha256'], '057 timing archive index')
    index = json.loads(index_bytes)
    waves = []
    for wave in range(1, previous['plan']['offline_warm_rounds'] + 1):
        name = f'ready_{wave:02d}.json'
        data = (root / name).read_bytes()
        check(sha256(data).hexdigest() == index[name], '057 window ' + name)
        run = json.loads(data)
        check(run['wave'] == wave and run['thermal'] == 'ready'
              and run['model_sha256'] == digest(previous['model']), '057 calibration and window')
        waves.append(run)
    return waves


def locality(fixture, pairs, expected, costs, waves, case, timing_case):
    from human_eye_plugin import surface_geometry
    from human_eye_plugin.auto_router import _validated_scene
    _, objects, _ = _validated_scene(fixture[0]['capture'], _surface_scan_capture=True, _annotate_scene=False)
    meshes = {o.object_id: o for o in objects}
    bytes_per_mesh = {oid: len(encode(mesh.to_dict())) for oid, mesh in meshes.items()}
    tickets = [(i, *pair) for i, pair in enumerate(pairs)]
    weights = [costs[bucket(meshes, ticket)] for ticket in tickets]
    oracle = digest({i: expected[a, b] for i, a, b in tickets})
    past = []
    for wave in waves:
        check(wave['inventory'][case]['oracle'] == oracle, 'ordered full kernel result hashes vs 057')
        serial, = [mode for mode in wave['cases'][timing_case]['modes'] if mode['requested'] == 1]
        check(serial['width'] == 1 and len(serial['pair_ns']) == len(tickets), 'historical serial clock')
        past.append(serial['pair_ns'])
    build = surface_geometry._bvh_from_flat_bounds
    result = {}
    for width in (1, 2, 4):
        layouts = {'round_robin': split(tickets, width)}
        if width > 1:
            layouts['weighted_blocks'] = weighted_blocks(tickets, weights, width)
        for name, lanes in layouts.items():
            copies, geometry_bytes, loads = 0, 0, []
            seen = {}
            with patch.object(surface_geometry, '_bvh_from_flat_bounds', wraps=build) as builds:
                for lane in lanes:
                    endpoints = {oid for _, a, b in lane for oid in (a, b)}
                    copies += len(endpoints)
                    geometry_bytes += sum(bytes_per_mesh[oid] for oid in endpoints)
                    loads.append(sum(weights[i] for i, _, _ in lane))
                    # Each lane gets a fresh 056 query-local tree cache. No process timing here.
                    rows, _ = solve(meshes, lane, perf_counter_ns() + 90_000_000_000)
                    for _, a, b, value, _ in rows:
                        check((a, b) not in seen, 'duplicate pair')
                        seen[a, b] = digest(value)
            check(seen == expected, 'every complete kernel result, witness and charged work')
            # Retrospective sensitivity only. Layout selection above has no access to these clocks.
            busiest = [max(sum(clock[i] for i, _, _ in lane) for lane in lanes) for clock in past]
            result[f'{width}_{name}'] = dict(mesh_copies=copies, mesh_payload_bytes=geometry_bytes,
                                            actual_tree_builds=builds.call_count,
                                            max_predicted_lane_ms=round(max(loads), 3),
                                            archived_serial_busiest_lane_ns=busiest,
                                            archived_serial_busiest_lane_median_ms=round(median(busiest) / 1e6, 3))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    previous = json.loads((here / '057_RESULTS.json').read_bytes())
    baseline = json.loads((here / '056_RESULTS.json').read_bytes())
    plan = previous['plan']
    check(plan['installed'] == baseline['installs']['candidate'], '056/057 identity')
    identity = bind(plan['release'], plan['installed'])
    archive = Archive(plan)
    waves = serial_clocks(previous)
    report = dict(baseline='8aea093375f6253efe14e4c96b72b60d72ea9ff1', installed=plan['installed'],
                  archive_index=plan['index'], archive_sha256=plan['index_sha256'],
                  timing_archive_sha256=previous['raw']['index_sha256'], timing_windows=len(waves),
                  scope='056 serial replay and per-lane tree counts with retrospective 057 serial timing estimates',
                  fresh={}, edited={})
    for case, timing_case in [('G60_first', 'G60_full'), ('Assembly_first', 'Assembly_full'),
                              ('Contact_control', 'Contact_full')]:
        earlier_window = 1 if case == 'Contact_control' else 2
        earlier = load_fixture(archive.root, archive.hashes, baseline, case, earlier_window)
        earlier_pairs = retained(ordered_rows(earlier, identity))
        for window in (3, 4):
            fixture = load_fixture(archive.root, archive.hashes, baseline, case, window)
            row, pairs, completed = fresh_study(fixture, identity)
            check(earlier_pairs == pairs, 'ordered 057 endpoints vs new capture')
            row['locality'] = locality(fixture, pairs, completed, previous['model']['bucket_ms'],
                                       waves, case, timing_case)
            report['fresh'][f'{case}/{window}'] = row
    for case in ('G60_scan_edit', 'Assembly_scan_edit'):
        for window in (1, 2):
            report['edited'][f'{case}/{window}'] = edit_study(*edit_fixtures(archive, case, window), identity)
    with args.output.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write('\n')


if __name__ == '__main__':
    main()
