"""Reconstruct surface equality, coplanar end-cap overlap and the full-target camera cone using rational arithmetic."""
import argparse
from collections import defaultdict
from fractions import Fraction as Q
from itertools import combinations, product
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import crease_holdouts as fixtures
from exact_surfaces import exact_union, packing, classify, sub, dot, cross, normal, read
g,h=fixtures.g,fixtures.harness()
HERE=fixtures.HERE
PENT=HERE/"pentagon_control"

def cyclic_key(tri):
    return min(tuple(tri[i:]+tri[:i]) for i in range(3))

def oriented_partition(coarse,fine):
    # Exact current-mesh matches are sufficient for unchanged source sheets,
    # including any coincident cap coverage. The rest are checked for unique
    # area, orientation, and an exact partition of all parent boundaries.
    ca,fi=packing(coarse),packing(fine)
    a={cyclic_key(t):i for i,t in enumerate(ca)}
    b={cyclic_key(t):i for i,t in enumerate(fi)}
    assert len(ca)==len(a) and len(fi)==len(b)
    keep=a.keys() & b.keys()
    delta={"coarse_faces":0,"fine_faces":0,"parents_split":0}
    if len(a)!=len(keep):
        by_rows=lambda m,ids:dict(vertices=m["vertices"],faces=[m["faces"][i] for i in ids])
        delta=exact_union(by_rows(coarse,[a[k] for k in a if k not in keep]),
                          by_rows(fine,[b[k] for k in b if k not in keep]))
    else:assert len(fi)==len(keep)
    return dict(identical_oriented_faces=len(keep),refined_submesh=delta,coarse_faces=len(ca),fine_faces=len(fi))

def area2(poly):
    return sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(poly,poly[1:]+poly[:1]))
def side(a,b,p):
    return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])
def overlap(p,q):
    if area2(q)<0:q=q[::-1]
    for a,b in zip(q,q[1:]+q[:1]):
        out=[]
        for start,end in zip(p,p[1:]+p[:1]):
            m,n=side(a,b,start),side(a,b,end)
            if (m<0)!=(n<0):
                u=m/(m-n)
                out.append(tuple(x+u*(y-x) for x,y in zip(start,end)))
            if n>=0:out.append(end)
        p=out
    return abs(area2(p))/2
def local_vertex(v,data):
    w=sub(tuple(map(Q,v)),tuple(map(Q,data["origin"])))
    return tuple(dot(w,map(Q,axis)) for axis in zip(*data["rotation"]))
def caps(data):
    mesh=data["capture"]["meshes"][2]
    vertices=[local_vertex(v,data) for v in mesh["vertices"]]
    group=defaultdict(list)
    ends={Q(data["sections"][k]["plane"][0]) for k in (0,-1)}
    for i,f in enumerate(mesh["faces"]):
        tri=[vertices[j] for j in f]
        elevation={v[2] for v in tri}
        if len(elevation)==1 and elevation<=ends:group[tri[0][2]].append((i,[v[:2] for v in tri]))
    assert set(group)==ends
    pairs=[]
    for z,rows in group.items():
        for (i,p),(j,q) in combinations(rows,2):
            size=overlap(p,q)
            if size:pairs.append(dict(z=str(z),source_faces=[i,j],overlap_m2=str(size)))
    return pairs
def check_data(folder,items):
    output={}
    for k,style,sections,guide in items:
        data=read(folder/(k+".json"))
        coarse=g.build_case("r75","coarse",data["rotation"],sections,guide)
        source=read(folder/"INDEX.json")[k]["sha256"]
        assert fixtures.sha256((folder/(k+".json")).read_bytes()).hexdigest()==source
        output[k]=dict(source_sha256=source,shape=style,sections_and_rays=h.verify_geometry(data),
            oriented_surface_partition=oriented_partition(coarse["capture"]["meshes"][2],data["capture"]["meshes"][2]),
            classification=classify(data),end_cap_overlaps=caps(data),encoding=data["topology"])
    return output
def initial():
    lab=HERE/"holdout_inputs"
    copy=fixtures.ROOT/"review/independent_reconstruction"
    assert sorted(p.name for p in lab.glob("*.json"))==sorted(p.name for p in copy.glob("*.json"))
    for p in lab.glob("*.json"):assert p.read_bytes()==(copy/p.name).read_bytes()
    specs=[(k,sty,*fixtures.passage(sty,sty=="closed")) for k,(sty,how) in fixtures.specs.items()]
    specs += [(k,"threshold",*fixtures.many_sections(int(k[1:]))) for k in fixtures.diagnostics]
    out=check_data(lab,specs)
    assert {k for k,s in out.items() if s["end_cap_overlaps"]}=={"g31","g32","g33"}
    h.runner.write(HERE/"BLIND_TRUTH.json",out)
    print([(k,r["classification"]["after_plane_and_straight_crease_interiors"],len(r["end_cap_overlaps"])) for k,r in out.items()])

def corrected_pentagon(bounds,style):
    a,b,c,d=g.rectangle(*bounds)
    return [a,fixtures.gen.lerp(b,a,Q(1,8)),fixtures.gen.lerp(b,c,Q(1,8)),c,d]
