"""Replay the original 084 B wire and fix the inputs for 085. No Blender or model calls."""
import argparse
import base64
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def by_id(path, wanted):
    out = {}
    for line in path.open(encoding="utf-8-sig"):
        row = json.loads(line)
        if row.get("id") in wanted:
            assert row["id"] not in out
            out[row["id"]] = row
    assert set(out) == set(wanted)
    return out


def replay(runs):
    cycle = runs / "M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084"
    b = cycle / "consumer/formal_001/artec_B"
    old = REPO / "verification/m6_cheekward_center_direction_084"
    review = REPO / "verification/m6_cheekward_center_direction_084_review/RESULT.json"
    reviewed = read(review)
    receipts = read(b / "COMBINED_BUSINESS_ATTEMPTS.json")
    wanted = [6, 7, 8, 9, 10, 12, 13]
    providers = {int(r["provider"]["request_id"]): r["provider"] for r in receipts["attempts"]
                 if r.get("provider") and r["provider"].get("admitted")}
    pids = {providers[i]["wrapper_pid"] for i in wanted}
    assert len(pids) == 1 and receipts["registered_cap"] == 18
    wire = b / "service_wire" / str(pids.pop())
    req = by_id(wire / "IN.jsonl", wanted)
    res = by_id(wire / "OUT.jsonl", wanted)
    body = {i: json.loads(next(x["text"] for x in res[i]["result"]["content"] if x["type"] == "text"))
            for i in wanted}
    args = {i: r["params"]["arguments"] for i, r in req.items()}
    pngs = {i: [digest(base64.b64decode(c["data"], validate=True)) for c in res[i]["result"]["content"]
                if c["type"] == "image"] for i in [6, 7]}
    for i in pngs:
        assert pngs[i] == [photo["sha256"] for photo in body[i]["originals"]]
    assert len(pngs[6]) == 2 and pngs[6] == pngs[7]
    proposed = body[6]["next_actions"]["inspect_changed_target_material_point"]["prepare_trial_if_selected"]
    exact = body[10]["next_actions"]["prepare_with_confirmed_strength"]
    assert len(exact) == 1 and proposed["choose_strength"] == [exact[0]["arguments"]["strength"]]
    assert {**proposed["arguments"], "strength": proposed["choose_strength"][0]} == exact[0]["arguments"]
    for k in ("target", "reference", "feature", "preserve"):
        assert args[10][k] == proposed["arguments"][k]
    bind = body[12]["next_actions"]["bind_reconstruct_eye"]["arguments"]
    assert args[13]["region_ref"] == bind["region_ref"]
    assert args[13]["protect"] == [*bind["protect"], "other_skin"]
    assert bind["region_ref"]["source_triangle_indices"] == [73271]
    assert "hard_features" in body[13]["error"]
    f = reviewed["formal"]["artec_B"]
    by_stage = {s["ordinary_ordinal"]: s for s in f["stages"]}
    for idx, rpc in [(5, 6), (6, 7), (7, 8), (8, 9), (9, 10), (12, 13)]:
        assert body[rpc].get("error", body[rpc]["status"]) == by_stage[idx]["result"]
    assert [by_stage[i]["shared_remaining"] for i in (6, 7, 9, 12)] == [6, 5, 3, 0]
    artec = read(old / "CASEBOOK.json")
    wind = read(REPO / "verification/m6_selected_point_reinspection_083/CASEBOOK.json")
    return {
        "cycle_id": "M6-PLUGIN-REFINE-OBSERVATION-TO-TRIAL-085",
        "experiment_only": "The original point is for engineering. Do not supply it or this record to a model.",
        "implementation_head": "d0fd9bfedd6fcfdb26d5d669d4d31512c35c37c1",
        "baseline_084_B": reviewed["products"]["B"], "m4_unchanged": artec["m4_both_arms"],
        "084_wire": {str((wire / n).relative_to(runs).as_posix()): digest((wire / n).read_bytes())
                     for n in ["IN.jsonl", "OUT.jsonl"]},
        "084_review_sha256": digest(review.read_bytes()),
        "observation": {"region_rpc_ids": [6, 7], "boxes_in_original_order": [args[i]["target"]["box"] for i in (6, 7)],
                        "raw_png_sha256_per_reply": list(pngs.values()), "stage_remaining": [6, 5, 3, 0],
                        "stages": ["both regions", "after seam query at Q1 end", "exact-pair reply in Q2", "rejected binding"]},
        "engineering_only": {"point": proposed["arguments"]["target"]["pixel"],
                             "reference_point": proposed["arguments"]["reference"]["pixel"],
                             "source_face": 73271, "feature": args[10]["feature"],
                             "strength_options": proposed["choose_strength"], "explicitly_selected_strength_required": True,
                             "region_and_exact_preparation_arguments_equal_when_strength_selected": True,
                             "wire_difference_mm": body[10]["relative_target_minus_reference"],
                             "comparison_protection": args[10]["preserve"], "native_hard_groups": bind["protect"],
                             "bad_bind_rpc": 13, "original_084_trial_at_this_point": False},
        "formal": {"slot_order": ["artec_B", "artec_A", "wind_B"], "artec_questions": artec["user_input"]["questions"],
                   "first_original_artec": pngs[6][0], "wind_questions": wind["natural_questions"]["wind"],
                   "model": artec["model"], "artec_cap": artec["per_slot"], "wind_write_permission": False}
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=Path, default=Path("D:/HumanEye/runs"))
    ap.add_argument("--check", action="store_true")
    opts = ap.parse_args()
    data = (json.dumps(replay(opts.runs), indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    out = HERE / "CASEBOOK.json"
    if opts.check:
        if out.read_bytes().replace(b"\r\n", b"\n") != data:
            raise SystemExit("085 casebook differs")
    else:
        out.write_bytes(data)
    print(digest(data))
