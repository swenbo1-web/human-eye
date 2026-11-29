"""Build the public review from closed Blender calls, raw images and the private blinded controls."""
from hashlib import sha256
from pathlib import Path
import json
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
RUNS=ROOT.parent
PREVIOUS=RUNS/"M4-NEAREST-FOCUS-SIDE-CHANNEL-001"
sys.path.insert(0,str(RUNS/"M4-NEAREST-FOCUS-APERTURE-MOVE-001/review/admin"))
import joint_audit as custody
custody.ROOT=custody.last.ROOT=custody.custody.ROOT=ROOT
custody.last.HERE=custody.custody.HERE=HERE
read=custody.read
def abbreviated(side):
    if not side:
        return None
    keys=("method","state","wall_order_rule","wall_rows_admitted","wall_sort_rows","wall_rows_swept","box_checks","box_skips",
          "box_axis_checks","box_vertices_scanned","cell_triangle_checks","proposed_directions","probe_views","probe_samples",
          "proposal_ns","probe_ns")
    return {k:side[k] for k in keys if k in side}
def builds():
    records={a:custody.custody.checked_build(rr/"preflight/INSTALL_CUSTODY.json") for a,rr in (("A",PREVIOUS),("B",ROOT))}
    a,b=(records[key]["commit"] for key in ("A","B"))
    assert a=="e5bfd11e1671257a60fc40ce130b017dce5a4165"
    assert custody.custody.git("rev-parse",b+"^").decode().strip()==a
    diff=custody.custody.git("diff","--name-only",a,b).decode().splitlines()
    assert diff==["human_eye_plugin/observation_focus.py"]
    return {"installed":records,"product_change":diff}
def formal():
    checks={a:read(HERE/(a+"_RAW_CHECK.json")) for a in ("A","B")}
    dirs={a:custody.close_and_directory(a) for a in checks}
    assert len(dirs["A"][0])==5 and dirs["A"][0]==dirs["B"][0]
    recast=read(HERE/"FORMAL_CURRENT_RAYS.json")
    out={k:{} for k in checks["A"]}
    for arm,rows in checks.items():
        for k,v in rows.items():
            item=out[k][arm]={t:v[t] for t in ("target","reference","status","gap_m","pair_m","target_to_reference_world",
                        "first_eligible","first_eligible_after_service_start_ms","selection_ms","sparse_views","sparse_samples",
                        "service_ms","rtt_ms","published","source_rim_crossings","selected_direction")}
            item["source_pixels_each_frame"]=[f["selected_pixels"] for f in v["frames"]]
            if k in recast[arm]["cases"]:
                item["wall_processing"]=abbreviated(recast[arm]["cases"][k]["side_stage"])
            assert len(item["source_pixels_each_frame"])<=2
        for k in ("k5","SEALED"):
            assert rows[k]["published"]["selected_pixels"]==0 and rows[k]["status"]=="unknown"
        assert rows["VISIBLE"]["first_eligible"]==1
    return {"slots":2,"public_calls_per_arm":len(out),"rasters_per_arm":{a:sum(len(v["frames"]) for v in row.values()) for a,row in checks.items()},
            "closed_slot_clocks":{a:entry[1] for a,entry in dirs.items()},"cases":out,
            "same_shape_under_translation":{a:recast[a]["reversed_geometry_and_frame"] for a in checks},
            "camera_relative_depth":read(HERE/"DEPTH_ALIGNMENT.json"),"same_argument_frame_comparisons":recast["between_arms"]}
