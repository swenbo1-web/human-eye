"""Recover the exact 084 two-box prefix, original bytes and shared App turn boundary."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_cheekward_center_direction_084" / "consumer"))
import app084 as previous

ROOT = previous.ROOT.parent / "M6-PLUGIN-REFINE-OBSERVATION-TO-TRIAL-085"
CONTRACT = "b7e1f960"
CASEBOOK_OBJECT = "verification/m6_observation_to_trial_085/CASEBOOK.json"
RAW_CASEBOOK = subprocess.check_output(["git", "show", f"{CONTRACT}:{CASEBOOK_OBJECT}"], cwd=HERE)
CASEBOOK = json.loads(RAW_CASEBOOK)
need, read, pin, put, checked = previous.need, previous.read, previous.pin, previous.put, previous.checked


def selected_frames(path, ids):
    rows = {}
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            v = json.loads(line)
            ident = v.get("id")
            if ident in ids:
                need(ident not in rows, "Actual 084 request identifier duplicated")
                rows[ident] = v
    need(set(rows) == set(ids), "Actual 084 stock evidence lacks an expected original request")
    return rows


def replay():
    names = {Path(name).name: (ROOT.parent / name, digest) for name, digest in CASEBOOK["084_wire"].items()}
    for path, digest in names.values():
        need(pin(path)["sha256"] == digest, "Frozen ordinary provider wire changed")
    ids = (2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 13)
    incoming = selected_frames(names["IN.jsonl"][0], ids)
    returned = selected_frames(names["OUT.jsonl"][0], ids)
    requested = {n: row["params"]["arguments"] for n, row in incoming.items()}
    bodies = {n: previous.production.decode(row["result"]) for n, row in returned.items()}
    roles = {n: [sha256(b64decode(block["data"], validate=True)).hexdigest()
                 for block in returned[n]["result"]["content"] if block["type"] == "image"] for n in (6, 7)}
    source = CASEBOOK["engineering_only"]
    chosen = bodies[6]["next_actions"]["inspect_changed_target_material_point"]["prepare_trial_if_selected"]
    explicit, = bodies[10]["next_actions"]["prepare_with_confirmed_strength"]
    strength, = chosen["choose_strength"]
    prepare = {**chosen["arguments"], "strength": strength}
    need(prepare == explicit["arguments"] and prepare["target"]["pixel"] == source["point"]
         and prepare["reference"]["pixel"] == source["reference_point"] and prepare["feature"] == source["feature"]
         and prepare["preserve"] == source["comparison_protection"] and strength in source["strength_options"],
         "An earlier 084 regional actual action did not match the later actual explicit selected pair")
    need([requested[i]["target"]["box"] for i in (6, 7)] == CASEBOOK["observation"]["boxes_in_original_order"]
         and list(roles.values()) == CASEBOOK["observation"]["raw_png_sha256_per_reply"]
         and 'hard_features' in bodies[13]["error"]
         and requested[13]["protect"] == [*source["native_hard_groups"], "other_skin"],
         "Region originals, native safety refusal, or hard/soft protection split changed")
    leaf = previous.ROOT / "consumer/formal_001/artec_B"
    q1, q2 = (read(leaf / f"turn_{n}/TURN.json") for n in (1, 2))
    old_meter = leaf / "METER_ADVANCE_AFTER_FIRST_TURN.json"
    phase = read(old_meter)
    intake = read(checked(read(leaf / "RESULT.json")["actual_model_user_front"]))
    attempts = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json")["attempts"]
    nested = read(leaf / "INTERNAL_M4_BUSINESS.json")
    raw_window = leaf / "MODEL_WINDOW.json"
    boundary = read(raw_window)
    last_region = next(row["provider"]["wire_returned_ns"] for row in attempts if row.get("provider") and
                       row["provider"]["request_id"] == "7")
    incoming_before = [row for row in attempts if (provider := row.get("provider")) and
                       provider["wire_sent_ns"] is not None and provider["wire_sent_ns"] <= last_region]
    paid_children = [row for row in nested["nested_calls"] if row["sent_ns"] is not None and row["sent_ns"] <= last_region]
    need(phase["first_budget_consumed_preserved"] and phase["cap_begin_deadline_closed_before"] ==
         phase["cap_begin_deadline_closed_after"] and phase["thread_id"] == boundary["thread_id"]
         and phase["previous_turn_id"] == q1["turn_id"] and phase["second_turn_id"] == q2["turn_id"]
         and q1["turn_terminal_ns"] < q2["posted_ns"] <= q2["ack_ns"]
         and len(incoming_before) + len(paid_children) == 12 and intake["present_before_first_mcp"]
         and intake["images"][0]["sha256"] == CASEBOOK["formal"]["first_original_artec"],
         "True old App Q2 transition, original front, or six genuinely remaining calls lost")
    return {"status": "passed", "frozen_old_wire": {name: pin(p[0]) for name, p in names.items()},
            "historical_prefix_actions": [requested[i] for i in range(2, 8)],
            "actual_prefix_stock_ids": list(range(2, 8)), "original_pngs_by_box": list(roles.values()),
            "actual_selected_old_full_prepare": prepare, "same_pair_after_later_region": True,
            "actual_native_group_refusal": {"request": requested[13], "status": bodies[13]["status"], "error": bodies[13]["error"]},
            "authentic_old_same_thread_q2": pin(old_meter), "authentic_old_window": pin(raw_window),
            "actual_user_original_model_frame": pin(leaf / "ACTUAL_MODEL_USER_FRONT.json"),
            "actual_paid_scene_before_both_observations": len(incoming_before)+len(paid_children),
            "actual_used_when_q1_finished": sum((row["provider"] or {}).get("wire_sent_ns") is not None and
                row["provider"]["wire_sent_ns"] < q1["turn_terminal_ns"] for row in attempts) + len(paid_children),
            "casebook_sha256": sha256(RAW_CASEBOOK).hexdigest(), "new_model_turns": 0, "new_scene_calls": 0}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    args = cli.parse_args()
    need(args.generation.isidentifier(), "Do not reuse private replay evidence")
    out = ROOT / "consumer" / args.generation
    out.mkdir(parents=True, exist_ok=False)
    print(put(out / "SUMMARY.json", replay()))
