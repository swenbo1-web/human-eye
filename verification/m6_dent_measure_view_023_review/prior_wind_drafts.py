"""Determine which archived artist-preference comparisons have a source correspondence."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def read(file):
    return json.loads(file.read_bytes().decode("utf-8-sig"))


def check_pin(pin):
    data = Path(pin["path"]).read_bytes()
    assert len(data) == pin["bytes"] and hashlib.sha256(data).hexdigest() == pin["sha256"]


def evaluated_world(local, matrix):
    return local.astype(np.float64) @ matrix[:3, :3].T + matrix[:3, 3]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    r1 = args.runs / "M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1/fixture"
    current = r1 / "independent_visual_002"
    reg = read(r1 / "REGISTRATION.json")
    with np.load(current / "before/NATIVE.npz", allow_pickle=False) as array:
        surfaces = {k: array[k] for k in ("source_ids", "triangles", "loop_vertex_indices", "poly_offsets", "edges")}
    with np.load(current / "before/EVALUATED.npz", allow_pickle=False) as array:
        matrix = array["matrix_world"]
        before = evaluated_world(array["points"], matrix)
        assert np.array_equal(surfaces["triangles"], array["native_triangles"])
    with np.load(current / "subtle/EVALUATED.npz", allow_pickle=False) as array:
        assert np.array_equal(matrix, array["matrix_world"])
        selected = evaluated_world(array["points"], matrix)
    hard = np.zeros(len(before), dtype=bool)
    for region in reg["hard_regions"].values():
        hard[region] = True
    allowed = np.zeros_like(hard)
    allowed[reg["transition_vertices"]] = True
    allowed &= ~hard
    anchor = reg["source_vertices"]
    weights = np.asarray(reg["barycentric"])
    outward = np.asarray(reg["view_direction_outward"])
    assert np.linalg.norm(weights @ before[anchor] - reg["point_world"]) < 2e-6
    archive = {
        "016_user_chose_2": "M6-PLUGIN-FENGCHI-NATIVE-REFINE-016-R1/presentation_002/private/public_file_reopens/2",
        "017_user_saw_slight_improvement": "M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017/wind/presentation_private/blind_001/anonymous_open/1",
    }
    rows = {}
    for name, folder in archive.items():
        source = read(args.runs / folder / "RECEIPT.json")
        check_pin(source["input"])
        evaluated = source["saved_deformation"]["evaluated"]
        check_pin(evaluated["native"])
        assert evaluated["available_in_current_scene_frame"] == reg["frame"][0] == 0
        with np.load(evaluated["native"]["path"], allow_pickle=False) as array:
            assert np.array_equal(matrix, array["matrix_world"])
            for key in ("source_ids", "loop_vertex_indices", "poly_offsets", "edges"):
                assert np.array_equal(surfaces[key], array[key]), key
            triangles = array["triangles"]
            assert triangles[reg["source_triangle"]].tolist() == anchor
            winding_changes = (triangles != surfaces["triangles"]).any(axis=1)
            other = evaluated_world(array["vertices_local"], matrix)
        delta = other - before
        mm = 1000 * np.linalg.norm(delta, axis=1)
        rows[name] = dict(
            file_sha256=source["input"]["sha256"], native_world_points=len(before),
            shared_frame=reg["frame"][0], shared_mesh_edges_and_ordered_polygon_corners=True,
            different_triangulated_rows=int(winding_changes.sum()),
            different_triangulated_rows_touching_writable=int((winding_changes & allowed[surfaces["triangles"]].any(axis=1)).sum()),
            marked_row_identical=reg["source_triangle"],
            cross_file_points_different_over_0_001_mm=int((mm > 0.001).sum()),
            cross_file_writable_different_over_0_001_mm=int(((mm > 0.001) & allowed).sum()),
            cross_file_protected_different_over_0_001_mm=int(((mm > 0.001) & hard).sum()),
            anchor_outward_from_021_before_mm=float(weights @ delta[anchor] @ outward * 1000),
            anchor_outward_from_021_selected_mm=float(weights @ (other-selected)[anchor] @ outward * 1000),
        )
    result = dict(scope="Differences between archived drafts, not necessarily changes made by the older brush. Artist preference is not healthy shape or requested target depth.", drafts=rows)
    text = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_bytes(text.encode("utf8"))
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
