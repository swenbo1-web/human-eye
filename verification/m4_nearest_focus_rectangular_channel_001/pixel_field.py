"""Compare the entire target pixel mask to the projected source and rectangular cross sections."""
import argparse
from pathlib import Path
import json
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]

def read(p):return json.loads(p.read_bytes())

def pixels(frame,tri,rims,name,cover=False):
    pose=frame["pose"]
    view=np.asarray(pose["view_matrix"])
    proj=np.asarray(pose["projection_matrix"])
    assert np.array_equal(proj[-1],[0,0,0,1])
    w,h=pose["size_px"]
    def polygon(points):
        pp=np.array(points,dtype=float)
        view_pts=np.column_stack((pp,np.ones(len(pp))))@view.T
        coords=view_pts@proj.T
        xy=(coords[:,:2]/coords[:,3,None]+1)*[.5,-.5]+[0,1]
        return xy*[w-1,h-1]
    row,col=np.ogrid[:h,:w]
    def inside(poly):
        xy=polygon(poly)
        winding=np.sign(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(xy,np.roll(xy,-1,axis=0))))
        if winding==0:return np.zeros((h,w),dtype=bool)
        valid=np.ones((h,w),dtype=bool)
        for (x,y),(s,t) in zip(xy,np.roll(xy,-1,axis=0)):
            valid &= winding*((s-x)*(row+.5-y)-(t-y)*(col+.5-x))>=0
        return valid
    predicted=inside(tri);before=int(predicted.sum());one=[]
    for r in rims:
        predicted &= inside(r)
        one.append(int(predicted.sum()))
    if cover:predicted[:]=False
    idx,=[r["object_index"] for r in frame["image_scope"]["objects"] if r["object_name"]==name]
    with np.load(frame["arrays_path"],allow_pickle=False) as a:
        observed=(a["owners"]==idx)&(a["triangle_ids"]==a["face_patch_offsets"][idx])
    return dict(source_projection_pixels=before,after_each_layer=one,
                predicted=int(predicted.sum()),observed=int(observed.sum()),
                predicted_only=int((predicted & ~observed).sum()),observed_only=int((observed & ~predicted).sum()))

def coords(case,translation=(0,0,0)):
    tri=case["capture"]["meshes"][0]
    offset=np.asarray(translation);target=np.asarray(tri["vertices"])[tri["faces"][0]]+offset
    local_to_world=np.asarray(case["rotation"]).T
    rims=[np.asarray(r["local_ring_xyz"])@local_to_world+case["origin"]+offset for r in case["sections"]]
    return target,rims

def check(which):
    out={}
    if which=="live":
        fixture=ROOT/"preflight/fixture"
        truth=read(fixture/"TRUTH.json")["cases"]
        objs={o["name"]:o for o in read(fixture/"CURRENT_SOURCE.json")["objects"]}
        for k in ("h13","v71","v72"):
            data=read(fixture/"sealed_holdout"/(k+".json"))
            name=truth[k]["target"];T,R=coords(data,np.asarray(objs[name]["matrix_world"])[:3,3])
            for arm in ("A","B"):
                for i,record in enumerate(read(ROOT/"slots"/arm/"cases"/k/"FRAMES.json")):
                    out[f"{arm}:{k}:{i+1}"]=pixels(record["frame"],T,R,name)
    else:
        for where in (HERE,HERE/"additional_occluder"):
            index=read(where/"holdout_inputs/INDEX.json")
            for k in index:
                data=read(where/"holdout_inputs"/(k+".json"));T,R=coords(data)
                folder=where/"holdout_runs"/which/k
                if which=="CAL":
                    if not index[k]["open"]:continue
                    frs=[read(folder/"CALIBRATION.json")["frame"]]
                else:
                    frs=read(folder/"PRODUCER.json")["constructed_frames"]
                for i,frame in enumerate(frs):
                    out[f"{k}:{i+1}"]=pixels(frame,T,R,"Piece",cover=k=="n82")
    path=HERE/f"PIXEL_FIELD_{which}.json"
    if path.exists():assert read(path)==out
    else:path.write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8")
    print(len(out),"frames; differences",[(k,v["predicted_only"],v["observed_only"]) for k,v in out.items() if v["predicted_only"] or v["observed_only"]])
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("arm",choices=["A","B","CAL","live"])
    check(p.parse_args().arm)
