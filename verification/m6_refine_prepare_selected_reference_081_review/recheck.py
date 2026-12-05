"""Independent readback of 081. Uses the pinned 080 mesh scorer and transport reader."""
import base64
import hashlib
import json
from collections import Counter
from pathlib import Path
import re
import runpy

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
PRIOR = runpy.run_path(str(HERE.parent / "m6_refine_concise_reference_review_080_review/recheck.py"))
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081")
FORMAL = ROOT / "consumer/formal_001"
ENGINEERING = ROOT / "engineering"
read, sha, checked = (PRIOR[key] for key in ("read", "sha", "checked"))
capture, wire, wire_dict = (PRIOR[key] for key in ("capture", "wire", "wire_dict"))


def records(path):
    with path.open("rb") as stream:
        yield from map(json.loads, stream)


def storage():
    index = ROOT / "RAW_INVENTORY.json"
    assert sha(index) == "1173d7b111281e25c7b3ee91300df5491877195f9807d319344531b20112b0c4"
    inventory = read(index)
    paths = set()
    for entry in inventory["files"]:
        path = checked(entry)
        assert path == ROOT / entry["relative"] and path not in paths
        paths.add(path)
    assert len(paths) == inventory["entries"] == 1244
    assert sum(p.stat().st_size for p in paths) == inventory["file_bytes"]
    folder = ROOT / "cleanup_081_receipts"
    summary = capture(folder, "CLEANUP_RESULT")
    deleted = [row["file"] for row in records(folder / "ACTUAL_DELETIONS.jsonl")]
    absent = {(ROOT / row["relative"]).resolve() for row in deleted}
    assert all(p.is_relative_to(ROOT) and not p.exists() for p in absent)
    counts = summary["counts"]
    assert len(absent) == len(deleted) == counts["removed_files"] == counts["before"]["files"] - counts["after"]["files"]
    assert sum(row["bytes"] for row in deleted) == counts["removed_bytes"] == counts["before"]["bytes"] - counts["after"]["bytes"]
    images = Counter()
    cold = []
    for group in ("reopened", "reopened_shared_read_only_links"):
        for item in summary[group]:
            path = Path(item["path"])
            assert sha(path) == item["receipt"]["sha256"]
            if path.suffix == ".png":
                with Image.open(path) as image:
                    image.load()
                    assert list(image.size) == item["dimensions"]
                images[group] += 1
            else:
                assert path.suffix == ".blend" and item["code"] == 0 and Path(item["result"]["source"]) == path
                assert sha(ROOT / item["log"]["relative"]) == item["log"]["sha256"]
                cold.append({"pid": item["new_pid"], "path": item["receipt"]["relative"], "sha256": sha(path)})
    closed = summary["final_process_check"]
    ports = capture(folder, "PLAN")["cleanup"]["resource_release"]["ports"]
    assert not closed["listeners"] and not closed["processes"] and len(set(ports)) == 15
    return {"inventory_sha256": sha(index), "retained": len(paths), "retained_bytes": inventory["file_bytes"],
            "confirmed_absent": len(absent), "removed_bytes": counts["removed_bytes"], "decoded_png": dict(images),
            "cold_open": cold, "private_ports_at_close": len(set(ports))}


