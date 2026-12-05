"""Verify 084 from ordinary JSON-RPC, original model frames and registered mesh coordinates."""
import base64
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_cheekward_center_direction_084"))
import frozen_checks as frozen
from audit_083 import direct_calls, receipt, rpc_line
from check_points import first_hit, sample
import recheck
from recheck import digest, fraction_above, jsonl, model_stream, record, verified

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084")
ENG = ROOT / "engineering"
FORMAL = ROOT / "consumer/formal_001"
PLAN = HERE.parent / "m6_cheekward_center_direction_084/CASEBOOK.json"
SEAL = "fdf1777852f100c08930e7dde9e75944e677acf26d8da5d06bc9fb8e4e5a2a3b"
TOL = .021


def product_sources():
    versions, listed = {}, {}
    for arm in ("A", "B"):
        slot = FORMAL / f"artec_{arm}"
        meta = record(verified(record(slot / "RESULT.json")["candidate"]))["product"]
        listings = meta["identity"]["source_files"]
        queries = "".join(f"{meta['commit']}:{item['path']}\n" for item in listings)
        stream = BytesIO(subprocess.check_output(["git", "cat-file", "--batch"], cwd=HERE, input=queries.encode()))
        for item in listings:
            _, kind, size = stream.readline().split()
            assert kind == b"blob" and sha256(stream.read(int(size))).hexdigest() == item["sha256"] and stream.read(1) == b"\n"
        assert not stream.read()
        listed[arm] = {i["path"]:i["sha256"] for i in listings}
        versions[arm] = {"commit": meta["commit"], "source_sha256": meta["identity"]["source_sha256"],
                         "listed_git_blobs_verified": len(listings)}
    assert listed["A"].keys() == listed["B"].keys()
    versions["changed_from_A_to_B"] = [k for k in listed["A"] if listed["A"][k] != listed["B"][k]]
    return versions


def custody():
    inventory = ROOT / "RAW_INVENTORY.json"
    assert digest(inventory) == SEAL
    listing = record(inventory)
    paths = set()
    for entry in listing["files"]:
        path = verified(entry).resolve()
        assert path == (ROOT / entry["relative"]).resolve() and path.is_relative_to(ROOT) and path not in paths
        paths.add(path)
    assert len(paths) == listing["entries"] and sum(p.stat().st_size for p in paths) == listing["file_bytes"]
    directory = ROOT / "cleanup_084_receipts"
    cleanup = record(directory / "CLEANUP_RESULT.json")
    removed = [entry["file"] for entry in jsonl(directory / "ACTUAL_DELETIONS.jsonl")]
    removed_paths = {(ROOT / row["relative"]).resolve() for row in removed}
    assert len(removed_paths) == len(removed) == cleanup["counts"]["removed_files"]
    assert all(p.is_relative_to(ROOT) and not p.exists() for p in removed_paths)
    size = sum(row["bytes"] for row in removed)
    assert size == cleanup["counts"]["removed_bytes"]
    images = {}
    for key in ("reopened", "reopened_shared_read_only_links"):
        rows = [r for r in cleanup[key] if Path(r["path"]).suffix.lower() == ".png"]
        for row in rows:
            assert digest(row["path"]) == row["receipt"]["sha256"]
            with Image.open(row["path"]) as img:
                img.load()
        images[key] = len(rows)
    assert not cleanup["final_process_check"]["processes"] and not cleanup["final_process_check"]["listeners"]
    ports = record(directory / "PLAN.json")["cleanup"]["resource_release"]["ports"]
    return {"files_hashed": len(paths), "bytes": listing["file_bytes"], "sha256": SEAL,
            "removed_files": len(removed), "removed_logical_bytes": size, "decoded_png_paths": images,
            "blend_reopen_receipts": sum(Path(r["path"]).suffix.lower() == ".blend" for r in cleanup["reopened"]),
            "ports_in_closure_record": len(set(ports))}


