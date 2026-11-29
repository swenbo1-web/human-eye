"""Recheck each removed station against the entire current mesh and reconstructed wall component."""
from collections import defaultdict
from fractions import Fraction as Q
import json
from pathlib import Path
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from exact_surfaces import exact_union,read,sub,dot,cross

def edge(a,b):
    return tuple(sorted((a,b)))

def closed_pairs(r):
    return list(zip(r,r[1:]+r[:1]))

def walls(mesh,near,far):
    blocked={edge(i,j) for r in (near,far) for i,j in closed_pairs(r)}
    rows=mesh["faces"]
    edges=defaultdict(set)
    for i,f in enumerate(rows):
        for a,b in closed_pairs(f):
            edges[edge(a,b)].add(i)
    seen=set()
    matches=[]
    for i in range(len(rows)):
        if i in seen:continue
        pending=[i]; component={i}; seen.add(i); boundaries=set()
        while pending:
            k=pending.pop()
            for a,b in closed_pairs(rows[k]):
                e=edge(a,b)
                if e in blocked:
                    boundaries.add(e)
                    continue
                for j in edges[e]-seen:
                    seen.add(j);component.add(j);pending.append(j)
        if boundaries==blocked:matches.append(component)
    chosen,=matches
    return chosen

def verify_star(mesh,reported,wall):
    v=reported["vertex_index"]
    ring=reported["ring_vertex_indices"]
    ids=reported["face_source_triangle_indices"]
    faces=mesh["faces"]
    verts=mesh["vertices"]
    incident={i for i,f in enumerate(faces) if v in f}
    assert len(ids)==len(incident)==len(ring) and set(ids)==incident<=wall
    assert {tuple(sorted([a,b,v])) for a,b in closed_pairs(ring)}=={tuple(sorted(faces[i])) for i in ids}
    if reported["kind"]=="triangle_interior":
        assert len(ring)==3
        parent=[ring]
    else:
        assert reported["kind"]=="straight_edge" and len(ring)==4
        a,b,c,d=ring
        va,vc=[sub(tuple(map(Q,verts[j])),tuple(map(Q,verts[v]))) for j in (a,c)]
        assert not any(cross(va,vc)) and dot(va,vc)<0
        parent=[[a,b,c],[c,d,a]]
    return exact_union(dict(vertices=verts,faces=parent),dict(vertices=verts,faces=[faces[i] for i in ids]))

def check_path(mesh,path,origin):
    r=path["section_reduction"]
    near,far=(path[key] for key in ("near_vertex_indices","far_vertex_indices"))
    component=walls(mesh,near,far)
    rows=mesh["faces"];v=mesh["vertices"]
    used={j for i in component for j in rows[i]}
    axis=path["normal_world"]
    z={j:float(np.dot(np.asarray(v[j])-origin,axis)) for j in used}
    lo,hi=max(z[j] for j in near),min(z[j] for j in far)
    lo,hi=sorted((lo,hi))
    eligible={j:t for j,t in z.items() if lo+1e-8<t<hi-1e-8}
    # Each test scene has well-separated stations and an axial normal.
    raw=sorted({round(h,6) for h in eligible.values()})
    rounded=lambda vs:sorted(round(x,6) for x in vs)
    if r["state"] in {"face_limit","vertex_limit"}:
        return {"state":r["state"],"raw_count":len(raw),"wall_rows":len(component)}
    assert raw==rounded(r["raw_heights_m"]) and len(raw)==r["raw_station_count"]
    drop=[]
    kinds=defaultdict(int)
    for group in r["removed_groups"]:
        h=group["height_m"]
        expected={i for i,t in eligible.items() if abs(t-h)<1e-7}
        assert expected and {v["vertex_index"] for v in group["proofs"]}==expected
        for star in group["proofs"]:
            verify_star(mesh,star,component)
            kinds[star["kind"]]+=1
        drop.append(round(h,6))
    keep=sorted(set(raw)-set(drop))
    assert keep==rounded(r["retained_heights_m"]) and len(keep)==r["retained_station_count"]
    assert r["faces_scanned"]==len(rows) and r["vertices_tested"]==len(eligible)
    if path["state"]=="compatible":
        assert 0<len(keep)<=12 and len(path["sections"])==len(keep)
        actual=rounded([np.dot(np.asarray(s["plane_point_world_m"])-origin,axis) for s in path["sections"]])
        assert actual==keep
    return {"state":r["state"],"path_state":path["state"],"raw_count":len(raw),"retained":keep,"removed":drop,
        "verified_vertex_kinds":dict(kinds),"wall_rows":len(component),"mesh_rows_scanned":r["faces_scanned"],"vertices_checked":r["vertices_tested"]}

def examine(prod,cap,target):
    select=prod["stages"].get("focus_view_direction_selection",{})
    channel=select.get("channel_throat",{})
    tar,=[m for m in cap["meshes"] if m["name"]==target]
    origin=np.mean(np.asarray(tar["vertices"])[tar["faces"][0]],axis=0)
    result=[]
    for p in channel.get("paths",[]):
        if "section_reduction" not in p:continue
        mesh=cap["meshes"][p["object_index"]]
        result.append(dict(object_name=mesh["name"],**check_path(mesh,p,origin)))
    return {"chosen":select.get("chosen_candidate"),"state":channel.get("state"),"section_planes":channel.get("section_planes",0),"paths":result}

def main():
    audits={}
    for category,where in (("blind",HERE),("after_baseline",HERE/"edge_diagnostic"),("after_code",HERE/"five_fan_diagnostic")):
        group=audits[category]={}
        for case in read(where/"holdout_inputs/INDEX.json"):
            data=read(where/"holdout_inputs"/(case+".json"))
            group[case]=examine(read(where/"holdout_runs/B"/case/"PRODUCER.json"),data["capture"],"Piece")
    group=audits["live"]={}
    slot=ROOT/"slots/B"
    cap=read(slot/"initial_capture.json")
    for q in read(ROOT/"preflight/fixture/REQUESTS.json"):
        label=q["label"]
        target=q["arguments"]["query"]["objects"][0]["name"]
        group[label]=examine(read(slot/"cases"/label/"PRODUCER.json"),cap,target)
    with (HERE/"CERTIFICATE_RECHECK.json").open("x",encoding="utf-8") as f:
        json.dump(audits,f,indent=2,allow_nan=False)
    print([(k,sum(len(x["paths"]) for x in row.values())) for k,row in audits.items()])

if __name__=="__main__":
    main()
