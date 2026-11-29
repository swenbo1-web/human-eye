"""Replay the eight accepted holdouts and two closed native controls on the isolated installation."""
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

BATCH = 'M4-NEAREST-FOCUS-FOREGROUND-FEEDBACK-001'
PREVIOUS = 'M4-NEAREST-FOCUS-LOCALIZED-PROBES-001'
BASE = '2f80ba2cf70ce99f8848b47da50e9ea270247e7e1d084bdc0f85f68d6157341a'
INDEX = '2461146dc8604019cf0fdc9050d4ef40467daed7a3a82d1b1d2b4bd899be1b5f'
ARCHIVE = '067ecc2314aff5f1929a1409723a2dea12124638d2a5f721105ad5981063308e'
WORKER = 'preflight/regression/frozen_replay_worker.py'
WORKER_SHA = 'd8d8c3f23688a9822c8b1d647682d043ac8cccbeb129a7d6ad9a67996a6edfd7'
REVIEW = 'f634cd6923bf9af7677c6d04ba99b9475cb0d08176dbe7a9a170b81b607a1e4a'
HOLDOUTS = {
    'q61': 'e17c480564f13c20af86cc214ad3673763b56958501473d666f4987737f3a603',
    'q62': '6fccfdb73e6afb0ec842e9e9573b7c75be27e1ac973e26e7751131b9b0ac101b',
    'q63': '718b3ec4379a4d2785725645fb6688cf343beb86b0367c5238e02f4a06459813',
    'q66': '6f97d1933e28690061bdf77ae997234f993d69b68430e7e1c2bd38b303887644',
    'q67': '91c9aaa4dded5934b6a444adf40627f83e71774e6486d604acd28b9b6345e32f',
    'q69': 'a1ffb11aa4668be7024fa2b025812db9aa95cf7cd1d0fc743185a4f57cae5485',
    'q71': 'ea47e56eddea658ccaa43d7d43c754fdf224d5a2ebe400e77d955ed598ee519b',
    'q72': '04dbaee7c4d954ed7686e5bc0162e3be8c054f0ed9675573411a4682de3f7283',
}
LIVE = {'CENTER_STRIP':8, 'VISIBLE':10}
CASES = {'q61':(102,2), 'q62':(455,2), 'q63':(44,2), 'q66':(1166,2),
         'q67':(425,2), 'q69':(455,2), 'q71':(425,2), 'q72':(455,2),
         'CENTER_STRIP':(761,2), 'VISIBLE':(25279,1)}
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


def clocks(producer):
    stages = producer['stages']
    selector = stages.get('focus_view_direction_selection', {})
    rectangular = selector.get('rectangular_channel', {})
    localized = rectangular.get('localized_probe', {})
    return {'service_ns': stages['service_total']['elapsed_ns'],
            'selector_ns': selector.get('elapsed_ns'),
            'rectangular_proposal_ns': rectangular.get('proposal_ns'),
            'camera_and_uniform_ns': rectangular.get('probe_ns'),
            'localized_ns': localized.get('elapsed_ns')}


def previous_runs(previous, sealed):
    review_dir = previous / 'review/admin'
    raw_review = (review_dir/'B_REVIEW.json').read_bytes()
    assert digest(raw_review) == REVIEW
    review = json.loads(raw_review)
    for label, expected_sha in HOLDOUTS.items():
        source = (review_dir/'holdout_inputs'/f'{label}.json').read_bytes()
        assert digest(source) == expected_sha
        item = json.loads(source)
        paths = review_dir / 'holdout_runs/B' / label
        tx = read(paths/'REQUEST.json')
        assert tx['params']['arguments'] == item['arguments']
        score = review[label]
        assert score['visible'] and score['pixels'] == CASES[label][0]
        yield label, json.dumps(item['capture'], allow_nan=False).encode(), tx, read(paths/'RESPONSE.json'), read(
            paths/'PRODUCER.json'), score['frames']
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
               json.loads(sealed(arm + f'cases/{label}/PRODUCER.json')), None)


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
        for label, capture, tx, rx, producer, private_frame_pins in previous_runs(previous, sealed):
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
            old_selector = producer['stages'].get('focus_view_direction_selection', {})
            local = selector.get('rectangular_channel', {}).get('localized_probe', {})
            original_local = old_selector.get('rectangular_channel', {}).get('localized_probe', {})
            assert local.get('samples_checked', 0) == original_local.get('samples_checked', 0)
            assert local.get('selected_candidate') == original_local.get('selected_candidate')
            assert local.get('candidates') == original_local.get('candidates')
            assert not any('foreground' in key for key in local)
            frames = new_producer['constructed_frames']
            assert len(frames) == len(producer['constructed_frames']) == rasters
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
                    old_bytes = sealed(relative) if private_frame_pins is None else old_path.read_bytes()
                    if private_frame_pins is not None:
                        assert digest(old_bytes) == private_frame_pins[i][f'{name.lower()}_sha256']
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
                            'same_pose_images_arrays_and_nearest': True, 'worker_exit': 0,
                            'same_legacy_sparse_samples': True,
                            'phase_clocks_ns': {'prior': clocks(producer), 'replayed': clocks(new_producer)}}
    write(output / 'RESULT.json', {'passed': True, 'cases': cases, 'raster_count': sum(row['actual_rasters'] for row in cases.values()),
          'runtime_source_sha256': custody['source_sha256'], 'zero_Blender': True, 'zero_models': True,
          'prior_holdout_review_sha256': REVIEW,'baseline_ARCHIVE_sha256': ARCHIVE, 'baseline_index_sha256': INDEX, 'worker_sha256': WORKER_SHA})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=lambda p: Path(p).resolve(strict=True))
    parser.add_argument('--baseline-sanity', action='store_true')
    args = parser.parse_args()
    run(args.root, args.baseline_sanity)
