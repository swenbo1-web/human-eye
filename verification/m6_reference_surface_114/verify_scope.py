"""Independent, read-only audit of the seen development pair. No plugin import."""
from collections import Counter, defaultdict
from fractions import Fraction as F
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json
import math
import sys
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"m4_m6_reference_observation_112"))
import verify as geom

TRI = [(1, 0, 0), (0, 1, 0), (-1, -1, 1)]
WEIGHTS = [tuple(F(i == j) for i in range(3)) for j in range(3)]


def read(p):
    return json.loads(p.read_bytes())


def load(p, h):
    data = p.read_bytes()
    geom.check(sha256(data).hexdigest() == h, "changed development source")
    return data


def close(a, b, tol=1e-8):
    if abs(a-b) > tol or not (math.isfinite(a) and math.isfinite(b)):
        raise ValueError(f"mismatch {a} {b}")


def over(depths, epsilon):
    """Fraction of a linearly interpolated triangle outside a signed slab."""
    def high(triple):
        a,b,c = sorted(triple)
        if c <= epsilon:
            return 0.
        if a >= epsilon:
            return 1.
        if b <= epsilon:
            return (c-epsilon)**2/((c-a)*(c-b))
        return 1. - (epsilon-a)**2/((c-a)*(b-a))
    return high(depths) + high(-depths)


def face_data(world, tri):
    p, q, r = (world[tri]*1e3).transpose(1,0,2)
    normals = np.cross(q-p,r-p)
    lengths = np.sqrt((normals*normals).sum(axis=1))
    geom.check(min(lengths)>0, "zero-area face")
    return normals/lengths[:,None], lengths*.5


def metric(old, world, tri, ids):
    n0, all_area = face_data(old, tri[ids])
    n1, _ = face_data(world, tri[ids])
    d = 1e3*(old[tri[ids],2]-world[tri[ids],2])
    # The three midpoint rule integrates quadratic polynomials exactly.
    samples = (d + d[:,[1,2,0]])*.5
    rms = np.sqrt(np.average((samples**2).mean(axis=1), weights=all_area))
    high = lambda limit: math.fsum(a*over(t,limit) for a,t in zip(all_area,d))
    diff = np.degrees(np.arccos(np.clip((n0*n1).sum(axis=1),-1,1)))
    return dict(faces=len(ids), area_mm2=sum(all_area), rms_mm=rms, max_mm=abs(d).max(),
                beyond_105um_mm2=high(.105), beyond_21um_mm2=high(.021),
                face_angle_rms_deg=np.sqrt(np.average(diff**2,weights=all_area)))


def project(xyz, tri, view, scope, touched, moving):
    m = view["world_camera"]
    geom.check(np.array_equal(np.array(m)[:3,:3], np.eye(3)) and view["crop"] is None, "projection")
    n, h = view["full_resolution"]
    geom.check(n == h, "square")
    mm = F(view["scale"])*1000/n
    def px(i):
        u,v,_ = map(F,xyz[i])
        return (F(n,2)+(u-F(m[0][3]))*1000/mm,F(n,2)-(v-F(m[1][3]))*1000/mm)
    a,b,c,d = scope["region"]
    out = [i for i in moving if not (a<=px(i)[0]<c and b<=px(i)[1]<d)]
    parts, full, total, outside = [], [], F(0), F(0)
    for t in touched:
        p = [px(i) for i in tri[t]]
        area = geom.absolute_area(p)*mm**2
        bounds = [[x-a,c-x,y-b,d-y] for x,y in p]
        domain = TRI+[geom.linear(v) for v in zip(*bounds)]
        clipped = geom.points(domain)
        inside = 2*geom.absolute_area(clipped) if len(clipped) >= 3 else F(0)
        excess = area*(1-inside)
        geom.check(0 <= excess <= area, "box overlap")
        if excess:
            parts.append(t)
        if inside == 0:
            full.append(t)
        total += area
        outside += excess
    return dict(outside_vertices=out,extended_faces=parts,fully_outside=full,
                projected_mm2=float(total),outside_mm2=float(outside),fraction_outside=float(outside/total))