def blinded():
    pins=read(HERE/"holdout_inputs/INDEX.json")
    truth=read(HERE/"ORDER_TRUTH.json")
    first={a:read(HERE/("HOLDOUT_"+a+".json")) for a in ("A","B","CAL")}
    audits={a:read(HERE/(a+"_ORDER_AUDIT.json")) for a in ("A","B")}
    hits={a:0 for a in audits};neg={a:0 for a in audits}
    result={}
    for n,pin in pins.items():
        row=result[n]={"case":pin["shape"],"storage":pin["storage"],"input_sha256":pin["sha256"],"geometrically_open":pin["open"]}
        if pin["open"]:
            c=first["CAL"][n]["frame"]
            row["independent_guided_pixels"]=c["selected_pixels"]
            assert c["selected_pixels"]>=16
            row["ray_test_15_grid_clear"]=truth[n]["best_diagnostic"]["clear_surface_grid"]
        else:
            assert truth[n]["front_mask"]["verified_start_scope"]=="entire_target_triangle_by_convexity"
            row["analytic_shield"]=truth[n]["front_mask"]
        for a in audits:
            check=first[a][n]
            details=audits[a]["cases"][n]
            actual=check["frames"][-1]
            row[a]={"status":check["status"],"selected_pixels_each_frame":check["source_pixels"],
                    "chosen_candidate":check["chosen_candidate"],"direction_world":actual["target_to_eye"],
                    "current_target_pixel_rc":actual["public_pixel"],"image_sha256":actual["png_sha256"],"distance_m":check["distance_m"],
                    "wall_processing":abbreviated(details["side_stage"]),"rims_on_published_ray":len(details["delivered_pixel_rim_crossings"]),
                    "current_mesh_eye_rays":details["actual_eye"],"selection_ms":check["selection_ms"]}
            assert check["distance_m"]==.25
            ok=check["status"]=="complete"
            if pin["open"]:hits[a]+=int(ok)
            else:neg[a]+=int(not ok and not any(check["source_pixels"]))
    return {"index_sha256":sha256((HERE/"holdout_inputs/INDEX.json").read_bytes()).hexdigest(),"physical_groups":read(HERE/"FACE_EQUIVALENCE.json"),
            "open_encodings":sum(c["open"] for c in pins.values()),"closed_encodings":sum(not c["open"] for c in pins.values()),
            "hits":hits,"closed_reported_unknown":neg,"cases":result,
            "actual_software_rasters":{a:sum(len(v["frames"]) for v in first[a].values()) for a in ("A","B")}|{"guided":len(first["CAL"])},
            "each_encoding_vs_group_original":{a:v["compared_with_original"] for a,v in audits.items()}}
def controls():
    unit=read(ROOT/"preflight/wall_product_controls/UNIT_CHECKS.json")
    assert unit["passed"] and not unit["failed_offline_processes"] and all(v==0 for v in unit["process_exit_codes"].values())
    official=read(ROOT/"postflight/FORMAL_AUDIT.json")
    assert official["passed"]
    result={k:unit[k] for k in ("geometry_controls","budget_controls","legacy_unit","offline_raster_attempts","public_controls","retained_frames_and_poses")}
    prior=unit["changed_valid_prior_frame"]
    result["prior_k3_second_image"]={"A":prior["A"],"B":prior["B"]}
    result["accepted_formal_review_sha256"]=sha256((ROOT/"postflight/FORMAL_AUDIT.json").read_bytes()).hexdigest()
    result["rechecked_prior_frames"]=read(HERE/"PRIOR_FRAME_BINDING.json")
    return result
def main():
    m={"batch":ROOT.name,**builds(),"formal":formal(),"blind":blinded(),"controls":controls(),
       "exact_clip_recalculation":read(HERE/"EXACT_CLIPPING_AUDIT.json"),
       "reviewer_scope_checks":[read(HERE/"INITIAL_REVIEW_SCOPE.json"),read(HERE/"PROPOSAL_SCOPE_AUDIT.json")], "models":0,"Blender_added_by_reviewer":0}
    m["separate_offline_cost_study"]={"arms":{a:read(HERE/("CLIP_TIMING_"+a+".json")) for a in ("A","B")},"additional_software_rasters":8,"public_handler_replays":4,"uncounted_models_or_live_Blender":0,"timing_repetitions_per_case_and_arm":{"uninstrumented":6,"instrumented":6}}
    diag=HERE/"STORAGE_DIAGNOSTIC.json"
    if diag.exists():m["separate_postinspection_diagnostic"]=read(diag)
    if sys.argv[1:]==["seal"]:
        m["implementation_archive"],m["review_archive"]=custody.last.supplement()
        custody.last.write(HERE/"INDEPENDENT_METRICS.json",m)
    print(m["installed"],m["blind"]["hits"],m["formal"]["rasters_per_arm"],m.get("review_archive"))
if __name__=="__main__":
    main()
