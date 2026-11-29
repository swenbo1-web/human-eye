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

BATCH = 'M4-NEAREST-FOCUS-LOCALIZED-PROBES-001'
PREVIOUS = 'M4-NEAREST-FOCUS-PARTIAL-SOURCE-001'
BASE = '6c2bcf21d68770f320ce9703cf8c2dcb8c2cef6b619392e940ef50c4ffc02e87'
INDEX = '306f1972692dfa73c51307e88e6db42119e63bf6a38c6ae410a5c428672ddadb'
ARCHIVE = '5f2869d52ae11262f8a918b1cb51d50c81682b3e40d0d5abf772a515fd71f6b3'
WORKER = 'preflight/regression/frozen_replay_worker.py'
WORKER_SHA = 'd8d8c3f23688a9822c8b1d647682d043ac8cccbeb129a7d6ad9a67996a6edfd7'
LIVE = {'r17':3, 'r20':6, 'VISIBLE':9}
LEGACY = ('h13','v71')
CASES = {'r17': (1174,2), 'r20': (1066,2), 'VISIBLE': (25279,1), 'h13': (33775,2), 'v71': (25399,2)}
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


def previous_runs(sealed):
    arm = 'slots/B/'
    capture = sealed(arm + 'initial_capture.json')
    startup = json.loads(sealed(arm + 'wire/001/RX.bin'))
    assert startup['result']['_meta']['human_eye']['source_sha256'] == BASE
    inventory = wire(sealed(arm + 'wire/INDEX.jsonl'))
    assert json.loads(sealed(arm + 'closed.json'))['same_before_after_capture']
    for label, call in LIVE.items():
        files = arm + f'wire/{call:03d}/'
        assert inventory[call-1]['label'] == label
        yield (label, capture, json.loads(sealed(files + 'TX.bin')), json.loads(sealed(files + 'RX.bin')),
               json.loads(sealed(arm + f'cases/{label}/PRODUCER.json')))
    for label in LEGACY:
        folder = f'preflight/regression/{label}/'
        init, request = wire(sealed(folder + 'TX.bin'))
        startup, result = wire(sealed(folder + 'RX.bin'))
        assert startup['result']['_meta']['human_eye']['source_sha256'] == BASE
        producer, = json.loads(sealed(folder + 'PRODUCERS.json'))
        assert json.loads(sealed(folder + 'PROCESS.json'))['exit'] == 0
        yield label, sealed(folder + 'source/CAPTURE.json'), request, result, producer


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
        for label, capture, tx, rx, producer in previous_runs(sealed):
            pixels, rasters = CASES[label]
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
            assert all(x['sample']['selected_surface_pixels'] == pixels for x in (old_focus, new_focus))
            new_producer, = read(folder / 'PRODUCERS.json')
            assert producer['work']['raster_attempts'] == new_producer['work']['raster_attempts'] == rasters
            selector = new_producer['stages'].get('focus_view_direction_selection', {})
            assert not any('localized' in key for key in selector.get('rectangular_channel', {}))
            assert not any('localized' in key for key in new_producer['work'])
            frames = new_producer['constructed_frames']
            assert len(frames) == len(producer['constructed_frames']) == rasters
            checked = []
            for orig, current in zip(producer['constructed_frames'], frames, strict=True):
                assert orig['view_name'] == current['view_name'] and orig['pose'] == current['pose']
                old_files, new_files = [], []
                for name, raw_key, hash_key in [('PNG', 'image_path', 'image_sha256'),
                                                 ('NPZ', 'arrays_path', 'arrays_sha256')]:
                    old_path = Path(orig[raw_key]).resolve(strict=True)
                    new_path = Path(current[raw_key]).resolve(strict=True)
                    assert new_path.is_relative_to(folder)
                    relative = old_path.relative_to(previous).as_posix()
                    old_bytes = sealed(relative)
                    new_bytes = new_path.read_bytes()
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
            cases[label] = {'pixels': pixels, 'frames': checked, 'actual_rasters': rasters,
                            'same_pose_images_arrays_and_nearest': True, 'worker_exit': 0}
    write(output / 'RESULT.json', {'passed': True, 'cases': cases, 'raster_count': sum(row['actual_rasters'] for row in cases.values()),
          'runtime_source_sha256': custody['source_sha256'], 'zero_Blender': True, 'zero_models': True,
          'baseline_ARCHIVE_sha256': ARCHIVE, 'baseline_index_sha256': INDEX, 'worker_sha256': WORKER_SHA})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=lambda p: Path(p).resolve(strict=True))
    parser.add_argument('--baseline-sanity', action='store_true')
    args = parser.parse_args()
    run(args.root, args.baseline_sanity)
