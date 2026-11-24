"""Independent 037 native custody, exact array and fixed-transition audit."""
from fractions import Fraction as Q
import importlib.util
import json
import math
from pathlib import Path
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("_037_binding_oracle", HERE / "oracle.py")
oracle = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = oracle
spec.loader.exec_module(oracle)
NATIVE = oracle.OUT.parent / "native"


def same(a, b):
    return oracle.canonical(a) == oracle.canonical(b)


def stable_scene(doc):
    return {"scene": doc["scene"], "objects": [
        {k: v for k, v in obj.items() if k != "instance_id"} for obj in doc["objects"]]}


def bind_reader(folder):
    receipt_path = folder / "LAUNCH_RECEIPT.json"
    receipt = oracle.read(receipt_path)
    assert receipt["status"] == "pass" and receipt["exit_code"] == 0 and receipt["input_file_unchanged"]
    assert receipt["npz_exact_JSON_native_rows"]
    worker_ref = receipt["outputs"]["worker"]
    worker = oracle.read(oracle.checked(worker_ref))
    assert worker["status"] == "pass" and worker["pid"] == receipt["pid"]
    assert worker["fresh_process_direct_open"] and worker["input_file_unchanged"]
    original_model = oracle.checked(worker["input"])
    snapshot_path = oracle.checked(receipt["outputs"]["snapshot"])
    assert oracle.artifact(snapshot_path) == worker["snapshot"]
    snapshot = oracle.read(snapshot_path)
    assert snapshot["source"]["pid"] == worker["pid"]
    assert snapshot["source"]["asset_sha256"] == worker["input"]["sha256"]
    assert snapshot["source"]["blend"] == worker["input"]
    assert (snapshot["source"]["frame"], snapshot["source"]["subframe"], snapshot["source"]["scale_length"]) == (1, 0., 1.)
    npz_path = oracle.checked(receipt["outputs"]["npz"])
    assert oracle.artifact(npz_path) == worker["npz"]
    expected = {}
    object_manifest = []
    for index, obj in enumerate(snapshot["objects"]):
        prefix = f"o{index:04d}"
        object_manifest.append({"prefix": prefix, "name": obj["name"], "object_id": obj["object_id"]})
        expected[prefix+"_matrix_world_f64"] = np.asarray(obj["matrix_world"], dtype="<f8")
        for kind in ("native", "evaluated"):
            mesh = obj[kind]
            assert mesh["source_vertex_ids"] == list(range(len(mesh["vertices"])))
            assert mesh["source_triangle_ids"] == list(range(len(mesh["triangles"])))
            for key in ("vertices", "vertices_world_m"):
                expected[prefix+"_"+kind+"_"+key+"_f64"] = np.asarray(mesh[key], dtype="<f8")
            for key in ("triangles", "triangle_polygons", "source_vertex_ids", "source_triangle_ids",
                        "polygon_loop_start", "polygon_loop_total", "loop_vertex_indices", "edges"):
                expected[prefix+"_"+kind+"_"+key+"_i64"] = np.asarray(mesh[key], dtype="<i8")
    expected["object_manifest_json_utf8"] = np.frombuffer(json.dumps(object_manifest, separators=(",", ":")).encode(), dtype=np.uint8)
    with np.load(npz_path, allow_pickle=False) as arrays:
        assert set(arrays.files) == set(expected) == set(worker["npz_keys"])
        for key, desired in expected.items():
            actual = arrays[key]
            assert actual.dtype == desired.dtype and actual.shape == desired.shape and actual.tobytes() == desired.tobytes(), key
    fresh = receipt.get("fresh_reopen")
    if fresh is not None:
        assert fresh["independent_process"] and fresh["exact_full_native_scene_match"]
        assert fresh["reader_PID"] == worker["pid"] and fresh["reader_PID"] != fresh["writer_PID"]
        writer = oracle.read(oracle.checked(fresh["writer_receipt"]))
        assert writer["status"] == "pass" and writer["pid"] == fresh["writer_PID"]
        assert writer["output_blend"] == worker["input"]
        written = oracle.read(oracle.checked(writer["snapshot"]))
        assert same(stable_scene(written), stable_scene(snapshot)), "independently_reopened_full_scene_rows"
    return {"status": "pass", "receipt": oracle.artifact(receipt_path), "snapshot": oracle.artifact(snapshot_path),
        "actual_model": oracle.artifact(original_model), "npz": oracle.artifact(npz_path),
        "npz_arrays_exact_bytes_rechecked": len(expected), "objects": len(snapshot["objects"]),
        "fresh_different_PID": fresh is not None, "PID": worker["pid"],
        "native_order_not_deduplicated_or_sorted": True}, snapshot


