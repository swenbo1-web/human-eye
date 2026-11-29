"""Independently solve view directions from several points on a target, with all visible blockers."""
import argparse
from collections import Counter
from fractions import Fraction as Q
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import numpy as np

KERNEL_SHA="80a7e4aefc910165660f4f9b14568f57bb823d4837014b23297fe0eefbad0edc"

def load_kernel(path):
    assert sha256(path.read_bytes()).hexdigest()==KERNEL_SHA
    spec=importlib.util.spec_from_file_location("frozen_wall_math",path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def local_coords(mesh,data):
    rotation=np.asarray(data["rotation"],int)
    coords=(np.asarray(mesh["vertices"])-data["origin"])@rotation
    return [tuple(map(Q,v)) for v in coords]

def world_direction(t,rot):
    return tuple(sum(Q(k)*Q(c) for k,c in zip(v,t)) for v in rot)

def obstacles(k,data):
    capture=data["capture"]
    meshes=capture["meshes"]
    display={o["host_id"]:o["visible_get"] for o in capture["display_snapshot"]["objects"]}
    assert display["A"] and not display["B"] and display["C"]
    return [tri for mesh in meshes if display[mesh["object_id"]]
            for index,tri in enumerate(k.faces(mesh)) if (mesh["object_id"],index)!=("A",0)]

def source_region(k,data):
    rings,tri,edges=k.local_rings(data)
    mesh=data["capture"]["meshes"][2]
    verts=local_coords(mesh,data)
    index={v:i for i,v in enumerate(verts)}
    rim_vertices={index[p] for ring in rings for p in ring}
    rows=[(n,f) for n,f in enumerate(mesh["faces"]) if all(i in rim_vertices for i in f)]
    counts=Counter(tuple(sorted(edge)) for _,f in rows for edge in k.pairs(f))
    open_edges={tuple(sorted((index[p],index[q]))) for ring in (rings[0],rings[-1]) for p,q in k.pairs(ring)}
    assert {edge for edge,v in counts.items() if v==1}==open_edges and max(counts.values())==2
    strip=[[verts[i] for i in face] for _,face in rows]
    rest=[]
    display={o["host_id"]:o["visible_get"] for o in data["capture"]["display_snapshot"]["objects"]}
    for m in data["capture"]["meshes"][3:]:
        if display[m["object_id"]]:
            points=local_coords(m,data)
            rest.extend([[points[i] for i in t] for t in m["faces"]])
    return rings,tri,strip,rest,{"shell_edges":edges,"wall_triangle_rows":[i for i,_ in rows],"wall_open_edges":len(open_edges)}

def solve_origin(k,source,rings,strip,rest):
    near,far=(k.to_uv(poly,source) for poly in (rings[0],rings[-1]))
    assert all(k.turn(a,b,p)>=0 for loop in (near,far) for a,b in k.pairs(loop) for p in loop)
    common=k.clip(near,far)
    cells=[common] if k.area2(common)>0 else []
    peak=len(cells)
    steps=0
    walls_only=Q(0)
    for i,t in enumerate(strip+rest):
        assert all(p[2]>source[2] for p in t)
        projected=[tuple((p[d]-source[d])/(p[2]-source[2]) for d in (0,1)) for p in t]
        if k.area2(projected):
            triangle=k.ccw(projected)
            nxt=[]
            for cell in cells:
                steps+=1
                nxt.extend(k.subtract(cell,triangle))
            cells=nxt
            peak=max(peak,len(cells))
        if i+1==len(strip):
            walls_only=sum(k.area2(c) for c in cells)/2
    return cells,{"cells":len(cells),"peak_cells":peak,"cell_triangle_tests":steps,
                  "mouth_area":float(k.area2(common)/2),"after_channel_walls":float(walls_only),
                  "after_all_blockers":float(sum(k.area2(c) for c in cells)/2)}

def sample_reports(k,data,rings,tri,strip,rest,geometry):
    centre=tuple(sum(p[d] for p in tri)/3 for d in range(3))
    midpoint=tuple((max(p[d] for p in tri)+min(p[d] for p in tri))/2 for d in range(3))
    origins=[("centroid",centre),("axis_box_midpoint",midpoint)]
    for i in range(3):
        w=[Q(1,8)]*3;w[i]=Q(3,4)
        origins.append((f"corner_interior_{i}",tuple(sum(n*p[d] for n,p in zip(w,tri)) for d in range(3))))
    actual_face=k.faces(data["capture"]["meshes"][0])[0]
    grid=k.lattice(actual_face)
    all_hits=obstacles(k,data)
    choices=[]
    by_origin={}
    for name,origin in origins:
        cells,stats=solve_origin(k,origin,rings,strip,rest)
        by_origin[name]=stats
        if not cells:
            continue
        choice=max(cells,key=k.radius2)
        direction=world_direction((*k.center(choice),Q(1)),data["rotation"])
        actual=tuple(map(Q,map(float,direction)))
        place=world_direction(origin,data["rotation"])
        world_start=tuple(Q(c)+s for c,s in zip(data["origin"],place))
        assert all(k.hit(world_start,actual,t) is None for t in all_hits)
        n=sum(all(k.hit(s,actual,t) is None for t in all_hits) for s in grid)
        choices.append({"origin":name,"local_point":[float(p) for p in origin],"world_direction":list(map(float,direction)),
                        "exact_direction":[str(v) for v in direction],"clear_surface_grid":n,"radius_squared":float(k.radius2(choice))})
    best=max(choices,key=lambda c:(c["clear_surface_grid"],c["radius_squared"])) if choices else None
    return dict(geometry,face_grid=15,all_visible_occluding_triangles=len(all_hits),from_origins=by_origin,best_diagnostic=best)

def prove_mask(data,tri,rings,mode):
    pts=local_coords(data["capture"]["meshes"][3],data)
    assert data["capture"]["meshes"][3]["faces"]==[[0,1,2],[0,2,3]]
    z,={v[2] for v in pts}
    x0,y0,_=pts[0];x1,y1,_=pts[2]
    assert pts==[(x0,y0,z),(x1,y0,z),(x1,y1,z),(x0,y1,z)]
    assert 0<z<min(p[2] for p in rings[0])
    starts=tri if mode=="all" else [tuple(sum(p[d] for p in tri)/3 for d in range(3))]
    projections=[tuple(t[i]+z*(v[i]-t[i])/v[2] for i in (0,1)) for t in starts for v in rings[0]]
    assert all(x0<x<x1 and y0<y<y1 for x,y in projections)
    return {"verified_start_scope":"entire_target_triangle_by_convexity" if mode=="all" else "centroid_only",
            "mouth_vertices":len(rings[0]),"shield_z_m":float(z),"min_rect_margin_m":float(min(min(x-x0,x1-x,y-y0,y1-y) for x,y in projections))}

def prove_missing_notch(k,rings):
    assert len(rings)==3 and all(len({p[2] for p in ring})==1 for ring in rings)
    origin=(Q(0),Q(0),Q(0))
    polys=[k.to_uv(r,origin) for r in rings]
    rx=sorted({u for u,v in polys[1]});ry=sorted({v for u,v in polys[1]})
    assert len(rx)==4 and len(ry)==3
    x0,x1=rx[1:3];y0,y1=ry[1:]
    both=polys[0]+polys[-1]
    assert all(x0<u<x1 and y0<v<y1 for u,v in both)
    # Every line between the two mouths projects to this convex box on the intermediate plane.
    left_edge,right_edge=(rx[0],rx[-1])
    mid_y=(y0+y1)/2
    xs=[]
    for (a,b),(c,d) in k.pairs(polys[1]):
        if (b>mid_y)!=(d>mid_y):xs.append(a+(mid_y-b)*(c-a)/(d-b))
    assert sorted(xs)==[left_edge,x0,x1,right_edge]
    return {"necessary_mouth_box_strictly_inside_missing_notch":True,"empty_notch_bounds":[str(x0),str(x1),str(y0),str(y1)]}

def check_one(k,data,pin):
    rings,tri,strip,rest,top=source_region(k,data)
    out=sample_reports(k,data,rings,tri,strip,rest,top)
    if pin["shield"]:
        out["front_mask"]=prove_mask(data,tri,rings,pin["shield"])
    if data["id"]=="s6":
        out["negative"]=prove_missing_notch(k,rings)
    if not pin["open"]:
        assert out["best_diagnostic"] is None and ("negative" in out or pin["shield"]=="all")
    else:
        assert out["best_diagnostic"] and out["best_diagnostic"]["clear_surface_grid"]>0
    return out

def run(k,inputs):
    idx=json.loads((inputs/"INDEX.json").read_bytes())
    assert sha256((inputs/"INDEX.json").read_bytes()).hexdigest()=="721b1283bd84f710703fd70719851a006f77f4043d277aa3a5d64917cfbf6795"
    out={}
    for name,pin in idx.items():
        body=(inputs/(name+".json")).read_bytes()
        assert sha256(body).hexdigest()==pin["sha256"]
        out[name]=check_one(k,json.loads(body),pin)
    return out

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--kernel",required=True,type=Path)
    cli.add_argument("--inputs",required=True,type=Path)
    cli.add_argument("--output",required=True,type=Path)
    args=cli.parse_args()
    report=run(load_kernel(args.kernel),args.inputs)
    with args.output.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write("\n")
    for name,res in report.items():
        print(name, res["from_origins"]["centroid"], res["best_diagnostic"])