def engineering():
    legacy = sorted((ENGINEERING / "a01/A_artec").glob("LEGACY_0*.json"))
    stages = [read(f) for f in legacy]
    assert len(stages) == 6 and all(not r["is_error"] for r in stages)
    result = {"old_six_seconds": round(sum(r["wall_ns"] for r in stages) / 1e9, 3),
              "old_six_text_bytes": sum(r["text_utf8_bytes"] for r in stages), "prepared": {}}
    previous = PRIOR["FINAL"] / "B_artec"
    meshes = {}
    for phase in ("BEFORE", "PREVIEW"):
        with np.load(previous / f"ACTUAL_NATIVE_{phase}.npz", allow_pickle=False) as data:
            meshes[phase] = data["world_mm"]
            faces = data["faces"]
    for name in ("B_artec", "B_save"):
        folder = ENGINEERING / "b02" / name
        prep = capture(folder, "ONE_REAL_PREPARATION")
        trial = capture(folder, "TRIAL_VIA_EXACT_RETURNED_ACTION")
        pics = capture(folder, "SAME_DRAFT_NEUTRAL_ORIGINALS")
        review = capture(folder, "ACTUAL_PROTECTION_AND_REVIEW")["value"]
        value = prep["value"]
        assert value["status"] == "prepared" and not value["geometry_moved_this_request"]
        assert value["moved_vertex_count"] == value["writes"] == prep["image_count"] == 0
        assert value["trial_attempts_remaining"] == 1 and value["active_preview_ref"] is None
        unchanged = [capture(folder, key)["response"]["result"]["result"] for key in
                     ("SOURCE_BEFORE", "PREPARATION_HAS_ZERO_NATIVE_MOVEMENT")]
        assert unchanged[0] == unchanged[1]
        assert value["next_actions"]["preview"]["arguments"] == trial["request"]
        assert trial["value"]["preview_ref"] == pics["request"]["preview_ref"] == review["preview_ref"]
        assert review["checks"]["status"] == "pass" and pics["image_count"] == 8
        checks = review["checks"]
        assert checks["outside_support_changes"] == 0 and not any(checks["hard_position_changes"].values())
        contact = checks["contact_and_face_orientation"]
        assert contact["contacts"]["completed"] and not any(contact["contacts"][key] for key in
                   ("new_penetration_count", "new_boundary_touch_count", "unknown_pair_count"))
        assert contact["flips"]["fail_count"] == contact["flips"]["unknown_count"] == 0
        for phase, expected in meshes.items():
            with np.load(folder / f"ACTUAL_NATIVE_{phase}.npz", allow_pickle=False) as data:
                assert np.array_equal(data["faces"], faces) and np.array_equal(data["world_mm"], expected)
        result["prepared"][name] = {"seconds": round(prep["wall_ns"] / 1e9, 3),
                                    "text_bytes": prep["text_utf8_bytes"], "attempts_remaining_before_trial": 1,
                                    "same_draft_images_returned": pics["image_count"]}
    revert = ENGINEERING / "b02/B_artec"
    with np.load(revert / "ACTUAL_NATIVE_RESTORED.npz", allow_pickle=False) as data:
        assert np.array_equal(meshes["BEFORE"], data["world_mm"]) and np.array_equal(faces, data["faces"])
    repeat = capture(revert, "RETRY_SAME_APPROVED_PREPARATION")
    first = capture(revert, "ONE_REAL_PREPARATION")
    assert repeat["request"] == first["request"] and repeat["value"]["preparation_reused"]
    assert repeat["value"]["next_actions"]["preview"] == first["value"]["next_actions"]["preview"]
    folder = ENGINEERING / "b02/B_save"
    cold = capture(folder / "native_evaluation", "NATIVE")
    saved = capture(folder, "ACTUAL_SELECT_AND_SAVE")["value"]
    assert saved["saved_host_pid"] != cold["pid"] and sha(checked(cold["source"])) == saved["saved_sha256"]
    assert capture(folder, "VERIFY_DELIVERY")["value"]["verified"] and cold["keys"]["toggle_restored_exact"]
    with np.load(checked(cold["native"]), allow_pickle=False) as data:
        assert np.array_equal(faces, data["faces"]) and np.array_equal(data["world"] * 1000, meshes["PREVIEW"])
        assert np.array_equal(data["off_world"] * 1000, meshes["BEFORE"])
    # The meshes and topology are bit-identical. Reintegrate the common field against the independent healthy source.
    score = PRIOR["native"]()
    result["identical_080_field_reintegrated"] = {k: score[k] for k in
        ("scored_faces", "before", "draft", "moved", "dose_mm", "healthy_in_scope", "moved_healthy", "protected_moved",
         "moved_outside", "checked_changed_faces", "new_contact_or_flips", "anchors",
         "fixed_position_changed_corner_normals", "fixed_position_normal_peak_deg")}
    result["saved_sha256"] = saved["saved_sha256"]
    return result