def transition(before, after, changed_names, delta=None):
    assert [o["name"] for o in before["objects"]] == [o["name"] for o in after["objects"]]
    old = {o["name"]: o for o in before["objects"]}
    changed = []
    for obj in after["objects"]:
        name = obj["name"]
        prior = old[name]
        assert same({k: v for k, v in obj.items() if k not in ("matrix_world", "native_matrix_world", "instance_id", "native", "evaluated")},
                    {k: v for k, v in prior.items() if k not in ("matrix_world", "native_matrix_world", "instance_id", "native", "evaluated")})
        for kind in ("native", "evaluated"):
            assert same({k: v for k, v in obj[kind].items() if k != "vertices_world_m"},
                        {k: v for k, v in prior[kind].items() if k != "vertices_world_m"}), "intrinsic_native_geometry_unchanged"
        if not same({k: obj[k] for k in ("matrix_world", "native_matrix_world", "native", "evaluated")},
                    {k: prior[k] for k in ("matrix_world", "native_matrix_world", "native", "evaluated")}):
            changed.append(name)
        if name not in changed_names:
            assert same({k: obj[k] for k in ("matrix_world", "native_matrix_world", "native", "evaluated")},
                        {k: prior[k] for k in ("matrix_world", "native_matrix_world", "native", "evaluated")})
        elif delta is not None:
            for key in ("matrix_world", "native_matrix_world"):
                for r in range(4):
                    for c in range(4):
                        assert Q(obj[key][r][c])-Q(prior[key][r][c]) == (delta if (r, c) == (2, 3) else 0)
    assert set(changed) == set(changed_names)
    def without_changed_pose(scene):
        return {**scene, "objects": [{k: v for k, v in o.items() if not (o["name"] in changed_names and k == "matrix_world")}
                                     for o in scene["objects"]]}
    assert same(without_changed_pose(before["scene"]), without_changed_pose(after["scene"])), "other_scene_settings_unchanged"
    return {"status": "pass", "changed_names": changed, "unchanged_meshes": len(old)-len(changed),
            "world_Z_delta_exact": None if delta is None else str(delta),
            "intrinsic_vertices_edges_polygons_loops_triangles_source_rows": "exact_all_unchanged",
            "nonmesh_scene_objects_and_settings_unchanged": True}


def run():
    start, cpu = time.perf_counter(), time.process_time()
    snapshots, bindings = {}, {}
    folders = {"assembly_cold": NATIVE/"assembly/rotated/fresh_read", "assembly_edit": NATIVE/"assembly/edited/fresh_read",
               "d48_cold": NATIVE/"D48/base", "d48_edit": NATIVE/"D48/edited/fresh_read"}
    for name, folder in folders.items():
        bindings[name], snapshots[name] = bind_reader(folder)
    original = oracle.read(NATIVE/"assembly/rotated/BEFORE.json")
    writer = oracle.read(NATIVE/"assembly/rotated/WORKER_RECEIPT.json")
    job = oracle.read(oracle.checked(writer["job"]))
    assert writer["input"]["sha256"] == "7f6452d1d706a9f2db31126eb3aa7d08622e37a28abb9610992006bad5f5ad66"
    assert job["action"] == "rotate" and job["degrees"] == 30 and job["names"] == ["Obj_014", "Obj_003"]
    rotation = writer["operation"]["rotation_matrix"]
    expected_identity = [[1., 0., 0., 0.], [0., 1., 0., 0.], [0., 0., 1., 0.], [0., 0., 0., 1.]]
    for name in job["names"]:
        before = next(o for o in original["objects"] if o["name"] == name)
        after = next(o for o in snapshots["assembly_cold"]["objects"] if o["name"] == name)
        assert same(before["matrix_world"], expected_identity)
        assert same(after["matrix_world"], rotation)
    assert abs(math.degrees(math.atan2(rotation[1][0], rotation[0][0]))-30.) < 1e-5
    rotation_check = transition(original, snapshots["assembly_cold"], job["names"])
    rotation_check.update(rotation_matrix=rotation, requested_degrees=30,
                          observed_binary32_matrix_angle_degrees=math.degrees(math.atan2(rotation[1][0], rotation[0][0])),
                          original_asset=writer["input"], expected_native_float_matrix=True)
    edit_assembly = transition(snapshots["assembly_cold"], snapshots["assembly_edit"], ["Obj_014"], Q(1, 4096))
    selection = oracle.read(NATIVE/"D48_EDIT_SELECTION.json")
    assert selection["status"] == "pass" and selection["before_any_037_write"]
    assert len(selection["all_candidates"]) == 47
    top_count = max(row["narrow_phase_pairs"] for row in selection["all_candidates"])
    top_names = sorted(row["name"] for row in selection["all_candidates"] if row["narrow_phase_pairs"] == top_count)
    assert selection["selected"]["name"] == top_names[0] == "Near_038" and top_count == 702
    for ref in selection["source_refs"].values():
        oracle.checked(ref)
    edit_d48 = transition(snapshots["d48_cold"], snapshots["d48_edit"], [top_names[0]], Q(1, 1024))
    edit_d48.update(selection=oracle.artifact(NATIVE/"D48_EDIT_SELECTION.json"), selected_max_narrow_count=top_count,
                    tied_max_names=top_names)
    return oracle.save(oracle.OUT/"NATIVE_BINDING.json", {"schema": "m6-037-independent-native-binding-v1", "status": "pass",
        "source": oracle.artifact(__file__), "bindings": bindings, "rotation": rotation_check,
        "assembly_edit": edit_assembly, "D48_edit": edit_d48,
        "wall_s": time.perf_counter()-start, "CPU_s": time.process_time()-cpu,
        "Blender_launches": 0, "candidate_imports": 0, "array_reordering": 0})


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False))
