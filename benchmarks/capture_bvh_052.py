"""Capture the same original and edited geometry through two independently installed hosts."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import runpy
import subprocess
import sys
import time


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf8', newline='\n') as out:
        json.dump(obj, out, ensure_ascii=True, allow_nan=False, separators=(',', ':'))
        out.write('\n')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def acquire(release, port, focal, folder):
    entry = runpy.run_path(str(release / 'admin/target_runtime_entry.py'))
    binding = entry['validate_binding'](expected_python=sys.executable)
    sys.path.insert(0, binding['module_root'])
    identity, _ = entry['verify_imported_runtime'](binding)
    from human_eye_plugin.blender_mcp_host import BlenderMCPHost
    connector = BlenderMCPHost(binding['module_root'], port=port, timeout_s=30)
    receipts = []
    try:
        for _ in range(2):
            with connector.observation_transaction():
                packet = connector.capture_nearest_candidates(None, time.perf_counter_ns() + 30_000_000_000,
                                                               64 << 20, selector={'name': focal})
                receipts.append(packet)
        check(receipts[0] == receipts[1], 'repeat changed captured geometry or directory')
        host_sha = next(f['sha256'] for f in identity['source_files'] if f['path'] == 'human_eye_plugin/blender_host.py')
        check(packet['binding']['host_source_sha256'] == host_sha, 'native source')
        save(folder/'capture.json', receipts[0])
        save(folder/'identity.json', dict(runtime=identity['source_sha256'], host=host_sha,
                                         first_and_repeat_equal=True, capture_sha256=sha(folder/'capture.json')))
    finally:
        connector.close()


def read(path):
    return json.loads(path.read_bytes())


def compare_assets(args):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from run_bvh_nearest_051 import compare_captures
    spec = importlib.util.spec_from_file_location('bvh052_native', args.native_helper)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    args.output.mkdir(parents=True, exist_ok=False)
    releases = dict(base=args.base, candidate=args.candidate)
    for scene in read(args.scenes):
        name, focal = scene['name'], scene['focal']
        slot = args.output / 'sessions' / name
        change = slot / 'patch.json'
        save(change, dict(target_name=focal, vertices=[dict(index=0, co=[0.03125, 0.0625, 0.125])]))
        native = helper.NativeSession.start(blender=args.blender, asset=Path(scene['asset']), workspace=slot/'native',
                    condition='P', deadline_ns=time.perf_counter_ns()+180_000_000_000, max_calls=24,
                    expected_asset_sha256=scene['asset_sha256'], qa_vertex_patch=change)
        try:
            phases = {}
            for phase in ('original', 'edited'):
                if phase == 'edited':
                    native.qa_advance()
                packets, sources = [], []
                for arm, release in releases.items():
                    folder = args.output / phase / arm / name
                    binding = read(release/'admin/RUNTIME_BINDING.json')
                    subprocess.run([binding['dependency_python'], '-I', '-B', str(Path(__file__).resolve()),
                                    '--worker', str(release), '--port', str(native.port), '--focal', focal,
                                    '--output', str(folder)], check=True, timeout=75)
                    identity = read(folder / 'identity.json')
                    check(identity['runtime'] == binding['identity']['source_sha256'], 'installed runtime')
                    packets.append(read(folder / 'capture.json'))
                    sources.append(identity['host'])
                compare_captures(packets, sources)
                phases[phase] = packets[0]
            a, b = phases.values()
            check(a['binding']['host_identity'] == b['binding']['host_identity'] and
                  a['binding']['frame'] == b['binding']['frame'], 'same frame and document')
            def vertex(packet):
                return next(m for m in packet['capture']['meshes'] if m['name'] == focal)['vertices'][0]
            check(vertex(a) != vertex(b) and a['capture']['revision'] != b['capture']['revision'],
                  'edited input remained cached')
            save(slot / 'check.json', dict(focal=focal, frame=a['binding']['frame'], old_vertex=vertex(a),
                 new_vertex=vertex(b), old_revision=a['capture']['revision'], new_revision=b['capture']['revision'],
                 original_and_edited_checked=True, original_asset_sha256=scene['asset_sha256']))
        finally:
            closed = native.close()
            check(closed['process_reaped'] and closed['exit_code'] == 0 and closed['source_file_unchanged']
                  and closed['protected_files_unchanged'] and closed['error'] is None, 'close')
        print(name, 'matched both installed hosts before and after same-frame edit', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('base', 'candidate', 'blender', 'native-helper', 'scenes', 'worker', 'output'):
        parser.add_argument('--' + arg, type=Path)
    parser.add_argument('--port', type=int)
    parser.add_argument('--focal')
    options = parser.parse_args()
    if options.worker:
        acquire(options.worker, options.port, options.focal, options.output)
    else:
        compare_assets(options)
