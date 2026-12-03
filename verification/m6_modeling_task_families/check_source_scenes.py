"""Read the football project's two Blender files and the archived bilateral section."""

from collections import Counter
import hashlib
import json
from pathlib import Path

import bpy
import numpy as np


HERE = Path(__file__).resolve().parent
FPS = Path("D:/Projects/fps/SourceArt/Animations/OrdinaryJump/Candidates")
GRID = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/registration/PATCH_GRID.npz")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_mesh(obj):
    mesh = obj.data
    coords = np.empty((len(mesh.vertices), 3), dtype=np.float32)
    mesh.vertices.foreach_get("co", coords.ravel())
    faces = [tuple(face.vertices) for face in mesh.polygons]
    edges = Counter(tuple(sorted((a, b))) for face in faces for a, b in zip(face, face[1:] + face[:1]))
    group_names = [g.name for g in obj.vertex_groups]
    weights = [sorted((group_names[g.group], g.weight) for g in v.groups if g.weight != 0) for v in mesh.vertices]
    return coords, faces, edges, weights


def compare_meshes(before, after):
    coords0, faces0, edges0, weights0 = before
    coords1, faces1, edges1, weights1 = after
    n = len(coords0)
    assert len(coords1) >= n and len(faces1) >= len(faces0)
    open0 = {e for e, count in edges0.items() if count == 1}
    open1 = {e for e, count in edges1.items() if count == 1}
    _, ids = np.unique(np.vstack([coords0, coords1]), axis=0, return_inverse=True)
    def by_position(edges, index):
        counts = Counter()
        for (a, b), count in edges.items():
            if index[a] != index[b]:
                counts[tuple(sorted((index[a], index[b])))] += count
        return counts
    pos0, pos1 = by_position(edges0, ids[:n]), by_position(edges1, ids[n:])
    return {
        "vertices_before_after": [n, len(coords1)],
        "polygons_before_after": [len(faces0), len(faces1)],
        "added_triangles": sum(len(face) == 3 for face in faces1[len(faces0):]),
        "original_polygon_corner_order_changes": sum(a != b for a, b in zip(faces0, faces1)),
        "original_vertices_moved_in_rest_mesh": int(np.any(coords0 != coords1[:n], axis=1).sum()),
        "original_vertices_with_different_positive_weights_by_name": sum(a != b for a, b in zip(weights0, weights1)),
        "original_boundary_edges_now_two_sided": sum(edges1[edge] == 2 for edge in open0),
        "original_boundary_edges_still_open": len(open0 & open1),
        "new_boundary_edges": len(open1 - open0),
        "original_boundary_edges_now_two_sided_by_exact_rest_position": sum(
            n0 == 1 and pos1[e] == 2 for e, n0 in pos0.items()),
    }


def original_eye():
    with np.load(GRID) as grid:
        x, y = grid["offset_temple_mm"], grid["offset_up_mm"]
        line = int(np.flatnonzero(y == 0)[0])
        sections = {}
        for width in (3.5, 7.0):
            indexes = [int(np.flatnonzero(x == offset)[0]) for offset in (-width / 2, 0, width / 2)]
            values = {}
            for side in ("target", "reference"):
                left, center, right = grid["base_" + side][line, indexes]
                values[side] = float(center - (left + right) / 2)
            values["target_minus_reference_mm"] = values["target"] - values["reference"]
            sections[str(width)] = values
        return {"source_sha256": sha(GRID), "center_sag_mm_positive_deeper": sections}


def main():
    manifest = json.loads((FPS / "KneeRepair-v8/manifest.json").read_text("utf-8-sig"))
    paths = [Path(manifest["source_blend"]), Path(manifest["blend_file"])]
    fingerprints = [manifest["source_sha256"], manifest["blend_sha256"]]
    meshes = []
    for path, expected in zip(paths, fingerprints, strict=True):
        assert sha(path) == expected
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
        meshes.append({name: read_mesh(bpy.data.objects["SKM_" + name + ".001"]) for name in ("Richie", "Finch")})
    results = {name: compare_meshes(meshes[0][name], meshes[1][name]) for name in meshes[0]}
    assert list(map(sha, paths)) == fingerprints
    output = {
        "versions": dict(zip(map(str, paths), fingerprints, strict=True)),
        "blender_version": bpy.app.version_string,
        "original_football_project_files": results,
        "original_eye": original_eye(),
        "scope": "Read-only source comparison. The football edits belong to the football project. Appearance, active-pose quality and the M6 plugin were not tested by this comparison.",
    }
    (HERE / "SOURCE_CHECK.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
