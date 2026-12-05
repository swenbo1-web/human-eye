"""Check true native/stdio evidence for the selected preparation and both outcomes."""
from pathlib import Path

import numpy as np

from check081 import ROOT, ensure, pin, put, read
from prepare081 import A_COMMIT
from candidate081 import ARCHIVE_080
from audit080 import draft_images, received_images, same_native_arrays
from audit079 import calls


def proof_for_slot(leaf, save):
    result = read(leaf / "RESULT.json")["engineering"]
    prep = read(leaf / "ONE_REAL_PREPARATION.json")
    original = read(leaf / "TWO_BOX_ORIGINALS.json")["value"]
    original_delivery = received_images(leaf, "TWO_BOX_ORIGINALS", original["originals"])
    facts = prep["value"]
    ensure(facts["status"] == "prepared" and facts["trial_attempts_remaining"] == 1 and
           facts["moved_vertex_count"] == facts["writes"] == 0 and prep["image_count"] == 0, prep)
    ensure(facts["selection"]["target"]["source"] == "current" and
           facts["selection"]["reference"]["source"] == "historical" and
           facts["selection"]["target"]["triangle"] == facts["selection"]["reference"]["triangle"] and
           facts["assessment"]["reference_basis"] == "selected_comparison" and
           facts["preparation"]["prebind_relation_ref"] != facts["preparation"]["bound_relation_ref"] and
           all(count > 0 for count in facts["protection"]["hard_vertex_counts"].values()), facts)
    phase = facts["preparation"]["stages"]
    ensure(set(phase) == {"point_compare", "locate", "source_region", "bind", "bound_compare", "assess"} and
           all(isinstance(row["wall_ns"], int) and row["wall_ns"] >= 0 and row["status"] for row in phase.values()), phase)
    trial = read(leaf / "TRIAL_VIA_EXACT_RETURNED_ACTION.json")
    ensure(trial["request"] == facts["next_actions"]["preview"]["arguments"] and
           trial["request"]["relation_ref"] == facts["preparation"]["bound_relation_ref"], trial)
    historical = trial["value"]["surface_estimate"]["same_side_history"]
    ensure(historical["guided_reference_relation_ref"] == trial["request"]["relation_ref"], historical)
    pictures = draft_images(leaf)
    score = result["score"]
    ensure(score["scored_faces"] == 524 and score["rms_gain_mm"] > 0 and
           score["unlicensed_vertices_moved"] == 0 and score["original_normal_vertices_moved"] == 0 and
           score["adjacent_edge_evidence"]["status"] == "passed" and score["actual"]["excess_outward_area_mm2"] == 0 and
           result["review"]["checks"]["contact_and_face_orientation"]["status"] == "pass" and
           all(count == 0 for mask in score["hard_protected_moves"].values() for count in mask.values()), score)
    if save:
        out = result["delivery"]
        ensure(pin(Path(out["path"])) == out and result["verify_delivery"]["verified"], out)
        cold = result["independent_native"]
        with np.load(cold["native"]["path"], allow_pickle=False) as reread, \
                np.load(leaf / "ACTUAL_NATIVE_PAIR.npz", allow_pickle=False) as live:
            convert = float(cold["units_m"]) * 1000
            ensure(np.array_equal(reread["world"] * convert, live["world_mm"]) and
                   np.array_equal(reread["off_world"] * convert, live["zero_mm"]) and
                   np.array_equal(reread["faces"], live["faces"]), "Cold independent file disagrees with live")
    else:
        ensure(result["exact_rollback"] and same_native_arrays(leaf / "ACTUAL_NATIVE_BEFORE.npz",
               leaf / "ACTUAL_NATIVE_RESTORED.npz", ("world_mm", "faces")), "Clean rollback not found")
        ensure(result["retry_same_prepared_credential"] and result["controls"]["partial_failure"]
               ["existing_location_credential_reusable"], result["controls"])
        ensure(result["controls"]["partial_failure"]["native_failure"]["failed_stage"] == "assess" and
               read(leaf / "APPLICATION_REPLY_LOSS_SIMULATION.json")["preview_used_only_retrieved_credential"],
               "Failed preparation recovery/lost-response repeat was not qualified")
    return {"original_png": original_delivery, "preparation": pin(leaf / "ONE_REAL_PREPARATION.json"),
            "preparation_body_utf8_bytes": prep["text_utf8_bytes"], "prepared_round_trip_ns": prep["wall_ns"],
            "prepare_native_stages": phase, "photos": pictures, "outcome": result}


def audit(generation):
    directory = ROOT / "engineering"
    slots = {}
    for file in sorted(directory.glob("*/*/RESULT.json")):
        result = read(file)
        ensure(result["closed"]["status"] == "pass" and result["source_unchanged"], file)
        record = {k: result[k] for k in ("status", "wall_ns", "host_ready_ns", "stdio_ready_ns")}
        slots[file.parent.relative_to(directory).as_posix()] = {**record, "result": pin(file),
                 "closed_stdio": pin(file.parent / "stdio/CLOSED.json"), "product": result["product"], "calls": calls(file.parent)}
    base = directory / "a01/A_artec"
    b_artec, b_save, b_wind, b_legacy = [directory / generation / ("B_" + case)
                                        for case in ("artec", "save", "wind", "legacy")]
    a = read(base / "RESULT.json")
    ensure(read(a["product"]["path"])["product"]["commit"] == A_COMMIT and a["status"] == "passed", a)
    target = read(b_artec / "RESULT.json")["product"]
    for slot in (b_artec, b_save, b_wind, b_legacy):
        result = read(slot / "RESULT.json")
        ensure(result["product"] == target and result["status"] == "passed", result)
    rollback, saved = proof_for_slot(b_artec, False), proof_for_slot(b_save, True)
    old = ARCHIVE_080 / "engineering/b02/B_artec/ACTUAL_NATIVE_PAIR.npz"
    keys = ("world_mm", "zero_mm", "faces")
    ensure(same_native_arrays(b_artec / "ACTUAL_NATIVE_PAIR.npz", old, keys) and
           same_native_arrays(b_save / "ACTUAL_NATIVE_PAIR.npz", old, keys), "Same action differed from 080's real draft")
    put(ROOT / "ENGINEERING.json", {"status": "passed", "slots": slots, "candidate": target,
        "baseline_six_phase": a["engineering"], "existing_manual_flow": read(b_legacy / "RESULT.json")["engineering"],
        "prepared_rollback": rollback, "prepared_save": saved, "wind": read(b_wind / "RESULT.json")["engineering"],
        "ordinary_real_native_080_exact": True, "080_native_controls": pin(old)})


if __name__ == "__main__":
    from sys import argv

    audit(argv[1] if len(argv) > 1 else "b01")
