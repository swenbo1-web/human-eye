"""Freeze one common float projection and independently reopen QA-only saves."""
import argparse
from fractions import Fraction as F
from itertools import product
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback

sys.path.insert(0,str(Path(__file__).resolve().parent))
from driver import (HERE,PRIVATE,SETUP,ASSET_HASH,BLENDER,CYCLE,MOVER,TASK,
    artifact,counters,fresh,read,verify,verify_setup)
import numpy as np


RESERVE=F(1,10**9)
MAX_ERROR=F(1,10**5)
ULP_STEPS=64


def bit_grid(target):
    center=np.float32(float(target))
    values={float(center)}
    for sign in (-1,1):
        value=center
        for _ in range(ULP_STEPS):
            value=np.nextafter(value,np.float32(sign*np.inf),dtype=np.float32)
            values.add(float(value))
    return sorted(values)


def xyz_bounds(row):
    vertices=row["evaluated"]["vertices_world_m"]
    coords=list(zip(*[[F(x) for x in point] for point in vertices]))
    return tuple(map(min,coords)),tuple(map(max,coords))


def prove_safe(mover,obstacles,displacement,gap):
    """Projection gate on actual same-source closed boxes, using open slab times."""
    for name,lower,upper in obstacles:
        enter,leave=F(0),F(1)
        for axis,speed in enumerate(displacement):
            lo=lower[axis]-mover[1][axis]-gap
            hi=upper[axis]-mover[0][axis]+gap
            if not speed:
                if not lo<0<hi:
                    break
            else:
                first,last=sorted((lo/speed,hi/speed))
                enter,leave=max(enter,first),min(leave,last)
                if enter>=leave:
                    break
        else:
            return False,name,(str(enter),str(leave))
    return True,None,None


def select(target,packet):
    started,cpu=time.perf_counter(),time.process_time()
    objects=packet["objects"]
    by_name={row["name"]:row for row in objects}
    mover_obj=by_name[MOVER]
    x0,y0=map(F,mover_obj["location"][:2])
    start=(x0,y0)
    mover=xyz_bounds(mover_obj)
    others=[(obj["name"],*xyz_bounds(obj)) for obj in objects if obj["name"]!=MOVER]
    domain=[[F(x) for x in row] for row in TASK["domain"]]
    full_gap=F(TASK["gap"])+RESERVE
    pairs=[]
    xs,ys=[[(where,F(where)-base) for where in bit_grid(base+want)]
        for base,want in zip(start,target,strict=True)][0:2]
    for (x,dx),(y,dy) in product(xs,ys):
        if domain[0][0]<=dx<=domain[0][1] and domain[1][0]<=dy<=domain[1][1]:
            distance_sq=(dx-target[0])**2+(dy-target[1])**2
            if distance_sq<=MAX_ERROR**2:
                pairs.append((distance_sq,dx,dy,x,y))
    rejected={}
    for at,(dist,dx,dy,x,y) in enumerate(sorted(pairs),1):
        ok,name,interval=prove_safe(mover,others,(dx,dy,F(0)),full_gap)
        if ok:
            return dict(status="nearest_certified_in_frozen_grid",target=list(map(str,target)),location_xy=[x,y],
                displacement=[str(dx),str(dy),"0"],request_float=[float(dx),float(dy)],offset_sq=str(dist),
                trials=at,grid_eligible=len(pairs),rejected_by=rejected,certified_gap_m=str(full_gap),
                prepare_wall_s=time.perf_counter()-started,prepare_CPU_s=time.process_time()-cpu)
        rejected[name]=rejected.get(name,0)+1
    return dict(status="representation_unknown",target=list(map(str,target)),grid_eligible=len(pairs),rejected_by=rejected,
        prepare_wall_s=time.perf_counter()-started,prepare_CPU_s=time.process_time()-cpu)


