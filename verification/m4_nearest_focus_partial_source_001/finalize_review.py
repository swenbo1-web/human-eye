"""Combine the independent field, sealed-geometry, camera, visibility, and cost checks."""
import argparse
from hashlib import sha256
import importlib.util
from pathlib import Path
import json
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OLD=ROOT.parent/"M4-NEAREST-FOCUS-RECTANGULAR-CHANNEL-001"
spec=importlib.util.spec_from_file_location("review_custody",ROOT.parent/"M4-NEAREST-FOCUS-COPLANAR-SECTION-001/review/admin/independent_summary.py")
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
custody=module.custody
custody.ROOT=custody.last.ROOT=custody.custody.ROOT=ROOT
custody.HERE=custody.last.HERE=custody.custody.HERE=HERE

def read(p):return json.loads(p.read_bytes())
def sha(p):return sha256(p.read_bytes()).hexdigest()

def collect(seal):
    builds={a:custody.custody.checked_build(r/"preflight/INSTALL_CUSTODY.json") for a,r in (("A",OLD),("B",ROOT))}
    a,b=[builds[k]["commit"] for k in ("A","B")]
    assert a=="68fb79159bc99925c457d645fbf2413c078147cf" and custody.custody.git("rev-parse",b+"^").decode().strip()==a
    changed=custody.custody.git("diff","--name-only",a,b).decode().splitlines()
    assert changed==["human_eye_plugin/observation_focus.py"]
    proof=ROOT/"postflight/FORMAL_AUDIT.json"
    assert read(proof)["passed"]
    registry={s:custody.close_and_directory(s) for s in builds}
    assert registry["A"][0]==registry["B"][0] and len(registry["A"][0])==5
    live={s:read(HERE/(s+"_LIVE.json")) for s in builds}
    for s in builds:
        live[s]["lifecycle"]=registry[s][1]
        assert live[s]["wire_count"]==registry[s][1]["exchange_count"]
    assert all(live[s]["cases"][k]["published"]["selected_pixels"]==0 for s in builds for k in ("r18","r19","SEALED"))
    assert all(live["A"]["cases"][k]["published"]["selected_pixels"]==0 and live["B"]["cases"][k]["published"]["selected_pixels"]>=16 for k in ("r17","r20"))
    extra={s:read(HERE/(s+"_HOLDOUT.json")) for s in builds}
    exact=read(HERE/"EXACT_WINDOWS.json")
    cal=read(HERE/"CALIBRATED_PIXELS.json")
    known=[k for k,v in cal.items() if v.get("pixels",0)>=16]
    closed=[k for k,v in exact.items() if v["feasible_source_area_fraction"]=="0"]
    outcomes={s:dict(attainable={k:extra[s]["prespecified"][k]["complete"] for k in known},
        truly_closed={k:extra[s]["prespecified"][k]["status"] for k in closed},
        budget_error=[k for k,v in extra[s]["prespecified"].items() if "error" in v]) for s in builds}
    expected=HERE/"holdout_inputs"
    duplicate=ROOT/"review/independent_reconstruction/holdout_inputs"
    assert sha(expected/"INDEX.json")=="ed8fc3af2fc600b5e56f2feedca4bef3b853ab4624a146a7b4776211ca4555f8" and (expected/"INDEX.json").read_bytes()==(duplicate/"INDEX.json").read_bytes()
    pins=read(expected/"INDEX.json")
    for k,v in pins.items():
        p=expected/(k+".json")
        assert p.read_bytes()==(duplicate/p.name).read_bytes() and sha(p)==v["sha256"]
    assert (HERE/"EXACT_WINDOWS.json").read_bytes()==(duplicate.parent/"EXACT_WINDOWS.json").read_bytes()
    timing=read(HERE/"PAIRED_TIMING.json")
    counts={key:{arm:sum(len(v.get("frames",[])) for v in extra[arm][key].values()) for arm in builds} for key in ("prespecified","tilted")}
    attempts={key:{arm:sum(v.get("physical_frame_files",0) for v in extra[arm][key].values()) for arm in builds} for key in counts}
    tilted=HERE/"tilted_sources";cal_tilt={}
    for f in (tilted/"holdout_runs/CAL").glob("*/CALIBRATION.json"):
        d=read(f);cal_tilt[f.parent.name]=d["sample"]["selected_surface_pixels"]
    steps={}
    for arm in builds:
        for k in ("r17","r20","r18","r19"):
            p=ROOT/"slots"/arm/"cases"/k;pr=read(p/"PRODUCER.json");w=read(p/"WORK.json")
            rows=pr["stages"];steps[arm+"_"+k]=dict(raster_and_publication_stages_ms={n:v["elapsed_ns"]/1e6 for n,v in rows.items()
                if isinstance(v,dict) and "elapsed_ns" in v},individual_raster_calls_ms=[(v["closed_ns"]-v["started_ns"])/1e6 for v in w["raster_calls"]])
    sparse=read(HERE/"BOUNDED_PATCH_PROBES.json")
    all_frames={"independent_service":counts,"calibration":len(known)+sum(1 for v in cal.values() if 0<v.get("pixels",0)<16),
                "tilted_calibration":len(cal_tilt),"external_screens":3,"timing":sum(v["raster"] for t in timing.values() for v in t["rows"]),
                "unpublished_disk_pngs_on_rejection":attempts}
    unit=read(ROOT/"preflight/partial_source_product_controls/UNIT_CHECKS.json")
    assert unit["passed"] and unit["legacy"]["passed"]
    result=dict(batch=ROOT.name,baseline_and_candidate=builds,changed=changed,approved_plan_sha256=sha(ROOT/"preflight/ADMIN_PLAN.md"),
        implementation_grade_sha256=sha(proof),formal=live,formal_stages=steps,actual_public_tools=len(registry["A"][0]),
        formal_extrapolated_depth_edges=read(HERE/"APPARENT_CONTOUR.json"),formal_frame_crosschecks=read(HERE/"FIELD_CROSSCHECKS.json"),formal_source_certificates=read(HERE/"FIELD_CERTIFICATES.json"),
        independent_input_index_sha256=sha(expected/"INDEX.json"),independent_holdout_results=outcomes,holdout_source_and_frames=extra,
        true_angular_windows=exact,independent_calibrations=cal,tilted_controls={"truth":read(tilted/"TRUTH.json"),"calibration_pixels":cal_tilt},
        sparse_at_same_eligible_directions=read(HERE/"SAME_COUNT_LOCALIZED_GRID.json"),
        independently_verified_pixel_depths={k:{tag:v[tag] for tag in ("count","hits","center_hits","source_pixels")} for k,v in read(HERE/"EXACT_PIXEL_PROBES.json").items()},
        bounded_reference_counts={k:{t:v[t] for t in ("hits","checks","lower_bound_achieved")} for k,v in sparse.items()},
        paired_service_replay=timing,independent_construction_counts=all_frames,model_calls=0,
        implementation_controls={k:unit[k] for k in ("passed","legacy","total_offline_tool_rasters")},
        independent_verification_notes=["p40 initially expected a common whole-face camera. The unchanged source allows each point to appear at some direction, but not all at a single direction.",
        "Calibration p31 frame was rendered once. Source polygon evaluator initially received unhashable lists; it then used the stored frame with the same camera. The first independent tilted-source reader assumed numeric display points; final verifier accepts the original rational coordinates and checks the existing files.",
        "An initial station-height mutation repeated its original numeric value. The effective control changes the stored height by one in memory, and the independent checker rejects the changed station geometry.",
        "Calibrated camera directions are supplied only to separate independent diagnostics. Product A/B receive only the task object and reference. Projected pixels are predictions until checked against the returned current PNG and depth/source buffers."])
    if seal:
        result["implementation_archive"],result["independent_archive"]=custody.last.supplement()
        custody.last.write(HERE/"INDEPENDENT_METRICS.json",result)
    print(json.dumps({"field":[live[s]["rasters"] for s in builds],"holdout":outcomes,"counts":all_frames,
         "archive":result.get("independent_archive")}))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--seal",action="store_true");collect(p.parse_args().seal)
