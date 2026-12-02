"""Independent 030 score from saved current meshes and authorized references."""
from __future__ import annotations

import argparse
from heapq import heappop, heappush
from pathlib import Path

import numpy as np

from run030 import A25, CASES, ROOT, checked, need, now, pin, put, read
from truth026 import details, run


def packet(artifact):
    with np.load(checked(artifact),allow_pickle=False) as data:
        return dict(data)


def different(a,b):
    return np.any(a.view(np.uint32)!=b.view(np.uint32),axis=1)


def normal_weights(reg,world,faces,mm):
    edges=np.unique(np.sort(faces[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
    diff=world[edges[:,0]]-world[edges[:,1]]
    lengths=np.linalg.norm(diff,axis=1)*mm
    transition=np.zeros(len(world),dtype=bool)
    transition[reg["transition_vertices"]]=True
    fixed=np.zeros(len(world),dtype=bool)
    for ids in reg["hard_regions"].values():
        fixed[ids]=True
    exterior=edges[transition[edges[:,0]] != transition[edges[:,1]]]
    boundary=np.zeros(len(world),dtype=bool)
    boundary[exterior.ravel()]=True
    anchor_face=faces[reg["source_triangle"]]
    anchor=np.asarray(reg["barycentric"]) @ world[anchor_face]
    graph=[[] for _ in world]
    local=transition[edges].all(axis=1)
    for (first,second),distance in zip(edges[local],lengths[local],strict=True):
        graph[first].append((second,float(distance)))
        graph[second].append((first,float(distance)))
    distance=np.full(len(world),np.inf)
    queue=[]
    for native in anchor_face:
        distance[native]=np.linalg.norm(world[native]-anchor)*mm
        heappush(queue,(distance[native],int(native)))
    while queue:
        cost,coord=heappop(queue)
        if cost!=distance[coord]:
            continue
        for other,existing in graph[coord]:
            advanced=cost+existing
            if advanced<distance[other]:
                distance[other]=advanced
                heappush(queue,(advanced,int(other)))
    support=transition & ~boundary & (distance < reg["max_radius_m"]*1000)
    return edges,lengths,anchor_face,transition,fixed,boundary,support


def relax(ceiling,edges,edge_cost):
    result=ceiling.copy()
    for k in range(len(ceiling)):
        last=result.copy()
        np.minimum.at(result,edges[:,0],last[edges[:,1]]+edge_cost)
        np.minimum.at(result,edges[:,1],last[edges[:,0]]+edge_cost)
        if np.array_equal(last,result):
            return result
    raise ValueError("Independent ceiling calculation did not converge")


def stats(axis, lateral, area):
    if not len(axis):
        return {"n":0}
    magnitude=np.sqrt(axis**2+lateral**2)
    return {"n":len(axis),"above_105um":int((axis>.105).sum()),
            "overfill_above_105um":int((axis<-.105).sum()),
            "above_105um_area_mm2":float(area[axis>.105].sum()),
            "axial_rms_mm":float(np.sqrt(np.mean(axis**2))),
            "lateral_rms_mm":float(np.sqrt(np.mean(lateral**2))),
            "rms_3d_mm":float(np.sqrt(np.mean(magnitude**2))),
            "deepest_mm":float(axis.max(initial=0.))}


def raw_native(case,receipt,stage,output):
    row=read(ROOT/"intake"/(case+".json"))
    saved=read(receipt)
    note=saved["save_receipt"]
    file=pin(Path(note["path"]))
    need(saved["verified"] and note["saved_sha256"]==file["sha256"] and note["bytes"]==file["bytes"],
         "The declared file was not independently reopened and verified through production")
    owner_pid=note["saved_host_pid"]
    product_pid=saved["verification"]["readback"]["pid"]
    identity=details(row["old_original_native"])["same_source_identity"]
    fresh=run(output,file,identity)
    got=details(fresh)
    need(got["pid"] not in (owner_pid,product_pid),"Independent native read used the same process")
    stage_body=read(stage)
    direct=stage_body["preview"]
    native=packet(fresh["arrays"])
    old=packet(row["old_original_native"]["arrays"])
    need(direct["evaluated_geometry_sha256"]==saved["verification"]["readback"]["evaluated_geometry_sha256"],
         "Saved coordinates are not the accepted preview")
    for key in ("triangles","loops","polygons","matrix"):
        need(np.array_equal(native[key],old[key]),"Saved pose/topology mismatch")
    return fresh


def freeze_baselines():
    init=ROOT/"engineering/baseline_001"
    refs={}
    for case in CASES:
        leaf=init/case
        status=read(leaf/"RESULT.json")
        need(status["status"]=="saved_verified","An accepted original medium baseline is not verified")
        stage=read(leaf/"STAGE.json")
        fresh=raw_native(case,leaf/"PRODUCT_REOPEN.json",leaf/"STAGE.json",ROOT/"scoring"/(case+"_baseline"))
        if case=="face":
            historical=A25/"face_engineering_001/independent_native_scoring/NATIVE.npz"
            intended=packet(pin(historical))
            file=packet(fresh["arrays"])
            need(not different(file["local"],intended["local"]).any(),
                 "Actual old Pro selected Face and the 030 reproduction differ")
        refs[case]={"native":fresh,"preview":stage["preview"],"baseline_stage":pin(leaf/"STAGE.json"),
                    "reopen":pin(leaf/"PRODUCT_REOPEN.json"),"delivery":status["delivery"],
                    "selection_source":read(ROOT/"intake"/(case+".json"))["selected_origin"]}
    put(ROOT/"intake/ACCEPTED_BASELINES.json",refs)


def grade(case,leaf,out):
    t0=now()
    candidate=read(leaf/"RESULT.json")
    if candidate["status"]!="saved_verified" and (leaf/"REOPEN_RECONCILIATION.json").is_file():
        recovered=read(leaf/"REOPEN_RECONCILIATION.json")
        need(recovered["raw_result"]==pin(leaf/"RESULT.json")
             and recovered["product_reopen"]==pin(leaf/"PRODUCT_REOPEN.json")
             and recovered["same_attempt"]==pin(leaf/"VERIFICATION_FIRST.json")
             and not recovered["repeated_save_or_verification"],"Cold evidence reconciliation changed")
        candidate=recovered
    need(candidate["status"]=="saved_verified","No real regional saved endpoint")
    out.mkdir(parents=True,exist_ok=False)
    rows=read(ROOT/"intake"/(case+".json"))
    original=packet(rows["old_original_native"]["arrays"])
    accepted=read(ROOT/"intake/ACCEPTED_BASELINES.json")[case]
    old=packet(accepted["native"]["arrays"])
    inp=packet(rows["score_normal_native"]["arrays"])
    rec=raw_native(case,leaf/"PRODUCT_REOPEN.json",leaf/"STAGE.json",out/"regional")
    native=packet(rec["arrays"])
    for arr in (old,inp,native):
        for key in ("triangles","loops","polygons","matrix"):
            need(np.array_equal(arr[key],original[key]),"Accepted reference pose or topology mismatch")
    rule=read(checked(rows["registration"]))
    stage=read(leaf/"STAGE.json")
    ordinary=read(checked(accepted["baseline_stage"]))["original_measure"]
    data=stage["preview"]
    orig,old_pts,reg_pts,ref=(x["world"] for x in (original,old,native,inp))
    mm=rule["units_m"]*1000
    outward=np.asarray(rule["view_direction_outward"],dtype=float)
    outward/=np.linalg.norm(outward)
    edges,dist,corners,transition,fixed,boundary,support=normal_weights(rule,orig,original["triangles"],mm)
    key=np.asarray(rule["barycentric"])
    known=np.zeros(len(orig),dtype=bool)
    nominal=np.zeros(len(orig),dtype=bool)
    sampled=np.zeros(len(orig),dtype=bool)
    for row in ordinary["points"]:
        i=row["vertex"]
        sampled[i]=True
        nominal[i]=row["zone"]=="permitted_write_region"
        known[i]=row["classification"]!="unmatched"
    score=nominal & known
    area=np.zeros(len(orig))
    face=original["triangles"][sampled[original["triangles"]].all(axis=1)]
    surface=ref[face]*mm
    face_area=np.linalg.norm(np.cross(surface[:,1]-surface[:,0],surface[:,2]-surface[:,0]),axis=1)/2
    np.add.at(area,face.ravel(),np.repeat(face_area/3,3))
    start,previous,current=((ref-x)*mm for x in (orig,old_pts,reg_pts))
    axis0,axis1,axis2=(region@outward for region in (start,previous,current))
    tangent0,tangent1,tangent2=(np.linalg.norm(x-ax[:,None]*outward,axis=1)
                             for x,ax in ((start,axis0),(previous,axis1),(current,axis2)))
    diff=different(old["local"],native["local"])
    moved_delta=(reg_pts-old_pts)*mm
    total_delta=np.linalg.norm(moved_delta,axis=1)
    total_before=np.linalg.norm((old_pts-orig)*mm,axis=1)
    total_candidate=np.linalg.norm((reg_pts-orig)*mm,axis=1)
    old_peak=float(total_candidate.max())
    edge_ratio=np.linalg.norm((reg_pts-orig)[edges[:,0]]-(reg_pts-orig)[edges[:,1]],axis=1)*mm/np.maximum(dist,1e-9)
    gains=score & (axis1>.108) & (axis2<=.102)
    losses=score & (axis1<=.102) & (axis2>.108)
    eligible_whole=score & transition & ~fixed & ~boundary
    # Independent connectivity through registered, same-reference support.
    traversal=np.full(len(orig),np.inf)
    traversal[corners[eligible_whole[corners]]]=0.
    join_edges=edges[eligible_whole[edges].all(axis=1)]
    eligible_whole&=np.isfinite(relax(traversal,join_edges,np.ones(len(join_edges))))
    wide=eligible_whole & (axis0>.105)
    ceiling=np.where(wide,np.minimum(axis0-.005,1.018),0.)
    active=(ceiling[edges]>0).any(axis=1)
    smooth=relax(ceiling,edges[active],np.maximum(0.,.55*dist[active]-.004))
    equal_total=smooth*min(1.,total_before.sum()/max(smooth.sum(),np.finfo(float).eps))
    matrix=original["matrix"]
    offset=(equal_total[:,None]*outward/mm) @ np.linalg.inv(matrix[:3,:3]).T
    rounded=(original["local"].astype(float)+offset).astype(np.float32)
    equal_pts=rounded @ matrix[:3,:3].T + matrix[:3,3]
    equal=(ref-equal_pts)*mm
    equal_axis=equal@outward
    eq_tangent=np.linalg.norm(equal-equal_axis[:,None]*outward,axis=1)
    zones={}
    for label,mask in {
        "whole_known_nominal":score,
        "old_brush_support":score & support,
        "authorized_outside_brush":eligible_whole & ~support,
        "known_hard":known & fixed,
        "unknown_nominal":nominal & ~known,
        "old_exterior_boundary":known & boundary,
        "actually_changed":score & diff,
       }.items():
        if label=="unknown_nominal":
            zones[label]={"native_points":int(mask.sum()), "residual":"unknown"}
            continue
        zones[label]={kind:stats(ax[mask],lat[mask],area[mask]) for kind,ax,lat in (
            ("original",axis0,tangent0),("accepted_medium",axis1,tangent1),("new",axis2,tangent2),
            ("same_old_dose_uniform_wide_counterfactual",equal_axis,eq_tangent))}
    protection=(not diff[support | fixed | boundary | ~transition].any())
    zone=zones["whole_known_nominal"]
    healthy=(np.abs(axis0)<=.105) & (tangent0<=.15)
    normal_changes=int(((total_delta>.003) & healthy & known).sum())
    pcheck=stage["review"]["checks"]["contact_and_face_orientation"]
    status=(gains.sum()==(14 if case=="face" else 1) and not losses.any() and protection
            and total_delta.sum()<=rows["max_extra_total_mm"] and old_peak<=1.02 and edge_ratio.max()<=.55
            and normal_changes==0 and not np.any(score & (axis2<-.105) & (axis1>=-.105))
            and zone["new"]["rms_3d_mm"]-zone["accepted_medium"]["rms_3d_mm"]<=.006
            and pcheck["status"]=="pass")
    np.savez_compressed(out/"NATIVE_GRADES.npz",original_axis=axis0,selected_axis=axis1,regional_axis=axis2,
                        comparable=score,locked=support|fixed|boundary,newly_within=gains,
                        same_total_axis=equal_axis,changed=diff,per_vertex_area_mm2=area)
    report={"id":case,"status":"pass" if status else "fail","native":rec,
            "preservation":{"old_support":int(support.sum()),"locked_bitwise":protection,
                 "hard_points":int(fixed.sum()),"source_transition":int(transition.sum()),
                 "source_boundary":int(boundary.sum()),"normal_moved_over_3um":normal_changes},
            "centers_mm":[float(key@ax[corners]) for ax in (axis0,axis1,axis2)],
            "dose":{"old_total_mm":float(total_before.sum()),"additional_total_mm":float(total_delta.sum()),
                 "total_candidate_mm":float(total_candidate.sum()),"peak_mm":old_peak,"max_slope":float(edge_ratio.max()),
                 "fixed_old_dose_wide_planned_mm":float(equal_total.sum()),
                 "fixed_old_dose_wide_rounded_mm":float(np.linalg.norm((equal_pts-orig)*mm,axis=1).sum())},
            "zones":zones,"newly_within":np.flatnonzero(gains).tolist(),"returns_above":np.flatnonzero(losses).tolist(),
            "newly_within_area_mm2":float(area[gains].sum()),
            "changed_native_points":np.flatnonzero(diff).tolist(),"native_grades":pin(out/"NATIVE_GRADES.npz"),
            "safety":pcheck,"elapsed_ns":now()-t0}
    put(out/"QUALITY.json",report)
    print(case,report["status"],report["newly_within"],report["centers_mm"],report["dose"],flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(__doc__)
    cli.add_argument("--freeze-baselines",action="store_true")
    cli.add_argument("--case",choices=CASES)
    cli.add_argument("--leaf",type=Path)
    cli.add_argument("--out",type=Path)
    args=cli.parse_args()
    if args.freeze_baselines:
        freeze_baselines()
    else:
        grade(args.case,args.leaf,args.out)
