"""Recompute the finite face proof from sealed A native endpoints, without Blender."""
from __future__ import annotations

import argparse
from fractions import Fraction
from hashlib import file_digest
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from human_eye_plugin import local_refine_contact as contact
from human_eye_plugin import local_refine_occlusion as occ


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OCCLUDED-FACE-040")
SUBJECT = ("object", "skin")
SCREEN = dict(origin=[0., 0., 1.], direction=[0., 0., -1.], reach=2.,
              tolerance=2e-6, metres=1., guard=lambda: None)


def _native(points, triangles):
    triangles = np.asarray(triangles, dtype=np.int32)
    loops = np.arange(triangles.size, dtype=np.int32).reshape(triangles.shape)
    return contact._geometry(np.asarray(points, dtype=np.float64), np.eye(4), triangles, loops,
                             np.arange(len(triangles), dtype=np.int32))


def sampled_cases():
    triangle = [(0, 0, 0), (2, 0, 0), (0, 2, 0)]
    tri = [[0, 1, 2]]
    inner = [(.25, .25), (.30, .25), (.25, .30)]
    def plate(z):
        return _native([(*xy, z) for xy in inner], tri)
    wall = _native([(.25, .25, .1), (.30, .25, .1), (.25, .25, -.1)], tri)
    target = _native(triangle, tri)
    seam = _native([*triangle, (2, 2, 0)], [*tri, [2, 1, 3]])
    fold = _native([*triangle, (.25, .25, .1), (.30, .25, .1), (.25, .30, .1)], [*tri, [3, 4, 5]])
    static = _native([*triangle, (4, 0, 0), (5, 0, 0), (4, 1, 0)], [*tri, [3, 4, 5]])
    stable_plate = _native([(4.2, .2, .1), (4.3, .2, .1), (4.2, .3, .1)], tri)
    non_overlap = _native([(1.7, 1.7, .1), (2.1, 1.7, .1), (1.7, 2.1, .1)], tri)
    edge_on = _native([(0, 0, 0), (0, 0, .1), (0, 1, 0)], tri)
    scenarios = [
        ("front_interior_one_affected_point", target, plate(.1), "occluded"),
        ("same_projection_behind", target, plate(-.1), "clear"),
        ("outside_registered_ray", target, plate(1.1), "clear"),
        ("independent_near_tie", target, plate(.5e-6), "unknown"),
        ("edge_on_competitor", target, wall, "unknown"),
        ("edge_on_subject", edge_on, None, "unknown"),
        ("overlapping_boxes_disjoint_polygons", target, non_overlap, "clear"),
        ("shared_oriented_edge", seam, None, "clear"),
        ("different_layer_same_mesh", fold, None, "occluded"),
        ("occludes_unmoved_locus_only", static, stable_plate, "clear"),
    ]
    outcomes = {}
    for label, surface, other, expected in scenarios:
        surfaces = {SUBJECT: surface}
        if other is not None:
            surfaces["object", "rival"] = other
        changed = np.arange(len(surface["points"])) == 0
        result = occ.check({"meshes": surfaces, "issues": []}, SUBJECT, changed, **SCREEN)
        if result["status"] != expected:
            raise ValueError(f"Wrong exact arithmetic control: {label}, {result}")
        outcomes[label] = result
    return outcomes


def receipt(path):
    with path.open("rb") as f:
        return {"path": str(path.resolve()), "sha256": file_digest(f, "sha256").hexdigest(),
                "bytes": path.stat().st_size}


def data(path):
    return json.loads(path.read_bytes())


def native(mesh, archived, prefix=""):
    return contact._geometry(mesh[prefix + "local"].astype(np.float64), mesh[prefix + "matrix"],
                             archived[prefix + "triangles"], archived[prefix + "triangle_loops"],
                             archived[prefix + "polygons"])


def material_motion(before, after, identity, triangle, weights, scale):
    a, b = (contact._World(scene).triangle(identity, triangle) for scene in (before, after))
    return [(sum((q[i] - p[i]) * weight for p, q, weight in zip(a, b, weights, strict=True))) * scale
            for i in range(3)]


