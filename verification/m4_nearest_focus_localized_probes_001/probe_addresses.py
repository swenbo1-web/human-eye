"""Locate the closed live probe addresses without dispatching any new observations."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

BATCH = 'M4-NEAREST-FOCUS-LOCALIZED-PROBES-001'


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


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
