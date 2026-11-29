"""Independent aperture fixtures. Every refined wall is reassembled against its original oriented face."""
import argparse
from collections import Counter
from fractions import Fraction as Q
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
RUN = HERE.parents[1]
OLDER = RUN.parent / "M4-NEAREST-FOCUS-COPLANAR-SECTION-001/review/admin"
HARNESS = RUN.parent / "M4-NEAREST-FOCUS-CHANNEL-THROAT-001/review/admin"
def pinned_module(name, path, digest):
    assert sha256(path.read_bytes()).hexdigest() == digest
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
gen = pinned_module("prior_geometry", OLDER / "BLIND_GEOMETRY.py",
    "f339d6c3c029e687b374e55e0306568b8dae75248d8c379ff9b512c179849132")
g = gen.g
def rings(bounds, heights):
    return [g.ring(d,g.rectangle(*b)) for d,b in zip(heights,bounds)]

# One corridor is moved to another octant. The second has a wider inner
# entrance and a shallower offset exit. Both have two real throat transitions.
families = {
    "west": (g.SIDE, rings([(-79,39,-33,93),(-56,44,-26,72),(-72,28,-45,54),(-79,39,-33,93)],
                 ["9/16","49/64","29/32","9/8"]), g.grid(-49,49)),
    "south": (g.around_y, rings([(20,-108,67,-51),(47,-104,71,-78),(31,-121,59,-93),(20,-108,67,-51)],
                 ["19/32","25/32","59/64","35/32"]), g.grid(52,-98)),
    "shut": (g.UP, rings([(-119,13,-59,62),(-119,19,-99,47),(-81,24,-61,55),(-119,13,-59,62)],
                 ["5/8","49/64","15/16","9/8"]), None)
}
specs = {
    "k11":("west","base"), "k12":("west","six"), "k13":("west","seven"),
    "k21":("south","base"), "k22":("south","five"), "k23":("south","nine"),
    "k31":("shut","seven"), "k24":("south","creased_seam")
}

def split_triangle(verts,face,weights):
    xyz=tuple(sum(w*verts[j][axis] for w,j in zip(weights,face)) for axis in range(3))
    idx=len(verts)
    assert xyz not in verts and all(w>0 for w in weights) and sum(weights)==1
    verts.append(xyz)
    return idx, [[a,b,idx] for a,b in zip(face,face[1:]+face[:1])]

def refined(sections, style):
    verts,original,topology=gen.original_material(sections)
    rims=[g.rim_points(section) for section in sections]
    rimset=set().union(*rims)
    wall=[i for i,f in enumerate(original) if all(verts[j] in rimset for j in f)]
    crease={tuple(sorted((verts.index(a),verts.index(b)))) for near,far in zip(rims,rims[1:]) for a,b in zip(near,far)}
    assert len(wall)==24 and len(crease)==12
    base_count=len(verts)
    rows=[(f[:],i) for i,f in enumerate(original)]
    centres=[]
    if style == "creased_seam":
        seam=[]
        for k,(a,b) in enumerate(sorted(crease)):
            start=a
            for n in range(2):
                t=Q(9+k+32*n,64)
                start,rows=gen.split_edge(verts,rows,(start,b),gen.lerp(verts[a],verts[b],t))
                seam.append(start)
        for j in seam:
            incident=[i for i,(f,_) in enumerate(rows) if j in f]
            if len(incident)>=5:
                continue
            assert len(incident)==4
            k=incident[0]; face,parent=rows.pop(k)
            v,children=split_triangle(verts,face,[Q(1,4),Q(1,2),Q(1,4)])
            rows.extend((child,parent) for child in children)
        assert min(sum(j in f for f,_ in rows) for j in seam)>=5
    elif style != "base":
        rows=[]
        for i,f in enumerate(original):
            if i not in wall:
                rows.append((f[:],i))
                continue
            levels=Counter(verts[j][2] for j in f)
            tip,=(z for z,n in levels.items() if n==1)
            t=Q(9+wall.index(i),128)
            j,children=split_triangle(verts,f,[t if verts[j][2]==tip else (1-t)/2 for j in f])
            rows.extend((child,i) for child in children)
            centres.append(j)
        sloping={tuple(sorted((a,b))) for i in wall for a,b in zip(original[i],original[i][1:]+original[i][:1])
                 if verts[a][2]!=verts[b][2]}
        for a,b in sorted(sloping):
            fractions={"five":[Q(1,2)],"six":[Q(1,4),Q(3,4)] if (a,b) in crease else [Q(1,2)],
                       "seven":[Q(1,4),Q(3,4)],"nine":[Q(1,4),Q(1,2),Q(3,4)]}[style]
            start=a
            for t in fractions:
                start,rows=gen.split_edge(verts,rows,(start,b),gen.lerp(verts[a],verts[b],t))
        wanted={"five":5,"six":6,"seven":7,"nine":9}[style]
        assert all(sum(j in f for f,_ in rows)==wanted for j in centres)
    gen.verify_cover(verts,original,rows)
    faces=[f for f,_ in rows]
    counts=Counter(sum(j in f for f in faces) for j in range(base_count,len(verts)))
    topology.update(triangles=len(faces),edges=len(g.incidences(faces)),source_parent_faces=len(original),
                    added_valences=dict(counts),star_centres=len(centres),actual_rim_depths=[str(s["depth"]) for s in sections])
    return verts,faces,topology

