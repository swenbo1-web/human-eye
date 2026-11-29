"""Exact current/proposed contact deltas and a single motion bound from a terminal transverse pair."""
from __future__ import annotations

import argparse
from fractions import Fraction
import importlib.util
from itertools import combinations
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter, perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
PYTHON = Path("D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe")
QUALITY = HERE.parent/"m6_refine_001/quality.py"


def sub(a, b):
    return tuple(x-y for x,y in zip(a,b,strict=True))


def det(a,b):
    return a[0]*b[1]-a[1]*b[0]


def positive_area_overlap(a,b):
    def inside(point, triangle):
        tested = [det(sub(triangle[(i+1)%3], v), sub(point,v)) for i,v in enumerate(triangle)]
        return min(tested) >= 0 or max(tested) <= 0

    if any(det(sub(t[1],t[0]),sub(t[2],t[0])) == 0 for t in (a,b)):
        return None
    points = {p for p in a if inside(p,b)} | {q for q in b if inside(q,a)}
    for i,p in enumerate(a):
        u = sub(a[(i+1)%3],p)
        for j,q in enumerate(b):
            v = sub(b[(j+1)%3],q)
            cross = det(u,v)
            if cross:
                t = Fraction(det(sub(q,p),v),cross)
                s = Fraction(det(sub(q,p),u),cross)
                if 0 <= t <= 1 and 0 <= s <= 1:
                    points.add((p[0]+t*u[0],p[1]+t*u[1]))
    if any(det(sub(v,u),sub(w,u)) for u,v,w in combinations(points,3)):
        return sorted(points)
    return None


def affine_height(footprint, ids, values, point):
    u,v,p = sub(footprint[1],footprint[0]),sub(footprint[2],footprint[0]),sub(point,footprint[0])
    du,dv = Fraction(det(p,v),det(u,v)),Fraction(det(u,p),det(u,v))
    a,b,c = [values[i] for i in ids]
    return a + du*(b-a)+dv*(c-a)


def stable_crossing_tail(before, after, a_ids, b_ids, axis):
    keep = [i for i in range(3) if i != axis]
    used = set(a_ids) | set(b_ids)
    if any(any(before[i,k]!=after[i,k] for k in keep) for i in used):
        return None
    a = [tuple(Fraction(float(before[i,k])) for k in keep) for i in a_ids]
    b = [tuple(Fraction(float(before[i,k])) for k in keep) for i in b_ids]
    points = positive_area_overlap(a,b)
    if not points:
        return None
    z0 = {i:Fraction(float(before[i,axis])) for i in used}
    z1 = {i:Fraction(float(after[i,axis])) for i in used}
    lines, knots = [], {Fraction(0),Fraction(1)}
    for point in points:
        first,last = (affine_height(a,a_ids,values,point)-affine_height(b,b_ids,values,point)
                      for values in (z0,z1))
        change = last-first
        lines.append((first,change))
        if change:
            root = -first/change
            if 0 < root < 1:
                knots.add(root)

    def transverse(t):
        z = [a+t*b for a,b in lines]
        return min(z) < 0 < max(z)

    if not transverse(Fraction(1)):
        return None
    grid = sorted(knots)
    tail = Fraction(1)
    for low,high in reversed(list(zip(grid,grid[1:]))):
        if not transverse(high) or not transverse((low+high)/2):
            break
        tail = low
    return tail if tail < 1 else None


def canonical_key(keys):
    return tuple((int(row[0]),tuple(row[1])) for row in keys)


def complete(proof):
    return (proof.get("triangle_key_sets_match") and (proof.get("before") or {}).get("scan_complete")
            and (proof.get("after") or {}).get("scan_complete") and not proof["after_extra_pairs_with_no_before_triangle_key"])


