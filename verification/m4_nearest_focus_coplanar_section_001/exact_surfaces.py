"""Classify exact incident planes and verify recovered surfaces directly from saved meshes."""
from collections import Counter, defaultdict
from fractions import Fraction as Q
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
def read(path):
    return json.loads(path.read_bytes())

def sub(a,b):
    return tuple(x-y for x,y in zip(a,b))

def dot(a,b):
    return sum(x*y for x,y in zip(a,b))

def cross(a,b):
    return tuple(a[(i+1)%3]*b[(i+2)%3]-a[(i+2)%3]*b[(i+1)%3] for i in range(3))

def normal(a,b,c):
    return cross(sub(b,a),sub(c,a))

def packing(mesh):
    vertices=[tuple(map(Q,p)) for p in mesh["vertices"]]
    return [[vertices[i] for i in f] for f in mesh["faces"]]

def inside_parent(point,tri,n):
    if dot(sub(point,tri[0]),n):
        return False
    return all(dot(cross(sub(b,a),sub(point,a)),n)>=0 for a,b in zip(tri,tri[1:]+tri[:1]))

def exact_union(parent_mesh,child_mesh):
    coarse=packing(parent_mesh)
    children=packing(child_mesh)
    normals=[normal(*t) for t in coarse]
    limits=[[(min(c),max(c)) for c in zip(*tri)] for tri in coarse]
    groups=defaultdict(list)
    for tri in children:
        lohi=[(min(c),max(c)) for c in zip(*tri)]
        matches=[i for i,bb in enumerate(limits) if all(x<=a<=b<=y for (x,y),(a,b) in zip(bb,lohi))
                 and all(inside_parent(v,coarse[i],normals[i]) for v in tri)]
        assert len(matches)==1
        groups[matches[0]].append(tri)
    assert set(groups)==set(range(len(coarse)))
    for i,pieces in groups.items():
        parent=coarse[i]
        n=normals[i]
        total=Q(0)
        ed=Counter()
        for tri in pieces:
            area=dot(normal(*tri),n)
            assert area>0
            total+=area
            ed.update(zip(tri,tri[1:]+tri[:1]))
        assert total==dot(n,n)
        boundary=[(a,b) for (a,b),c in ed.items() if c>ed[b,a]]
        assert all(c==1 for c in ed.values())
        bound_count=0
        for a,b in zip(parent,parent[1:]+parent[:1]):
            ab=sub(b,a)
            denom=dot(ab,ab)
            spans=[]
            for x,y in boundary:
                if not any(cross(ab,sub(x,a))) and not any(cross(ab,sub(y,a))):
                    u=dot(sub(x,a),ab)/denom
                    v=dot(sub(y,a),ab)/denom
                    assert 0<=u<v<=1
                    spans.append((u,v))
            spans.sort()
            assert spans[0][0]==0 and spans[-1][1]==1
            assert all(q[1]==w[0] for q,w in zip(spans,spans[1:]))
            bound_count+=len(spans)
        assert bound_count==len(boundary)
    return {"coarse_faces":len(coarse),"fine_faces":len(children),
            "parents_split":sum(len(t)>1 for t in groups.values()),"all_oriented_boundaries_partitioned":True}