def freeze_projection():
    current=read(PRIVATE/"CONTINUOUS_FREEZE.json")
    if current.get("status")!="exact_equal_and_controls":
        raise ValueError("continuous qualification and controls must pass before representation")
    for ref in current["evidence"]:
        verify(ref)
    source=verify(current["live_source"])
    packet=read(source)
    if packet["source"]["scale_length"]!=1. or len(packet["objects"])!=28:
        raise ValueError("the specified world-metre source scope was not recovered")
    optimal=tuple(map(F,current["point"]))
    optimum=select(optimal,packet)
    positive=select(tuple(map(F,TASK["positive_witness"])),packet)
    result=dict(cycle_id=CYCLE,status="representation_qualified" if all(
        row["status"]=="nearest_certified_in_frozen_grid" for row in (optimum,positive)) else "representation_unknown",
        continuous=artifact(PRIVATE/"CONTINUOUS_FREEZE.json"),same_for_A_and_L=optimum,positive_control=positive,
        ulps_each_side=ULP_STEPS,coordinate_reserve_m=str(RESERVE),maximum_offset_m=str(MAX_ERROR),
        final_displacement_error_bound_mode="exact rational check of saved location plus independent world vertex residual")
    ref=fresh(PRIVATE/"PROJECTION.json",result)
    if result["status"]=="representation_qualified":
        fresh(PRIVATE/"OPTIMIZED_PREVIEW_PLAN.json",dict(cycle_id=CYCLE,preview_points={"A":optimum["request_float"],
            "L":optimum["request_float"]},source=ref))
    print(ref,flush=True)
    return result


