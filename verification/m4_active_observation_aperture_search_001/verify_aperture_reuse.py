"""Read the sealed same-camera trio without starting Blender or drawing again."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_contract as stock
import numpy as np
from PIL import Image

CASES = ('hole_open', 'hole_filled', 'closed_self')
CALIBRATION = 'tessellated_calibration'
APERTURE_INPUT = '6fc3e9af6f172c266897384888760123cbce60f02bc3cbc0c3e70e50cf642958'


def require_pin(record):
    path = Path(record['path']).resolve(strict=True)
    assert stock.pin(path) == record, path
    return path


def verify(root):
    pre = root / 'preflight'
    current = pre / 'aperture_calibration'
    prior = root.parent / 'M4-ACTIVE-OBSERVATION-TESSELLATED-OCCLUSION-001' / 'preflight'
    asset = stock.read(pre / 'fixture/ASSET_BINDING.json')
    assert stock.pin(require_pin(asset['asset']))['sha256'] == APERTURE_INPUT
    assert asset['save_count'] == asset['source_authoring_saves'] == 0
    original = stock.read(require_pin(asset['prior_binding']))
    assert stock.pin(require_pin(original['asset']))['sha256'] == APERTURE_INPUT
    for key in ('source', 'truth', 'pair', 'scopes'):
        assert require_pin(asset[key]).read_bytes() == require_pin(original[key]).read_bytes(), key
    requests = stock.read(require_pin(asset['prior_formal_source']))['sealed_fixture_files']['REQUESTS.json']
    assert require_pin(asset['requests']).read_bytes() == require_pin(requests['prior']).read_bytes()
    current_index = stock.read(require_pin(asset['stock']))
    old_index = stock.read(require_pin(original['stock']))
    for label, record in current_index['scenarios'].items():
        new_raw = require_pin(record['raw'])
        old_record = old_index['scenarios'][label]
        assert new_raw.read_bytes() == require_pin(old_record['raw']).read_bytes(), label
        record['raw'] = old_record['raw']
    assert current_index == old_index

    for filename in ('CAPTURE.json', 'RESULT.json'):
        assert (current / filename).read_bytes() == (prior / CALIBRATION / filename).read_bytes()
    original_proof = stock.read(current / 'RESULT.json')
    assert original_proof['passed'] and original_proof['no_camera_in_formal_arguments']
    require_pin(original_proof['source'])
    require_pin(original_proof['truth'])
    guide = stock.read(require_pin(original_proof['archived_actual_producer']))
    assert guide['constructed_frames'][-1]['pose'] == original_proof['exact_shared_camera']
    closed = prior / CALIBRATION / 'CLOSED_CONTROL_PROOF.json'
    assert stock.read(closed)['passed']

    archived = stock.read(current / 'CAPTURE.json')['scenarios']
    cases = stock.read(require_pin(asset['truth']))['cases']
    reads = {}
    for name in CASES:
        frame = stock.read(require_pin(original_proof['frame_records'][name]))
        assert frame['scope'] == name
        assert frame['frame']['pose'] == original_proof['exact_shared_camera']
        assert frame['frame']['image_sha256'] == frame['PNG']['sha256']
        assert frame['frame']['arrays_sha256'] == frame['NPZ']['sha256']
        with np.load(require_pin(frame['NPZ']), allow_pickle=False) as npz:
            color, depth, owners, triangles, offsets = (
                npz[k] for k in ('color', 'depth', 'owners', 'triangle_ids', 'face_patch_offsets')
            )
        with Image.open(require_pin(frame['PNG'])) as png:
            assert np.array_equal(color, np.asarray(png)), name
        meshes = archived[name]['meshes']
        objects = frame['frame']['image_scope']['objects']
        assert [m['name'] for m in meshes] == [o['object_name'] for o in objects]
        target = next(o['object_index'] for o in objects if o['object_name'] == cases[name]['target'])
        mask = (owners == target) & (triangles == offsets[target]) & np.isfinite(depth)
        assert sha256(mask.tobytes()).hexdigest() == frame['target_mask_sha256']
        assert int(mask.sum()) == frame['pixels'] == original_proof['source0_mask_pixels'][name]
        reads[name] = {
            'record': frame, 'mask': mask, 'depth': depth, 'owners': owners,
            'triangles': triangles, 'offsets': offsets
        }
    positive = reads['hole_open']
    through = positive['mask']
    assert int(through.sum()) >= 16
    evidence = {}
    for name in CASES[1:]:
        case = cases[name]
        extra = case['derived_variant']
        meshes = archived[name]['meshes']
        panel = next(
            (row['current_name'] for row in case['role_mapping'] if row['archived_name'] == 'Perforated panel'),
            case['target']
        )
        owner = next(i for i, row in enumerate(meshes) if row['name'] == panel)
        begin, end = extra['fill_source_rows']
        if 'self_owned_board_target_source_rows' in extra:
            base, _ = extra['self_owned_board_target_source_rows']
            begin += base
            end += base
        candidate = reads[name]
        assert not candidate['mask'].any()
        rows = candidate['triangles'][through] - candidate['offsets'][owner]
        assert np.all(candidate['owners'][through] == owner)
        assert np.all(begin <= rows) and np.all(rows < end)
        gap = positive['depth'][through] - candidate['depth'][through]
        assert np.isfinite(gap).all() and np.all(gap > 0)
        evidence[name] = {
            'same_pixel_coordinates': int(rows.size), 'owner': owner, 'owner_name': panel,
            'source_row_inclusive_minmax': [int(rows.min()), int(rows.max())],
            'binary64_depth_gap_m_minmax': [float(gap.min()), float(gap.max())]
        }
        saved = original_proof['matched_open_filled_rays'][name]
        assert evidence[name]['same_pixel_coordinates'] == saved['compared_real_pixel_count']
        assert evidence[name]['source_row_inclusive_minmax'] == saved['source_local_minmax']
        assert evidence[name]['binary64_depth_gap_m_minmax'] == [
            saved['positive_depth_difference_m_min'], saved['positive_depth_difference_m_max']
        ]
    receipt = {
        'passed': True, 'Blender': 0, 'model': 0, 'new_rasters': 0,
        'reused_current_byte_identical_blend': asset['asset'],
        'physical_calibration_is_distinct_from_natural_camera_selection': True,
        'guide': original_proof['archived_actual_producer'],
        'copied_capture': stock.pin(current / 'CAPTURE.json'),
        'copied_result': stock.pin(current / 'RESULT.json'),
        'closed_control_proof': stock.pin(closed),
        'source0_mask_pixels': {name: int(reads[name]['mask'].sum()) for name in CASES},
        'matched_open_filled_rays': evidence,
        'originals': {name: {k: reads[name]['record'][k] for k in ('PNG','NPZ')} for name in CASES}
    }
    path = current / 'ADMISSION.json'
    stock.save(path, receipt)
    print(stock.pin(path))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    verify(parser.parse_args().root.resolve(strict=True))
