"""Independently check all target pixels, depth at probes, same-object occlusion, and published PNGs."""
import argparse
import base64
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from holdout_experiment import source,read,write
sys.path.insert(0,str(ROOT.parent/"M4-NEAREST-FOCUS-OCCLUSION-MOVE-001/review/admin"))
from frame_pixels import verify_frame,world_ray_hits

def image_points(pose,mesh):
    view=np.asarray(pose["view_matrix"]);projection=np.asarray(pose["projection_matrix"])
    p=np.array(mesh["vertices"],dtype=float)
    cart=np.column_stack((p,np.ones(len(p))))@view.T
    pos=cart@projection.T
    assert np.all(pos[:,3]==1)
    w,h=pose["size_px"]
    xy=((pos[:,:2]+1)*[.5,-.5]+[0,1])*[w-1,h-1]
    return np.column_stack((xy,pos[:,2],-cart[:,2]))

def bary_at(tri,x,y):
    q=tri[0]
    a,b=tri[1,:2]-q[:2],tri[2,:2]-q[:2]
    det=a[0]*b[1]-a[1]*b[0]
    if abs(det)<1.e-12:return None
    dx=x-q[0];dy=y-q[1]
    u=(b[1]*dx-b[0]*dy)/det
    v=(a[0]*dy-a[1]*dx)/det
    inside=(u>=-1.e-10)&(v>=-1.e-10)&(u+v<=1+1.e-10)
    clipped=q[2]+(tri[1,2]-q[2])*u+(tri[2,2]-q[2])*v
    depth=q[3]+(tri[1,3]-q[3])*u+(tri[2,3]-q[3])*v
    return inside&(clipped>=-1)&(clipped<=1)&(depth>0),depth

def full_mask(cap,pose,who,face_idx):
    meshes=cap["meshes"]
    ids={r["host_id"]:r["visible_get"] for r in cap["display_snapshot"]["objects"]}
    owner,=[i for i,m in enumerate(meshes) if m["name"]==who]
    points=[image_points(pose,m) for m in meshes]
    w,h=pose["size_px"]
    selected=points[owner][meshes[owner]["faces"][face_idx]]
    y,x=np.ogrid[:h,:w]
    inside=bary_at(selected,x+.5,y+.5)
    if inside is None or not ids[meshes[owner]["object_id"]]:
        return np.zeros((h,w),dtype=bool),np.full((h,w),np.inf)
    target,target_depth=inside
    for i,m in enumerate(meshes):
        if not ids[m["object_id"]]:continue
        for f,row in enumerate(m["faces"]):
            if (owner,face_idx)==(i,f):continue
            tri=points[i][row]
            low=np.maximum(np.floor(tri[:,:2].min(axis=0)).astype(int),0)
            high=np.minimum(np.ceil(tri[:,:2].max(axis=0)).astype(int)+1,(w,h))
            x0,y0=low;x1,y1=high
            if x1<=x0 or y1<=y0:continue
            patch=target[y0:y1,x0:x1]
            if not patch.any():continue
            ys,xs=np.ogrid[y0:y1,x0:x1]
            hit=bary_at(tri,xs+.5,ys+.5)
            if hit is None:continue
            valid,z=hit
            original=target_depth[y0:y1,x0:x1]
            nearer=z<original
            if (i,f)<(owner,face_idx):nearer|=z==original
            patch &= ~(valid&nearer)
    return target,target_depth

def check_artifact(root,cap,frame,who,face_idx,rc=None):
    basic=verify_frame(root,cap,frame,who,face_idx,rc)
    expected,z=full_mask(cap,frame["pose"],who,face_idx)
    owner,=[i for i,m in enumerate(cap["meshes"]) if m["name"]==who]
    with np.load(frame["arrays_path"],allow_pickle=False) as maps:
        actual=(maps["owners"]==owner)&(maps["triangle_ids"]==maps["face_patch_offsets"][owner]+face_idx)
        diff=int((actual!=expected).sum())
        assert diff==0,(who,face_idx,frame["image_path"],int(actual.sum()),int(expected.sum()),diff)
        err=float(np.max(np.abs(maps["depth"][actual]-z[actual]))) if actual.any() else 0.
        assert err<1.e-10,err
        basic.update(independent_pixel_difference=diff,max_target_depth_residual_m=err,
                     target_mask_sha256=sha256(np.packbits(actual,bitorder="little").tobytes()).hexdigest())
    return basic

