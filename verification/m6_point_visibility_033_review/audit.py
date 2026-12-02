"""Recompute 033 from the archived ordinary calls, not the experiment score table."""
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import sys
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_refine_keep_center_030_review"))
from check import blob_id, checked, git, hash_file, jsonl, read, trees

RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-POINT-VISIBILITY-033")
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
PUBLIC = "verification/m6_plugin_refine_point_visibility_033"
DELIVERY = "ab1beadb462d5ace61578fd507cadc889f397bff"
PIN = "0476034bcda6b6e05714890a25d28a1307dc631497abf0302a061dc923b83bb2"


def inventory():
    evidence = read(REPO / PUBLIC / "EVIDENCE.json")
    assert git(REPO, "rev-parse", DELIVERY + "~3").decode().strip() == evidence["parent"]
    index = checked(evidence["inventory"])
    assert index == RAW / "RAW_INVENTORY.json" and hash_file(index) == PIN
    raw = read(index)
    files = {e["relative"]: checked(e) for e in raw["files"]}
    assert len(files) == len(raw["files"]) == raw["entries"]
    assert all(v == (RAW / k).resolve() and v.is_relative_to(RAW) for k, v in files.items())
    assert sum(v.stat().st_size for v in files.values()) == raw["file_bytes"]
    assert all(checked(v) == files[k] for k, v in evidence["primary_evidence"].items())
    tree = trees(REPO, DELIVERY)
    assert all(blob_id(checked(v).read_bytes()) == tree[PUBLIC + "/" + v["relative"]]
               for v in evidence["source_files"])
    sources = {}
    for arm in ("original", "candidate", "candidate_final"):
        pin = read(RAW / arm / "PRODUCT.json")
        revision = pin["commit"]
        tree = trees(REPO, revision)
        entries = pin["product"]["identity"]["source_files"]
        with tarfile.open(checked(pin["archive"])) as archive:
            for entry in entries:
                name = entry["path"]
                data = archive.extractfile(name).read()
                assert data == (RAW / arm / "src" / name).read_bytes()
                assert blob_id(data) == tree[name] and sha256(data).hexdigest() == entry["sha256"]
        sources[arm] = [revision, len(entries)]
    return dict(files=len(files), bytes=raw["file_bytes"], manifest=PIN, sources=sources)


def arrays(path):
    with np.load(path, allow_pickle=False) as z:
        return dict(z)


def read_ordinary(slot):
    asks = {r["id"]: r["params"]["arguments"].get("op") for r in jsonl(slot / "ordinary/TX.jsonl")
            if r.get("method") == "tools/call"}
    packets = {r["id"]: r["result"]["content"] for r in jsonl(slot / "ordinary/RX.jsonl") if r["id"] in asks}
    assert asks.keys() == packets.keys()
    return {i: (op, json.loads(packets[i][0]["text"]), len(packets[i])-1) for i, op in asks.items()}


def ray_log(leaf, basename):
    body = read(leaf / (basename + ".json"))["response"]
    assert body["status"] == "success" and body["result"]["executed"]
    lines = body["result"]["result"].splitlines()
    head, = (json.loads(x.removeprefix("RAYS_033=")) for x in lines if x.startswith("RAYS_033="))
    head["inspection_rays"], = (json.loads(x.removeprefix("POINTS_033=")) for x in lines if x.startswith("POINTS_033="))
    return head


def world(x, matrix):
    return x.astype(float) @ matrix[:3, :3].T + matrix[:3, 3]


