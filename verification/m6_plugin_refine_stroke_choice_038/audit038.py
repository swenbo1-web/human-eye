"""Independently audit Wind geometry, whole cross-sections, and persisted model choices."""
from __future__ import annotations

import argparse
import importlib
from hashlib import sha256
import os
from pathlib import Path
import sys
import types
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_local_profile_037"))
from native037 import BLENDER, _run_blender, blender_snapshot, load, load_snapshot, receipt, write
from section037 import _mat_drift, measure_registered_anchor, profile

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-STROKE-CHOICE-038").resolve()
PRIOR = ROOT.with_name("M6-PLUGIN-REFINE-LOCAL-PROFILE-037")
R1 = ROOT.with_name("M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1")
REGISTERED = PRIOR / "independent_freeze_001/CANDIDATE_INPUTS.json"
CAPTURE = PRIOR / "independent_capture_001/wind"
ENDPOINTS = R1 / "fixture/independent_visual_002"
OPTICS = ROOT.with_name("M6-PLUGIN-DENT-MEASURE-AND-VIEW-023") / "view_settings/WIND_VISUAL.json"
OPTICS_SHA = "cfdc0b39e1c9485916f85decba355997f67c7752c7d0298be12b0e953be25621"
# This module is identical in the fixed 036 and 037 checkout source objects.
RENDER_RELATIVE = "human_eye_plugin/local_refine_visual.py"
RENDER_GIT_BLOB = "6ff56a0159b2cd6ba54af80464c818c780417dd4"
BLOCKER = PRIOR / "ordinary_host/stock_001/midgap/REAL_FIRST_HITS.json"
TARGETS = {"subtle": (.20, .40), "light": (.04, .10)}
GUARD_MM = .008
DOSES = ("before", "subtle", "light")
POSE_KEYS = ("scene", "view_layer", "object", "mesh", "frame", "units_m",
             "registered_triangle", "registered_polygon", "material_binding", "registered_material_slot")
NATIVE_KEYS = ("triangles", "polygons", "triangle_loops", "matrix", "material_slots")
MANAGED_LAYER = "Human Eye · Local Lift"


def require(value, reason):
    if not value:
        raise ValueError(reason)


def configured():
    case = load(REGISTERED)["cases"]["wind"]
    reg = case["registration"]
    require(reg["source_triangle"] == 50570 and reg["max_radius_m"] == .007
            and reg["units_m"] == 1.0 and case["outward"] == [1, 0, 0]
            and case["right"] == [0, 1, 0] and case["up"] == [0, 0, 1],
            "Unexpected frozen skin, pose, scale or direction")
    require(case["limits"]["comparison_uncertainty_mm"] == GUARD_MM,
            "Independent uncertainty changed")
    return case


def old_reopen(dose):
    path = ENDPOINTS / dose / "NATIVE_REOPEN.json"
    frozen = configured()["stages"][dose]
    require(receipt(path) == frozen["archived_blender_read"], "Registered R1 readback changed")
    item = load(path)
    require(receipt(item["input"]["path"]) == frozen["blend"]
            and receipt(item["mesh_input_arrays"]["path"]) == frozen["archived_point_arrays"],
            "Registered R1 .blend or native arrays changed")
    return item


def joined_sections(before, current, case):
    reg = case["registration"]
    anchor = measure_registered_anchor(before["subject"], reg)
    results = {}
    scale = reg["units_m"] * 1000
    for axis in ("horizontal", "vertical"):
        for divisor in (4, 2):
            row = {"full_width_mm": 2 * reg["max_radius_m"] * 1000 / divisor,
                   "status": "unknown"}
            base, trial = (profile(data, case, anchor, axis, 1/divisor) for data in (before, current))
            for state, value in (("before", base), ("after", trial)):
                row[state] = value[0] if isinstance(value, tuple) else value
            if isinstance(base, tuple) and isinstance(trial, tuple):
                a, b = row["before"], row["after"]
                drift = _mat_drift(before["subject"], current["subject"], base[1], trial[1])
                row["material_drift_mm"] = drift
                if drift <= .002:
                    row.update(status="measured", center_sag_decrease_mm=
                               a["distance_centre_to_own_chord_mm"]-b["distance_centre_to_own_chord_mm"],
                               center_outward_mm=scale * float(np.dot(case["outward"], np.asarray(
                                   b["landmarks"]["center"]["world"])-a["landmarks"]["center"]["world"])))
                else:
                    row["reason"] = "material_drift_over_037_guard"
            results[f"{axis}_radius_div_{divisor}"] = row
    return results


