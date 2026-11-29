"""Verify allocation decisions with the original physical batch constraints."""
import ast
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch


PARENT = '1b33f5b88c16c364413ba63258f3f46e50a52b1b'
MODULE = 'human_eye_plugin/observation_focus.py'
PRODUCT = Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0, str(PRODUCT))
from human_eye_plugin import observation_focus as focus


name = '_probe_foreground_feedback'
parent_source = subprocess.check_output(['git', 'show', f'{PARENT}:{MODULE}'], cwd=PRODUCT).decode()
node, = (n for n in ast.parse(parent_source).body if isinstance(n, ast.FunctionDef) and n.name == name)
baseline_namespace = vars(focus).copy()
exec(compile(ast.Module(body=[node], type_ignores=[]), f'{PARENT}:{MODULE}', 'exec'), baseline_namespace)
original = baseline_namespace[name]
candidate = focus._probe_foreground_feedback


def run(schedule, *, excluded=None, sizes=None, reject=(), limit=64, method=candidate):
    trials = []
    binding = dict.fromkeys(('capture_state', 'scene_revision', 'binding_sha256',
                             'display_identity', 'ordered_geometry_sha256'), 'synthetic-source')
    prepared = SimpleNamespace(binding=binding)
    localized = dict(samples_checked=0, selected_candidate=None, state='insufficient')
    checkpoints = []
    calls = []
    for camera in schedule:
        extent = (sizes or {}).get(camera, 64)
        points = [(0, col) for col in range(min(extent, limit))]
        trials.append(focus._ForegroundTrial(dict(name=camera), (), [(0, 0, extent - 1)],
                                             dict(hits=0, state='ready', samples=[]), points))
    answers = {n: iter(vals) for n, vals in schedule.items()}
    proof = {n: iter(vals) for n, vals in (excluded or {}).items()}

    def sample(owner, mask, camera, pixels, record, state, check_budget):
        assert owner is prepared
        key = camera['name']
        assert 0 < len(pixels) <= 8
        assert len(set(pixels)) == len(pixels)
        assert not {(p['row'], p['column']) for p in record['samples']}.intersection(pixels)
        assert state['samples_checked'] + len(pixels) <= limit
        hits = min(len(pixels), next(answers[key], 0))
        if key in reject:
            record['state'] = 'sampler_unavailable'
            hits = 0
        record['hits'] += hits
        record['samples'].extend(dict(row=r, column=c, target_hit=i < hits)
                                 for i, (r, c) in enumerate(pixels))
        state['samples_checked'] += len(pixels)
        calls.append(dict(candidate=key, addresses=pixels, actual_hits=hits))

    def observe(owner, mask, trial, stats, batch, check_budget):
        assert owner is prepared
        key = trial.camera['name']
        count = next(proof[key], 0) if key in proof else 0
        if count:
            points = [(r, c) for r, lo, hi in trial.spans for c in range(lo, hi + 1)]
            trial.spans = focus._foreground_remaining_spans(
                trial.spans, [dict(row=r, column=c) for r, c in points[-count:]])
            trial.trace['excluded_centres'] += min(count, len(points))

    with (patch.object(focus, '_localized_sample_batch', sample),
          patch.object(focus, '_foreground_update', observe),
          patch.object(focus, '_FOCUS_LOCALIZED_SAMPLE_LIMIT', limit)):
        method(prepared, (), trials, localized, checkpoints.append)
    batches = [{k: v for k, v in row.items() if not k.endswith('_ns')}
               for row in localized['foreground_feedback']['batches']]
    assert len(batches) == len(calls)
    assert localized['samples_checked'] == sum(len(call['addresses']) for call in calls)
    history = dict.fromkeys(schedule, 0)
    for row, call in zip(batches, calls, strict=True):
        key = call['candidate']
        assert row['candidate'] == key and row['hits_in_batch'] == call['actual_hits']
        if method is candidate:
            trace = row['allocation']
            prior_left = limit - row['total_samples'] + len(call['addresses'])
            assert trace['remaining_samples'] == prior_left
            assert [b['candidate'] for b in trace['candidates']] == list(schedule)
            for snapshot in trace['candidates']:
                assert snapshot['hits'] == history[snapshot['candidate']]
                remaining_hits = min(snapshot['pending_centres'], prior_left)
                feasible = (snapshot['sampler_available'] and remaining_hits > 0
                            and snapshot['hits'] + remaining_hits >= 16)
                assert snapshot['feasible'] == feasible
                assert snapshot['enumerable'] == (feasible and snapshot['excluded_centres'] > 0
                                                   and snapshot['pending_centres'] <= prior_left)
            selected = next(b for b in trace['candidates'] if b['candidate'] == key)
            assert selected['pending_centres'] == row['available_before'] and selected['feasible']
        history[key] += row['hits_in_batch']
    if localized['selected_candidate'] is not None:
        assert calls[-1]['candidate'] == localized['selected_candidate']
        assert history[localized['selected_candidate']] >= 16
    else:
        assert all(value < 16 for value in history.values())
    return dict(path=[c['candidate'] for c in calls], total=localized['samples_checked'],
                selected=localized['selected_candidate'], calls=calls, batches=batches, checkpoints=checkpoints)


def scrub_trace(evidence):
    return dict(evidence, batches=[{k: v for k, v in row.items() if k != 'allocation'} for row in evidence['batches']])


