"""Verify the frozen casebook against the actual earlier model and draft custody."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_observation_to_trial_085" / "consumer"))
import app085 as last

ROOT = last.ROOT.parent / "M6-PLUGIN-REFINE-REVIEWED-DRAFT-DECISION-086"
CONTRACT = "e6c37b76"
OBJECT = "verification/m6_reviewed_draft_decision_086/CASEBOOK.json"
RAW = subprocess.check_output(["git", "show", f"{CONTRACT}:{OBJECT}"], cwd=HERE)
CASEBOOK = json.loads(RAW)
need, pin, checked, put, read = last.need, last.pin, last.checked, last.put, last.read


def wire_pair(leaf, evidence):
    folder = leaf / "service_wire" / str(evidence["wrapper_pid"])
    result = {}
    for direction in ("IN", "OUT"):
        path = folder / (direction + ".jsonl")
        with path.open("rb") as stream:
            (line,) = [line for line in stream if str(json.loads(line).get("id")) == evidence["id"]]
        need(sha256(line).hexdigest() == evidence[f"{direction.lower()}_line_sha256"], "085 critical wire changed")
        result[direction] = {"source": pin(path), "line_sha256": sha256(line).hexdigest()}
    return result


def replay():
    actual = last.ROOT / "consumer/formal_001"
    conclusions = {}
    for slot, prior in CASEBOOK["085_artec"].items():
        folder = actual / slot
        local = {n: wire_pair(folder, prior[n]) for n in ("picture_rpc", "save_rpc") if n in prior}
        view_receipt = folder / ("REAL_MODEL_SAVE_PENDING_COLD.json" if slot == "artec_A" else "ACTUAL_STREAMED_KEEP_AND_EXPIRED.json")
        receipt = read(view_receipt)
        photos = receipt.get("actual_before_after_model_picture_roles") or receipt["four_started_in_model_at"]
        need({k: v["sha256"] for k, v in photos.items()} == prior["requested_roles_received"] and
             prior["missing_user_originals"] == ["portrait_before"], "Earlier actual model images or missing link changed")
        observer = folder / "METER_ADVANCE_AFTER_FIRST_TURN.json"
        same = read(observer)
        need(same["first_budget_consumed_preserved"] and same["cap_begin_deadline_closed_before"] ==
             same["cap_begin_deadline_closed_after"], "Real prior second question did not share its original budget")
        conclusions[slot] = {"wire": local, "actual_model_roles": pin(view_receipt),
                             "true_same_thread_second_turn": pin(observer), "remaining_at_view": prior["scene_calls_remaining_at_photos"]}
    wind = wire_pair(actual / "wind_B", CASEBOOK["085_wind"]["rpc"])
    seed = last.ROOT / "consumer/qualification_a_001/artec_A/ACTUAL_SELECTED_PREPARATION_AFTER_SECOND_QUESTION.json"
    args = read(seed)["request"]
    expected = CASEBOOK["engineering_seed_only"]
    need(args["op"] == "prepare_reference_trial" and args["target"]["pixel"] == expected["origin"]["point"]
         and args["reference"]["pixel"] == expected["origin"]["reference_point"] and args["strength"] == expected["strength"],
         "Sealed world seed is no longer exact 73271")
    return {"status": "passed", "casebook_sha256": sha256(RAW).hexdigest(), "old_artec": conclusions,
            "old_wind_wire": wind, "seed_protocol": args, "seed_original_plain_request": pin(seed),
            "new_scene_calls": 0, "new_model_turns": 0}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    args = cli.parse_args()
    need(args.generation.isidentifier(), "Never overwrite replay evidence")
    path = ROOT / "consumer" / args.generation
    path.mkdir(exist_ok=False, parents=True)
    print(put(path / "SUMMARY.json", replay()))
