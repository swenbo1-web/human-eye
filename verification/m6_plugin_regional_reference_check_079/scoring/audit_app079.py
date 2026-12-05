"""Audit native requests, real App model inputs and ordinary outputs for each 079 slot."""
from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_bound_reference_to_preview_078/consumer"))
import audit078 as prior
from score079 import Study, checked, pin, read, save

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079")
ORDER = ("artec_B", "artec_A", "wind_B")
FIXED_BOXES = {
    "artec": {"target": (390,320,650,750), "reference": (825,370,1180,680)},
    "wind": {"target": (735,790,850,865), "reference": (690,770,830,845)},
}
REGIONAL_BLOCK = re.compile(r'\{\s*"(?:status"\s*:\s*"regional_reference_compared|name"\s*:)')


def coordinates(selection):
    box = selection.get("box")
    if isinstance(box, dict) and {"x1","y1","x2","y2"} <= box.keys():
        return (box["x1"], box["y1"], box["x2"], box["y2"])
    if isinstance(box, list) and len(box) == 4:
        return tuple(box)
    return None


def printed_regions(text):
    decoder = json.JSONDecoder()
    for match in REGIONAL_BLOCK.finditer(text):
        try:
            row, limit = decoder.raw_decode(text, match.start())
        except ValueError:
            continue
        if row.get("status") == "regional_reference_compared":
            yield match.start(), limit, row


def regional_copy(printed, actual):
    if printed == actual:
        return "entire_native_json_inside_group"
    if "name" not in printed:
        return None
    target, other = actual["target"], actual["reference"]
    expected = {key:actual[key] for key in ("feature","status","transfer","decision")}
    expected.update(target_coverage=target["coverage"],history=target["same_location_history"],grid=target["sample_grid"],
                    target_section=target["section"],reference_section=other["section"],comparison=actual["feature_comparison"],
                    witnesses=target["witnesses"],next=actual["next_actions"])
    return "verified_model_selected_fields" if all(printed.get(key) == value for key,value in expected.items()) else None


def actual_input_text(leaf, calls, first_turn):
    """Associate real model input strings to ordinary replies after their actual arrival."""
    if not first_turn:
        return {}
    protocol = leaf / "app_protocol"
    times = {row["offset"]: row["at_ns"] for _, row in prior.old.stream(protocol / "RX_TIMES.jsonl")}
    replies = defaultdict(list)
    seen = set()
    for offset, frame in prior.old.stream(protocol / "RX.jsonl"):
        if frame.get("method") != "rawResponseItem/completed":
            continue
        item = frame.get("params", {}).get("item", {})
        if item.get("type") not in {"custom_tool_call_output", "function_call_output"}:
            continue
        blocks = item.get("output") or []
        if not isinstance(blocks, list):
            continue
        now = times[offset]
        for block in blocks:
            body = block.get("text")
            if not isinstance(body, str):
                continue
            pairs = [(row, prior.earlier.same_body(body,row["message"])) for row in calls
                     if row["execution_id"] and row["message"] and row["wire_returned_ns"] is not None
                     and row["wire_returned_ns"] <= now]
            matches = [(row, mode) for row, mode in pairs if mode]
            emitted = [(matches,body,0,len(body))] if matches else []
            if not emitted and "regional_reference_compared" in body:
                for begin,end,returned in printed_regions(body):
                    qualified = [(row,regional_copy(returned,row["body"])) for row,_ in pairs
                                 if row["status"] == "regional_reference_compared"]
                    verified = [(row, mode) for row,mode in qualified if mode]
                    if verified:
                        emitted.append((verified,body[begin:end],begin,end))
            for candidates,printed,begin,end in emitted:
                fresh = [(row, mode) for row, mode in candidates if row["execution_id"] not in seen]
                row, mode = max(fresh or candidates, key=lambda entry: entry[0]["wire_returned_ns"])
                identity = row["execution_id"]
                seen.add(identity)
                payload = printed.encode("utf8")
                replies[identity].append({"kind": mode, "at_ns": now-first_turn["posted_ns"],
                                          "rx_offset": offset, "text_slice": [begin,end], "text_bytes": len(payload),
                                          "text_sha256": sha256(payload).hexdigest(), "text": printed,
                                          "other_matching_execution_ids": [item["execution_id"] for item, _ in candidates if item is not row]})
    return dict(replies)


