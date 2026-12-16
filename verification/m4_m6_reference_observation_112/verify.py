"""Independent audit. No plugin import. Solve support in the triangle's
own barycentric plane, using 3D parallel ray/triangle half-spaces. No screen
polygon clipping, interpolated depth image or scoring labels.
"""
import hashlib
import itertools
import json
import math
import sys
from fractions import Fraction as F
from pathlib import Path

import numpy as np


def check(value, message):
    if not value:
        raise AssertionError(message)


def read(record):
    raw = Path(record["path"]).read_bytes()
    check(len(raw) == record["bytes"] and hashlib.sha256(raw).hexdigest() == record["sha256"], "seal")
    return raw


def doc(record):
    return json.loads(read(record))


def sub(a,b):
    return tuple(x-y for x,y in zip(a,b))


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def linear(samples):
    a,b,c = samples
    return b-a,c-a,a


def bary(uv):
    u,v = uv
    return (1-u-v, u, v)


def points(halfspaces):
    # Nonempty closed convex feasibility and all extreme points by Cramer's rule.
    result = set()
    for (a,b,c),(d,e,f) in itertools.combinations(halfspaces,2):
        det = a*e-b*d
        if det:
            u,v = F(b*f-c*e,det),F(c*d-a*f,det)
            if all(A*u+B*v+C >= 0 for A,B,C in halfspaces):
                result.add((u,v))
    if len(result) < 3:
        return list(result)
    x,y = [sum(vals)/len(result) for vals in zip(*result)]
    return sorted(result, key=lambda r:math.atan2(float(r[1]-y),float(r[0]-x)))


def absolute_area(poly):
    return abs(sum(x*y2-y*x2 for (x,y),(x2,y2) in zip(poly,poly[1:]+poly[:1])))/2


def triplet(arr, i):
    return [tuple(F(float(z)) for z in r) for r in arr["world"][arr["triangles"][i]]]


