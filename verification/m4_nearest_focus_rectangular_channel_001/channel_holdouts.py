"""Independent finite angular-window and source-patch tests for active camera motion."""
import argparse
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIOR = ROOT.parent / "M4-NEAREST-FOCUS-STRAIGHT-CREASE-001" / "review/admin"
sys.path.insert(0, str(PRIOR))
import crease_holdouts as prev
g = prev.g

IDENT = ((F(1), F(0)), (F(0), F(1)))
ROT = ((F(1), -F(1, 8)), (F(1, 8), F(1)))
SHEAR = ((F(1), F(1, 8)), (F(0), F(1)))
SPECS = {
    "r11": ("reversed_xy", 13, IDENT, g.UP),
    "r12": ("reversed_xy", 20, IDENT, g.SIDE),
    "r13": ("rotated_rims", 16, ROT, g.around_y),
    "r14": ("sheared_rims", 16, SHEAR, g.around_y),
    "r15": ("late_bottleneck", 18, IDENT, g.SIDE),
    "r16": ("long_bore", 72, IDENT, g.UP),
    "r17": ("one_visible_corner", 13, IDENT, g.UP),
    "r18": ("incompatible_source_coordinates", 13, IDENT, g.UP),
    "r19": ("disjoint_x", 13, IDENT, g.UP),
    "r20": ("rotated_partial_patch", 15, ROT, g.SIDE),
}

def uv(m, p):
    return tuple(sum(a*b for a,b in zip(row,p)) for row in m)

def inverse(m):
    (a,b),(c,d)=m
    k=a*d-b*c
    return ((d/k,-b/k),(-c/k,a/k))

def levels(tag, n, axes):
    cut = tag in ("one_visible_corner","rotated_partial_patch","incompatible_source_coordinates","disjoint_x")
    if cut:
        # A ray through the near x-minimum and far x-maximum must start
        # within the right-hand portion of the source. An analogous y
        # condition can be compatible in 1D yet miss that portion completely.
        c, d = 53, -96
        delta = 3 if tag == "disjoint_x" else 1
        y_lower = d+1 if tag == "incompatible_source_coordinates" else d-20
        y_upper = d if tag == "incompatible_source_coordinates" else d+20
        outer = (c-24, d-28, c+24, d+28)
        data = [(F(7,16),outer), (F(1,2),(c+delta,y_lower,c+16,d+20))]
        for j in range(n-2):
            data.append((F(1,2)+F(j+1,64),(c-17+(j%2),d-18-(j%3),c+18+(j%3),d+23+(j%2))))
        data.extend([(F(1),(c-17,d-17,c,y_upper)), (F(9,8),outer)])
    else:
        outer = (19,-109,66,-51)
        data = [(F(19,32),outer),(F(11,16),(47,-104,71,-78))]
        for j in range(n-2):
            b=(35+3*(j%2),-117+3*(j%3),65+2*(j%2),-84-2*(j%3))
            if tag=="late_bottleneck" and j==n-4: b=(53,-116,70,-79)
            data.append((F(11,16)+F(j+1,512 if n>32 else 128),b))
        data.extend([(F(1),(31,-121,59,-93)),(F(35,32),outer)])
    sections=[]
    for z, (x0,y0,x1,y1) in data:
        b=(-x1,-y1,-x0,-y0) if tag=="reversed_xy" else (x0,y0,x1,y1)
        sections.append(g.ring(z,[uv(axes,p) for p in g.rectangle(*b)]))
    assert len(sections)==n+2
    return sections

def clip(poly, axis, value, sign):
    out=[]
    if not poly: return out
    a=poly[-1]
    for b in poly:
        l,r = sign*(a[axis]-value),sign*(b[axis]-value)
        if (l<0) != (r<0):
            out.append(tuple(x+l/(l-r)*(y-x) for x,y in zip(a,b)))
        if r>=0:out.append(b)
        a=b
    return list(dict.fromkeys(out))

def twice_area(p):
    return abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(p,p[1:]+p[:1])))

def packed(x):
    if isinstance(x,F):return str(x)
    if isinstance(x,(tuple,list)):return [packed(v) for v in x]
    if isinstance(x,dict):return {k:packed(v) for k,v in x.items()}
    return x