def ordinary(folder, tag):
    capture = record(folder / (tag + ".json"))
    number = capture["rpc_id"]
    tx = json.loads(rpc_line(folder / "stdio/TX.jsonl", number))
    rx = json.loads(rpc_line(folder / "stdio/RX.jsonl", number))["result"]
    assert tx["params"]["arguments"] == capture["request"] and rx["isError"] == capture["is_error"]
    body = json.loads(rx["content"][0]["text"])
    assert body == capture["value"]
    return body


def signed_section(folder, tag, sources, meshes, axis):
    v = ordinary(folder, tag)
    pixels = [v[k]["pixel"] for k in ("target", "reference")]
    section = frozen.section(sources, meshes, pixels, "cheekward_slope", axis)
    cc = v["cheekward_center"]
    assert cc["paired_stations"] == cc["stations"] == 8
    assert cc["center"]["triangle"] == section["center_face"] and cc["far"]["triangle"] == section["last_face"]
    assert [s["triangle"] for s in cc["station_pairs"]] == section["paired_native_faces"]
    deltas = [s["historical_minus_current_outward_mm"] for s in cc["station_pairs"]]
    spatial_error = np.max(np.abs(np.subtract(deltas, section["historical_minus_current_outward_mm"])))
    assert spatial_error < .0002
    columns = [("center_to_history_mm", "center_to_history_mm"), ("far_to_history_mm", "far_to_history_mm"),
               ("center_to_match_slope_if_far_held_mm", "center_change_to_match_slope_if_far_held_mm")]
    assert all(abs(cc[a] - section[b]) < .0002 for a, b in columns)
    return {"source_face": section["center_face"], "far_face": section["last_face"], "paired_stations": len(deltas),
            "service_mm": [cc[a] for a, b in columns], "independent_mm": [section[b] for a, b in columns],
            "max_independent_station_error_mm": float(spatial_error), "allows_assessment": cc["supports_outward_center_trial_assessment"],
            "reason": cc["reason"]}


def lock_checks(body):
    checks = body["checks"]
    contact = checks["contact_and_face_orientation"]
    flips, cross = contact["flips"], contact["contacts"]
    assert checks["status"] == contact["status"] == flips["status"] == cross["status"] == "pass"
    assert not any(checks["hard_position_changes"].values()) and not checks["outside_support_changes"]
    assert not (flips["fail_count"] or flips["unknown_count"] or cross["new_penetration_count"])
    return {"faces_checked": flips["checked"], "outside_support_changes": checks["outside_support_changes"],
            "hard_position_changes": checks["hard_position_changes"], "contact_status": cross["status"],
            "stationary_corner_normals_changed": checks["unchanged_position_changed_corner_normals"],
            "max_stationary_normal_change_deg": checks["max_evaluated_normal_delta_deg_on_fixed_positions"]}


def cold_engineering(folder, coords, original, faces):
    job = record(folder / "native_evaluation/JOB.json")
    source = verified(job["source"])
    with TemporaryDirectory(prefix="human-eye-review-084-") as temp:
        path = Path(temp) / "job.json"
        path.write_text(json.dumps({"object": job["object_name"], "layer": job["editable_key"]}), encoding="utf8")
        proc = subprocess.run([str(recheck.BLENDER), "--background", "--factory-startup", "--disable-autoexec", str(source),
                               "--python-exit-code", "1", "--python", str(recheck.HERE / "read_blend.py"), "--", str(path)],
                              capture_output=True, encoding="utf8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW,
                              timeout=90, check=True)
    line, = [x for x in proc.stdout.splitlines() if x.startswith("082_NATIVE ")]
    cold = json.loads(line.removeprefix("082_NATIVE "))
    for key, array in (("world_mm", coords), ("restored_mm", coords), ("zero_mm", original), ("faces", faces)):
        assert cold["array_sha256"][key] == sha256(array.tobytes()).hexdigest()
    verified(job["source"])
    return {"file": str(source), "sha256": job["source"]["sha256"], **cold}