cases = {}
for label, schedule, exclusions in (
        ('single_clear', {'only': [8, 8]}, {}),
        ('single_with_feedback', {'only': [4, 4, 4, 4]}, {'only': [30]}),
        ('empty', {}, {})):
    new = run(schedule, excluded=exclusions)
    old = run(schedule, excluded=exclusions, method=original)
    assert scrub_trace(new) == old
    assert all(row['allocation']['reason'] == 'single_view' for row in new['batches'])
    cases[label] = new

preferences = {'wide': [7, 8, 1], 'narrow': [2, 8, 6]}
new = run(preferences, sizes={'wide': 88}, excluded={'narrow': [42]})
old = run(preferences, sizes={'wide': 88}, excluded={'narrow': [42]}, method=original)
assert old['path'][:3] == ['wide', 'narrow', 'wide'] and old['selected'] == 'wide'
assert new['path'] == ['wide', 'narrow', 'narrow', 'narrow'] and new['selected'] == 'narrow'
assert new['batches'][2]['allocation']['reason'] == 'enumerable_view'
assert [r['allocation']['reason'] for r in new['batches'][:2]] == ['scout_order', 'scout_order']
cases['prefer_enumerable'] = dict(new=new, old=old)

new = run({'narrow': [0, 0], 'other': [7, 8, 1]}, excluded={'narrow': [40]})
assert new['path'] == ['narrow', 'other', 'narrow', 'other', 'other'] and new['selected'] == 'other'
assert new['batches'][2]['allocation']['reason'] == 'enumerable_view'
assert new['batches'][3]['allocation']['reason'] == 'baseline_rank'
assert not new['batches'][3]['allocation']['candidates'][0]['feasible']
cases['projection_is_not_visibility'] = new

new = run({'unproven': [0], 'other': [7, 8, 1]}, sizes={'unproven': 24})
assert new['batches'][2]['allocation']['reason'] == 'baseline_rank' and new['path'][2] == 'other'
assert not new['batches'][2]['allocation']['candidates'][0]['enumerable']
cases['require_observed_exclusion'] = new

new = run({'Z': [3, 8, 5], 'A': [3], 'M': [2]}, excluded={'Z': [40], 'A': [40]})
assert new['path'][:4] == ['Z', 'A', 'M', 'Z']
assert new['selected'] == 'Z' and new['batches'][3]['allocation']['reason'] == 'enumerable_view'
cases['original_insertion_order_tie'] = new
new = run({'Z': [3], 'A': [3, 8, 5], 'M': [2]}, excluded={'Z': [38], 'A': [40]})
assert new['path'][:4] == ['Z', 'A', 'M', 'A'] and new['selected'] == 'A'
cases['excluded_tie'] = new

new = run({'exact': [3, 8, 5], 'over': [4], 'other': [2]}, excluded={'exact': [16], 'over': [15]})
trace = new['batches'][3]['allocation']
assert trace['remaining_samples'] == 40
assert [row['pending_centres'] for row in trace['candidates'][:2]] == [40, 41]
assert [row['enumerable'] for row in trace['candidates'][:2]] == [True, False]
assert new['path'][3] == 'exact' and new['selected'] == 'exact'
cases['remaining_equality'] = new

new = run({'short': [0], 'exact': [0, 8, 8]}, excluded={'short': [41], 'exact': [40]})
trace = new['batches'][2]['allocation']
assert [row['pending_centres'] for row in trace['candidates']] == [15, 16]
assert [row['feasible'] for row in trace['candidates']] == [False, True]
assert new['selected'] == 'exact' and new['total'] == 32
cases['sixteen_equality'] = new

new = run({'first': [5, 8, 3], 'second': [4], 'other': [1]},
          excluded={'first': [26], 'second': [16]})
assert new['selected'] == 'first'
assert [new['batches'][i]['allocation']['candidates'][1]['enumerable'] for i in (3, 4)] == [True, False]
cases['recheck_after_other_batch_spends_budget'] = new

new = run({'first': [3, 3, 8, 2], 'second': [2]}, excluded={'first': [0, 35]})
assert new['selected'] == 'first'
assert [new['batches'][i]['allocation']['reason'] for i in (2, 3)] == ['baseline_rank', 'enumerable_view']
cases['recheck_after_new_foreground_proof'] = new

new = run({'first': [7, 1, 0, 0, 0, 0, 8], 'second': [7]})
assert new['selected'] == 'first' and new['total'] == 64
cases['global_budget'] = new
new = run({'first': [8], 'second': [8]})
assert new['selected'] is None and new['total'] == 64
cases['no_cross_camera_pooling'] = new

new = run({'unavailable': [0], 'valid': [8, 8]}, reject=('unavailable',))
assert new['path'] == ['unavailable', 'valid', 'valid'] and new['selected'] == 'valid'
assert not new['batches'][1]['allocation']['candidates'][0]['sampler_available']
cases['sampler_refusal'] = new

dest = Path(sys.argv[2])
with dest.open('x', encoding='utf8') as f:
    json.dump(dict(passed=True, parent=PARENT,
                   source_sha256=sha256((PRODUCT / MODULE).read_bytes()).hexdigest(),
                   verifier_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                   cases=cases, software_frames=0, blender_launches=0, model_calls=0), f, indent=2)
