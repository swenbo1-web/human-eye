"""Frozen synthetic transfer exercise. No actual assets, edits or model calls."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import secrets
import sys
from time import perf_counter

import highspy
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT)]

from baseline import capture, mesh, _study, open_snapshot, Scope, Surface, visible_faces
from human_eye_plugin._strip_geometry import Unproved
from ring import refine, NoRoute
from hinge import Inconclusive
from matched import basis, propose, metric, triangle_quality
from regularity import normal_change, with_normal_guard

FILES = ["TRANSFER.md", "transfer.py", "baseline.py", "surface.py", "hinge.py", "path_bound.py",
         "ring.py", "oriented_hinge.py", "independent.py", "representation.py", "certificate.py", "matched.py",
         "regularity.py", "../m6_reference_surface_114/test_context.py"]
FILES += ["../../human_eye_plugin/"+s+".py" for s in ("_strip_geometry", "reference_snapshot",
           "reference_surface_plan", "reference_residual", "reference_footprint")]
DENSITY = (36, 54)
CHECKS = ("depth", "bounded", "relative", "quality", "shape")


def freeze():
    return {k: sha256((HERE/k).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for k in FILES}


def case(seed, i, n, *, unchanged=False, reverse=False):
    r = np.random.default_rng([seed, i])
    density = np.random.default_rng([seed, i, n])
    base = mesh(subdivisions=n)
    a = base["world"]
    center = r.uniform(-.7, .7, 2)
    angle = r.uniform(-1., 1.)
    L, W = r.uniform(7.5, 10.), r.uniform(5.75, 8.5)
    power = r.uniform(1.4, 3.35)
    strength = r.uniform(.43, 1.19)
    sign = 1 if i % 2 == 0 else -1
    floor = (.004, .012, .020)[i % 3]
    u, v = (a[:, :2]*1000.).T
    u, v = u.copy(), v.copy()
    interior = np.maximum(abs(u), abs(v)) < 39.
    u[interior] += density.uniform(-.09, .09, sum(interior))*80/n
    v[interior] += density.uniform(-.09, .09, sum(interior))*80/n
    a[:, :2] = np.column_stack((u, v))*.001
    slope_x, slope_y = r.uniform(-.085, .085, 2)
    z = slope_x*u+slope_y*v
    family = (i//2) % 4
    z += (.001*u*v, .005*u*u-.0015*v*v, .24*np.sin(.55*u)*np.cos(.35*v),
          .31*np.exp(-((u+3.5)**2+(v-4.)**2)/7.))[family]
    a[:, 2] = z*.001
    f = base["triangles"]
    for k in np.flatnonzero(density.integers(2, size=n*n)):
        j = k+k//n
        h = j+n+1
        f[2*k:2*k+2] = [(j, j+1, h), (j+1, h+1, h)]
    X = (u-center[0])*math.cos(angle)+(v-center[1])*math.sin(angle)
    Y = -(u-center[0])*math.sin(angle)+(v-center[1])*math.cos(angle)
    q = strength*np.maximum(0., 1-(X/L)**2-(Y/W)**2)**power
    rr = np.hypot(u, v)
    q = np.where(rr < 20, np.where(q > .0211, q, -floor), 0.)
    if unchanged:
        q[:] = 0.
    modified = {k: arr.copy() for k, arr in base.items()}
    modified["world"][:, 2] -= sign*q*.001
    if reverse:
        base, modified = modified, base
        sign *= -1
    other = capture(base, source_id="b")
    source = capture(modified)
    current, points = open_snapshot(**source)
    old, _ = open_snapshot(**other)
    scope = Scope(pair_sha256="a"*64, current_sha256=current.source["source"]["sha256"],
                  historical_sha256=old.source["source"]["sha256"],
                  region=tuple(source["region_xyxy_px"]), licensed=tuple(np.flatnonzero(rr < 13.).tolist()),
                  held=(0, n, n*(n+1), (n+1)**2-1), radius_mm=14., peak_mm=.6, total_mm=16., repeat_mm=.021)
    report = {}
    level = _study(current, old, points, scope, scope.region, perf_counter()+30., report)
    moving, ids = report["vertices"], report["affected_faces"]
    # All relevant hinge neighbours, including the fixed exterior.
    outer = np.flatnonzero(np.isin(f, np.unique(f[ids])).sum(axis=1) >= 2)
    subset = ids+sorted(set(outer)-set(ids))
    vi, local = np.unique(f[subset].ravel(), return_inverse=True)
    x = current.world[vi]*1000.
    x[:, 2] *= sign
    residual = sign*old.world[vi, 2]*1000.-x[:, 2]
    free = np.isin(vi, moving)
    data = (np.column_stack((x, residual)), local.reshape(-1, 3), free, len(ids))
    original = np.where(free, residual*level["fraction"], 0.)
    meta = dict(current=current, vi=vi, ids=ids, sign=sign, level=level)
    return data, original, meta


def stats(data, b):
    return dict(**metric(data, b), normal=normal_change(data, b), quality_before=triangle_quality(data),
                digest=sha256(b.astype("<f8").tobytes()).hexdigest())


def inward(record):
    def floor(k, digits):
        return math.floor(record[k]*(10**digits))/(10**digits)
    return dict(peak=floor("peak_mm", 5), total=floor("total_mm", 3),
                degrees=floor("added_deg", 3), turn=floor("rotation_deg", 3))


def replay(data, lift, meta):
    current = meta["current"]
    x, f, _, count = data
    vi = meta["vi"]
    idx = np.r_[vi, len(current.world)+np.arange(len(x)-len(vi))]
    faces = np.vstack((idx[f[:count]], np.delete(current.faces, meta["ids"], axis=0)))
    world = np.vstack((current.world, x[len(vi):, :3]*.001))
    world[idx, 2] = meta["sign"]*(x[:, 2]+lift)*.001
    # A camera-only recomputation. Do not issue a registration for a changed mesh.
    trial = Surface(dict(world=world, triangles=faces, material_slots=np.zeros(len(faces), int)),
                    dict(units_m=1., views=current.source["views"]), current.cameras)
    return visible_faces(trial, list(range(count)), perf_counter()+30.)


def arm(data, meta, old, name):
    tic = perf_counter()
    try:
        if name in ("C", "D"):
            data, _, _, layout = refine(data, min_angle_deg=15, steps=32)
        else:
            layout = None
        d = basis(data, oriented=True, **inward(old))
        if name != "D":
            d = with_normal_guard(d, divisions=20, reserve=.00002)
        b = propose(d)
        if not b.any():
            raise Inconclusive("zero displacement")
        solver_time = perf_counter()-tic
        result = stats(data, b)
        result.update(layout=layout, solver_s=solver_time)
        if abs(result["area_mm2"]-old["area_mm2"]) > 1e-8:
            raise ArithmeticError("material area drift")
        result["visible"] = replay(data, b, meta)
        result.update(grades=grade(result, old), status="checked", elapsed_s=perf_counter()-tic)
        return result
    except (Inconclusive, NoRoute, Unproved, ValueError, ArithmeticError) as e:
        return dict(status="refused", why=type(e).__name__+" "+str(e), elapsed_s=perf_counter()-tic)


def grade(out, old):
    shape = out["normal"]
    depth = max(out["harm_mm"], out["outside_mm"]) <= 1e-9
    bounded = (depth and out["verified"] and out["moved"] > 0 and not out["fixed_moves"]
               and min(out["quality_before"]["min_angle_deg"],
                       shape["final_shape"]["min_angle_deg"]) >= 15.-1e-7
               and all(out[k] <= old[k]+1e-9 for k in ("peak_mm", "total_mm"))
               and all(out[k] <= old[k]+1e-7 for k in ("added_deg", "rotation_deg")))
    relative = bounded and shape["max_regression_deg"] <= 1e-7
    quality = relative and all(out[k] <= old[k]+1e-9 for k in ("rms_mm", "mae_mm", "excess_mm2"))
    complete = quality and all(shape["residual"][k] <= old["normal"]["residual"][k]+1e-7
                               for k in ("peak_deg", "rms_deg"))
    # Avoid numpy scalars in the durable record.
    return dict(zip(CHECKS, map(bool, [depth, bounded, relative, quality, complete])))


def measure(seed, index, density, unchanged, reverse=False):
    tic = perf_counter()
    record = dict(index=index, density=density, unchanged=unchanged, reverse=reverse)
    try:
        data, b, meta = case(seed, index, density, unchanged=unchanged, reverse=reverse)
        old = stats(data, b)
        level = meta["level"]
        if max(abs(level["after_rms_mm"]-old["rms_mm"]),
               abs(level["reference_residual"]["remaining_excess_mm2"]-old["excess_mm2"])) > 1e-8:
            raise ArithmeticError("actual reference discrepancy")
        old.update(fraction=level["fraction"], elapsed_s=perf_counter()-tic)
    except (Unproved, ArithmeticError, ValueError) as err:
        record.update(status="no_base", why=type(err).__name__+" "+str(err), elapsed_s=perf_counter()-tic)
        return record
    record.update(A=old, status="base")
    for name in "BCD":
        record[name] = arm(data, meta, old, name)
    record.update(elapsed_s=perf_counter()-tic)
    return record


def summarize(rows):
    controls = [r for r in rows if r["unchanged"]]
    tests = [r for r in rows if not r["unchanged"]]
    base = [r for r in tests if r["status"] == "base"]
    report = dict(grids=len(tests), base=len(base),
                  base_rejections=Counter(r["why"] for r in tests if r["status"] != "base"),
                  base_harms=sum(r["A"]["harm_mm"] > 1e-9 for r in base),
                  max_harm_mm=max((r["A"]["harm_mm"] for r in base), default=None),
                  unchanged=len(controls), unchanged_no_base=[r.get("why") for r in controls])
    for name in "BCD":
        checked = [r for r in base if r[name]["status"] == "checked"]
        good = {k: [r for r in checked if r[name]["grades"][k]] for k in CHECKS}
        double = {k: sorted(i for i, ct in Counter(r["index"] for r in s).items() if ct == 2)
                  for k, s in good.items()}
        report[name] = dict(checked=len(checked), grades={k: len(s) for k, s in good.items()},
                            both=double, refusals=Counter(r[name]["why"] for r in base
                                                        if r[name]["status"] != "checked"),
                            rms_over_repeat=[(r["index"], r["density"]) for r in good["quality"]
                                             if r["A"]["rms_mm"]-r[name]["rms_mm"] > .021])
    return report


def run(folder, pilot=False, repeat=None):
    folder.mkdir(parents=True, exist_ok=False)
    lock = dict(method=freeze(), pilot=pilot, numpy=np.__version__,
                highs=highspy.Highs().version(), python=sys.version.split()[0])
    if repeat is not None:
        prev = json.loads(repeat.read_bytes())
        if prev["method"] != lock["method"] or pilot != prev["pilot"]:
            raise ValueError("source or phase mismatch")
        seed = prev["seed"]
    else:
        seed = 250513 if pilot else secrets.randbits(32)
    lock["seed"] = seed
    (folder/"LOCK.json").write_text(json.dumps(lock, sort_keys=True, indent=2), encoding="ascii")
    items = [(i, n, False, rev) for rev in (False, True)
             for i in range(1 if pilot else 24) for n in DENSITY]
    items += [(24+j, n, True, False) for j in range(1 if pilot else 2) for n in DENSITY]
    rows = []
    with (folder/"ALL.jsonl").open("x", encoding="ascii", newline="\n") as stream:
        for index, n, unchanged, rev in items:
            row = measure(seed, index, n, unchanged, rev)
            stream.write(json.dumps(row, sort_keys=True, allow_nan=False)+"\n")
            stream.flush()
            rows.append(row)
            print(index, n, row["status"], round(row["elapsed_s"], 3), flush=True)
    summary = {name: summarize([r for r in rows if r["reverse"] == rev])
               for name, rev in (("main", False), ("reverse", True))}
    (folder/"SUMMARY.json").write_text(json.dumps(summary, sort_keys=True, indent=2), encoding="ascii")
    print(json.dumps(summary))


if __name__ == "__main__":
    cmd = argparse.ArgumentParser()
    cmd.add_argument("new_directory", type=Path)
    cmd.add_argument("--pilot", action="store_true")
    cmd.add_argument("--repeat", type=Path)
    args = cmd.parse_args()
    run(args.new_directory.resolve(), args.pilot, args.repeat)
