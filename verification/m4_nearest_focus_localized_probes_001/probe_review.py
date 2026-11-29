"""Validate private sampling records using independent first-depth rays and actual mesh apertures."""
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import json
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from pixel_review import read,write,source,image_points,full_mask
from holdout_experiment import OLD
sys.path.insert(0,str(OLD))
from bounded_patch_probes import project_meshes,signed


def first_depth(triangles,row,column):
    p=(F(2*column+1,2),F(2*row+1,2))
    nearest=None;winners=set()
    for box,a,b,c,area,owner,face,_ in triangles:
        if not box[0]<=p[0]<=box[1] or not box[2]<=p[1]<=box[3]:continue
        weights=(signed(b,c,p)/area,signed(c,a,p)/area,signed(a,b,p)/area)
        if min(weights)<0:continue
        z=sum(u*t[2] for u,t in zip(weights,(a,b,c)))
        if not -1<=z<=1:continue
        depth=sum(u*t[3] for u,t in zip(weights,(a,b,c)))
        if depth<=0:continue
        if nearest is None or depth<nearest:
            nearest=depth;winners={(owner,face)}
        elif depth==nearest:winners.add((owner,face))
    return nearest,winners

def aperture_membership(pose,triangle,rims):
    polys=[image_points(pose,dict(vertices=np.asarray(p).tolist()))[:,:2] for p in [triangle,*rims]]
    w,h=pose["size_px"]
    xmin,ymin=np.maximum(0,np.floor(np.max([p.min(axis=0) for p in polys],axis=0)).astype(int))
    xmax,ymax=np.minimum((w-1,h-1),np.ceil(np.min([p.max(axis=0) for p in polys],axis=0)).astype(int))
    yes=np.zeros((h,w),dtype=bool);maybe=yes.copy()
    if xmax<xmin or ymax<ymin:return yes,maybe
    y,x=np.mgrid[ymin:ymax+1,xmin:xmax+1]
    lo=np.ones_like(x,dtype=bool);hi=lo.copy()
    for poly in polys:
        other=np.roll(poly,-1,axis=0)
        sign=np.sign(np.sum(poly[:,0]*other[:,1]-other[:,0]*poly[:,1]))
        assert sign!=0
        for a,b in zip(poly,other):
            d=b-a
            side=sign*(d[0]*(y+.5-a[1])-d[1]*(x+.5-a[0]))
            fuzz=1.e-8*(abs(d[0])+abs(d[1])+1.)
            lo &= side>fuzz;hi &= side>=-fuzz
    yes[ymin:ymax+1,xmin:xmax+1]=lo
    maybe[ymin:ymax+1,xmin:xmax+1]=hi
    return yes,maybe

def geometry(data,cap,target,source_row,offset=(0,0,0)):
    owner,=[i for i,m in enumerate(cap["meshes"]) if m["name"]==target]
    mesh=cap["meshes"][owner]
    tri=np.array(mesh["vertices"])[mesh["faces"][source_row]]
    rims=[np.array(sec["local_ring_xyz"])@np.array(data["rotation"]).T+data["origin"]+np.array(offset)
          for sec in data["sections"]]
    return owner,tri,rims