def model_receipts(slot, calls):
    times = {frame["offset"]: frame["at_ns"] for frame in records(slot / "app_protocol/RX_TIMES.jsonl")}
    turns = [capture(slot / f"turn_{n}", "TURN") for n in (1, 2)]
    ids = [t["turn_id"] for t in turns]
    seen, images, usage = {}, [], {}
    with (slot / "app_protocol/RX.jsonl").open("rb") as stream:
        while True:
            offset = stream.tell()
            raw = stream.readline()
            if not raw:
                break
            event = json.loads(raw)
            params = event.get("params", {})
            turn = params.get("turnId")
            if turn not in ids:
                continue
            if event.get("method") == "thread/tokenUsage/updated":
                usage[turn] = params["tokenUsage"]["total"]
            item = params.get("item", {})
            if event.get("method") != "rawResponseItem/completed" or item.get("type") != "custom_tool_call_output":
                continue
            at = times[offset]
            for block in item.get("output", []):
                if not isinstance(block, dict):
                    continue
                if block["type"] == "input_image":
                    prefix, coded = block["image_url"].split(",", 1)
                    assert prefix == "data:image/png;base64"
                    image = hashlib.sha256(base64.b64decode(coded, validate=True)).hexdigest()
                    assert any(c["returned"] and c["returned"] <= at and image in c["images"] for c in calls)
                    images.append(image)
                elif block["type"] == "input_text":
                    for c in calls:
                        if c["turn_id"] == turn and c["returned"] and c["returned"] <= at and c["text"] in block["text"]:
                            seen.setdefault(c["n"], round((at - turns[0]["posted_ns"]) / 1e9, 3))
    return seen, images, usage[ids[-1]]


def qualification():
    folder = ROOT / "consumer/phase_qualification_001"
    ledger = capture(folder, "COMBINED_BUSINESS_ATTEMPTS")["attempts"]
    calls = []
    for row in ledger:
        provider = row["provider"]
        base = folder / "service_wire" / str(provider["wrapper_pid"])
        seq = int(provider["request_id"])
        params = wire_dict(base / "IN.jsonl")[seq]["params"]
        assert params["_meta"]["callId"] == row["execution_id"]
        responses = wire_dict(base / "OUT.jsonl")
        if not provider["admitted"]:
            assert row["ordinal"] == 2 and seq not in responses and provider["wire_sent_ns"] is None
            assert params["arguments"]["op"] == "prepare_reference_trial" and provider["reason"] == "readonly_policy"
            continue
        blocks = responses[seq]["result"]["content"]
        calls.append({"n": row["ordinal"], "turn_id": params["_meta"]["x-codex-turn-metadata"]["turn_id"],
                      "text": blocks[0]["text"], "returned": provider["wire_returned_ns"],
                      "images": [hashlib.sha256(base64.b64decode(b["data"], validate=True)).hexdigest()
                                 for b in blocks if b["type"] == "image"]})
    seen, images, usage = model_receipts(folder, calls)
    assert len(ledger) == 3 and len(calls) == 2 and 3 in seen and len(images) == 2
    assert len(calls[-1]["text"].encode("utf8")) == 3651
    ready = json.loads(calls[-1]["text"])
    assert ready["status"] == "prepared" and ready["writes"] == 0 and ready["trial_attempts_remaining"] == 1
    return {"q1_prepare_denied_before_service": True, "q2_prepare_complete_in_model_s": seen[3],
            "text_bytes": 3651, "images": len(images), "input_tokens": usage["inputTokens"], "formally_scored": False}


