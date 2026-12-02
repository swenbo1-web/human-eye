"""Independently compare signed geometry, raw model deliveries and the saved 030 files."""
from hashlib import sha256
import argparse
import json
from pathlib import Path
import sys
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parent
for sibling in ("m6_partial_light_stroke_029_review", "m6_joint_refine_target_027_review",
                "m6_sparse_refine_target_026_review"):
    sys.path.insert(0, str(HERE.parent / sibling))
from audit import checked
from model_calls import jsonl, png, production
from regional_probe import HASH as HASH023, OLD as OLD023, relax
from verify_delivery import blob_id, git, hash_file, read, trees

RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030")
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
FOLDER = "verification/m6_plugin_refine_keep_center_030"
PREVIOUS = "c760edc1c2c3807270ba58c490ea76aaf32fbcb9"
BASE = "df9d757a2921e96e16d71efd45ce5bfb639f4435"
CANDIDATE = "784c5022045c01bf8bf8f71232b2505a5c08c992"
DELIVERY = "78f9765357ebb9ccfbdef5d561d0a1b3117c15cb"
MANIFEST = "689364ac5d57f2dd9d36a3af43a5f3739a05b4e5dcdcd5b8a81778b776497b6f"


def inventory():
    index = read(REPO / FOLDER / "EVIDENCE.json")
    p = checked(index["inventory"])
    assert p == RAW / "RAW_INVENTORY.json" and hash_file(p) == MANIFEST
    raw = read(p)
    records = {x["relative"]: checked(x) for x in raw["files"]}
    assert len(records) == len(raw["files"]) == raw["entries"] == 1943
    assert all(path == (RAW / rel).resolve() and path.is_relative_to(RAW) for rel, path in records.items())
    assert sum(path.stat().st_size for path in records.values()) == raw["file_bytes"]
    assert all(checked(item) == records[name] for name, item in index["primary_evidence"].items())
    tracked = trees(REPO, DELIVERY)
    for item in index["source_files"]:
        assert tracked[FOLDER + "/" + item["relative"]] == blob_id(checked(item).read_bytes())
    assert index["parent"] == PREVIOUS
    for revision, prev in ((DELIVERY, CANDIDATE), (CANDIDATE, PREVIOUS), (PREVIOUS, BASE)):
        assert git(REPO, "rev-parse", revision + "^").decode().strip() == prev
    identities = {}
    for name, revision in (("original", BASE), ("candidate", CANDIDATE)):
        details = read(RAW / name / "PRODUCT.json")
        assert details["commit"] == details["product"]["commit"] == revision
        identity = details["product"]["identity"]
        tree = trees(REPO, revision)
        with tarfile.open(checked(details["archive"])) as bundle:
            for item in identity["source_files"]:
                path = item["path"]
                data = bundle.extractfile(path).read()
                assert (RAW / name / "src" / path).read_bytes() == data
                assert sha256(data).hexdigest() == item["sha256"] and tree[path] == blob_id(data)
        identities[name] = [revision, identity["source_sha256"], len(identity["source_files"])]
    return {"entries": len(records), "bytes": raw["file_bytes"], "sha256": MANIFEST, "sources": identities}


