"""Verify frozen 033 denominators and report the final isolated acceptance gates."""
from pathlib import Path

from run033 import ROOT, pin, put, read

CHECKS = {}
FAMILIES = ("face", "richie")
COUNTS = {"face": 68, "richie": 3}
VARIANTS = ("open", "point_only", "wide", "nearby_only", "center_only")


def require(name, condition):
    CHECKS[name] = bool(condition)


def target_unknown(value):
    target = value["detected_target"]
    return (target["classification"] == "unknown" and target["within_authorized_write_support"] is False
            and target["signed_residual_mm"] is None and target["before_signed_residual_mm"] is None
            and target["residual_change_mm"] is None and value["target_changed_native"] is False
            and value["target_vertex"] not in value["forecast"].get("writable_vertices", [])
            and value["target_movement_mm"] == 0)


def visible_equal(value):
    current = value["detected_target"]
    before = current["before_source_face_witness"]
    after = current["source_face_witness"]
    return (value["independent_target_visibility"] == dict.fromkeys(("before", "after"), "visible_native_position")
            and before is not None and after is not None and current["before_signed_residual_mm"] is not None
            and current["signed_residual_mm"] is not None and current["residual_change_mm"] is not None)


def evaluate(report, history):
    old, new = (report[arm]["controls"] for arm in ("A", "B"))
    all_cases = {f + ":" + s for f in FAMILIES for s in VARIANTS}
    all_cases |= {"face:boundary_covered", "face:boundary_clear"}
    extras = {"face:external", "face:occluded", "face:wrong_layer", "face:no_reference"}
    require("ordinary_frozen_denominator", set(old)==all_cases and set(new)==all_cases|extras)
    require("ordinary_resources_released", all(x["owned_gui"]["status"] == "pass"
                                               for rows in (old,new) for x in rows.values()))
    require("normal_stdio_reaped", all(x["closed_clients"].get("ordinary",{}).get("exit_code")==0
            and all(h["reader_closed"] and h["exit_code"]==0 and not h["forced"] for h in x["closed_clients"].values())
            for rows in (old,new) for x in rows.values()))
    require("no_control_delivery", not any(x["deliveries"] for x in old.values())
             and not any(x["deliveries"] for name,x in new.items() if ":open" not in name))
    for family in FAMILIES:
        def row(case):
            return new[family+":"+case]

        initial = old[family+":point_only"]
        require(family+"_old_actual_hidden_motion",
                initial["independent_target_visibility"]["before"]=="unknown_foreign_foreground"
                and initial["target_changed_native"] and initial["target_movement_mm"] > 0.1)
        for kind in ("point_only", "wide"):
            item = row(kind)
            require(family+"_"+kind+"_unknown_and_unchanged",
                    item["independent_target_visibility"]["before"]=="unknown_foreign_foreground"
                    and target_unknown(item))
        for kind in ("open","nearby_only"):
            item = row(kind)
            require(family+"_"+kind+"_not_overblocked", visible_equal(item)
                    and item["changed_native_vertices"]==COUNTS[family] and item["target_changed_native"])
        item = row("open")
        require(family+"_open_full_geometry_and_reopen", item["status"]=="saved_verified"
                and item["equal_to_prior_032_all_evaluated_coordinates"] and item["equal_to_prior_032_move_count"]
                and item["authored_and_evaluated_ids_match"] and item["source_vertex_changes"]==0
                and not item["hard_changes"] and not item["outside_changes"] and len(item["deliveries"])==1
                and item["motion"]["moved_inside_inspection"]==COUNTS[family]
                and item["classification"]["changed_with_both_witnesses"]==COUNTS[family]
                and item["scoped_coordinate_checks"]["status"]=="pass")
        require(family+"_unchanged_initial_center_guard",
                old[family+":center_only"]["status"] == row("center_only")["status"] == "bind_refused")

    covered, clear = (new["face:boundary_"+kind] for kind in ("covered", "clear"))
    require("boundary_covered_witness", covered["target_vertex"]==7761
            and covered["independent_target_visibility"]["before"]=="unknown_foreign_foreground"
            and target_unknown(covered))
    require("boundary_clear_witness", clear["target_vertex"]==7761 and visible_equal(clear))
    exterior = new["face:open"]["exterior_7030"]
    require("exterior_preexisting_vs_actual_edit", exterior["previous"]["classification"]=="remaining_dent"
            and not exterior["changed_in_trial"]
            and new["face:external"]["status"]=="external_edit_refused"
            and new["face:external"]["external_edit_changed"]==[7030])
    require("original_wide_guard_8061", new["face:occluded"]["status"]=="occluded_point_unknown"
            and new["face:occluded"]["broad_8061"]["classification"]=="unknown")
    require("strict_and_missing_or_wrong_layer", new["face:open"]["tools"]["STRICT_WRITE"]["status"]=="no_repair"
            and new["face:no_reference"]["status"]=="missing_reference_preserved"
            and new["face:wrong_layer"]["status"]=="wrong_layer_refused")
    require("fresh_writes_only_with_paired_proof", all(
        item["authored_and_evaluated_ids_match"] and item["source_vertex_changes"]==0 and not item["hard_changes"]
        and not item["outside_changes"] and item["classification"]["changed_with_both_witnesses"]==item["changed_native_vertices"]
        for item in new.values() if item.get("changed_native_vertices")))

    full_reads = {k:v["independent_point_audit"] for k,v in new.items() if v.get("independent_point_audit")}
    if full_reads:
        require("independent_rays_and_native_point_addresses", len(full_reads)==10 and all(
                not any(evidence[key] for key in ("structural_failures", "confirmed_behind",
                        "independently_visible_but_missing", "published_with_nonconfirming_independent_ray"))
                for reading in full_reads.values() for evidence in reading.values()))
    if history is not None:
        for f in FAMILIES:
            a,b = history[f]["A"], history[f]["B"]
            require(f+"_history_center_no_false_diagnosis", a.get("target_depth_mm") is not None
                    and b.get("target_depth_mm") is None and b.get("before_target_depth_mm") is None
                    and b.get("change_mm") is None and b.get("classification")=="unknown")
    return {"status": "pass" if all(CHECKS.values()) else "failed", "checks": CHECKS,
            "passed": sum(CHECKS.values()), "denominator": len(CHECKS),
            "history_read": history is not None, "model_sessions": 0, "paid_api_calls": 0}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--history", type=Path)
    args = parser.parse_args()
    verdict = evaluate(read(args.summary), read(args.history) if args.history else None)
    put(args.out, {**verdict, "summary": pin(args.summary),
                   "history": pin(args.history) if args.history else None})
    print(verdict)