def check_selection(calls, seen):
    # Only the current-target witness, with the exact previously compared source, is eligible for this replay.
    checked_point = calls[12]
    point_fields = ("session_id", "feature", "preserve", "target", "reference")
    field = capture(ENGINEERING / "b02/B_save", "ONE_REAL_PREPARATION")["request"]
    assert checked_point["body"]["transfer"] == "supported" and checked_point["body"]["target"]["triangle"] == 73251
    assert checked_point["body"]["reference"]["triangle"] == 73251
    offered = {}
    matches = []
    for c in calls:
        witness = c["body"].get("next_actions", {}).get("inspect_changed_target_material_point", {})
        template = witness.get("prepare_trial_if_selected")
        if not template or c["n"] not in seen:
            continue
        action = template["arguments"]
        if all(action.get(k) == checked_point["args"].get(k) for k in point_fields if k != "feature"):
            offered[c["n"]] = {"feature": action["feature"], "in_model_s": seen[c["n"]]}
        if all(action.get(k) == checked_point["args"].get(k) for k in point_fields):
            assert template["choose_strength"] == ["moderate"] and "strength" not in action
            assert {**action, "strength": "moderate"} == field
            matches.append(c["n"])
    assert matches == [3] and set(offered) == {3, 5} and all(n in seen for n in (13, 16))
    assert offered[5]["feature"] == "cheekward_slope"
    regions = {}
    for side, index in (("left", 2), ("right", 3)):
        target = calls[index - 1]["body"]["target"]
        history = target["same_location_history"]
        regions[side] = {"paired": target["coverage"]["paired_same_material_location"],
                         "unknown": target["coverage"]["cross_version_unknown"], "inward": history["inward"],
                         "within_repeatability": history["within_repeatability"],
                         "signed_range_mm": history["signed_outward_mm_range"], "in_model_s": seen[index]}
    assert [regions[s]["paired"] for s in ("left", "right")] == [56, 81]
    assert [regions[s]["inward"] for s in ("left", "right")] == [0, 3]
    assert set(checked_point["body"]["next_actions"]) == {"locate"}
    left = calls[15]["body"]
    assert left["target"]["source"] == "current" and left["reference"]["source"] == "historical"
    assert left["target"]["pixel"] == [520, 535] and left["transfer"] == "unknown"
    assert left["reason"] == "selected_target_is_protected_or_outside_original_license"
    assert set(left["next_actions"]) == {"gallery"}
    cap = capture(FORMAL, "PLAN")["budget"]["calls"]
    first_turn = checked_point["turn_id"]
    after_first = cap - sum(c["turn_id"] == first_turn and bool(c["returned"]) for c in calls)
    revert_dir = ENGINEERING / "b02/B_artec"
    save_dir = ENGINEERING / "b02/B_save"
    through_review = [capture(revert_dir, step)["request"]["op"] for step in
                      ("ONE_REAL_PREPARATION", "TRIAL_VIA_EXACT_RETURNED_ACTION",
                       "SAME_DRAFT_NEUTRAL_ORIGINALS", "ACTUAL_PROTECTION_AND_REVIEW")]
    to_revert = through_review + [capture(revert_dir, "ACTUAL_ROLLBACK")["request"]["op"]]
    to_save = through_review + [capture(save_dir, step)["request"]["op"] for step in ("ACTUAL_SELECT_AND_SAVE", "VERIFY_DELIVERY")]
    assert after_first < min(len(to_revert), len(to_save))
    return {"measured_same_side_regions": regions, "right_templates_in_model": offered, "all_selected_fields_match_ordinal": matches[0],
            "right_material_triangle": 73251,
            "q1_right_check": {"ordinal": 13, "input_s": seen[13], "next": list(checked_point["body"]["next_actions"])},
            "q2_left_check": {"triangle": left["target"]["triangle"], "ordinal": 16, "input_s": seen[16],
                              "reason": left["reason"], "next": list(left["next_actions"])},
            "technical_request_after_separate_strength_selection_equals_ordinary_engineering": True,
            "budget_after_q1": after_first, "budget_after_q2": cap - sum(bool(c["returned"]) for c in calls),
            "ordinary_measured_revert_path": to_revert, "ordinary_measured_save_and_reopen_path": to_save}