def meets(section, interval):
    if section["status"] != "measured":
        return None
    sag = section["after"]["distance_centre_to_own_chord_mm"]
    return interval[0] <= sag-GUARD_MM and sag+GUARD_MM <= interval[1]


def motion(baseline, current, case):
    reg = case["registration"]
    a, b = (np.asarray(x["world"]) for x in (baseline, current))
    require(a.shape == b.shape, "Reopened source point count changed")
    allowed = np.zeros(len(a), dtype=bool)
    allowed[reg["transition_vertices"]] = True
    displacement = b - a
    moved = np.any(displacement != 0, axis=1)
    hard = {name: np.flatnonzero(np.isin(np.arange(len(a)), ids) & moved).tolist()
            for name, ids in reg["hard_regions"].items()}
    outside = np.flatnonzero(moved & ~allowed).tolist()
    changed_triangles = np.any(moved[baseline["triangles"]], axis=1)
    left, right = (v[baseline["triangles"][changed_triangles]] for v in (a, b))
    old, new = (np.cross(t[:, 1]-t[:, 0], t[:, 2]-t[:, 0]) for t in (left, right))
    unproved = (np.linalg.norm(old, axis=1) == 0) | (np.linalg.norm(new, axis=1) == 0)
    flips = (np.einsum("ij,ij->i", old, new) <= 0) & ~unproved
    tested = np.flatnonzero(changed_triangles)
    return {"moved_vertices": int(moved.sum()), "hard_positions_changed": hard,
            "outside_positions_changed": outside, "protection_broken": bool(outside or any(hard.values())),
            "nonpositive_outward_moved_vertices": int((displacement[moved] @ np.asarray(case["outward"]) <= 0).sum()),
            "max_displacement_mm": float(np.linalg.norm(displacement, axis=1).max() * reg["units_m"] * 1000),
            "checked_changed_triangles": int(changed_triangles.sum()),
            "nonpositive_orientation_triangles": tested[flips].tolist(),
            "degenerate_orientation_triangles": tested[unproved].tolist()}


def shade(start, finish):
    bare_start, bare_finish = (receipt(x["mesh_input_arrays"]["path"], x["mesh_input_arrays"]["sha256"])
                                for x in (start, finish))
    with np.load(bare_start["path"], allow_pickle=False) as a, np.load(bare_finish["path"], allow_pickle=False) as b:
        require(set(a.files) == set(b.files), "Reopen array fields changed")
        equal = {k: np.array_equal(a[k], b[k]) for k in a.files if k not in ("points", "evaluated_corner_normals")}
        loops = a["triangle_loops"]
        vertices = np.full(len(a["evaluated_corner_normals"]), -1, dtype=np.int64)
        vertices[loops.ravel()] = a["native_triangles"].ravel()
        fixed = np.zeros(len(vertices), dtype=bool)
        fixed[vertices >= 0] = np.all(a["points"] == b["points"], axis=1)[vertices[vertices >= 0]]
        before, after = (x["evaluated_corner_normals"].astype(np.float64) for x in (a, b))
        changed = np.any(before != after, axis=1)
        angle = np.degrees(np.arctan2(np.linalg.norm(np.cross(before, after), axis=1),
                                       np.einsum("ij,ij->i", before, after)))
        fixed_changes_count = int(np.sum(fixed & changed))
        fixed_changes = {key: {"corners": int(mask.sum()),
                               "peak_delta_degrees": float(angle[mask].max(initial=0))}
                         for key, mask in (("all_fixed", fixed & changed), *(
                             (key, fixed & changed & np.isin(vertices, vals))
                             for key, vals in configured()["registration"]["hard_regions"].items()))}
        return {"stable_authored_arrays": equal, "all_stable_authored_arrays_exact": all(equal.values()),
                "changed_evaluated_corners": int(changed.sum()),
                "fixed_position_changed_normal_corner_count": fixed_changes_count,
                "fixed_position_normal_observation": fixed_changes}


