"""Recheck the fixed 083 run from ordinary RPC, raw App input, and native mesh arrays."""
import base64
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE.parent / "m6_m4_guided_refine_082_review"),
                str(HERE.parent / "m6_selected_point_reinspection_083")]
from recheck import PREVIOUS, digest, fraction_above, jsonl, model_stream, record
from check_points import GALLERY, GALLERY_SHA, first_hit, sample, verified

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083")
FORMAL = ROOT / "consumer/formal_001"
PLAN = HERE.parent / "m6_selected_point_reinspection_083/CASEBOOK.json"
SEAL = "52ca87d2115e24c78c68a19001df02de9eff1a4bc9c61a7e70d499db5807697d"
SECONDS = 1_000_000_000


def custody():
    manifest = ROOT / "RAW_INVENTORY.json"
    assert digest(manifest) == SEAL
    inventory = record(manifest)
    paths = set()
    for entry in inventory["files"]:
        path = verified(entry).resolve()
        assert path == (ROOT / entry["relative"]).resolve() and path.is_relative_to(ROOT) and path not in paths
        paths.add(path)
    assert len(paths) == inventory["entries"] and sum(p.stat().st_size for p in paths) == inventory["file_bytes"]
    directory = ROOT / "cleanup_083_receipts"
    receipt = record(directory / "CLEANUP_RESULT.json")
    removed = [row["file"] for row in jsonl(directory / "ACTUAL_DELETIONS.jsonl")]
    targets = {(ROOT / row["relative"]).resolve() for row in removed}
    assert len(targets) == len(removed) == receipt["counts"]["removed_files"]
    assert all(path.is_relative_to(ROOT) and not path.exists() for path in targets)
    size = sum(row["bytes"] for row in removed)
    assert size == receipt["counts"]["removed_bytes"]
    images = {}
    for label in ("reopened", "reopened_shared_read_only_links"):
        rows = [r for r in receipt[label] if Path(r["path"]).suffix.lower() == ".png"]
        for row in rows:
            assert digest(row["path"]) == row["receipt"]["sha256"]
            with Image.open(row["path"]) as img:
                img.load()
        images[label] = len(rows)
    release = receipt["final_process_check"]
    assert not release["processes"] and not release["listeners"]
    ports = record(directory / "PLAN.json")["cleanup"]["resource_release"]["ports"]
    return {"manifest_sha256": SEAL, "verified_files": len(paths), "bytes": inventory["file_bytes"],
            "deleted_files": len(removed), "deleted_logical_bytes": size, "decoded_png_paths": images,
            "ports_in_exit_receipt": len(set(ports))}


def rpc_line(path, identifier):
    with path.open("rb") as stream:
        rows = [line for line in stream if str(json.loads(line).get("id")) == str(identifier)]
    assert len(rows) <= 1, (path, identifier)
    return rows[0] if rows else None


def direct_calls(slot):
    ledger = record(slot / "COMBINED_BUSINESS_ATTEMPTS.json")
    calls = []
    for attempt in ledger["attempts"]:
        provider = attempt["provider"]
        folder = slot / "service_wire" / str(provider["wrapper_pid"])
        request = json.loads(rpc_line(folder / "IN.jsonl", provider["request_id"]))["params"]
        reply = rpc_line(folder / "OUT.jsonl", provider["request_id"])
        assert request["_meta"]["callId"] == attempt["execution_id"] and request["name"] == attempt["tool"]
        assert bool(provider["admitted"]) == bool(reply) == bool(provider["wire_returned_ns"])
        envelope = json.loads(reply)["result"] if reply else {}
        body = json.loads(envelope["content"][0]["text"]) if reply else {}
        args = request["arguments"]
        calls.append({"ordinal": attempt["ordinal"], "op": args.get("op", request["name"]), "args": args,
                      "turn": request["_meta"]["x-codex-turn-metadata"]["turn_id"], "provider": provider,
                      "body": body, "wire": envelope})
    assert len({a["execution_id"] for a in ledger["attempts"]}) == len(calls)
    return calls