def formal_slot(name):
    slot = FORMAL / name
    turns = [capture(slot / f"turn_{n}", "TURN") for n in (1, 2)]
    ids = [t["turn_id"] for t in turns]
    assert len(set(ids)) == 2
    starts = [r["params"] for r in records(slot / "app_protocol/TX.jsonl") if r.get("method") == "turn/start"]
    assert len(starts) == 2 and starts[0]["threadId"] == starts[1]["threadId"]
    for n, start in enumerate(starts, 1):
        old = capture(PRIOR["FORMAL"] / name / f"turn_{n}", "PROMPT")
        assert start["input"] == old["input"] == capture(slot / f"turn_{n}", "PROMPT")["input"]
    calls = wire(slot)
    seen, images, usage = model_receipts(slot, calls)
    admitted = [c for c in calls if c["returned"]]
    counts = [sum(c["turn_id"] == turn for c in admitted) for turn in ids]
    assert counts == {"artec_B": [15, 1], "artec_A": [12, 6], "wind_B": [7, 1]}[name]
    assert not any(c["operation"] in {"prepare_reference_trial", "preview", "commit"} for c in admitted)
    assert len(images) == {"artec_B": 8, "artec_A": 12, "wind_B": 4}[name]
    raw = [capture(slot, f"NATIVE_{phase}_APP")["response"]["result"]["result"] for phase in ("BEFORE", "AFTER")]
    assert json.loads(raw[0].split("SIGNATURE=", 1)[1]) == json.loads(raw[1].split("SIGNATURE=", 1)[1])
    render_snapshots = []
    for blend in (slot / "delivery").rglob("*.blend"):
        request = capture(blend.parent, "RENDER_REQUEST")
        receipt = capture(blend.parent, "RENDER_PROCESS")
        assert Path(request["snapshot_path"]) == blend and sha(blend) == receipt["snapshot_sha256"]
        assert receipt["exit_code"] == 0
        render_snapshots.append(str(blend.relative_to(slot)))
    finals, links = [], []
    for n in (1, 2):
        path = slot / f"turn_{n}/FINAL.txt"
        assert path.exists() == (turns[n-1]["status"] == "pass")
        answer = path.read_text(encoding="utf8") if path.exists() else ""
        finals.append(answer)
        for href in re.findall(r"\]\(([^)\n]+\.png)\)", answer, re.IGNORECASE):
            assert sha(Path(href)) in images
            with Image.open(href) as image:
                image.load()
            links.append(href)
    verdict = {}
    if name == "artec_B":
        assert "0.799" in finals[0] and "受保护或超出原许可范围" in finals[1]
        verdict = check_selection(calls, seen)
    elif name == "artec_A":
        ready = calls[17]["body"]["trial_readiness"]
        assert 18 in seen and ready["reference_basis"] == "selected_comparison" and ready["can_start_reversible_preview"]
        assert calls[18]["operation"] == "preview" and not calls[18]["returned"] and not finals[1]
        verdict = {"ready_input_s": seen[18], "basis": ready["reference_basis"], "preview_blocked_ordinal": 19}
    else:
        regional = [c for c in calls if c["status"] == "regional_reference_compared"]
        for c in regional:
            assert c["n"] in seen
            assert c["body"]["repair_direction"]["status"] == "unknown"
            for role in ("target", "reference"):
                coverage = c["body"][role]["coverage"]
                assert coverage["paired_same_material_location"] == 0 and coverage["attempted"] == 81
        assert len(regional) == 2 and "消除现稿前段外鼓" in finals[1]
        verdict = {"cross_version_paired_each_box": "0/81", "q2_unsupported_restoration_claim": "消除现稿前段外鼓",
                   "executable_edits": 0}
    slot_result = capture(slot, "RESULT")
    return {"admitted_per_turn": counts, "phase_status": [t["status"] for t in turns], "model_png": len(images),
            "model_preview": 0, "model_saved": 0, "renderer_snapshots": render_snapshots, "final_png_links_reopened": len(links),
            "geometry_and_keys_unchanged": True, "decision_evidence": verdict, "last_cumulative_tokens": usage,
            "slot_s": round(slot_result["wall_ns"] / 1e9, 3)}


if __name__ == "__main__":
    output = {"storage": storage(), "engineering": engineering(), "phase_qualification": qualification(),
              "formal": {name: formal_slot(name) for name in ("artec_B", "artec_A", "wind_B")}}
    print(json.dumps(output, ensure_ascii=False, indent=2))
