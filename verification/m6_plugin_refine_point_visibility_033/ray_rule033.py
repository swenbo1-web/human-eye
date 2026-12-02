"""Run 033's exact-ray core on analytic cases and archived native subject arrays."""

import argparse
import ast
from fractions import Fraction
from hashlib import sha256
import importlib
import json
from math import inf, nextafter
from pathlib import Path
import sys
from time import perf_counter_ns
from types import ModuleType, SimpleNamespace

import numpy as np


def pin(path):
    return {"path": str(path), "sha256": sha256(path.read_bytes()).hexdigest()}


def load_rule(root):
    package = ModuleType("_033_product")
    package.__path__ = [str(root / "human_eye_plugin")]
    sys.modules[package.__name__] = package
    contact = importlib.import_module(package.__name__ + ".local_refine_contact")
    source = root / "human_eye_plugin" / "local_refine_native.py"
    module = ast.parse(source.read_text(encoding="utf8"))
    selected = [node for node in module.body
                if getattr(node, "name", "") in {"closed_ray_triangle", "TransitionPointVisibility"}]
    tree = ast.Module(selected, type_ignores=[])
    # The isolated rule uses the production exact math, native coordinate
    # archive conversion and broad phase. bpy isn't needed for this replay.
    namespace = {"np": np, "contact": contact, "Fraction": Fraction, "inf": inf,
                 "nextafter": nextafter, "perf_counter_ns": perf_counter_ns,
                 "guard_deadline": lambda spec: None, "POSITION_TOLERANCE_M": 2e-6,
                 "unit": lambda vector: np.asarray(vector) / np.linalg.norm(vector)}
    exec(compile(tree, str(source), "exec"), namespace)
    return namespace["TransitionPointVisibility"], contact, pin(source)


def surface(contact, points, faces):
    triangles = np.asarray(faces, dtype=np.int32)
    loops = np.arange(triangles.size, dtype=np.int32).reshape(triangles.shape)
    return contact._geometry(np.asarray(points, dtype=np.float64), np.eye(4), triangles, loops,
                             np.arange(len(triangles), dtype=np.int32))


def endpoint(rule, registration, meshes):
    obj = registration["object_name"]
    mesh = meshes[("object", obj)]
    live = SimpleNamespace(points=mesh["points"], matrix=mesh["matrix"], faces=mesh["triangles"],
                           loops=mesh["loops"], polygons=mesh["polygons"])
    return rule({"registration": registration}, {"metres": registration["units_m"]},
                SimpleNamespace(name_full=obj), live, {"meshes": meshes})


def synthetic(rule, contact, *, accept_unfixed_fan=False):
    vertices = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]]
    triangles = [[0, 1, 2], [0, 2, 3]]

    def case(blocker=None, half_width=.01, depth=.02, same_object=False,
             barycentric=(.4, .3, .3), direction=(0, 0, -1)):
        points, faces = vertices, triangles
        meshes = {}
        if blocker:
            x, y = blocker
            a, b, c, d = x - half_width, x + half_width, y - half_width, y + half_width
            cover = [[a, c, depth], [b, c, depth], [b, d, depth], [a, d, depth]]
            if same_object:
                points = vertices + cover
                faces = triangles + [[4, 5, 6], [4, 6, 7]]
            else:
                meshes[("object", "occluder")] = surface(contact, cover, triangles)
        meshes[("object", "skin")] = surface(contact, points, faces)
        proof = {"object_name": "skin", "units_m": 1.,
                 "visibility_ray": {"direction_world": direction, "max_distance_world": 2.},
                 "source_triangle": 0, "source_polygon": 0, "source_vertices": [0, 1, 2],
                 "source_corner_loops": [0, 1, 2], "barycentric": list(barycentric),
                 "view_direction_outward": [0, 0, 1]}
        return endpoint(rule, proof, meshes)

    open_case = case()
    assert open_case.points([0, 1, 2, 3])[0].all() and open_case.center()["source_triangle"] == 0
    exact = case(blocker=(0., 0.))
    target = exact.points([0])[1][0]
    assert target["foremost"]["object"] == ("object", "occluder") and exact.center()["reason"] == "visible_exact_native_position"
    neighbor = case(blocker=(.04, .02), half_width=.005).points([0])[1][0]
    assert neighbor["reason"] == "visible_exact_native_position"
    equal = case(blocker=(0., 0.), depth=0.).points([0])[1][0]
    assert equal["reason"] == "foremost_native_depth_ambiguous" and equal["competing"]["signed_depth_from_target_mm"] == 0
    adjacent_depth = case(blocker=(0., 0.), depth=1e-6).points([0])[1][0]
    assert adjacent_depth["reason"] == "foremost_native_depth_ambiguous"
    unrelated = case(blocker=(0., 0.), same_object=True).points([0])[1][0]
    assert unrelated["reason"] == "foreground_native_surface"
    assert unrelated["foremost"]["object"] == ("object", "skin") and 0 not in unrelated["foremost"]["vertices"]
    center = case(blocker=(.6, .3)).center()
    assert center["reason"] == "foreground_native_surface"
    edge = case(barycentric=(.5, 0, .5)).center()
    vertex = case(barycentric=(1., 0., 0.)).center()
    assert edge["reason"] == vertex["reason"] == "visible_exact_native_position"
    assert edge["foremost_native_faces"] == vertex["foremost_native_faces"] == [0, 1]
    tilted = case(direction=(.173, -.2, -1.))
    assert tilted.points([0, 1, 2, 3])[0].all()

    proof = {"object_name": "skin", "units_m": 1.,
             "visibility_ray": {"direction_world": [0, 0, -1], "max_distance_world": 2.},
             "source_triangle": 0, "source_polygon": 0, "source_vertices": [0, 1, 2],
             "source_corner_loops": [0, 1, 2], "barycentric": [.4, .3, .3],
             "view_direction_outward": [0, 0, 1]}
    cases = {
        "duplicate_radial_face": (vertices, triangles + [[0, 1, 2]], "ambiguous_duplicate_vertex_face"),
        "nonmanifold_radial_edge": (vertices + [[-1, 1, 0]], triangles + [[0, 2, 4]],
                                    "ambiguous_nonmanifold_vertex_edge"),
    }
    fans = {}
    for name, (verts, faces, expected) in cases.items():
        suspect = endpoint(rule, proof, {("object", "skin"): surface(contact, verts, faces)})
        actual = suspect.points([0])[1][0]
        passed = actual["reason"] == expected
        fans[name] = {"expected": expected, "observed": actual, "pass": passed}
        if not accept_unfixed_fan:
            assert passed, (name, actual)

    return {"open": open_case.work(), "exact_front": target, "neighbor_only": neighbor, "exact_depth_tie": equal,
            "within_depth_tolerance": adjacent_depth, "same_object_front": unrelated, "center_front": center,
            "shared_edge": edge, "shared_vertex": vertex, "non_axis_aligned_direction": tilted.work(),
            "wrong_layer_structural_controls": fans}