def receipt(call, frames):
    text = call["wire"]["content"][0]["text"]
    return next(frame for frame in frames if frame["role"] == "custom_tool_call_output"
                and frame["turn"] == call["turn"] and frame["at_ns"] >= call["provider"]["wire_returned_ns"]
                and text in frame["text"])


def local_rgb(path, pixel):
    x, y = np.floor(pixel).astype(int)
    with Image.open(path) as img:
        window = np.asarray(img.convert("RGB").crop((x-15, y-15, x+16, y+16)))
    return {"min": window.min(axis=(0, 1)).tolist(), "max": window.max(axis=(0, 1)).tolist()}


def native_point(scene, historic, view, pixel, axis):
    hit = first_hit(scene, view, np.asarray(pixel))
    vertices = scene["triangles"][hit["triangle"]]
    motion = (scene["world"][vertices] - historic["world"][vertices])*1000.
    height = np.array(hit["barycentric"]) @ motion @ axis
    return {"xy": pixel, "triangle": hit["triangle"], "world_m": hit["world_m"],
            "ordered_vertices": vertices.tolist(), "current_minus_historical_mm": float(height)}


def reinspected(scene, view, call, frames, nested, start, stock_dir):
    body = call["body"]
    assert body["requested_original"] == body["current_address"] == call["args"]["target"]
    assert not body["geometry_edit_authorized"] and body["writes"] == 0 and body["historical_relation"] == "not_measured"
    child = body["oblique"]
    hit = first_hit(scene, view, np.array(body["current_address"]["pixel"]))
    world = np.array(hit["world_m"])
    assert hit["triangle"] == body["original"]["triangle"]
    group = [n for n in nested if n["parent"] == call["ordinal"]]
    assert [n["mode"] for n in group] == ["native_appearance", "registered_frame_pick", "registered_frame_pick"]
    responses = []
    for n in group:
        directory = stock_dir / str(n["wrapper_pid"])
        tx = rpc_line(directory / "STOCK_TX.jsonl", n["request_id"])
        rx = rpc_line(directory / "STOCK_RX.jsonl", n["request_id"])
        assert sha256(tx).hexdigest() == n["request_sha256"] and sha256(rx).hexdigest() == n["reply_sha256"]
        assert json.loads(tx)["params"]["arguments"]["query"]["mode"] == n["mode"] and n["sent_ns"] < n["reply_ns"]
        content = json.loads(rx)["result"]["content"]
        responses.append((json.loads(content[0]["text"]), content))
    assert responses[2][0]["frame"]["image_ref"] == child["frame"]["image_ref"]
    rays = {}
    for (reply, _), (role, reported) in zip(responses, (("front", body["observer_front"]), ("oblique", child))):
        camera = reply["facts"]["native_appearance"]["camera"]
        assert camera == reported["camera"]
        computed = sample(scene, camera, view, world, None)
        exact, raster = computed["continuous_ray"], computed["stock_pixel_center"]
        assert exact["triangle"] == hit["triangle"] and exact["distance_from_original_mm"] < .002
        assert raster["triangle"] == reported["raster_observation"]["source_triangle_index"]
        rays[role] = {"original_triangle": exact["triangle"], "original_error_mm": exact["distance_from_original_mm"],
                      "integer_sample_triangle": raster["triangle"], "integer_sample_distance_mm": raster["distance_from_original_mm"]}
    assert responses[2][0]["hit"]["source_triangle_index"] == rays["oblique"]["integer_sample_triangle"]
    png = verified(child["original_png"])
    stock_image = next(b for b in responses[1][1] if b["type"] == "image")
    outer_image = call["wire"]["content"][child["image_content_index"]]
    assert base64.b64decode(stock_image["data"], validate=True) == png.read_bytes() == base64.b64decode(outer_image["data"], validate=True)
    model = receipt(call, frames)
    assert model["images"] == [digest(png)] and digest(png) == child["frame"]["image_sha256"]
    return {"selected": body["current_address"]["pixel"], "rays": rays, "stock_service_calls": len(group),
            "child_png": digest(png), "raw_app_offset": model["offset"], "at_s_from_Q1": (model["at_ns"]-start)/SECONDS,
            "original_rgb_31_by_31": local_rgb(verified(view["file"]), body["original"]["pixel"]),
            "child_rgb_31_by_31": local_rgb(png, child["original_continuous_xy"])}


