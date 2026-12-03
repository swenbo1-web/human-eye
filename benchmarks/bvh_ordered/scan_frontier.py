"""Exercise the 056 scan owner's actual lookup, start and publication boundaries."""
import argparse
import copy
import json
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adaptive_pool import bind, check, digest
from adaptive_study import Archive, write
from scan_admission_study import Interrupted, edit_fixtures, edit_study, fresh_cache, observe, ordered_rows, retained
from scan_profile import load_fixture


def interrupted(fixture, identity, full, cut):
    from human_eye_plugin.surface_scan import surface_scan_result
    cache = fresh_cache()
    lookup = cache.pair_measurement
    events = []
    active = None
    inside = False
    armed = True

    def event(stage):
        nonlocal armed
        if armed:
            if not events or events[-1] != stage:
                events.append(stage)
            if stage == cut:
                armed = False
                raise Interrupted(stage)

    class Saved(dict):
        def __setitem__(self, key, value):
            super().__setitem__(key, value)
            event('progress_commit')

    class Progress(dict):
        def update(self, **values):
            super().update(values, measured=Saved(values['measured']))

    def trace(left, right, compute, *, before_compute, **options):
        nonlocal active
        active = (left.object_id, right.object_id)
        event('lookup')
        def reserve():
            before_compute()
            event('permit')
        def evaluate():
            nonlocal inside
            event('enter')
            inside = True
            try:
                return compute()
            finally:
                inside = False
        value, hit = lookup(left, right, evaluate, before_compute=reserve, **options)
        check(not hit and len(cache._measurements) == 1, 'first physical cache commit')
        event('cache_commit')
        return value, hit

    def checkpoint(stage):
        if inside:
            event('inside_kernel')

    progress = Progress()
    with patch.object(cache, 'pair_measurement', trace):
        try:
            surface_scan_result(fixture[0], cache, checkpoint, _identity=identity,
                                _dependencies=fixture[1], _progress=progress)
        except Interrupted as error:
            check(str(error) == cut, 'injected checkpoint')
        else:
            raise AssertionError('cut was not reached')
    saved = len(progress['measured'])
    cached = len(cache._measurements)
    expected = {'lookup': (0,0,0), 'inside_kernel': (1,0,0), 'cache_commit': (1,1,0),
                'progress_commit': (1,1,1)}[cut]
    starts = events.count('enter')
    check((starts, cached, saved) == expected and active == full.started[0], 'physical prefix at cutoff')
    resumed = observe(fixture, identity, cache, progress)
    check(resumed.result == full.result and resumed.started == full.started[cached:]
          and resumed.work['cache_hits'] == cached-saved and resumed.work['continuation_hits'] == saved,
          'resume a published cache entry or saved progress')
    return dict(physical_starts=starts, cached=cached, progress=saved, resume_starts=len(resumed.started),
                resume_hits=resumed.work['cache_hits'], resume_continuations=saved,
                event_order=list(dict.fromkeys(events)), final_sha256=digest(resumed.result))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    baseline = json.loads((here/'056_RESULTS.json').read_bytes())
    plan = json.loads((here/'057_RESULTS.json').read_bytes())['plan']
    identity = bind(plan['release'], plan['installed'])
    archive = Archive(plan)
    def fixture(window):
        return load_fixture(archive.root, archive.hashes, baseline, 'G60_first', window)
    first = fixture(5)
    ref = observe(first, identity, fresh_cache(), {})
    pairs = retained(ordered_rows(first, identity))
    check(ref.started == pairs, 'first input order')
    cuts = {name: interrupted(first, identity, ref, name)
            for name in ('lookup','inside_kernel','cache_commit','progress_commit')}
    from human_eye_plugin.scene_cache import SpatialSceneCache
    evictions = {}
    for name, cache in [('count', fresh_cache(1)), ('bytes', SpatialSceneCache(max_bytes=16384))]:
        seed = observe(first, identity, cache, {})
        original = len(cache._measurements)
        tail = seed.work['pairs'][json.dumps(pairs[-1], separators=(',', ':'))]['surface_dependency_key']
        check(0 < original < len(pairs) and tail in cache._measurements, 'tail resident at request start')
        progress = {}
        limited = observe(first, identity, cache, progress, len(pairs)-1)
        finish = observe(first, identity, cache, progress, 1)
        check(limited.started == pairs[:-1] and limited.work['cache_hits'] == 0 and
              limited.result['coverage']['deferred'] == 1 and finish.started == pairs[-1:]
              and finish.result == ref.result, 'evicted tail at budget boundary')
        evictions[name] = dict(entries_before=original, starts=len(limited.started), deferred=1)
    budgets = []
    for limit in (0,1,len(pairs)-1,len(pairs)):
        run = observe(first, identity, fresh_cache(), {}, limit)
        check(run.started == pairs[:limit] and run.result['coverage']['deferred'] == len(pairs)-limit,
              'fresh budget prefix')
        budgets.append(dict(limit=limit, starts=len(run.started), deferred=run.result['coverage']['deferred']))
    # Deliberately oversized input derived from the capture. Drop its private resource token.
    packet = copy.deepcopy(first[0])
    mesh = next(m for m in packet['capture']['meshes'] if m['object_id'] == pairs[0][0])
    mesh['faces'] += [mesh['faces'][0]] * (4097-len(mesh['faces']))
    oversized = (packet, None, None, None)
    cache, progress = fresh_cache(), {}
    one = observe(oversized, identity, cache, progress, 1)
    check(one.started == pairs[:1] and one.result['coverage']['unknown'] == 1 and not cache._measurements,
          'oversized first miss bypasses cache')
    whole = observe(oversized, identity, cache, progress)
    retried = observe(oversized, identity, cache, progress)
    unknown = set(progress['unknown'])
    check(whole.started[-1] == pairs[0] and set(retried.started) == unknown and len(unknown) == 11
          and len(cache._measurements) == retried.work['continuation_hits'] == 55
          and retried.result == whole.result, 'unknowns retry last and consume real budget')
    cache, progress = fresh_cache(), {}
    a = observe(first, identity, cache, progress)
    second = fixture(6)
    b = observe(second, identity, cache, progress)
    check(a.result['binding']['document_epoch'] != b.result['binding']['document_epoch']
          and b.result == observe(second, identity, fresh_cache(), {}).result and b.started == pairs
          and not b.work['continuation_hits'] and not b.work['cache_hits'], 'document switch')
    edit = edit_study(*edit_fixtures(archive, 'Assembly_scan_edit', 2), identity)
    write(args.output, dict(source=identity['source_sha256'], cuts=cuts, evictions=evictions, budgets=budgets,
                            oversized=dict(reasons=sorted({r['reason'] for r in retried.result['unresolved']}), retry=len(unknown),
                                valid_progress=retried.work['continuation_hits']),
                            new_document_starts=len(b.started), edit=edit,
                            live_width=1, reason='a cut inside the first kernel precedes every later physical start'))


if __name__ == '__main__':
    main()
