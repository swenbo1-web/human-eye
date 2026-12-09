"""Check native scope, writer receipts and actual dose in the closed trials."""
from pathlib import Path

import numpy as np

from stage093 import A, BASE, INDEX, ROOT, ensure, exact, pin, put, read


B = "26b3f32883548cb24eec5f5ada8c160c4e968973"


def leaf(generation, lane="same_side"):
    return ROOT / "engineering" / generation / lane


def closed(directory, commit):
    result = read(directory / "RESULT.json")
    owner = result["closed"]
    ensure(result["source_unchanged"] and owner["process_reaped"] and owner["exit_code"] == 0
           and not owner["released_port"]["any_listener"], "Native owner or source custody failed")
    ensure(read(exact(result["product"]))["product"]["commit"] == commit, "Unexpected fixed product")
    status = read(directory/"stdio/CLOSED.json")
    ensure(status["reader_closed"] and not status["forced"], status)
    return result


def rec(directory, role):
    path = directory / (role + ".json")
    body = read(path)
    return body["value"], {"receipt":pin(path),"wall_ns":body["wall_ns"],
                            "text_utf8_bytes":body["text_utf8_bytes"],"image_count":body["image_count"]}


def actual_saved(generation, commit):
    directory = leaf(generation)
    result = closed(directory, commit)
    ensure(result["status"]=="trial_saved" and result["physical_checks_passed"], result["status"])
    metrics = {}
    selected = {}
    for op in ("ACTUAL_EXACT_REGISTERED_POINTS", "GENUINE_MEDIUM_PREPARATION", "ORDINARY_MEDIUM_PREVIEW",
               "SAME_DRAFT_NEUTRAL_ORIGINALS", "ACTUAL_CONTACT_ORIENTATION_AND_PROTECTION", "ACTUAL_RETAIN_AND_VERIFY"):
        selected[op], metrics[op] = rec(directory,op)
    preparing, draft, review, save = [selected[role] for role in ("GENUINE_MEDIUM_PREPARATION",
        "ORDINARY_MEDIUM_PREVIEW","ACTUAL_CONTACT_ORIENTATION_AND_PROTECTION","ACTUAL_RETAIN_AND_VERIFY")]
    ensure(preparing["writes"]==0 and preparing["trial_attempts_remaining"]==1 and save["verified"]
           and review["checks"]["status"]=="pass" and draft["deformation_visibility"]["status"]=="clear", "Safety sequence")
    ensure(result["independent_native"]["keys"]["toggle_restored_exact"] and exact(result["delivery"]).is_file(), "Native cold")
    photos = {role: pin(exact(item)) for role,item in result["images"].items()}
    ensure(set(photos)=={"closeup_before","closeup_preview","portrait_before","portrait_preview"}, photos)
    with (np.load(directory/"ACTUAL_NATIVE_BEFORE.npz",allow_pickle=False) as base,
          np.load(directory/"ACTUAL_NATIVE_PREVIEW.npz",allow_pickle=False) as final):
        ensure(np.array_equal(base["faces"], final["faces"]), "Actual native topology changed")
        displacement = final["world_mm"] - base["world_mm"]
    motion = np.linalg.norm(displacement,axis=1)
    point_ids = np.flatnonzero(motion)
    ensure(set(point_ids) <= set(read(INDEX)["public_permit"]["licensed"]), "A vertex outside the old permit moved")
    fold = draft["surface_estimate"]["continuous_stroke"]
    return {"result":pin(directory/"RESULT.json"),"phases":metrics,"scope":pin(directory/"ARMED_EFFECTIVE.json"),
            "after":result["independent_native"],"same_draft_four_originals":photos,
            "actual_native_arrays":{"before":pin(directory/"ACTUAL_NATIVE_BEFORE.npz"),
                                    "active":pin(directory/"ACTUAL_NATIVE_PREVIEW.npz")},
            "dose_total_mm":float(motion.sum()),"dose_peak_mm":float(motion.max()),
            "moves":[{"vertex":int(i),"delta_scene_mm":displacement[i].tolist(),"length_mm":float(motion[i])} for i in point_ids],
            "source_pair_visibility":draft["surface_estimate"]["same_side_history"].get("material_vertex_visibility"),
            "continuous_stroke_before_and_after_native":fold,
            "ordinary_contact_and_orientation":review["checks"]["contact_and_face_orientation"],
            "stdio":pin(directory/"stdio/RX.jsonl"),"host_wall_ns":result["wall_ns"]}