def case(family, variant, arm, known_mesh):
    slot = RAW / "engineering" / arm / (family + "_" + variant)
    stage = read(slot / "STAGE.json")
    before = arrays(checked(stage["before"]))
    written = "after" in stage
    after = arrays(checked(stage["after"])) if written else before
    cfg = read(slot / "LIVE_CENTER_TRANSITION_032.json")["local_refine"]
    proof, permit = cfg["registration"], cfg["center_permission"]
    xyz = [world(x["evaluated"], known_mesh["matrix"]) for x in (before, after)]
    delta = np.linalg.norm(xyz[1] - xyz[0], axis=1) * (1000 * proof["units_m"])
    moved = np.flatnonzero(delta).tolist()
    assert set(moved) <= set(permit["vertices"])
    assert all(not set(moved).intersection(indices) for indices in proof["hard_regions"].values())
    assert before["source"].tobytes() == after["source"].tobytes()
    assert set(np.flatnonzero(np.any(before["key"].view("u4") != after["key"].view("u4"), axis=1))) <= set(permit["vertices"])
    calls = read_ordinary(slot)
    assert any(op == "preview_transition" and value == stage["preview"] for op, value, _ in calls.values())
    if not written:
        assert stage["preview"]["status"] == "no_repair"
        retained = read(slot / "PREVIEW_REFUSAL_RETAINED.json")["response"]["result"]["result"]
        original = read(slot / "SELECTED_MEDIUM_NATIVE.json")["response"]["result"]["result"]
        assert retained.startswith("QA021=") and retained == original
    target = 7761 if variant.startswith("boundary_") else (7310 if family == "face" else 19021)
    out = dict(wrote_trial=written, changed=len(moved), target_vertex=target,
               moved_mm=float(delta[target]), moved_coordinate_sha256=sha256(after["evaluated"].tobytes()).hexdigest())
    if variant == "open":
        clock = read(slot / "ACTUAL_TRANSITION_PREVIEW.json")["clock"]
        out["ordinary_preview_s"] = (clock["received_ns"] - clock["start_ns"])/1e9
    if arm == "original_001":
        return out

    packet = read(slot / ("READ_DETECTION_POINTS.json" if written else "READ_RETAINED_MEDIUM.json"))["result"]
    assert any(value == packet for _, value, _ in calls.values())
    detector = packet["transition_detection"]
    before_ray = ray_log(slot, "ACTUAL_SELECTED_MEDIUM_RAY")
    after_ray = ray_log(slot, "ACTUAL_TRIAL_RAY") if written else before_ray
    surface = read(Path(cfg["measurement"]["reference"]["path"]))
    reference = np.asarray(surface["positions_world"])
    axis = np.asarray(proof["view_direction_outward"])
    if variant == "open":
        seeds, bary = proof["source_vertices"], np.asarray(proof["barycentric"])
        depths = [float(bary @ (reference[seeds] - w[seeds]) @ axis * (1000 * proof["units_m"])) for w in xyz]
        for i, name in enumerate(("before_target_depth_mm", "target_depth_mm")):
            assert abs(detector["center"][name] - depths[i]) < 1e-6
        other = 7030 if family == "face" else 19405
        assert other not in permit["vertices"] and delta[other] == 0
        out.update(center_remaining_mm=depths, still_outside_tolerance=detector["residual_counts"]["remaining_dent"],
                   external_point=other, external_preexisting_residual_mm=float(
                       (reference[other]-xyz[0][other]) @ axis*1000*proof["units_m"]))
    known = unknown = 0
    missing = []
    assert {row["source_vertex"] for row in detector["points"]} == set(permit["inspection_vertices"])
    for row in detector["points"]:
        i = row["source_vertex"]
        assert abs(delta[i] - row["new_displacement_mm"]) < 1e-6
        for mesh_xyz, rays, prefix in zip(xyz, (before_ray, after_ray), ("before_", "")):
            sample = rays["inspection_rays"][str(i)]
            witness = row[prefix + "source_face_witness"]
            depth = row[prefix + "signed_residual_mm"]
            assert np.allclose(sample["point_world"], mesh_xyz[i], atol=1e-8, rtol=0)
            if sample["owner"] != proof["object_name"]:
                assert sample["owner"] and sample["front_gap_mm"] > .002
                assert witness is None and depth is None and row["classification"] == "unknown"
                assert not row["within_authorized_write_support"] and delta[i] == 0
                unknown += 1
                missing.append(i)
                continue
            assert sample["polygon"] in sample["expected_native_polygons"]
            tri = known_mesh["triangles"][witness["source_triangle"]]
            assert tri.tolist() == witness["source_vertices"] and i in tri
            assert np.allclose(witness["barycentric"] @ mesh_xyz[tri], mesh_xyz[i], atol=1e-8, rtol=0)
            residual = (reference[i] - mesh_xyz[i]) @ axis * (1000 * proof["units_m"])
            assert abs(depth - residual) < 1e-6
            known += 1
    out.update(known_endpoints=known, unknown_endpoints=unknown, unknown_vertices=sorted(set(missing)))
    return out