def archived(runs, rule, contact):
    source = runs / "M6-PLUGIN-REFINE-CENTER-TRANSITION-032" / "intake"
    output = {}
    for case in ("face", "richie"):
        item = json.loads((source / (case + ".json")).read_bytes())
        condition = json.loads(Path(item["source"]["path"]).read_bytes())
        registration_file = Path(condition["registration"]["path"])
        registration = json.loads(registration_file.read_bytes())
        arrays = Path(item["medium_native"]["arrays"]["path"])
        assert pin(arrays)["sha256"] == item["medium_native"]["arrays"]["sha256"]
        with np.load(arrays, allow_pickle=False) as raw:
            old_points = raw["local"]
            mesh = contact._geometry(old_points.astype(np.float64), raw["matrix"],
                                     raw["triangles"], raw["loops"], raw["polygons"])
        permission = item["center_permission"]
        ids = sorted(set(permission["vertices"]) | set(permission["inspection_vertices"]))
        started = perf_counter_ns()
        observed = endpoint(rule, registration, {("object", registration["object_name"]): mesh})
        center = observed.center()
        known, _ = observed.points(ids)
        total = perf_counter_ns() - started
        trial_arrays = source.parent / "scoring" / (case + "_candidate_native") / "NATIVE.npz"
        with np.load(trial_arrays, allow_pickle=False) as trial:
            changed = np.flatnonzero(np.any(old_points.view(np.uint32) != trial["local"].view(np.uint32), axis=1))
            final = contact._geometry(trial["local"].astype(np.float64), trial["matrix"],
                                     trial["triangles"], trial["loops"], trial["polygons"])
        after = endpoint(rule, registration, {("object", registration["object_name"]): final})
        after_center = after.center()
        actual, _ = after.points(changed)
        output[case] = {"native_medium": pin(arrays), "registration": pin(registration_file),
                        "visible_vertices": int(known.sum()), "vertex_denominator": len(ids),
                        "center": center["reason"], "standalone_elapsed_ns": total, **observed.work(),
                        "native_previous_trial": {"arrays": pin(trial_arrays), "actual_changed_count": len(changed),
                                                  "changed_with_exact_witness": int(actual.sum()),
                                                  "center": after_center["reason"], "work": after.work()}}
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", default=Path(__file__).resolve().parents[2], type=Path)
    parser.add_argument("--runs", default=Path("D:/HumanEye/runs"), type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--observe-unfixed-fan", action="store_true")
    args = parser.parse_args()
    rule, contact, product = load_rule(args.workspace)
    data = {"scope": "No Blender or host calls. Synthetic foremost-layer fixtures and exact archived subject only.",
            "product_native_source": product,
            "synthetic": synthetic(rule, contact, accept_unfixed_fan=args.observe_unfixed_fan),
            "medium_subject_only": archived(args.runs, rule, contact)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
