"""Freeze ordinary 085 receipts, actual model image inputs and the planned 086 questions."""
import argparse
import base64
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
for folder in ("m6_m4_guided_refine_082_review", "m6_selected_point_reinspection_083_review"):
    sys.path.insert(0, str(REPO / "verification" / folder))
from recheck import model_stream, record
from audit_083 import direct_calls, rpc_line

NEEDED = ("closeup_before", "closeup_preview", "portrait_before", "portrait_preview")
ID = "M6-PLUGIN-REFINE-REVIEWED-DRAFT-DECISION-086"
SEED_QUESTION = ("副本里已经有一份眼下试稿。请把同一稿修前、修后的局部和全脸原图放在一起看，"
                 "结合实测，说说凹陷和周围过渡有没有改善、哪里还看不准。由你决定保留另存还是实际撤回。"
                 "请给我能打开复看的四张图，并告诉我最后留下的是哪一稿。如果保留，请给我能打开的文件。")


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def wire_id(slot, call):
    p = call["provider"]
    root = slot / "service_wire" / str(p["wrapper_pid"])
    return {"wrapper_pid": p["wrapper_pid"], "id": p["request_id"],
            **{side.lower() + "_line_sha256": sha(rpc_line(root / (side + ".jsonl"), p["request_id"]))
               for side in ("IN", "OUT")}}


def saved_view(slot, prior):
    calls = direct_calls(slot)
    view = next(c for c in calls if c["op"] == "view_preview")
    b = view["body"]
    raw = view["wire"]["content"]
    rows = b["images"]
    by_role = {}
    for row in rows:
        data = base64.b64decode(raw[row["content_index"]]["data"], validate=True)
        assert row["preview_ref"] == view["args"]["preview_ref"]
        assert sha(data) == row["sha256"] and len(data) == row["bytes"]
        assert row["evaluated_geometry_sha256"] == b["base_geometry_sha256" if row["state"] == "before" else "evaluated_geometry_sha256"]
        by_role[row["role"]] = row["sha256"]
    frame = next(f for f in model_stream(slot) if f["turn"] == view["turn"]
                 and f["at_ns"] >= view["provider"]["wire_returned_ns"]
                 and f["images"] == [r["sha256"] for r in rows])
    pub = b["originals_delivery"]["files"]
    for item in pub:
        assert item["markdown_link"] and sha(Path(item["path"]).read_bytes()) == by_role[item["role"]]
    linked = [p["role"] for p in pub]
    missing = [r for r in NEEDED if r not in linked]
    assert missing == ["portrait_before"] and by_role["portrait_before"] not in [p["sha256"] for p in pub]
    win = record(slot / "MODEL_WINDOW.json")
    clock = round((frame["at_ns"] - win["begin_ns"]) / 1e9, 6)
    remain = prior["photos"]["remaining_business"]
    nested = record(slot / "INTERNAL_M4_BUSINESS.json")["nested_calls"]
    actual_used = view["ordinal"] + sum(n["parent"] <= view["ordinal"] for n in nested)
    assert clock == prior["photos"]["in_model_s"] and 18 - actual_used == remain
    after = [c["op"] for c in calls if c["ordinal"] > view["ordinal"]]
    out = {"picture_rpc": wire_id(slot, view), "in_model_s": clock, "scene_calls_remaining_at_photos": remain,
           "actual_picture_blocks": len(rows), "different_pngs": len(set(by_role.values())),
           "requested_roles_received": {r: by_role[r] for r in NEEDED}, "published_roles": linked,
           "missing_user_originals": missing, "observed_model_operations_after_view": after,
           "formal_turn_status": prior["turns"], "center_outward_mm": prior["center_lift_mm"]}
    if slot.name == "artec_A":
        assert after == ["review", "commit"]
        c = calls[-1]
        assert c["body"]["reopen"] == "verification_pending"
        assert c["body"]["next_actions"]["verify_saved"]["arguments"]["op"] == "verify_delivery"
        assert sha(Path(c["body"]["path"]).read_bytes()) == c["body"]["saved_sha256"]
        out.update(model_saved_file_sha256=c["body"]["saved_sha256"], save_rpc=wire_id(slot, c),
                   save_receipt_in_model_s=prior["saved_receipt_in_model_s"], ordinary_reopen_in_slot=False)
    else:
        assert after == [] and not list((slot / "delivery").glob("*.blend"))
        out.update(model_saved_file_sha256=None, explicit_rollback=False)
    return out


def freeze(runs):
    prev = REPO / "verification/m6_observation_to_trial_085"
    review = REPO / "verification/m6_observation_to_trial_085_review/RESULT.json"
    report = record(review)
    old = record(prev / "CASEBOOK.json")
    base = runs / old["cycle_id"] / "consumer/formal_001"
    pairs = {name: saved_view(base / name, report["formal"][name]) for name in ("artec_A", "artec_B")}
    assert [p["scene_calls_remaining_at_photos"] for p in pairs.values()] == [7, 2]
    wind_slot = base / "wind_B"
    wind = direct_calls(wind_slot)[-1]
    b = wind["body"]
    counts = {k: [b[k]["coverage"]["paired_same_material_location"], b[k]["coverage"]["attempted"]]
              for k in ("target", "reference")}
    assert list(counts.values()) == [[0, 81], [0, 81]] and b["repair_direction"]["status"] == "unknown"
    assert not b["observation_to_trial"]["candidates"] and b["writes"] == 0
    original_formal = old["formal"]
    return {"cycle_id": ID, "implementation_start": "bc07818dc4ff0954d103bbad171f260419647a57",
            "baseline_product": report["products"]["B"], "unchanged_m4": old["m4_unchanged"],
            "085_review_sha256": sha(review.read_bytes().replace(b"\r\n", b"\n")),
            "requested_picture_roles": list(NEEDED), "085_artec": pairs,
            "085_wind": {"rpc": wire_id(wind_slot, wind), "cross_version_coverage": counts,
                         "within_draft_stations": [b[k]["section"]["covered"] for k in ("target", "reference")],
                         "repair_direction": b["repair_direction"], "model_recommended_flattening":
                         report["formal"]["wind_B"]["model_recommended_flattening"]},
            "engineering_seed_only": {"native_face": 73271, "strength": "moderate", "origin": old["engineering_only"]},
            "formal": {"slot_order": ["prepared_A", "prepared_B", "end_to_end_B", "wind_B"],
                       "prepared_question": SEED_QUESTION, "prepared_each": {"turns": 1, "scene_calls": 6,
                       "wall_s": 240, "new_trials": 0, "initial_live_previews": 1},
                       "end_to_end_and_wind": {k: original_formal[k] for k in ("artec_questions", "wind_questions",
                                                      "first_original_artec", "model", "artec_cap", "wind_write_permission")},
                       "end_to_end": {"turns": 2, "scene_calls": 18, "wall_s": 480, "new_trials": 1},
                       "wind": {"turns": 1, "scene_calls": 18, "wall_s": 480, "new_trials": 0}}}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--runs", type=Path, default=Path("D:/HumanEye/runs"))
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    data = (json.dumps(freeze(args.runs), ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    out = HERE / "CASEBOOK.json"
    if args.check:
        if out.read_bytes().replace(b"\r\n", b"\n") != data:
            raise SystemExit("086 casebook differs")
    else:
        out.write_bytes(data)
    print(sha(data))
