"""Exercise the actual scheduler and batch legality with synthetic outcomes."""
import ast
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
PRODUCT = Path(sys.argv[1]).resolve(strict=True)
PARENT = '37185a2e273e104dbfc5e245d2a327bcd69f50dc'
MODULE = 'human_eye_plugin/observation_focus.py'
sys.path.insert(0, str(PRODUCT))
from human_eye_plugin import observation_focus as focus


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


base_text = subprocess.check_output(['git', 'show', f'{PARENT}:{MODULE}'], cwd=PRODUCT).decode()
name = '_probe_foreground_feedback'
node, = (n for n in ast.parse(base_text).body if isinstance(n, ast.FunctionDef) and n.name == name)
baseline_namespace = vars(focus).copy()
exec(compile(ast.Module(body=[node], type_ignores=[]), f'{PARENT}:{MODULE}', 'exec'), baseline_namespace)
original = baseline_namespace[name]
candidate = focus._probe_foreground_feedback


def run(fn, schedule, *, exclude=None, sizes=None, limit=64, reject=frozenset()):
    plans, allocation = {}, []
    trial_rows = []
    binding = {f: 'test-source' for f in ('capture_state', 'scene_revision', 'binding_sha256',
                                        'display_identity', 'ordered_geometry_sha256')}
    prepared = SimpleNamespace(binding=binding)
    localized = dict(samples_checked=0, selected_candidate=None, state='insufficient')
    checkpoints = []
    recorded = {}
    for camera, answers in schedule.items():
        extent = (sizes or {}).get(camera, 64)
        pixels = [(0, i) for i in range(extent)]
        row = focus._ForegroundTrial(dict(name=camera), (), [(0, 0, extent - 1)],
                                     dict(hits=0, state='ready', samples=[]), pixels)
        trial_rows.append(row)
        plans[camera] = iter(answers)
        recorded[camera] = row

    def sample(other_prepared, mask, camera, positions, record, state, check_budget):
        assert other_prepared is prepared
        assert 0 < len(positions) <= 8
        assert state['samples_checked'] + len(positions) <= limit
        assert len(set(positions)) == len(positions)
        label = camera['name']
        known = {(s['row'], s['column']) for s in record['samples']}
        assert not known.intersection(positions)
        allocation.append((label, list(positions)))
        hits = min(len(positions), next(plans[label], 0))
        record['hits'] += hits
        if label in reject:
            record['state'] = 'sampler_unavailable'
        record['samples'].extend(dict(row=row, column=col, target_hit=i < hits)
                                 for i, (row, col) in enumerate(positions))
        state['samples_checked'] += len(positions)

    def foreground(other_prepared, mask, trial, stats, batch, check_budget):
        assert other_prepared is prepared
        requested = (exclude or {}).get(trial.camera['name'], 0)
        if requested and not trial.trace['excluded_centres']:
            points = [(row, col) for row, left, right in trial.spans for col in range(left, right + 1)]
            trial.spans = focus._foreground_remaining_spans(
                trial.spans, [dict(row=r, column=c) for r, c in points[-requested:]])
            trial.trace['excluded_centres'] += min(requested, len(points))

    with (patch.object(focus, '_localized_sample_batch', sample),
          patch.object(focus, '_foreground_update', foreground),
          patch.object(focus, '_FOCUS_LOCALIZED_SAMPLE_LIMIT', limit)):
        fn(prepared, (), trial_rows, localized, checkpoints.append)
    data = localized['foreground_feedback']
    batches = [{k: v for k, v in b.items() if not k.endswith('_ns')} for b in data['batches']]
    assert [b['candidate'] for b in batches] == [n for n, _ in allocation]
    assert data['state'] in ('matched', 'insufficient')
    assert sum(len(x) for _, x in allocation) == localized['samples_checked']
    if localized['selected_candidate']:
        assert recorded[localized['selected_candidate']].record['hits'] >= 16 and data['state'] == 'matched'
        assert batches[-1]['candidate'] == localized['selected_candidate']
    return dict(allocated_to=[n for n, _ in allocation], probes=allocation, batches=batches,
                samples=localized['samples_checked'], selected=localized['selected_candidate'],
                states=[row.record['state'] for row in trial_rows], checkpoints=checkpoints)


single_clear = run(candidate, {'only': [8, 8]})
assert single_clear == run(original, {'only': [8, 8]})
assert [b['phase'] for b in single_clear['batches']] == ['scout', 'scout']
single_tail = run(candidate, {'only': [4, 4, 4, 4]}, exclude={'only': 30})
assert single_tail == run(original, {'only': [4, 4, 4, 4]}, exclude={'only': 30})
empty = run(candidate, {})
assert empty == run(original, {}) and empty['samples'] == 0

early = run(candidate, {'first': [8, 8], 'second': [2], 'third': [1]})
assert early['allocated_to'] == ['first', 'second', 'third', 'first']
assert early['selected'] == 'first' and early['samples'] == 32
prior_early = run(original, {'first': [8, 8], 'second': [2], 'third': [1]})
assert prior_early['allocated_to'] == ['first', 'first'] and prior_early['samples'] == 16

exclusions = run(candidate, {'first': [3], 'second': [3, 8, 5], 'third': [2]},
                 exclude={'first': 2, 'second': 10, 'third': 40})
assert exclusions['allocated_to'] == ['first', 'second', 'third', 'second', 'second']
assert exclusions['selected'] == 'second'
assert [row['excluded_centres'] for row in exclusions['batches'][:3]] == [2, 10, 40]

ties = run(candidate, {'Z': [7, 8, 1], 'A': [7], 'M': [7]})
assert ties['allocated_to'] == ['Z', 'A', 'M', 'Z', 'Z'] and ties['selected'] == 'Z'
assert all(b['reserved_samples'] == 0 for b in ties['batches'])

no_pooling = run(candidate, {'first': [8], 'second': [8]})
assert no_pooling['selected'] is None
assert no_pooling['samples'] == 64 and sum(b['hits_in_batch'] for b in no_pooling['batches']) == 16
cap = run(candidate, {'first': [7, 1, 0, 0, 0, 0, 8], 'second': [7]})
assert cap['selected'] == 'first' and cap['samples'] == 64
small_cap = run(candidate, {'first': [4], 'second': [4], 'third': [4]}, limit=23)
assert small_cap['selected'] is None and small_cap['allocated_to'] == ['first', 'first']
assert small_cap['samples'] == 16
mid_cap = run(candidate, {'first': [4], 'second': [4], 'third': [4]}, limit=25)
assert mid_cap['selected'] is None and mid_cap['allocated_to'] == ['first', 'second']
refused = run(candidate, {'failed': [0], 'valid': [8, 8]}, reject={'failed'})
assert refused['allocated_to'] == ['failed', 'valid', 'valid'] and refused['selected'] == 'valid'

output = Path(sys.argv[2])
with output.open('x', encoding='utf8') as f:
    json.dump(dict(passed=True, base_commit=PARENT, candidate_source_sha256=sha(PRODUCT / MODULE),
                   verifier_sha256=sha(Path(__file__)), cases=dict(single_clear=single_clear, single_tail=single_tail,
                   empty=empty, early=early, baseline_early=prior_early, exclusions=exclusions,
                   ties=ties, no_pooling=no_pooling, exact_cap=cap, tighter_cap=small_cap,
                   intermediate_cap=mid_cap, refused=refused),
                   synthetic_outcomes_only=True, software_frames=0, blender_launches=0, model_calls=0), f, indent=2)