def solve_patch(world, request, seg, view):
    # v1 in this run is fixed to image y+. Distances in millimetres.
    m = view["world_camera"]
    check(np.array_equal(np.array(m)[:3,:3], np.eye(3)) and
          request["direction_xy"] == [0,1], "noncanonical_direction")
    scale = F(view["scale"])/view["full_resolution"][0]
    xx,yy = request["origin_xy_px"]
    x0 = F(m[0][3]) + scale*(F(xx)-view["full_resolution"][0]//2)
    y0 = F(m[1][3]) - scale*(F(yy)-view["full_resolution"][1]//2)
    coords = [((p[0]-x0)*1000,(y0-p[1])*1000) for p in world]
    a,b = map(F,(seg["start_mm"],seg["end_mm"]))
    w = F(request["half_width_mm"])
    cuts = [(1,0,0),(0,1,0),(-1,-1,1)]
    cuts += [linear([q[0]+w for q in coords]),linear([w-q[0] for q in coords]),
             linear([q[1]-a for q in coords]),linear([b-q[1] for q in coords])]
    c = points(cuts)
    check(len(c)>=3, "empty_support")
    return cuts, [bary(p) for p in c], absolute_area(c)*2*absolute_area(coords)


def point(tri, w):
    return tuple(dot(column,w) for column in zip(*tri))


def tuple_equal(x, y, tol=1e-12):
    return len(x)==len(y) and all(abs(float(a)-float(b)) <= tol for a,b in zip(x,y))


class Scene:
    def __init__(self, arr, cam, stats):
        self.arr = arr
        self.stats = stats
        self.camera = cam
        self.f = arr["triangles"]
        self.t = arr["world"][self.f]
        self.xyz = np.asarray(cam["world_camera"])
        self.o = tuple(map(F,self.xyz[:3,3]))
        self.v = tuple(-F(t) for t in self.xyz[:3,2])
        # Discard only separated ray tubes. Error < 24 ulps of the larger
        # world magnitude, all input vertices are in the unit cube.
        check(np.all(abs(self.t) <= 1) and max(map(abs,self.v)) <= 1, "range")
        self.j = np.argmax(np.abs(self.v))
        self.p = [(i,self.j,float(self.v[i]),float(self.v[self.j])) for i in range(3) if i!=self.j]
        uv = np.stack([self.t[:,:,i]*d-self.t[:,:,j]*c for i,j,c,d in self.p],axis=2)
        self.lo,self.hi = uv.min(1),uv.max(1)
        self.near,self.far = map(F,cam["clip"])

    def ray(self, xyz):
        t = (xyz[self.j] - self.o[self.j])/self.v[self.j]
        # Actual camera basis is orthogonal up to saved binary precision.
        axis = -self.xyz[:3,2]
        t = np.linalg.solve(self.xyz[:3,:3],np.array(xyz,float)-self.xyz[:3,3])
        check(np.all(abs(t[:2]) < self.camera["scale"]/2) and self.near < -t[2] < self.far,
              "outside_registered_camera")
        return axis

    def inspect(self, i, triangle, weights, base):
        pts = [point(triangle,w) for w in weights]
        for p in pts:
            self.ray(p)
        u = np.asarray([[float(t[a]*self.v[b]-t[b]*self.v[a])
                         for a,b,_,_ in self.p] for t in pts])
        ids = np.flatnonzero(((self.lo <= u.max(0)+1.e-13) & (self.hi >= u.min(0)-1.e-13)).all(1))
        self.stats["surface_checks"] += 1
        blocked = set()
        ambiguous = set()
        support = set(self.f[i])
        for other in ids.tolist():
            if other == i:
                continue
            self.stats["triangle_tests"] += 1
            p,q,r = triplet(self.arr, other)
            e,g = sub(q,p),sub(r,p)
            h = cross(self.v,g)
            det = dot(e,h)
            check(det != 0, "degenerate_peer")
            samples = []
            for x in triangle:
                t = sub(x,p)
                l = cross(t,e)
                b,c,d = dot(t,h)/det, dot(self.v,l)/det, dot(g,l)/det
                samples.append((1-b-c,b,c,d))
            # Corner extrema of a linear function over the feasible set.
            peer = [linear(row) for row in list(zip(*samples))[:3]]
            contact = points(base+peer)
            for p2 in contact:
                self.stats["contact_extrema"] += 1
                w = bary(p2)
                u0,u1,u2,d = point(samples,w)
                y = point(triplet(self.arr,other), (u0,u1,u2))
                check(all(a+d*b==c for a,b,c in zip(point(triangle,w),self.v,y)), "ray_algebra")
                # All evaluated meshes must be wholly within near/far for
                # this independent qualification. Out of domain fails closed.
                if d < 0:
                    blocked.add(other)
                elif d == 0 and not support.intersection(self.f[other]):
                    ambiguous.add(other)
        return sorted(blocked),sorted(ambiguous)


def audit(seal):
    meta = json.loads(seal.read_bytes())
    check(meta["schema"]=="m4.reference_strip.seal.v1", "schema")
    obs = doc(meta["observation"])
    for obj in [meta,obs]:
        check(obj["read_only"] is True and obj["writes"]==0 and
              obj["geometry_edit_authorized"] is False, "authority")
    check(obs["schema"] == "m4.reference_strip.v1" and obs["case"]==meta["case"],"case")
    for k in ("registration","pair","capture"):
        check(meta[k] == obs["evidence"][k], "bad_pin")
    reg = doc(meta["registration"])
    check(reg["capture"] == meta["capture"] and reg["case"]==meta["case"], "source_swap")
    images = doc(reg["input"])
    check(images["pair"]==meta["pair"] and images["sources"]==obs["sources"], "source_swap")
    owner = doc(meta["pair"])["cases"]["registered"]["sources"]
    check(doc(reg["closed"])["returncode"]==0, "not_closed")
    check(doc(meta["contract"])["request"]==obs["request"], "request")
    method = doc(meta["method"])
    check(method["contract"] == meta["contract"], "method")
    for p in method["product"]:
        read(p)
    stats = dict(surface_checks=0, triangle_tests=0, contact_extrema=0, pieces=0, corners=0)
    arrays, cams, scenes = {},{},{}
    for side in ("current","historical"):
        copy = images["files"][side]
        cap = doc(meta["capture"][side])
        v = obs["sources"][side]
        for k in v:
            if k!="views":
                check(v[k] == owner[side][k], "owner")
        for k in ("source","native"):
            check(cap[k] == copy[k] and read(copy[k]) == read(v[k]),"copy")
        with np.load(copy["native"]["path"],allow_pickle=False) as z:
            arr = arrays[side] = dict(z)
        for k,raw in arr.items():
            check(cap["matches"][k] and cap["arrays"][k]["sha256"]==
                  hashlib.sha256(raw.tobytes()).hexdigest(), "capture")
        cams[side],scenes[side] = {},{}
        for view in ("front","oblique"):
            registered = v["views"][view]
            check(owner[side]["views"][view] == registered and
                  read(copy["views"][view])==read(registered["file"]), "photo")
            cam, = [c for c in cap["cameras"] if c["world_camera"] == registered["world_camera"]
                    and c["scale"] == registered["scale"]]
            check(cam["projection"]=="ORTHO" and cam["shift"]==[0,0],"camera")
            mat = np.array(cam["world_camera"])
            depths = -((arr["world"]-mat[:3,3])@np.linalg.inv(mat[:3,:3]).T)[:,2]
            check(depths.min() > cam["clip"][0] and depths.max() < cam["clip"][1],"span_depth")
            cams[side][view]=cam
            scenes[side][view]=Scene(arr,cam,stats)
    a,b = arrays["current"],arrays["historical"]
    for k in a:
        if k!="world":
            check(np.array_equal(a[k],b[k]), "wrong_source_order")
    req = obs["request"]
    front = obs["sources"]["current"]["views"]["front"]
    check([s["start_mm"] for s in obs["segments"]] == req["starts_mm"], "range")
    evidence=[]
    complete=True
    for seg in obs["segments"]:
        check(seg["end_mm"]-seg["start_mm"] == req["length_mm"],"length")
        area=F(0)
        depths,norms=[],[]
        failures={}
        for piece in seg["pieces"]:
            stats["pieces"]+=1
            i = piece["triangle_index"]
            check(piece["polygon_index"]==a["polygons"][i] and
                  piece["vertex_indices"]==a["triangles"][i].tolist() and
                  piece["loop_indices"]==a["triangle_loops"][i].tolist() and
                  piece["material_slot"]==a["material_slots"][i], "wrong_address")
            cur,old = triplet(a,i),triplet(b,i)
            check(all(c[:2]==d[:2] for c,d in zip(cur,old)), "material_xy")
            cuts, weights, size=solve_patch(cur,req,seg,front)
            area+=size
            s=F(front["scale"])/front["full_resolution"][0]
            origin = np.asarray(front["world_camera"])[:3,3]
            left = list(weights)
            for corner in piece["corners"]:
                stats["corners"] += 1
                w, = [q for q in left if tuple_equal(q,corner["barycentric"],1.e-14)]
                left.remove(w)
                x,y = point(cur,w),point(old,w)
                px = (720+(x[0]-F(origin[0]))/s,720-(x[1]-F(origin[1]))/s)
                check(tuple_equal(x,corner["current_world_m"],1.e-16) and
                      tuple_equal(y,corner["historical_world_m"],1.e-16) and
                      tuple_equal(px,corner["current_front_xy_px"],1.e-10), "world_or_px")
                depths.append(1000*(y[2]-x[2]))
                norms.append(10**6*sum(t*t for t in sub(x,y)))
            check(not left,"incomplete_polygon")
            for side,tri in (("current",cur),("historical",old)):
                for view in ("front","oblique"):
                    blocked,tied=scenes[side][view].inspect(i,tri,weights,cuts)
                    if blocked or tied:
                        failures.setdefault(side+"."+view,[]).append(dict(
                            target=i,occluders=blocked,ambiguous=tied))
        check(area==F(req["length_mm"])*F(req["half_width_mm"])*2, "coverage")
        for side in scenes:
            for view in scenes[side]:
                good = side+"."+view not in failures
                check((seg["visibility"][side][view]["status"]=="observed")==good, "visibility")
        if not failures:
            check(seg["status"]=="observed" and not seg["reasons"],"unwarranted_unknown")
            bounds=seg["bounds"]
            lo,hi=F(bounds["front_depth_min_mm"]),F(bounds["front_depth_max_mm"])
            check(0 <= min(depths)-lo < 1.e-13 and 0 <= hi-max(depths) < 1.e-13, "depth_bound")
            check(0 <= F(bounds["max_abs_front_depth_mm"])-max(map(abs,depths)) < 1.e-13, "abs_bound")
            check(0 <= F(bounds["max_norm_mm"])**2-max(norms) < 1.e-13,"norm_bound")
        else:
            check(seg["bounds"] is None and seg["status"]=="unknown" and seg["reasons"], "false_positive")
            complete=False
        check(seg["continuous_from_origin"] == complete, "bridged")
        evidence.append(dict(start_mm=seg["start_mm"],area_mm2=float(area),failures=failures))
    return dict(case=obs["case"],seal_sha256=hashlib.sha256(seal.read_bytes()).hexdigest(),
                observed=sum(not row["failures"] for row in evidence),segments=evidence,stats=stats)


if __name__=="__main__":
    root = Path(sys.argv[1])
    for case in sys.argv[2:]:
        target=root/case
        result=audit(target/"SEAL.json")
        with (target/"INDEPENDENT.json").open("x",encoding="utf8") as f:
            json.dump(result,f,indent=2)
        print(case,result["stats"],result["observed"],flush=True)