def run(where,arm):
    out={}
    truth=read(where/"TRUTH.json")
    for k in read(where/"holdout_inputs/INDEX.json"):
        data=source(k,where);cap=data["capture"]
        row=truth[k].get("selected_source_index",0)
        dest=where/"holdout_runs"/arm/k
        if arm=="CAL":
            if not data["clear_direction_world"]:continue
            frame=read(dest/"FRAME.json");raw=read(dest/"SAMPLE.json")
            rec=check_artifact(dest,cap,frame,"Piece",row)
            assert rec["selected_pixels"]==raw["selected_surface_pixels"]
            out[k]={"frames":[rec],"visible":rec["selected_pixels"]>=16}
            continue
        tx=read(dest/"REQUEST.json");rx=read(dest/"RESPONSE.json")
        assert tx["params"]["name"]=="human_eye_scene_observe" and tx["params"]["arguments"]==data["arguments"]
        assert not rx["result"].get("isError")
        text,im=rx["result"]["content"]
        import json
        content=json.loads(text["text"])
        original=read(dest/"PRODUCER.json")
        public=content["facts"]["focus"]
        assert public==original["facts"]["focus"]
        nearest=public["nearest_surface"];wit=nearest["witness"]
        assert nearest["distance_m"]==.25 and public["primary_source_triangle_index"]==row and wit["a"]["source_triangle_index"]==row and wit["b"]["source_triangle_index"]==0
        pxy=[]
        for key,name in [("a","Piece"),("b","Reference")]:
            m,=[m for m in cap["meshes"] if m["name"]==name]
            assert m["object_id"]==wit[key]["host_id"]
            p=np.array(wit[key]["point_m"])
            tri=np.array(m["vertices"])[m["faces"][wit[key]["source_triangle_index"]]]
            coeff=np.linalg.lstsq((tri[1:]-tri[:1]).T,p-tri[0],rcond=None)[0]
            assert min(*coeff,1-sum(coeff))>=-1.e-10 and np.linalg.norm(p-(tri[0]+coeff@(tri[1:]-tri[:1])))<1.e-10
            pxy.append(p)
        assert np.allclose(pxy[1]-pxy[0],-.25*np.array(data["rotation"])[:,2],atol=1.e-14,rtol=0)
        frame,=original["frames"]
        assert im["type"]=="image" and base64.b64decode(im["data"],validate=True)==Path(frame["image_path"]).read_bytes()
        pix=public["sample"].get("sampled_pixel")
        rc=[pix["row"],pix["column"]] if pix else None
        frames=[check_artifact(dest,cap,f,"Piece",row,rc if f["frame_identity"]==frame["frame_identity"] else None) for f in original["constructed_frames"]]
        chosen,=[v for v,f in zip(frames,original["constructed_frames"]) if f["frame_identity"]==frame["frame_identity"]]
        assert len(frames)==original["work"]["raster_completed"]<=2
        assert (content["status"]=="complete")==(chosen["selected_pixels"]>=16)
        assert chosen["selected_pixels"]==public["sample"]["selected_surface_pixels"]
        stage=original["stages"].get("focus_view_direction_selection",{})
        out[k]=dict(status=content["status"],visible=chosen["selected_pixels"]>=16,frames=frames,
                    pixels=chosen["selected_pixels"],printed_pixel=rc,selected_view=stage.get("chosen_candidate"),
                    probe_stats={key:v for key,v in original["work"].items() if "probe" in key},source_row=row,
                    public_response_text_bytes=len(text["text"].encode()),public_response_png_bytes=chosen["png_bytes"])
    write(where/(arm+"_REVIEW.json"),out)
    print(arm,[(k,v["visible"],v["frames"][-1]["selected_pixels"]) for k,v in out.items()])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("where",type=Path);p.add_argument("arm");a=p.parse_args()
    run(a.where,a.arm)