def extras(action,arm=None,install=None):
    original=fixtures.shape
    fixtures.shape=corrected_pentagon
    try:
        index={};specs=[]
        if action=="prepare":
            inputs=PENT/"holdout_inputs"
            inputs.mkdir(parents=True,exist_ok=False)
            for k,method in (("p51","four"),("p52","asymmetric"),("p53","eight")):
                data,sections,guide,_=fixtures.scene(k,"pentagon",method)
                blob=g.canonical(data);(inputs/(k+".json")).write_bytes(blob)
                index[k]=dict(sha256=fixtures.sha256(blob).hexdigest(),open=True,section_count=4,shape=data["shape"])
                specs.append((k,"pentagon_with_ordered_caps",sections,guide))
            (inputs/"INDEX.json").write_bytes(g.canonical(index))
            out=check_data(inputs,specs)
            h.runner.write(PENT/"GEOMETRY.json",out)
            assert all(not x["end_cap_overlaps"] for x in out.values())
        else:
            hx=fixtures.harness(PENT)
            if action=="run":hx.run(arm,install)
            else:hx.checks.cases(arm)
    finally:fixtures.shape=original

def from_world(v,data):
    return tuple(dot(map(Q,row),v) for row in data["rotation"])
def cone(k):
    data=read(HERE/"holdout_inputs"/(k+".json"))
    target,ref,shell=data["capture"]["meshes"]
    tri0=[tuple(map(Q,target["vertices"][j])) for j in target["faces"][0]]
    pts=[local_vertex(p,data) for p in tri0]
    assert all(p[2]==0 for p in pts)
    vs=[local_vertex(p,data) for p in shell["vertices"]]
    faces=[set(f) for f in shell["faces"]]
    levels=[];previous=None;panels=0
    for s in data["sections"]:
        ring=[tuple(map(Q,p)) for p in s["local_ring_xyz"]]
        ids=[vs.index(p) for p in ring];z=ring[0][2]
        assert len(set(ids))==4 and all(p[2]==z for p in ring)
        x,y,t=zip(*ring)
        assert set((u,v) for u,v,_ in ring)==set(product({min(x),max(x)},{min(y),max(y)}))
        if previous:
            for i in range(4):
                j=(i+1)%4;quad={previous[i],previous[j],ids[i],ids[j]}
                fs=[face for face in faces if face<=quad]
                assert len(fs)==2 and fs[0]|fs[1]==quad and len(fs[0]&fs[1])==2
                a,b,c,d=[vs[j] for j in (previous[i],previous[j],ids[j],ids[i])]
                assert dot(normal(a,b,c),sub(d,a))==0
                panels+=1
        previous=ids
        levels.append([(min(values)-min(p[i] for p in pts))/z if low else (max(values)-max(p[i] for p in pts))/z
                      for i,values in enumerate([x,y]) for low in [True,False]])
    angular=[(max if i%2==0 else min)(row[i] for row in levels) for i in range(4)]
    assert angular[0]<angular[1] and angular[2]<angular[3]
    active=[[j for j,row in enumerate(levels) if row[i]==angular[i]] for i in range(4)]
    which=set().union(*map(set,active))
    assert len(which)==2
    other=[min([angular[i]-row[i] if i%2==0 else row[i]-angular[i] for i in range(4)])
           for j,row in enumerate(levels) if j not in which]
    assert min(other)>0
    sample=[(Q(1,2),Q(1,2)),*product([Q(1,4),Q(3,4)],repeat=2)]
    origs=[tuple((i*tri0[0][ax]+j*tri0[1][ax]+(4-i-j)*tri0[2][ax])/4 for ax in range(3))
           for i in range(5) for j in range(5-i)]
    obs=packing(shell)+[packing(target)[1]]+packing(ref)
    for u,v in sample:
        ray=from_world((angular[0]+u*(angular[1]-angular[0]),angular[2]+v*(angular[3]-angular[2]),Q(1)),data)
        assert all(h.hit(o,ray,t) is None for o in origs for t in obs)
    return dict(true_internal_sections=len(levels)-2,interval_camera_slopes=list(map(str,angular)),
                binding_section_indices_per_side=active,active_depths_m=[str(Q(data["sections"][j]["plane"][0])) for j in sorted(which)],
                least_angular_slack_of_redundant_sections=str(min(other)),verified_two_triangle_panels=panels,
                checked_exact_rays=len(origs)*len(sample),calibrated_selected_pixels=read(HERE/"HOLDOUT_CAL.json")[k]["frame"]["selected_pixels"])
if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("action")
    cli.add_argument("arm",nargs="?");cli.add_argument("site",nargs="?",type=Path)
    a=cli.parse_args()
    if a.action=="truth":initial()
    elif a.action=="cone":
        rows={k:cone(k) for k in fixtures.diagnostics}
        assert len({tuple(r["interval_camera_slopes"]) for r in rows.values()})==1
        h.runner.write(HERE/"CAMERA_CONES.json",rows);print(rows)
    else:extras(a.action,a.arm,a.site)
