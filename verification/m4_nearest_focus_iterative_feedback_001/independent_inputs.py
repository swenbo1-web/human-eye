"""Deterministic foreground geometries and alternate directions for the independent two-frame experiment."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PREVIOUS=ROOT.parent/"M4-NEAREST-FOCUS-FOREGROUND-FEEDBACK-001"
PRIOR=PREVIOUS/"review/admin"
sys.path.insert(0,str(PRIOR))
from blind_foreground import OLD,base_scene,Plane,add_object,add_to_target,primitive,rectangle_in_target,g,rebind,read,write,source,run
from pixel_review import full_mask

# Base, calibrated view index, experiment, aperture height/width, offset in pixel coordinates.
SPECS={
 "t01":("q66",0,"inclined_x",8,9,(1,-2)),
 "t02":("q62",0,"inclined_y",8,10,(-2,1)),
 "t03":("q66",0,"two_inclines",10,10,(3,2)),
 "t04":("q66",1,"distant_pair",5,6,(-2,-1)),
 "t05":("q66",2,"long_baseline_pair",4,4,(1,2)),
 "t06":("q62",1,"distant_pair",5,5,(0,0)),
 "t07":("q66",1,"inclined_x",8,8,(-1,1)),
 "t08":("q61",0,"same_owner_reordered",6,7,(2,1)),
 "t09":("q66",0,"two_islands",4,6,(0,-2)),
 "t10":("q62",0,"many_local_faces",5,6,(0,0)),
 "t11":("q66",0,"many_local_owners",5,5,(2,1)),
 "t12":("q63",0,"rgb_edge",4,5,(0,0)),
 "t13":("q62",2,"rgb_edge",4,4,(2,2)),
 "t14":("q66",0,"fifteen",3,5,(-1,2)),
 "t15":("q66",0,"same_owner_closed",6,8,(1,1)),
 "t16":("q62",0,"tilt_hidden",8,8,(0,0)),
 "t17":("q61",0,"parallel_near",6,6,(0,0)),
 "t18":("q66",0,"anchored_wide",9,11,(-4,-1)),
}
POSE_SOURCE={"q61":"a01","q62":"a06","q63":"a07","q66":"a03"}

def proposed_poses(key):
    d=read(PRIOR/"holdout_runs/A"/POSE_SOURCE[key]/"PRODUCER.json")
    q=d["stages"]["focus_view_direction_selection"]["rectangular_channel"]["localized_probe"]
    return [v["pose"] for v in q["candidates"].values()]

def grid_panel(plane,rects,level,label="Membrane",xs_extra=(),ys_extra=(),hidden=False):
    xs=sorted({-30,545,*xs_extra,*[v for a in rects for v in (a[0],a[2])]})
    ys=sorted({-30,545,*ys_extra,*[v for a in rects for v in (a[1],a[3])]})
    assert min(xs)==min(ys)==-30 and max(xs)==max(ys)==545
    verts=[plane.point(x,y,float(level(x,y))) for y in ys for x in xs]
    cells=[]
    for j,(t,b) in enumerate(zip(ys,ys[1:])):
        for i,(l,r) in enumerate(zip(xs,xs[1:])):
            if any(x0<=l<r<=x1 and y0<=t<b<=y1 for x0,y0,x1,y1 in rects):continue
            k=j*len(xs)+i
            cells.append((j,i,[k,k+1,k+1+len(xs)],[k,k+1+len(xs),k+len(xs)]))
    mesh=dict(name=label,object_id=label,vertices=verts,faces=[v for j,i,a,b in cells for v in (a,b)])
    return mesh,cells

def crossing(plane,cx,cy,rate_x,rate_y,bias=0):
    points=((cx-37,cy-26),(cx+39,cy-29),(cx+4,cy+48))
    return [plane.point(x,y,(x-cx)*rate_x+(y-cy)*rate_y+bias) for x,y in points]

def case(k,spec):
    key,index,mode,h,w,offset=spec
    data,old_pose,_=base_scene(key);cap=data["capture"];pose=proposed_poses(key)[index]
    mask,_=full_mask(cap,pose,"Piece",0)
    assert mask.any()
    anchor=np.argwhere(mask).mean(axis=0)+offset
    rect=rectangle_in_target(mask,h,w,anchor);x,y,xx,yy=rect
    cx,cy=(x+xx)/2,(y+yy)/2
    plane=Plane(data,pose);holes=[rect]
    base_level=lambda x,y:1/32
    panels=[]
    target_row=0
    if mode in ("distant_pair","long_baseline_pair"):
        # Two apertures coincide along the designated calibration direction but shift relative to each other under parallax.
        for j,z in enumerate((1/64,1.75 if mode=="long_baseline_pair" else 0.875)):
            panels.append((grid_panel(plane,holes,lambda x,y:z,"Layer"+str(j))[0],True))
    elif mode=="two_islands":
        rect2=rectangle_in_target(mask,3,5,anchor+[-6,13],away=(cy,cx))
        holes.append(rect2)
        panels.append((grid_panel(plane,holes,base_level)[0],True))
    elif mode=="many_local_faces":
        # Subdivide the area actually seen by the candidate directions, not unused triangles far outside the image.
        xs=[int(cx)+i for i in range(-48,49,4)]
        ys=[int(cy)+i for i in range(-44,45,4)]
        panels.append((grid_panel(plane,holes,base_level,xs_extra=xs,ys_extra=ys)[0],True))
    elif mode=="many_local_owners":
        ys=[int(cy)+i for i in range(-46,47,3)]
        sheet,cells=grid_panel(plane,holes,base_level,ys_extra=ys)
        for j in sorted({j for j,_,_,_ in cells}):
            name="Band"+str(j);rows=[f for row,_,a,b in cells if row==j for f in (a,b)]
            touched=sorted({i for f in rows for i in f});ids={i:n for n,i in enumerate(touched)}
            panels.append((dict(name=name,object_id=name,vertices=[sheet["vertices"][i] for i in touched],
                           faces=[[ids[i] for i in f] for f in rows]),True))
    elif mode in ("rgb_edge","anchored_wide"):
        level=lambda a,b:np.clip((a-cx)/1024+(b-cy)/2048,-0.02,0.02)+0.0625
        xs=[int(cx)-13,int(cx)+15];ys=[int(cy)-11,int(cy)+14]
        panels.append((grid_panel(plane,holes,level,xs_extra=xs,ys_extra=ys)[0],True))
    else:
        sheet=grid_panel(plane,[] if mode=="same_owner_closed" else holes,base_level)[0]
        if mode in ("inclined_x","inclined_y","two_inclines","same_owner_reordered","tilt_hidden"):
            slope=(-1/1024,1/4096) if mode=="inclined_y" else (1/1536,-1/8192)
            primitive(sheet,crossing(plane,cx,cy,*slope,1/16384))
        if mode=="two_inclines":
            other=dict(name="Crossleaf",object_id="Crossleaf",vertices=[],faces=[])
            primitive(other,crossing(plane,cx,cy,-1/8192,1/1280,-1/2048))
            panels.append((other,True))
        if mode=="parallel_near":
            primitive(sheet,crossing(plane,cx,cy,0,0,1/2**29))
        if mode in ("same_owner_closed","same_owner_reordered"):add_to_target(cap,sheet)
        else:panels.append((sheet,mode!="tilt_hidden"))
        if mode=="same_owner_reordered":
            m=cap["meshes"][0];m["faces"][0],m["faces"][1]=m["faces"][1],m["faces"][0];target_row=1
            cap["meshes"].reverse();cap["display_snapshot"]["objects"].reverse()
    for m,visible in panels:add_object(cap,m,visible)
    data["clear_direction_world"]=list(pose["target_to_eye_unit"]);data["id"]=k;data["shape"]="iterative_holdout"
    rebind(data)
    return data,dict(base=key,experiment=mode,selected_source_index=target_row,calibration_index=index,holes=[list(a) for a in holes],
                     clean_camera_sha256=sha256(g.canonical(pose)).hexdigest(),calibration_direction=pose["target_to_eye_unit"],
                     mesh_faces=[len(m["faces"]) for m in cap["meshes"]])

def pin(where):
    folder=where/"holdout_inputs";folder.mkdir(parents=True,exist_ok=False)
    info={};pins={}
    for k,spec in SPECS.items():
        data,t=case(k,spec);raw=g.canonical(data);(folder/(k+".json")).write_bytes(raw)
        pins[k]={"case":k,"sha256":sha256(raw).hexdigest()};info[k]=t
    (folder/"INDEX.json").write_bytes(g.canonical(pins));(where/"TRUTH.json").write_bytes(g.canonical(info))
    print(sha256((folder/"INDEX.json").read_bytes()).hexdigest(),len(info))

if __name__=="__main__":
    action,where=sys.argv[1],Path(sys.argv[2])
    if action=="pin":pin(where)
    else:run(where,action,Path(sys.argv[3]))