def historical(family):
    data = {}
    photos = []
    for arm in "AB":
        slot = RAW / "history_001" / ("ordinary_" + arm + "_" + family)
        response = read(slot / "ACTUAL_HISTORICAL_REVIEW.json")["body"]
        assert any(value == response for _, value, _ in read_ordinary(slot).values())
        result = read(slot / "RESULT.json")
        assert result["writes"] == 0 and result["baseline_immutable"]
        center = response["transition_detection"]["center"]
        names = ("before_target_depth_mm", "target_depth_mm", "change_mm")
        data[arm] = {k: center[k] for k in names}
        frames = [x for x in jsonl(slot/"ordinary/RX.jsonl")
                  if any(item.get("type") == "image" for item in x.get("result", {}).get("content", []))]
        frame, = frames
        images = {}
        for k, v in read(checked(result["photos"]))["images"].items():
            raw_image = b64decode(frame["result"]["content"][v["content_index"]]["data"], validate=True)
            assert raw_image == checked(v["file"]).read_bytes()
            images[k] = sha256(raw_image).hexdigest()
        photos.append(images)
    assert photos[0] == photos[1] and len(photos[0]) == 6
    assert all(v is not None for v in data["A"].values()) and all(v is None for v in data["B"].values())
    return dict(values=data, identical_images=len(photos[0]))


def guard_controls():
    base = RAW / "engineering/candidate_verified"
    expectations = {"face_center_only": ("bind", "occluded"), "richie_center_only": ("bind", "occluded"),
                    "face_wrong_layer": ("bind", "requires_registered_shape_key"),
                    "face_no_reference": ("preview_transition", "no_authorized_corresponding_full_reference"),
                    "face_external": ("commit", "external_edit")}
    controls = {}
    for name, (op, fragment) in expectations.items():
        answers = read_ordinary(base/name).values()
        code, = [answer.get("error", answer.get("reason")) for which, answer, _ in answers if which == op and
                 fragment in str(answer.get("error", answer.get("reason", "")))]
        controls[name] = code
        assert not list((base/name/"delivery").glob("*.blend"))
    stage = read(base/"face_external/STAGE.json")
    old, changed = (arrays(checked(stage[k])) for k in ("actual_native_before", "actual_native_after"))
    assert np.flatnonzero(np.any(changed["evaluated"] != old["evaluated"], axis=1)).tolist() == [7030]
    record, = [r for op, reply, _ in read_ordinary(base/"face_occluded").values() if op == "review"
               for r in reply.get("transition_detection",{}).get("points",[]) if r["source_vertex"] == 8061]
    assert record["classification"] == "unknown" and record["new_displacement_mm"] == 0
    return controls


def main():
    result = {"archive": inventory(), "families": {}}
    total = {"known_endpoints": 0, "unknown_endpoints": 0}
    for family in ("face", "richie"):
        cases = ["open", "point_only", "nearby_only", "wide"]
        if family == "face":
            cases += ["boundary_covered", "boundary_clear"]
        request = read(RAW / "scoring/cold_final_001" / family / "REQUEST.json")
        mesh = arrays(checked(request["whole_native_arrays_from_032"]["1/0"]))
        records = {}
        for variant in cases:
            a, b = (case(family, variant, arm, mesh) for arm in ("original_001", "candidate_verified"))
            records[variant] = {"032": a, "033": b}
            for key in total:
                total[key] += b[key]
            if variant in ("open", "nearby_only", "boundary_clear"):
                assert a["moved_coordinate_sha256"] == b["moved_coordinate_sha256"]
            if variant in ("point_only", "boundary_covered"):
                assert a["moved_mm"] > 0 and b["moved_mm"] == 0
        result["families"][family] = {"cases": records, "historical_center": historical(family)}
    result["point_state_readbacks"] = total
    result["controls"] = guard_controls()
    assert total == {"known_endpoints": 2542, "unknown_endpoints": 10}
    (HERE / "RESULTS.json").write_bytes((json.dumps(result, indent=2, ensure_ascii=False) + "\n").encode())


if __name__ == "__main__":
    main()
