"""Reconcile exact rays with the public raster's binary64 clipping and boundary rule at pixel centres."""
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from independent_inputs import full_mask
from pixel_review import verify_frame
from probe_review import first_depth, project_meshes, aperture_membership
from audit_foreground import fixed_grid, camera_id

def cut(points):
    for axis in range(3):
        for bound,sign in ((-1.,1.),(1.,-1.)):
            outside=(points[:,axis]-bound)*sign < 0
            if not outside.any():continue
            if outside.all():return []
            new=[]
            for i,b in enumerate(points):
                a=points[i-1]
                if outside[i]!=outside[i-1]:
                    da=sign*(a[axis]-bound);db=sign*(b[axis]-bound);t=da/(da-db)
                    q=a*(1-t)+b*t;q[axis]=bound;new.append(q)
                if not outside[i]:new.append(b)
            points=np.array(new)
    return points

def rounded_first(cap,pose,addrs):
    """Reference all visible faces in source order at the specified pixel centres."""
    addrs=list(addrs)
    if not addrs:return []
    size=pose["size_px"][0]
    view=np.array(pose["view_matrix"]);proj=np.array(pose["projection_matrix"])
    y,x=np.array(addrs).T+.5
    depths=np.full(len(x),np.inf);ids=np.full((len(x),2),-1,dtype=int)
    display={r["host_id"]:r["visible_get"] for r in cap["display_snapshot"]["objects"]}
    for owner,m in enumerate(cap["meshes"]):
        if not display[m["object_id"]]:continue
        cam=np.array(m["vertices"])@view[:3,:3].T+view[:3,3]
        ndc=cam@proj[:3,:3].T+proj[:3,3];points=np.c_[ndc,-cam[:,2]]
        for row,indices in enumerate(m["faces"]):
            poly=cut(points[indices])
            for j in range(1,len(poly)-1):
                t=poly[[0,j,j+1]]
                (ax,bx,cx),(ay,by,cy)=(1+t[:,0])*(size-1)/2,(1-t[:,1])*(size-1)/2
                area=(bx-ax)*(cy-ay)-(by-ay)*(cx-ax)
                if abs(area)<=np.finfo(float).eps*size*size*8:continue
                use=(x>=max(0,np.floor(min(ax,bx,cx)))+.5)&(x<=min(size-1,np.ceil(max(ax,bx,cx)))+.5)
                use&=(y>=max(0,np.floor(min(ay,by,cy)))+.5)&(y<=min(size-1,np.ceil(max(ay,by,cy)))+.5)
                if not use.any():continue
                a=((bx-x)*(cy-y)-(by-y)*(cx-x))/area;b=((cx-x)*(ay-y)-(cy-y)*(ax-x))/area
                c=1-a-b;z=a*t[0,3]+b*t[1,3]+c*t[2,3]
                use&=(a>=-1.e-10)&(b>=-1.e-10)&(c>=-1.e-10)&(z>0)&(z<depths)
                depths[use]=z[use];ids[use]=(owner,row)
    return [(None if a<0 else (int(a),int(b)),float(d)) for (a,b),d in zip(ids,depths)]

def check_frame(loc,cap,frame,target,row,rc=None):
    basic=verify_frame(loc,cap,frame,target,row,rc)
    owner,=[i for i,m in enumerate(cap["meshes"]) if m["name"]==target]
    expected,z=full_mask(cap,frame["pose"],target,row)
    with np.load(frame["arrays_path"],allow_pickle=False) as m:
        got=(m["owners"]==owner)&(m["triangle_ids"]==m["face_patch_offsets"][owner]+row)
        coords=np.argwhere(got!=expected).tolist()
        checked=rounded_first(cap,frame["pose"],coords)
        for (r,c),(which,distance) in zip(coords,checked):
            i=int(m["owners"][r,c]);j=int(m["triangle_ids"][r,c]-m["face_patch_offsets"][i]) if i>=0 else None
            assert which==((i,j) if i>=0 else None) and (i<0 or abs(m["depth"][r,c]-distance)<1.e-10)
        err=float(np.abs(m["depth"][got]-z[got]).max()) if got.any() else 0.
        assert err<1.e-10
        basic.update(ideal_mask_boundary_reconciled=len(coords),boundary_rc=coords,maximum_target_depth_residual_m=err,
                     mask_sha=sha256(np.packbits(got,bitorder="little").tobytes()).hexdigest())
    return basic

