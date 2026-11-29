"""Audit physical sample ownership, per-view support, and the global cost of active observation."""
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from blind_foreground import OLD,read,write,source
from probe_review import first_depth,project_meshes,aperture_membership,geometry
from pixel_review import full_mask

def camera_id(pose):
    return sha256(np.asarray([pose["view_matrix"],pose["projection_matrix"]],dtype="<f8").tobytes()).hexdigest()

def fixed_grid(pose):
    w,h=pose["size_px"]
    return {((2*r+1)*h//16,(2*c+1)*w//16) for r in range(8) for c in range(8)}

def check_ray_geometry(product,cap,name,face,triangle,rims,feedback=None):
    stage=product["stages"].get("focus_view_direction_selection",{})
    local=(stage.get("rectangular_channel") or {}).get("localized_probe")
    work=product["work"];uniform=len(stage.get("votes",{}))*64
    assert work.get("focus_view_probe_samples",0)==uniform
    if not local:
        assert not work.get("focus_localized_probe_samples",0)
        return dict(used=False,uniform=uniform,extra=0,chosen=None)
    assert local["minimum_hits"]==16 and local["sample_limit"]==64
    assert local["uniform_votes"] and not any(local["uniform_votes"].values())
    if feedback is not None:
        from feedback_proof import check_work
        check_work(local,work,product,cap)
    target,=[i for i,m in enumerate(cap["meshes"]) if m["name"]==name];target_key=(target,face)
    seen=set();records={};passed=[]
    for camera,entry in local["candidates"].items():
        pose=entry["pose"];assert pose["name"]==camera
        assert np.allclose(pose["target_to_eye_unit"],stage["directions_world"][camera],rtol=0,atol=1e-15)
        posesig=camera_id(pose);grid=fixed_grid(pose)
        support,maximum=aperture_membership(pose,triangle,rims)
        for pos in grid:support[pos]=maximum[pos]=False
        assert int(support.sum())<=entry["eligible_pixel_centres"]<=int(maximum.sum()),(camera,entry["eligible_pixel_centres"],int(support.sum()),int(maximum.sum()))
        reference=project_meshes(cap,pose)
        # A source-order tie can matter when a hidden-by-order duplicate occupies the same depth.
        assert sum(min(winners)==target_key for pos in grid if (winners:=first_depth(reference,*pos)[1]))==local["uniform_votes"][camera]==0
        visible,_=full_mask(cap,pose,name,face)
        hits=tied=0;error=0.;owners={};rows=[]
        for item in entry["samples"]:
            r,c=item["row"],item["column"];pos=(r,c);remaining_key=posesig,r,c
            assert type(r) is int and type(c) is int and 0<=r<maximum.shape[0] and 0<=c<maximum.shape[1]
            assert maximum[pos] and pos not in grid and remaining_key not in seen
            seen.add(remaining_key)
            nearest,winners=first_depth(reference,r,c)
            claimed=item["owner_object_index"],item["owner_source_triangle_index"]
            if not winners:
                assert claimed==(None,None) and item["depth_m"] is None
            else:
                assert all(type(i) is int and i>=0 for i in claimed) and np.isfinite(item["depth_m"])
                assert claimed in winners,(camera,pos,claimed,winners)
                error=max(error,abs(float(nearest)-item["depth_m"]))
                assert error<1.e-9
            hit=claimed==target_key
            assert hit==item["target_hit"]==bool(visible[pos])
            if len(winners)>1 and target_key in winners:
                assert (min(winners)==target_key)==hit
            tied+=len(winners)>1
            hits+=hit;key="background" if claimed[0] is None else cap["meshes"][claimed[0]]["name"]+"/"+str(claimed[1])
            owners[key]=owners.get(key,0)+1
            rows.append((r,c,claimed[0],claimed[1],item["depth_m"],hit))
        assert hits==entry["hits"]
        records[camera]=dict(pose_sha256=posesig,eligible_centres=entry["eligible_pixel_centres"],actual_pixels=int(visible.sum()),
                confirmed=hits,samples=len(rows),nearest_ties=tied,maximum_depth_residual_m=error,source_counts=owners)
        if feedback is not None:
            records[camera]["foreground"]=feedback(stage,local,entry,pose,cap,target_key,triangle,support,maximum,visible,rows)
        if hits>=16:passed.append(camera)
    assert len(seen)==local["samples_checked"]==work["focus_localized_probe_samples"]<=64
    assert work["focus_total_probe_samples"]==uniform+len(seen)
    assert work["focus_localized_probe_hits"]==sum(v["confirmed"] for v in records.values())
    assert passed==([local["selected_candidate"]] if local["selected_candidate"] else []),"single-camera support changed"
    if passed:
        camera=passed[0];entry=local["candidates"][camera];frame,=product["frames"]
        assert stage["chosen_candidate"]==camera and frame["view_name"]==frame["pose"]["name"]=="FOCUS"
        assert frame["pose"]==dict(entry["pose"],name="FOCUS")
        assert product["facts"]["focus"]["sample"]["selected_surface_pixels"]==records[camera]["actual_pixels"]
        with np.load(frame["arrays_path"],allow_pickle=False) as maps:
            for sample in entry["samples"]:
                pos=sample["row"],sample["column"];owner=sample["owner_object_index"]
                if owner is None:assert int(maps["owners"][pos])==-1
                else:
                    assert int(maps["owners"][pos])==owner
                    assert int(maps["triangle_ids"][pos])==int(maps["face_patch_offsets"][owner])+sample["owner_source_triangle_index"]
                    assert abs(float(maps["depth"][pos])-sample["depth_m"])<1.e-9
    fg=local.get("foreground_feedback",{})
    summary={k:fg[k] for k in ("state","initial_samples","feedback_samples","ordinary_remainder_samples","faces_checked","certified_faces","span_checks","scanlines_checked","elapsed_ns","prepare_ns","probe_ns") if k in fg}
    return dict(used=True,uniform=uniform,extra=len(seen),total=uniform+len(seen),selected=local["selected_candidate"],foreground=summary,
                per_camera=records,elapsed_ms=local["elapsed_ns"]/1e6,setup_ms=local["setup_ns"]/1e6,
                depth_ms=local["sample_ns"]/1e6,scanlines=local["scanlines_checked"])

def verify_blind(arm,feedback=None,where=HERE):
    results={}
    for k,t in read(where/"TRUTH.json").items():
        data=source(k,where);cap=data["capture"];row=t["selected_source_index"]
        _,tri,rims=geometry(data,cap,"Piece",row)
        product=read(where/"holdout_runs"/arm/k/"PRODUCER.json")
        results[k]=check_ray_geometry(product,cap,"Piece",row,tri,rims,feedback)
    return results

if __name__=="__main__":
    arm=sys.argv[1];where=Path(sys.argv[2]) if len(sys.argv)>2 else HERE
    if arm=="B":
        from feedback_proof import verify_feedback
        proofs=verify_blind("B",verify_feedback,where)
    else:proofs=verify_blind(arm,where=where)
    write(where/(arm+"_RAYS.json"),proofs)
    print([(k,r["extra"],r.get("selected")) for k,r in proofs.items()])
