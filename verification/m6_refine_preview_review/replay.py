"""Recheck one archived Fengchi editing sequence on private file copies, with the original 017 code."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ARCHIVE = Path('D:/HumanEye/runs/M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017')
IMPLEMENTATION = Path('D:/CodexStorage/worktrees/m6-model-selection/hefe')
COMMIT = 'a3a0e94bee6dd532105198c088ea4419791b708c'
INVENTORY_SHA = 'f5742a43ca62c319689c9e105473987df4d1ad810fbe5ac31a6869cd6d75305f'
SLOT = Path('wind/runtime/formal_001/wind_s02')
WIRE = SLOT / 'human_eye_observe_native/22692'
MODULE = Path('verification/m6_plugin_scene_find_local_pull_017/wind')
PRIOR = Path('verification/m6_plugin_fengchi_native_refine_016')
SOURCES = (MODULE/'wind_pull.py', MODULE/'wind_mesh.py', PRIOR/'native016.py', PRIOR/'render_common.py')


def load(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def require(test, message):
    if not test:
        raise ValueError(message)


def dump(path, value):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write('\n')


def in_blender(phase, implementation, archive, work):
    import bpy
    import numpy as np
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(implementation / MODULE))
    from wind_mesh import SourceRays, current, live_mesh
    from wind_pull import PREVIEW_NAME, activate, revise

    # The recorded stock session put the mesh back into object mode after opening the file.
    obj = next(o for o in bpy.context.view_layer.objects if o.type == 'MESH' and len(o.data.vertices) == 28318)
    bpy.context.view_layer.objects.active = obj
    if obj.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    verified_obj, reason = live_mesh()
    require(verified_obj == obj and reason is None, 'native binding')
    packets = archive / WIRE
    source = current(obj)
    report = {'pid': os.getpid(), 'blender': bpy.app.version_string}

    def compare(mesh, packet):
        native = {'points': mesh.points, 'base': mesh.basis, 'native_triangles': mesh.faces,
                  'triangle_loops': mesh.loops, 'native_polygons': mesh.polygons,
                  'triangle_material_slots': mesh.materials, 'evaluated_corner_normals': mesh.corner_normals,
                  'matrix_world': mesh.matrix, 'authored_corner_normals': mesh.packed_corner_normals}
        with np.load(packets / packet / 'NATIVE_EVALUATED.npz', allow_pickle=False) as saved:
            require(set(saved.files) == set(native), 'native fields')
            for name, value in native.items():
                other = saved[name]
                require(value.dtype == other.dtype and value.shape == other.shape and value.tobytes() == other.tobytes(),
                        f'{phase}/{packet}/{name} differs from original')
        require(mesh.digest == load(packets / packet / 'NATIVE_OBSERVED.json')['evaluated_geometry_sha256'], 'mesh hash')
        return mesh.digest

    def bound_args(mesh, packet):
        args = load(packets / packet / 'COMMAND.json')['arguments']
        target = SourceRays(mesh).at(args['at']['view'], args['at']['pixel'])
        exemplar = load(packets / '004/NATIVE_OBSERVED.json')['actual_write']['source_witness']
        require(target['status'] == exemplar['status'] and target['visible_source'] == exemplar['visible_source'], 'ray binding')
        return dict(args, witness=target['witness'], live_version_sha256=mesh.version)

    if phase == 'reopen':
        report['reopened_exact'] = compare(source, '012')
        report['editable_strength'] = obj.data.shape_keys.key_blocks[PREVIEW_NAME].value
        require(report['editable_strength'] == 1, 'reopened editable strength')
    else:
        report['starting_geometry'] = compare(source, '008')
        require(obj.data.shape_keys is None, 'unexpected pre-existing shape keys')
        if phase == 'undo_then_redirect':
            first = activate(obj, source, bound_args(source, '004'))
            report['first_preview'] = compare(first, '004')
            undone = revise(obj, first, load(packets / '008/COMMAND.json')['arguments'])
            report['undone_geometry'] = compare(undone, '008')
            require(undone.version == source.version, 'undo changed source identity')
            args = bound_args(undone, '009')
            try:
                activate(obj, undone, args)
            except ValueError as exc:
                report['second_request_refusal'] = str(exc)
            require(report.get('second_request_refusal') == load(packets / '009/NATIVE_OBSERVED.json')['reason'], 'refusal mismatch')
            report['after_refusal'] = compare(current(obj), '008')
            report['retained_strength'] = obj.data.shape_keys.key_blocks[PREVIEW_NAME].value
            require(report['retained_strength'] == 0, 'old strength was not zero')
            report['old_direction_restored'] = compare(revise(obj, current(obj), {'action': 'restore'}), '004')
        elif phase == 'fresh_redirect':
            second = activate(obj, source, bound_args(source, '009'))
            report['second_direction'] = compare(second, '012')
            with np.load(packets / '004/NATIVE_EVALUATED.npz', allow_pickle=False) as saved:
                first_world = saved['points'] @ source.matrix[:3, :3].T + source.matrix[:3, 3]
            first_mm = (first_world - source.world) * bpy.context.scene.unit_settings.scale_length * 1000
            second_mm = (second.world - source.world) * bpy.context.scene.unit_settings.scale_length * 1000
            moved = np.any(first_mm != 0, axis=1)
            require(np.array_equal(moved, np.any(second_mm != 0, axis=1)), 'unexpected different support')
            report['same_moved_vertices'] = int(moved.sum())
            report['matching_source_triangle'] = load(packets / '012/NATIVE_OBSERVED.json')['actual_write']['source_witness']['visible_source']['source_triangle']
            report['max_movement_mm'] = [float(np.linalg.norm(d, axis=1).max()) for d in (first_mm, second_mm)]
            report['max_between_previews_mm'] = float(np.linalg.norm(first_mm - second_mm, axis=1).max())
            a, b = (np.array(load(packets / p / 'COMMAND.json')['arguments']['direction_world']) for p in ('004', '009'))
            report['requested_angle_deg'] = math.degrees(math.acos(float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))))
            bpy.ops.wm.save_as_mainfile(filepath=str(work / 'redirect.blend'), check_existing=False)
        else:
            raise ValueError(phase)
    dump(work / (phase + '.json'), report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, default=ARCHIVE)
    parser.add_argument('--implementation', type=Path, default=IMPLEMENTATION)
    parser.add_argument('--blender', type=Path)
    parser.add_argument('--output', type=Path, required=True, help='new JSON file')
    args = parser.parse_args()
    root, repo = args.archive.resolve(), args.implementation.resolve()
    if args.output.exists():
        raise FileExistsError(args.output)
    manifest = root / 'RAW_INVENTORY.json'
    require(sha(manifest) == INVENTORY_SHA, 'wrong 017 inventory')
    recorded = {e['relative']: e['sha256'] for e in load(manifest)['files']}
    source = SLOT / 'native/input.blend'
    launch = SLOT / 'native/SPAWN.json'
    files = [source, launch] + [WIRE / p / name for p in ('004', '008', '009', '012') for name in ('COMMAND.json', 'NATIVE_OBSERVED.json')]
    files += [WIRE / p / 'NATIVE_EVALUATED.npz' for p in ('004', '008', '012')]
    hashes = {p.as_posix(): sha(root / p) for p in files}
    require(all(recorded[p] == h for p, h in hashes.items()), 'archived input changed')
    binary = load(root / launch)['source_refs']['blender']
    blender = args.blender or Path(binary['path'])
    require(sha(blender) == binary['sha256'], 'Blender build mismatch')
    subprocess.run(['git', '-C', str(repo), 'diff', '--quiet', COMMIT, '--', *map(str, SOURCES)], check=True)
    result = {'implementation_commit': COMMIT, 'module_sha256': {p.as_posix():sha(repo / p) for p in SOURCES},
              'archive_manifest_sha256': INVENTORY_SHA, 'inputs': hashes, 'blender_sha256': binary['sha256'], 'stages': {}}
    with tempfile.TemporaryDirectory(prefix='m6-local-refine-') as tmp:
        work = Path(tmp)
        original = work / 'input.blend'
        shutil.copyfile(root / source, original)
        for phase in ('undo_then_redirect', 'fresh_redirect', 'reopen'):
            opened = work / 'redirect.blend' if phase == 'reopen' else original
            subprocess.run([str(blender), '--background', '--factory-startup', '--disable-autoexec', '--threads', '1',
                            str(opened), '--python-exit-code', '5', '--python', str(Path(__file__).resolve()),
                            '--', phase, str(repo), str(root), str(work)], check=True, timeout=90)
            result['stages'][phase] = load(work / (phase + '.json'))
        require(len({s['pid'] for s in result['stages'].values()}) == 3, 'process identities')
        require(sha(original) == hashes[source.as_posix()] == sha(root / source), 'source asset changed')
    result['temp_files_reclaimed'] = not work.exists()
    require(result['temp_files_reclaimed'], 'cleanup')
    dump(args.output, result)


if __name__ == '__main__':
    if '--' in sys.argv:
        phase, repo, archive, work = sys.argv[sys.argv.index('--')+1:]
        in_blender(phase, Path(repo), Path(archive), Path(work))
    else:
        main()
