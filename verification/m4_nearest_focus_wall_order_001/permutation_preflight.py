"""Verify the installed public endpoint on three stored orderings of one scene."""
import argparse
import base64
from hashlib import sha256
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from boundary_controls import digest, put, read, replay_work_guard

BATCH = 'M4-NEAREST-FOCUS-WALL-ORDER-001'
PREVIOUS = 'M4-NEAREST-FOCUS-SIDE-CHANNEL-001'
ORIGINAL = '03c56720b5de9a53059ebd934640519aa2f24c35824065167973528747d047c1'
REVERSED = '1b78114fc286a55600ff6ba9a2fe26c017545852340c8602b949cd1ac87f29a9'


def verify(root):
    assert root.name == BATCH
    source = Path(__file__).resolve().parents[1] / 'm4_nearest_focus_side_channel_001/grade.py'
    assert digest(source) == '94fd0b13647877e7dcc2673d2c9d853f6db9e3f8c1d41f1252f5e382f801c38c'
    spec = importlib.util.spec_from_file_location('actual_previous_ray_auditor', source)
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    old = audit.old

    pre = root / 'preflight'
    historical = root.parent / PREVIOUS / 'review/admin'
    original_path = historical / 'holdout_inputs/s3.json'
    reversed_path = historical / 'order_diagnostic/INPUT.json'
    independent_path = pre / 'fixture/INDEPENDENT_PERMUTATION.json'
    assert digest(original_path) == ORIGINAL and digest(reversed_path) == REVERSED
    source_files = {'original': original_path, 'reversed': reversed_path, 'independent': independent_path}
    cases = {name: read(path) for name, path in source_files.items()}
    fixed = cases['original']
    query = fixed['arguments']
    _, wall_original = old.named(fixed['capture'], 'Shell')
    count = len(wall_original['faces'])
    assert count == 168
    maps = {
        'original': list(range(count)),
        'reversed': list(reversed(range(count))),
        'independent': [(37 * i + 11) % count for i in range(count)],
    }
    assert cases['independent']['wall_row_map_current_to_s3'] == maps['independent']
    custody = read(pre / 'INSTALL_CUSTODY.json')
    site = Path(custody['installation']['path'])
    output = pre / 'permutation_preflight'
    output.mkdir(exist_ok=False)
    result = {}
    comparable = {}
    for label, item in cases.items():
        capture = item['capture']
        wall_index, wall = old.named(capture, 'Shell')
        remap = maps[label]
        assert sorted(remap) == list(range(count))
        assert item['arguments'] == query
        assert wall['vertices'] == wall_original['vertices']
        assert wall['faces'] == [wall_original['faces'][row] for row in remap]
        assert len(capture['meshes']) == len(fixed['capture']['meshes'])
        for i, (a,b) in enumerate(zip(capture['meshes'],fixed['capture']['meshes'],strict=True)):
            if i != wall_index:
                assert a == b or (a['vertices'],a['faces']) == (b['vertices'],b['faces'])
        capture_path = output / f'{label}_CAPTURE.json'
        put(capture_path, capture)
        tx = output / f'{label}_REQUEST.json'
        put(tx, {'jsonrpc':'2.0','id':1,'method':'tools/call',
                 'params':{'name':'human_eye_scene_observe','arguments':query}})
        report = replay_work_guard(site, capture_path, tx, output / label, 'normal')
        assert report['status'] == 'complete' and report['sample_pixels'] >= 16 and report['identity'] == custody['source_sha256']
        assert report['side_state'] == 'sampled' and report['selection'].startswith('SIDE_CHANNEL_')
        side = report['side_details']
        path, = side['paths']
        assert path['object_index'] == wall_index and path['projected_wall_triangles'] == 48
        original_rows = path['wall_source_triangle_indices']
        actual_order = path['wall_processing_source_triangle_indices']
        assert len(set(original_rows)) == len(actual_order) == 48
        assert sorted(original_rows) == sorted(actual_order)
        checks, skips, precise = (side[key] for key in ('box_checks','box_skips','cell_triangle_checks'))
        assert checks == skips + precise and 0 < precise <= 512 and skips > 0

        folder = output / label
        rows = [json.loads(line) for line in (folder / 'RX.bin').read_bytes().splitlines()]
        packet = next(r['result'] for r in rows if r['id'] == 'test')
        result_body = json.loads(packet['content'][0]['text'])
        focus = result_body['facts']['focus']
        sample = focus['sample']
        anchor = sample['sampled_pixel']
        public_images = [base64.b64decode(x['data'],validate=True) for x in packet['content'] if x['type']=='image']
        producer = read(folder / 'PRODUCERS.json')['test']
        frame, = producer['frames']
        assert frame == producer['constructed_frames'][1]
        target_index, target = old.named(capture, 'Piece')
        winner = focus['primary_source_triangle_index']
        frame_audit = old.audit_frame(folder,frame,capture,producer,target_index,winner,anchor)
        assert frame_audit['winning_source_pixels']==report['sample_pixels']
        assert public_images == [Path(frame_audit['PNG']['path']).read_bytes()]
        direction, view, projection = old.verify_pose(frame)
        corners = old.source_triangle(target,winner)
        sections, wall_rows = audit.prior.recover_channel(wall,corners)
        assert sorted(wall_rows) == sorted(original_rows)
        with np.load(frame_audit['NPZ']['path'],allow_pickle=False) as a:
            p = old.pixel_points(np.array([anchor['row']]),np.array([anchor['column']]),a['depth'],view,projection)[0]
            offset=np.asarray(a['face_patch_offsets'])[target_index]
            mask=(a['owners']==target_index)&(a['triangle_ids']==offset+winner)
            owners_depth = {'mask':sha256(mask.tobytes()).hexdigest(),
                            'target_depth':sha256(a['depth'][mask].tobytes()).hexdigest()}
        hit = audit.ray_unblocked(old.rational_point(p),old.rational_point(direction),sections,capture,target_index,winner)
        comparable[label] = {'source_order':[remap[row] for row in actual_order],
                             'direction':direction.tolist(),'checks':[checks,skips,precise],
                             'pixels':report['sample_pixels'],'target_arrays':owners_depth}
        result[label] = dict(comparable[label], operation_count={'box_axis_checks':side['box_axis_checks'],
             'box_vertices_scanned':side['box_vertices_scanned'],'wall_sort_rows':side['wall_sort_rows']},
             role=label, published_png_sha256=frame_audit['PNG']['sha256'], ray_sections=hit['actual_sections_crossed'],
             displayed_triangles_tested=hit['displayed_triangle_tests'], raw_rx_sha256=report['raw_rx_sha256'],
             input_sha256=digest(source_files[label]), actual_rasters=2, worker_exit=report['close'])
    assert all(item==comparable['original'] for item in comparable.values())
    put(output / 'RESULT.json', {'passed':True,'formal_Blender':0,'models':0,'raster_count':6,
              'runtime_source_sha256':custody['source_sha256'],'cases':result})


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root', type=lambda p:Path(p).resolve(strict=True))
    verify(cli.parse_args().root)