def inspect(producer,cap,target,row,triangle,rims):
    stage=producer["stages"].get("focus_view_direction_selection",{})
    local=(stage.get("rectangular_channel") or {}).get("localized_probe")
    work=producer["work"]
    grid_count=len(stage.get("votes",{}))*64
    assert work.get("focus_view_probe_samples",0)==grid_count
    if not local:
        assert work.get("focus_localized_probe_samples",0)==0
        return {"used":False,"grid_samples":grid_count,"localized_samples":0}
    assert stage["chosen_candidate"]==local["selected_candidate"] or local["selected_candidate"] is None
    assert local["minimum_hits"]==16 and local["sample_limit"]==64 and 0<=local["samples_checked"]<=64
    assert local["uniform_votes"] and not any(local["uniform_votes"].values())
    owner,=[i for i,m in enumerate(cap["meshes"]) if m["name"]==target]
    seen=set();dirs={};success=[]
    for name,entry in local["candidates"].items():
        pose=entry["pose"];w,h=pose["size_px"]
        assert w==h and name==pose["name"] and np.allclose(pose["target_to_eye_unit"],
             stage["directions_world"][name],atol=1.e-15,rtol=0)
        fixture_grid=[((2*r+1)*h//16,(2*c+1)*w//16) for r in range(8) for c in range(8)]
        valid,maximum=aperture_membership(pose,triangle,rims)
        for rc in fixture_grid:valid[rc]=maximum[rc]=False
        assert int(valid.sum())<=entry["eligible_pixel_centres"]<=int(maximum.sum()),(name,valid.sum(),entry["eligible_pixel_centres"],maximum.sum())
        triangles=project_meshes(cap,pose)
        actual_uniform=sum((owner,row) in first_depth(triangles,*rc)[1] for rc in fixture_grid)
        assert actual_uniform==local["uniform_votes"][name]==0
        src_id=sha256(np.array(pose["projection_matrix"],dtype="<f8").tobytes()+np.array(pose["view_matrix"],dtype="<f8").tobytes()).hexdigest()
        hits=0;ties=0;groups={};residual=0.
        dims=full_mask(cap,pose,target,row)[0]
        for item in entry["samples"]:
            r,c=item["row"],item["column"]
            assert type(r) is int and type(c) is int and 0<=r<h and 0<=c<w and maximum[r,c]
            assert (r,c) not in fixture_grid and (src_id,r,c) not in seen
            seen.add((src_id,r,c))
            assert "target_hit" in item
            distance,near=first_depth(triangles,r,c)
            predicted=(item["owner_object_index"],item["owner_source_triangle_index"])
            if distance is None:
                assert predicted==(None,None) and item["depth_m"] is None
            else:
                assert predicted in near,(name,(r,c),predicted,near)
                err=abs(float(distance)-item["depth_m"]);residual=max(residual,err)
                assert err<1.e-9
            hit=predicted==(owner,row)
            assert hit==item["target_hit"]==bool(dims[r,c])
            assert not hit or near=={(owner,row)}
            hits+=hit;ties+=len(near)>1
            which=("background" if distance is None else str(cap["meshes"][predicted[0]]["name"])+"/"+str(predicted[1]))
            groups[which]=groups.get(which,0)+1
        assert hits==entry["hits"]
        dirs[name]=dict(eligible=entry["eligible_pixel_centres"],ambiguous_support_boundary_pixels=int((maximum&~valid).sum()),
                    actual_targets_at_this_pose=int(dims.sum()),locations=len(entry["samples"]),confirmed=hits,
                    coincident_non_target_depths=ties,max_depth_residual_m=residual,owner_and_source_counts=groups)
        if hits>=16:success.append(name)
    assert len(seen)==local["samples_checked"]==work["focus_localized_probe_samples"]
    assert work["focus_total_probe_samples"]==grid_count+len(seen)
    assert work["focus_localized_probe_hits"]==sum(d["confirmed"] for d in dirs.values())
    assert success==([local["selected_candidate"]] if local["selected_candidate"] else [])
    if success:
        frame,=producer["frames"]
        matched=local["candidates"][success[0]]
        assert frame["view_name"]==frame["pose"]["name"]=="FOCUS"
        assert matched["pose"]["name"]==success[0]==stage["chosen_candidate"]
        assert frame["pose"]==dict(matched["pose"],name="FOCUS")
        assert dirs[success[0]]["actual_targets_at_this_pose"]==producer["facts"]["focus"]["sample"]["selected_surface_pixels"]
        with np.load(frame["arrays_path"],allow_pickle=False) as arr:
            for item in matched["samples"]:
                rc=(item["row"],item["column"]);o=item["owner_object_index"]
                if o is not None:
                    assert int(arr["owners"][rc])==o and int(arr["triangle_ids"][rc])==arr["face_patch_offsets"][o]+item["owner_source_triangle_index"]
                    assert abs(float(arr["depth"][rc])-item["depth_m"])<1.e-9
                else:assert arr["owners"][rc]==-1
    return dict(used=True,grid_samples=grid_count,localized_samples=len(seen),localized_ns=local["elapsed_ns"],
                setup_ns=local["setup_ns"],depth_sample_ns=local["sample_ns"],chosen=local["selected_candidate"],
                total_samples=grid_count+len(seen),scanlines=local["scanlines_checked"],directions=dirs)

def suite(where,arm):
    out={};truth=read(where/"TRUTH.json")
    for k in read(where/"holdout_inputs/INDEX.json"):
        data=source(k,where);cap=data["capture"];row=truth[k].get("selected_source_index",0)
        _,tri,rims=geometry(data,cap,"Piece",row)
        pr=read(where/"holdout_runs"/arm/k/"PRODUCER.json")
        out[k]=inspect(pr,cap,"Piece",row,tri,rims)
    dest=where/(arm+"_PROBE_VERIFICATION.json")
    if dest.exists():assert read(dest)==out
    else:write(dest,out)
    print([(k,v["localized_samples"],v.get("chosen")) for k,v in out.items()])
if __name__=="__main__":suite(Path(sys.argv[1]),sys.argv[2])
