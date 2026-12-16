"""New degrees in the *representation*, without a new moving vertex.

Synthetic case only. Split shared sign-changing edges once, leave all introduced
points fixed. This changes evaluated topology. It cannot be silently applied to
an existing asset, nor inferred from the prior scope of the coarse surface.
"""
from pathlib import Path
import json
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
from certificate import Problem, F
from surface import Chart, witness
from independent import score, path_check
from path_bound import line, rational_path
from hinge import solve_hinge
from human_eye_plugin.reference_residual import excess_area_mm2


def control(document):
    core = document["input"]
    p = Problem(core, F(0))
    xyzr = np.array(core["xyzr"])
    free = np.zeros(len(xyzr), dtype=bool)
    free[list(p.free)] = True
    return xyzr, np.array(core["faces"], int), free, p.count


def split(control, cutoff=.5, *, triangulation="forward", margin=1e-5):
    """At most one fixed point per affected (+, -) edge. No T junctions."""
    xyzr, faces, free, count = control
    if not 0 < cutoff <= 1 or not 0 < margin < 1:
        raise ValueError("edge cutoff or margin")
    if triangulation not in {"forward", "alternate", "quality", "short", "large", "small"}:
        raise ValueError("triangulation rule")
    new_xyzr = xyzr.tolist()
    newf, parents, cuts = [], [], {}
    for k, tri in enumerate(faces.tolist()):
        region = [tri]
        for u, v in zip(tri, tri[1:]+tri[:1]):
            i, j = (u, v) if xyzr[u, 3] > 0 else (v, u)
            if not (free[i] and xyzr[i, 3] > 0 > xyzr[j, 3]):
                continue
            if (i, j) not in cuts:
                a, b = xyzr[i, 3], -xyzr[j, 3]
                t = min(cutoff, (a/(a+b))*(1.-margin))
                p = (1.-t)*xyzr[i]+t*xyzr[j]
                if p[3] <= 0:
                    raise ArithmeticError("knot not on the positive side")
                cuts[i, j] = (len(new_xyzr), t)
                new_xyzr.append(p.tolist())
            mid = cuts[i, j][0]
            match = next(row for row in region if u in row and v in row)
            w = next(z for z in match if z not in (u, v))
            region.remove(match)
            region.extend([[u, mid, w], [mid, v, w]])
        if len(region) == 3 and triangulation != "forward":
            # Exactly two original edges were cut. There is one shared corner,
            # a triangle at that corner and a convex quad with two diagonals.
            a = next(u for u in tri if sum((u, v) in cuts or (v, u) in cuts
                                          for v in tri if v != u) == 2)
            i = tri.index(a)
            b, c = tri[(i+1) % 3], tri[(i+2) % 3]
            u = (cuts.get((a, b)) or cuts[(b, a)])[0]
            v = (cuts.get((a, c)) or cuts[(c, a)])[0]
            d1 = [[a, u, v], [u, b, c], [u, c, v]]
            d2 = [[a, u, v], [u, b, v], [b, c, v]]

            def measure(rows, tip, mid):
                if triangulation == "short":
                    x, y = np.asarray(new_xyzr[tip]), np.asarray(new_xyzr[mid])
                    return -np.linalg.norm((x-y)[:3])
                if triangulation in ("large", "small"):
                    return (1 if triangulation == "large" else -1)*new_xyzr[tip][3]
                xyz = np.array([[new_xyzr[j][:3] for j in r] for r in rows[1:]])
                L = np.roll(xyz, -1, axis=1)-xyz
                A = np.linalg.norm(np.cross(L[:, 0], L[:, 1]), axis=1)
                sides = np.linalg.norm(L, axis=2)
                return np.min(A[:, None]/sides/np.roll(sides, 1, axis=1))

            if triangulation == "alternate":
                region = d2 if any(c in row and u in row for row in region) else d1
            else:
                region = d1 if measure(d1, c, u) >= measure(d2, b, v) else d2
        newf.extend(region)
        parents.extend([k]*len(region))
    samples = np.vstack(new_xyzr)
    mask = np.zeros(len(samples), dtype=bool)
    mask[:len(free)] = free
    return (samples, np.array(newf, dtype=int), mask, sum(i < count for i in parents)), cuts, parents


def metric(data, b, *, verify=True):
    x, faces, free, count = data
    z, q = x[:, 2], x[:, 3]
    ch = Chart(x[:, :2], faces, free)
    f = faces[:count]
    v = np.column_stack((ch.xy, z+q))[f]
    area = np.linalg.norm(np.cross(v[:, 1]-v[:, 0], v[:, 2]-v[:, 0]), axis=1)*.5
    gap, harm = witness(ch, q[None], b)
    stats = score(f, area, q, b)
    if max(abs(stats["harm_mm"]-harm), abs(stats["outside_mm"]-gap)) > 1e-9:
        raise ArithmeticError("cross-check")
    obs = path_check(ch, z, b)
    if obs["fixed_moves"]:
        raise ArithmeticError("fixed vertex moved")
    ok, pairs = rational_path(ch.xy, faces, z, z+b) if verify else (None, 0)
    return dict(**stats, **obs, pairs=pairs, verified=ok,
                excess_mm2=excess_area_mm2((q-b)[f], area), area_mm2=float(area.sum()),
                min_area_mm2=float(area.min()), faces=count)


def profiles(data, *, peak=.6, total=16., degrees=8.):
    x, f, free, _ = data
    z, q = x[:, 2], x[:, 3]
    ch = Chart(x[:, :2], f, free, peak=peak, total=total, bend=degrees)
    return dict(scale=line(ch, z, np.where(free, q*38/64, 0.)),
                linear=solve_hinge(ch, z, q[None]))
