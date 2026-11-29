"""Bind the two isolated installs, closed formal packet ledgers, independently regenerated controls and archives."""
from hashlib import sha256
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from independent_inputs import ROOT,PRIOR,read
from numerical_boundaries import camera_id
import finalize_foreground

PLAN="803a6fed0beba19b35c2655a3b2003e757839b276a61ae6faef772edd7aec357"
PINS="fe7e6aa6698c3c573dfb7d66b762a61099f76e900ddc685a754ddd23bb807df4"
BASE="ef7f28e47f91190b2a53c3773b1c4f305629db1b"

def sha(path):return sha256(path.read_bytes()).hexdigest()

def installations():
    r,check=finalize_foreground.import_custody()
    r.ROOT=r.last.ROOT=r.custody.ROOT=ROOT
    r.HERE=r.last.HERE=r.custody.HERE=HERE
    install={s:r.custody.checked_build(ROOT/"preflight"/f) for s,f in (("A","BASELINE_INSTALL_CUSTODY.json"),("B","INSTALL_CUSTODY.json"))}
    git=r.custody.git;assert install["A"]["commit"]==BASE and git("rev-parse",install["B"]["commit"]+"^").decode().strip()==BASE
    assert git("diff","--name-only",BASE,install["B"]["commit"]).decode().splitlines()==["human_eye_plugin/observation_focus.py"]
    assert sha(ROOT/"preflight/ADMIN_PLAN.md")==PLAN and len(check(HERE,ROOT/"review/regenerated",PINS))==18
    return r,install

def spectrum(d):
    return {k:d[k] for k in ("selected","boundary_edges","differing_RGB","differing_depth","max_RGB_step","median_RGB_step","RGB_step_at_least_8","four_connected_components","image_sha256")}

def summarize(r):
    x=r["rays"] if "rays" in r else None
    result=dict(status=r["status"],materialized=r["materialized"],emitted_images=r["emitted_images"])
    if "error" in r:result["error"]=r["error"]
    if "optic" in r:result["optic"]=spectrum(r["optic"])
    if "witness" in r:result["distance_m"]=r["witness"]["distance_m"];result["source_pair"]=r["witness"]["nearest_source_pair"]
    if "clock" in r:result["single_cold_dispatch_ms"]=r["clock"]["entry_to_return_ms"]
    if x:
        result.update(uniform=x.get("uniform",0),extra=x["extra"],chosen=x.get("selected"),per_view={k:{"confirmed":v["confirmed"],"samples":v["samples"],"analytical_pixels":v["independent_analytic_pixels"],"different_exact_edge_source":len(v["boundary_reconciled"])} for k,v in x.get("per_camera",{}).items()})
    if "frames" in r:result["raw_frame_pixels"]=[f["selected"] for f in r["frames"]]
    if "batches" in r:result["batches"]=r["batches"]
    for k in ("housing_rims_crossed","service_ms","rtt_ms","service_stages_ms","actual_render_kernel_ms"):
        if k in r:result[k]=r[k]
    return result

def source_comparisons(armdata):
    both={}
    for k in armdata["A"]:
        dirs=[]
        for s in "AB":
            file=HERE/"holdout_runs"/s/k/"PRODUCER.json"
            if file.is_file():
                p=read(file);stage=p["stages"].get("focus_view_direction_selection",{})
                local=(stage.get("rectangular_channel") or {}).get("localized_probe")
                dirs.append({n:(camera_id(v["pose"]),v["eligible_pixel_centres"]) for n,v in local["candidates"].items()} if local else {})
            else:dirs.append(None)
        if all(d is not None for d in dirs):assert dirs[0]==dirs[1],("unmatched unhinted camera pool",k)
        both[k]=None if None in dirs else len(dirs[0])
    return both