def fold_changes(original, trial, faces):
    affected = faces[np.any(np.any(original != trial, axis=1)[faces], axis=1)]
    edges = {tuple(sorted((int(a), int(b)))): [] for tri in affected for a,b in zip(tri, np.roll(tri, -1))}
    candidate_faces = np.flatnonzero(np.isin(faces, np.unique(affected)).sum(axis=1) >= 2)
    for i in candidate_faces:
        tri = faces[i]
        for a, b in zip(tri, np.roll(tri, -1)):
            edge = tuple(sorted((int(a), int(b))))
            if edge in edges:
                edges[edge].append(i)
    face_pairs = np.asarray([pair for pair in edges.values() if len(pair) == 2])
    def angles(xyz):
        a, b, c = np.moveaxis(xyz[faces[face_pairs]], 2, 0)
        n = np.cross(b-a, c-a)
        return np.degrees(np.arctan2(np.linalg.norm(np.cross(n[:,0], n[:,1]), axis=1), np.sum(n[:,0]*n[:,1], axis=1)))
    increase = angles(trial) - angles(original)
    return {"affected_faces": len(affected), "adjacent_pairs": len(face_pairs), "max_increase_deg": float(increase.max()),
            "increased_by_over_8_deg": int((increase > 8.).sum())}


def score_engineering(original, healthy, trial, faces, axis):
    fixed = record(recheck.PREVIOUS / "artec_input/INPUT.json")
    mark = record(recheck.PREVIOUS / "p/c02/continuous/CURRENT_BIND.json")["value"]["source_vertices"]
    allowed = np.isin(np.arange(len(original)), fixed["expression_repair"]["licensed"])
    damaged = np.any(original != healthy, axis=1)
    moved = np.linalg.norm(trial-original, axis=1)
    patch = faces[damaged[faces].any(axis=1) & allowed[faces].all(axis=1) & ~np.isin(faces, mark).any(axis=1)]
    assert len(patch) == 524 and not moved[~allowed].any() and not moved[allowed & ~damaged].any()
    protected = record(FORMAL / "artec_A/independent_082_native/ACTUAL_SCOPE_HARD_PROTECTION.json")["value"]["hard_protected_vertices"]
    assert not any(moved[ids].any() for ids in protected.values())
    a, b, c = np.moveaxis(healthy[patch], 1, 0)
    areas = np.linalg.norm(np.cross(b-a, c-a), axis=1)/2.
    scores = {}
    for label, xyz in (("before", original), ("after", trial)):
        h = ((xyz-healthy) @ axis)[patch]
        integral = (h.sum(axis=1)**2 + np.square(h).sum(axis=1))/12.
        scores[label] = {"rms_mm": float(np.sqrt(np.average(integral, weights=areas))),
                         "inward_excess_mm2": float(areas @ [fraction_above(-row, TOL) for row in h]),
                         "outward_excess_mm2": float(areas @ [fraction_above(row, TOL) for row in h])}
    return {"unmarked_faces": len(patch), **scores, "moved": int(np.count_nonzero(moved)), "total_mm": float(moved.sum()),
            "max_mm": float(moved.max()), "normal_points_in_license": int((allowed & ~damaged).sum()),
            "normal_moves": 0, "outside_moves": 0, "protected_vertices": {k: len(v) for k,v in protected.items()}}


