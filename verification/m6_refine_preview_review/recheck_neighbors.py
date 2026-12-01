"""Inspect the actual shading neighbourhood of the two archived 017 Fengchi previews."""
import argparse
from pathlib import Path

import numpy as np

from replay import ARCHIVE, INVENTORY_SHA, WIRE, dump, load, require, sha


def read_packet(path):
    with np.load(path, allow_pickle=False) as contents:
        return {key: contents[key] for key in contents.files}


def same_array(a, b):
    return a.dtype == b.dtype and a.shape == b.shape and a.tobytes() == b.tobytes()


def inspect(before, after, corner_vertices):
    fixed_fields = set(before) - {'points', 'evaluated_corner_normals'}
    require(set(before) == set(after), 'packet fields changed')
    require(all(same_array(before[k], after[k]) for k in fixed_fields), 'topology, transform or authored data changed')
    moved = np.any(before['points'] != after['points'], axis=1)
    faces = before['native_triangles']
    incident = np.any(moved[faces], axis=1)
    touching_vertices = np.unique(faces[incident])

    original, current = (p['evaluated_corner_normals'].astype(np.float64) for p in (before, after))
    for normals in (original, current):
        require(np.isfinite(normals).all() and np.all(np.linalg.norm(normals, axis=1) > 0), 'invalid corner normal')
    angles = np.degrees(np.arctan2(np.linalg.norm(np.cross(original, current), axis=1),
                                   np.einsum('ij,ij->i', original, current)))
    changed = np.any(original != current, axis=1)
    stationary = changed & ~moved[corner_vertices]
    beyond = stationary & ~np.isin(corner_vertices, touching_vertices)

    return {
        'moved_vertices': int(moved.sum()),
        'triangles_touching_moved_vertices': int(incident.sum()),
        'stationary_vertices_on_those_triangles': int(np.count_nonzero(~moved[touching_vertices])),
        'changed_evaluated_corner_normals': int(changed.sum()),
        'stationary_vertices_with_changed_corner_normals': int(np.unique(corner_vertices[stationary]).size),
        'max_normal_angle_on_stationary_vertices_deg': float(angles[stationary].max(initial=0)),
        'stationary_vertices_over_0_1_deg_descriptive_only': int(np.unique(corner_vertices[stationary & (angles > .1)]).size),
        'changed_normal_vertices_beyond_incident_triangles': int(np.unique(corner_vertices[beyond]).size),
        'max_normal_angle_beyond_incident_triangles_deg': float(angles[beyond].max(initial=0)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, default=ARCHIVE)
    parser.add_argument('--output', type=Path, required=True, help='new JSON file')
    args = parser.parse_args()
    manifest = args.archive / 'RAW_INVENTORY.json'
    require(sha(manifest) == INVENTORY_SHA, '017 inventory changed')
    expected = {f['relative']: f['sha256'] for f in load(manifest)['files']}
    packets, hashes = {}, {}
    for slot in ('003', '004', '008', '011', '012'):
        relative = (WIRE / slot / 'NATIVE_EVALUATED.npz').as_posix()
        path = args.archive / relative
        hashes[relative] = sha(path)
        require(hashes[relative] == expected[relative], '017 packet changed')
        packets[slot] = read_packet(path)
    before = packets['003']
    for slot in ('008', '011'):
        restored = packets[slot]
        require(set(before) == set(restored) and all(same_array(before[k], restored[k]) for k in before),
                f'start, undo and reopened input differ at {slot}')
    loops, faces = before['triangle_loops'], before['native_triangles']
    corner_vertices = np.full(len(before['evaluated_corner_normals']), -1, dtype=np.int32)
    require(loops.min() >= 0 and loops.max() < len(corner_vertices), 'invalid loop index')
    require(faces.min() >= 0 and faces.max() < len(before['points']), 'invalid vertex index')
    corner_vertices[loops.ravel()] = faces.ravel()
    require(np.all(corner_vertices >= 0) and np.array_equal(corner_vertices[loops], faces), 'ambiguous corner binding')
    dump(args.output, {
        'archive_manifest_sha256': INVENTORY_SHA,
        'input_sha256': hashes,
        'baseline_identical_arrays_003_008_011': sorted(before),
        'normal_space': 'evaluated mesh local coordinates; both previews retain the original world transform',
        'assessment_scope': 'numerical shading-direction differences; anatomical membership, visible harm and contact not scored',
        'geometry': {'vertices': len(before['points']), 'triangles': len(faces), 'corners': len(corner_vertices)},
        'original_normal_direction_preview_004': inspect(before, packets['004'], corner_vertices),
        'alternative_direction_preview_012': inspect(before, packets['012'], corner_vertices),
    })


if __name__ == '__main__':
    main()