def classify(case):
    data=case["capture"]["meshes"][2]
    verts=[tuple(map(Q,p)) for p in data["vertices"]]
    axis=tuple(Q(row[2]) for row in case["rotation"])
    origin=tuple(map(Q,case["origin"]))
    levels=[dot(sub(v,origin),axis) for v in verts]
    lo,hi=(Q(case["sections"][k]["plane"][0]) for k in (0,-1))
    rows=[list(tri) for tri in data["faces"] if lo<=min(levels[i] for i in tri)<max(levels[i] for i in tri)<=hi]
    edges=defaultdict(list)
    by_vertex=defaultdict(list)
    planes=[]
    for i,f in enumerate(rows):
        n=normal(*(verts[j] for j in f))
        scale=next(c for c in n if c)
        planes.append(tuple(c/scale for c in n))
        for a,b in zip(f,f[1:]+f[:1]):
            edges[tuple(sorted((a,b)))].append(i)
            by_vertex[a].append(i)
    kinds=defaultdict(list)
    for j,incident in by_vertex.items():
        if not lo<levels[j]<hi:
            continue
        # Each vertex must have a single closed link with consistent winding.
        successors={}
        for i in incident:
            f=rows[i];k=f.index(j)
            a,b=f[(k+1)%3],f[(k+2)%3]
            assert a not in successors
            successors[a]=b
        start=next(iter(successors));v=start;seen=set()
        while v not in seen:
            seen.add(v);v=successors[v]
        assert v==start and seen==set(successors)
        folds=[]
        for q in successors:
            a,b=edges[tuple(sorted((j,q)))]
            if planes[a]!=planes[b]:
                folds.append(sub(verts[q],verts[j]))
        if not folds:
            kind="plane_interior"
        elif len(folds)==2 and not any(cross(*folds)) and dot(*folds)<0:
            kind="straight_crease"
        else:
            kind="corner_or_bend"
        kinds[kind].append(j)
    def unique(keys):
        return sorted({levels[j] for k in keys for j in kinds[k]})
    cuts=unique(("corner_or_bend",))
    planar_reduced=unique(("corner_or_bend","straight_crease"))
    raw=unique(("corner_or_bend","straight_crease","plane_interior"))
    return {"wall_rows":len(rows),"interior_by_kind":{k:len(v) for k,v in kinds.items()},
            "raw_levels":len(raw),"after_plane_interiors":len(planar_reduced),
            "after_plane_and_straight_crease_interiors":len(cuts),
            "geometrically_changing_levels_m":[str(v) for v in cuts]}

def main():
    data={}
    primary=HERE/"holdout_inputs"
    secondary=HERE/"edge_diagnostic/holdout_inputs"
    inputs={p.stem:read(p) for loc in (primary,secondary) for p in loc.glob("*.json") if p.stem!="INDEX"}
    for name,row in inputs.items():
        proof=data[name]=classify(row)
        top=row["topology"]
        assert proof["raw_levels"]==top["distinct_internal_heights"]
        if top["same_surface_as_coarse"]:
            coarse=inputs[{"one":"c11","two":"c21","blocked":"c31","many":"c41"}[row["shape"].split("_")[0]]]
            assert coarse["capture"]["meshes"][:2]==row["capture"]["meshes"][:2]
            proof["exact_surface_partition"]=exact_union(coarse["capture"]["meshes"][2],row["capture"]["meshes"][2])
    feed=ROOT/"preflight/fixture"
    current=read(feed/"CURRENT_SOURCE.json")
    coarse=read(ROOT.parent/"M4-NEAREST-FOCUS-CHANNEL-THROAT-001/review/admin/holdout_inputs/j1.json")
    src=read(feed/"TRUTH.json")["cases"]
    for name in ("j4","j7"):
        row=read(feed/"sealed_holdout"/(name+".json"))
        m,=[o for o in current["objects"] if o["name"]==src[name]["housing"]]
        mesh=dict(vertices=m["evaluated"]["vertices_local_m"],faces=m["evaluated"]["triangles"])
        assert row["capture"]["meshes"][2]["vertices"]==mesh["vertices"]
        assert row["capture"]["meshes"][2]["faces"]==mesh["faces"]
        data[name]=classify(row)
        data[name]["current_Blender_surface_partition"]=exact_union(coarse["capture"]["meshes"][2],mesh)
    assert data["d26"]["after_plane_and_straight_crease_interiors"]==data["d25"]["after_plane_interiors"]==2
    assert data["c23"]["after_plane_interiors"]>data["c22"]["after_plane_interiors"]
    assert data["c24"]["after_plane_interiors"]>12 and data["c41"]["after_plane_interiors"]==13
    (HERE/"EXACT_SURFACES.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
    print([(k,v["raw_levels"],v["after_plane_interiors"],v["after_plane_and_straight_crease_interiors"]) for k,v in data.items()])

if __name__=="__main__":
    main()
