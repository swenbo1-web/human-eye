"""Bind each first integrated call to the registered asset and rebuild its visible measurements."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_eye_cause_018_review"))
from geometry import ProjectedScene, connected_vertices

RT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SUMMARY-ORDER-020/runtime")
OLD = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019/runtime")


def read(path):
    return json.loads(path.read_bytes())


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def signed_samples(folder, facts):
    capture = read(folder / "NATIVE.json")
    sources = {}
    for a in capture["native_archives"]:
        with np.load(folder / a["file"], allow_pickle=False) as archive:
            data = {k: archive[k] for k in archive.files}
        scene, subject = ProjectedScene(data, capture["camera"]), a["subject_archive_index"]
        component = None
        anchor = capture["principal_anchor_check"]
        if anchor:
            _, owner, tri = scene.first(anchor["pixel"])
            assert owner == subject and tri == anchor[a["role"]]["source_triangle"]
            triangles = data[f"{owner:02d}_triangles"]
            component = connected_vertices(triangles, int(triangles[tri, 0]))
            assert len(component) == anchor["component_source_vertex_count"]
        sources[a["role"]] = scene, data, subject, component
    signs, at_zero, differences = Counter(), [], []
    unknown, checked, changed = Counter(), 0, 0
    for w in capture["native_witnesses"]:
        hits, visible = {}, {}
        for role, (scene, data, subject, component) in sources.items():
            depth, owner, tri = scene.first(w["pixel"])
            prefix = f"{owner:02d}_"
            vertices = data[prefix + "triangles"][tri]
            visible[role] = owner == subject and (component is None or int(vertices[0]) in component)
            if w["status"] == "paired_visible_main_surface":
                loops = data[prefix + "loops"][tri]
                reported = w[role]
                assert tri == reported["source_triangle"] and vertices.tolist() == reported["source_vertices"]
                assert loops.tolist() == reported["source_corner_loops"] and abs(depth-reported["depth_world"]) < 5e-7
                hits[role] = depth, loops, data[prefix + "authored"][loops]
        if not all(visible.values()):
            assert w["status"] == "unknown"
            unknown[w["reason"]] += 1
            continue
        assert w["status"] == "paired_visible_main_surface"
        same_native = np.array_equal(hits["current"][1], hits["reference"][1])
        assert same_native == w["same_native_triangle_corners"]
        if same_native:
            checked += 1
            different = not np.array_equal(hits["current"][2], hits["reference"][2])
            assert different == w["authored_corner_normal_values_differ"]
            changed += int(different)
        difference = (hits["current"][0] - hits["reference"][0]) * capture["world_unit_to_m"]
        native = w["current_minus_reference_view_depth_m"]
        assert abs(difference - native) < 5e-7
        sign = int(np.sign(difference))
        assert sign == int(np.sign(native))
        differences.append(difference)
        signs[sign] += 1
        if sign == 0:
            at_zero.append(w["pixel"])
    surface, normals = facts["surface"], facts["normals"]
    assert surface["paired_visible_main_surface_pixels"] == len(differences)
    assert surface["sampled_registered_pixels"] == len(differences) + sum(unknown.values())
    assert surface["unknown_counts_by_reason"] == dict(unknown)
    assert checked == normals["same_native_corner_authored_checks"]
    assert changed == normals["pixels_with_different_authored_corner_values"]
    middle = float(np.median(differences)) if differences else None
    bounds = [min(differences), max(differences)] if differences else None
    if differences:
        assert abs(middle-surface["median_current_minus_reference_view_depth_m"]) < 5e-7
        assert np.allclose(bounds, surface["min_max_current_minus_reference_view_depth_m"], rtol=0, atol=5e-7)
    else:
        assert surface["median_current_minus_reference_view_depth_m"] is None
    return {"paired":len(differences), "unknown":dict(unknown), "comparable_native_corners":checked,
            "authored_changes":changed, "recomputed_depth_median_m":middle, "recomputed_depth_min_max_m":bounds,
            "public_anchor_rebuilt":anchor is not None, "farther":signs[1], "same":signs[0], "nearer":signs[-1],
            "zero_pixels":at_zero}


def main():
    freeze = read(HERE / "FROZEN_PAIRS.json")
    old_plan = {row["id"]: row for row in read(OLD / "FORMAL_PLAN.json")["slots"]}
    current = {row["id"]: row for row in read(RT / "FORMAL_PLAN.json")["slots"]}
    output = {}
    for group in freeze["pairs"]:
        baseline = old_plan[group["old_control_slot_019"]]
        hist = OLD / "engineering_002" / baseline["id"] / "CLIENT_ACTION_01.json"
        body = json.loads(read(hist)["reply"]["content"][0]["text"])
        old_facts = {v["evidence"]: v["facts"] for v in body["sections"]}
        assert hashlib.sha256(compact(baseline["public"])).hexdigest() == group["registration_sha256"]
        for j, arm in enumerate(group["run_order"]):
            name = f"s{2*group['pair']-1+j:02d}"
            spec, slot = current[name], RT / "formal_001" / name
            assert (spec["arm"], spec["case"], spec["family"]) == (arm, group["case"], group["character"])
            pub = dict(spec["public"])
            for field, digest in (("current_blend", "current_sha256"), ("reference_blend", "reference_sha256")):
                src = pub[field]
                assert hashlib.sha256(Path(src["path"]).read_bytes()).hexdigest() == src["sha256"] == group[digest]
                pub[field] = {**src, "path": baseline["public"][field]["path"]}
            assert pub == baseline["public"]
            physical_input = read(slot / "RESULT.json")["owned_input"]
            assert hashlib.sha256(Path(physical_input["path"]).read_bytes()).hexdigest() == group["current_sha256"]
            calls = sorted((slot / "evidence").rglob("PUBLIC_RESULT.json"), key=lambda p: int(p.parent.name))
            first = next(p for p in calls if read(p)["status"] == "organized_observation")
            actual = {v["evidence"]: v["facts"] for v in read(first)["sections"]}
            assert old_facts == actual
            native_path = first.with_name("NATIVE.json")
            capture = read(native_path)
            assert capture["camera"] == pub["camera"]
            assert [w["pixel"] for w in capture["native_witnesses"]] == pub["pixels"]
            output[name] = {"pair": group["pair"], "case": spec["case"], "condition": group["condition_private"],
                            "family": group["character"], "arm": arm, "capture": native_path.relative_to(slot).as_posix(),
                            **signed_samples(native_path.parent, actual)}
    assert len(output) == 28 and (output["s27"]["farther"], output["s27"]["same"], output["s27"]["nearer"]) == (47, 2, 0)
    (HERE / "GEOMETRY.json").write_bytes((json.dumps(output, indent=2) + "\n").encode())
    print(len(output), output["s27"])


if __name__ == "__main__":
    main()