def main(seal):
    r,install=installations()
    audit=ROOT/"postflight/FORMAL_AUDIT.json";formal=read(audit)
    l={s:read(HERE/(s+"_LIVE_CHECK.json")) for s in "AB"}
    # Bind the two real directory replies and the successful closure, independently of the public summary.
    pair={s:r.close_and_directory(s) for s in "AB"}
    assert pair["A"][0]==pair["B"][0] and len(pair["A"][0])==5
    assert all(l[s]["exchanges"]==pair[s][1]["exchange_count"]==10 and l[s]["business"]==8 for s in "AB")
    for k in l["A"]["cases"]:
        x,y=[l[s]["cases"][k] for s in "AB"]
        assert x["witness"]["exact_squared_m2"]==y["witness"]["exact_squared_m2"]
        for s,q in (("A",x),("B",y)):
            assert q["materialized"]<=2 and q["rays"]["extra"]<=64
    cal=read(HERE/"CAL_INDEPENDENT_CHECK.json");arms={s:read(HERE/(s+"_INDEPENDENT_CHECK.json")) for s in "AB"}
    pools=source_comparisons(arms)
    eligible={k for k,v in cal.items() if v["frame"]["selected"]>=16}
    solved={s:{k for k,v in rows.items() if v["complete"]} for s,rows in arms.items()}
    for s in "AB":assert solved[s]<=eligible
    hold={}
    for k,v in cal.items():
        hold[k]=dict(calibrated=spectrum(v["frame"]),fixed_camera_pool_independent_analytical_counts=v["predeclared_view_counts"],
                     corrected_selected_source_row=v["task_source_row"],prior_design_calibration_pixels=v["original_fixed_pixel_count"],
                     comparable_product_cameras=pools[k],A=summarize(arms["A"][k]),B=summarize(arms["B"][k]))
    rep=read(ROOT/"preflight/regression/RESULT.json")
    historical={k:{x:v[x] for x in ("pixels","prior_pixels","group","qualified","same_pose_png_depth_owners_source","actual_rasters")} for k,v in rep["cases"].items()}
    assert rep["previous_success_retained"]==rep["previous_success_total"]==24
    measured=read(HERE/"INTERLEAVED_COSTS.json");ex=read(HERE/"CAMERA_ALLOCATION_STUDY.json")
    neg=read(HERE/"INDEPENDENT_NEGATIVE.json");assert len(neg)==len({v["rejected"] for v in neg})==20
    for s in "AB":
        for k,row in arms[s].items():
            if "witness" in row:assert row["source"]==cal[k]["task_source_row"]
    extra_frames=19+sum(x["materialized"] for rows in arms.values() for x in rows.values())+sum(q["frames"] for d in measured.values() for q in d["rows"])
    live={s:dict(actual_Blender=l[s]["owned_Blender"],exchanges=l[s]["exchanges"],business=l[s]["business"],
               slot_ms=l[s]["slot_ms"],switch_ms=l[s]["switch_ms"],rasters=l[s]["actual_rasters"],official_grade=l[s]["formal_slot_pass"],
               cases={k:summarize(v) for k,v in l[s]["cases"].items()}) for s in "AB"}
    out=dict(experiment=ROOT.name,plan_sha256=PLAN,holdout_index_sha256=PINS,installs=install,
             identical_public_directory=[t["name"] for t in pair["A"][0]],official_grade=bool(formal["passed"]),
             official_grade_file_sha256=sha(audit),formal=live,retained_successes=rep["previous_success_retained"],
             regression=historical,independent=dict(scenes=len(cal),calibration_frames=19,eligible=sorted(eligible),
               found={s:sorted(v) for s,v in solved.items()},gained=sorted(solved["B"]-solved["A"]),
               lost=sorted(solved["A"]-solved["B"]),still_missing=sorted(eligible-solved["B"]),
               errors={s:[k for k,v in arms[s].items() if v["status"]=="error"] for s in "AB"},cases=hold),
             paired_cold_service=measured,exploratory_camera_allocation=ex,negative_controls=neg,
             extra_independent_software_frames=extra_frames,extra_independent_Blender=0,model_calls=0,
             notes=["A calibrated camera is used only for an independent reference. The public request contains no orientation hint.",
                    "The t08 foreground row is part of the target. Exact whole-object nearest geometry selects row 18. The original fixed row-1 calibration is retained outside the task score.",
                    "A pixel can be identified in depth and ownership while its RGB is identical to neighbours. RGB edge differences are numerical observations and no human visibility threshold was tested.",
                    "Failed high-density renders retain the error replies and materialized first frames. They remain in the input and attainable denominators.",
                    "The six-case camera scheduling study queries only sparse first-depth rays on a fixed set of input-derived candidate cameras and does not run the public product or add a full frame.",
                    "Cold software timings are three pairs per case; nested service stages and integrated single-pair live wall times remain separate."])
    if seal:
        out["original_archive"],out["independent_archive"]=r.last.supplement()
        r.last.write(HERE/"INDEPENDENT_METRICS.json",out)
    print({s:sorted(v) for s,v in solved.items()},extra_frames,out.get("independent_archive"),[live[s]["slot_ms"] for s in "AB"])
if __name__=="__main__":main("--seal" in sys.argv)
