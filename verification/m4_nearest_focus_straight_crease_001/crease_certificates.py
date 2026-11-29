"""Check the exact surface and the recorded source faces for both halves of each claimed straight crease."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction as Q
import itertools
import json
import math
from pathlib import Path
import random
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT.parent/"M4-NEAREST-FOCUS-PLANAR-FAN-001/review/admin"))
import fan_certificates as parent
old=parent.old
read=old.read

def plane(n):
    first=next((x for x in n if x),None)
    return tuple(v/first for v in n) if first else None
def half_fan(centre,arc):
    # Project the full source half to its own plane, close the simple polygon
    # with the shared boundary, then compare oriented area to all triangles.
    rays=[old.sub(p,centre) for p in arc]
    n=old.cross(rays[0],rays[1])
    if not any(n) or any(old.dot(n,r) for r in rays):return False
    dim=max(range(3),key=lambda j:abs(n[j]))
    pts=[tuple(x for j,x in enumerate(r) if j!=dim) for r in rays]
    zero=(0,0)
    edges=old.closed_pairs(pts)
    if any(parent.crossed(a,b,c,d) for (i,(a,b)),(j,(c,d)) in itertools.combinations(enumerate(edges),2)
           if j!=i+1 and (i,j)!=(0,len(edges)-1)):return False
    signed=[parent.orient(zero,p,q) for p,q in zip(pts,pts[1:])]
    if not all(signed):return False
    offsets=[parent.orient(pts[-1],pts[0],p) for p in pts[1:-1]]
    if not offsets or not (all(v>0 for v in offsets) or all(v<0 for v in offsets)):return False
    area=abs(sum(parent.orient(zero,p,q) for p,q in edges))
    return area==sum(map(abs,signed))
def split_crease(centre,ring):
    if len(ring)<5 or centre in ring or len(set(ring))!=len(ring):return None
    rays=[old.sub(p,centre) for p in ring]
    supports=[plane(old.cross(a,b)) for a,b in old.closed_pairs(rays)]
    if None in supports or len(set(supports))!=2:return None
    changes=[i for i,n in enumerate(supports) if n!=supports[i-1]]
    if len(changes)!=2:return None
    a,b=changes
    if any(old.cross(rays[a],rays[b])) or old.dot(rays[a],rays[b])>=0:return None
    arcs=[ring[a:b+1],ring[b:]+ring[:a+1]]
    return changes if all(half_fan(centre,r) for r in arcs) else None

counts=Counter()
def verify_star(mesh,rec,wall):
    if rec["kind"]!="straight_crease_fan":
        return parent.verify_star(mesh,rec,wall)
    rows=mesh["faces"];v=rec["vertex_index"];ring=rec["ring_vertex_indices"]
    ids=rec["face_source_triangle_indices"];incident={i for i,f in enumerate(rows) if v in f}
    assert len(ids)==len(incident)==len(ring)==len(set(ring)) and 5<=len(ring)<=16 and set(ids)==incident<=wall
    after={}
    for i in incident:
        f=rows[i];j=f.index(v)
        after[f[(j+1)%3],f[(j+2)%3]]=i
    ordered=[after[edge] for edge in old.closed_pairs(ring)]
    get=lambda j:tuple(map(Q,mesh["vertices"][j]))
    first,second=split_crease(get(v),[get(j) for j in ring])
    assert rec["crease_vertex_indices"]==[ring[first],ring[second]]
    assert rec["half_fan_face_source_triangle_indices"]==[ordered[first:second],ordered[second:]+ordered[:first]]
    counts[len(ring)]+=1
def audit():
    old.verify_star=verify_star;ans={}
    for arm in ("A","B"):
        tab=ans[arm]={}
        for where in (HERE,HERE/"crease_perturbation",HERE/"pentagon_control",HERE/"critical_section"):
            for label in read(where/"holdout_inputs/INDEX.json"):
                cap=read(where/"holdout_inputs"/(label+".json"))["capture"]
                tab[label]=old.examine(read(where/"holdout_runs"/arm/label/"PRODUCER.json"),cap,"Piece")
        cap=read(ROOT/"slots"/arm/"initial_capture.json")
        for q in read(ROOT/"preflight/fixture/REQUESTS.json"):
            label=q["label"];target=q["arguments"]["query"]["objects"][0]["name"]
            tab["Blender_"+label]=old.examine(read(ROOT/"slots"/arm/"cases"/label/"PRODUCER.json"),cap,target)
    ans["straight_crease_degrees"]=dict(counts);ans["flat_fan_degrees"]=dict(parent.verified_sizes)
    (HERE/"STATION_AUDIT.json").write_text(json.dumps(ans,indent=2)+"\n",encoding="utf-8")
    print("straight",counts,"flat",parent.verified_sizes)
def direct(arm,site):
    sys.path.insert(0,str(site.resolve(strict=True)))
    import human_eye_plugin.observation_focus as prod
    assert Path(prod.__file__).resolve().is_relative_to(site.resolve())
    def folds(t,y_sign=1):
        p=[(4,0),(3,2),(1,3),(-2,4),(-4,0),(-3,-2),(0,-3),(3,-1)]
        return [(x,y if i<5 else y*y_sign,1. if i<5 else 1.+t*y) for i,(x,y) in enumerate(p)]
    def altered(ps,i,item):
        return ps[:i]+[item]+ps[i+1:]
    reg=folds(.75)
    cases={
        "positive_valley":(reg,True),"positive_ridge":(folds(-2.),True),
        "reverse":(reg[::-1],True),"almost_flat":(folds(2**-42),True),
        "almost_folded_back":(folds(2**-42,-1),True),
        "real_third_plane_ulp":(altered(reg,1,(3.,2.,math.nextafter(1.,math.inf))),False),
        "nonopposite_spokes":(altered(reg,4,(-4.,.25,1.)),False),
        "zero_spoke":(altered(reg,2,(0,0,1)),False),"repeated_point":(altered(reg,2,reg[1]),False),
        "same_ray_positive_length":(altered(reg,2,(1.5,1.,1.)),False),
        "intersecting_spokes":(reg[:1]+[reg[3],reg[1],reg[2]]+reg[4:],False),
        "alternating_support":([reg[i] for i in (0,1,6,3,4,2,5,7)],False)}
    rng=random.Random(72188);records={}
    for label,(pts,want) in cases.items():
        for perm in range(3):
            allpts=[(0.,0.,1.)]+pts
            arr=np.asarray([[p[(j+perm)%3] for j in range(3)] for p in allpts])
            rational=[tuple(map(Q,p)) for p in arr]
            assert (split_crease(rational[0],rational[1:]) is not None)==want,(label,perm)
            order=list(range(len(arr)));rng.shuffle(order);rev={i:j for j,i in enumerate(order)}
            faces=[(103+i,rev[i+1],rev[(i+1)%len(pts)+1]) for i in range(len(pts))]
            rng.shuffle(faces);steps=[];fw=[Counter(),Counter()]
            kwargs=dict(fan_work=fw,check_budget=steps.append);cw=[{},{}]
            if arm=="B":kwargs["crease_state"]=cw
            got=prod._channel_star_refinement(arr[order],rev[0],faces,{f[0] for f in faces},{},**kwargs)
            assert bool(got)==(want and arm=="B"),(label,perm,got)
            records[label+"_"+str(perm)]={"oracle":want,"product_kind":got and got["kind"],"deadline_checks":steps,
                                          "flat_work":dict(fw[0]),"crease_work":cw[0]}
    (HERE/f"DIRECT_{arm}.json").write_text(json.dumps(records,indent=2)+"\n",encoding="utf-8")
    print(arm,len(records))
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("action");parser.add_argument("arm",nargs="?")
    parser.add_argument("site",type=Path,nargs="?");opt=parser.parse_args()
    if opt.action=="audit":audit()
    else:direct(opt.arm,opt.site)