def geometry(sources, original_mesh, history, axis):
    main, saved, stock = ENG / "a02/A_main", ENG / "b04/B_save", ENG / "s01/stock_main"
    output = {}
    for key, tag, old_tag in (("fixed_far", "CORRECTED_FIXED_FAR", "STOCK_FIXED_FAR_ORDINARY_COMPARE"),
                              ("moving_far", "CORRECTED_BOTH_ENDPOINTS_DIFFER", "STOCK_MOVING_FAR_ORDINARY_COMPARE")):
        result = signed_section(main, tag, sources, (original_mesh, history), axis)
        old = ordinary(stock, old_tag)
        output[key] = {**result, "old_proposed_mm": old["proposed_outward_gap_mm"], "old_decision": old["decision"]}
    assert output["fixed_far"]["allows_assessment"] and not output["moving_far"]["allows_assessment"]
    v = ordinary(main, "UNCHANGED_HORIZONTAL_RELIEF")
    old = ordinary(stock, "STOCK_HORIZONTAL_ORDINARY_COMPARE")
    assert v["proposed_outward_gap_mm"] == old["proposed_outward_gap_mm"] and v["target"]["triangle"] == 73263
    output["horizontal_regression_mm"] = v["proposed_outward_gap_mm"]
    controls = {}
    for name in ("normal", "common", "far_only", "higher"):
        directory = ENG / f"c01/A_{name}"
        with np.load(ROOT / "controlled" / name / "NATIVE.npz") as mesh:
            result = signed_section(directory, "VALID_REGISTERED_CONTROL", sources, (mesh, history), axis)
        rejection = ordinary(directory, "VALID_REGISTERED_CONTROL_NO_PREPARATION")
        assert not result["allows_assessment"] and not rejection["writes"] and not rejection["moved_vertex_count"]
        assert rejection["trial_attempts_remaining"] == 1 and rejection["active_preview_ref"] is None
        controls[name] = result
    for key, tag in (("far_occluded", "ACTUAL_FAR_ONLY_OCCLUDED"), ("mismatched_sources", "INDIVIDUALLY_VISIBLE_BUT_WRONG_MATERIAL_PAIR")):
        cc = ordinary(main, tag)["cheekward_center"]
        assert cc["status"] == "unknown" and not cc["supports_outward_center_trial_assessment"]
        controls[key] = {"paired_stations": cc["paired_stations"], "total": cc["stations"], "reason": cc["reason"]}
    external = ENG / "d01/A_external"
    controls["external_change"] = {tag: ordinary(external, tag)["error"] for tag in
                                   ("READING_REVIEW_AFTER_NATIVE_TRANSFORM", "REVIEWED_REQUEST_CANNOT_SAVE_AFTER_EXTERNAL_EDIT")}
    assert not list((external / "delivery").glob("*.blend"))
    wind = ordinary(ENG / "c01/A_wind", "WIND_REGIONAL_ORIGINALS")
    assert wind["writes"] == 0 and wind["repair_direction"]["status"] == "unknown"
    controls["wind"] = {s: wind[s]["coverage"] for s in ("target", "reference")}
    assert all(c["paired_same_material_location"] == 0 and c["attempted"] == 81 for c in controls["wind"].values())
    output["ordinary_controls"] = controls
    prepared = ordinary(main, "ACTUAL_SIGNED_CENTER_PREPARATION")
    for field in ("before_binding", "after_binding"):
        assert prepared["cheekward_center"][field]["center_to_history_mm"] == output["fixed_far"]["service_mm"][0]
    assert prepared["assessment"]["selected_relative_gap_limit_mm"] == output["fixed_far"]["service_mm"][0]
    assert prepared["writes"] == prepared["moved_vertex_count"] == 0
    trial_body = ordinary(main, "TRIAL_VIA_EXACT_RETURNED_ACTION")
    assert trial_body["scope_ref"] == prepared["scope_ref"]
    original = original_mesh["world"] * 1000
    faces = original_mesh["triangles"]
    with np.load(main / "ACTUAL_NATIVE_PREVIEW.npz") as a, np.load(saved / "ACTUAL_NATIVE_PREVIEW.npz") as b:
        trial = a["world_mm"]
        assert np.array_equal(trial, b["world_mm"]) and np.array_equal(a["faces"], b["faces"]) and np.array_equal(a["faces"], faces)
    for tag in ("BEFORE", "RESTORED"):
        with np.load(main / f"ACTUAL_NATIVE_{tag}.npz") as data:
            assert np.array_equal(original, data["world_mm"]) and np.array_equal(faces, data["faces"])
    stations = ordinary(main, "CORRECTED_FIXED_FAR")["cheekward_center"]["station_pairs"]
    after = []
    for s in stations:
        ids = s["ordered_vertices"]
        displacement = float(np.array(s["current_barycentric"]) @ (trial[ids]-original[ids]) @ axis)
        after.append({"offset_mm": s["offset_mm"], "outward_mm": displacement,
                      "remaining_mm": s["historical_minus_current_outward_mm"]-displacement})
    output["actual_stations"] = after
    output["engineering"] = score_engineering(original, history["world"]*1000, trial, faces, axis)
    output["engineering"]["fold_changes"] = fold_changes(original, trial, faces)
    output["engineering"]["native_checks"] = lock_checks(ordinary(main, "ACTUAL_PROTECTION_AND_REVIEW"))
    output["engineering"]["fresh_blender"] = cold_engineering(saved, trial, original, faces)
    return output