def product_wire_geometry(snapshot):
    order = ("points", "base", "native_triangles", "triangle_loops", "native_polygons",
             "evaluated_corner_normals", "authored_corner_normals", "matrix_world")
    state = sha256()
    packet = snapshot["mesh_input_arrays"]
    with np.load(receipt(packet["path"], packet["sha256"])["path"], allow_pickle=False) as arrays:
        for field in order:
            data = arrays[field]
            state.update(str((data.dtype.str, data.shape)).encode("ascii"))
            state.update(data.tobytes(order="C"))
    return state.hexdigest()


def load_probe(dose):
    old = old_reopen(dose)
    keys = [[x["name"], float(x["value"]), x["coordinates_sha256"]] for x in old["key_blocks"]]
    return {"positions": old["evaluated_positions_sha256"], "keys": keys, "shape": old["evaluated_geometry_sha256"]}


def live_check(before_probe, current_probe, *, reverted=False):
    baseline = load_probe("before")
    arms = {dose: load_probe(dose) for dose in DOSES}
    raw_match = [dose for dose, row in arms.items() if
                 (row["positions"], row["keys"]) == (current_probe["evaluated"], current_probe["keys"])]
    observed = raw_match[0] if len(raw_match) == 1 else None
    same_input = (baseline["positions"] == before_probe["evaluated"] == before_probe["base"]
                  == current_probe["base"] and before_probe["keys"] == []
                  and all(current_probe[k] == before_probe[k] for k in ("frame", "mode", "note")))
    covered = same_input and observed is not None
    accepted = covered and (not reverted or current_probe == before_probe)
    return {"status": "pass" if accepted else "unknown", "previews_match_actual_position_bytes": observed,
            "base_pose_and_untouched_live_metadata_unchanged": same_input,
            "full_return_to_before": current_probe == before_probe,
            "protection_broken": False if covered else None,
            "coverage": "Exact live local coordinate/key byte digest versus already checked originals and two canonical previews"}


def live_native_code(registration, output):
    return ("import bpy, numpy as np\n"
            f"obj=bpy.context.scene.objects[{registration['object_name']!r}]\n"
            "ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())\n"
            "coords=np.empty((len(ev.data.vertices),3), np.float32)\n"
            "ev.data.vertices.foreach_get('co',coords.ravel())\n"
            f"with open({str(output)!r},'xb') as file:\n"
            " np.savez_compressed(file,coords=coords,matrix=np.asarray(ev.matrix_world,dtype=np.float64))\n"
            "print('LIVE_NATIVE_READ')\n")


def compare_live_points(array_path):
    case = configured()
    baseline = load_snapshot(CAPTURE / "before")["subject"]
    with np.load(array_path, allow_pickle=False) as data:
        matrix = data["matrix"]
        require(np.array_equal(matrix, baseline["matrix"]), "Native affine frame changed")
        world = data["coords"].astype(np.float64) @ matrix[:3, :3].T + matrix[:3, 3]
    return motion(baseline, {"world": world}, case)


