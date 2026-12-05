"""Offline planning review of the sealed 082 originals plus two read-only cold opens."""
import base64
from collections import Counter
from hashlib import file_digest, sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-M4-GUIDED-REFINE-082"
FORMAL = ROOT / "consumer/formal_001"
PREVIOUS = RUNS / "M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076"
GALLERY = RUNS / "M6-PLUGIN-MODEL-GUIDED-REFERENCE-077/gallery/GALLERY.json"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
SEAL = "cd95334427352629b5b538b6ad3ae93b6e328ae268651178f9503549c495c77a"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_m4_artec_surface_handoff"))
from check_receiver import first_hit


def read(path):
    return Path(path).read_bytes()


def record(path):
    return json.loads(read(path))


def digest(path):
    with Path(path).open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def verified(entry):
    path = Path(entry["path"])
    assert digest(path) == entry["sha256"] and path.stat().st_size == entry["bytes"], path
    return path


def jsonl(path):
    with path.open("rb") as stream:
        for line in stream:
            yield json.loads(line)


def check_custody():
    inventory = ROOT / "RAW_INVENTORY.json"
    assert digest(inventory) == SEAL
    items = record(inventory)
    paths = set()
    for item in items["files"]:
        path = verified(item)
        assert path.resolve() == (ROOT / item["relative"]).resolve()
        assert path.is_relative_to(ROOT) and path not in paths
        paths.add(path)
    assert len(paths) == items["entries"] and sum(p.stat().st_size for p in paths) == items["file_bytes"]
    directory = ROOT / "cleanup_082_receipts"
    receipt = record(directory / "CLEANUP_RESULT.json")
    removed = [row["file"] for row in jsonl(directory / "ACTUAL_DELETIONS.jsonl")]
    assert len({row["relative"] for row in removed}) == len(removed)
    for row in removed:
        path = (ROOT / row["relative"]).resolve()
        assert path.is_relative_to(ROOT) and not path.exists()
    assert len(removed) == receipt["counts"]["removed_files"]
    removed_bytes = sum(row["bytes"] for row in removed)
    assert removed_bytes == receipt["counts"]["removed_bytes"]
    images = [r for r in receipt["reopened"] + receipt["reopened_shared_read_only_links"]
              if Path(r["path"]).suffix.lower() == ".png"]
    for row in images:
        path = Path(row["path"])
        assert digest(path) == row["receipt"]["sha256"]
        with Image.open(path) as photo:
            photo.load()
    release = record(directory / "PLAN.json")["cleanup"]["resource_release"]
    assert not receipt["final_process_check"]["listeners"] and not receipt["final_process_check"]["processes"]
    return {"files": len(paths), "bytes": items["file_bytes"], "manifest_sha256": SEAL,
            "deleted_files": len(removed), "deleted_bytes": removed_bytes, "png_paths_decoded": len(images),
            "owned_ports_in_closure_receipt": release["ports"]}


def model_stream(slot):
    protocol = slot / "app_protocol"
    times = {v["offset"]: v["at_ns"] for v in jsonl(protocol / "RX_TIMES.jsonl")}
    frames = []
    with (protocol / "RX.jsonl").open("rb") as stream:
        while line := stream.readline():
            offset = stream.tell() - len(line)
            event = json.loads(line)
            if event.get("method") != "rawResponseItem/completed":
                continue
            params = event["params"]
            item = params["item"]
            blocks = item.get("content", []) if item["type"] == "message" else item.get("output", [])
            if not isinstance(blocks, list):
                continue
            hashes, words = [], []
            for block in blocks:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "input_image":
                    prefix, data = block["image_url"].split(",", 1)
                    assert prefix == "data:image/png;base64"
                    hashes.append(sha256(base64.b64decode(data, validate=True)).hexdigest())
                elif "text" in block:
                    words.append(block["text"])
            if words or hashes:
                frames.append({"offset": offset, "at_ns": times[offset], "turn": params["turnId"],
                               "role": item.get("role", item["type"]), "images": hashes,
                               "text": "\n".join(words)})
    return frames


def operations(slot):
    attempts = record(slot / "COMBINED_BUSINESS_ATTEMPTS.json")["attempts"]
    assert len(attempts) == len({a["execution_id"] for a in attempts}) <= 18
    result = []
    for a in attempts:
        provider = a["provider"]
        directory = slot / "service_wire" / str(provider["wrapper_pid"])
        def message(file):
            rows = [v for v in jsonl(directory / file) if str(v.get("id")) == str(provider["request_id"])]
            assert len(rows) == 1
            return rows[0]
        params = message("IN.jsonl")["params"]
        envelope = message("OUT.jsonl")["result"]
        meta = params["_meta"]
        assert meta["callId"] == a["execution_id"] and params["name"] == a["tool"]
        body = envelope.get("structuredContent") or json.loads(envelope["content"][0]["text"])
        args = params["arguments"]
        result.append({"op": args.get("op", params["name"]), "args": args, "body": body, "wire": envelope,
                       "turn": meta["x-codex-turn-metadata"]["turn_id"], "ledger": a})
    return result