def check_rays(pr,cap,name,row,tri,rims):
    st=pr["stages"].get("focus_view_direction_selection",{})
    loc=(st.get("rectangular_channel") or {}).get("localized_probe");w=pr["work"]
    uniform=64*len(st.get("votes",{}));assert w.get("focus_view_probe_samples",0)==uniform
    if not loc:
        assert w.get("focus_localized_probe_samples",0)==0
        return dict(used=False,extra=0,uniform=uniform,per_camera={})
    assert loc["minimum_hits"]==16 and loc["sample_limit"]==64 and not any(loc["uniform_votes"].values())
    target,=[i for i,m in enumerate(cap["meshes"]) if m["name"]==name]
    selected=(target,row);extra=set();summary={};wins=[];hit_total=0
    for camera,e in loc["candidates"].items():
        pose=e["pose"];sig=camera_id(pose);assert pose["name"]==camera and np.allclose(pose["target_to_eye_unit"],st["directions_world"][camera],atol=1.e-15,rtol=0)
        support,maximum=aperture_membership(pose,tri,rims);grid=sorted(fixed_grid(pose))
        for rc in grid:support[rc]=maximum[rc]=False
        assert support.sum()<=e["eligible_pixel_centres"]<=maximum.sum()
        samples=e["samples"];coords=[(s["row"],s["column"]) for s in samples]
        dr=rounded_first(cap,pose,grid+coords);ref=project_meshes(cap,pose)
        owners=[k for k,d in dr[:64]];assert owners.count(selected)==loc["uniform_votes"][camera]==0
        near_edges=[];maxerr=0.
        for rc,reply,(chosen,d) in zip(coords,samples,dr[64:]):
            assert rc not in grid and (sig,rc) not in extra and maximum[rc]
            extra.add((sig,rc))
            claimed=(reply["owner_object_index"],reply["owner_source_triangle_index"]) if reply["owner_object_index"] is not None else None
            assert chosen==claimed and reply["target_hit"]==(chosen==selected),(camera,rc,chosen,claimed)
            if claimed is None:assert reply["depth_m"] is None
            else:assert abs(reply["depth_m"]-d)<1.e-10
            exact,winners=first_depth(ref,*rc)
            if exact is not None:
                maxerr=max(maxerr,abs(d-float(exact)));assert maxerr<1.e-9,(rc,d,exact)
            if (min(winners) if winners else None)!=chosen:
                near_edges.append(dict(rc=rc,raster_source=chosen,exact_sources=sorted(winners),error_m=(abs(d-float(exact)) if exact is not None else None)))
        votes=sum(x["target_hit"] for x in samples)
        assert votes==e["hits"]
        if votes>=16:wins.append(camera)
        hit_total+=votes
        ideal,_=full_mask(cap,pose,name,row)
        summary[camera]=dict(eligible=e["eligible_pixel_centres"],samples=len(coords),confirmed=votes,
                  independent_analytic_pixels=int(ideal.sum()),max_depth_residual_m=maxerr,boundary_reconciled=near_edges,pose_sha=sig)
    assert len(extra)==w["focus_localized_probe_samples"]==loc["samples_checked"]<=64 and w["focus_localized_probe_hits"]==hit_total
    assert wins==([loc["selected_candidate"]] if loc["selected_candidate"] else []) and w["focus_total_probe_samples"]==uniform+len(extra)
    if wins:
        e=loc["candidates"][wins[0]];f,=pr["frames"];assert f["pose"]==dict(e["pose"],name="FOCUS") and st["chosen_candidate"]==wins[0]
        with np.load(f["arrays_path"],allow_pickle=False) as m:
            for s in e["samples"]:
                i,j=s["row"],s["column"];oi=int(m["owners"][i,j]);assert oi==(-1 if s["owner_object_index"] is None else s["owner_object_index"])
                if oi>=0:assert (m["triangle_ids"][i,j]==m["face_patch_offsets"][oi]+s["owner_source_triangle_index"]
                                   and abs(m["depth"][i,j]-s["depth_m"])<1.e-10)
    return dict(used=True,uniform=uniform,extra=len(extra),selected=loc["selected_candidate"],per_camera=summary,
                hits=hit_total,local_ms=loc["elapsed_ns"]/1.e6)