def gate():
    results = {}
    for name, entry in record(ROOT / "consumer/app_gate_002/SUMMARY.json")["slots"].items():
        official = record(verified(entry))
        assert official["turns"] == [] and official["count_actual_turns"] == 0
        chain = official["actual_operator_chain"]
        photos = chain["four_actual_app_inline_images"]
        assert set(photos) == {"closeup_before", "closeup_preview", "portrait_before", "portrait_preview"}
        source = verified(chain["independent_actual_reopen"]["saved"])
        folder = verified(entry).parent
        budget = record(folder / "PHASE_AND_BUDGET.json")["operator"]
        actions = []
        for r in budget:
            provider = r["provider"]
            socket = folder / "service_wire" / str(provider["wrapper_pid"])
            tx = json.loads(rpc_line(socket / "IN.jsonl", provider["request_id"]))["params"]
            rx = json.loads(rpc_line(socket / "OUT.jsonl", provider["request_id"]))["result"]
            assert tx["arguments"] == r["arguments"] and rx["content"] and provider["admitted"]
            actions.append(tx["arguments"].get("op", tx["name"]))
        downstream = record(folder / "INTERNAL_M4_BUSINESS.json")["nested_calls"]
        assert len(actions) == 14 and len(downstream) == 3
        assert actions[-6:] == ["prepare_reference_trial", "preview", "view_preview", "review", "commit", "verify_delivery"]
        for tag in ("preparation", "preview", "decision_view", "review", "actual_save", "ordinary_verification"):
            verified(chain[tag])
        inline = record(verified(chain["decision_view"]))
        for key, photo in photos.items():
            content = inline["reply"]["content"][photo["content_index"]]
            assert sha256(base64.b64decode(content["data"], validate=True)).hexdigest() == photo["actual_app_sha256"] == photo["sha256"]
        assert chain["independent_actual_reopen"]["new_blender_pid"] != chain["independent_actual_reopen"]["live_pid"]
        results[name] = {"counts": chain["total_actual_scene_requests"], "photo_sha256": {k:v["sha256"] for k,v in photos.items()},
                         "save_path_after_explicit_choice": actions[-6:], "saved": str(source), "model_turns": 0}
    assert results["artec_A"]["photo_sha256"] == results["artec_B"]["photo_sha256"]
    return results