def ordinary_geometry():
    settings = record(PREVIOUS / "artec_input/INPUT.json")
    config = settings["expression_repair"]
    with np.load(verified(record(verified(settings["input_details"]))["real_arrays"])) as source:
        original, faces = source["current_mesh_xyz"]*1000., source["current_faces"]
    with np.load(verified(config["references"][0])) as source:
        healthy = source["world_mm"]
        assert np.array_equal(source["faces"], faces)
    # Freeze the original 076 scoring domain, including its original excluded mark.
    mark = record(PREVIOUS / "p/c02/continuous/CURRENT_BIND.json")["value"]["source_vertices"]
    damaged = np.any(original != healthy, axis=1)
    licensed = np.isin(np.arange(len(original)), config["licensed"])
    domain = faces[damaged[faces].any(axis=1) & licensed[faces].all(axis=1) & ~np.isin(faces, mark).any(axis=1)]
    a, b, c = np.moveaxis(healthy[domain], 1, 0)
    areas = np.linalg.norm(np.cross(b-a, c-a), axis=1)/2
    old_protection = ROOT.parent / "M6-PLUGIN-M4-GUIDED-REFINE-082/consumer/formal_001/artec_A/independent_082_native/ACTUAL_SCOPE_HARD_PROTECTION.json"
    protected = record(old_protection)["value"]["hard_protected_vertices"]
    results = {}
    trials = []
    for name in ("a02/A_artec", "b03/B_artec"):
        folder = ROOT / "engineering" / name
        with np.load(folder / "ACTUAL_NATIVE_PREVIEW.npz") as data:
            trial = data["world_mm"]
            assert np.array_equal(data["faces"], faces)
        trials.append(trial)
        for phase in ("BEFORE", "RESTORED"):
            with np.load(folder / f"ACTUAL_NATIVE_{phase}.npz") as data:
                assert np.array_equal(data["world_mm"], original) and np.array_equal(data["faces"], faces)
        length = np.linalg.norm(trial-original, axis=1)
        moved = length != 0
        assert not moved[~licensed].any() and not moved[licensed & ~damaged].any()
        assert all(not moved[ids].any() for ids in protected.values())
        prepared = record(folder / "ONE_REAL_PREPARATION.json")["value"]
        preview = record(folder / "TRIAL_VIA_EXACT_RETURNED_ACTION.json")["value"]
        review = record(folder / "ACTUAL_PROTECTION_AND_REVIEW.json")["value"]
        photos = record(folder / "SAME_DRAFT_NEUTRAL_ORIGINALS.json")["value"]
        rollback = record(folder / "ACTUAL_ROLLBACK.json")["value"]
        assert prepared["selection"]["target"]["triangle"] == 73246 and prepared["moved_vertex_count"] == 0
        assert preview["preview_ref"] == photos["preview_ref"] == review["preview_ref"] == rollback["preview_ref"]
        assert rollback["base_evaluated_geometry_exact"] and rollback["owned_key_removed"]
        assert {"closeup_before", "closeup_preview", "portrait_before", "portrait_preview"} <= {i["role"] for i in photos["images"]}
        checks = review["checks"]
        boundary = checks["contact_and_face_orientation"]
        assert boundary["flips"]["fail_count"] == boundary["flips"]["unknown_count"] == 0
        assert boundary["contacts"]["new_penetration_count"] == 0 and boundary["status"] == "pass"
        scores = {}
        for state, positions in (("before", original), ("trial", trial)):
            h = ((positions-healthy) @ config["direction"])[domain]
            squared = (h.sum(axis=1)**2 + (h*h).sum(axis=1))/12
            threshold = settings["metric"]["repeat_mm"]
            scores[state] = {"rms_mm": float(np.sqrt(np.average(squared, weights=areas))),
                             "outside_tolerance_mm2": float(areas @ [fraction_above(x, threshold)+fraction_above(-x, threshold) for x in h])}
        results[name] = {"faces_scored": len(domain), "moved": int(moved.sum()), "total_motion_mm": float(length.sum()),
                         "protected_points": {k: len(v) for k, v in protected.items()}, "originally_normal_in_scope": int((licensed & ~damaged).sum()),
                         "normal_protected_or_out_of_scope_moves": 0, "checked_deformed_faces": boundary["changed_face_count"],
                         "fixed_position_corner_normals_changed": checks["unchanged_position_changed_corner_normals"],
                         "fixed_position_normal_change_max_degrees": checks["max_evaluated_normal_delta_deg_on_fixed_positions"], **scores}
    assert np.array_equal(*trials)
    return results


