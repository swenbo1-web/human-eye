"""Assemble the independent Blender, holdout, source identity and wall-clock audit from original files."""
import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from statistics import median
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OLD=ROOT.parent/"M4-NEAREST-FOCUS-COPLANAR-SECTION-001"
prev=OLD/"review/admin/independent_summary.py"
spec=importlib.util.spec_from_file_location("previous_independent_summary",prev)
common=importlib.util.module_from_spec(spec);spec.loader.exec_module(common)
common.HERE=HERE;common.ROOT=ROOT
custody=common.custody
custody.ROOT=custody.last.ROOT=custody.custody.ROOT=ROOT
custody.HERE=custody.last.HERE=custody.custody.HERE=HERE
read=common.read
def pin(path):return sha256(path.read_bytes()).hexdigest()

def report(seal):
    builds={arm:custody.custody.checked_build(root/"preflight/INSTALL_CUSTODY.json") for arm,root in (("A",OLD),("B",ROOT))}
    a,b=(builds[arm]["commit"] for arm in ("A","B"))
    assert a=="8cde571998d413ca847749ee61a73ff3b487f0fa" and a==custody.custody.git("rev-parse",b+"^").decode().strip()
    changes=custody.custody.git("diff","--name-only",a,b).decode().splitlines()
    assert changes==["human_eye_plugin/observation_focus.py"]
    path=ROOT/"postflight"/"FORMAL_AUDIT.json"
    formal=common.formal()
    independent=common.holdouts(HERE)
    ulp=common.holdouts(HERE/"ulp_controls")
    times={}
    for arm in ("A","B"):
        batches=[read(HERE/f"REDUCTION_{arm}{n}.json")["milliseconds"] for n in (0,1)]
        times[arm]={k:median(batches[0][k]+batches[1][k]) for k in batches[0]}
    checks={arm:read(HERE/("LOCAL_CONTROLS_"+arm+".json")) for arm in ("A","B")}
    out={"batch":ROOT.name,"derived_formal_file_sha256":pin(path),"derived_formal_passed":read(path)["passed"],
         "original_baseline_grade":read(ROOT/"preflight/A_BASELINE_AUDIT.json"),
         "original_joint_grade":read(ROOT/"postflight/FORMAL_AUDIT_CONTEXT_FAILURE.json"),
         "context_custody":read(ROOT/"postflight/DERIVED_AUDIT_CUSTODY.json"),
         "installs":builds,"changed_files":changes,"formal_Blender":formal,"independent_service":independent,
         "controlled_crease_comparison":common.holdouts(HERE/"crease_companion"),"crease_source_proof":read(HERE/"crease_companion/CREASE_TOPOLOGY.json"),
         "one_float_step_service":ulp,"real_folds_retained":read(HERE/"ulp_controls/RETAINED_FOLDS.json"),
         "exact_surface_partition_and_rays":read(HERE/"TRUTH.json"),"input_pin":read(HERE/"INPUT_CUSTODY.json"),
         "complete_mesh_station_certificates":read(HERE/"STATION_AUDIT.json"),"independent_local_controls_count":{a:len(v) for a,v in checks.items()},
         "section_reduction_median_ms_ten_samples":times,"model_calls":0,"new_Blender_sessions_for_independent_review":0}
    previous=read(ROOT/"preflight/planar_fan_product_controls/UNIT_CHECKS.json")
    assert previous["passed"]
    out["engineering_regressions"]={k:previous[k] for k in ("legacy","retained_exact_frame_pose_cases","software_raster_total","failure_processes")}
    out["early_hash_check"]=read(ROOT/"preflight/EDGE_FIRST_HASH_CHECK.json")
    out["early_companion_calibration"]=read(HERE/"crease_companion/EARLY_CALIBRATION.json")
    out["independent_software_rasters"]=sum(sum(group["rasters"].values()) for group in
                                              (independent,ulp,out["controlled_crease_comparison"]))
    assert out["original_baseline_grade"]["passed"] is False and out["original_joint_grade"]["passed"] is False
    assert out["derived_formal_passed"] is True
    if seal:
        out["implementation_archive"],out["review_archive"]=custody.last.supplement()
        custody.last.write(HERE/"INDEPENDENT_METRICS.json",out)
    print(json.dumps({"derived_passed":out["derived_formal_passed"],"counts":formal["counts"],"blind_hits":independent["two_frame_hits"],
                      "ulp_hits":ulp["two_frame_hits"],"time":times,"archive":out.get("review_archive")},indent=2))
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seal",action="store_true")
    report(parser.parse_args().seal)
