"""Cost and evidence calibration from actual 079 receipts. No model or Blender call."""
from base64 import b64decode
import hashlib
import json
from pathlib import Path


RUN = Path("D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079")
INVENTORY_SHA = "74c712d26f5a5a703fa738a2f160a31206db9b4e8e608253d6116fa4e8fdf221"
TRIAL = RUN / "engineering/p04/B_artec"
STEPS = (
    "EXPLICIT_CHOICE_AFTER_REGION_READ", "EXPLICIT_CLEAR_SOURCE_LOCATE", "EXPLICIT_CLEAR_SOURCE_REGION",
    "EXPLICIT_CLEAR_SOURCE_BIND", "REBIND_EXPLICIT_POINT_COMPARISON", "ASSESS_SELECTED_REFERENCE_IN_CURRENT_SCOPE",
    "TRIAL_VIA_EXACT_RETURNED_ACTION", "SAME_DRAFT_NEUTRAL_ORIGINALS", "ACTUAL_PROTECTION_AND_REVIEW", "ACTUAL_ROLLBACK",
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()


def original_json(path):
    return json.loads(path.read_bytes())


def compact(body, image_rows):
    result = {"feature": body["feature"], "area_transfer": body["transfer"],
              "geometry_edit_authorized": body["geometry_edit_authorized"],
              "between_sections": body["feature_comparison"], "coverage_scope": "at paired sample locations"}
    result["originals"] = [{k: row[k] for k in ("source", "role", "image_ref", "size", "sha256", "content_index", "original_link")}
                           for row in image_rows]
    for role in ("target", "reference"):
        end = body[role]
        history = end["same_location_history"]
        result[role] = {"selection": end["selection"], "source": end["source"], "view": end["view_role"],
                        "coverage": end["coverage"], "same_location_history": {key: history[key] for key in (
                            "status", "axis", "correspondence_missing_reason", "repeatability_mm", "inward", "outward",
                            "within_repeatability", "mostly_tangential_or_small_axial_component", "signed_outward_mm_range")},
                        "section": {key: end["section"].get(key) for key in (
                            "status", "axis", "definition", "covered", "stations", "value", "unit", "anchor_pixel", "skin_material_registered")}}
    result["point_comparison_if_selected"] = [entry["compare_these_points_if_selected"] for entry in body["next_actions"].values()
                                              if "compare_these_points_if_selected" in entry]
    paired = any(body[role]["coverage"]["paired_same_material_location"] for role in ("target", "reference"))
    result["region_restoration_direction"] = {
        "status": "unknown",
        "basis": ("measured changes apply only to matched material samples" if paired
                  else "no verified cross-version material correspondence in either region"),
    }
    return result


def slot_check(slot, original_ordinal, comparison_ordinal, checked):
    root = RUN / "consumer/formal_001" / slot
    attempts = original_json(checked(root / "COMBINED_BUSINESS_ATTEMPTS.json"))["attempts"]
    def receipt(ordinal):
        event = attempts[ordinal-1]
        p = event["provider"]
        assert p["admitted"] and p["wire_returned_ns"] >= p["wire_sent_ns"]
        wire = root / "service_wire" / str(p["wrapper_pid"])
        request_id = p["request_id"]
        with checked(wire/"IN.jsonl").open("rb") as stream:
            request = next(r for r in map(json.loads, stream) if r.get("method") == "tools/call" and str(r["id"]) == request_id)
        with checked(wire/"OUT.jsonl").open("rb") as stream:
            reply = next(r for r in map(json.loads, stream) if str(r.get("id")) == request_id)
        assert request["params"]["_meta"]["callId"] == event["execution_id"] and not reply["result"]["isError"]
        return request["params"]["arguments"], reply["result"]["content"]

    original_args, blocks = receipt(original_ordinal)
    assert original_args["op"] == "reference_gallery"
    image_rows = json.loads(blocks[0]["text"])["images"]
    original_hashes = []
    png_bytes = 0
    for row in image_rows:
        block = blocks[row["content_index"]]
        png = b64decode(block["data"], validate=True)
        assert block["mimeType"] == "image/png" and digest(png) == row["sha256"]
        assert Path(row["original_link"]).read_bytes() == png and row["size"] == [1440, 1440]
        original_hashes.append(digest(png))
        png_bytes += len(png)
    assert len(image_rows) == len(set(original_hashes)) == 2 and len(blocks) == 3
    received = []
    with checked(root/"app_protocol/RX.jsonl").open("rb") as stream:
        for frame in map(json.loads, stream):
            item = frame.get("params", {}).get("item", {})
            if frame.get("method") != "rawResponseItem/completed" or item.get("type") != "custom_tool_call_output":
                continue
            for block in item.get("output", []):
                if isinstance(block, dict) and block.get("type") == "input_image":
                    prefix, data = block["image_url"].split(",", 1)
                    assert prefix == "data:image/png;base64"
                    received.append(digest(b64decode(data, validate=True)))
    assert received == original_hashes
    comparison_args, comparison_blocks = receipt(comparison_ordinal)
    assert comparison_args["op"] == "compare_reference" and len(comparison_blocks) == 1
    raw = comparison_blocks[0]["text"]
    body = json.loads(raw)
    assert body["status"] == "regional_reference_compared" and body["writes"] == 0
    small = compact(body, image_rows)
    return {"original_ordinal": original_ordinal, "ordinary_comparison_ordinal": comparison_ordinal,
            "actual_raw_png_bytes": png_bytes, "two_originals_verified_in_model_input": True,
            "ordinary_text_bytes": len(raw.encode()), "projected_short_text_bytes": len(encoded(small)),
            "projected_first_read": small,
            "question_text_sha256": [digest(original_json(checked(root/f"turn_{i}/PROMPT.json"))["input"][0]["text"].encode())
                                     for i in (1, 2)]}


def trial_check(checked, point_action):
    calls = [original_json(checked(TRIAL/(tag+".json"))) for tag in STEPS]
    tx = {}
    with checked(TRIAL/"stdio/TX.jsonl").open("rb") as stream:
        for row in map(json.loads, stream):
            if row.get("method") == "tools/call":
                tx[row["id"]] = row["params"]
    with checked(TRIAL/"stdio/RX.jsonl").open("rb") as stream:
        rx = {row["id"]: row for row in map(json.loads, stream) if row.get("id") in tx}
    ids = (7, 8, 9, 10, 11, 12, 13, 15, 16, 17)
    actions = [{"tool": call["tool"], "arguments": call["request"]} for call in calls]
    for call, rid in zip(calls, ids, strict=True):
        assert tx[rid]["name"] == call["tool"] and tx[rid]["arguments"] == call["request"]
        assert not rx[rid]["result"]["isError"] and json.loads(rx[rid]["result"]["content"][0]["text"]) == call["value"]
    assert point_action == actions[0]
    first, located, region, bound, reselection, measured, trial, view, reviewed, reverted = [c["value"] for c in calls]
    assert first["next_actions"]["locate"] == actions[1] and located["next_read"] == actions[2]
    assert region["next_actions"]["bind_reconstruct_eye"] == actions[3]
    assert actions[0] == actions[4] and first["relation_ref"] != reselection["relation_ref"]
    assert reselection["next_actions"]["assess"] == actions[5] and measured["next_actions"]["preview"] == actions[6]
    assert actions[6]["arguments"]["relation_ref"] == reselection["relation_ref"] and actions[6]["arguments"]["scope_ref"] == bound["scope_ref"]
    assert trial["next_actions"]["view_decision"] == actions[7] and view["next_actions"]["review"] == actions[8]
    assert reviewed["next_actions"]["revert"] == actions[9] and reverted["base_evaluated_geometry_exact"]
    assert all(v["preview_ref"] == trial["preview_ref"] for v in (view, reviewed, reverted))
    return {"actual_ordinary_rpc_ids": ids, "actual_operations": [c["request"].get("op", c["tool"]) for c in calls],
            "sum_of_individual_rtt_s": sum(c["wall_ns"] for c in calls)/1e9,
            "returned_actions_and_reselection_checked": True, "same_point_got_new_relation_after_binding": True,
            "actual_final_state": "reviewed_and_reverted", "required_original_proof_matches_this_point_choice": True,
            "max_first_turn_calls_for_this_10_call_route_under_18": 18-len(ids)}


def main():
    path = RUN/"RAW_INVENTORY.json"
    assert digest(path.read_bytes()) == INVENTORY_SHA
    pins = {row["relative"]: row["sha256"] for row in original_json(path)["files"]}
    verified = set()
    def checked(p):
        if p not in verified:
            with p.open("rb") as stream:
                assert hashlib.file_digest(stream, "sha256").hexdigest() == pins[p.relative_to(RUN).as_posix()]
            verified.add(p)
        return p
    artec = slot_check("artec_B", 8, 13, checked)
    wind = slot_check("wind_B", 4, 6, checked)
    assert not wind["projected_first_read"]["point_comparison_if_selected"]
    [point_action] = artec["projected_first_read"]["point_comparison_if_selected"]
    trial = trial_check(checked, point_action)
    for i, sha in enumerate(artec["question_text_sha256"], 1):
        other = original_json(checked(RUN/f"consumer/formal_001/artec_A/turn_{i}/PROMPT.json"))
        assert digest(other["input"][0]["text"].encode()) == sha
    print(json.dumps({"source_inventory_sha256": INVENTORY_SHA, "verified_079_artifacts": len(verified),
                      "artec": artec, "wind": wind, "recorded_artec_trial_sequence": trial,
                      "scope": "Offline feasibility from sealed 079; first-read packaging and a model edit have not been tested in 080."},
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