def assess_photos(view, frames, commit, start):
    body = view["body"]
    ref = body["preview_ref"]
    assert view["args"]["preview_ref"] == commit["args"]["preview_ref"] == ref
    ordered = []
    rgb = {}
    for image in body["images"]:
        raw = view["wire"]["content"][image["content_index"]]
        data = base64.b64decode(raw["data"], validate=True)
        role, key = image["role"], image["sha256"]
        assert raw["type"] == "image" and sha256(data).hexdigest() == key and len(data) == image["bytes"]
        assert image["preview_ref"] == ref
        state = "base_geometry_sha256" if image["state"] == "before" else "evaluated_geometry_sha256"
        assert body[state] == image["evaluated_geometry_sha256"]
        with Image.open(BytesIO(data)) as photo:
            assert photo.size == (image["width"], image["height"]) == (1440, 1440)
            rgb[role] = np.asarray(photo.convert("RGB"), dtype=np.int16)
        ordered.append({"role": role, "index": image["content_index"], "sha256": key})
    arrival, = (row for row in frames if row["turn"] == view["turn"] and ref in row["text"]
                and row["images"] == [i["sha256"] for i in ordered])
    assert view["ledger"]["provider"]["wire_returned_ns"] <= arrival["at_ns"] < commit["ledger"]["first_app_ns"]
    manifest = {i["role"]: i for i in body["images"]}
    comparisons = {}
    for label in ("closeup", "portrait"):
        before, after = label + "_before", label + "_preview"
        assert manifest[before]["camera"] == manifest[after]["camera"]
        delta = np.abs(rgb[before] - rgb[after]).max(axis=-1)
        comparisons[label] = {"max_channel_change": int(delta.max()),
                              "pixels_changed": int(np.count_nonzero(delta)),
                              "pixels_changed_by_at_least_4": int(np.count_nonzero(delta >= 4))}
    explicit, = (f for f in frames if f["role"] == "assistant" and f["turn"] == view["turn"]
                 and arrival["at_ns"] <= f["at_ns"] <= commit["ledger"]["first_app_ns"]
                 and "保留" in f["text"] and "另存" in f["text"])
    secs = lambda n: round((n - start) / 1e9, 6)
    published = {f["role"]: f["path"] for f in body["originals_delivery"]["files"]}
    assert all(digest(path) == manifest[role]["sha256"] for role, path in published.items())
    return {"preview": ref, "body_base": body["base_geometry_sha256"], "body_preview": body["evaluated_geometry_sha256"],
            "execution": view["ledger"]["execution_id"], "rx_offset": arrival["offset"], "roles_in_model_order": ordered,
            "complete_pairs_at_s": secs(arrival["at_ns"]), "explicit_keep_at_s": secs(explicit["at_ns"]),
            "keep_text": explicit["text"], "commit_request_at_s": secs(commit["ledger"]["first_app_ns"]),
            "published_roles": list(published), "pixel_differences": comparisons}


