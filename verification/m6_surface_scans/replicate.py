"""Independent check from native arrays. No reliance on chart, raster or polygon crop."""
from collections import Counter
from fractions import Fraction as F
from itertools import combinations
from math import dist, fsum
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import loaded,read,save,verify,pin,need,ensure_isolated

TAU = F(.021)


def mesh(item):
    f = verify(item["current"]["native"])
    with np.load(f,allow_pickle=False) as z:
        return {k:z[k] for k in z.files}


def cross(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])


def hull_area(points):
    def side(rows):
        chain = []
        for p in rows:
            while len(chain)>=2 and cross(chain[-2],chain[-1],p)<=0:
                chain.pop()
            chain.append(p)
        return chain[:-1]
    ordered = sorted(set((p[0],p[1]) for p in points))
    poly = side(ordered)+side(reversed(ordered))
    return abs(sum(cross((0,0),a,poly[i-1]) for i,a in enumerate(poly)))/F(2)


def possible(poly, x,y,h):
    """Vertices of {a,b,1-a-b>=0, xlo<=X<=xhi, ylo<=Y<=yhi} by tight pairs."""
    a,b,c = poly
    limits = [(1,0,0),(0,1,0),(-1,-1,-1)]
    for d,centre in enumerate((x,y)):
        u,v = a[d]-c[d], b[d]-c[d]
        limits.extend(((u,v,centre-h-c[d]),(-u,-v,c[d]-centre-h)))
    seen = set()
    for (i,j,k),(p,q,r) in combinations(limits,2):
        det = i*q-j*p
        if not det:
            continue
        s = F(k*q-j*r,det)
        t = F(i*r-p*k,det)
        if s<0 or t<0 or s+t>1 or (s,t) in seen:
            continue
        seen.add((s,t))
        if all(i*s+j*t>=k for i,j,k in limits[3:]):
            yield (s,t,1-s-t),tuple(l*s+m*t+n*(1-s-t) for l,m,n in zip(a,b,c))


class Direct:
    def __init__(self,reg,studies,other):
        entries = [loaded(reg["current"][s]) for s in ("current","base",other)]
        origin,base,peer = [mesh(item) for item in entries]
        for one in (base,peer):
            need(all(np.array_equal(one[k],origin[k]) for k in origin if k!="world"))
            need(np.array_equal(one["world"][:,:2],origin["world"][:,:2]))
        need(all(item["current"]["views"]["front"]["world_camera"] ==
                 [[1.,0,0,0],[0,1.,0,0],[0,0,1.,.25],[0,0,0,1.]] for item in entries))
        scale = F(entries[0]["current"]["views"]["front"]["scale"])
        current = origin["world"]
        self.mm_per_px = scale*1000/640
        self.world = (current,base["world"],peer["world"])
        self.triangles = origin["triangles"]
        self.views = entries[0]["current"]["views"]
        changes,weights,masks = [],[],[]
        for lab,reference in zip(("base",other),(base,peer)):
            st = studies[lab]
            need(st["status"]=="bounded_estimate")
            k = F(st["candidate"]["numerator"],64)
            need(k==F(st["candidate"]["fraction"]))
            mask = set(st["report"]["vertices"])
            faces = set(st["report"]["affected_faces"])
            all_faces = set(np.flatnonzero(np.isin(self.triangles,list(mask)).any(axis=1)).tolist())
            need(faces==all_faces)
            changes.append(faces)
            weights.append(k)
            masks.append(mask)
        need(changes[0]==changes[1])
        self.k,self.mask = weights,masks
        self.faces = {f:tuple(int(i) for i in self.triangles[f]) for f in sorted(changes[0])}
        self.edges = Counter(tuple(sorted(a)) for t in self.faces.values() for a in combinations(t,2))
        self.points = {}
        for i in {j for t in self.faces.values() for j in t}:
            wx,wy,wz = (F(float(x))*1000 for x in current[i])
            du,dv = [(wz-F(float(self.world[j+1][i,2]))*1000)*weights[j] if i in masks[j] else F(0)
                     for j in range(2)]
            self.points[i] = (320+wx/self.mm_per_px,320-wy/self.mm_per_px,du,dv)
        self.cache = {}

    def local_values(self,mark):
        t = self.faces[mark["face"]]
        weights = tuple(map(F,mark["encoded_weights"]))
        need(tuple(mark["ordered_vertices"])==t and sum(weights)==1 and min(weights)>=F(1,8))
        pos = tuple(sum(a*b for a,b in zip(weights,vals)) for vals in zip(*(self.points[j] for j in t)))
        for given,want in zip(mark["xy"]+mark["fields_mm"],pos):
            need(abs(F(given)-want)<F(1,10**10))
        need(abs(float(pos[2]-pos[3])-mark["difference_mm"])<1e-12)
        return pos

    def interval(self,x,y,h,sg):
        key = x,y,h,sg
        if key in self.cache:
            return self.cache[key]
        area,contact,pts = F(0), False, []
        for t in self.faces.values():
            poly = [self.points[i] for i in t]
            if any(min(p[axis] for p in poly)>c+h or max(p[axis] for p in poly)<c-h
                   for axis,c in enumerate((x,y))):
                continue
            row = []
            for w,v in possible(poly,x,y,h):
                for k,c in enumerate(w):
                    if c==0 and self.edges[tuple(sorted(set(t)-{t[k]}))]==1:
                        contact = True
                row.append(v)
            if row:
                area += hull_area(row)
                pts.extend(row)
        if not contact:
            need(area==4*h*h and len(pts)>0, "coverage")
        gap = dict(common=min(sg*(a-b) for _,_,a,b in pts),
                   independent=min(sg*a for _,_,a,b in pts)-max(sg*b for _,_,a,b in pts))
        self.cache[key] = area,contact,gap
        return self.cache[key]

    def confirm(self,mark):
        x,y,a,b = self.local_values(mark)
        sg = 1 if a>b else -1
        for kind,item in mark["radii"].items():
            r = item["half_width_px"]
            radius = F(0) if r is None else F(r)
            for d,name in [(radius,"current"),(F(0) if r is None else radius+F(1,2),"next_step")]:
                area,bound,gap = self.interval(x,y,d,sg)
                row = item[name]
                need(row["valid"]==(not bound and gap[kind]>TAU)==(r is not None and name=="current"))
                need(("worst_exact_mm" in row)==(not bound))
                if not bound:
                    need(F(row["worst_exact_mm"])==gap[kind] and F(row["pixel_area"])==area)
        return True

    def extra(self):
        signs = {s:[] for s in (-1,1)}
        changed_area = 0.
        for f,t in self.faces.items():
            d = [self.points[i][2]-self.points[i][3] for i in t]
            a,b,c = self.world[0][list(t)]
            area = np.linalg.norm(np.cross(b-a,c-a))*5e5
            if any(d):
                changed_area += area
            for sg in signs:
                # Inline triangle with barycentric domain. Clip ONE signed threshold.
                keep = []
                for j,v in enumerate(d):
                    q,p = sg*v-TAU,sg*d[j-1]-TAU
                    if q>=0:
                        keep.append(((F(1 if j==0 else 0)),F(1 if j==1 else 0)))
                    if q*p<0:
                        alpha = -p/(q-p)
                        keep.append(tuple((1-alpha)*int((j-1)%3==k)+alpha*int(j==k) for k in (0,1)))
                signs[sg].append(float(area*(2*hull_area(keep))) if any(sg*v>TAU for v in d) else 0.)
        pos,neg = (fsum(signs[s]) for s in (1,-1))
        return dict(positive_mm2=pos,negative_mm2=neg,area_with_any_change_mm2=float(changed_area),
                    peak_vertex_mm=float(max(abs(a-b) for _,_,a,b in self.points.values())))