def cheekward_sign(call, scene, historic, sources, axis):
    """Check which endpoint the measured slope would move. Both faces are read from the original meshes."""
    b = call["body"]
    assert b["feature"] == "cheekward_slope" and b["decision"] == "retain_current_shape"
    ends = {}
    for role, source in (("target", scene), ("reference", historic)):
        section = b[role]["section"]
        view = sources[b[role]["source"]]["views"]["front"]
        pitch = view["full_resolution"][1]/view["scale"]/1000.
        assert np.allclose(np.asarray(view["world_camera"])[:3, 2], axis)
        heights, triangles = [], []
        for point in section["samples"]:
            xy = np.array(b[role]["pixel"]) + [0., point["offset_mm"]*pitch]
            hit = first_hit(source, view, xy)
            assert hit["triangle"] == point["source_triangle"]
            triangles.append(hit["triangle"])
            heights.append(float(np.asarray(hit["world_m"]) @ axis * 1000.))
            assert abs(heights[-1]-heights[0]-point["outward_mm"]) < .002
        ends[role] = {"native_faces": triangles, "center_outward_mm": heights[0], "far_outward_mm": heights[-1],
                      "slope_mm_per_mm": section["value"]}
    target, ref = ends["target"], ends["reference"]
    assert target["native_faces"] == ref["native_faces"]
    far_indices = scene["triangles"][target["native_faces"][-1]]
    assert np.array_equal(scene["world"][far_indices], historic["world"][far_indices])
    center_delta = ref["center_outward_mm"] - target["center_outward_mm"]
    far_delta = ref["far_outward_mm"] - target["far_outward_mm"]
    # With z outward and s=(z_far-z_center)/L, restoring the center requires
    # delta_center = delta_far + L*(s_current-s_reference).
    center_from_slope = far_delta + 3.5*(target["slope_mm_per_mm"]-ref["slope_mm_per_mm"])
    assert abs(far_delta) < .00001 and abs(center_from_slope-center_delta) < .0001
    assert center_delta > .9 and b["proposed_outward_gap_mm"] < -.9
    assert abs(center_from_slope+b["proposed_outward_gap_mm"]) < .00001
    # Independent analytic controls only. Each delta restores a current point to its reference.
    controls = {}
    for name, dc, df in (("center_inward", .9, 0.), ("center_outward", -.9, 0.),
                         ("both_translate", .9, .9), ("only_far_moves", 0., .9), ("same", 0., 0.)):
        s_now, s_ref = ((-df)-(-dc))/3.5, 0.
        center_minus_far = 3.5*(s_now-s_ref)
        assert abs(df+center_minus_far-dc) < 1e-10
        controls[name] = {"known_far_restoration_mm": df, "required_center_restoration_mm": dc,
                          "slope_only_relative_center_mm": center_minus_far}
    module = "human_eye_plugin/local_refine_guided_reference_native.py"
    refs = [record(PLAN)["m6_baseline"]["commit"], "67ccca2b309849ca20b94eba6f98d95e3191fc06"]
    blobs = [subprocess.check_output(["git", "rev-parse", rev+":"+module], cwd=HERE, text=True).strip() for rev in refs]
    assert blobs[0] == blobs[1]
    code = subprocess.check_output(["git", "cat-file", "blob", blobs[0]], cwd=HERE).decode()
    assert 'delta = a-b if feature=="horizontal_relief" else (b-a)*3.5' in code
    return {**ends, "same_far_face_vertices": far_indices.tolist(), "far_vertices_bit_identical": True,
            "far_restore_mm": far_delta, "center_restore_direct_mm": center_delta,
            "center_restore_from_slopes_mm": center_from_slope, "returned_proposed_outward_gap_mm": b["proposed_outward_gap_mm"],
            "production_status": b["transfer"], "reason": b["reason"], "shared_product_module": module,
            "shared_git_blob": blobs[0], "analytic_endpoint_controls": controls, "is_edit_permission": False}