def run_blender(folder,filename,operation,argument,tag):
    stdout=folder/(tag+".stdout")
    stderr=folder/(tag+".stderr")
    args=[str(BLENDER),"--factory-startup","--disable-autoexec","--background",str(filename),
        "--python-exit-code","1","--python",str(HERE/"geometry_io.py"),"--",operation,str(argument)]
    start=time.perf_counter()
    samples=[]
    with stdout.open("xb") as out,stderr.open("xb") as err:
        proc=subprocess.Popen(args,cwd=folder,stdin=subprocess.DEVNULL,stdout=out,stderr=err,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        while proc.poll() is None:
            row=counters(proc.pid)
            if "cpu_s" in row:
                samples.append(row)
            if time.perf_counter()-start>45:
                proc.terminate()
                proc.wait(timeout=10)
                break
            time.sleep(.025)
    result=dict(argv=args,pid=proc.pid,status=proc.returncode,wall_s=time.perf_counter()-start,
        process_CPU_s_observed=max((x["cpu_s"] for x in samples),default=None),
        peak_working_set_bytes=max((x["peak_working_set_bytes"] for x in samples),default=None),
        process_samples=len(samples),stdout=artifact(stdout),stderr=artifact(stderr))
    fresh(folder/(tag+"_PROCESS.json"),result)
    if proc.returncode:
        raise RuntimeError("isolated Blender "+tag+" did not complete")
    return result


def verify_readback(before,writer_before,writer_after,reopened,attempt,route):
    from oracle import readback_certificate
    mark,cpu=time.perf_counter(),time.process_time()
    source_fields=("scene","frame","subframe","scale_length","unit_settings","view_layer")
    scene_scope=all(all(row["source"][key]==before["source"][key] for key in source_fields)
        for row in (writer_before,writer_after,reopened))
    nonmesh_before=writer_before["protected_nonmesh"]
    camera_input=[row for row in nonmesh_before if row["type"]=="CAMERA"]
    archive=read(SETUP/"ARCHIVED_SOURCE.json")["scene_cameras"]
    camera_archived=len(camera_input)==len(archive["objects"])
    for row in camera_input:
        old=next((x for x in archive["objects"] if x["name"]==row["name"]),None)
        check_fields=("matrix_world","clip_start","clip_end","lens","ortho_scale","shift_x","shift_y")
        camera_archived &= old is not None and all(row[k]==old[k] for k in check_fields)
        camera_archived &= row["active"]==(row["name"]==archive["active"])
    exact=attempt["target"]
    proof=readback_certificate(before,reopened,exact,expected_displacement=attempt["displacement"])
    obstacles=proof.get("unchanged_obstacles",{})
    by_name=lambda doc:{row["name"]:row for row in doc["objects"]}
    untouched_entire=[name for name,row in by_name(before).items() if name!=MOVER and by_name(reopened)[name]==row]
    immutable_pose_keys=("rotation_mode","rotation_euler","rotation_quaternion","rotation_axis_angle","scale",
                         "parent","modifiers","constraints","animation_present","shape_keys_present",
                         "delta_location","delta_scale","delta_rotation_euler","delta_rotation_quaternion")
    a,b=by_name(before)[MOVER],by_name(reopened)[MOVER]
    checks=dict(exact_writer_start_matches_captured_objects=by_name(writer_before)==by_name(before),
        scene_frame_unit_scope_equal=scene_scope,unchanged_camera_and_nonmesh=bool(camera_archived
            and nonmesh_before==writer_after["protected_nonmesh"]==reopened["protected_nonmesh"]),
        writer_after_equals_independent_reopen=by_name(writer_after)==by_name(reopened),
        unchanged_mesh_scope=len(untouched_entire)==len(obstacles)==27 and all(obstacles.values()),
        mover_other_pose_channels_unchanged=all(a[k]==b[k] for k in immutable_pose_keys),
        actual_transform_matches_projection=F(proof.get("expected_command_difference_squared") or "-1")==0,
        bounded_coordinate_residual="coordinate_residual_envelope" in proof and all(F(x)<=RESERVE for x in proof["coordinate_residual_envelope"]),
        full_sweep_still_excludes_25=len(proof.get("swept_exclusions_with_same_error",{}).get("excluded",[]))==25)
    return dict(route=route,qualified=proof["status"]=="pass" and all(checks.values()),checks=checks,
        exact_readback=proof,other_mesh_names=untouched_entire,camera_names=[row["name"] for row in camera_input],
        other_nonmesh_names=[row["name"] for row in nonmesh_before],
        proof_wall_s=time.perf_counter()-mark,proof_CPU_s=time.process_time()-cpu)

def apply(route,tag):
    plan=verify_setup()
    projection=read(PRIVATE/"PROJECTION.json")
    if projection.get("status")!="representation_qualified":
        raise ValueError("no certified representable displacement")
    if route=="positive":
        attempt=projection["positive_control"]
        preview=read(PRIVATE/"preview_control/PREVIEW.json")
    else:
        attempt=projection["same_for_A_and_L"]
        positive_path=PRIVATE/"qa_positive/LIFECYCLE.json"
        recovery=PRIVATE/"qa_positive/RECOVERY.json"
        positive=read(recovery if recovery.is_file() else positive_path)
        if positive.get("status")!="verified":
            raise ValueError("positive write/reopen control has not passed")
        preview=read(PRIVATE/"preview_optimized/PREVIEW.json")
    if not preview.get("geometry_binding"):
        raise ValueError("ordinary preview and source binding have not completed")
    folder=PRIVATE/tag
    folder.mkdir()
    started=time.perf_counter()
    output=folder/"result.blend"
    before_path=PRIVATE/"capture/LIVE_SOURCE.json"
    before=read(before_path)
    expected=next(obj["location"] for obj in before["objects"] if obj["name"]==MOVER)
    result=dict(route=route,solution_projection=attempt,qa_only=True,formal_action_sent=False)
    try:
        mark=time.perf_counter()
        local_source=folder/"input.blend"
        shutil.copyfile(verify(plan["private_input"]),local_source)
        if artifact(local_source)["sha256"]!=ASSET_HASH:
            raise ValueError("QA source copy mismatch")
        writer=folder/"WRITER.json"
        save=fresh(folder/"QA_WRITE.json",dict(expected_input_sha256=ASSET_HASH,expected_location=expected,
            location_xy=attempt["location_xy"],output=str(output),writer_packet=str(folder/"WRITER_SCENE.json"),
            writer_receipt=str(writer),writer_before_packet=str(folder/"WRITER_BEFORE.json")))
        result["private_prepare_wall_s"]=time.perf_counter()-mark
        result["write_process"]=run_blender(folder,local_source,"qa-write",save["path"],"WRITE")
        writer_receipt=read(writer)
        result["output"]=artifact(output)
        if result["output"]["sha256"]!=writer_receipt["output_sha256"]:
            raise ValueError("written Blender checksum does not match owned receipt")
        path=folder/"REOPENED.json"
        result["reopen_process"]=run_blender(folder,output,"read",path,"REOPEN")
        if result["write_process"]["pid"]==result["reopen_process"]["pid"]:
            raise ValueError("save and disk read must execute in independent processes")
        reopened=read(path)
        if reopened["source"]["pid"]!=result["reopen_process"]["pid"] or reopened["source"]["asset_sha256"]!=result["output"]["sha256"]:
            raise ValueError("actual independent Blender reopen bytes/identity did not bind")
        result["reopened"]=artifact(path)
        result["writer"]=artifact(writer)
        result["writer_before"]=artifact(folder/"WRITER_BEFORE.json")
        result["writer_after"]=artifact(folder/"WRITER_SCENE.json")
        proof=verify_readback(before,read(folder/"WRITER_BEFORE.json"),read(folder/"WRITER_SCENE.json"),
            reopened,attempt,route)
        result["independent_proof"]=fresh(folder/"PROOF.json",proof)
        result["status"]="verified" if proof["qualified"] else "readback_unknown_or_failed"
    except Exception as error:
        result["error"]=dict(error=repr(error),traceback=traceback.format_exc(),
            actual_saved=artifact(output) if output.is_file() else None)
        result["status"]="failed"
    result["source_after"]=artifact(verify(plan["original"]))
    result["wall_s"]=time.perf_counter()-started
    ref=fresh(folder/"LIFECYCLE.json",result)
    print(ref,flush=True)
    return 0 if result["status"]=="verified" else 2


def recover_positive():
    """Recheck already saved and reopened bytes after the comparison adapter error."""
    root=PRIVATE/"qa_positive"
    started=time.perf_counter()
    first=read(root/"LIFECYCLE.json")
    if first.get("status")!="failed" or first.get("error",{}).get("error")!="KeyError('active')":
        raise ValueError("recovery is confined to the observed nonmesh selector error")
    for ref in (first["output"],first["reopened"],first["writer_before"],first["writer_after"]):
        verify(ref)
    if first["write_process"]["pid"]==first["reopen_process"]["pid"]:
        raise ValueError("independent read did not occur")
    source=read(PRIVATE/"capture/LIVE_SOURCE.json")
    proof=verify_readback(source,read(root/"WRITER_BEFORE.json"),read(root/"WRITER_SCENE.json"),
        read(root/"REOPENED.json"),first["solution_projection"],"positive")
    ref=fresh(root/"PROOF_RECOVERED.json",proof)
    print(fresh(root/"RECOVERY.json",dict(status="verified" if proof["qualified"] else "readback_unknown_or_failed",
        original_failed_receipt=artifact(root/"LIFECYCLE.json"),retained_output=first["output"],
        independent_proof=ref,additional_Blender_processes=0,new_write=False,
        verification_recovery_wall_s=time.perf_counter()-started)))
    return 0 if proof["qualified"] else 2

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("projection","positive","recover-positive","A","L"))
    parser.add_argument("--tag")
    args=parser.parse_args()
    if args.stage=="projection":
        return 0 if freeze_projection()["status"]=="representation_qualified" else 2
    if args.stage=="recover-positive":
        return recover_positive()
    tag=args.tag or "qa_"+args.stage
    if Path(tag).name!=tag:
        raise ValueError("owned result tag must be a single component")
    return apply(args.stage,tag)


if __name__=="__main__":
    raise SystemExit(main())
