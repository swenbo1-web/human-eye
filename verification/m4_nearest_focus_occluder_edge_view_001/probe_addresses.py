"""Locate the closed live probe addresses without dispatching any new observations."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

BATCH = 'M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()



def check_batches(local):
    proof = local.get('foreground_feedback')
    if not proof or 'batches' not in proof:
        return None
    checked, sources, seeds = {}, {}, {}
    total = 0
    for i, batch in enumerate(proof['batches']):
        name = batch['candidate']
        trial, trace = local['candidates'][name], proof['candidates'][name]
        start, stop = batch['sample_range']
        assert batch['batch_index'] == i and start == checked.get(name, 0)
        assert 0 < stop-start <= 8 and stop <= len(trial['samples'])
        assert batch['available_before'] - batch['available_after_samples'] == stop-start
        assert batch['available_after_samples'] - batch['available_after_update'] == batch['excluded_centres']
        assert batch['source_range'][0] == sources.get(name,0) and batch['seed_range'][0] == seeds.get(name,0)
        sources[name], seeds[name] = batch['source_range'][1], batch['seed_range'][1]
        for row in trace['seed_samples'][slice(*batch['seed_range'])]:
            sample = trial['samples'][row['sample_index']]
            assert row['sample_index'] < stop and row['batch_index'] == i
            assert row['object_index'] == sample['owner_object_index']
            assert row['source_triangle_index'] == sample['owner_source_triangle_index']
            assert row['depth_m'] == sample['depth_m'] and not sample['target_hit']
        total += stop-start
        assert batch['total_samples'] == total <= 64
        checked[name] = stop
    assert total == local['samples_checked']
    assert sum(proof[k] for k in ('scout_samples','feedback_samples','ordinary_remainder_samples')) == total
    for name,trace in proof['candidates'].items():
        assert checked.get(name,0) == len(local['candidates'][name]['samples'])
        assert sources.get(name,0) == len(trace['sources']) and seeds.get(name,0) == len(trace['seed_samples'])
    selected = local.get('selected_candidate')
    if selected is not None:
        assert sum(x.get('target_hit',False) for x in local['candidates'][selected]['samples']) >= 16
    return {'batches':len(proof['batches']),'samples':total,'by_candidate':checked}



def edge_inventory(producer, local_count):
    edge = producer.get('focus_occluder_edge')
    work = producer['work'].get('focus_occluder_edge_probe_samples', 0)
    if edge is None:
        assert work == 0
        return None
    frames = producer['constructed_frames']
    if 'focus_view_direction_selection' not in producer['stages']:
        assert work == 0
        return {'reused': True, 'state': edge['state'], 'samples': 0,
                'first_frame': edge['first_frame']}
    first = frames[0]
    assert all(first[key] == value for key, value in edge['first_frame'].items())
    assert edge['previous_local_samples'] == local_count
    assert edge['edge_local_samples'] == work <= 64-local_count
    checked = set()
    for name, trial in edge['candidates'].items():
        width, height = trial['pose']['size_px']
        for point in trial['samples']:
            row, column = point['row'], point['column']
            key = name, row, column
            assert 0 <= row < height and 0 <= column < width and key not in checked
            checked.add(key)
    assert len(checked) == work
    iterations = check_batches({
        'foreground_feedback': edge.get('foreground_feedback'),
        'samples_checked': work,
        'candidates': edge['candidates'],
        'selected_candidate': edge.get('selected_candidate'),
    })
    return {'reused': False, 'samples': work, 'proof': edge, 'verified_iteration': iterations}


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
               'uniform': {}, 'localized': None,
               'stage_elapsed_ns': {k: v['elapsed_ns'] for k, v in stages.items()
                                    if isinstance(v, dict) and 'elapsed_ns' in v}}
        stage = stages.get('focus_view_direction_selection')
        if not stage:
            row['occluder_edge'] = edge_inventory(producer, 0)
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
            row['verified_iteration'] = check_batches(local)
        row['occluder_edge'] = edge_inventory(producer, len(checked) if local is not None else 0)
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