def trace(tri, xyz, old, scope, study, direction=1):
    # Determine the active vertices from the approved limits, not the proposed list.
    change = 1000*(old-xyz)
    geom.check(not np.any(change[:,:2]), "nonaxial")
    ids = [p for p in scope["licensed"] if abs(change[p,2])>scope["repeat_mm"]]
    geom.check(not set(scope["held"]) & set(ids), "protected")
    geom.check(direction in (-1,1) and min(direction*change[ids,2])>0, "unexpected sign")
    touched = np.flatnonzero(np.isin(tri,ids).any(axis=1)).tolist()
    report = study["report"]
    geom.check(ids == report["vertices"] and touched == report["affected_faces"], "extent")
    edges = defaultdict(list)
    for i,(a,b,c) in enumerate(tri.tolist()):
        for x,y in ((a,b),(b,c),(c,a)):
            edges[tuple(sorted((x,y)))].append(i)
    active = set(touched)
    near = {e:q for e,q in edges.items() if active.intersection(q)}
    geom.check(all(len(q)==2 for q in near.values()), "missing adjacent face")
    ring = {k for k,v in near.items() if not set(v).issubset(active)}
    cycle = report["fixed_boundary"]
    geom.check(len(cycle)==len(set(cycle))==len(ring)
               and not set(cycle).intersection(ids)
               and ring == {tuple(sorted(p)) for p in zip(cycle,cycle[1:]+cycle[:1])}, "boundary")
    close(sum(np.linalg.norm(xyz[a]-xyz[b])*1000 for a,b in ring),report["boundary_mm"])
    close(max(abs(change[cycle,2])),report["max_boundary_change_mm"])
    return ids,touched,np.array(list(near.values()))


def visible(world, tri, cams, touched):
    """Use the independent 112 half-space verifier, including competing faces."""
    stats = Counter()
    arrays = dict(world=world,triangles=tri)
    geom.check(len(cams)==2, "views")
    for camera in cams:
        m = np.array(camera["world_camera"])
        d = -(world-m[:3,3])@m[:3,2]
        geom.check(camera["clip"][0] < min(d) and max(d)<camera["clip"][1], "clipped")
        scene = geom.Scene(arrays,camera,stats)
        for i in touched:
            hidden, other = scene.inspect(i,geom.triplet(arrays,i),WEIGHTS,TRI)
            geom.check(not hidden and not other, "other first layer")
    return dict(stats)


def angles(world, tri, edges):
    n, _ = face_data(world,tri)
    a,b = n[edges.T]
    return np.degrees(np.arccos(np.clip((a*b).sum(axis=1),-1,1)))


