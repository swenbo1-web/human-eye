"""Independent scoring export. Never import this module from the candidate or its host."""

from collections import defaultdict
from hashlib import file_digest
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
import numpy as np


def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def geometry(obj):
    mesh = obj.data
    native = np.empty((len(mesh.vertices), 3), dtype=np.float32)
    mesh.vertices.foreach_get("co", native.ravel())
    mesh.calc_loop_triangles()
    triangles = np.empty((len(mesh.loop_triangles), 3), dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", triangles.ravel())
    triangle_to_poly = np.empty(len(triangles), dtype=np.int32)
    mesh.loop_triangles.foreach_get("polygon_index", triangle_to_poly)
    weights = [tuple(sorted((obj.vertex_groups[g.group].name, g.weight) for g in vertex.groups if g.weight > 0))
               for vertex in mesh.vertices]
    world = np.asarray(obj.matrix_world, dtype=np.float64)
    return {"points": native, "triangles": triangles, "triangle_to_poly": triangle_to_poly, "weights": weights,
            "faces": [tuple(poly.vertices) for poly in mesh.polygons], "matrix": world,
            "units": bpy.context.scene.unit_settings.scale_length}


def geometric_boundary(points, triangles):
    _, ids = np.unique(points, axis=0, return_inverse=True)
    groups = defaultdict(list)
    for face, triangle in enumerate(ids[triangles]):
        for a, b in zip(triangle, np.roll(triangle, -1), strict=True):
            if a != b:
                groups[tuple(sorted((int(a), int(b))))].append(face)
    return groups


def sock_truth(a, b):
    # Each source vertex keeps its numeric identity. The welded comparison is
    # only an independent measure of which previously single-covered edges closed.
    n, m = len(a["points"]), len(a["triangles"])
    if (not np.array_equal(a["points"], b["points"][:n]) or a["faces"] != b["faces"][:len(a["faces"])]
            or not np.array_equal(a["triangles"], b["triangles"][:m]) or a["weights"] != b["weights"][:n]):
        raise ValueError("v8 Richie native original identity mismatch")
    count0 = geometric_boundary(b["points"], b["triangles"][:m])
    count1 = geometric_boundary(b["points"], b["triangles"])
    closed = [edge for edge, owners in count0.items() if len(owners) == 1 and len(count1[edge]) == 2]
    witnesses = sorted({count0[edge][0] for edge in closed})
    if len(closed) != 44:
        raise ValueError("Independently frozen v8 closure denominator changed")
    return {"v8_added_triangles": len(b["triangles"]) - m, "old_geometric_edges_closed": len(closed),
            "incident_native_v7_triangles": witnesses, "distinct_incident_v7_triangles": len(witnesses)}


def fold_truth(a, b):
    if a["faces"] != b["faces"] or len(a["weights"]) != len(b["weights"]):
        raise ValueError("v8 Finch native identity mismatch")
    shape = np.flatnonzero(np.any(a["points"] != b["points"], axis=1))
    skin = np.array([i for i, (x, y) in enumerate(zip(a["weights"], b["weights"], strict=True)) if x != y])
    if (len(shape), len(skin)) != (5, 1030):
        raise ValueError("Independently frozen v8 weight/shape denominator changed")
    world = (a["points"] @ a["matrix"][:3, :3].T + a["matrix"][:3, 3]) * a["units"]
    return {"v8_weight_rows_changed": skin.tolist(), "v8_original_rest_rows_changed": shape.tolist(),
            "v7_rest_bounds_for_weight_rows_m": [world[skin].min(axis=0).tolist(), world[skin].max(axis=0).tolist()]}


def main(output):
    start = perf_counter_ns()
    folder = Path("D:/Projects/fps/SourceArt/Animations/OrdinaryJump/Candidates/KneeRepair-v8")
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8-sig"))
    sources = [(Path(manifest["source_blend"]), manifest["source_sha256"]),
               (Path(manifest["blend_file"]), manifest["blend_sha256"])]
    captures = []
    for scene, expected in sources:
        if sha(scene) != expected:
            raise ValueError("Original football bytes no longer match")
        bpy.ops.wm.open_mainfile(filepath=str(scene), load_ui=False, use_scripts=False)
        captures.append([geometry(bpy.data.objects[key]) for key in ("SKM_Richie.001", "SKM_Finch.001")])
    if not all(sha(scene) == expected for scene, expected in sources):
        raise ValueError("Original football input changed")
    result = {"status": "private_scoring_only", "originals": [{"path": str(p), "sha256": h} for p, h in sources],
              "sock": sock_truth(captures[0][0], captures[1][0]),
              "fold": fold_truth(captures[0][1], captures[1][1]), "wall_ns": perf_counter_ns() - start}
    with output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--") + 1]))