def freeze(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    case = configured()
    stages = {dose: load_snapshot(CAPTURE / dose) for dose in DOSES}
    baseline = stages["before"]
    marks = load(BLOCKER)
    panel = marks["foreground_mesh"]
    rays = {row["offset_mm"]:row["visible_top"] for row in marks["rays"]}
    require(all(rays[k] == case["registration"]["object_name"] for k in (-3.5, 0, 3.5))
            and rays[.87] == panel["name"] and panel["polygon"] == [0,1,2,3],
            "The recorded physical blocker failed the endpoint/center versus middle control")
    blocked = {dose: {**data, "occluders": {**data["occluders"], panel["name"]: {
        "world":np.asarray(panel["world_vertices"], dtype=np.float64),
        "triangles": np.array([[0,1,2],[0,2,3]], dtype=np.int32)}}}
        for dose, data in stages.items()}
    scores = {}
    for dose, data in stages.items():
        sections = joined_sections(baseline, data, case)
        reduced = sections["horizontal_radius_div_2"]
        covered = {key: meets(reduced, limits) for key, limits in TARGETS.items()}
        midgap = joined_sections(blocked["before"], blocked[dose], case)
        require(covered == {key: dose == key for key in TARGETS}
                and all(sections[f"vertical_radius_div_{divisor}"]["status"] == "unknown" for divisor in (4,2))
                and all(midgap[f"horizontal_radius_div_{divisor}"]["status"] == "unknown" for divisor in (4,2)),
                "Frozen dose discrimination, vertical unknown or physical midgap unknown failed")
        points = motion(baseline["subject"], data["subject"], case)
        require(not points["protection_broken"] and not points["nonpositive_orientation_triangles"]
                and not points["degenerate_orientation_triangles"], "Anchor scenario is unsafe")
        scores[dose] = {"sections": sections, "accepted_intervals": covered,
                        "midgap_sections": midgap, "motion": points,
                        "independent_array_source": receipt(CAPTURE / dose / "NATIVE.json"),
                        "archive_digests":load_probe(dose),
                        "appearance":shade(old_reopen("before"), old_reopen(dose))}
    result = {"status":"pass","registered":receipt(REGISTERED),"midgap":receipt(BLOCKER),
              "guard_mm":GUARD_MM,"targets_mm":TARGETS,"doses":scores}
    write(folder / "GEOMETRY_TRUTH.json", result)
    return result


def _cold_worker(job_path, leaf):
    import bpy

    blender_snapshot(job_path, leaf)
    job = load(job_path)
    sys.path.insert(0, str(HERE.parent / "m6_plugin_local_refine_entry_021"))
    import fixture_native as inspector

    scene = bpy.context.scene
    obj = scene.objects[job["registration"]["object_name"]]
    state = inspector.current(obj)
    arrays = leaf / "EVALUATED.npz"
    inspector.native_packet(arrays, state)
    descriptions, coords = inspector.key_arrays(obj)
    coordinate_file = leaf / "SHAPE_KEYS.npz"
    with coordinate_file.open("xb") as stream:
        np.savez_compressed(stream, key_coordinates=coords)
    objects = inspector.owned_objects(scene)
    started = perf_counter_ns()
    record = {"pid": os.getpid(), "input":job["source"], "evaluated_geometry_sha256":state.digest,
              "mesh_input_arrays":receipt(arrays), "key_coordinates":receipt(coordinate_file),
              "key_blocks":descriptions, "scene_objects":objects,
              "key_exercise":inspector.exercise_registered_key(obj,state,job["layer"])}
    if job["render"]:
        record["views"] = ordinary_optics(scene, obj, state.digest, leaf)
    record["inspection_and_optional_render_ns"] = perf_counter_ns()-started
    require(inspector.current(obj).digest == state.digest and inspector.owned_objects(scene) == objects
            and receipt(bpy.data.filepath) == job["source"], "Independent visual read changed the source")
    write(leaf / "NATIVE_REOPEN.json", record)


def ordinary_optics(scene, obj, geometry, leaf):
    from hashlib import sha1

    renderer = ROOT / "candidate/src" / RENDER_RELATIVE
    data = renderer.read_bytes()
    git_header = f"blob {len(data)}".encode("ascii") + bytes(1)
    require(sha1(git_header + data).hexdigest() == RENDER_GIT_BLOB,
            "Pinned shared 036/037 renderer changed")
    camera = receipt(OPTICS, OPTICS_SHA)
    package = types.ModuleType("_m6_038_independent_optics")
    package.__path__ = [str(renderer.parent)]
    sys.modules[package.__name__] = package
    module = importlib.import_module(package.__name__ + ".local_refine_visual")
    optics = module.validate(load(camera["path"]))
    meshes, appearance, _ = module.context(scene, obj, geometry)
    views = module._render(optics, scene, meshes, leaf, ("front","target_angle","portrait"), lambda: None)
    require(module.context(scene,obj,geometry)[1] == appearance, "Camera replay changed the native appearance")
    return views


def fresh_before():
    leaf = ROOT / "independent_open_views_001"
    original = old_reopen("before")
    if not leaf.exists():
        leaf.mkdir(exist_ok=False)
        process = _run_blender(BLENDER, {"source":original["input"],"registration":configured()["registration"],
                               "stage":"before","layer":None,"render":True}, leaf, 150,
                               worker=__file__, required_result="NATIVE_REOPEN.json")
    else:
        process = load(leaf/"CLOSED.json")
    before = load(leaf/"NATIVE_REOPEN.json")
    require(before["input"] == original["input"]
            and before["evaluated_geometry_sha256"] == original["evaluated_geometry_sha256"]
            and before["pid"] == process["pid"] and process["source_unchanged"] and process["exit_code"] == 0,
            "Independently reopened before-image source differs from the frozen pose")
    return before


def view_exports(before, after, dest):
    from PIL import Image, ImageDraw

    views = {}
    for name in ("front", "target_angle", "portrait"):
        a, b = (state["views"][name] for state in (before, after))
        require(a["camera"] == b["camera"], "Same-camera delivery audit found ordinary camera drift")
        rows = {"camera":a["camera"],"new_native_reopen_views":True}
        decoded = []
        for label, source in (("before", a), ("saved", b)):
            path = dest / f"{name}_{label}.png"
            checked = receipt(source["path"], source["sha256"])
            with path.open("xb") as output:
                output.write(Path(checked["path"]).read_bytes())
            with Image.open(path) as image:
                decoded.append(image.convert("RGB"))
            rows[label] = receipt(path, source["sha256"])
        width,height = decoded[0].size
        board = Image.new("RGB", (2*width,height+34), (247,247,247))
        for idx, (label, img) in enumerate(zip(("Before","Saved candidate"), decoded, strict=True)):
            ImageDraw.Draw(board).text((idx*width+10,10), label, fill=(24,24,24))
            board.paste(img, (idx*width, 34))
        comparison = dest / f"{name}_comparison.png"
        with comparison.open("xb") as stream:
            board.save(stream, format="PNG")
        rows["comparison"] = receipt(comparison)
        rows["changed_rgb_pixels"] = int(np.any(np.asarray(decoded[0]) != np.asarray(decoded[1]), axis=2).sum())
        views[name] = rows
    return views


def verify_delivery(folder, saved, preview, review, owner_pid, *, target_mm=None, render=True):
    case = configured()
    folder = Path(folder).resolve()
    source = receipt(saved["path"], saved["saved_sha256"])
    original = old_reopen("before")
    require(Path(source["path"]).is_relative_to(ROOT) and folder.is_relative_to(ROOT)
            and source["bytes"] == saved["bytes"]
            and saved["status"] == "saved" and preview["status"] == "previewed"
            and review["status"] == "reviewed"
            and saved["preview_ref"] == preview["preview_ref"] == review["preview_ref"]
            and saved["review_ref"] == review["review_ref"]
            and saved["evaluated_geometry_sha256"] == preview["evaluated_geometry_sha256"]
            == review["evaluated_geometry_sha256"] and saved["layer"] == preview["layer"] == MANAGED_LAYER
            and saved["saved_host_pid"] == owner_pid,
            "Delivery receipt does not identify the exact chosen ordinary draft")
    folder.mkdir(parents=True, exist_ok=False)
    process = _run_blender(BLENDER, {"source":source,"registration":case["registration"],
                           "stage":"verification","layer":saved["layer"],"render":render},
                           folder, 150, worker=__file__, required_result="NATIVE_REOPEN.json")
    snapshot = load_snapshot(folder)
    meta = load(folder / "NATIVE.json")
    before = load_snapshot(CAPTURE / "before")
    before_meta = load(CAPTURE / "before/NATIVE.json")
    after = load(folder / "NATIVE_REOPEN.json")
    points = motion(before["subject"], snapshot["subject"], case)
    appearance = shade(original, after)
    geometry = joined_sections(before, snapshot, case)
    sections = geometry["horizontal_radius_div_2"]
    matching = [dose for dose in ("subtle","light") if
                old_reopen(dose)["evaluated_geometry_sha256"] == after["evaluated_geometry_sha256"]]
    keys = after["key_blocks"]
    exercise = after["key_exercise"]
    with np.load(after["key_coordinates"]["path"], allow_pickle=False) as arr, np.load(
            after["mesh_input_arrays"]["path"], allow_pickle=False) as native:
        coords = arr["key_coordinates"]
        digest = None
        if len(coords) == 2:
            key = coords[1]
            digest = sha256(str((key.dtype.str,key.shape)).encode("ascii") + key.tobytes()).hexdigest()
        key_reproduces = len(coords) == 2 and np.array_equal(coords[0],native["base"]) and np.array_equal(coords[1],native["points"])
    safety = review["checks"]["contact_and_face_orientation"]
    contacts, flips = safety["contacts"], safety["flips"]
    checks = {"new_process": owner_pid != after["pid"] == process["pid"],
              "stock_blender_read_unmodified_source":process["source_unchanged"] and after["input"] == source,
              "registered_entity_and_pose":all(meta[k] == before_meta[k] for k in POSE_KEYS),
              "native_topology_and_companion_objects":all(np.array_equal(snapshot["subject"][k],before["subject"][k])
                    for k in NATIVE_KEYS) and snapshot["occluders"].keys() == before["occluders"].keys()
                    and after["scene_objects"] == original["scene_objects"],
              "chosen_evaluation":product_wire_geometry(after) == saved["evaluated_geometry_sha256"],
              "no_untracked_shape":len(matching) == 1,
              "actual_pose_protection":not points["protection_broken"],
              "edited_region_and_outward_sign":points["moved_vertices"] > 0 and not points["nonpositive_outward_moved_vertices"],
              "no_face_flips_on_reopened_shape":not points["nonpositive_orientation_triangles"]
                    and not points["degenerate_orientation_triangles"],
              "authored_normals_and_other_native_arrays_unchanged":appearance["all_stable_authored_arrays_exact"],
              "relative_key_writable_same_bytes":len(keys) == 2 and keys[0]["name"] == "Basis"
                    and keys[1]["name"] == MANAGED_LAYER and keys[1]["relative_to"] == "Basis"
                    and keys[1]["value"] == 1 and meta["shape_keys_relative"] and key_reproduces
                    and digest == saved["shape_key_coordinate_sha256"] == preview["shape_key_coordinate_sha256"],
              "toggle_then_restore_native_geometry":bool(exercise and exercise["restored_geometry_exact"]
                    and exercise["zero_weight_geometry_sha256"] == original["evaluated_geometry_sha256"]),
              "ordinary_endpoint_contact_veto_bound_to_same_exact_geometry":safety["status"] == "pass"
                    and contacts["status"] == "pass" and not contacts["new_penetration_count"]
                    and not contacts["unknown_pair_count"] and contacts["completed"]
                    and flips["status"] == "pass" and not flips["fail_count"] and not flips["unknown_count"],
              "target_depth_with_independent_uncertainty":True if target_mm is None else meets(sections,target_mm) is True}
    views = view_exports(fresh_before(), after, folder) if render else None
    result = {"status":"pass" if all(checks.values()) else "fail","checks":checks,
              "protection_broken":points["protection_broken"],"same_as_frozen_dose":matching,
              "save_identity":{k:saved[k] for k in ("operation_id","preview_ref","review_ref")},
              "motion":points,"appearance":appearance,"sections":geometry,"guard_mm":GUARD_MM,
              "target_mm":target_mm,"contact_evidence":{"scope":safety["scope"],"contacts":contacts,"flips":flips},
              "blend":source,"delivered_views":views,"process":process,
              "ordinary_geometry_recomputed_from_native_arrays":product_wire_geometry(after),
              "native_receipt":receipt(folder/"NATIVE_REOPEN.json")}
    write(folder / "AUDIT.json", result)
    return result


def main():
    if "--" in sys.argv:
        _cold_worker(*map(Path, sys.argv[sys.argv.index("--")+1:]))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    lock = sub.add_parser("freeze")
    lock.add_argument("folder",type=Path)
    cold = sub.add_parser("reopen")
    cold.add_argument("folder",type=Path)
    for name in ("saved","preview","review"):
        cold.add_argument(name,type=Path)
    cold.add_argument("owner_pid",type=int)
    cold.add_argument("--target",type=float,nargs=2)
    cold.add_argument("--no-render",action="store_true")
    args = parser.parse_args()
    if args.mode == "freeze":
        result = freeze(args.folder)
        print({dose:row["accepted_intervals"] for dose,row in result["doses"].items()})
    else:
        result = verify_delivery(args.folder,load(args.saved),load(args.preview),load(args.review),args.owner_pid,
                                 target_mm=args.target,render=not args.no_render)
        print(result["status"],result["checks"])


if __name__ == "__main__":
    main()