def geometry(family, old_pins):
    intake = read(RAW / "intake" / (family + ".json"))
    previous = read(RAW / "intake/ACCEPTED_BASELINES.json")[family]
    cold = read(RAW / "scoring/model_selected_001/READBACK.json")["per_case"][family]
    scored = read(RAW / "scoring" / (family + "_candidate") / "QUALITY.json")
    states = {}
    for label, pins in (("original", intake["old_original_native"]), ("medium", previous["native"]),
                        ("engineering", scored["native"]), ("model_file", cold["new_native"])):
        with np.load(checked(pins["arrays"]), allow_pickle=False) as s:
            states[label] = {name: s[name] for name in s}
        process = read(checked(pins["process"]))
        assert process["process_reaped"] and process["exit_code"] == 0
    first, medium, saved = (states[key] for key in ("original", "medium", "model_file"))
    assert all(saved[k].tobytes() == states["engineering"][k].tobytes() for k in saved)
    assert all(first[k].tobytes() == medium[k].tobytes() == saved[k].tobytes()
               for k in ("triangles", "polygons", "loops", "matrix"))
    face = first["triangles"]
    reg = read(checked(intake["registration"]))
    ref_pin = read(checked(intake["measurement"]))["reference"]
    ref_path = Path(ref_pin["path"])
    assert hash_file(ref_path) == ref_pin["sha256"]
    ref = np.asarray(read(ref_path)["positions_world"])
    old_state = {"face": "s61", "richie": "s21"}[family]
    measured = read(checked(old_pins[f"runtime/measure_003/{family}_{old_state}_samepose/MEASURE.json"]))
    assert measured["reference"]["reference_sha256"] == ref_pin["sha256"]
    size = len(ref)
    scale = reg["units_m"] * 1000
    direction = np.asarray(reg["view_direction_outward"], float)
    direction /= np.linalg.norm(direction)
    allowed = np.zeros(size, bool)
    allowed[intake["authorized_transition_native_vertices"]] = True
    transition = np.zeros(size, bool)
    transition[reg["transition_vertices"]] = True
    hard = np.zeros(size, bool)
    for vertices in reg["hard_regions"].values():
        hard[vertices] = True
    graded = np.zeros(size, bool)
    for row in measured["points"]:
        graded[row["vertex"]] = row["zone"] == "permitted_write_region" and row["classification"] != "unmatched"
    corners = face[reg["source_triangle"]]
    weights = np.array(reg["barycentric"])
    edges = np.unique(np.sort(face[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0)
    base_world = first["world"]
    origin = weights @ base_world[corners]
    dist = np.full(size, np.inf)
    dist[corners] = np.linalg.norm(base_world[corners] - origin, axis=1) * scale
    length = np.linalg.norm(base_world[edges[:, 1]] - base_world[edges[:, 0]], axis=1) * scale
    inner = transition[edges].all(axis=1)
    support = transition & (relax(dist, edges[inner], length[inner]) < reg["max_radius_m"] * 1000)
    boundary = np.unique(edges[transition[edges[:, 0]] != transition[edges[:, 1]]])
    support[boundary] = False
    changed = (medium["local"] != saved["local"]).any(axis=1)
    assert not np.any(changed & (~allowed | support | hard | ~graded)) and not np.any(changed[boundary])
    assert medium["local"][support | hard | ~allowed].tobytes() == saved["local"][support | hard | ~allowed].tobytes()
    movement = np.linalg.norm(saved["world"] - medium["world"], axis=1) * scale
    tol = measured["classification_threshold_mm"]
    assert abs(tol - .105) < 1e-10
    readings = []
    axes = []
    for native, label in ((medium, "accepted_medium"), (saved, "new")):
        delta = (ref - native["world"]) * scale
        axis = delta @ direction
        axes.append(axis)
        rms = float(np.sqrt(np.mean(np.sum(delta[graded] ** 2, axis=1))))
        over = int(np.count_nonzero(axis[graded] > tol))
        assert over == scored["zones"]["whole_known_nominal"][label]["above_105um"]
        assert abs(rms - scored["zones"]["whole_known_nominal"][label]["rms_3d_mm"]) < 1e-8
        readings.append({"over_tolerance": over, "rms_3d_mm": rms, "center_mm": float(axis[corners] @ weights),
                         "deepest_mm": float(np.max(axis[graded]))})
    robust = graded & (axes[0] > tol + .003) & (np.abs(axes[1]) <= tol - .003)
    assert not np.any((axes[1][graded] < -tol) & (axes[0][graded] >= -tol))
    assert np.array_equal(robust, changed) and readings[0]["center_mm"] == readings[1]["center_mm"]
    edge_mask = np.zeros(size, bool)
    edge_mask[boundary] = True
    remaining = graded & (axes[1] > tol)
    groups = {"old_brush": support, "fixed_transition_edge": ~support & edge_mask,
              "elsewhere": ~support & ~edge_mask}
    residual_by_location = {name: int(np.count_nonzero(remaining & region)) for name, region in groups.items()}
    assert sum(residual_by_location.values()) == readings[1]["over_tolerance"]
    physical = read(RAW / "engineering/candidate_001" / family / "REGIONAL_PHYSICAL_REVIEW.json")["result"]["checks"]
    for scope in ("contact_and_face_orientation", "contact_and_face_orientation_relative_to_selected"):
        audit = physical[scope]
        assert audit["status"] == "pass" and audit["scope"]["endpoint_only"]
        assert audit["contacts"]["new_penetration_count"] == audit["contacts"]["unknown_pair_count"] == 0
        assert audit["flips"]["fail_count"] == audit["flips"]["unknown_count"] == 0
    assert abs(movement.sum() - scored["dose"]["additional_total_mm"]) < 1e-7
    return {"graded": int(graded.sum()), "existing_brush_preserved": int(support.sum()), "hard_preserved": int(hard.sum()),
            "from_medium": readings[0], "to_periphery": readings[1], "newly_within_with_3um_guard": int(robust.sum()),
            "remaining_by_location": residual_by_location,
            "moved_indices": np.flatnonzero(changed).tolist(), "increment_sum_mm": float(movement.sum()),
            "largest_increment_mm": float(movement.max()), "fixed_position_normal_changes": physical["unchanged_position_changed_corner_normals"],
            "fixed_position_normal_max_deg": physical["max_evaluated_normal_delta_deg_on_fixed_positions"],
            "saved_model_file": str(checked(cold["delivery"])), "medium_file": str(checked(previous["delivery"]))}


def app_events(slot, turn_id):
    images, requests = [], []
    terminal = usage = None
    app = slot / "app_protocol"
    with (app / "RX.jsonl").open("rb") as stream:
        for mark, line in zip(jsonl(app / "RX_TIMES.jsonl"), stream, strict=True):
            assert len(line) == mark["bytes"] and stream.tell() - len(line) == mark["offset"]
            msg = json.loads(line)
            body = msg.get("params") or {}
            if msg.get("method") == "turn/completed" and body["turn"]["id"] == turn_id:
                terminal = body["turn"]["status"]
            if body.get("turnId") != turn_id:
                continue
            item = body.get("item") or {}
            method = msg.get("method")
            if method == "thread/tokenUsage/updated":
                usage = body["tokenUsage"]["total"]
            if method == "item/completed" and item.get("type") == "mcpToolCall" and item["tool"].startswith("human_eye_"):
                assert item["server"] == "human_eye"
                requests.append((item["tool"], item["arguments"]))
            if method == "rawResponseItem/completed" and item.get("type") in ("custom_tool_call_output", "function_call_output"):
                blocks = item.get("output")
                if isinstance(blocks, list):
                    for block in blocks:
                        if block.get("type") == "input_image":
                            header, encoded = block["image_url"].split(",", 1)
                            assert header == "data:image/png;base64"
                            images.append((mark["at_ns"], png(encoded)))
    assert terminal == "completed" and usage
    return requests, images, usage


def model(family):
    slot = RAW / "runtime/formal_001" / family
    turn = read(slot / "turn_1/TURN.json")
    fresh = read(slot / "RESULT.json")
    assert fresh["observed_turn_submissions"] == 1 and fresh["gui_close"]["process_reaped"]
    assert fresh["gui_close"]["exit_code"] == fresh["app_close"]["exit_code"] == 0 and fresh["app_close"]["readers_joined"]
    rows, on_wire, _ = production(slot)
    calls, seen, usage = app_events(slot, turn["turn_id"])
    assert calls == [(row["name"], row["args"]) for row in rows]
    assert [x for _, x in seen] == on_wire
    kept = next(r for r in rows if r["body"].get("status") == "saved")
    verified = next(r for r in rows if r["body"].get("status") == "verified")
    assert verified["body"]["operation_id"] == kept["body"]["operation_id"]
    trial = next(r for r in rows if r["args"].get("op") == "preview_periphery" and not r["error"])
    target = trial["body"]["preview_ref"]
    image_times = dict((value, time) for time, value in seen)
    views = []
    for row in rows:
        body = row["body"]
        if body.get("status") != "preview_view" or body["preview_ref"] != target:
            continue
        for image in body["images"]:
            phase = "selected_geometry_sha256" if image["state"] == "before" else "evaluated_geometry_sha256"
            assert image["evaluated_geometry_sha256"] == kept["body"][phase]
            ident = image["sha256"], (image["width"], image["height"])
            assert image_times[ident] < kept["sent"] and image["preview_ref"] == target
            views.append(image["role"])
    physical = next(r for r in rows if r["body"].get("status") == "reviewed")
    assert physical["body"]["review_ref"] == kept["args"]["review_ref"]
    offer = set(physical["body"]["next_actions"])
    optics = read(RAW / "scoring" / (family + "_candidate") / "ACTUAL_VISUAL_AUDIT.json")["views"]
    distances = {}
    for name, evidence in optics.items():
        mark, = evidence["sampling"]["marks"]
        a, b = mark["before"], mark["preview"]
        assert a["vertices"] == b["vertices"] and a["barycentric"] == b["barycentric"]
        delta = np.asarray(b["image_xy"]) - a["image_xy"]
        distances[name] = float(np.linalg.norm(delta))
        assert abs(distances[name] - evidence["native_motion_px"]) < 1e-8
        for role, item in evidence["received_images"].items():
            image = item["sha256"]
            checked(item)
            if role in views:
                assert any(value[0] == image and time < kept["sent"] for time, value in seen)
            else:
                assert not any(value[0] == image for _, value in seen)
    expected = {f"{v}_{s}" for v in optics for s in ("before", "preview")}
    expected.update(f"{v}_{s}" for v in ("front", "portrait") for s in ("before", "preview"))
    missing = sorted(expected.difference(views))
    assert len(views) == len(set(views)) and ("save_if_selected" in offer) == (not missing)
    assert (family == "face") == (not missing)
    return {"received_before_save": views, "missing": missing, "review_offered_save": "save_if_selected" in offer,
            "actual_saved_and_verified": True, "native_px": distances,
            "seconds_to_final": (turn["final_ns"] - turn["posted_ns"]) / 1e9, "usage": usage}


def viewing_file(case, directory):
    model = read(RAW / "scoring/model_selected_001/READBACK.json")["per_case"][case]
    native = {"weights_1_1": model["new_native"],
              "weights_1_0": read(RAW / "intake/ACCEPTED_BASELINES.json")[case]["native"],
              "weights_0_0": read(RAW / "intake" / (case + ".json"))["old_original_native"]}
    path = directory / (case + "-last-stroke.blend")
    created = read(directory / (case + "-make.json"))
    reopened = read(directory / (case + "-reopen.json"))
    assert reopened["pid"] != created["pid"] and reopened["stage"] == "reopen" and created["stage"] == "make"
    assert created["file_sha256"] == reopened["file_sha256"] == hash_file(path)
    assert created["model_delivery_sha256"] == reopened["model_delivery_sha256"] == model["delivery"]["sha256"]
    for state, pin in native.items():
        with np.load(checked(pin["arrays"]), allow_pickle=False) as values:
            expected = sha256(values["local"].tobytes()).hexdigest()
        assert created["tested_evaluated_f32"][state] == reopened["tested_evaluated_f32"][state] == expected
    assert created["tested_evaluated_f32"]["delivered_key_off"] == reopened["tested_evaluated_f32"]["weights_0_0"]
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": reopened["file_sha256"],
            "blender_pids": [created["pid"], reopened["pid"]], "vertex_count": reopened["vertex_count"],
            "layer": reopened["layer"], "source_vertices_verified_at": list(native)}


def main(out, viewing_dir):
    result = {"archive": inventory(), "by_asset": {}}
    assert hash_file(OLD023 / "RAW_INVENTORY.json") == HASH023
    old_pins = {x["relative"]: x for x in read(OLD023 / "RAW_INVENTORY.json")["files"]}
    for family in ("face", "richie"):
        result["by_asset"][family] = {"geometry": geometry(family, old_pins), "model": model(family),
                                      "independent_viewing_copy": viewing_file(family, viewing_dir)}
    out.write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf8"))
    print(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=HERE / "RESULTS.json")
    parser.add_argument("--viewing-dir", type=Path, default=Path("D:/HumanEye/runs/M6-PLANNING-030-LAST-STROKE-REVIEW"))
    args = parser.parse_args()
    main(args.out, args.viewing_dir)
