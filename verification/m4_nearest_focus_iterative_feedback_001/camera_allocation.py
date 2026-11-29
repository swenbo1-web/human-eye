"""Exploratory camera allocation at 64 total rays using the same views and direct hit-face evidence."""
from copy import deepcopy
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from independent_inputs import read,write,source,full_mask
from numerical_boundaries import rounded_first,fixed_grid
from feedback_proof import mesh_points
from foreground_feedback import project,patch_rows
from hit_face_study import address_set,certified_polygon

CASES=("t01","t02","t04","t09","t13","t18")

def initialize(holds):
    views={}
    for n,entry in holds.items():
        pose=entry["pose"];available=address_set(patch_rows(pose,[[tuple(map(Fractions,x)) for x in entry["projected_support_xy_px_exact"]]]))-fixed_grid(pose)
        assert len(available)==entry["eligible_pixel_centres"]
        views[n]=dict(pose=pose,left=available,addresses=set(),hits=0,seen=set(),excluded=set(),true_samples=set())
    return views

from fractions import Fraction as Fractions

def probe(cap,who,row,views,scout_rounds):
    total=0;timeline=[];eligible_scout=[n for n in views for _ in range(scout_rounds)] if scout_rounds==2 else list(views)
    target=next(i for i,m in enumerate(cap["meshes"]) if m["name"]==who)
    face=mesh_points(cap["meshes"][target],row)
    while total<64 and max(v["hits"] for v in views.values())<16:
        feasible=[n for n,v in views.items() if v["hits"]+min(len(v["left"]),64-total)>=16 and v["left"]]
        if not feasible:break
        while eligible_scout and eligible_scout[0] not in feasible:eligible_scout.pop(0)
        selected=eligible_scout.pop(0) if eligible_scout else max(feasible,key=lambda k:(views[k]["hits"],len(views[k]["excluded"])))
        tr=views[selected];pose=tr["pose"]
        pool=sorted(tr["left"]);size=min(8,64-total,len(pool))
        points=[pool[((2*i+1)*len(pool))//(2*size)] for i in range(size)]
        hits=rounded_first(cap,pose,points)
        assert len(points)==len(set(points)) and not set(points)&tr["addresses"]
        tr["addresses"].update(points);tr["left"].difference_update(points);total+=len(points)
        new=[]
        for p,(key,d) in zip(points,hits):
            if key==(target,row):
                tr["hits"]+=1;tr["true_samples"].add(p)
            elif key is not None and key not in tr["seen"] and key not in new:new.append(key)
        removed=set()
        for o,f in new:
            if sum(len(v["seen"]) for v in views.values())>=48:break
            tr["seen"].add((o,f));tri=project(pose,mesh_points(cap["meshes"][o],f))
            if not ((tri[1][0]-tri[0][0])*(tri[2][1]-tri[0][1])-(tri[1][1]-tri[0][1])*(tri[2][0]-tri[0][0])):continue
            cut=certified_polygon(project(pose,face),tri)
            if len(cut)>=3:removed|=tr["left"]&address_set(patch_rows(pose,[cut]))
        tr["left"].difference_update(removed);tr["excluded"].update(removed)
        timeline.append(dict(camera=selected,rays=size,total=total,confirmed=tr["hits"],removed=len(removed)))
    assert total==sum(len(v["addresses"]) for v in views.values())<=64
    for name,v in views.items():
        # Compare exhaustive masks only after the proposed policy has finished.
        vis,_=full_mask(cap,v["pose"],who,row)
        checked=[p for p in v["excluded"] if vis[p]]
        assert all(k!=(target,row) for k,d in rounded_first(cap,v["pose"],checked))
        assert len(v["true_samples"])==v["hits"]
    winner=next((n for n,v in views.items() if v["hits"]>=16),None)
    return dict(total=total,winner=winner,hits_per_camera={n:v["hits"] for n,v in views.items()},batches=timeline,
                directly_examined_faces=sum(len(v["seen"]) for v in views.values()))

def run():
    out={}
    for k in CASES:
        data=source(k,HERE);prod=read(HERE/"holdout_runs"/"A"/k/"PRODUCER.json")
        loc=prod["stages"]["focus_view_direction_selection"]["rectangular_channel"]["localized_probe"]
        start=initialize(loc["candidates"]);row=prod["facts"]["focus"]["primary_source_triangle_index"]
        out[k]={str(rounds):probe(data["capture"],"Piece",row,deepcopy(start),rounds) for rounds in (1,2)}
    write(HERE/"CAMERA_ALLOCATION_STUDY.json",out)
    print([(k,[(r,v["winner"],v["total"]) for r,v in d.items()]) for k,d in out.items()])

if __name__=="__main__":run()
