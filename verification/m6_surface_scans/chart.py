"""Common verified patch, in front pixels and signed scene millimetres.

This module has no API that authorizes an edit. Synthetic tests can construct
a chart directly, but measured comparisons require matching owner evidence.
"""
from collections import Counter, defaultdict
from fractions import Fraction as F
from dataclasses import dataclass

from paths import need


def cross(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def edges(ids):
    return tuple(zip(ids, ids[1:]+ids[:1]))


def orientations(p, q, r, s):
    return cross(p,q,r), cross(p,q,s), cross(r,s,p), cross(r,s,q)


def simplicity(p, q, r, s):
    if any(max(min(p[i], q[i]), min(r[i], s[i])) >
           min(max(p[i], q[i]), max(r[i], s[i])) for i in range(2)):
        return True
    a,b,c,d = orientations(p,q,r,s)
    return a*b > 0 or c*d > 0


def boundary(vertices, faces):
    """Require an oriented, connected disk with a simple projected boundary.

    Face orientations must agree strictly. Its boundary winds once. Interior
    overlaps would have positive multiplicity two by the winding number.
    """
    counts, graph = defaultdict(list), defaultdict(set)
    orient = set()
    incident, fan = defaultdict(set), defaultdict(lambda: defaultdict(set))
    for k,t in faces.items():
        need(len(t) == 3 and len(set(t)) == 3 and all(i in vertices for i in t))
        area = cross(*(vertices[u] for u in t))
        need(area != 0, "degenerate projected triangle")
        orient.add(area > 0)
        for a,b in edges(t):
            counts[(min(a,b),max(a,b))].append((k,a,b))
            incident[a].add(k)
    need(len(orient)==1 and len(vertices)-len(counts)+len(faces) == 1, "not an oriented disk")
    cycle = {}
    for terms in counts.values():
        k,a,b = terms[0]
        if len(terms)==1:
            need(a not in cycle, "nonmanifold boundary")
            cycle[a] = b
        else:
            need(len(terms)==2 and terms[1][1:]==(b,a), "nonmanifold edge")
            j = terms[1][0]
            graph[k].add(j)
            graph[j].add(k)
            for u in (a,b):
                fan[u][k].add(j)
                fan[u][j].add(k)
    def flood(g, start):
        to_do, seen = [start], {start}
        for v in to_do:
            for n in g[v]:
                if n not in seen:
                    seen.add(n)
                    to_do.append(n)
        return seen
    need(flood(graph,min(faces)) == set(faces), "disconnected support")
    for u,t in incident.items():
        need(flood(fan[u], min(t)) == t, "nonmanifold vertex")
    need(set(cycle) == set(cycle.values()) and len(cycle) >= 3)
    ring = [min(cycle)]
    while cycle[ring[-1]] != ring[0]:
        ring.append(cycle[ring[-1]])
    need(len(cycle)==len(ring), "not a single cycle")
    for i,(u,v) in enumerate(edges(ring)):
        a,b,c = (vertices[j] for j in (ring[i-1],u,v))
        if not cross(a,b,c):
            need(any(min(a[d],c[d]) < b[d] < max(a[d],c[d]) for d in (0,1)), "overlapping edges")
        for w,z in edges(ring)[i+1:]:
            if v!=w and u!=z:
                need(simplicity(b,c,vertices[w],vertices[z]), "not simple")
    return tuple(edges(ring))


def affine(xyz, w):
    return tuple(sum(a*b for a,b in zip(w,vs)) for vs in zip(*xyz))


@dataclass(frozen=True)
class Spot:
    face: int
    bary: tuple
    data: tuple

    @property
    def gap(self):
        return self.data[2]-self.data[3]

    def public(self):
        return dict(face=self.face, barycentric=list(map(float,self.bary)),
                    xy=list(map(float,self.data[:2])), fields_mm=list(map(float,self.data[2:])),
                    difference_mm=float(self.gap), encoded_weights=list(map(str,self.bary)))


class Chart:
    def __init__(self, vertices, faces, tau=F(21,1000)):
        self.vertices = {int(u):tuple(F(v) for v in point) for u,point in vertices.items()}
        self.faces = {int(k):tuple(map(int,t)) for k,t in faces.items()}
        need(all(len(v)==4 for v in self.vertices.values()) and len(faces)>0 and F(tau)>0)
        need(set(self.vertices)=={v for t in self.faces.values() for v in t})
        self.rim = boundary(self.vertices, self.faces)
        self.tau = F(tau)
        self.tris = {k:tuple(self.vertices[j] for j in t) for k,t in self.faces.items()}

    def at(self, face, w):
        w = tuple(map(F,w))
        need(len(w)==3 and sum(w)==1 and min(w)>=F(1,8), "unsafe centre")
        return Spot(int(face),w,affine(self.tris[int(face)],w))

    def peak(self):
        return max((self.at(face,[F(3,4) if i==j else F(1,8) for i in range(3)])
                    for face in self.tris for j in range(3)), key=lambda p: abs(p.gap))


def measured(left,right,comparison):
    """Called only after the pre-existing trusted owner comparison, never on a tool argument."""
    need(comparison["status"] == "different_estimates" and not comparison["writes"]
         and not comparison["geometry_edit_authorized"] and not comparison["trial_authorized"])
    a, history, _, scope, study = left
    need(a is right[0] and a.source["units_m"] == 1.0, "different snapshots")
    view = a.source["views"]["front"]
    need(view["full_resolution"] == [640,640] and not view["crop"]
         and view["world_camera"] == [[1,0,0,0],[0,1,0,0],[0,0,1,.25],[0,0,0,1]])
    ids = study["report"]["affected_faces"]
    need(ids and len(ids)<=512 and ids==right[4]["report"]["affected_faces"])
    coordinates = F(640)/F(view["scale"])
    faces = {int(i):tuple(map(int,a.faces[i])) for i in ids}
    vertices = {}
    curves = []
    for row in (left,right):
        _, old, _, lim, s = row
        c = s["candidate"]
        fraction = F(c["numerator"], c["denominator"])
        need(0 < fraction <= 1 and fraction==F(c["fraction"]) and lim.repeat_mm==scope.repeat_mm)
        curves.append((old, set(s["report"]["vertices"]),fraction))
    for v in sorted({j for tri in faces.values() for j in tri}):
        x,y,z = map(lambda q:F(float(q)),a.world[v])
        fx,fy = 320+coordinates*x,320-coordinates*y
        need(max(abs(float(r)-v0) for r,v0 in zip((fx,fy), a.front.xy[v])) < 1.e-9)
        values = []
        for old,mask,fraction in curves:
            need((old.world[v,:2] == a.world[v,:2]).all())
            values.append((z-F(float(old.world[v,2])))*1000*fraction if v in mask else F(0))
        vertices[v] = fx,fy,*values
    mesh = Chart(vertices,faces,F(scope.repeat_mm))
    original = comparison["effect"]["witness"]
    p = mesh.at(original["face"],original["barycentric"])
    need(list(mesh.faces[p.face])==original["ordered_vertices"] and
         all(abs(float(b)-a)<1.e-9 for a,b in zip(original["origin_xy_px"],p.data[:2])))
    need(abs(abs(p.gap)-abs(mesh.peak().gap))<F(1,10**10), "peak differs from prior method")
    return mesh,p
