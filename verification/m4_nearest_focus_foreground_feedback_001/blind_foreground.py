"""Predeclare physical holdouts for foreground feedback, then run the unmodified public service on each."""
import argparse
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PREVIOUS=ROOT.parent/"M4-NEAREST-FOCUS-LOCALIZED-PROBES-001"
OLD=PREVIOUS/"review/admin"
sys.path.insert(0,str(OLD))
from holdout_experiment import g,read,write,rebind,source,run
from threshold_apertures import rectangle_in_target

# The original housing, target and reference geometry are independent of any new plate.
CASES={
 "a01":("q61","rect16"), "a02":("q63","rect15"), "a03":("q66","triangle20"),
 "a04":("q62","slit17"), "a05":("q66","two_depths"), "a06":("q62","islands17"),
 "a07":("q63","hidden"), "a08":("q66","same_owner20"), "a09":("q66","same_owner_closed"),
 "a10":("q61","same_mesh_behind"), "a11":("q62","same_mesh_at_source"),
 "a12":("q66","crossing"), "a13":("q62","large_mesh"), "a14":("q66","triangle_reorder"),
 "a15":("q61","closed"), "a16":("q63","behind"), "a17":("q66","two_owners16"),
}

def base_scene(key):
    original=source(key,OLD)
    calc=read(OLD/"holdout_runs/CAL"/key/"FRAME.json");pose=calc["pose"]
    with np.load(calc["arrays_path"],allow_pickle=False) as arrays:
        mask=(arrays["owners"]==0)&(arrays["triangle_ids"]==arrays["face_patch_offsets"][0])
    assert int(mask.sum())==read(OLD/"CAL_REVIEW.json")[key]["frames"][0]["selected_pixels"]
    return deepcopy(original),pose,mask

class Plane:
    """Back-project screen coordinates to a real world plane at the chosen object-local depth."""
    def __init__(self,data,pose):
        self.axis=np.asarray(data["rotation"])[:,2]
        self.origin=np.asarray(data["origin"])
        self.inverse=np.linalg.inv(np.array(pose["projection_matrix"])@np.array(pose["view_matrix"]))
        self.size=np.asarray(pose["size_px"])-1

    def point(self,x,y,z):
        sx,sy=np.array([x,y])/self.size*[2,-2]+[-1,1]
        endpoints=np.array([self.inverse@[sx,sy,v,1.] for v in (-1.,1.)])
        a,b=endpoints[:,:3]/endpoints[:,3,None];line=b-a
        p=a+((z-(a-self.origin)@self.axis)/(line@self.axis))*line
        return p.tolist()

def panel(plane,holes,level,name="Plate",diagonal=False):
    edge=(-48,560)
    xs=sorted(set(edge)|{v for x,y,xx,yy in holes for v in (x,xx)})
    ys=sorted(set(edge)|{v for x,y,xx,yy in holes for v in (y,yy)})
    verts=[plane.point(x,y,level) for y in ys for x in xs]
    faces=[]
    for j,(y,yy) in enumerate(zip(ys,ys[1:])):
        for i,(x,xx) in enumerate(zip(xs,xs[1:])):
            c=j*len(xs)+i
            a,b,d,e=c,c+1,c+len(xs),c+len(xs)+1
            hole=any(l<=x<xx<=r and t<=y<yy<=u for l,t,r,u in holes)
            if not hole:faces.extend(([a,b,e],[a,e,d]))
            elif diagonal:faces.append([b,e,d])
    return dict(name=name,object_id=name,vertices=verts,faces=faces)

def primitive(mesh,vertices):
    i=len(mesh["vertices"])
    mesh["vertices"].extend(vertices)
    mesh["faces"].append([i,i+1,i+2])

def add_object(cap,mesh,visible):
    key=mesh["object_id"];identifier=str(1+len(cap["meshes"]))
    cap["meshes"].append(mesh)
    cap["host_identity"]["object_instances"][key]=identifier
    cap["display_snapshot"]["objects"].append(dict(host_id=key,instance_id=identifier,visible_get=visible))

def add_to_target(cap,mesh):
    target=cap["meshes"][0];offset=len(target["vertices"])
    target["vertices"].extend(mesh["vertices"])
    target["faces"].extend([[i+offset for i in row] for row in mesh["faces"]])

