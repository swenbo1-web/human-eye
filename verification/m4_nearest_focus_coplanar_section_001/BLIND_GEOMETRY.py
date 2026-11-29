"""Build blinded, deterministic channel meshes and certify tessellation using rational arithmetic."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction as F
from hashlib import sha256
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = ROOT.parent / "M4-NEAREST-FOCUS-CHANNEL-THROAT-001/review/admin/INDEPENDENT_FIXTURES.py"
assert sha256(SOURCE.read_bytes()).hexdigest() == "0b5df10e413866c59c6d2d90dc6a151bb2b8b92756ba679cbdaa00fc7ab825d2"
spec = importlib.util.spec_from_file_location("original_chambers", SOURCE)
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
original_material = g.material

def sub(a,b):
    return tuple(x-y for x,y in zip(a,b))

def cross(a,b):
    return tuple(a[(i+1)%3]*b[(i+2)%3]-a[(i+2)%3]*b[(i+1)%3] for i in range(3))

def dot(a,b):
    return sum(x*y for x,y in zip(a,b))

def normal(v, f):
    a,b,c = (v[i] for i in f)
    return cross(sub(b,a),sub(c,a))

def lerp(a,b,t):
    return tuple(x+(y-x)*t for x,y in zip(a,b))

def split_edge(v, rows, edge, xyz):
    a,b = edge
    j = len(v)
    assert xyz not in v
    v.append(xyz)
    two = 0
    out = []
    for face,parent in rows:
        if a not in face or b not in face:
            out.append((face,parent))
            continue
        k, = (i for i in range(3) if {face[i],face[(i+1)%3]}=={a,b})
        x,y,z = (face[(k+i)%3] for i in range(3))
        out.extend([([x,j,z],parent),([j,y,z],parent)])
        two += 1
    assert two == 2
    return j,out

def verify_cover(v, before, after):
    by_parent = defaultdict(list)
    for f,i in after:
        by_parent[i].append(f)
    assert set(by_parent)==set(range(len(before)))
    for i, original in enumerate(before):
        a,b,c = (v[j] for j in original)
        e,h = sub(b,a),sub(c,a)
        n = cross(e,h)
        denom = dot(n,n)
        assert denom > 0
        total = F(0)
        for tri in by_parent[i]:
            for vi in tri:
                d = sub(v[vi],a)
                u,w = dot(cross(d,h),n)/denom,dot(cross(e,d),n)/denom
                assert u>=0 and w>=0 and u+w<=1 and dot(d,n)==0
            share = dot(normal(v,tri),n)/denom
            assert share>0
            total += share
        assert total==1
    incidence = g.incidences([f for f,i in after])
    assert all(len(edge)==2 and sum(sign for _,sign in edge)==0 for edge in incidence.values())

def geometry(sections, policy):
    vertices, before, shape = original_material(sections)
    rims = [g.rim_points(s) for s in sections]
    rimset = {p for r in rims for p in r}
    wall = [i for i,f in enumerate(before) if all(vertices[j] in rimset for j in f)]
    assert len(wall)==8*(len(sections)-1)
    rows = [(list(f),i) for i,f in enumerate(before)]
    original_count = len(vertices)
    centres = []
    if policy in ("fan","spoke","one_crease","tiny_creases"):
        out = []
        for f,i in rows:
            if i not in wall:
                out.append((f,i))
                continue
            levels = Counter(vertices[j][2] for j in f)
            tip, = (z for z,n in levels.items() if n==1)
            t = F(wall.index(i)+5,128)
            weights = [t if vertices[j][2]==tip else (1-t)/2 for j in f]
            centre = tuple(sum(w*vertices[j][axis] for j,w in zip(f,weights)) for axis in range(3))
            j = len(vertices)
            vertices.append(centre)
            centres.append((j,i))
            out.extend(([x,y,j],i) for x,y in zip(f,f[1:]+f[:1]))
        rows = out
        if policy=="spoke":
            for k,(j,i) in enumerate(centres):
                tip=before[i][k%3]
                _,rows=split_edge(vertices,rows,(j,tip),lerp(vertices[j],vertices[tip],F(k+9,64)))
    elif policy=="straight_seam":
        for level,(r0,r1) in enumerate(zip(rims,rims[1:])):
            for k,(a,b) in enumerate(zip(r0,r1)):
                ia,ib = vertices.index(a), vertices.index(b)
                adj = [f for f,idx in rows if ia in f and ib in f]
                assert len(adj)==2 and any(cross(normal(vertices,adj[0]),normal(vertices,adj[1])))
                for n in range(3):
                    t=F(16+n*32+k*3+level,128)
                    ia,rows=split_edge(vertices,rows,(ia,ib),lerp(a,b,t))
    else:
        assert policy=="coarse"
    verify_cover(vertices,before,rows)
    changed = []
    if policy in ("one_crease","tiny_creases"):
        changes=centres[:1] if policy=="one_crease" else centres
        for j,i in changes:
            n=normal(vertices,before[i])
            axis=next(a for a in (0,1) if n[a]!=0)
            old=vertices[j]
            d=F(1,2**16) if policy=="one_crease" else F(1,2**40)
            vertices[j]=tuple(x+(d if a==axis else 0) for a,x in enumerate(old))
            assert dot(sub(vertices[j],old),n)!=0
            changed.append(j)
    faces=[f for f,i in rows]
    by_v=defaultdict(list)
    for f in faces:
        n=normal(vertices,f)
        scale=next(c for c in n if c)
        plane=tuple(c/scale for c in n)
        for j in f:
            by_v[j].append(plane)
    new=range(original_count,len(vertices))
    kinds=Counter(len(set(by_v[j])) for j in new)
    if policy=="straight_seam":
        assert set(kinds)=={2}
    if policy in ("fan","spoke"):
        assert set(kinds)=={1}
    if changed:
        assert all(len(set(by_v[j]))==3 for j in changed)
    lo,hi=sections[0]["depth"],sections[-1]["depth"]
    heights=sorted({v[2] for v in vertices if lo<v[2]<hi})
    shape.update(triangles=len(faces),edges=len(g.incidences(faces)),original_faces=len(before),
        original_wall_triangles=len(wall),physical_rings=len(rims),distinct_internal_heights=len(heights),
        added_vertices=len(vertices)-original_count,added_vertex_distinct_supporting_planes=dict(kinds),
        added_vertex_face_valences=dict(Counter(len(by_v[j]) for j in new)),perturbed_vertices=len(changed),
        same_surface_as_coarse=not changed,all_parent_partitions_verified_before_perturbation=True)
    return vertices,faces,shape

rect,ring,xy=g.rectangle,g.ring,g.grid
def rings(levels):
    return [ring(depth,rect(*bounds)) for depth,bounds in levels]

parts1=rings([("5/8",(50,-66,106,-18)),("27/32",(85,-45,104,-25)),("17/16",(50,-66,106,-18))])
parts2=rings([("9/16",(17,-111,61,-57)),("3/4",(43,-107,69,-83)),("15/16",(31,-120,53,-98)),("9/8",(17,-111,61,-57))])
closed=rings([("5/8",(-118,10,-58,60)),("3/4",(-116,16,-96,47)),("31/32",(-81,20,-61,50)),("9/8",(-118,10,-58,60))])
many=[]
for i in range(15):
    bounds=(50,-66,106,-18) if i in (0,14) else ((85,-46,104,-24) if i%2 else (80,-49,108,-21))
    many.append(ring(F(24+i,32),rect(*bounds)))
families={
    "one":(g.SIDE,parts1,xy(95,-35)), "two":(g.around_y,parts2,xy(48,-103)),
    "blocked":(g.UP,closed,None), "many":(g.SIDE,many,xy(95,-35))}
cases=[("c11","one","coarse"),("c12","one","fan"),("c13","one","spoke"),
       ("c14","one","straight_seam"),("c21","two","coarse"),("c22","two","fan"),
       ("c23","two","one_crease"),("c24","two","tiny_creases"),("c31","blocked","coarse"),
       ("c32","blocked","fan"),("c41","many","coarse")]

def generate(path):
    path.mkdir(parents=True,exist_ok=False)
    items={}
    for label,family,policy in cases:
        rot,sections,direction=families[family]
        g.material=lambda sec:geometry(sec,policy)
        try:
            case=g.build_case(label,family+"_"+policy,rot,sections,direction)
        finally:
            g.material=original_material
        # Every committed value must survive the local-to-world conversion exactly.
        local,_,_=geometry(sections,policy)
        pts={tuple(g.ORIGIN[k]+dot(raw,row) for k,row in enumerate(rot)) for raw in local}
        world={tuple(map(F,p)) for p in case["capture"]["meshes"][2]["vertices"]}
        assert pts==world
        data=g.canonical(case)
        (path/(label+".json")).write_bytes(data)
        items[label]={"sha256":sha256(data).hexdigest(),"shape":case["shape"],"open":direction is not None,
                      "section_count":len(sections),"physical_family":family,"triangulation":policy}
    index=g.canonical(items)
    (path/"INDEX.json").write_bytes(index)
    print(sha256(index).hexdigest())

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output",type=Path)
    generate(cli.parse_args().output)