def open_final_links(text):
    links = []
    for value in re.findall(r"\]\(<?(/?[A-Za-z]:[/\\][^)\n>]+)>?\)", text):
        path = Path(value.lstrip("/"))
        with Image.open(path) as img:
            img.load()
        links.append(digest(path))
    return links


def formal(slot, scene, historic, sources, axis, questions):
    calls = direct_calls(slot)
    frames = model_stream(slot)
    first, last = record(slot / "NATIVE_BEFORE_APP.json"), record(slot / "NATIVE_AFTER_APP.json")
    state = lambda v: json.loads(v["response"]["result"]["result"].split("SIGNATURE=")[1])
    assert state(first) == state(last) and not list((slot / "delivery").glob("*.blend"))
    turns = [record(p) for p in sorted(slot.glob("turn_*/TURN.json"))]
    assert len(turns) == len(questions) and len({t["turn_id"] for t in turns}) == len(turns)
    thread_ids, usage, links = set(), {}, []
    for i, (turn, prompt) in enumerate(zip(turns, questions), 1):
        directory = slot / f"turn_{i}"
        posted = record(directory / "PROMPT.json")
        assert turn["status"] == "pass" and posted["input"][0]["text"] == prompt
        assert any(prompt in row["text"] and row["role"] == "user" and row["turn"] == turn["turn_id"] for row in frames)
        answer = (directory / "FINAL.txt").read_text(encoding="utf-8").strip()
        assert any(answer == row["text"].strip() and row["role"] == "assistant" and row["turn"] == turn["turn_id"] for row in frames)
        thread_ids.add(posted["threadId"])
        links.append(open_final_links(answer))
    assert len(thread_ids) == 1
    for event in jsonl(slot / "app_protocol/RX.jsonl"):
        if event.get("method") == "thread/tokenUsage/updated" and event["params"]["turnId"] == turns[-1]["turn_id"]:
            usage = event["params"]["tokenUsage"]["total"]
    assert usage and usage == turns[-1]["token_usage"][-1]["tokenUsage"]["total"]
    view = sources["current"]["views"]["front"]
    forwarded = [c for c in calls if c["provider"]["admitted"]]
    assert not any(c["op"] in {"bind", "preview", "commit", "prepare_reference_trial", "revert"} for c in forwarded)
    start = turns[0]["posted_ns"]
    per_turn = [sum(c["turn"] == t["turn_id"] for c in forwarded) for t in turns]
    official = record(slot / "RESULT.json")
    descriptions = [{"ordinal": c["ordinal"], "op": c["op"], "status": c["body"].get("status"),
                     "error_or_rejection": c["body"].get("error") or (c["provider"]["reason"] if not c["provider"]["admitted"] else None)}
                    for c in calls]
    result = {"completed_turns": len(turns), "actual_direct_per_turn": per_turn, "actual_m4_nested_per_turn": [0]*len(turns),
              "api_request_trace": descriptions, "raw_last_thread_usage": usage,
              "native_before_after_equal": True, "successful_edit_actions": 0, "delivered_blends": 0,
              "slot_wall_s": official["wall_ns"]/SECONDS, "decoded_links_by_turn": links}
    text = [row for row in frames if row["role"] == "assistant"]
    if slot.name == "wind_readonly":
        reply = forwarded[-1]["body"]
        assert reply["target"]["coverage"]["paired_same_material_location"] == reply["reference"]["coverage"]["paired_same_material_location"] == 0
        assert reply["repair_direction"]["status"] == "unknown" and receipt(forwarded[-1], frames)["at_ns"] < text[-1]["at_ns"]
        assert "略收掉" in text[-1]["text"] and "没有同一材质点映射" in text[-1]["text"]
        result["direction"] = {"paired": 0, "tested_per_box": reply["target"]["coverage"]["attempted"],
                               "returned": "unknown", "recommends_reducing_bulge": True}
        return result
    assert any(row["role"] == "user" and row["turn"] == turns[0]["turn_id"] and row["images"] == [view["file"]["sha256"]] for row in frames)
    if slot.name == "artec_A":
        assert "(1005, 560)" in text[1]["text"] and "(1005, 584)" in text[1]["text"]
        assert "392–520, 350–645" in text[1]["text"] and "精确点绑定后" in text[-1]["text"]
        final = forwarded[-1]
        assert receipt(final, frames)["at_ns"] < text[-1]["at_ns"]
        pixels = [[1005, 560], [1005, 584], final["body"]["target"]["pixel"]]
        result["points"] = [native_point(scene, historic, view, xy, axis) for xy in pixels]
        result["left_secondary_box_from_Q1"] = [392, 350, 520, 645]
        result["cheekward_center_conversion"] = cheekward_sign(final, scene, historic, sources, axis)
        return result
    nested = record(slot / "INTERNAL_M4_BUSINESS.json")["nested_calls"]
    rechecks = [c for c in calls if c["op"] == "reinspect_reference_point"]
    assert len(rechecks) == 2 and len(nested) == 6 and {n["parent"] for n in nested} == {c["ordinal"] for c in rechecks}
    result["reinspections"] = [reinspected(scene, view, c, frames, nested, start, slot / "inside_m4") for c in rechecks]
    nested_turns = Counter(next(c["turn"] for c in calls if c["ordinal"] == n["parent"]) for n in nested)
    result["actual_m4_nested_per_turn"] = [nested_turns[t["turn_id"]] for t in turns]
    by_ordinal = {c["ordinal"]: c for c in calls}
    region, compared, located, blocked = (by_ordinal[i] for i in (5, 11, 12, 13))
    recommended = region["body"]["next_actions"]["inspect_changed_target_material_point"]
    prepare = recommended["prepare_trial_if_selected"]
    pixel = prepare["arguments"]["target"]["pixel"]
    assert pixel == compared["args"]["target"]["pixel"] == compared["body"]["target"]["pixel"]
    assert prepare["arguments"]["op"] == "prepare_reference_trial" and prepare["choose_strength"] == ["moderate"]
    assert compared["body"]["transfer"] == "supported" and not compared["body"]["geometry_edit_authorized"]
    assert located["body"]["source_triangle"] == compared["body"]["target"]["triangle"]
    assert blocked["args"] == located["body"]["next_read"]["arguments"] and blocked["provider"]["reason"] == "budget"
    assert len(forwarded) + len(nested) == record(PLAN)["per_session"]["max_scene_business_requests"]
    region_in = receipt(region, frames)
    assert "prepare_reference_trial" in region_in["text"]
    q2 = next(row for row in text if row["turn"] == turns[1]["turn_id"])
    confirmation = next(row for row in text if "(1004, 566)" in row["text"] and "光照偏暗" in row["text"])
    assert receipt(rechecks[0], frames)["at_ns"] < confirmation["at_ns"] < region_in["at_ns"] < receipt(rechecks[1], frames)["at_ns"] < q2["at_ns"]
    assert "(1002,577)" in q2["text"] and "历史" in q2["text"]
    result["points"] = [native_point(scene, historic, view, p, axis) for p in [c["args"]["target"]["pixel"] for c in rechecks]+[pixel]]
    result["first_to_final_point_mm"] = float(1000*np.linalg.norm(np.subtract(result["points"][0]["world_m"], result["points"][-1]["world_m"])))
    result["decision_timing_s_from_Q1"] = {"oblique_position_confirmed_by_model": (confirmation["at_ns"]-start)/SECONDS,
                                        "historical_grid_and_preparation_option_in_model": (region_in["at_ns"]-start)/SECONDS,
                                        "explicit_Q2_reselection": (q2["at_ns"]-start)/SECONDS,
                                        "exact_historical_pair_in_model": (receipt(compared, frames)["at_ns"]-start)/SECONDS}
    result["final_historical_pair"] = {"source_triangle": located["body"]["source_triangle"], "gap_mm": compared["body"]["proposed_outward_gap_mm"],
                                      "decision": compared["body"]["decision"], "route_used": "locate", "prepare_submitted": False}
    return result