def generate(directory):
    directory.mkdir(parents=True,exist_ok=False)
    index={}
    for key,(family,method) in specs.items():
        rotation,sections,guide=families[family]
        g.material=lambda s:refined(s,method)
        try:
            case=g.build_case(key,f"{family}_{method}",rotation,sections,guide)
        finally:
            g.material=gen.original_material
        verts,_,_=refined(sections,method)
        projected={tuple(g.ORIGIN[i]+gen.dot(v,row) for i,row in enumerate(rotation)) for v in verts}
        assert projected=={tuple(map(Q,p)) for p in case["capture"]["meshes"][2]["vertices"]}
        data=g.canonical(case); (directory/(key+".json")).write_bytes(data)
        index[key]=dict(sha256=sha256(data).hexdigest(),shape=case["shape"],open=guide is not None,section_count=len(sections))
    raw=g.canonical(index);(directory/"INDEX.json").write_bytes(raw)
    print(sha256(raw).hexdigest())

def harness():
    sys.path.insert(0,str(HARNESS))
    h=pinned_module("prior_run",HARNESS/"holdout_run.py","a2ecfdc0bd2455c46a276712df292b5954c8e27564638af26264a6c7ebf741d7")
    h.HERE=h.runner.HERE=h.checks.HERE=HERE
    h.checks.planes=h.check_section_hits
    return h

def truth():
    h=harness()
    sys.path.insert(0,str(OLDER))
    from exact_surfaces import exact_union, classify
    inputs=HERE/"holdout_inputs"
    copy=RUN/"review"/"independent_reconstruction"
    for p in inputs.glob("*.json"):
        assert p.read_bytes()==(copy/p.name).read_bytes()
    sealed=h.read(inputs/"INDEX.json")
    notes={}
    for key,(family,method) in specs.items():
        data=h.runner.original(key,sealed[key])
        r,sec,d=families[family]
        base=g.build_case("k90","base",r,sec,d)
        summary=classify(data)
        notes[key]={"input_sha256":sealed[key]["sha256"],"surface":exact_union(base["capture"]["meshes"][2],data["capture"]["meshes"][2]),
                    "geometry":h.verify_geometry(data),"stations":summary,"encoding":data["topology"]}
    h.runner.write(HERE/"TRUTH.json",notes)
    print([(k,x["stations"]["raw_levels"],x["stations"]["after_plane_and_straight_crease_interiors"]) for k,x in notes.items()])

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("generate","truth","run","check"))
    cli.add_argument("arg",nargs="?")
    cli.add_argument("site",nargs="?",type=Path)
    args=cli.parse_args()
    if args.action=="generate": generate(Path(args.arg))
    elif args.action=="truth": truth()
    elif args.action=="check": harness().checks.cases(args.arg)
    else: harness().run(args.arg,args.site)