def check_regions(case, calls, model_inputs, model):
    study = Study(case)
    regions = []
    first_in_model = {}
    for image in model.get("image_blocks", ()):
        for row in image["match"]:
            if row["image_ref"]:
                first_in_model.setdefault(row["image_ref"], image["at_ns"])
    for call in calls:
        if call["operation"] != "compare_reference":
            continue
        args = call["arguments"]
        execution = call["execution_id"]
        body = call["body"] if isinstance(call["body"],dict) else {}
        request = model.get("tool_starts", {}).get(execution, {})
        answers = model_inputs.get(execution,[])
        original = {}
        for role in ("target", "reference"):
            value = args.get(role)
            if not isinstance(value,dict) or value.get("image_ref") not in study.refs:
                continue
            source, view = study.refs[value["image_ref"]]
            original[role] = {"image_ref": value["image_ref"], "source": source, "view": view,
                              "original_ref_first_seen_by_model_ns": first_in_model.get(value["image_ref"]),
                              "box_matches_user_original": coordinates(value) == FIXED_BOXES[case][role],
                              "selection": value}
        row = {"execution_id": execution, "request_at_ns": request.get("at_ns"), "turn": request.get("question"),
               "assets": original, "is_error": call["is_error"], "status": call["status"],
               "returned_comparison_ref": call["comparison_ref"], "service_body": body,
               "model_input": answers}
        if original:
            independent = {}
            for role, endpoint in original.items():
                selected = endpoint["selection"]
                if isinstance(selected.get("box"), (dict,list)):
                    parameters = {"image_ref": selected["image_ref"], "box": selected["box"]}
                elif isinstance(selected.get("pixel"),list):
                    parameters = {"image_ref": selected["image_ref"], "probes": [selected["pixel"]]}
                else:
                    continue
                try:
                    independent[role] = study.region(parameters, 9, "inclusive")
                except (KeyError, TypeError, ValueError) as error:
                    independent[role] = {"unscored": str(error)}
            row["detached_native_geometry"] = independent
        regions.append(row)
    return regions


def actual_trials(calls, model, model_inputs):
    success = [call for call in calls if call["operation"] == "preview" and call["status"] == "previewed"]
    rows = []
    for call in success:
        reference = call["preview_ref"]
        photos = [{"at_ns": image["at_ns"], **match} for image in model.get("image_blocks", ())
                  for match in image["match"] if match["preview_ref"] == reference]
        answered = [event for event in calls if event["arguments"].get("preview_ref") == reference
                    and event["operation"] in {"review", "commit", "revert"}]
        rows.append({"execution_id": call["execution_id"], "preview_ref": reference,
                     "preview_request": call["arguments"], "native_preview_receipt": call["body"], "same_draft_images": photos,
                     "closeup_and_fullface_model_input": {"closeup_preview","portrait_preview"} <= {x["role"] for x in photos},
                     "explicit_review_save_revert_calls": [{"operation": event["operation"], "status": event["status"],
                        "execution_id": event["execution_id"], "receipt": event["body"],
                        "recognized_model_input": model_inputs.get(event["execution_id"], [])} for event in answered]})
    return rows


def inspect(leaf, plan, check_cold):
    result = read(leaf / "RESULT.json")
    with patch.object(prior, "ROOT", ROOT):
        assets = prior.gallery_assets(plan, result["slot"])
        calls, photos, business = prior.service_calls(leaf, assets)
    turns = prior.turns(leaf)
    first = turns[0][1] if turns and turns[0][1].get("posted_ns") else None
    source = prior.earlier.model_timeline(leaf, calls, photos, first) if first else {}
    prior.associate_question(source, turns)
    model_inputs = actual_input_text(leaf, calls, first)
    selections = check_regions(result["case"], calls, model_inputs, source)
    drafts = actual_trials(calls, source, model_inputs)
    score = None
    if result["case"] == "artec" and result.get("count_actual_turns") and check_cold:
        try:
            score = prior.earlier.score_artec(leaf, calls, result, plan["cases"][result["slot"]]["registration"]["object_name"])
        except (AssertionError, RuntimeError, ValueError, KeyError, OSError) as error:
            score = {"status": "cold_geometry_unverified", "error": str(error)}
    result_row = {"slot": result["slot"], "result": pin(leaf / "RESULT.json"), "business": business,
                  "turns": [{"number": n, "receipt": pin(leaf / f"turn_{n}/TURN.json"),
                             "answer": pin(leaf / f"turn_{n}/FINAL.txt") if (leaf / f"turn_{n}/FINAL.txt").exists() else None,
                             **record} for n, record in turns],
                  "actual_service_calls": [{k:v for k,v in call.items() if k not in {"body","message"}} for call in calls],
                  "recognized_model_input": source, "original_links_in_final": prior.render_links(leaf, photos, result),
                  "native_comparisons": selections, "trials": drafts, "actual_geometry": score,
                  "source_readback": {key: result.get(key) for key in ("native_before","native_after","app_close",
                       "relay_shutdown","model_explicit_revert","unselected_model_trial_withdrawn_by_operator",
                       "model_saved","model_selection_reopen")}}
    return result_row


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--cold", action="store_true")
    args = cli.parse_args()
    summary_path = args.generation / "SUMMARY.json"
    generation = read(summary_path)
    plan = read(checked(generation["plan"]))
    rows = {name: inspect(checked(generation["slots"][name]).parent, plan, args.cold)
            for name in ORDER if name in generation["slots"]}
    save(args.out, {"original_generation": pin(summary_path), "slots": rows})
    print({"raw_audit": str(args.out), "slots": {name: len(row["turns"]) for name,row in rows.items()}})


if __name__ == "__main__":
    main()