def solve(data, axes):
    # All inputs to this calculation are exact dyadic world coordinates.
    # The section lists identify loops; verify their full strips in the mesh.
    meshes=data["capture"]["meshes"]
    origin=[F(x) for x in data["origin"]]
    R=data["rotation"]
    def local(p):
        delta=[F(x)-y for x,y in zip(p,origin)]
        return tuple(sum(F(R[j][i])*delta[j] for j in range(3)) for i in range(3))
    inv=inverse(axes)
    points=tuple(map(local,meshes[2]["vertices"]))
    faces=meshes[2]["faces"]
    edges=g.incidences(faces)
    assert all(len(e)==2 and e[0][1]==-e[1][1] for e in edges.values())
    window=[]
    layers=[]
    for item in data["sections"]:
        rim=[tuple(F(x) for x in p) for p in item["local_ring_xyz"]]
        ids=[points.index(p) for p in rim]
        assert all(tuple(sorted((a,b))) in edges for a,b in zip(ids,ids[1:]+ids[:1]))
        projected=[uv(inv,points[i][:2]) for i in ids]
        x0,x1=min(p[0] for p in projected),max(p[0] for p in projected)
        y0,y1=min(p[1] for p in projected),max(p[1] for p in projected)
        assert projected==[(x0,y0),(x1,y0),(x1,y1),(x0,y1)]
        assert len({p[2] for p in rim})==1
        if layers:assert rim[0][2]>window[-1][0]
        layers.append(ids)
        window.append((rim[0][2],(x0,x1),(y0,y1)))
    all_wall=set()
    for lo,hi in zip(layers,layers[1:]):
        for i in range(4):
            j=(i+1)%4
            corners={lo[i],lo[j],hi[i],hi[j]}
            panel={idx for idx,f in enumerate(faces) if set(f)<=corners}
            assert len(panel)==2 and not all_wall&panel
            assert set().union(*(set(faces[idx]) for idx in panel))==corners
            all_wall.update(panel)
    inner={i for ring in layers for i in ring}
    assert all_wall=={j for j,f in enumerate(faces) if set(f)<=inner}
    tri=[local(meshes[0]["vertices"][i]) for i in meshes[0]["faces"][0]]
    assert all(p[2]==0 for p in tri)
    T=[uv(inv,p[:2]) for p in tri]
    poly=T[:]; intervals=[];whole=[]; individual=[]
    for d in (0,1):
        L,H=min(p[d] for p in T),max(p[d] for p in T)
        ends=[(z,r[d+1][0],r[d+1][1]) for r in window for z in [r[0]]]
        whole.append((max((a-L)/z for z,a,b in ends),min((b-H)/z for z,a,b in ends)))
        feasible=True
        for zi,li,_ in ends:
            for zj,_,uj in ends:
                coeff=zi-zj
                rhs=zi*uj-zj*li
                if coeff>0:H=min(H,rhs/coeff)
                elif coeff<0:L=max(L,rhs/coeff)
                else:feasible &= rhs>=0
        assert feasible
        intervals.append((L,H))
        individual.append(H>L)
        poly=clip(clip(poly,d,L,1),d,H,-1)
    area=twice_area(poly) if poly else F(0)
    origin_area=twice_area(T)
    share=area/origin_area
    full=all(a<b for a,b in whole)
    if full:
        assert share==1
    witness=None
    if share>0:
        sample=tuple(sum(p[d] for p in poly)/len(poly) for d in (0,1))
        allowed=[(max((row[d+1][0]-sample[d])/row[0] for row in window),
                  min((row[d+1][1]-sample[d])/row[0] for row in window)) for d in (0,1)]
        assert all(a<b for a,b in allowed)
        u=uv(axes,tuple((a+b)/2 for a,b in (whole if full else allowed)))
        witness=(*u,F(1))
    return witness,packed(dict(layers=len(layers),verified_wall_triangles=len(all_wall),source_triangle=T,
        layer_axes=axes,whole_source_slopes=whole,individual_positive_width=individual,
        source_coordinate_intervals=intervals,source_patch=poly,feasible_source_area_fraction=share,
        class_name="whole_face" if full else ("partial_face" if share else "closed"),
        interior_direction_local=witness))

def generate(folder):
    folder.mkdir(parents=True,exist_ok=False)
    idx={};proof={}
    for key,(tag,n,axes,rotation) in SPECS.items():
        sections=levels(tag,n,axes)
        data=g.build_case(key,tag,rotation,sections,(F(0),F(0)))
        direction,diag=solve(data,axes)
        if direction is not None:
            data["clear_direction_world"]=[float(sum(F(a)*b for a,b in zip(row,direction))) for row in rotation]
        else:
            data["clear_direction_world"]=None
        proof[key]=diag
        raw=g.canonical(data)
        (folder/(key+".json")).write_bytes(raw)
        idx[key]=dict(sha256=sha256(raw).hexdigest(),open=direction is not None,
            section_count=len(sections),shape=tag)
    assert proof["r17"]["class_name"]==proof["r20"]["class_name"]=="partial_face"
    assert proof["r18"]["class_name"]==proof["r19"]["class_name"]=="closed"
    assert proof["r18"]["individual_positive_width"]==[True,True]
    assert all(proof[k]["class_name"]=="whole_face" for k in list(SPECS)[:6])
    (folder/"INDEX.json").write_bytes(g.canonical(idx))
    (folder.parent/"EXACT_RAY_WINDOWS.json").write_bytes(g.canonical(proof))
    print({k:(p["class_name"],p["feasible_source_area_fraction"]) for k,p in proof.items()})

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("command");cli.add_argument("argument")
    cli.add_argument("site",nargs="?",type=Path);opt=cli.parse_args()
    if opt.command=="generate":generate(Path(opt.argument))
    elif opt.command=="check":prev.harness(HERE).checks.cases(opt.argument)
    elif opt.command=="run":prev.harness(HERE).run(opt.argument,opt.site)
    else:raise SystemExit("Invalid command")
