"""Independently rasterize the retained native meshes at the archived optical-control pose."""
from pathlib import Path
import json
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from verify_actual import ROOT, check_ref, native_capture, sha, check_frame
from geometry_checks import read, raster, prior

CASES = ('hole_open', 'hole_filled', 'closed_self')
CAL = ROOT.parent / 'M4-ACTIVE-OBSERVATION-TESSELLATED-OCCLUSION-001' / 'preflight/tessellated_calibration'

def actual_captures(arm):
    slot = ROOT / 'slots' / arm
    events = read(slot/'HOST_CLOSED.json')['events']
    result, cache = {}, {}
    for seq, event in enumerate(events, 1):
        raw = check_ref(slot/'host_wire'/f'{seq:03}'/'RX.bin', event['rx'])
        prefix = 'HUMAN_EYE_BLENDER_MCP:'
        body = raw['result']['result']
        assert body.startswith(prefix)
        response = json.loads(body[len(prefix):])
        assert response['id'] == event['command_id']
        cap = native_capture(response['result'], cache)
        if event['scenario'] in CASES:
            assert event['scenario'] not in result
            result[event['scenario']] = cap
    assert set(result) == set(CASES)
    return result

def run():
    pose = read(CAL/'RESULT.json')['exact_shared_camera']
    original = read(ROOT/'preflight/fixture/TRUTH.json')['cases']
    calibrated = read(CAL/'CAPTURE.json')['scenarios']
    live = read(HERE/'NATIVE_REVIEW.json')
    results = {}
    for arm in 'AB':
        caps = actual_captures(arm)
        rays, out = {}, {}
        for label in CASES:
            cap = caps[label]
            for measured, frozen in zip(cap['meshes'], calibrated[label]['meshes'], strict=True):
                assert measured['name'] == frozen['name']
                for field in ('vertices', 'faces'):
                    assert measured[field] == frozen[field]
            target = live[arm]['cases'][label]['target']
            instance, = [i for i, mesh in enumerate(cap['meshes']) if mesh['name'] == target]
            owner, row, depth, _ = raster(cap, pose)
            mask = (owner == instance) & (row == 0)
            frame = read(CAL/label/'FRAME.json')['frame']
            assert frame['pose'] == pose
            opt = check_frame(cap, target, 0, frame)
            assert opt['all_objects_owner_or_source_mismatches'] == 0 and opt['selected'] == int(mask.sum())
            assert sha(Path(frame['image_path']).read_bytes()) == frame['image_sha256']
            assert sha(Path(frame['arrays_path']).read_bytes()) == frame['arrays_sha256']
            rays[label] = owner, row, depth, mask
            out[label] = dict(target=target, pixels=int(mask.sum()), actual_automatic_pixels=live[arm]['cases'][label]['pixels'],
                              source_mask_sha256=sha(mask.tobytes()), calibrated_png=frame['image_sha256'])
        _, _, open_depth, seen = rays['hole_open']
        assert int(seen.sum()) == 4358
        for label in ('hole_filled', 'closed_self'):
            cap = caps[label]
            own, row, z, mask = rays[label]
            variant = original[label]['derived_variant']
            lo, hi = variant['fill_source_rows']
            if label == 'closed_self':
                start = variant['self_owned_board_target_source_rows'][0]
                lo, hi = lo+start, hi+start
            instance = int(own[seen][0])
            assert not np.any(mask) and np.all(own[seen] == instance)
            assert (cap['meshes'][instance]['name'] == out[label]['target']) == (label == 'closed_self')
            assert np.all((row[seen] >= lo) & (row[seen] < hi)) and np.all(z[seen] < open_depth[seen])
            gap = open_depth[seen] - z[seen]
            out[label].update(strict_foreground_rays=int(seen.sum()), source_rows=[int(row[seen].min()), int(row[seen].max())],
                              min_depth_gap_m=float(gap.min()), max_depth_gap_m=float(gap.max()))
        results[arm] = out
    assert results['A']['hole_open']['actual_automatic_pixels']==0
    assert results['B']['hole_open']['actual_automatic_pixels']==4299
    for label in CASES:
        for field,v in results['A'][label].items():
            if field!='actual_automatic_pixels':assert v==results['B'][label][field]
    assert pose==read(ROOT/'preflight/aperture_calibration/RESULT.json')['exact_shared_camera']
    prior.write(HERE/'APERTURE_REVIEW.json', dict(actual_native_arms=2, fixed_pose_source='archived calibration only', cases=results['B']))
    print(results['B'])

if __name__ == '__main__':
    run()
