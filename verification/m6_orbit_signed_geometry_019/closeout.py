"""Seal current-only calibration and publish a compact failure index."""
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from case_io import BASE,CONTRACT,CYCLE,HERE,PRIVATE,artifact,check,fresh,read
from signed_solver import synthetic_preflight

sys.path.insert(0,"C:/Users/Administrator/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/Lib/site-packages")
from PIL import Image, ImageDraw, ImageFont


def mark_sheet(before, marks, out):
    labels=("正面","斜侧")
    colors=("#ffca32","#64e2fb")
    crop=(146,308,637,436)
    x0,y0,x1,y1=crop
    magnification=2
    width,height=(x1-x0)*magnification,(y1-y0)*magnification
    canvas=Image.new("RGB",(width+40,2*height+150),"#fafafa")
    draw=ImageDraw.Draw(canvas)
    font_file="C:/Windows/Fonts/msyhbd.ttc"
    font=ImageFont.truetype(font_file,22)
    tag=ImageFont.truetype(font_file,23)
    draw.text((20,13),"眼眶同层见证检视 · 两组均未通过",fill="#191919",font=font)
    for k,(view,label) in enumerate(zip(before,labels,strict=True)):
        with Image.open(check(view["image"])) as src:
            tile=src.convert("RGB").crop(crop).resize((width,height),Image.Resampling.LANCZOS)
        y=65+k*(height+49)
        canvas.paste(tile,(20,y))
        draw.text((20,y-26),label,fill="#222222",font=font)
        for i,core in enumerate(marks["core"]):
            for side in ("left","right"):
                x,yp,r=core[side][view["role"]]
                X=20+(x-x0)*magnification
                Y=y+(yp-y0)*magnification
                R=r*magnification
                rect=(X-R,Y-R,X+R,Y+R)
                draw.ellipse(rect,outline="#111111",width=6)
                draw.ellipse(rect,outline=colors[i],width=3)
                draw.text((X+R+3,Y-R-15),"A" if i==0 else "B",fill=colors[i],font=tag,
                          stroke_width=2,stroke_fill="#141414")
    draw.text((20,canvas.height-29),"A 中央眼下     B 外侧眼下     圆圈为登记的图像定位范围",
              fill="#222222",font=font)
    with out.open("xb") as file:
        canvas.save(file,"PNG")
    return artifact(out)


def main():
    start=time.perf_counter()
    bound=read(PRIVATE/"BOUND.json")
    cal=read(PRIVATE/"CALIBRATION.json")
    registration=read(PRIVATE/"REGISTRATION.json")
    for item in registration["program"]:
        check(item)
    for item in (bound["source"],bound["packet"],bound["old_forward_draft_receipt_identity"],
                 cal["frozen_registration"],registration["primary"],registration["independent"]):
        check(item)
    independent=read(check(registration["independent"]))
    if (cal["status"]!="stopped_at_correspondence_gate" or cal["accepted_core_witnesses"]!=0
            or independent["accepted_core_pair_count"]!=0 or cal["candidate_generated"]):
        raise ValueError("closeout_only_for_documented_failed_reference_gate")
    audited=artifact(PRIVATE/"LAYER_AUDIT.json")
    running=time.perf_counter()
    synthetic=synthetic_preflight()
    synthetic_ref=fresh(PRIVATE/"SYNTHETIC_SOLVER.json",dict(result=synthetic,wall_s=time.perf_counter()-running,
        solver=artifact(HERE/"signed_solver.py"),actual_case_solver_calls=0))
    photo_start=time.perf_counter()
    overlay=mark_sheet(bound["before"],read(registration["primary"]["path"]),PRIVATE/"WITNESS_MAP.png")
    figure_wall=time.perf_counter()-photo_start
    evidence=[artifact(path) for path in sorted(PRIVATE.rglob("*")) if path.is_file()]
    inv=fresh(PRIVATE/"INVENTORY.json",dict(cycle_id=CYCLE,members=evidence,count=len(evidence)))
    original=cal["frames"]["registered_018"]["reserved_landmarks"]
    alternative=cal["frames"].get("stable_landmarks",{}).get("reserved_landmarks")
    costs=dict(bind=bound["binding_wall_s"], automated_landmark_geometry_and_sensitivity=cal["wall_s"],
        synthetic_solver_only=read(synthetic_ref["path"])["wall_s"], review_chart=figure_wall,
        closeout_shell_measured_inner_wall=time.perf_counter()-start, actual_v22_solve=0.0,
        native_save=0.0,independent_reopen=0.0,Blender_render=0.0,
        manual_annotation_and_independent_observer_elapsed=None,
        measurement_note="Outer closeout wall contains synthetic and chart. Manual visual marking elapsed was not instrumented. Stages are not added twice.")
    decision=dict(cycle_id=CYCLE,base=BASE,planning_commit=CONTRACT,state="stopped_at_correspondence_gate",
        starting_sha256=bound["source"]["sha256"],editable_initial_count=170,
        reliable_core_witnesses=0,required_core_witnesses=2,accepted_plane=None,
        fitted_alternative_is_diagnostic_only=alternative is not None,
        same_registered_holdout_count=original["registered_pairs"], initial_pose=original, trial_pose=alternative,
        benchmark_reruns=0,real_v22_signed_solver_calls=0,halo_trials=0,new_blender_processes=0,model_sessions=0,
        paid_network_calls=0,training=0,deployment=0,
        costs=costs,synthetic=synthetic_ref,invisible_layer_audit=audited,independent_eye_check=registration["independent"],
        calibration=artifact(PRIVATE/"CALIBRATION.json"),old_reference=bound["old_forward_draft_receipt_identity"],
        inventory=inv,visual_witness_only=overlay)
    sealed=fresh(PRIVATE/"SEALED.json",decision)
    index=dict(cycle_id=CYCLE,base=BASE,planning_commit=CONTRACT,state=decision["state"],
        origin_v22_sha256=decision["starting_sha256"],editable_count=170,accepted_core_witnesses=0,
        required_core_witnesses=2,accepted_plane=None,real_solver_runs=0,halo_runs=0,Blender_launches=0,
        model_sessions=0,network_paid_calls=0,training=0,deployment=0,
        sealed_sha256=sealed["sha256"],inventory_sha256=inv["sha256"],
        diagnostics=[dict(ref,path="private/"+Path(ref["path"]).name)
                     for ref in (decision["calibration"],audited,registration["independent"],overlay)])
    fresh(HERE/"INDEX.json",index)
    print(json.dumps(dict(status=index["state"],accepted_core=0,model_sessions=0,
        real_solver=0,halo_runs=0,Blender_launches=0)))


if __name__=="__main__":
    main()