def cold_read(slot):
    job_path = slot / "independent_082_native/JOB.json"
    source = verified(record(job_path)["source"])
    proc = subprocess.run([str(BLENDER), "--background", "--factory-startup", "--disable-autoexec",
                           str(source), "--python-exit-code", "1", "--python", str(HERE / "read_blend.py"),
                           "--", str(job_path)], capture_output=True, encoding="utf-8", errors="replace",
                          timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
    if proc.returncode:
        raise RuntimeError(proc.stdout[-1500:] + proc.stderr[-1000:])
    row, = [json.loads(line.removeprefix("082_NATIVE ")) for line in proc.stdout.splitlines()
            if line.startswith("082_NATIVE ")]
    with np.load(slot / "independent_082_native/NATIVE.npz", allow_pickle=False) as arrays:
        for name in arrays.files:
            assert sha256(arrays[name].tobytes()).hexdigest() == row["array_sha256"][name], name
    assert row["array_sha256"]["world_mm"] == row["array_sha256"]["restored_mm"]
    verified(record(job_path)["source"])
    return {**row, "file": str(source), "file_sha256": digest(source)}


def fraction_above(depths, threshold):
    """Area fraction above a linearly interpolated scalar threshold in one triangle."""
    low, mid, high = sorted(depths)
    if high <= threshold:
        return 0.
    if low >= threshold:
        return 1.
    if threshold >= mid:
        return (high-threshold)**2 / ((high-low)*(high-mid))
    return 1. - (threshold-low)**2 / ((high-low)*(mid-low))


def geometry(slot):
    fixed = record(PREVIOUS / "artec_input/INPUT.json")
    settings = fixed["expression_repair"]
    details = record(verified(fixed["input_details"]))
    with np.load(verified(details["real_arrays"])) as data:
        current, faces = data["current_mesh_xyz"] * 1000., data["current_faces"]
    with np.load(verified(settings["references"][0])) as data:
        healthy = data["world_mm"]
        assert np.array_equal(data["faces"], faces)
    with np.load(slot / "independent_082_native/NATIVE.npz") as data:
        trial = data["world_mm"]
        assert np.array_equal(data["zero_mm"], current) and np.array_equal(data["faces"], faces)
    bind = record(PREVIOUS / "p/c02/continuous/CURRENT_BIND.json")["value"]
    moved = np.any(trial != current, axis=1)
    injured = np.any(current != healthy, axis=1)
    allowed = np.isin(np.arange(len(current)), settings["licensed"])
    unmarked = ~np.isin(faces, bind["source_vertices"]).any(axis=1)
    patch = faces[unmarked & injured[faces].any(axis=1) & allowed[faces].all(axis=1)]
    a, b, c = np.moveaxis(healthy[patch], 1, 0)
    area = np.linalg.norm(np.cross(b-a, c-a), axis=1)/2
    scores = {}
    for label, coords in (("before", current), ("saved", trial)):
        heights = ((coords - healthy) @ settings["direction"])[patch]
        squared = (heights.sum(axis=1)**2 + np.square(heights).sum(axis=1))/12
        tol = fixed["metric"]["repeat_mm"]
        scores[label] = {"rms_mm": float(np.sqrt(np.average(squared, weights=area))),
                         "excess_inward_mm2": float(area @ [fraction_above(-h, tol) for h in heights]),
                         "excess_outward_mm2": float(area @ [fraction_above(h, tol) for h in heights])}
    protection = record(slot / "independent_082_native/ACTUAL_SCOPE_HARD_PROTECTION.json")["value"]
    distance = np.linalg.norm(trial-current, axis=1)
    return {"unmarked_faces": len(patch), "patch_area_mm2": float(area.sum()), **scores,
            "vertices_moved": int(moved.sum()), "total_displacement_mm": float(distance.sum()),
            "peak_mm": float(distance.max()), "healthy_within_license": int((allowed & ~injured).sum()),
            "healthy_moved": int((moved & ~injured & allowed).sum()), "off_scope_moved": int((moved & ~allowed).sum()),
            "protected_moved": {k: int(moved[rows].sum()) for k, rows in protection["hard_protected_vertices"].items()}}


def first_choices(text, slot_name):
    # Use the independent whole-scene ray calculation from the M4/M6 receipt on the Q1 words.
    source = record(GALLERY)["cases"]["artec"]["sources"]
    view = source["current"]["views"]["front"]
    if slot_name == "artec_A":
        assert "(1005, 580 px)" in text
        nominated = {"explicit_first": [1005, 580]}
    else:
        assert "390–590" in text and "320–710" in text and "(1000, 560 px)" in text
        nominated = {"first_box_midpoint": [490, 515], "explicit_second": [1000, 560]}
    with np.load(verified(source["current"]["native"])) as current, np.load(verified(source["historical"]["native"])) as old:
        assert np.array_equal(current["triangles"], old["triangles"])
        axis = record(PREVIOUS / "artec_input/INPUT.json")["expression_repair"]["direction"]
        results = {}
        for label, pixel in nominated.items():
            hit = first_hit(current, view, np.asarray(pixel))
            idx = current["triangles"][hit["triangle"]]
            diff = (current["world"][idx] - old["world"][idx]) * 1000.
            results[label] = {"pixel": pixel, "triangle": hit["triangle"],
                              "signed_current_minus_old_mm": float(hit["barycentric"] @ (diff @ axis)),
                              "changed_corners": int(np.any(diff != 0, axis=1).sum())}
    return results


def replay_boxes():
    # Keep the original raster, pixel inclusion rule and boundary treatment of the frozen scorer.
    implementation = HERE.parents[3] / "m6-model-selection/hefe"
    sys.path.insert(0, str(implementation / "verification/m6_plugin_m4_guided_refine_082/scoring"))
    from nomination082 import Nomination
    scorer = Nomination()
    view = record(GALLERY)["cases"]["artec"]["sources"]["current"]["views"]["front"]
    return {label: scorer.box(view["image_ref"], box) for label, box in
            (("artec_A", [975, 535, 1035, 625]), ("artec_B", [390, 320, 590, 710]))}


def engineering_handoff():
    evidence = record(ROOT / "ENGINEERING.json")["independent_rendered_point_proof"]
    job = record(ROOT / "engineering/b02/B_artec/RESULT.json")["engineering"]
    cameras = evidence["native_camera_and_png"]
    for entry in cameras.values():
        png = read(verified(entry["file"]))
        # The source camera receipt and the actual PNG must occur in the same ordinary response.
        matched = False
        for event in jsonl(verified(entry["wire"])):
            parts = event.get("result", {}).get("content", [])
            if any(entry["frame"]["image_ref"] in p.get("text", "") for p in parts):
                matched = any(p["type"] == "image" and base64.b64decode(p["data"]) == png for p in parts)
                if matched:
                    break
        assert matched, entry["wire"]
    source = record(GALLERY)["cases"]["artec"]["sources"]["current"]
    checked = {}
    with np.load(verified(source["native"])) as data:
        for label, row in job["handoff"].items():
            pick = row["m4_native_receipt"]
            rx = cameras["oblique" if label == "OBLIQUE" else "front"]
            assert pick["frame"]["image_sha256"] == rx["file"]["sha256"]
            camera = rx["camera"]
            size = np.array(camera["size_px"])
            projection = np.array(camera["projection_matrix"])
            view = {"world_camera": np.linalg.inv(camera["view_matrix"]).tolist(),
                    "scale": 2/projection[0, 0], "full_resolution": size}
            # The slanted camera has a principal point offset; retain it at the actual pixel center.
            xy = np.array([pick["pixel"]["column"]+.5, pick["pixel"]["row"]+.5])
            xy -= projection[:2, 3] * size * [.5, -.5]
            m4_hit = first_hit(data, view, xy)
            m6_xy = row["reprojection"]["runtime_m6_current_address"]["pixel"]
            m6_hit = first_hit(data, source["views"]["front"], np.array(m6_xy))
            face = row["point"]["face"]
            assert m4_hit["triangle"] == m6_hit["triangle"] == face
            assert data["triangles"][face].tolist() == row["point"]["ordered_vertices"]
            error = float(np.linalg.norm(np.asarray(m4_hit["world_m"]) - m6_hit["world_m"])*1000)
            assert error < .002
            checked[label] = {"face": face, "m4_pixel_row_column": [pick["pixel"]["row"], pick["pixel"]["column"]],
                              "m6_pixel_xy": m6_xy, "world_distance_mm_two_rays": error}
    assert job["protected"]["geometry_edit_authorized"] is False
    assert all(c["no_write"] for c in job["document_and_mutation_controls"].values())
    return checked


def formal(slot_name):
    slot = FORMAL / slot_name
    ops, frames = operations(slot), model_stream(slot)
    turns = [record(slot / f"turn_{i}/TURN.json") for i in (1, 2)]
    ids = [t["turn_id"] for t in turns]
    start = turns[0]["posted_ns"]
    counts = Counter(op["turn"] for op in ops)
    assert not (counts.keys() - set(ids))
    totals = turns[1]["token_usage"][-1]["tokenUsage"]["total"]
    report = {"tools_available": list(record(slot / "VISIBLE_CATALOG.json")),
              "calls_per_turn": [counts[turn_id] for turn_id in ids],
              "by_service": dict(Counter(o["ledger"]["provider"]["namespace"] for o in ops)),
              "turn_status": [turn["status"] for turn in turns],
              "wall_s": record(slot / "RESULT.json")["wall_ns"]/1e9,
              "tokens_latest": {k: totals[k] for k in ("inputTokens", "cachedInputTokens", "outputTokens")}}
    if slot_name == "wind_readonly":
        abstentions = [o for o in ops if o["body"].get("status") == "regional_reference_compared"]
        assert len(abstentions) == 2
        for o in abstentions:
            body = o["body"]
            assert body["writes"] == 0 and body["repair_direction"]["status"] == "unknown"
            matches = body["target"]["coverage"]["paired_same_material_location"]
            assert matches == 0 and body["target"]["coverage"]["attempted"] == 81
            assert any(body["repair_direction"]["reason"] in f["text"] for f in frames)
        final = (slot / "turn_2/FINAL.txt").read_text("utf8")
        assert "0/81" in final and "现有资料足以定出“修整方向”" in final
        originals = [Path(path.lstrip("/")) for path in re.findall(r"\]\(<?(/?D:/[^)>]+\.png)>?\)", final)]
        assert len(originals) == 2
        for path in originals:
            assert any(digest(path) in f["images"] for f in frames)
        native = record(slot / "RESULT.json")
        assert native["native_before"] == native["native_after"]
        return {**report, "paired": [0, 81], "direction_from_service": "unknown", "native_state_equal": True,
                "unsupported_direction_in_final": True, "openable_model_originals": [str(p) for p in originals]}
    first_image, = [f for f in frames if f["role"] == "user" and f["turn"] == ids[0] and f["images"]]
    assert first_image["images"] == [record(GALLERY)["cases"]["artec"]["sources"]["current"]["views"]["front"]["file"]["sha256"]]
    assert not counts[ids[0]]
    def successful(op, status):
        row, = [o for o in ops if o["op"] == op and o["body"].get("status") == status]
        return row
    view = successful("view_preview", "preview_view")
    commit = successful("commit", "saved")
    bound = successful("bind", "bound")
    source = successful("diagnose_coarse_eye", "source_identified")
    assert bound["body"]["source_triangle"] == source["body"]["source_triangle"] == 73242
    review, = [o for o in ops if o["op"] == "review"]
    checks = review["body"]["checks"]
    assert checks["status"] == "pass" and review["body"]["preview_ref"] == view["body"]["preview_ref"]
    contact = checks["contact_and_face_orientation"]
    assert contact["flips"]["fail_count"] == 0 and contact["contacts"]["status"] == "pass"
    cold = cold_read(slot)
    assert cold["file_sha256"] == commit["body"]["saved_sha256"]
    final_path = slot / "turn_2/FINAL.txt"
    delivered = (final_path.is_file() and cold["file"].replace("\\", "/") in final_path.read_text("utf8"))
    # A's later verify_delivery also repeats the saved file identity. Timestamp the original reply.
    receipt = next(f for f in frames if f["role"] == "custom_tool_call_output" and f["turn"] == commit["turn"]
                   and f["at_ns"] >= commit["ledger"]["provider"]["wire_returned_ns"]
                   and commit["body"]["saved_sha256"] in f["text"] and '"status": "saved"' in f["text"]
                   and commit["body"]["operation_id"] in f["text"])
    assess = next(o for o in ops if o["op"] == "assess_eye_damage")
    reviewed = assess_photos(view, frames, commit, start)
    report.update({"first_user_photo_sha256": first_image["images"][0],
                   "first_nominations": first_choices((slot / "turn_1/FINAL.txt").read_text("utf8"), slot_name),
                   "plugin_suggested_triangle": source["body"]["source_triangle"],
                   "actually_bound_triangle": bound["body"]["source_triangle"], "assessed_strength": assess["body"]["strength"],
                   "plugin_suggested_input_pixel": source["body"]["source_pixel"], "final_includes_blend_link": delivered,
                   "photos": reviewed, "save_receipt_before_deadline_s": (turns[1]["budget_deadline_ns"]-receipt["at_ns"])/1e9,
                   "ordinary_verify_requests": sum(o["op"] == "verify_delivery" for o in ops),
                   "cold": cold, "geometry": geometry(slot), "no_new_penetrations": contact["contacts"]["new_penetration_count"] == 0,
                   "checked_faces": contact["flips"]["checked"], "fixed_position_normals_changed": checks["unchanged_position_changed_corner_normals"],
                   "fixed_position_normals_max_degrees": checks["max_evaluated_normal_delta_deg_on_fixed_positions"]})
    return report


if __name__ == "__main__":
    custody = check_custody()
    slots = {s: formal(s) for s in ("artec_A", "artec_B", "wind_readonly")}
    a, b = slots["artec_A"], slots["artec_B"]
    assert a["cold"]["array_sha256"] == b["cold"]["array_sha256"] and a["geometry"] == b["geometry"]
    assert a["photos"]["roles_in_model_order"] == b["photos"]["roles_in_model_order"]
    qualified = record(ROOT / "consumer/auxiliary_001/QUALIFIED_RECOVERED.json")
    m4_hash = qualified["actual_m4_model_image"][0]["sha256"]
    qualification_frames = model_stream(ROOT / "consumer/auxiliary_001/artec_B")
    assert any(m4_hash in f["images"] for f in qualification_frames)
    result = {"cycle": ROOT.name, "custody": custody, "formal": slots, "first_question_box_replay": replay_boxes(),
              "engineering_point_receipts": engineering_handoff(),
              "auxiliary_m4_model_input_png": m4_hash}
    output = Path(sys.argv[1]) if len(sys.argv) == 2 else HERE / "RESULT.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n")
