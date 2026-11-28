"""Make a same-surface diagnostic by changing only the heights of 16 wall subdivision points."""
import argparse
from collections import Counter
from fractions import Fraction as Q
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

def load_builder():
    path=Path(__file__).with_name("INDEPENDENT_FIXTURES.py")
    assert sha256(path.read_bytes()).hexdigest()=="0b5df10e413866c59c6d2d90dc6a151bb2b8b92756ba679cbdaa00fc7ab825d2"
    spec=importlib.util.spec_from_file_location("throat_test_material",path)
    g=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    return g

def staggered_split(verts,faces,sections):
    g=load_builder()
    rims={v for sec in sections for v in g.rim_points(sec)}
    result=[]
    count=0
    for face in faces:
        if all(verts[v] in rims for v in face):
            xyz=[verts[i] for i in face]
            levels=Counter(v[2] for v in xyz)
            minority,=[h for h,n in levels.items() if n==1]
            a=(count+1)*Q(1,64)
            weights=[a if v[2]==minority else (1-a)/2 for v in xyz]
            assert min(weights)>0 and sum(weights)==1
            center=tuple(sum(w*p[i] for w,p in zip(weights,xyz)) for i in range(3))
            assert center not in verts
            j=len(verts);verts.append(center)
            x,y,z=face
            result.extend(([x,y,j],[y,z,j],[z,x,j]))
            count+=1
        else: result.append(face)
    assert count==16
    return result,count

def normalized_faces(mesh):
    pts=[tuple(map(Q,v)) for v in mesh["vertices"]]
    return {tuple(sorted(pts[i] for i in tri)) for tri in mesh["faces"]}

def check_surface(raw,derived):
    assert raw[:2]==derived[:2]
    before=normalized_faces(raw[2])
    remaining=normalized_faces(derived[2])
    oldpts={p for f in before for p in f}
    changed=0
    for f in before:
        if f in remaining:
            remaining.remove(f)
            continue
        a,b,c=f
        edges=((a,b),(b,c),(c,a))
        extra=set.intersection(*[{p for t in remaining if x in t and y in t for p in t if p not in oldpts} for x,y in edges])
        centre,=extra
        dot=lambda u,v:sum(x*y for x,y in zip(u,v))
        e=[x-y for x,y in zip(b,a)];h=[x-y for x,y in zip(c,a)];d=[x-y for x,y in zip(centre,a)]
        ee,eh,hh,ed,hd=dot(e,e),dot(e,h),dot(h,h),dot(e,d),dot(h,d)
        den=ee*hh-eh*eh
        u=(ed*hh-hd*eh)/den;v=(ee*hd-eh*ed)/den
        assert u>0 and v>0 and u+v<1 and all(m==u*x+v*y for m,x,y in zip(d,e,h))
        for x,y in edges:remaining.remove(tuple(sorted((x,y,centre))))
        changed+=1
    assert not remaining and changed==16
    return changed

def generate(out):
    g=load_builder()
    base=g.build_case(*g.CASES[0])
    ref=g.build_case(*g.CASES[3])
    g.refine_bore=staggered_split
    shape=g.build_case(*g.CASES[3])
    shape["id"]="j7"
    shape["shape"]="j4_same_connectivity_with_staggered_coplanar_subdivision_points"
    ms=[v["capture"]["meshes"] for v in (base,ref,shape)]
    assert check_surface(ms[0],ms[1])==check_surface(ms[0],ms[2])==16
    assert ms[1][2]["faces"]==ms[2][2]["faces"]
    assert sum(p!=q for p,q in zip(ms[1][2]["vertices"],ms[2][2]["vertices"]))==16
    assert shape["sections"]==base["sections"]==ref["sections"] and shape["arguments"]==base["arguments"]
    z0,z1=[shape["origin"][2]+shape["sections"][i]["plane"][0] for i in (0,-1)]
    levels=[[float(z) for z in sorted({v[2] for v in m[2]["vertices"] if z0<v[2]<z1})] for m in ms]
    assert len(levels[0])==1 and len(levels[2])==17
    out.mkdir(parents=True,exist_ok=False)
    body=g.canonical(shape)
    pin=sha256(body).hexdigest()
    (out/"j7.json").write_bytes(body)
    idx={"j7":{"sha256":pin,"shape":shape["shape"],"section_count":len(shape["sections"]),"open":True}}
    (out/"INDEX.json").write_bytes(g.canonical(idx))
    record={"source_faces":len(ms[0][2]["faces"]),"refined_faces":len(ms[1][2]["faces"]),
            "same_triangle_connectivity_as_j4":True,"moved_16_vertices_within_their_original_triangles":True,
            "distinct_internal_vertex_heights_m":dict(zip(("j1","j4","j7"),levels))}
    (out.parent/"LIMIT_GEOMETRY.json").write_bytes(g.canonical(record))
    print(pin,[len(v) for v in levels])

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output",type=Path,required=True)
    generate(cli.parse_args().output)