def paired_reinspection(slot, readbacks, frames, nested, scene, view, start):
    # In 084 both requests were returned by one ordinary function execution.
    # Preserve that event's two ordered image blocks and the full original texts.
    hashes = [c["body"]["oblique"]["original_png"]["sha256"] for c in readbacks]
    batch, = [frame for frame in frames if frame["role"] == "function_call_output"
              and frame["turn"] == readbacks[0]["turn"] and frame["images"] == hashes
              and all(c["wire"]["content"][0]["text"] in frame["text"] for c in readbacks)]
    results = []
    for c, expected in zip(readbacks, hashes, strict=True):
        assert batch["at_ns"] >= c["provider"]["wire_returned_ns"]
        data = c["body"]
        assert data["requested_original"] == data["current_address"] == c["args"]["target"]
        assert data["writes"] == 0 and not data["geometry_edit_authorized"]
        hit = first_hit(scene, view, np.asarray(data["current_address"]["pixel"]))
        group = [n for n in nested if n["parent"] == c["ordinal"]]
        assert [n["mode"] for n in group] == ["native_appearance", "registered_frame_pick", "registered_frame_pick"]
        pictures = []
        last = None
        for idx, n in enumerate(group):
            directory = slot / "inside_m4" / str(n["wrapper_pid"])
            tx = rpc_line(directory / "STOCK_TX.jsonl", n["request_id"])
            rx = rpc_line(directory / "STOCK_RX.jsonl", n["request_id"])
            assert sha256(tx).hexdigest() == n["request_sha256"] and sha256(rx).hexdigest() == n["reply_sha256"]
            blocks = json.loads(rx)["result"]["content"]
            last = json.loads(blocks[0]["text"])
            if idx < 2:
                caption = (data["observer_front"], data["oblique"])[idx]
                camera = last["facts"]["native_appearance"]["camera"]
                assert camera == caption["camera"]
                ray = sample(scene, camera, view, np.array(hit["world_m"]), None)
                assert ray["continuous_ray"]["triangle"] == hit["triangle"] == data["original"]["triangle"]
                assert ray["continuous_ray"]["distance_from_original_mm"] < .002
                assert ray["stock_pixel_center"]["triangle"] == caption["raster_observation"]["source_triangle_index"]
                block, = [b for b in blocks if b["type"] == "image"]
                pictures.append({"sha256": sha256(base64.b64decode(block["data"], validate=True)).hexdigest(),
                                 "exact_face": hit["triangle"], "raster_face": ray["stock_pixel_center"]["triangle"]})
        assert last["hit"]["source_triangle_index"] == pictures[1]["raster_face"]
        file = verified(data["oblique"]["original_png"])
        assert base64.b64decode(c["wire"]["content"][data["oblique"]["image_content_index"]]["data"], validate=True) == file.read_bytes()
        assert digest(file) == expected == pictures[1]["sha256"]
        results.append({"point": data["current_address"]["pixel"], "stock_pictures": pictures,
                        "model_frame_offset": batch["offset"], "model_frame_type": batch["role"],
                        "both_in_model_s": (batch["at_ns"]-start)/1e9})
    return results