def construct(label,base,mode):
    data,pose,mask=base_scene(base)
    anchor=np.argwhere(mask).mean(axis=0) + [1.75,-2.25]
    def rect(h,w,away=None):
        return rectangle_in_target(mask,h,w,anchor,away=away)
    def centre(a):
        x,y,xx,yy=a;return np.array([(y+yy-1)/2,(x+xx-1)/2])
    plane=Plane(data,pose);cap=data["capture"]
    z=1/128
    target=cap["meshes"][0]
    tverts=np.asarray(target["vertices"])[target["faces"][0]]
    if mode=="rect15":holes=[rect(3,5)]
    elif mode in ("rect16","two_owners16","two_depths"):holes=[rect(4,4)]
    elif mode in ("triangle20","triangle_reorder"):holes=[rect(5,8)]
    elif mode=="slit17":holes=[rect(1,17)]
    elif mode=="islands17":
        one=rect(3,3);holes=[one,rect(2,4,away=centre(one))]
    elif mode in ("same_owner20","same_mesh_behind","same_mesh_at_source","large_mesh"):holes=[rect(5,4)]
    elif mode=="crossing":holes=[rect(8,8)]
    else:holes=[]
    current=panel(plane,holes,z,diagonal=mode in ("triangle20","triangle_reorder"))
    panels=[current]
    if mode=="two_depths":
        x,y,xx,yy=holes[0]
        # A narrow vertical slot in the first plate hides the second horizontal slot until the view is refined.
        panels=[panel(plane,[(x,-48,xx,560)],z,"NearPlate"),panel(plane,[(-48,y,560,yy)],z/3,"FarPlate")]
    elif mode=="two_owners16":
        i=len(current["faces"])//2
        second=deepcopy(current);second.update(name="OtherHalf",object_id="OtherHalf",faces=second["faces"][i:])
        current["faces"]=current["faces"][:i];panels.append(second)
    elif mode=="same_mesh_behind":
        primitive(current,(tverts-plane.axis/16).tolist())
    elif mode=="same_mesh_at_source":
        primitive(current,tverts.tolist())
    elif mode=="crossing":
        x,y,xx,yy=holes[0];cx,cy=(x+xx)/2,(y+yy)/2
        uv=[(cx-32,cy-28),(cx+32,cy-28),(cx,cy+32)]
        # This face crosses the source depth within the opening.
        primitive(current,[plane.point(px,py,(px-cx)/2048) for px,py in uv])
    elif mode=="large_mesh":
        for i in range(60):
            px=-36+(i%10)*2;py=-36+(i//10)*2
            primitive(current,[plane.point(px,py,-1/64),plane.point(px+1,py,-1/64),plane.point(px,py+1,-1/64)])
    elif mode=="behind":
        panels=[panel(plane,[],-z)]
    for m in panels:
        if mode in ("same_owner20","same_owner_closed"):add_to_target(cap,m)
        else:add_object(cap,m,mode!="hidden")
    row=0
    if mode=="triangle_reorder":
        cap["meshes"][0]["faces"].reverse();cap["meshes"]=cap["meshes"][2:]+cap["meshes"][:2]
        cap["display_snapshot"]["objects"].reverse();row=1
    data.update(id=label,shape="foreground_holdout")
    rebind(data)
    expected=np.zeros_like(mask);yy,xx=np.ogrid[:mask.shape[0],:mask.shape[1]]
    for x,y,x1,y1 in holes:
        v=(x<=xx+.5)&(xx+.5<x1)&(y<=yy+.5)&(yy+.5<y1)
        if mode in ("triangle20","triangle_reorder"):v &= ((xx+.5-x)/(x1-x)+(yy+.5-y)/(y1-y))<1
        expected|=v
    if mode in ("behind","hidden"):expected=mask.copy()
    expected&=mask
    truth=dict(base=base,intervention=mode,selected_source_index=row,holes_xy=holes,base_plane_m=z,
               calibrated_from_pose_sha256=sha256(g.canonical(pose)).hexdigest(),
               expected_count=None if mode=="crossing" else int(expected.sum()),
               expected_pixel_mask_sha256=None if mode=="crossing" else sha256(np.packbits(expected,bitorder="little").tobytes()).hexdigest())
    return data,truth

def pin(where):
    inputs=where/"holdout_inputs";inputs.mkdir(parents=True,exist_ok=False)
    info={};pins={}
    for k,(name,mode) in CASES.items():
        data,truth=construct(k,name,mode);payload=g.canonical(data);(inputs/(k+".json")).write_bytes(payload)
        info[k]=truth;pins[k]=dict(sha256=sha256(payload).hexdigest(),case=k)
    (inputs/"INDEX.json").write_bytes(g.canonical(pins));(where/"TRUTH.json").write_bytes(g.canonical(info))
    print(sha256((inputs/"INDEX.json").read_bytes()).hexdigest());print([(i,f["expected_count"]) for i,f in info.items()])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("pin","CAL","A","B"));p.add_argument("where",type=Path)
    p.add_argument("site",type=Path,nargs="?");a=p.parse_args()
    if a.action=="pin":pin(a.where)
    else:run(a.where,a.action,a.site)
