"""Consolidate original Blender and independent camera observations and validate both archival indexes."""
import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from statistics import median
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OLD=ROOT.parent/"M4-NEAREST-FOCUS-PLANAR-FAN-001"
common_path=ROOT.parent/"M4-NEAREST-FOCUS-COPLANAR-SECTION-001/review/admin/independent_summary.py"
spec=importlib.util.spec_from_file_location("previous_summary",common_path)
common=importlib.util.module_from_spec(spec);spec.loader.exec_module(common)
common.HERE,common.ROOT=HERE,ROOT
custody=common.custody
custody.ROOT=custody.last.ROOT=custody.custody.ROOT=ROOT
custody.HERE=custody.last.HERE=custody.custody.HERE=HERE
read=common.read
def pin(p):return sha256(p.read_bytes()).hexdigest()
def subset(group,ids):
    rows=group["results"]
    return {"ids":ids,"open":sum(rows[k]["pin"]["open"] for k in ids),
        "hits":{a:sum(rows[k][a]["status"]=="complete" and rows[k]["pin"]["open"] for k in ids) for a in ("A","B")},
        "zero_unknown":{a:sum(rows[k][a]["status"]=="unknown" and max(rows[k][a]["frames_target_pixels"])==0 for k in ids) for a in ("A","B")}}
def main(seal):
    builds={a:custody.custody.checked_build(root/"preflight/INSTALL_CUSTODY.json") for a,root in (("A",OLD),("B",ROOT))}
    a,b=(builds[arm]["commit"] for arm in ("A","B"))
    assert a=="7a5cec6a5118d08dcd464a2a1667b588f7fdb7b8" and custody.custody.git("rev-parse",b+"^").decode().strip()==a
    changed=custody.custody.git("diff","--name-only",a,b).decode().splitlines()
    assert changed==["human_eye_plugin/observation_focus.py"]
    formal=common.formal()
    sets={d:common.holdouts(HERE/d) for d in ("","pentagon_control","crease_perturbation","critical_section")}
    mainset=sets[""]
    groups={n:subset(mainset,ids) for n,ids in {
       "all_initial_crease_open_encodings":["g11","g12","g13","g21","g22","g23","g31","g32","g33","g42"],
       "initial_crease_open_without_end_cap_overlap":["g11","g12","g13","g21","g22","g23","g42"],
       "initial_crease_open_with_end_cap_overlap":["g31","g32","g33"],"disjoint_crease":["g41"],
       "true_section_counts":["h10","h12","h13","h16"]}.items()}
    timing={}
    for arm in ("A","B"):
        blocks=[read(HERE/f"REDUCTION_{arm}{i}.json")["milliseconds"] for i in (2,3)]
        timing[arm]={k:median(blocks[0][k]+blocks[1][k]) for k in blocks[0]}
    joint=ROOT/"postflight/FORMAL_AUDIT.json"
    grade=read(joint)
    seed=read(ROOT/"preflight/A_BASELINE_AUDIT.json")
    controls=read(ROOT/"preflight/straight_crease_product_controls/RAW_STAR_CONTROLS.json")
    empirical=read(HERE/"MESH_CAMERA_PROBE.json")
    out={"batch":ROOT.name,"installs":builds,"product_change":changed,"initial_baseline_grade":seed["passed"],
         "joint_grade":grade["passed"],"joint_grade_sha256":pin(joint),"initial_input_custody":read(HERE/"INPUT_CUSTODY.json"),
         "formal":formal,"initial_and_followup_offline_service_sets":sets,"analysis_slices":groups,
         "initial_exact_truth":read(HERE/"BLIND_TRUTH.json"),"corrected_pentagon_truth":read(HERE/"pentagon_control/GEOMETRY.json"),
         "initial_pentagon_check":read(HERE/"EARLY_PAIRING.json"),
         "changed_real_bends":read(HERE/"crease_perturbation/RETAINED_FOLDS.json"),
         "cone_diagnostics":read(HERE/"CAMERA_CONES.json"),"independent_mesh_direction_trial":empirical,
         "middle_section_counterexamples":read(HERE/"critical_section/GROUND_TRUTH.json"),
         "all_removed_source_certificates":read(HERE/"STATION_AUDIT.json"),"exact_reduction_median_ms":timing,
         "cost_method":"A2,B2,B3,A3. One process per block, five interleaved cases, five rounds, forward and reverse. A0 is a separate baseline diagnostic.",
         "independent_local_probes":{a:len(read(HERE/f"DIRECT_{a}.json")) for a in ("A","B")},
         "implementation_direct_controls":sorted(controls["observed"]),
         "independent_software_rasters":sum(sum(x["rasters"].values()) for x in sets.values())+sum(x["software_rasters"] for x in empirical.values()),
         "independent_new_Blender":0,"model_calls":0}
    unit=read(ROOT/"preflight/straight_crease_product_controls/UNIT_CHECKS.json")
    assert unit["passed"] and unit["legacy"]["passed"] and all(v["return_code"]==0 for v in unit["offline_processes"].values())
    out["engineering_regressions"]={k:unit[k] for k in ("legacy","retained_exact_frame_pose_cases","software_raster_total","pre_execution_failed_runs_with_raster")}
    out["grade_calibration"]=read(ROOT/"preflight/GRADER_CALIBRATION_FINAL.json")["passed"]
    assert grade["passed"] and seed["passed"] and out["grade_calibration"]
    if seal:
        out["implementation_archive"],out["review_archive"]=custody.last.supplement()
        custody.last.write(HERE/"INDEPENDENT_METRICS.json",out)
    print(json.dumps({"formal_counts":formal["counts"],"groups":groups,"section_cost_ms":timing,"supplement":out.get("review_archive")},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--seal",action="store_true")
    main(p.parse_args().seal)
