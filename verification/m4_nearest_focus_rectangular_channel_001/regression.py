"""Replay three prior accepted nearest-surface cases on the isolated installation."""
import argparse
import base64
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import time
from zipfile import ZipFile

import numpy as np

BATCH = 'M4-NEAREST-FOCUS-RECTANGULAR-CHANNEL-001'
PREVIOUS = 'M4-NEAREST-FOCUS-STRAIGHT-CREASE-001'
BASE = 'd1ecc37942cb538ba0ce09599be06bc07939642daab593e3a2d0681be78cc445'
INDEX = '2c6fbde93bf89c1afcd8765b43af4897231814f5cafb7a5a4a0fd3c7009121c7'
ARCHIVE = '6c64006f1e270f21bdbf211d45a064296ebc61094fbc15963dd95f98d10edad8'
H12_INPUT = 'd116809bde87d142c833b54724f778245891f219b1e48e0917160b580662742b'
H12_AUDIT = '9c63c36e3aa50af05957304ddca2b8bac21ce26ecd072487d0a60a3df71dd5ee'
WORKER = ('postflight/frozen_sources/verification/'
          'm4_nearest_focus_straight_crease_001/prior_control.py')
WORKER_SHA = 'd8d8c3f23688a9822c8b1d647682d043ac8cccbeb129a7d6ad9a67996a6edfd7'
PIXELS = {'k24': 34162, 'd27': 34545, 'h12': 34163}
ARRAYS = ('color', 'depth', 'owners', 'triangle_ids', 'face_patch_offsets')


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open('x', encoding='utf8', newline='\n') as out:
        json.dump(value, out, sort_keys=True, indent=2, ensure_ascii=False)
        out.write('\n')


def digest(raw):
    return sha256(raw).hexdigest()


def wire(raw):
    return [json.loads(line) for line in raw.splitlines()]


def returned(response):
    assert not response['result']['isError']
    return json.loads(response['result']['content'][0]['text'])


def image_blocks(response):
    return [base64.b64decode(row['data'], validate=True)
            for row in response['result']['content'] if row['type'] == 'image']


def previous_runs(previous, sealed):
    h12 = previous / 'review/admin'
    h12_raw = (h12 / 'holdout_inputs/h12.json').read_bytes()
    truth_raw = (h12 / 'HOLDOUT_B.json').read_bytes()
    assert digest(h12_raw) == H12_INPUT and digest(truth_raw) == H12_AUDIT
    h12_expected = json.loads(truth_raw)['h12']
    h12_input = json.loads(h12_raw)
    h12_run = h12 / 'holdout_runs/B/h12'
    h12_request = read(h12_run / 'REQUEST.json')
    assert h12_request['params']['arguments'] == h12_input['arguments']
    older = 'preflight/prior_controls/planar_fan/'
    d27_tx = wire(sealed(older + 'TX.bin'))
    d27_rx = wire(sealed(older + 'RX.bin'))
    assert d27_rx[0]['result']['_meta']['human_eye']['source_sha256'] == BASE
    assert d27_tx[1]['params']['arguments']['query']['objects'][0]['name'] == 'Piece'
    yield ('k24', sealed('slots/B/initial_capture.json'),
           json.loads(sealed('slots/B/wire/003/TX.bin')),
           json.loads(sealed('slots/B/wire/003/RX.bin')),
           json.loads(sealed('slots/B/cases/k24/PRODUCER.json')), None)
    yield ('d27', sealed('preflight/retained_positive_controls/planar_fan/CAPTURE.json'),
           d27_tx[1], d27_rx[1], json.loads(sealed(older + 'PRODUCERS.json'))[0], None)
    yield ('h12', json.dumps(h12_input['capture']).encode(), h12_request,
           read(h12_run / 'RESPONSE.json'), read(h12_run / 'PRODUCER.json'),
           h12_expected['frames'])


