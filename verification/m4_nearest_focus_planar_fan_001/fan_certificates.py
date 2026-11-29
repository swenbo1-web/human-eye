"""Independently validate a one-turn planar patch by testing its boundary for every edge crossing."""
import argparse
from collections import Counter
from fractions import Fraction as Q
from hashlib import sha256
import itertools
import json
import math
from pathlib import Path
import random
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OLDER=ROOT.parent/"M4-NEAREST-FOCUS-COPLANAR-SECTION-001/review/admin"
sys.path.insert(0,str(OLDER))
import certificate_recheck as old
assert sha256(Path(old.__file__).read_bytes()).hexdigest()=="f6893aff95ba13e23f3d542f9747a19ce1894c28ed05e5805d84891f9c681dbe"
small_star=old.verify_star
def orient(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
def touches(a,b,c):
    return orient(a,b,c)==0 and all(min(x,y)<=t<=max(x,y) for x,y,t in zip(a,b,c))
def crossed(a,b,c,d):
    return (orient(a,b,c)*orient(a,b,d)<0 and orient(c,d,a)*orient(c,d,b)<0
            or any((touches(a,b,c),touches(a,b,d),touches(c,d,a),touches(c,d,b))))
def planar_disk(centre,ring):
    # No trigonometry or tolerance. Coplanarity plus a simple boundary and a
    # centre strictly inside every oriented edge yields disjoint star triangles.
    if len(ring)<3 or len(set(ring))!=len(ring) or centre in ring:
        return False
    n=old.cross(old.sub(ring[0],centre),old.sub(ring[1],centre))
    if not any(n) or any(old.dot(n,old.sub(p,centre)) for p in ring):
        return False
    axis=max(range(3),key=lambda j:abs(n[j]))
    def project(p):return tuple(v for j,v in enumerate(p) if j!=axis)
    origin=project(centre)
    edges=old.closed_pairs([project(p) for p in ring])
    signed=[orient(a,b,origin) for a,b in edges]
    if not (all(s>0 for s in signed) or all(s<0 for s in signed)):
        return False
    return not any(crossed(a,b,c,d) for (i,(a,b)),(j,(c,d)) in itertools.combinations(enumerate(edges),2)
                   if j!=i+1 and (i,j)!=(0,len(edges)-1))

verified_sizes=Counter()
def verify_star(mesh,record,wall):
    ring=record["ring_vertex_indices"];vertex=record["vertex_index"]
    if len(ring)<5:
        return small_star(mesh,record,wall)
    assert record["kind"]=="planar_fan" and record["angular_wraps"]==1
    faces=mesh["faces"];ids=record["face_source_triangle_indices"]
    incident={i for i,f in enumerate(faces) if vertex in f}
    assert len(ids)==len(ring)==len(set(ring))==len(incident) and set(ids)==incident<=wall
    boundary=[]
    for i in ids:
        f=faces[i];k=f.index(vertex)
        boundary.append((f[(k+1)%3],f[(k+2)%3]))
    assert Counter(old.closed_pairs(ring))==Counter(boundary)
    get=lambda j:tuple(map(Q,mesh["vertices"][j]))
    assert planar_disk(get(vertex),[get(j) for j in ring])
    verified_sizes[len(ring)]+=1
def audit():
    old.verify_star=verify_star
    read=old.read
    out={}
    for arm in ("A","B"):
        rows={}
        for label in read(HERE/"holdout_inputs/INDEX.json"):
            cap=read(HERE/"holdout_inputs"/(label+".json"))["capture"]
            producer=read(HERE/"holdout_runs"/arm/label/"PRODUCER.json")
            rows[label]=old.examine(producer,cap,"Piece")
        slot=ROOT/"slots"/arm
        cap=read(slot/"initial_capture.json")
        for q in read(ROOT/"preflight/fixture/REQUESTS.json"):
            label=q["label"];target=q["arguments"]["query"]["objects"][0]["name"]
            rows["Blender_"+label]=old.examine(read(slot/"cases"/label/"PRODUCER.json"),cap,target)
        out[arm]=rows
    out["independent_high_valence_checks_by_degree"]=dict(verified_sizes)
    (HERE/"STATION_AUDIT.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8")
    print(verified_sizes)

def probe(site,arm):
    sys.path.insert(0,str(site.resolve(strict=True)))
    import human_eye_plugin.observation_focus as product
    assert Path(product.__file__).resolve().is_relative_to(site.resolve())
    pts=[(8,0),(2,2),(0,8),(-2,2),(-8,0),(-2,-2),(0,-8),(2,-2)]
    pent=[(9,1),(1,8),(-7,3),(-6,-6),(4,-8)]
    cases=[("concave",pts,True),("concave_reverse",pts[::-1],True),("convex",pent,True),
           ("pentagram",pent[::2]+pent[1::2],False),("doubled_same_coordinates",pts+pts,False),
           ("positive_turn_twice",[(2*x,2*y) for x,y in pts]+[(x,y) for x,y in pts],False),
           ("radial_retrace",pts[:1]+[(4,0)]+pts[1:],False),("zero_spoke",pts[:2]+[(0,0)]+pts[2:],False),
           ("outside_centre",[(x+15,y) for x,y in pts],False),("one_ulp_fold",pts,False)]
    result={}
    rng=random.Random(6037)
    for name,coords,expected in cases:
        for perm in range(3):
            make=lambda x,y:(x,y,2+x/8+y/16)
            permute=lambda p:tuple(p[(k+perm)%3] for k in range(3))
            raw=[make(0,0)]+[make(x,y) for x,y in coords]
            if name=="one_ulp_fold":
                x,y,z=raw[3];raw[3]=(x,y,math.nextafter(z,math.inf))
            vertices=np.asarray([permute(p) for p in raw],dtype=float)
            q=[tuple(map(Q,v)) for v in vertices]
            oracle=planar_disk(q[0],q[1:])
            assert oracle==expected,(name,perm)
            order=list(range(len(raw)));rng.shuffle(order)
            new={i:j for j,i in enumerate(order)}
            vs=vertices[order]
            source=[(107+k,new[k+1],new[1+(k+1)%len(coords)]) for k in range(len(coords))]
            rng.shuffle(source)
            records=[Counter(),Counter()]
            options={} if arm=="A" else {"fan_work":records,"check_budget":lambda _:None}
            got=product._channel_star_refinement(vs,new[0],source,{v[0] for v in source},{},**options)
            assert (got is not None)==(expected and arm=="B"),(name,perm,got)
            result[name+"_"+str(perm)]={"degree":len(coords),"exact_oracle":oracle,"product_kind":got and got["kind"]}
    # Dyadic points on the boundary of a square fan are distinct angular rays.
    if arm=="B":
        for size in (15,16,17):
            xy=[(4,i) for i in (0,1,2,4)]+[(i,4) for i in (2,0,-2,-4)]+[(-4,i) for i in (2,0,-2,-4)]+[(i,-4) for i in (-2,0,2,4)]+[(4,-2)]
            xy=xy[:size]
            verts=np.array([(0,0,2)]+[(x,y,2) for x,y in xy],dtype=float)
            assert planar_disk(tuple(map(Q,verts[0])),[tuple(map(Q,p)) for p in verts[1:]])
            source=[(i+11,i+1,1+(i+1)%size) for i in range(size)]
            for available in (size-1,size,size+1):
                work=[Counter(),Counter(spokes_checked=product._FOCUS_CHANNEL_REFINEMENT_FAN_SPOKE_LIMIT-available)]
                calls=[]
                got=product._channel_star_refinement(verts,0,source,set(v[0] for v in source),{},
                                                     fan_work=work,check_budget=calls.append)
                expected=size<=16 and available>=size
                assert (got is not None)==expected and work[0]["spokes_checked"]==(size if expected else 0)
                assert work[1]["spokes_checked"]<=product._FOCUS_CHANNEL_REFINEMENT_FAN_SPOKE_LIMIT
                result[f"budget_{size}_{available}"]={"accepted":expected,"counters":dict(work[0]),"budget_checks":calls}
    (HERE/("LOCAL_CONTROLS_"+arm+".json")).write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(arm,len(result),sum(x.get("product_kind") is not None for x in result.values()))

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("audit","probe"));cli.add_argument("arm",nargs="?")
    cli.add_argument("site",type=Path,nargs="?")
    args=cli.parse_args()
    if args.action=="audit":audit()
    else:probe(args.site,args.arm)