def archive_case(leaf):
    config = data(leaf / "LIVE_PROFILE_039.json")["local_refine"]["registration"]
    source = ("object", config["object_name"])
    described = data(leaf / "cold_scene/NATIVE.json")
    ray = config["visibility_ray"]
    direction = np.array(ray["direction_world"], np.float64)
    direction /= np.linalg.norm(direction)
    arguments = dict(origin=ray["origin_world"], direction=direction, reach=ray["max_distance_world"],
                     tolerance=2e-6/config["units_m"], metres=config["units_m"], guard=lambda: None)
    files = [leaf/"NATIVE_FIXTURE_BASE.npz", leaf/"NATIVE_TRIAL.npz", leaf/"cold_scene/NATIVE.npz",
             leaf/"cold_scene/NATIVE.json", leaf/"LIVE_PROFILE_039.json"]
    with np.load(files[0], allow_pickle=False) as before, np.load(files[1], allow_pickle=False) as after, np.load(
            files[2], allow_pickle=False) as archived:
        if not (np.array_equal(before["triangles"], archived["triangles"]) and
                np.array_equal(after["triangles"], archived["triangles"]) and
                np.array_equal(after["local"], archived["local"])):
            raise ValueError("Saved Blender native arrays do not match the live A draft")
        # The only extra mesh in the frozen cases is the static panel, whose
        # actual pre- and post-trial world vectors were independently recorded.
        occluders = {}
        for prefix, row in described["occluder_arrays"].items():
            label = ("object", row["source"])
            if row["persistent_instance_id"]:
                raise ValueError("A fixture must not substitute a mesh instance")
            occluders[label] = native(archived, archived, prefix + "__")
        for label, surface in occluders.items():
            fixture = data(leaf/"FIRST_LAYER_BEFORE.json")
            after_fixture = data(leaf/"FIRST_LAYER_AFTER.json")
            if not (fixture["plate_name"] == after_fixture["plate_name"] == label[1] and
                    fixture["plate_world"] == after_fixture["plate_world"] and
                    np.array_equal(np.array(fixture["plate_world"]), surface["points"] @ surface["matrix"][:3,:3].T
                                   + surface["matrix"][:3,3])):
                raise ValueError("Live A foreground geometry does not match the reopened native surface")
        changed = np.any(before["local"] != after["local"], axis=1)
        scenes = [{source: native(endpoint, archived), **occluders} for endpoint in (before, after)]
        outcomes = {}
        for name, scene in zip(("before", "after"), scenes, strict=True):
            result = occ.check({"meshes":scene, "issues":[]}, source, changed, **arguments)
            for group, witness in result["confirmed_blockers"].items():
                ids = witness["target"]["triangle"], witness["blocker"]["triangle"]
                weights = list(map(Fraction, witness["target_barycentric_exact"]))
                mm = Fraction(config["units_m"]) * 1000
                motion = material_motion(*scenes, source, ids[0], weights, mm)
                witness["target_actual_same_material_movement_mm"] = [float(x) for x in motion]
                witness["target_material_slot"] = int(archived["material_slots"][ids[0]])
                if group == "same_object":
                    witness["blocker_material_slot"] = int(archived["material_slots"][ids[1]])
                witness["native_source"] = [str(x) for x in source]
            outcomes[name] = result
    return {"files": [receipt(x) for x in files], "direction": direction.tolist(),
            "origin": ray["origin_world"], "reach_world": ray["max_distance_world"], "native_result": outcomes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    checked = {}
    began = perf_counter_ns()
    for generation in ("baseline_front_001", "baseline_controls_001"):
        for leaf in sorted((ROOT / "engineering" / generation).iterdir()):
            if (leaf/"cold_scene/NATIVE.npz").is_file():
                checked[leaf.name] = archive_case(leaf)
    value = {"scope": "read-only exact proof replay on actual A native Blender arrays",
             "synthetic": sampled_cases(), "actual_a": checked, "replay_wall_ns": perf_counter_ns()-began}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open("x",encoding="utf8",newline="\n") as stream:
        json.dump(value,stream,indent=2,ensure_ascii=False,allow_nan=False)
        stream.write("\n")
    print(json.dumps({case:[(s,r["status"],r["work"]["occluded_faces"],r["work"]["unknown_faces"])
                           for s,r in row["native_result"].items()] for case,row in checked.items()}))


if __name__=="__main__":
    main()
