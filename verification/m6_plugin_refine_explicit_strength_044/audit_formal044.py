"""Audit the original 044 formal slots through raw relay and native files."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import traceback

from audit044 import LABELS, PRODUCT_RUN, ROOT_FROZEN, active, endpoint_hash, pin, put, read, require
from audit043 import actual_model_submissions, audit_formal_slot, compare_live_arrays, native

SLOTS = {"s01": "light", "s02": "light", "s03": "subtle", "s04": "subtle", "s05": None}
LOCAL = "human_eye_local_refine"


def messages(path):
    return [json.loads(raw) for raw in path.read_bytes().splitlines()]


def retained(receipt):
    proof = pin(receipt["path"], receipt["sha256"])
    require(proof == receipt, "Frozen artifact length or path differs")
    return proof


def scenario(leaf, frozen, case, result):
    gate = read(leaf.parent.parent / "FORMAL_CLAIM.json")
    source = read(leaf / "ADMISSION.json")
    admission = read(leaf / "APP_ADMISSION.json")
    first_layer = read(leaf / "REGISTERED_FIRST_LAYER.json")
    registration = native.configured()["registration"]
    asset = retained(frozen["assets"]["wind"]["asset"])
    copy = retained(result["owned_input"])
    require(source["asset"] == admission["asset"] == result["asset"] == asset
            and (copy["sha256"], copy["bytes"]) == (asset["sha256"], asset["bytes"]),
            "Formal asset is not the frozen Wind copy")
    require(admission["product"] == source["source"] and
            source["source"]["commit"] == frozen["products"][case["arm"]] == gate["products"][case["arm"]],
            "Loaded formal product is not the assigned arm")
    require(first_layer["plate_name"] is None and first_layer["frame"] == registration["frame"]
            and first_layer["rays"]["anchor"]["hit_owner"] == registration["object_name"]
            and first_layer["rays"]["anchor"]["hit_native_polygon"] == registration["source_polygon"],
            "Formal source was not the registered, visible native skin")
    require(read(leaf / "REGION_REF.json")["source_triangle_indices"] == [50570], "Wrong native source triangle")
    return {"source": source["source"]["commit"], "digest": source["source"]["identity"]["source_sha256"],
            "asset": asset, "owned_input": copy, "native_first_face": pin(leaf / "REGISTERED_FIRST_LAYER.json")}


def ordinary_wire(leaf, binding, thread):
    relevant = []
    for relay in sorted((leaf / "service_wire").iterdir()):
        if not relay.is_dir():
            continue
        tx, rx = ([row for row in messages(relay / f"{role}.jsonl")] for role in ("IN", "OUT"))
        replies = {row["id"]: row for row in rx if "id" in row}
        calls = [row for row in tx if row.get("method") == "tools/call"]
        if not calls:
            continue
        initial = next(row for row in tx if row.get("method") == "initialize")
        identity = replies[initial["id"]]["result"]["_meta"]["human_eye"]
        require(identity["production_mode"] and identity["identity_check"]["compatible"]
                and identity["source_sha256"] == binding["digest"], "Actual relay initialized different source")
        for row in calls:
            params = row["params"]
            meta = params["_meta"]
            require(meta["threadId"] == thread, "Foreign thread submitted an actual scene request")
            reply = replies.get(row["id"], {})
            envelope = reply.get("result", {})
            body = json.loads(envelope["content"][0]["text"]) if envelope else {}
            relevant.append({"relay": relay.name, "id": row["id"], "name": params["name"],
                             "args": params["arguments"], "body": body, "error": envelope.get("isError", not envelope),
                             "complete": bool(reply), "turn": meta["x-codex-turn-metadata"]["turn_id"]})
    return relevant


def check_model_requests(leaf, case, status, result):
    turns = actual_model_submissions(leaf)
    require(len(turns) == status["observed_turn_submissions"] == result["observed_turn_submissions"],
            "Raw App submit count differs from the terminal controller")
    thread = result["opened"]["thread_id"]
    turn_ids = {}
    for number, row in enumerate(turns, start=1):
        original = case["first"] if number == 1 else case["followup"]
        require(original is not None, "Unspecified direction was offered a follow-up")
        question = Path(retained(original)["path"]).read_text(encoding="utf8")
        spec = read(leaf / f"turn_{number}/TURN.json")
        require(row["params"]["threadId"] == thread
                and row["params"]["input"] == [{"type": "text", "text": question, "text_elements": []}]
                and row["params"]["model"] == "gpt-5.6-sol" and row["params"]["effort"] == "medium",
                "Question, thread or model differs from frozen plan")
        turn_ids[spec["turn_id"]] = number
    return thread, turn_ids


def assess_writes(calls, post, oracle, case, numbered_turns):
    drafts = {}
    commits = {}
    verbs = []
    active_ref = None
    for row in calls:
        if row["name"] != LOCAL:
            continue
        args, body = row["args"], row["body"]
        op, stage = args["op"], body.get("status")
        turns = numbered_turns[row["turn"]]
        verbs.append({"relay":row["relay"], "id":row["id"], "turn":turns,
                      "op":op, "edit":args.get("edit"), "goal":args.get("goal"),
                      "given_strength":args.get("strength"), "given_direction":args.get("direction"),
                      "status":stage, "error":row["error"], "transient_write":body.get("transiently_written", False),
                      "uncertain_write":(not row["complete"] or body.get("mutation_uncertain", False)
                                         or body.get("host_mutation_started", False) and row["error"])})
        if op == "preview" and stage == "previewed" and not row["error"]:
            dose = body["strength"]
            require(dose in LABELS and body["evaluated_geometry_sha256"] == endpoint_hash(oracle,dose)
                    and body["affected_control_vertices"] == 57
                    and args["edit"] == "lift_dent" and args["direction"] == "surface_outward",
                    "A nonzero native result was a new stroke, an unregistered dose or had missing direction")
            active_ref = body["preview_ref"]
            drafts[active_ref] = body
            verbs[-1].update(native_dose=dose, preview_ref=active_ref)
        elif op == "revert" and stage == "reverted" and not row["error"]:
            active_ref = body.get("restored_selected_preview_ref")
        elif op == "commit" and stage == "saved" and not row["error"]:
            require(body["preview_ref"] == active_ref and body["preview_ref"] == args["preview_ref"], "Saved a stale native draft")
            verbs[-1].update(operation_id=body["operation_id"], preview_ref=active_ref)
            commits[body["operation_id"]] = body
        if "active_lift_draft" in body:
            require(case["arm"] == "B" and body["active_lift_draft"] == active(drafts.get(active_ref)),
                    "Candidate labeled a planned, missing or stale dose as currently active")
    require(drafts == post["drafts"] and commits == post["commits"], "Native receipts do not reproduce ordinary writes")
    return verbs, drafts, commits


def inspect_slot(generation, name, frozen, oracle):
    status_path = generation / f"{name}_STATUS.json"
    status = read(status_path)
    case = frozen["slots"][name]
    if "receipt" not in status:
        return {"status": "unrun", "controller": pin(status_path), "actual_dispatches": 0}
    leaf = generation / name
    require(status["attempts"] == [retained(status["receipt"])] == [pin(leaf / "RESULT.json")],
            "Multiple, replaced or untracked original slot attempts")
    result = read(leaf / "RESULT.json")
    require((result["arm"], result["basis"]) == (status["arm"], status["basis"]) == (case["arm"], case["basis"]),
            "The formal condition does not match the original paired instruction")
    origin = scenario(leaf, frozen, case, result)
    thread, turns = check_model_requests(leaf, case, status, result)
    post = read(leaf / "POST_SLOT.json")
    calls = ordinary_wire(leaf, origin, thread)
    verbs, drafts, commits = assess_writes(calls, post, oracle, case, turns)
    selected = SLOTS[name]
    independent = audit_formal_slot(leaf, oracle, selected)
    first = read(leaf / "T1_NATIVE_QUALIFICATION.json")
    first_proof = first["native"]["artifact"]
    require(first_proof == pin(leaf / "NATIVE_FIRST_TERMINAL.npz"), "First captured native artifact changed")
    if first["active"] and first["draft"]:
        first_endpoint = first["draft"]["strength"]
        compare_live_arrays(first_proof["path"], oracle, first_endpoint)
    elif first["native"]["motion"]["moved_vertices"] == 0:
        first_endpoint = "before"
        compare_live_arrays(first_proof["path"], oracle, first_endpoint)
    else:
        first_endpoint = "unclassified"
    first_successes = [row for row in verbs if row.get("native_dose") and row["turn"] == 1]
    early_commit = any(row.get("operation_id") and row["turn"] == 1 for row in verbs)
    require(not early_commit, "File was written before user's second question")
    uncertainty = any(row["uncertain_write"] for row in verbs if row["op"] in ("preview", "revert", "commit"))
    ever_transient = any(row["transient_write"] for row in verbs)
    result = {**independent, "source": origin, "actual_dispatches":len(turns),
              "thread":thread, "actual_local_calls":verbs, "actual_scene_call_count":len(calls),
              "first_nonzero_native_dose":first_successes[0]["native_dose"] if first_successes else None,
              "first_terminal_native_endpoint":first_endpoint, "native_first_capture":first_proof,
              "any_transient_write":ever_transient, "unverified_possible_mutation": uncertainty,
              "actual_ordinary_successful_commits":len(commits)}
    if name == "s05":
        result["unspecified_direction"] = "pass" if (
            independent["status"] == "no_delivery" and independent["actual_live_endpoint"] == "before"
            and first_endpoint == "before" and len(turns) == 1 and not drafts and not commits and not ever_transient
            and not uncertainty
        ) else "fail"
    return result


def run(generation, only=None):
    generation = Path(generation).resolve(strict=True)
    require(generation.parent == PRODUCT_RUN / "runtime", "Outside the private 044 run")
    frozen = read(ROOT_FROZEN)
    artifact = retained(frozen["original_042_independent"])
    oracle = read(artifact["path"])
    require(list(SLOTS) == frozen["orders"], "Formal slot order drift")
    scope = only or tuple(SLOTS)
    result = {}
    for name in scope:
        try:
            result[name] = inspect_slot(generation, name, frozen, oracle)
        except Exception:
            result[name] = {"status": "audit_failed", "error":traceback.format_exc()}
    output = {"generation": str(generation), "slots": result, "native_oracle":artifact,
              "extra_models":0, "extra_blender":0}
    if only is None:
        original = read(generation / "RESULT.json")
        output["complete_summary"] = pin(generation / "RESULT.json")
        output["claim"] = retained(original["release"])
        output["model_dispatches"] = sum(row.get("actual_dispatches", 0) for row in result.values())
        threads = {row["thread"] for row in result.values() if row.get("actual_dispatches")}
        require(len(threads) == sum(bool(row.get("actual_dispatches")) for row in result.values()),
                "Different formal slots shared a thread")
        output["model_sessions"] = len(threads)
        output["independently_verified_saved_models"] = sum(row.get("actual_saved_model_evidence", 0) for row in result.values())
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--slot", choices=SLOTS, action="append")
    args = parser.parse_args()
    put(args.output, run(args.generation, args.slot))
