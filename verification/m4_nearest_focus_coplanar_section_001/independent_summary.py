"""Produce a compact, reproducible account from the original Blender and independent records."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
RUNS=ROOT.parent
sys.path.insert(0,str(RUNS/"M4-NEAREST-FOCUS-APERTURE-MOVE-001/review/admin"))
import joint_audit as custody
custody.ROOT=custody.last.ROOT=custody.custody.ROOT=ROOT
custody.last.HERE=custody.custody.HERE=HERE
read=custody.read

def identity():
    base=RUNS/"M4-NEAREST-FOCUS-WALL-ORDER-001"
    installs={a:custody.custody.checked_build(root/"preflight/INSTALL_CUSTODY.json") for a,root in (("A",base),("B",ROOT))}
    a,b=(installs[k]["commit"] for k in ("A","B"))
    assert a=="d7eed0eb9b07851f90adae62fdb8a2240dd22f20" and custody.custody.git("rev-parse",b+"^").decode().strip()==a
    changed=custody.custody.git("diff","--name-only",a,b).decode().splitlines()
    assert changed==["human_eye_plugin/observation_focus.py"]
    return {"installs":installs,"product_files_changed":changed}

def formal():
    all_rows={a:read(HERE/(a+"_RAW_CHECK.json")) for a in ("A","B")}
    dirs={a:custody.close_and_directory(a) for a in all_rows}
    assert dirs["A"][0]==dirs["B"][0] and len(dirs["A"][0])==5
    counts={}
    out={}
    for a,rows in all_rows.items():
        counts[a]={"Blender":1,"calls":len(rows),"real_rasters":sum(len(v["frames"]) for v in rows.values()),**dirs[a][1]}
        for label,v in rows.items():
            row=out.setdefault(label,{})[a]={k:v[k] for k in ("status","gap_m","pair_m","unit_target_to_ref","published","scope_crossings",
                                  "selection","sparse_views","sparse_samples","select_ms","service_ms","rtt_ms")}
            row["new_frames_target_pixels"]=[x["selected_pixels"] for x in v["frames"]]
            row["first_witness_from_service_ms"]=next((f["publish_since_service_entry_ms"] for f in v["frames"] if f["selected_pixels"]>=16),None)
            row["physical_shell_ray_oracle_count"]=v["qualifying_grid"]
            row["matching_path_states"]=[p["state"] for p in v["own_channel_paths"]]
    return {"counts":counts,"tool_definitions":len(dirs["A"][0]),"cases":out,
            "camera_and_pixel_array_comparison":read(HERE/"FRAME_COMPARISON.json")}

def holdouts(where):
    idx=where/"holdout_inputs/INDEX.json"
    masks={a:read(where/("HOLDOUT_"+a+".json")) for a in ("A","B","CAL")}
    results={}
    for case,pin in read(idx).items():
        row=results[case]={"pin":pin}
        if pin["open"]:
            ref=masks["CAL"][case]
            row["given_direction_calibration"]={"pixels":ref["frame"]["selected_pixels"],"ray_crosses":ref["verified_path"]["sections_crossed"],
                                               "png_sha256":ref["frame"]["png_sha256"]}
        for a in ("A","B"):
            d=masks[a][case]; fr=d["frames"][-1]
            row[a]={"frames_target_pixels":d["source_pixels"],"status":d["status"],"chosen":d["chosen_candidate"],"gap_m":d["distance_m"],
                    "anchor_rc":fr["public_pixel"],"png_sha256":fr["png_sha256"],"direction_world":fr["target_to_eye"],
                    "ray_crosses":d["verified_path"]["sections_crossed"] if d["verified_path"] else 0,"selection_ms":d["selection_ms"]}
    positives=[k for k,r in results.items() if r["pin"]["open"]]
    negatives=[k for k in results if k not in positives]
    return {"frozen_index_sha256":sha256(idx.read_bytes()).hexdigest(),"positive_encodings":len(positives),"negative_encodings":len(negatives),
            "two_frame_hits":{a:sum(results[k][a]["status"]=="complete" for k in positives) for a in ("A","B")},
            "negative_unknown":{a:sum(results[k][a]["status"]=="unknown" and max(results[k][a]["frames_target_pixels"])==0 for k in negatives) for a in ("A","B")},
            "rasters":{a:sum(len(results[k][a]["frames_target_pixels"]) for k in results) for a in ("A","B")}|{"calibration":len(positives)},
            "results":results}

def main(seal):
    proof=ROOT/"postflight/FORMAL_AUDIT.json"
    acceptance=read(proof)
    result={"batch":ROOT.name,**identity(),"original_published_assessment":{"passed":acceptance["passed"],"sha256":sha256(proof.read_bytes()).hexdigest()},
            "real_Blender":formal(),"blind":holdouts(HERE),"focused_after_baseline":holdouts(HERE/"edge_diagnostic"),
            "focused_after_code_inspection":holdouts(HERE/"five_fan_diagnostic"),
            "blind_geometric_truth":read(HERE/"GEOMETRY_TRUTH.json"),"independent_rational_surface_analysis":read(HERE/"EXACT_SURFACES.json"),
            "five_face_fans":read(HERE/"five_fan_diagnostic/FIVE_FAN_TRUTH.json"),"verified_native_station_proofs":read(HERE/"CERTIFICATE_RECHECK.json"),
            "previous_wall_order_regression":read(HERE/"WALL_ORDER_REGRESSION.json"),"regression_software_rasters":4,
            "isolated_reduction_timings":read(HERE/"REDUCTION_TIMING.json"),"model_calls":0,"live_Blender_added_by_review":0}
    unit=read(ROOT/"preflight/coplanar_product_controls/UNIT_CHECKS.json")
    assert unit["passed"] and all(v==0 for v in unit["process_exit_codes"].values())
    result["engineering_controls"]={k:unit[k] for k in ("geometry_controls","retained_frames_and_poses","A_public_controls","B_public_controls","developer_offline_raster_total","legacy_unit","failed_public_control_processes","pre_execution_source_receipts_import_failures")}
    result["first_candidate_gate"]=read(ROOT/"preflight/first_candidate_gate/FAILURE.json")
    result["fixture_provenance"]=read(HERE/"FIXTURE_CUSTODY.json")
    assert result["original_published_assessment"]["passed"]
    if seal:
        result["implementation_archive"],result["review_archive"]=custody.last.supplement()
        custody.last.write(HERE/"INDEPENDENT_METRICS.json",result)
    print(result["original_published_assessment"],result["real_Blender"]["counts"],result["blind"]["two_frame_hits"],
          result["focused_after_baseline"]["two_frame_hits"],result["focused_after_code_inspection"]["two_frame_hits"],result.get("review_archive"))

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seal",action="store_true")
    main(parser.parse_args().seal)