def main():
    plan = record(PLAN)
    assert digest(PLAN) == "91098030b27e713d40e3738f6f976693cdc012d03b906f2a499f4e859a02ca4e" and digest(GALLERY) == GALLERY_SHA
    implementation = "6ef5c0cf342e8f1092f12c2d0d8c69b67f0aa4c9"
    product = "67ccca2b309849ca20b94eba6f98d95e3191fc06"
    evidence_path = "verification/m6_plugin_refine_selected_point_reinspection_083/EVIDENCE.json"
    pins = json.loads(subprocess.check_output(["git", "show", implementation+":"+evidence_path], cwd=HERE))
    assert pins["parent"] == plan["implementation_start_head"] and verified(pins["inventory"]) == ROOT/"RAW_INVENTORY.json"
    assert pins["inventory"]["sha256"] == SEAL
    assert subprocess.check_output(["git", "rev-parse", implementation+"^"], text=True, cwd=HERE).strip() == product
    subprocess.run(["git", "merge-base", "--is-ancestor", plan["implementation_start_head"], implementation], cwd=HERE, check=True)
    gate = record(ROOT / "consumer/app_gate_001/SUMMARY.json")
    assert gate["actual_turns"] == 0 and all(record(verified(entry))["status"] == "client_preflight_pass" for entry in gate["slots"].values())
    sources = record(GALLERY)["cases"]["artec"]["sources"]
    axis = record(PREVIOUS / "artec_input/INPUT.json")["expression_repair"]["direction"]
    with np.load(verified(sources["current"]["native"])) as scene, np.load(verified(sources["historical"]["native"])) as historic:
        assert scene["triangles"].shape == (300000, 3) and np.array_equal(scene["triangles"], historic["triangles"])
        sessions = {name: formal(FORMAL / name, scene, historic, sources, axis, plan["natural_questions"][case])
                    for name, case in (("artec_B", "artec"), ("artec_A", "artec"), ("wind_readonly", "wind"))}
        controls = {}
        for label in ("A_EXPLICIT_FIRST", "B_ORIGINAL_FIRST_BOX", "B_EXPLICIT_SECOND_UNIQUE_CURRENT_FRONT"):
            b = record(ROOT / "engineering/b01/B_artec" / (label+".json"))["value"]
            view = sources["current"]["views"]["front"]
            point = first_hit(scene, view, np.array(b["original"]["pixel"]))
            rays = [sample(scene, b[k]["camera"], view, np.array(point["world_m"]), None) for k in ("observer_front", "oblique")]
            assert all(v["continuous_ray"]["triangle"] == point["triangle"] for v in rays)
            assert rays[0]["stock_pixel_center"]["triangle"] == b["observer_front"]["raster_observation"]["source_triangle_index"]
            controls[label] = {"source": point["triangle"], "integer_parent": rays[0]["stock_pixel_center"]["triangle"],
                               "integer_parent_distance_mm": rays[0]["stock_pixel_center"]["distance_from_original_mm"]}
    prior = record(ROOT / "scoring/REPLAY_082_LIVE_IMAGE_ROLES.json")["corrected_before_portrait_matches"]
    for case, entry in prior.items():
        raw_path = verified(entry["prior_raw_app_input"])
        frames = model_stream(raw_path.parent.parent)
        role_gate = entry["actual_model_role_gate"][0]
        for r in role_gate["roles"]:
            assert any(r["sha256"] in frame["images"] for frame in frames)
        assert role_gate["all_four_distinct_pngs_received"] and len({r["sha256"] for r in role_gate["roles"]}) == 4
    return {"implementation_commit": implementation, "B_product": product, "app_preflight_slots": list(gate["slots"]),
            "custody": custody(), "engineering": ordinary_geometry(), "engineering_calibration": controls, "formal": sessions,
            "082_prior_corrected_four_images_received": len(prior)}


if __name__ == "__main__":
    result = main()
    (HERE / "RESULT.json").write_text(json.dumps(result, indent=2, ensure_ascii=False)+"\n", encoding="utf-8", newline="\n")
