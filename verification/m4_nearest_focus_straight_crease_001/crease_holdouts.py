"""Generate independently oriented bores and analytically bounded apertures for camera-focus trials."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction as Q
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PRIOR=ROOT.parent/"M4-NEAREST-FOCUS-PLANAR-FAN-001/review/admin"
sys.path.insert(0,str(PRIOR))
assert sha256((PRIOR/"fan_holdouts.py").read_bytes()).hexdigest()=="dc2dc82b7a7ceddb2044b7fa8908ce8aadc23825539c93ac667fd3b38ed7fccc"
import fan_holdouts as previous
g,gen=previous.g,previous.gen
sys.path.insert(0,str(previous.OLDER))
from exact_surfaces import exact_union,classify
def harness(where=HERE):
    h=previous.harness();h.HERE=h.runner.HERE=h.checks.HERE=where
    return h

def shape(bounds,op):
    poly=g.rectangle(*bounds)
    if op=="pentagon":
        a,b,c,d=poly
        poly=[gen.lerp(a,b,Q(1,8)),b,c,d,gen.lerp(a,d,Q(1,8))]
    if op=="shear":
        poly=[(x+y/16,y-x/32) for x,y in poly]
    return poly

def passage(op,closed=False):
    limits=[(16,-109,64,-53),(46,-105,73,-77),(29,-118,58,-94),(16,-109,64,-53)]
    if closed:
        limits=[(-124,11,-60,64),(-119,16,-97,49),(-79,20,-61,54),(-124,11,-60,64)]
    heights=[Q(37,64),Q(49,64),Q(61,64),Q(71,64)]
    guide=g.grid(52,-99) if not closed else None
    if op=="shear" and guide:
        x,y=guide
        guide=x+y/16,y-x/32
    if op=="pentagon":
        heights=[Q(35,64),Q(47,64),Q(63,64),Q(73,64)]
    return [g.ring(z,shape(b,op)) for z,b in zip(heights,limits)],guide

def many_sections(n):
    # Keep the outer openings, the two constrictions and the angular overlap
    # fixed; add distinct, non-coplanar sections *between* the constrictions.
    end=(19,-109,66,-51)
    levels=[(Q(19,32),end),(Q(11,16),(47,-104,71,-78))]
    for i in range(n-2):
        bounds=(35+3*(i%2),-117+3*(i%3),65+2*(i%2),-84-2*(i%3))
        levels.append((Q(45+i,64),bounds))
    levels.extend([(Q(1),(31,-121,59,-93)),(Q(35,32),end)])
    return [g.ring(z,g.rectangle(*b)) for z,b in levels],g.grid(52,-98)

def refined(sections,method):
    verts,original,meta=gen.original_material(sections)
    rims=[g.rim_points(s) for s in sections]
    rimset=set().union(*rims)
    wall={i for i,f in enumerate(original) if all(verts[j] in rimset for j in f)}
    rows=[(f[:],i) for i,f in enumerate(original)]
    seam=[]
    if method!="coarse":
        for level,(lo,hi) in enumerate(zip(rims,rims[1:])):
            for corner,(a,b) in enumerate(zip(lo,hi)):
                k=len(lo)*level+corner;start,end=verts.index(a),verts.index(b)
                for m in range(2):
                    t=Q(11+3*k+60*m,128)
                    start,rows=gen.split_edge(verts,rows,(start,end),gen.lerp(a,b,t))
                    seam.append(start)
        assert all(sum(j in f for f,_ in rows)==4 for j in seam)
    if method=="asymmetric":
        for j in seam:
            locations=[i for i,(f,_) in enumerate(rows) if j in f]
            if len(locations)>=5:continue
            index=locations[-1];f,parent=rows.pop(index)
            _,parts=previous.split_triangle(verts,f,[Q(3,8),Q(1,8),Q(1,2)])
            rows.extend((c,parent) for c in parts)
    if method=="eight":
        oldrows=rows;rows=[]
        for f,parent in oldrows:
            if parent in wall:
                _,parts=previous.split_triangle(verts,f,[Q(1,4),Q(1,2),Q(1,4)])
                rows.extend((c,parent) for c in parts)
            else:rows.append((f,parent))
    gen.verify_cover(verts,original,rows)
    degree=Counter(sum(j in f for f,_ in rows) for j in seam)
    if method=="asymmetric":assert min(degree)>=5
    if method=="eight":assert list(degree)==[8]
    fs=[f for f,_ in rows]
    meta.update(triangles=len(fs),edges=len(g.incidences(fs)),seam_valences=dict(degree),
                parent_faces=len(original),wall_parent_faces=len(wall),verified_oriented_partition=True)
    return verts,fs,meta

specs={"g11":("rectangle","four"),"g12":("rectangle","asymmetric"),"g13":("rectangle","eight"),
       "g21":("shear","four"),"g22":("shear","asymmetric"),"g23":("shear","eight"),
       "g31":("pentagon","four"),"g32":("pentagon","asymmetric"),"g33":("pentagon","eight"),
       "g41":("closed","asymmetric"),"g42":("rectangle","asymmetric")}
diagnostics={f"h{n}":("threshold","coarse") for n in (10,12,13,16)}

def scene(k,style,method):
    if style=="threshold":sections,guide=many_sections(int(k[1:]))
    else:sections,guide=passage(style,style=="closed")
    rotation=g.around_y if style!="pentagon" else g.UP
    g.material=lambda sections:refined(sections,method)
    try:data=g.build_case(k,style+"_"+method,rotation,sections,guide)
    finally:g.material=gen.original_material
    local,_,_=refined(sections,method)
    exact={tuple(g.ORIGIN[i]+gen.dot(p,t) for i,t in enumerate(rotation)) for p in local}
    assert exact=={tuple(map(Q,p)) for p in data["capture"]["meshes"][2]["vertices"]}
    return data,sections,guide,rotation

def generate(folder):
    folder.mkdir(parents=True,exist_ok=False)
    idx={}
    for k,(sty,method) in {**specs,**diagnostics}.items():
        data,sections,guide,_=scene(k,sty,method)
        raw=g.canonical(data);(folder/(k+".json")).write_bytes(raw)
        idx[k]={"sha256":sha256(raw).hexdigest(),"shape":data["shape"],"open":guide is not None,
                "group":"section_count" if k in diagnostics else "crease","section_count":len(sections)}
    raw=g.canonical(idx);(folder/"INDEX.json").write_bytes(raw);print(sha256(raw).hexdigest())

def truth():
    h=harness();base=HERE/"holdout_inputs";copy=ROOT/"review/independent_reconstruction"
    assert {p.name for p in base.glob("*.json")}=={p.name for p in copy.glob("*.json")}
    for p in base.glob("*.json"):assert p.read_bytes()==(copy/p.name).read_bytes()
    idx=h.read(base/"INDEX.json");notes={}
    for k,(style,method) in {**specs,**diagnostics}.items():
        raw=h.runner.original(k,idx[k])
        if style=="threshold":sec,guide=many_sections(int(k[1:]))
        else:sec,guide=passage(style,style=="closed")
        rotation=raw["rotation"]
        coarse=g.build_case("r75","coarse",rotation,sec,guide)
        proof=exact_union(coarse["capture"]["meshes"][2],raw["capture"]["meshes"][2])
        notes[k]={"source_sha256":idx[k]["sha256"],"sections_and_rays":h.verify_geometry(raw),
                  "surface_partition":proof,"classification":classify(raw),"encoding":raw["topology"]}
    h.runner.write(HERE/"BLIND_TRUTH.json",notes)
    print([(k,s["classification"]["raw_levels"],s["classification"]["after_plane_and_straight_crease_interiors"]) for k,s in notes.items()])

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("generate","truth","run","check"))
    cli.add_argument("arg",nargs="?");cli.add_argument("site",type=Path,nargs="?")
    opt=cli.parse_args()
    if opt.action=="generate":generate(Path(opt.arg))
    elif opt.action=="truth":truth()
    elif opt.action=="check":harness().checks.cases(opt.arg)
    else:harness().run(opt.arg,opt.site)