def choose_scale(before, after, proof):
    if not complete(proof) or proof["changed_relations"]:
        return None, {"reason":"exact_endpoint_scope_or_existing_relation_unresolved"}
    if proof["no_new_extra_pairs"] is True:
        return Fraction(1), {"reason":"full_endpoint_zero_new_contact", "terminal_tail_pairs":[]}
    axes = np.flatnonzero(np.any(before["world"] != after["world"],axis=0))
    if len(axes)!=1:
        return None, {"reason":"native_endpoint_motion_not_single_exact_world_axis", "changed_axes":axes.tolist()}
    axis = int(axes[0])
    faces, polygons = after["triangles"], after["polygon_ids"]
    records = []
    current = {canonical_key(key) for key in proof["new_pairs"]}
    for crossing in proof["after"]["intersections"]:
        ids = crossing["pair"]
        key = tuple(sorted((int(polygons[i]),tuple(sorted(int(x) for x in faces[i]))) for i in ids))
        if key not in current:
            continue
        if crossing["relation"]!="transverse_crossing":
            return None, {"reason":"new_contact_not_a_certified_terminal_transverse_pair", "pair":ids}
        a,b = (tuple(int(x) for x in faces[i]) for i in ids)
        tail = stable_crossing_tail(before["world"],after["world"],a,b,axis)
        if tail is None:
            return None, {"reason":"terminal_transverse_tail_unproven_in_normal_cross_section", "pair":ids}
        records.append({"pair":ids, "stable_from_exclusive":str(tail)})
    if not records or len(records)!=len(current):
        return None, {"reason":"terminal_transverse_scope_incomplete"}
    bound = min(Fraction(r["stable_from_exclusive"]) for r in records)
    chosen = max((Fraction(i,8) for i in range(1,8) if Fraction(i,8) < bound),default=None)
    return chosen, {"reason":"one_strictly_lower_eighth" if chosen else "no_positive_eighth_below_exact_bound",
         "terminal_tail_pairs":records, "first_tail":str(bound), "axis":axis}


def exact_worker(request):
    spec = importlib.util.spec_from_file_location("contour_exact_contact_delta",QUALITY)
    core = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(core)
    a,b = [dict(np.load(request[k],allow_pickle=False)) for k in ("before","after")]
    return core.self_intersection_delta(a["world"],b["world"],a["triangles"],b["triangles"],
         np.asarray(request["changed"],dtype=np.int64),a["polygon_ids"],b["polygon_ids"],
         deadline=perf_counter()+24)


def run_scan(work,before,after,changed):
    request = {"before":str(before),"after":str(after),"changed":[int(x) for x in changed]}
    work.mkdir(exist_ok=False)
    raw = (json.dumps(request,allow_nan=False,separators=(",",":"))+"\n").encode()
    (work/"REQUEST.json").write_bytes(raw)
    start = perf_counter_ns()
    with (work/"STDOUT.json").open("xb") as stdout, (work/"STDERR.txt").open("xb") as stderr:
        process = subprocess.Popen([str(PYTHON),"-I","-B",str(Path(__file__).resolve()),"--worker"],
                 stdin=subprocess.PIPE, stdout=stdout, stderr=stderr,
                 creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        status = "closed"
        try:
            process.communicate(raw,timeout=29)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate(timeout=5)
            status = "owned_worker_timeout_reaped"
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
            receipt = {"pid":process.pid,"exit_code":process.returncode, "reaped":process.poll() is not None,
                       "status":status,"complete_ns":perf_counter_ns()-start}
            (work/"PROCESS.json").write_text(json.dumps(receipt),encoding="utf8")
    if process.returncode or status!="closed":
        # A known worker timeout leaves the geometry gate unresolved without producing a proposal.
        if status=="owned_worker_timeout_reaped":
            return None,receipt
        raise RuntimeError("owned_exact_contact_worker_failed")
    return json.loads((work/"STDOUT.json").read_bytes()),receipt


def analytic_controls():
    a = [(0,0,0),(4,0,0),(0,0,4)]
    old = np.array(a+[(0,1,0),(4,1,0),(0,1,4)],dtype=np.float64)
    end = np.array(a+[(0,-1,0),(4,1,0),(0,1,4)],dtype=np.float64)
    ia,ib=(0,1,2),(3,4,5)
    expected=Fraction(1,2)
    assert stable_crossing_tail(old,end,ia,ib,1)==expected
    assert stable_crossing_tail(old,end,ib,ia,1)==expected
    assert stable_crossing_tail(old,end,ia,ib[::-1],1)==expected
    assert max(Fraction(i,8) for i in range(1,8) if Fraction(i,8)<expected)==Fraction(3,8)
    assert stable_crossing_tail(old,old,ia,ib,1) is None
    print('five exact analytic controls passed')


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--worker",action="store_true")
    args=p.parse_args()
    if args.worker:
        print(json.dumps(exact_worker(json.load(sys.stdin)),ensure_ascii=False,allow_nan=False))
    else:
        analytic_controls()