def check(root, record):
    entry = loaded(record)
    launch = loaded(entry["measurement"])
    if not launch.get("plans"):
        return dict(verified={},issues=launch.get("exception"))
    reg = loaded(launch["plans"])
    studies = {k:loaded(p) for k,p in entry["study"].items()}
    results = {}
    for lab,p in entry["pairs"].items():
        status = p["prior"]["status"]
        if status=="unknown":
            need(not p["issued"] and not p["prior"]["effect"])
            continue
        item = Direct(reg,studies,lab)
        effect = p["prior"]["effect"]
        stats = item.extra()
        need(abs(stats["area_with_any_change_mm2"]-effect["changed_area_mm2"])<1e-8 and
             abs(stats["positive_mm2"]+stats["negative_mm2"]-effect["above_scale_mm2"])<1e-8)
        need((status=="same_local_estimate")==all(a==b for x,y,a,b in item.points.values()))
        details = dict(stats, numerators=[int(q*64) for q in item.k])
        if p["issued"]:
            marks = p["window"]["centres"]
            for name,mark in marks.items():
                item.confirm(mark)
            details["unique_box_checks"] = len(item.cache)
            details["markers"] = len(marks)
            side = {}
            profile = read(root/"base/workspace/PROFILE.json")["profile"]
            for station_id,station in enumerate(profile["stations"]):
                point = station["point"]
                f = point["triangle"]
                if f in item.faces:
                    side[str(station_id)] = sum(w*(item.points[i][2]-item.points[i][3])
                                for w,i in zip(point["barycentric"],item.faces[f]))
            details["available_stations"] = len(side)
            details["strongest_available_station_mm"] = max(map(abs,side.values()), default=None)
        results[lab] = details
    return dict(verified=results, unobserved=False)


def audit(tablefile,dest):
    table = loaded(tablefile)
    dest.mkdir()
    original = verify(table["index"]["lock"]).parent
    checks = {}
    for key,row in table["issued"].items():
        checks[key] = check(original/key,row)
    print(save(dest/"AUDIT.json",dict(table=tablefile,checks=checks)))


if __name__=="__main__":
    ensure_isolated()
    audit(pin(Path(sys.argv[1])),Path(sys.argv[2]))