def guard_data(generation, case):
    directory = leaf(generation,case)
    result = closed(directory,B)
    ensure(result["status"]=="ordinary_editable_guards_pass" and result["native_equal_after_refusals"]
           and not list((directory/"delivery").glob("*.blend")),result)
    roles = {"healthy":["NO_RESOLVABLE_HEALTHY_OR_LIGHT_DEPTH"],
             "relit":["NO_RESOLVABLE_HEALTHY_OR_LIGHT_DEPTH"],
             "opposite":["NO_OPPOSITE_REPAIR_AUTHORITY"],
             "same_side":["WRONG_SESSION_HAS_NO_AUTHORITY","WRONG_HISTORICAL_MATERIAL_POINT",
                          "FOREGROUND_PREPARATION_REFUSED"]}[case]
    ordinary = {}
    for role in roles:
        body, stamp = rec(directory,role)
        ensure(body["status"] in ("rejected","error") and not body.get("writes",0), body)
        ordinary[role] = {"reason":body.get("reason",body.get("error")),"remaining_stock":body.get("trial_attempts_remaining"),
                          "physical_writes":0,**stamp}
    return {"result":pin(directory/"RESULT.json"),"refusals":ordinary}


def final_stale():
    directory = leaf("b_recovery_stale_002")
    result = closed(directory,B)
    denial, first = rec(directory,"ACTUAL_DECISION_REFUSED_WITH_EXTERNAL_CHANGE")
    further, second = rec(directory,"CURRENT_PICTURES_AFTER_PRIVATE_TRANSFORM_RESTORED")
    ensure(denial["status"]=="error" and "external_edit" in denial["error"]
           and not denial.get("host_mutation_started") and further["status"]=="error"
           and "external_edit" in further["error"] and not list((directory/"delivery").glob("*.blend")),denial)
    active = read(directory/"ACTUAL_ACTIVE_MEDIUM.json")
    after = read(directory/"ACTIVE_KEYS_UNCHANGED_AFTER_EXTERNAL_CASE.json")
    ensure(active["response"]==after["response"], "Native active draft changed across external guard")
    return {"result":pin(directory/"RESULT.json"),"real_save_refused":first,"dirty_state_follow_up_refused":second,
            "active_layer_held":pin(directory/"ACTIVE_KEYS_UNCHANGED_AFTER_EXTERNAL_CASE.json"),
            "external_transform_survived_refused_save":pin(directory/"READ_OUTSIDE_MOVE_AFTER_REFUSAL.json"),
            "no_file_written":True,"revert_not_claimed_on_stale_scope":True,
            "first_no_originals_attempt_preserved":pin(leaf("b_recovery_stale")/"RESULT.json")}


def main():
    arms = {label:actual_saved(generation,commit) for label,generation,commit in (
        ("A","a_native",A),("B_peak","b_recovery_peak",B),("B_total","b_recovery_total",B))}
    baseline = read(BASE/"BASELINE.json")["lee_cold_baseline"]
    earlier = {name:pin(leaf(name)/"RESULT.json") for name in ("b_peak","b_total")}
    for label,item in arms.items():
        item["moved_overlap_with_a"] = len({row["vertex"] for row in item["moves"]} &
                                             {row["vertex"] for row in arms["A"]["moves"]})
        item["actual_total_matches_a_with_native_roundoff"] = (
            abs(item["dose_total_mm"]-arms["A"]["dose_total_mm"]) <= baseline["same_total_roundoff_mm"])
        item["actual_peak_matches_a_with_native_roundoff"] = (
            abs(item["dose_peak_mm"]-arms["A"]["dose_peak_mm"]) <= baseline["same_peak_roundoff_mm"])
    negatives = {case:guard_data("b_recovery_controls",case) for case in ("healthy","relit","opposite")}
    frame = {"status":"physical_trials_and_editable_no_write_controls_closed","lock":pin(INDEX),"actual_arms":arms,
             "first_retained_archive_admission_refusals":earlier,"complete_archive_native_inventory":pin(
                 ROOT/"engineering/archive_probe_002/NATIVE_ARCHIVE_INVENTORY.json"),
             "negatives":negatives,"actual_foreground_wrong_pair_session":guard_data("b_recovery_guards","same_side"),
             "post_review_external_change":final_stale(),
             "updated_candidate":B,"independent_quality_gate":"Separate cold readback and withheld-line scoring."}
    print(put(ROOT/"ENGINEERING_LEE_093.json",frame),flush=True)


if __name__=="__main__":
    main()