def audit(parent, replay, pair, score, cold):
    begin = time.perf_counter()
    config = geom.doc(read(parent/"PLAN_LOCK.json")["plans"]["profile"])
    home = parent/"profile/workspace"
    scope = config["reference"]["scope"]
    data = json.loads(load(pair,scope["pair_sha256"]))["cases"]["registered"]["sources"]
    current, past = data["current"],data["historical"]
    def mesh(item):
        with np.load(BytesIO(geom.read(item["native"])),allow_pickle=False) as m:
            return m["world"], m["triangles"]
    base, tri = mesh(current)
    old, oldtri = mesh(past)
    geom.check(np.array_equal(tri,oldtri), "wrong topology")
    profile = read(home/"PROFILE.json")
    live = read(home/"m4_actual/LIVE.json")
    cameras = []
    for role in ("front","oblique"):
        view = current["views"][role]
        camera, = [c for c in live["binding"]["cameras"] if
                   c["world_camera"] == view["world_camera"] == past["views"][role]["world_camera"]
                   and c["scale"] == view["scale"] == past["views"][role]["scale"]]
        cameras.append(camera)
    study = read(home/"STUDY.json")
    points = [r["point"] for r in profile["profile"]["stations"]]
    report = study["report"]
    for p,row in zip(points,report["stations"],strict=True):
        verts = tri[p["triangle"]]
        geom.check(p["triangle"] == row["triangle"] and list(verts)==p["ordered_vertices"]
                   and len(set(verts).intersection(scope["licensed"])) == row["matched_corners"], "corner")
        raw = np.array(p["barycentric"]) @ (old[verts,2]-base[verts,2])*1000
        close(raw,row["current_minus_old_mm"])
    ids, affected, edges = trace(tri,base,old,scope,study)
    projected = project(base,tri,current["views"]["front"],scope,affected,ids)
    for k in ("outside_vertices","extended_faces"):
        geom.check(projected[k]==report[k], k)
    for k in ("projected_mm2","outside_mm2"):
        close(projected[k],report[k])
    s = json.loads(load(score,"f535f801a7dcf703056354072db3d71b61849d5e6d4dc0028882f0dca77c1c33"))
    saved = load(cold,"e2308e8b9fc44a9e549e6fea77a58e64d4739b0ec961ffe138e23695a4d524e4")
    with np.load(BytesIO(saved),allow_pickle=False) as file:
        old_112 = file["xyz"]
        geom.check(np.array_equal(tri,file["faces"]) and np.array_equal(base,file["off"]), "112 source")
    original = s["domains"]["fixed_067"]
    omitted = {6819} | {p["triangle"] for p in points}
    domains = dict(affected=affected, fixed=original["ids"],
                   without_probe_faces=sorted(set(original["ids"])-omitted))
    reg = read(replay)
    close(s["travel_mm"],reg["limit_mm"])
    geom.check(reg["profile_sha256"]==sha256((home/"PROFILE.json").read_bytes()).hexdigest(),"wrong profile")
    estimates = dict(full=study,budget=reg["results"]["budget"]["result"])
    start_angles = angles(base,tri,edges)
    start_normals = face_data(base,tri)[0]
    rows = {}
    for name in ("current","historical","saved112","budget","full"):
        if name in estimates:
            result = estimates[name]
            p = result["candidate"]
            geom.check(result["report"]["vertices"] == ids and result["report"]["affected_faces"]==affected,
                       "different proposal")
            limit = s["travel_mm"] if name=="budget" else scope["total_mm"]
            required = abs(base[ids,2]-old[ids,2])*1000
            step = math.floor(64*min(1,limit/math.fsum(required),scope["peak_mm"]/max(required)))
            geom.check(step == p["numerator"] and step/64 == p["fraction"], "dose")
            world = base.copy()
            world[ids] += (old[ids]-base[ids])*(step/64)
        else:
            world = dict(current=base,historical=old,saved112=old_112)[name]
        displacement = np.linalg.norm((world-base)*1e3,axis=1)
        turn = angles(world,tri,edges)-start_angles
        n, _ = face_data(world,tri)
        geom.check(np.all((start_normals[affected]*n[affected]).sum(axis=1)>0), "normal reversal")
        row = dict(moved=int((displacement>0).sum()),peak_mm=max(displacement),total_mm=sum(displacement),
                   bend_deg=max(turn), scores={k:metric(old,world,tri,v) for k,v in domains.items()},
                   proof=visible(world,tri,cameras,affected))
        rows[name] = row
        if name in estimates:
            geom.check(row["bend_deg"]<=8 and set(edges[int(np.argmax(turn))])==set(p["edge_faces"]), "bend")
            close(row["bend_deg"],p["max_added_bend_deg"])
            close(row["total_mm"],p["total_mm"])
            close(row["peak_mm"],p["peak_mm"])
            close(row["scores"]["affected"]["rms_mm"],p["after_rms_mm"])
            close(row["scores"]["affected"]["max_mm"],p["max_remaining_mm"])
        if name in ("current","saved112"):
            published = original["states"]["before" if name=="current" else "trial"]
            close(row["scores"]["fixed"]["rms_mm"],published["RMS_mm"])
            close(row["scores"]["fixed"]["beyond_105um_mm2"],published["area_above_105um_mm2"])
    close(rows["saved112"]["total_mm"],s["travel_mm"])
    close(rows["current"]["scores"]["affected"]["rms_mm"],report["before_rms_mm"])
    return dict(label="seen_development_only",proposals="mathematical_only",writes=0,results=rows,
                box=projected, omitted_faces=sorted(omitted),seconds=time.perf_counter()-begin)


if __name__ == "__main__":
    report = audit(*[Path(i) for i in sys.argv[1:6]])
    with Path(sys.argv[6]).open("x", encoding="ascii") as out:
        json.dump(report, out, indent=2, allow_nan=False)
    print(json.dumps({k:[v["scores"]["fixed"]["rms_mm"],v["scores"]["fixed"]["beyond_105um_mm2"]]
                      for k,v in report["results"].items()}))
