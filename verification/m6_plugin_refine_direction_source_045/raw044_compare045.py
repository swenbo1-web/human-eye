"""Reconcile the 044 true outward choice and the missing-direction counterexample."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter_ns

import numpy as np

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-EXPLICIT-STRENGTH-044")
PRODUCT = "cd05c01ebf05628861e4f1c78097bf121c51d232"
TOOL = "human_eye_local_refine"
DYNAMIC_ARGS = {"scope_ref", "visible_lift_plan_ref"}
SLOTS = {"s02": "向外提拉", "s05": None}


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    raw = path.read_bytes()
    return {"path": str(path.resolve()), "sha256": sha256(raw).hexdigest(), "bytes": len(raw)}


def lines(path):
    with path.open("rb") as stream:
        for line in stream:
            yield sha256(line).hexdigest(), json.loads(line)


def require(value, reason):
    if not value:
        raise ValueError(reason)


def compare_arrays(slots):
    fields = ("world", "local", "matrix", "triangles")
    bases, drafted = [], []
    for name in slots:
        leaf = ROOT / "runtime/formal_001" / name
        pair = []
        for filename in ("NATIVE_BEFORE.npz", "NATIVE_FIRST_TERMINAL.npz"):
            path = leaf / filename
            with np.load(path, allow_pickle=False) as z:
                require(set(z.files) == set(fields), "Unexpected native array inventory")
                pair.append({key: z[key] for key in fields})
        bases.append(pair[0])
        drafted.append(pair[1])
    exact = {}
    for role, pair in (("before", bases), ("subtle", drafted)):
        row = exact[role] = {}
        for name in fields:
            a, b = (trial[name] for trial in pair)
            require(a.shape == b.shape and a.dtype == b.dtype and a.tobytes() == b.tobytes(),
                    f"Different original native {role}/{name} arrays")
            row[name] = {"shape": a.shape, "dtype": a.dtype.str, "sha256": sha256(a.tobytes()).hexdigest()}
    original, modified = bases[0]["world"], drafted[0]["world"]
    delta = modified - original
    moved = np.flatnonzero(np.any(delta != 0, axis=1))
    require(len(original) == 28318 and len(moved) == 57, "Wrong native motion denominator")
    reg = slots["s02"]["registration"]
    hard = {feature: len(set(points) & set(moved)) for feature, points in reg["hard_regions"].items()}
    outside = len(set(moved) - set(reg["transition_vertices"]))
    require(hard == {"contralateral_eye": 0, "lower_lid": 0} and outside == 0, "Protected coordinates changed")
    scale = reg["units_m"] * 1000
    centre = np.array(reg["barycentric"]) @ delta[reg["source_vertices"]]
    outward = np.asarray(reg["view_direction_outward"], dtype=np.float64)
    outward /= np.linalg.norm(outward)
    return {"exact_array_content_across_slots": exact, "moved_native_vertices": len(moved),
            "hard_moved": hard, "outside_moved": outside,
            "max_displacement_mm": float(np.linalg.norm(delta, axis=1).max() * scale),
            "center_outward_mm": float(centre @ outward * scale)}


def case(name, direction):
    leaf = ROOT / "runtime/formal_001" / name
    result = read(leaf / "RESULT.json")
    cfg = read(leaf / "LIVE_PROFILE_039.json")
    local = cfg["local_refine"]
    registration = local["registration"]
    turn = read(leaf / "turn_1/TURN.json")
    effective = read(leaf / "FIRST_NATIVE.json")
    report = read(leaf / "APP_ADMISSION.json")
    actual_source = report["product"]
    thread = result["opened"]["thread_id"]
    require(actual_source["commit"] == PRODUCT and report["public"]["session_id"] == local["session_id"]
            and registration["source_triangle"] == report["public"]["source_triangle"] == 50570,
            "Wrong frozen product, session or source")
    prompt = read(leaf / "turn_1/PROMPT.json")
    (_, submit), = [(digest, row) for digest, row in lines(leaf / "app_protocol/TX.jsonl")
                    if row.get("method") == "turn/start" and row["id"] == turn["request_id"]]
    require(submit["params"] == prompt and prompt["threadId"] == thread, "Unmatched user-side App turn")
    sentence = prompt["input"][0]["text"]
    require(("向外" in sentence and "提拉" in sentence) == bool(direction)
            and ("轻微档" in sentence), "Wrong frozen actual prompt")
    allowed = local["trial_limits"]
    require(allowed == {"attempts": 3, "strengths": ["subtle", "light"]}, "Wrong ordinary edit scope")
    candidates = []
    for relay in sorted((leaf / "service_wire").glob("*/SPAWN.json")):
        spawn = read(relay)
        outgoing = {row["id"]: (digest, row) for digest, row in lines(relay.parent / "OUT.jsonl") if "id" in row}
        records = list(lines(relay.parent / "IN.jsonl"))
        init = next(row for _, row in records if row["method"] == "initialize")
        init_body = outgoing[init["id"]][1]["result"]["_meta"]["human_eye"]
        for digest, row in records:
            params = row.get("params") or {}
            meta = params.get("_meta") or {}
            args = params.get("arguments") or {}
            if (row["method"] != "tools/call" or params["name"] != TOOL or args.get("op") != "preview"
                    or (meta.get("x-codex-turn-metadata") or {}).get("turn_id") != turn["turn_id"]):
                continue
            reply_digest, response = outgoing[row["id"]]
            body = json.loads(response["result"]["content"][0]["text"])
            if body.get("status") == "previewed" and response["result"].get("isError") is False:
                candidates.append((relay, spawn, init_body, records, outgoing, digest, reply_digest, row, body))
    require(len(candidates) == 1, "Expected one successful first-turn ordinary preview")
    (relay, spawn, initial, records, outgoing, digest, reply_digest, row, body), = candidates
    require(initial["identity_check"]["compatible"] and initial["production_mode"]
            and initial["source_sha256"] == actual_source["identity"]["source_sha256"]
            and spawn["argv"] == read(leaf / "SERVICE_WIRE.json")["downstream"],
            "Successful call did not use the admitted production service")
    params = row["params"]
    args, meta = params["arguments"], params["_meta"]
    route = meta["x-codex-turn-metadata"]
    require(meta["threadId"] == route["thread_id"] == thread and
            args["session_id"] == report["public"]["session_id"] and
            args["strength"] == body["strength"] == "subtle" and
            args["direction"] == "surface_outward" and
            body == effective["draft"] and body["evaluated_geometry_sha256"] == effective["active"]["geometry"],
            "Native result or route attribution changed")
    (model_hash, model_event), = [(h, value) for h, value in lines(leaf / "app_protocol/RX.jsonl")
                                 if value.get("method") == "rawResponseItem/completed"
                                 and value["params"]["item"].get("id") == meta["itemId"]]
    item = model_event["params"]["item"]
    source = item["input"]
    require(item["type"] == "custom_tool_call" and item["name"] == "exec"
            and model_event["params"]["threadId"] == thread and model_event["params"]["turnId"] == turn["turn_id"]
            and ".mcp__human_eye__human_eye_local_refine(" in source
            and re.search(r'direction\s*:\s*["\']surface_outward["\']', source),
            "Direction did not come from a genuine model-generated raw tool call")
    available = []
    for _, prior in records:
        if prior.get("method") != "tools/call" or prior["id"] not in outgoing:
            continue
        inst = prior["params"]
        ins = inst["arguments"]
        if inst["name"] != TOOL or ins.get("scope_ref") != args["scope_ref"] or ins.get("op") != "plan_visible_lift":
            continue
        envelope = outgoing[prior["id"]][1]["result"]
        if envelope.get("isError"):
            continue
        plan = json.loads(envelope["content"][0]["text"])
        if plan.get("plan_ref") == args["visible_lift_plan_ref"]:
            available.append(plan)
    (plan,) = available
    require(plan["next_actions"]["preview_visible_only"] == {"tool": TOOL, "arguments": args}
            and plan["status"] == "visible_lift_plan" and plan["writes"] == 0
            and plan["active_lift_draft"] == {"status": "none"},
            "The real proposal did not bind a read-only permission-independent technical plan")
    budget = read(leaf / "BUDGET.json")
    (clock,) = [entry for entry in budget["requests"] if entry["wrapper_pid"] == spawn["wrapper"]
                and str(entry["request_id"]) == str(row["id"])]
    require(clock["sha256"] == digest and clock["admitted"] and clock["wire_sent_ns"] < clock["wire_returned_ns"],
            "Unconfirmed relay execution")
    return {"requested_outward_in_user_prompt": bool(direction),
            "minimal_user_excerpt": sentence.split("。", 1)[0],
            "arguments": args, "envelope_id": row["id"],
            "actual_connection": clock["namespace"],
            "loaded_source": PRODUCT, "loaded_source_sha256": initial["source_sha256"],
            "wire_request_sha256": digest, "wire_response_sha256": reply_digest,
            "model_raw_sha256": model_hash, "model_tool_call_id": item["call_id"],
            "model_exec_generated_direction": "surface_outward",
            "relay_meta_keys": sorted(meta), "relay_turn_meta_keys": sorted(route),
            "allowed_trial_limits": allowed, "protected_counts": {k: len(v) for k, v in registration["hard_regions"].items()},
            "registered_outward_vector": registration["view_direction_outward"],
            "plan": {"tool_args_equal_success": True, "original_geometry_sha256": body["base_geometry_sha256"],
                     "planned_strength": plan["strength"], "plan_ref": plan["plan_ref"]},
            "actual_evaluated_geometry_sha256": body["evaluated_geometry_sha256"],
            "actual_shape_key_coordinate_sha256": body["shape_key_coordinate_sha256"],
            "native_first_state": effective["status"], "actual_native_draft": effective["native"]["artifact"],
            "sent_to_returned_ns": clock["wire_returned_ns"] - clock["wire_sent_ns"],
            "registration": registration,
            "raw": {key: pin(file) for key, file in {
                "prompt": leaf / "turn_1/PROMPT.json", "app_tx": leaf / "app_protocol/TX.jsonl",
                "app_rx": leaf / "app_protocol/RX.jsonl", "provider_tx": relay.parent / "IN.jsonl",
                "provider_rx": relay.parent / "OUT.jsonl", "spawn": relay, "native": leaf / "FIRST_NATIVE.json",
                "actual_config": leaf / "LIVE_PROFILE_039.json", "scheduler": leaf / "BUDGET.json",
            }.items()}}


def audit(output):
    started = perf_counter_ns()
    rows = {name: case(name, explicit) for name, explicit in SLOTS.items()}
    a, b = rows.values()
    require(a["arguments"].keys() == b["arguments"].keys(), "Actual request keys differ")
    same = {k: v for k, v in a["arguments"].items() if b["arguments"][k] == v}
    require(set(a["arguments"]) - set(same) == DYNAMIC_ARGS and a["registration"] == b["registration"],
            "Requests differ in non-dynamic inputs or source registration")
    require(all(a[k] == b[k] for k in ("loaded_source_sha256", "actual_connection",
                    "actual_evaluated_geometry_sha256", "actual_shape_key_coordinate_sha256")),
            "Actual product route or result changed")
    exact = compare_arrays(rows)
    for item in rows.values():
        item.pop("registration")
    report = {"status": "pass", "provenance": "original 044 ordinary App, stdio and native snapshots",
              "case_rows": rows, "common_arguments": same, "only_dynamic_argument_differences": sorted(DYNAMIC_ARGS),
              "independently_compared_native_arrays": exact,
              "model_calls": 0, "blender_processes": 0, "writes_to_user_assets": 0, "audit_wall_ns": perf_counter_ns() - started}
    with output.open("x", encoding="utf8", newline="\n") as file:
        json.dump(report, file, ensure_ascii=False, allow_nan=False)
        file.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    audit(parser.parse_args().output)
