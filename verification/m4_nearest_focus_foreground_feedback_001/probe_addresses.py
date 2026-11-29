"""Locate the closed live probe addresses without dispatching any new observations."""
import argparse
from collections import defaultdict
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

BATCH = 'M4-NEAREST-FOCUS-FOREGROUND-FEEDBACK-001'


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def feedback_inventory(local, size):
    feedback = local.get('foreground_feedback')
    if feedback is None:
        return None
    checked = 0
    result = {}
    for name, candidate in feedback['candidates'].items():
        trial = local['candidates'][name]
        samples = trial['samples']
        sources = {(seed['object_index'], seed['source_triangle_index'])
                   for seed in candidate['seed_samples']}
        dispatched = candidate['feedback_sample_range']
        for seed in candidate['seed_samples']:
            sample = samples[seed['sample_index']]
            assert all(seed[k] == sample[k] for k in ('row','column','depth_m'))
            assert seed['object_index'] == sample['owner_object_index']
            assert seed['source_triangle_index'] == sample['owner_source_triangle_index']
            assert not sample['target_hit']
            assert dispatched is None or seed['sample_index'] < dispatched[0]
        rows = defaultdict(list)
        for entry in candidate['sources']:
            assert (entry['object_index'],entry['seed_source_triangle_index']) in sources
            for row, lo, hi in entry.get('excluded_spans', ()):
                assert entry['state'] == 'strictly_foreground'
                assert Fraction(entry['min_depth_gap_m_exact']) > Fraction(entry['depth_guard_m_exact'])
                assert 0 <= row < size and 0 <= lo <= hi < size
                rows[row].append((lo,hi))
        for spans in rows.values():
            spans.sort()
            assert all(a[1] < b[0] for a,b in zip(spans,spans[1:]))
        def was_excluded(sample):
            return any(lo <= sample['column'] <= hi for lo,hi in rows[sample['row']])
        excluded = sum(hi-lo+1 for spans in rows.values() for lo,hi in spans)
        assert excluded == candidate['excluded_centres']
        assert not any(was_excluded(seed) for seed in candidate['seed_samples'])
        if dispatched is not None:
            start, stop = dispatched
            assert 0 <= start < stop <= len(samples)
            assert not any(was_excluded(s) for s in samples[start:stop])
            checked += stop-start
        result[name] = {'seed_faces':len(sources),'excluded_centres':excluded,
                        'followup_range_in_raw_samples':dispatched}
    assert checked == feedback['feedback_samples']
    assert feedback['initial_samples'] + checked <= local['samples_checked'] <= 64
    return result


def arm_inventory(root, arm, cases):
    inventory = {}
    for label in cases:
        case = root / 'slots' / arm / 'cases' / label
        path = case / 'PRODUCER.json'
        work_path = case / 'WORK.json'
        producer = read(path)
        work = producer['work']
        stages = producer['stages']
        row = {'producer': path.relative_to(root).as_posix(), 'producer_sha256': digest(path),
               'work': work_path.relative_to(root).as_posix(), 'work_sha256': digest(work_path),
               'uniform': {}, 'localized': None, 'foreground_verified_inventory': None,
               'stage_elapsed_ns': {k: v['elapsed_ns'] for k, v in stages.items()
                                    if isinstance(v, dict) and 'elapsed_ns' in v}}
        stage = stages.get('focus_view_direction_selection')
        if not stage:
            inventory[label] = row
            continue
        frames = producer['constructed_frames']
        assert frames and stage['grid_size'] == 8
        size, height = frames[0]['pose']['size_px']
        assert size == height and all(f['pose']['size_px'] == [size,height] for f in frames)
        axis = [(2*i + 1)*size // 16 for i in range(8)]
        row['uniform'] = {
            name: {'row_axis_px': axis, 'column_axis_px': axis,
                   'target_to_eye_unit': stage['directions_world'][name], 'target_hit_count': count}
            for name, count in stage['votes'].items()
        }
        assert len(row['uniform']) * 64 == work['focus_view_probe_samples']
        local = stage.get('rectangular_channel', {}).get('localized_probe')
        if local is not None:
            checked = set()
            for name, trial in local['candidates'].items():
                assert name in row['uniform'] and trial['pose']['size_px'] == [size,height]
                assert trial['pose']['target_to_eye_unit'] == row['uniform'][name]['target_to_eye_unit']
                for sample in trial['samples']:
                    r,c = sample['row'],sample['column']
                    key = name,r,c
                    assert 0<=r<height and 0<=c<size and key not in checked
                    assert r not in axis or c not in axis
                    checked.add(key)
            assert len(checked)==local['samples_checked']<=64
            row['localized'] = local
            row['foreground_verified_inventory'] = feedback_inventory(local, size)
        inventory[label] = row
    return inventory


def main(root):
    root = root.resolve(strict=True)
    assert root.name == BATCH
    score = root/'postflight/FORMAL_AUDIT.json'
    report = read(score)
    assert report['passed'] and report['formal_Blender']==2 and report['model_calls']==0
    rows = {arm:arm_inventory(root,arm,record['cases']) for arm,record in report['arms'].items()}
    output = root/'postflight/PROBE_ADDRESS_INDEX.json'
    with output.open('x',encoding='utf8',newline='\n') as stream:
        json.dump({'passed':True,'audit_sha256':digest(score),
                   'uniform_layout':'cartesian product of row and column axes, sample centre is +0.5 on each',
                   'original_renders_or_probes_added':0,'arms':rows},stream,ensure_ascii=False,sort_keys=True,indent=2)
        stream.write('\n')
    print(json.dumps({'index_sha256':digest(output),'cases_by_arm':{k:len(v) for k,v in rows.items()}}))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    main(p.parse_args().root)
