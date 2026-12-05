"""Freeze the actual 083 requests and reproduce their transport and action boundary."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_selected_point_reinspection_083" / "consumer"))
import app083 as prior

ROOT = prior.ROOT.parent / "M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084"
CONTRACT = "dd6af947"
CASEBOOK_OBJECT = "verification/m6_cheekward_center_direction_084/CASEBOOK.json"
need, pin, put, read, checked = prior.need, prior.pin, prior.put, prior.read, prior.checked


def blob(path):
    return subprocess.check_output(["git", "show", f"{CONTRACT}:{path}"], cwd=HERE)


RAW_CASEBOOK = blob(CASEBOOK_OBJECT)
CASEBOOK = json.loads(RAW_CASEBOOK)
PREFLIGHT_BYTES = blob(CASEBOOK["engineering_inputs"]["preflight"])
PREFLIGHT = json.loads(PREFLIGHT_BYTES)


def archived(leaf):
    actual = {r[0].get("_meta", {}).get("callId"): r for r in prior.production.native_calls(leaf)}
    doc = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json")
    events = []
    for app in doc["attempts"]:
        req, body, reply = actual.get(app["execution_id"], ({}, {}, {}))
        events.append({"app": app, "arguments": req.get("arguments"), "body": body, "reply_error": reply.get("isError")})
    return events


def check_historical(out):
    need(sha256(PREFLIGHT_BYTES).hexdigest() == CASEBOOK["engineering_inputs"]["sha256"],
         "Frozen engineering JSON changed")
    original = prior.ROOT / "consumer/formal_001"
    a, b = [archived(original / name) for name in ("artec_A", "artec_B")]
    refused = [b[n - 1] for n in (3, 4, 7)]
    operations = [call["arguments"]["op"] for call in refused]
    expected = "local_refine_expression_observation_arguments_invalid"
    need(operations == ["diagnose_coarse_eye", "diagnose_coarse_eye", "diagnose_visible_seam"]
         and all(call["reply_error"] and call["body"]["error"] == expected for call in refused)
         and refused[0]["arguments"]["target"]["box"] == refused[1]["arguments"]["target"]["box"],
         "Recorded wrong diagnosis request denominator changed")
    exact = b[8]["arguments"]
    need(b[8]["reply_error"] and "guided_reference_read_exact_original_images_first" in b[8]["body"]["error"]
         and set(b[9]["arguments"]["image_refs"]) == {exact[role]["image_ref"] for role in ("target", "reference")}
         and b[10]["arguments"] == exact and b[10]["body"]["transfer"] == "supported"
         and set(b[10]["body"]["next_actions"]) == {"locate"}
         and b[11]["body"]["status"] == "source_identified"
         and b[12]["app"]["provider"]["reason"] == "budget" and b[12]["app"]["provider"]["wire_sent_ns"] is None,
         "Actual historical exact originals or locate-only boundary changed")
    offered = b[4]["body"]["next_actions"]["inspect_changed_target_material_point"]
    usable = offered["prepare_trial_if_selected"]
    need(usable["arguments"]["op"] == "prepare_reference_trial" and
         all(usable["arguments"][k] == exact[k] for k in ("target", "reference", "feature", "preserve"))
         and "strength" not in usable["arguments"] and usable["choose_strength"],
         "Earlier opt-in existing prepare action was different from the user's later selection")
    a_pair = a[-1]
    need(a_pair["arguments"]["feature"] == "cheekward_slope" and a_pair["body"]["target"]["triangle"] == 73260,
         "Wrong old exact cheekward source")
    b_leaf = original / "artec_B"
    advance = read(b_leaf / "METER_ADVANCE_AFTER_FIRST_TURN.json")
    q1, q2 = (read(b_leaf / f"turn_{n}/TURN.json") for n in (1, 2))
    original_window = read(b_leaf / "MODEL_WINDOW.json")
    originals = read(checked(read(b_leaf / "RESULT.json")["actual_model_user_front"]))
    nested = read(b_leaf / "INTERNAL_M4_BUSINESS.json")
    end_1 = q1["turn_terminal_ns"]
    before = [row for row in b if (row["app"].get("provider") or {}).get("wire_sent_ns") and
              row["app"]["provider"]["wire_sent_ns"] < end_1]
    actual_child = [row for row in nested["nested_calls"] if row.get("sent_ns") and row["sent_ns"] < end_1]
    need(advance["first_budget_consumed_preserved"] and advance["previous_turn_id"] == q1["turn_id"]
         and advance["second_turn_id"] == q2["turn_id"] and advance["thread_id"] == original_window["thread_id"]
         and advance["cap_begin_deadline_closed_before"] == advance["cap_begin_deadline_closed_after"]
         and q1["turn_terminal_ns"] < q2["posted_ns"] <= q2["ack_ns"]
         and len(before) == 8 and len(actual_child) == 6
         and originals["present_before_first_mcp"] and originals["images"][0]["sha256"] == CASEBOOK["user_input"]["front_png_sha256"],
         "Historical actual Q2 acknowledgement, budget or exact Artec image not preserved")
    return put(out / "SUMMARY.json", {"status": "passed", "historical_actual_source": pin(original / "SUMMARY.json"),
        "three_actual_old_argument_rejections": [call["arguments"] for call in refused],
        "first_actual_q2_exact_missing_originals": exact, "actual_post_gallery_locate_only": b[10]["body"]["next_actions"],
        "actual_read_only_prior_offered_prepare": usable, "old_exact_cheekward_compare": a_pair["arguments"],
        "old_exact_cheekward_native_reply": {k: v for k, v in a_pair["body"].items() if k not in ("next_actions", "point_readings")},
        "old_actual_app_q2_meter": pin(b_leaf / "METER_ADVANCE_AFTER_FIRST_TURN.json"),
        "old_actual_app_q1_original": pin(b_leaf / "ACTUAL_MODEL_USER_FRONT.json"),
        "old_actual_true_nested": pin(b_leaf / "INTERNAL_M4_BUSINESS.json"), "actual_q1_outgoing_scene_calls": 14,
        "actual_q2_remaining": 4, "actual_q2_next_refused_before_provider": b[12]["app"],
        "meaning": "Old real stock wire and App activity, no new model, Blender or supplied sample nomination.",
        "new_model_turns": 0, "new_host_processes": 0})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    args = cli.parse_args()
    need(args.generation.isidentifier(), "Replay generation must be a separate private directory")
    out = ROOT / "consumer" / args.generation
    out.mkdir(parents=True, exist_ok=False)
    print(check_historical(out))
