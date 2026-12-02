"""Check ordinary profile receipts, bound roles, and the frozen cost gate."""
from pathlib import Path

from run037 import ROOT, FREEZE, checked, need, pin, put, read

LIMITS=read(FREEZE)["cost"]
BASE=ROOT/"ordinary_profile/baseline_001/wind_live_open"
FIRST=ROOT/"ordinary_profile/candidate_001"
FINAL=ROOT/"ordinary_profile/candidate_verified"
MATH=ROOT/"numeric_product_001/RESULT.json"
CAPTURE=ROOT/"scoring/prototype_001/RESULT.json"


def value(leaf, name):
    return read(leaf/(name+".json"))["result"]


def clock(leaf, name):
    row=read(leaf/(name+".json"))
    c=row["clock"]
    return {"wall_ns":c["received_ns"]-c["start_ns"],"rx_bytes":c["rx_bytes"],"tx_bytes":c["tx_bytes"],
            "pin":pin(leaf/(name+".json"))}


def same_sections(result, expected, tol):
    if set(result["sections"])!=set(expected["sections"]):
        return False
    for name,row in result["sections"].items():
        target=expected["sections"][name]
        if row["status"]!=target["status"] or abs(row["full_width_mm"]-target["full_width_mm"])>tol:
            return False
        if row["status"]=="unknown":
            if any(key in row for key in ("center_sag_decrease_mm","center_outward_motion_mm")):
                return False
            continue
        for key in ("center_sag_decrease_mm","center_outward_motion_mm","lowest_relative_height_increase_mm"):
            if abs(row[key]-target[key])>tol:
                return False
        for state in ("before","after"):
            actual,reference=row[state],target[state]
            if actual["status"]!="measured" or actual["verified_full_intervals"]!=reference["verified_full_intervals"]:
                return False
            if actual["lowest_source_triangle"]!=reference["lowest_source"]["source_triangle"]:
                return False
            if any(abs(actual[key]-reference[key])>tol for key in (
                    "center_sag_mm","lowest_relative_height_mm","lowest_offset_mm")):
                return False
    return True


def sample(folder,label,expected,tol):
    leaf=folder/label
    row=read(leaf/"RESULT.json")
    need(row["status"]=="verified","Ordinary profile lane did not complete")
    stage=read(checked(row["stage"]))
    capture="ORDINARY_ARCHIVE_REVIEW" if row["kind"]=="archive" else "ORDINARY_REVIEW"
    regular,first,repeat=(value(leaf,name) for name in (capture,"OPT_IN_REVIEW","REPEATED_OPT_IN_REVIEW"))
    before,after=first["local_profile"],repeat["local_profile"]
    media=read(leaf/"MEASURE_MEDIA_AUDIT.json")
    version=read(FIRST/label/"RESULT.json")
    first_stage=read(checked(version["stage"]))
    initial=(first_stage["archive_profile"] if row["kind"]=="archive" else first_stage["profiled"])["local_profile"]
    costs={name:clock(leaf,name) for name in (capture,"OPT_IN_REVIEW","REPEATED_OPT_IN_REVIEW")}
    extra={name:costs[name]["rx_bytes"]-costs[capture]["rx_bytes"] for name in ("OPT_IN_REVIEW","REPEATED_OPT_IN_REVIEW")}
    primary=(row["kind"]=="archive")
    checks={
       "no_healthy_or_written_scope_claim":all(p["reference_target_depth_mm"] is None and p["writes"]==0
                                  and not p["requests_further_edit"] for p in (before,after)),
       "default_request_has_no_new_probe":"local_profile" not in regular,
       "media_unchanged":media["before"]==media["after"],
       "owned_process_closed":row["shutdown"]["status"]=="pass",
       "correct_history_or_active_role":before["binding"]["phase"]==(
                                  "historical_selected_draft" if primary else "active_trial"),
       "same_after_compacting_summary":same_sections(before,initial,tol),
       "proof_budget":max(before["wall_ns"],after["wall_ns"])<=LIMITS["max_additional_proof_ns"],
       "wire_budget":max(extra.values())<=LIMITS["max_extra_reply_bytes"],
       "repeat_preserves_native_measurement":same_sections(before,expected,tol) and same_sections(after,expected,tol)
    }
    if primary:
        checks["guarded_saved_pose"]=before["binding"]["read_only"] is True
    else:
        checks["expired_preview_has_no_geometry_proof"]=read(leaf/"STALE_PROFILE_REVIEW.json")["isError"] is True
        checks["same_scoped_live_draft"]=before["binding"]["preview_ref"]==stage["trial"]["preview_ref"]
    return {"checks":checks,"proof":before,"costs":costs,"added_wire_bytes":extra,
            "actual_case":pin(leaf/"RESULT.json"),"whole_case_wall_ns":row["wall_ns"]}


def main():
    tol=read(FREEZE)["maximum_independent_result_error_mm"]
    math=read(MATH)
    need(len(math["synthetic"])==16,"Frozen analytic denominator altered")
    prot=read(CAPTURE)["cases"]
    resolutions={"wind_live_open":"wind_light","wind_live_midgap":"wind_physical_midgap",
                 "wind_archive_saved":"wind_subtle","face_archive_saved":"face_trial"}
    cases={name:sample(FINAL,name,prot[key]["physics"],tol) for name,key in resolutions.items()}
    ray=cases["wind_live_midgap"]["proof"]
    cases["wind_live_midgap"]["checks"]["intervening_actual_occlusion_refused"]=(
         ray["status"]=="unknown" and all(ray["sections"]["horizontal_radius_div_"+r]["before"]["reason"]==
                                         "foreign_first_layer" for r in ("4","2")))
    wind=cases["wind_live_open"]
    a=(clock(BASE,label) for label in ("MATCHED_READ","MATCHED_REPEAT"))
    b=(wind["costs"][label] for label in ("OPT_IN_REVIEW","REPEATED_OPT_IN_REVIEW"))
    paired=[{"A":x,"B":y,"added_wall_ns":y["wall_ns"]-x["wall_ns"]} for x,y in zip(a,b,strict=True)]
    wind["checks"]["matched_live_wall_budget"]=all(row["added_wall_ns"]<=cap for row,cap in zip(paired,
                (LIMITS["max_additional_first_opt_in_wall_ns"],LIMITS["max_additional_repeat_wall_ns"]),strict=True))
    wind["checks"]["match_same_real_light_draft"]=value(BASE,"ACTUAL_LIGHT_PREVIEW")["evaluated_geometry_sha256"]==value(
                                    FINAL/"wind_live_open","ACTUAL_LIGHT_PREVIEW")["evaluated_geometry_sha256"]
    pass_=all(all(c["checks"].values()) for c in cases.values())
    output=ROOT/"scoring/FINAL.json"
    put(output,{"status":"pass" if pass_ else "failed","cases":cases,"paired_normal_cost":paired,
                "first_wire_failure":pin(ROOT/"ordinary_profile/WIRE_GATE_001.json"),
                "matched_original_without_resubmission":pin(BASE.parent/"BASELINE_RECOVERY.json"),
                "analytic_and_physical_math":pin(MATH),"pure_prototype":pin(CAPTURE),
                "ordinary_profile_renders":0,"ordinary_profile_mutations":0,"model_sessions":0})
    for name,case in cases.items():
        print(name,[k for k,v in case["checks"].items() if not v],case["added_wire_bytes"])
    print(read(output)["status"])
    raise SystemExit(0 if pass_ else 1)


if __name__=="__main__":
    main()