def run(root, baseline_sanity=False):
    assert root.name == BATCH and not (root / 'slots/B').exists()
    previous = root.parent / PREVIOUS
    output = root / 'preflight' / ('baseline_regression_sanity' if baseline_sanity else 'regression')
    output.mkdir(exist_ok=False)
    installed = previous if baseline_sanity else root
    custody = read(installed / 'preflight/INSTALL_CUSTODY.json')
    index_path = previous / 'sealed/RAW_INDEX.json'
    archive_path = previous / 'sealed/ORIGINAL_RUNTIME.zip'
    assert digest(index_path.read_bytes()) == INDEX and digest(archive_path.read_bytes()) == ARCHIVE
    index = read(index_path)['members']
    worker_path = output / 'frozen_replay_worker.py'
    cases = {}
    with ZipFile(archive_path) as archive:
        def sealed(member):
            raw = archive.read(member)
            assert index[member] == {'bytes': len(raw), 'sha256': digest(raw)}
            assert raw == (previous / member).read_bytes(), member
            return raw

        worker = sealed(WORKER)
        assert digest(worker) == WORKER_SHA
        worker_path.write_bytes(worker)
        for label, capture, tx, rx, producer, h12_frames in previous_runs(previous, sealed):
            folder = output / label
            retained = folder / 'source'
            retained.mkdir(parents=True, exist_ok=False)
            (retained / 'CAPTURE.json').write_bytes(capture)
            init = {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                    'params': {'protocolVersion': '2025-03-26', 'capabilities': {},
                               'clientInfo': {'name': 'frozen-regression', 'version': '1'}}}
            queries = (init, dict(tx, id=2))
            sent = b''.join(json.dumps(x, separators=(',', ':'), allow_nan=False).encode() + b'\n'
                            for x in queries)
            (folder / 'TX.bin').write_bytes(sent)
            cmd = [sys.executable, '-IB', '-X', 'utf8', str(worker_path), 'worker',
                   custody['installation']['path'], str(retained), str(folder)]
            started = time.perf_counter_ns()
            proc = subprocess.run(cmd, cwd=folder, input=sent, capture_output=True, timeout=60,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
            (folder / 'RX.bin').write_bytes(proc.stdout)
            (folder / 'STDERR.bin').write_bytes(proc.stderr)
            write(folder / 'PROCESS.json', {'exit': proc.returncode,
                  'subprocess_wall_ns': time.perf_counter_ns() - started})
            assert proc.returncode == 0 and read(folder / 'CLOSED.json') == ['public_stdio_eof_closed_replay_host']
            handshake, response = wire(proc.stdout)
            assert [handshake['id'], response['id']] == [1, 2]
            assert response['id'] == 2 and tx['id'] == rx['id']
            assert handshake['result']['_meta']['human_eye']['source_sha256'] == custody['source_sha256']
            old_reply, new_reply = returned(rx), returned(response)
            assert old_reply['status'] == new_reply['status'] == 'complete'
            old_focus, new_focus = (x['facts']['focus'] for x in (old_reply, new_reply))
            assert old_focus['nearest_surface'] == new_focus['nearest_surface']
            assert all(x['sample']['selected_surface_pixels'] == PIXELS[label] for x in (old_focus, new_focus))
            new_producer, = read(folder / 'PRODUCERS.json')
            assert producer['work']['raster_attempts'] == new_producer['work']['raster_attempts'] == 2
            frames = new_producer['constructed_frames']
            assert len(frames) == len(producer['constructed_frames']) == 2
            checked = []
            for i, (orig, current) in enumerate(zip(producer['constructed_frames'], frames, strict=True)):
                assert orig['view_name'] == current['view_name'] and orig['pose'] == current['pose']
                old_files, new_files = [], []
                for name, raw_key, hash_key in [('PNG', 'image_path', 'image_sha256'),
                                                 ('NPZ', 'arrays_path', 'arrays_sha256')]:
                    old_path = Path(orig[raw_key]).resolve(strict=True)
                    new_path = Path(current[raw_key]).resolve(strict=True)
                    assert new_path.is_relative_to(folder)
                    relative = old_path.relative_to(previous).as_posix()
                    old_bytes = sealed(relative) if h12_frames is None else old_path.read_bytes()
                    new_bytes = new_path.read_bytes()
                    if h12_frames is not None:
                        assert digest(old_bytes) == h12_frames[i][f'{name.lower()}_sha256']
                    assert digest(old_bytes) == orig[hash_key] and digest(new_bytes) == current[hash_key]
                    old_files.append(old_bytes)
                    new_files.append(new_bytes)
                assert old_files[0] == new_files[0]
                with np.load(io.BytesIO(old_files[1]), allow_pickle=False) as old, np.load(
                    io.BytesIO(new_files[1]), allow_pickle=False
                ) as new:
                    assert all((old[k].shape, old[k].dtype, old[k].tobytes()) ==
                               (new[k].shape, new[k].dtype, new[k].tobytes()) for k in ARRAYS)
                checked.append({'view': current['view_name'], 'PNG_sha256': digest(new_files[0]),
                                'NPZ_sha256': digest(new_files[1]), 'paired_arrays': list(ARRAYS)})
            assert image_blocks(rx) == image_blocks(response)
            cases[label] = {'pixels': PIXELS[label], 'frames': checked, 'actual_rasters': 2,
                            'same_pose_images_arrays_and_nearest': True, 'worker_exit': 0}
    write(output / 'RESULT.json', {'passed': True, 'cases': cases, 'raster_count': 6,
          'runtime_source_sha256': custody['source_sha256'], 'zero_Blender': True, 'zero_models': True,
          'baseline_ARCHIVE_sha256': ARCHIVE, 'baseline_index_sha256': INDEX, 'worker_sha256': WORKER_SHA})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=lambda p: Path(p).resolve(strict=True))
    parser.add_argument('--baseline-sanity', action='store_true')
    args = parser.parse_args()
    run(args.root, args.baseline_sanity)
