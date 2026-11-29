"""Construct real foreground apertures with known pixel counts in a fixed, independently calibrated view."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import argparse
import sys

import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from holdout_experiment import OLD,g,read,write,rebind,source
from subpatch_diagnostics import local_polygon,project_pixel
from fractions import Fraction as F

def rectangle_in_target(mask,rows,cols,anchor,away=None):
    h,w=mask.shape
    good=mask.copy()
    for dr in range(rows):
        for dc in range(cols):
            good[:h-rows+1,:w-cols+1] &= mask[dr:h-rows+dr+1,dc:w-cols+dc+1]
    points=np.argwhere(good[:h-rows+1,:w-cols+1])
    centers=points+[(rows-1)/2,(cols-1)/2]
    dist=np.sum((centers-anchor)**2,axis=1)
    if away is not None:
        dist[np.linalg.norm(centers-away,axis=1)<11]=np.inf
    i=np.argmin(dist);assert np.isfinite(dist[i])
    r,c=map(int,points[i])
    return (c,r,c+cols,r+rows)

def screen_object(data,pose,rectangles):
    # Tile the rest of a physical plane; rays through the open rectangles encounter no tile.
    xs=sorted({-48,560,*(x for r in rectangles for x in (r[0],r[2]))})
    ys=sorted({-48,560,*(y for r in rectangles for y in (r[1],r[3]))})
    inv=np.linalg.inv(np.array(pose["projection_matrix"])@np.array(pose["view_matrix"]))
    rot=np.asarray(data["rotation"]);origin=np.asarray(data["origin"]);axis=rot[:,2]
    size=np.array(pose["size_px"])-1
    def vertex(x,y):
        screen=(np.array([x,y])/size)*[2,-2]+[-1,1]
        ends=np.array([inv@[*screen,z,1] for z in (-1,1)])
        near,far=ends[:,:3]/ends[:,3,None];line=far-near
        t=(1/1024-np.dot(near-origin,axis))/np.dot(line,axis)
        point=near+t*line
        assert abs((point-origin)@axis-1/1024)<1.e-11
        return point.tolist()
    vertices=[vertex(x,y) for y in ys for x in xs]
    faces=[]
    for j,(y0,y1) in enumerate(zip(ys,ys[1:])):
        for i,(x0,x1) in enumerate(zip(xs,xs[1:])):
            if any(lo<=x0<x1<=hi and top<=y0<y1<=bottom for lo,top,hi,bottom in rectangles):continue
            first=j*len(xs)+i
            a,b,c,d=first,first+1,first+1+len(xs),first+len(xs)
            faces.extend([(a,b,c),(a,c,d)])
    return {"object_id":"D","name":"Panel","vertices":vertices,"faces":faces}

def pin(where):
    base=source("q62",HERE)
    truth=read(HERE/"TRUTH.json")["q62"]
    frame=read(HERE/"holdout_runs/CAL/q62/FRAME.json");pose=frame["pose"]
    with np.load(frame["arrays_path"],allow_pickle=False) as d:
        mask=(d["owners"]==0)&(d["triangle_ids"]==d["face_patch_offsets"][0])
    assert int(mask.sum())==read(HERE/"holdout_runs/CAL/q62/SAMPLE.json")["selected_surface_pixels"]
    direction=list(map(F,truth["interior_direction_local"]))
    _,world=local_polygon(base,[v/direction[2] for v in direction[:2]])
    anchor=np.array(project_pixel(pose,world))
    a=rectangle_in_target(mask,3,3,anchor);middle=np.array([(a[1]+a[3]-1)/2,(a[0]+a[2]-1)/2])
    b=rectangle_in_target(mask,3,3,anchor,away=middle)
    fits={
        "s81":[rectangle_in_target(mask,3,5,anchor)],
        "s82":[rectangle_in_target(mask,4,4,anchor)],
        "s83":[rectangle_in_target(mask,4,5,anchor)],
        "s84":[a,b],
    }
    where.mkdir(parents=True,exist_ok=True);inputs=where/"holdout_inputs";inputs.mkdir(exist_ok=False)
    pins={};expected={}
    for k,holes in fits.items():
        data=deepcopy(base);data["id"]=k;data["shape"]="external_aperture"
        cap=data["capture"];cap["meshes"].append(screen_object(data,pose,holes))
        cap["host_identity"]["object_instances"]["D"]="4"
        cap["display_snapshot"]["objects"].append({"host_id":"D","instance_id":"4","visible_get":True})
        rebind(data)
        raw=g.canonical(data);(inputs/(k+".json")).write_bytes(raw)
        pins[k]=dict(sha256=sha256(raw).hexdigest(),shape=data["shape"],section_count=len(data["sections"]),open=True)
        assert all(np.all(mask[y0:y1,x0:x1]) for x0,y0,x1,y1 in holes)
        count=sum((x1-x0)*(y1-y0) for x0,y0,x1,y1 in holes)
        expected[k]=dict(original_camera_pixel_count=count,rectangles_xy=holes,source_index=0,
                         original_pose_sha256=sha256(g.canonical(pose)).hexdigest())
    (inputs/"INDEX.json").write_bytes(g.canonical(pins));(where/"TRUTH.json").write_bytes(g.canonical(expected))
    print([(k,row["original_camera_pixel_count"],row["rectangles_xy"]) for k,row in expected.items()])
    print(sha256((inputs/"INDEX.json").read_bytes()).hexdigest())

def check(where):
    facts=read(where/"TRUTH.json")
    for k,item in facts.items():
        frame=read(where/"holdout_runs/CAL"/k/"FRAME.json")
        with np.load(frame["arrays_path"],allow_pickle=False) as maps:
            actual=(maps["owners"]==0)&(maps["triangle_ids"]==maps["face_patch_offsets"][0])
        expected=np.zeros_like(actual)
        for x0,y0,x1,y1 in item["rectangles_xy"]:expected[y0:y1,x0:x1]=True
        assert np.array_equal(actual,expected), (k,int(actual.sum()),int(expected.sum()))
        assert int(actual.sum())==read(where/"holdout_runs/CAL"/k/"SAMPLE.json")["selected_surface_pixels"]
        print(k,int(actual.sum()),frame["image_sha256"])
if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("action",choices=("pin","check"));cli.add_argument("folder",type=Path)
    a=cli.parse_args();(pin if a.action=="pin" else check)(a.folder)
