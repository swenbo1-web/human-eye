"""Reference endpoint measurements for the archived Fengchi strokes, prior to 021 acceptance."""
import argparse
import importlib.util
from pathlib import Path
import subprocess

from replay import ARCHIVE, COMMIT, IMPLEMENTATION, INVENTORY_SHA, WIRE, dump, load, require, sha


def load_quality(repo):
    paths = ['verification/m6_refine_001/quality.py', 'verification/m6_coupled_probe_001/evaluate.py',
             'human_eye_plugin/surface_geometry.py']
    subprocess.run(['git', '-C', str(repo), 'diff', '--quiet', COMMIT, '--', *paths], check=True)
    spec = importlib.util.spec_from_file_location('archived_quality', repo / paths[0])
    quality = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(quality)
    return quality, {path: sha(repo / path) for path in paths}


def compare(quality, original, candidate):
    np = quality.np
    faces, polygons = original['native_triangles'], original['native_polygons']
    for key in ('native_triangles', 'native_polygons', 'triangle_loops', 'matrix_world'):
        require(np.array_equal(original[key], candidate[key]), f'source changed: {key}')
    matrix = original['matrix_world']
    before, after = (state['points'] @ matrix[:3, :3].T + matrix[:3, 3] for state in (original, candidate))
    moved = np.flatnonzero(np.any(before != after, axis=1))
    active = np.flatnonzero(np.isin(faces, moved).any(axis=1))
    proof = quality.self_intersection_delta(before, after, faces, faces, moved, polygons, polygons)
    report = {key: proof.get(key) for key in ('status', 'reason', 'triangle_key_sets_match', 'new_pairs',
              'changed_relations', 'no_new_extra_pairs', 'original_extra_pair_count', 'after_extra_pair_count')}
    for stage in ('before', 'after'):
        scan = proof.get(stage)
        report[stage] = None if scan is None else {key: scan[key] for key in (
            'scan_complete', 'candidate_complete', 'pair_domain', 'aabb_pruned', 'exact_tests',
            'legal_simplex_pairs', 'unaccounted_domain_pairs', 'degenerate_candidate_pairs')}

    coupled = quality.coupled
    ids = np.unique(faces[active])
    factor = coupled.common_factor(before[ids].tolist(), after[ids].tolist())
    frames = [{int(i): coupled.integer_point(state[i], factor) for i in ids} for state in (before, after)]
    old_degenerate, new_degenerate, reversed_faces = [], [], []
    for row in active:
        first, last = (coupled.surface.normal(tuple(vertices[int(i)] for i in faces[row])) for vertices in frames)
        if not any(first):
            old_degenerate.append(int(row))
        elif not any(last):
            new_degenerate.append(int(row))
        elif sum(a*b for a, b in zip(first, last)) <= 0:
            reversed_faces.append(int(row))
    report.update(moved_vertices=len(moved), affected_triangles=len(active), old_degenerate_affected=old_degenerate,
                  new_degenerate_affected=new_degenerate, face_normal_dot_nonpositive=reversed_faces)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, default=ARCHIVE)
    parser.add_argument('--implementation', type=Path, default=IMPLEMENTATION)
    parser.add_argument('--output', type=Path, required=True, help='new JSON file')
    args = parser.parse_args()
    manifest = args.archive / 'RAW_INVENTORY.json'
    require(sha(manifest) == INVENTORY_SHA, '017 inventory mismatch')
    expected = {f['relative']: f['sha256'] for f in load(manifest)['files']}
    quality, sources = load_quality(args.implementation)
    packets, hashes = {}, {}
    for slot in ('003', '004', '012'):
        key = (WIRE / slot / 'NATIVE_EVALUATED.npz').as_posix()
        path = args.archive / key
        hashes[key] = sha(path)
        require(expected[key] == hashes[key], '017 geometry mismatch')
        with quality.np.load(path, allow_pickle=False) as packet:
            packets[slot] = {k: packet[k] for k in ('points', 'matrix_world', 'native_triangles', 'native_polygons', 'triangle_loops')}
    dump(args.output, {'research_source_commit': COMMIT, 'source_sha256': sources, 'inputs_sha256': hashes,
         'scope': '017 saved evaluation arrays for the one character mesh, at the two endpoints; '
                  'does not validate 021, other objects, the motion path or artistic preference',
         'previews': {slot: compare(quality, packets['003'], packets[slot]) for slot in ('004', '012')}})


if __name__ == '__main__':
    main()
