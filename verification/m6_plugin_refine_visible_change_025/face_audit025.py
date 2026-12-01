"""Reconcile the one Face strength test against exact, sealed native data."""
from __future__ import annotations

import argparse
from pathlib import Path

from face025 import PRODUCT, ROOT, old, protection


def audit(leaf, path):
    result=old.read(leaf/"RESULT.json")
    fixed=old.read(leaf/"FROZEN.json")
    old.need(result["status"]=="candidate_saved_verified" and result["model_gate"]
             and result["product"]==fixed["product"]==PRODUCT and result["model_sessions"]==0,
             "This auditor only qualifies an accepted, independently opened engineering file")
    source=old.read(old.repair.checked(fixed["history"]["light_independent_score"]))
    chosen=old.read(leaf/"INDEPENDENT_SCORE.json")
    light, moderate, original=(old.read(leaf/(t+".json"))["business"]
                               for t in ("LIGHT_MEASURE","ACTIVE_MEASURE","BEFORE"))

    def matched(record):
        return {(r["vertex"], r["zone"]) for r in record["points"]
                if r["zone"]=="permitted_write_region" and r["classification"]!="unmatched"}

    permanent=matched(original)
    old.need(permanent==matched(light)==matched(moderate) and len(permanent)==210
             and source==chosen["archived_light"],"Point cohort or archived light differs")
    body=lambda name: old.read(leaf/(name+".json"))["business"]
    readback=old.read(leaf/"VERIFICATION_FIRST.json")
    verify=readback["body"]["verification"]
    independent=old.read(old.repair.checked(chosen["scoring_reopen"]["proof"]))
    old.need(len({result["gui_close"]["pid"],verify["process"]["pid"],independent["pid"]})==3,
             "Physical editing, product reopen and scoring no longer have independent processes")
    old.need(protection(body("LIGHT_REVIEW")) and protection(body("PHYSICAL_REVIEW"))
             and body("LIGHT_REVERT")["base_evaluated_geometry_exact"]
             and old.read(leaf/"EXPIRED_LIGHT_READ.json")["client_error"], "Gate or actual restore failed")

    captures={}
    for label in ("LIGHT_VIEW","VIEW"):
        stage=body(label)
        roles={}
        for item in stage["images"]:
            png=old.pin(leaf/f"{label}_{item['role']}.png")
            old.need(png["sha256"]==item["sha256"] and png["bytes"]==item["bytes"],
                     "Normal image delivery bytes changed")
            roles[item["role"]]={"receipt":item,"png":png}
        old.need(len(roles)==6,"The whole-face and two local pairs were incomplete")
        captures[label]={"roles":roles,"work":stage["work"],"bytes_total":sum(a["png"]["bytes"] for a in roles.values())}
    roles_a,roles_b=(captures[name]["roles"] for name in ("LIGHT_VIEW","VIEW"))
    old.need(all(roles_a[q]["receipt"]["camera"]==roles_b[q]["receipt"]["camera"] for q in roles_a)
             and all(roles_a[q]["png"]["sha256"]==roles_b[q]["png"]["sha256"]
                     for q in roles_a if q.endswith("_before")), "Compared images used different sources or cameras")
    old.need(body("REOPENED_MEASURE")["target_depth_mm"]==moderate["target_depth_mm"]
             and body("REOPENED_MEASURE")["statistics"]==moderate["statistics"],
             "Saved measurement differs from preview")
    calls=("BOUND","BEFORE","LIGHT","LIGHT_MEASURE","LIGHT_REVIEW","LIGHT_VIEW","LIGHT_REVERT","REVERTED_MEASURE",
           "MODERATE","ACTIVE_MEASURE","EXPIRED_LIGHT_READ","PHYSICAL_REVIEW","VIEW","SAVE","REOPENED_MEASURE")
    phases={x:old.read(leaf/(x+".json"))["wall_ns"] for x in calls}
    phases["VERIFY_DELIVERY"]=readback["clock"]["received_ns"]-readback["clock"]["start_ns"]
    phases["INDEPENDENT_SCORING_BLENDER"]=old.read(leaf/"independent_native_scoring/PROCESS.json")["wall_ns"]
    leftover=result["wall_ns"]-sum(phases.values())
    old.need(leftover>=0,"Cost stages overlap")
    checks=body("PHYSICAL_REVIEW")["checks"]
    phys=checks["contact_and_face_orientation"]
    old.put(path,{"status":"pass","model_admission_qualified":True,"engineering_only":True,"paid_calls":0,
                  "input_plan":old.pin(leaf/"FROZEN.json"),"result":old.pin(leaf/"RESULT.json"),
                  "verified_moderate_delivery":result["delivery"],"captured_views":captures,
                  "independent_score":old.pin(leaf/"INDEPENDENT_SCORE.json"),"same_writable_count":len(permanent),
                  "edge_gradient":chosen["moderate"]["actual_edge_gradient"],
                  "physical":{"changed_faces_checked":phys["flips"]["checked"],"flips":phys["flips"]["fail_count"],
                              "new_crossings":phys["contacts"]["new_penetration_count"],
                              "new_boundary_contacts":phys["contacts"]["new_boundary_touch_count"],
                              "unknown":phys["contacts"]["unknown_pair_count"],"authored_normals_no_change":
                              checks["authored_corner_normals_unchanged"]},
                  "improvement":chosen["improvement_over_light"],
                  "cost":{"wall_ns":result["wall_ns"],"nonoverlap_calls_and_worker_ns":phases,
                          "setup_capture_closure_and_other_ns":leftover,
                          "native_reopen_worker_subset_ns":verify["process"]["duration_ns"]},
                  "model_prearm":{"use_frozen_row":True,"first_preview":"light","one_model_alternate":"moderate",
                                  "replace_from_same_armed_original":True,"attach_scope_and_active_preview_ref":True}})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path,nargs="?",default=ROOT/"face_engineering_001")
    parser.add_argument("output",type=Path,nargs="?",default=ROOT/"FACE_025_ENGINEERING.json")
    variables=parser.parse_args()
    audit(variables.folder,variables.output)