def natural(slot, sources, meshes, axis, plan):
    turns = [record(slot / f"turn_{i}/TURN.json") for i in (1, 2)]
    ledger = record(slot / "COMBINED_BUSINESS_ATTEMPTS.json")["attempts"]
    calls = direct_calls(slot)
    frames = model_stream(slot)
    start = turns[0]["posted_ns"]
    def elapsed(t):
        return round((t-start)/1e9, 6)
    thread_ids = set()
    for i, (turn, question) in enumerate(zip(turns, plan["user_input"]["questions"], strict=True), 1):
        prompt = record(slot / f"turn_{i}/PROMPT.json")
        assert prompt["input"][0]["text"] == question and turn["status"] == "pass"
        thread_ids.add(prompt["threadId"])
        user, = [f for f in frames if f["role"] == "user" and question in f["text"] and f["turn"] == turn["turn_id"]]
        if i == 1:
            assert user["images"] == [plan["user_input"]["front_png_sha256"]]
        words = (slot / f"turn_{i}/FINAL.txt").read_text(encoding="utf8").strip()
        assert any(f["role"] == "assistant" and words == f["text"].strip() and f["turn"] == turn["turn_id"] for f in frames)
    assert len(thread_ids) == 1 and turns[0]["turn_id"] != turns[1]["turn_id"]
    nested = record(slot / "INTERNAL_M4_BUSINESS.json")["nested_calls"]
    left = plan["per_slot"]["shared_scene_business_cap"]
    stages = []
    for call in calls:
        left -= int(call["provider"]["admitted"]) + sum(n["parent"] == call["ordinal"] for n in nested)
        stages.append({"ordinary_ordinal": call["ordinal"], "turn": 1 if call["turn"] == turns[0]["turn_id"] else 2,
                       "op": call["op"], "admitted": call["provider"]["admitted"],
                       "result": call["body"].get("error") or call["body"].get("status") or call["provider"]["reason"],
                       "shared_remaining": left})
    assert left == 0
    regional = next(c for c in calls if c["body"].get("next_actions", {}).get("inspect_changed_target_material_point"))
    hint = regional["body"]["next_actions"]["inspect_changed_target_material_point"]
    exact = next(c for c in calls if c["body"].get("status") == "reference_compared")
    args = exact["args"]
    assert args["target"] == hint["compare_these_points_if_selected"]["arguments"]["target"]
    region_frame = receipt(regional, frames)
    exact_frame = receipt(exact, frames)
    assert region_frame["at_ns"] < ledger[exact["ordinal"]-1]["first_app_ns"]
    section = frozen.section(sources, meshes, [args[k]["pixel"] for k in ("target", "reference")], args["feature"], axis)
    horizontal = section["current_minus_historical_horizontal_relief_mm"]
    assert abs(horizontal - exact["body"]["proposed_outward_gap_mm"]) < .0002
    totals = None
    for event in jsonl(slot / "app_protocol/RX.jsonl"):
        if event.get("method") == "thread/tokenUsage/updated" and event["params"]["turnId"] == turns[1]["turn_id"]:
            totals = event["params"]["tokenUsage"]["total"]
    assert totals == turns[1]["token_usage"][-1]["tokenUsage"]["total"]
    final = (slot / "turn_2/FINAL.txt").read_text(encoding="utf8")
    links = []
    for name in re.findall(r"\]\(<?(/?D:/[^)>]+)>?\)", final):
        path = Path(name.lstrip("/"))
        if path.suffix == ".png":
            with Image.open(path) as img:
                img.load()
        links.append({"path": str(path), "sha256": digest(path)})
    result = {"stages": stages, "q2_entry_remaining": [r for r in stages if r["turn"] == 1][-1]["shared_remaining"],
              "point": args["target"]["pixel"], "triangle": exact["body"]["target"]["triangle"], "feature": args["feature"],
              "native_horizontal_comparison_mm": horizontal, "native_center_to_history_mm": section["historical_minus_current_outward_mm"][7],
              "region_suggested_exact_point_before_adoption": True, "region_result_in_model_s": elapsed(region_frame["at_ns"]),
              "exact_compare_in_model_s": elapsed(exact_frame["at_ns"]), "q2_final_links": links, "usage": totals,
              "total_window_s": record(slot / "RESULT.json")["wall_ns"]/1e9}
    if slot.name == "artec_A":
        for c, item in zip(calls, ledger, strict=True):
            c["ledger"] = item
        ops = {c["op"]:c for c in calls}
        view, commit = ops["view_preview"], ops["commit"]
        result["photos"] = recheck.assess_photos(view, frames, commit, start)
        assert "倾向保留" in result["photos"]["keep_text"]
        result["photos"]["tentative_keep_before_review_at_s"] = result["photos"].pop("explicit_keep_at_s")
        result["explicit_save_request_s"] = elapsed(commit["ledger"]["first_app_ns"])
        assert ops["verify_delivery"]["body"]["status"] == "verified"
        result["fresh_blender"] = recheck.cold_read(slot)
        assert result["fresh_blender"]["file_sha256"] == commit["body"]["saved_sha256"] == links[0]["sha256"]
        result["native_checks"] = lock_checks(ops["review"]["body"])
        result["score"] = recheck.geometry(slot)
        with np.load(slot / "independent_082_native/NATIVE.npz") as saved:
            tri = meshes[0]["triangles"][result["triangle"]]
            weights = exact["body"]["target"]["barycentric"]
            at = lambda coords: float(weights @ (coords[tri] @ axis))
            result["center_outward_mm"] = at(saved["world_mm"])-at(saved["zero_mm"])
            result["center_remaining_to_historical_mm"] = at(meshes[1]["world"]*1000)-at(saved["world_mm"])
            result["fold_changes"] = fold_changes(saved["zero_mm"], saved["world_mm"], saved["faces"])
        assert result["score"]["healthy_moved"] == result["score"]["off_scope_moved"] == 0
        assert not any(result["score"]["protected_moved"].values())
    else:
        start_frame = record(slot / "NATIVE_BEFORE_APP.json")["response"]["result"]["result"]
        end_frame = record(slot / "NATIVE_AFTER_APP.json")["response"]["result"]["result"]
        assert start_frame == end_frame and not list((slot / "delivery").glob("*.blend"))
        readbacks = [c for c in calls if c["op"] == "reinspect_reference_point"]
        assert len(readbacks) == 2 and len(nested) == 6
        result["new_point_images"] = paired_reinspection(slot, readbacks, frames, nested, meshes[0], sources[0]["views"]["front"], start)
        selected = exact["body"]["next_actions"]["prepare_with_confirmed_strength"]
        assert "prepare_with_confirmed_strength" in exact_frame["text"] and selected[0]["arguments"]["target"] == args["target"]
        assert not any(c["op"] in {"prepare_reference_trial", "preview", "commit", "revert"} for c in calls)
        bad = next(c for c in calls if c["op"] == "bind")
        offered = next(c["body"]["next_actions"]["bind_reconstruct_eye"]["arguments"] for c in calls if c["op"] == "human_eye_scene_observe")
        assert bad["args"]["region_ref"] == offered["region_ref"] and bad["args"]["protect"] != offered["protect"]
        box_queries = [c for c in calls if c["body"].get("status") == "regional_reference_compared"]
        box_frames = [receipt(c, frames) for c in box_queries]
        assert len(box_queries) == 2 and box_frames[0]["offset"] == box_frames[1]["offset"]
        originals = []
        for c in box_queries:
            for photo in c["body"]["originals"]:
                originals.append(photo["sha256"])
        assert originals == box_frames[0]["images"]
        seam = next(c for c in calls if c["op"] == "diagnose_visible_seam")
        assert box_frames[0]["at_ns"] < ledger[seam["ordinal"]-1]["first_app_ns"]
        result["q1_after_two_region_receipts"] = {
            "remaining": stages[box_queries[-1]["ordinal"]-1]["shared_remaining"],
            "delivered_originals": originals, "point_between_turns_if_explicitly_chosen": hint["prepare_trial_if_selected"]["arguments"]["target"],
            "available_strengths_if_explicitly_chosen": hint["prepare_trial_if_selected"]["choose_strength"],
            "later_seam_call_s": elapsed(ledger[seam["ordinal"]-1]["first_app_ns"]), "seam_error": seam["body"]["error"],
            "counterfactual_limit": "Six admitted operations on the operator's checked point. This model did not try the alternative at face 73271."}
        result.update({"offered_strengths": [s["arguments"]["strength"] for s in selected],
                       "remaining_at_exact_reply": stages[exact["ordinal"]-1]["shared_remaining"],
                       "bound_names_in_actual_rejected_request": bad["args"]["protect"], "registered_hard_names": offered["protect"],
                       "rejection": bad["body"]["error"], "later_host_denials": sum(not c["provider"]["admitted"] for c in calls),
                       "native_before_after_identical": True})
    return result


if __name__ == "__main__":
    plan = record(PLAN)
    assert digest(PLAN) == "49e3456acd7c0b978255ba54c025378b44d6a86d43488b938833027de4eed11b"
    archive = record(recheck.GALLERY)["cases"]["artec"]["sources"]
    sources = [archive[k] for k in ("current", "historical")]
    axis = np.array(record(recheck.PREVIOUS / "artec_input/INPUT.json")["expression_repair"]["direction"])
    result = {"cycle_id": plan["cycle_id"], "products": product_sources(), "custody": custody(), "qualification": gate()}
    with np.load(verified(sources[0]["native"])) as current, np.load(verified(sources[1]["native"])) as old:
        result["ordinary"] = geometry(sources, current, old, axis)
        result["formal"] = {k: natural(FORMAL/k, sources, (current, old), axis, plan) for k in ("artec_A", "artec_B")}
    (HERE / "RESULT.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf8", newline="\n")
