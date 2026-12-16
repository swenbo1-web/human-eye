"""Independent scores for actual stored material coordinates, in integer units.

Uses complete triangles. A counterexample uses one declared target, with
a single consistent residual per vertex. It may use zero perturbation.
A conservative flag is not automatically a realized error.
"""
from fractions import Fraction as F
from math import sqrt
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from integer_surface import GridCheck, need
import breakpoints as ev


def positive3(a, b, c):
    """3 times mean positive part. Order the corners, then clip."""
    a, b, c = sorted((a, b, c))
    if c <= 0:
        return F(0)
    if a >= 0:
        return F(a+b+c)
    if b <= 0:
        # Positive subtriangle has mean c/3.
        return c*F(c, c-a)*F(c, c-b)
    # The negative part has one corner.
    return a+b+c-a*F(-a, b-a)*F(-a, c-a)


def metrics(g, t, motion):
    """Exact integrated first/second moments, not vertex-only metrics."""
    a = m = F(0)
    for tri, area in zip(g.faces, g.area, strict=True):
        x, y, z = (t[i]-motion[i] for i in tri)
        a += area*(positive3(x, y, z)+positive3(-x, -y, -z))
        m += area*(x*x+y*y+z*z+(x+y+z)**2)
    return a/(3*g.total*g.unit), m/(12*g.total*g.unit**2)


def mass_difference(g, b, c):
    # Midpoint rule exact for the squared error. Coefficient of the
    # difference in motion at a corner sums over two incident edges.
    m = [0]*g.n
    for f, area in zip(g.faces, g.area, strict=True):
        u, v, w = f
        for i, j in ((u, v), (v, w), (w, u)):
            s = area*(b[i]+b[j]-c[i]-c[j])
            m[i] += s
            m[j] += s
    return m


def rms_witness(g, b, c):
    m = mass_difference(g, b, c)
    index = min(range(len(g.r)), key=lambda k: sum(x*y for x, y in zip(g.r[k], m)))
    resid = [x-g.e*((d > 0)-(d < 0)) for x, d in zip(g.r[index], m)]
    return index, resid


def trial(g, b_mm, c_mm):
    """Compare two separate real readbacks at the same weight."""
    b, c = [[g.ticks(x) for x in seq] for seq in (b_mm, c_mm)]
    k, extremal = rms_witness(g, b, c)
    record = dict(nominal_worse=False)
    for tag, residual in (("nominal", g.r[k]), ("adverse", extremal)):
        ab, qb = metrics(g, residual, b)
        ac, qc = metrics(g, residual, c)
        if tag == "adverse":
            need((qb-qc)*12*g.total*g.unit**2 == g.second(b, c))
        if tag == "nominal":
            record["nominal_worse"] = qb > qc
        # The signs above are exact. Avoid subtracting nearly equal roots.
        change = float(qb-qc)/(sqrt(qb)+sqrt(qc)) if qb != qc else 0.
        record[tag] = dict(target=k, delta_mae_mm=float(ab-ac),
                           delta_mse_mm2=float(qb-qc), delta_rms_mm=change,
                           reference_rms_mm=sqrt(qc), reference_mae_mm=float(ac))
    return record


def replay(ex):
    """Read a portable numeric witness. Does not issue commands or permissions."""
    need(ex["schema"] == "research.slider_witness.1")
    g = GridCheck(ex["xy"], ex["faces"], ex["free"], ex["residuals_mm"])
    z = [v/ev.UNITS for v in ex["basis"]]
    b, c = [[(v-u)*1000./ev.UNITS for v, u in zip(seq, ex["basis"], strict=True)]
            for seq in (ex["full_answer"], ex["full_common"])]
    selected = ex["selected"]
    out = ev.complete(g, z, b, c, selected)
    need(out["check_sha256"] == ex["partition"])
    streams = [ev.encoded(g, z, x) for x in (b, c)]
    actual = {}
    for code, pair in ex["readbacks"].items():
        t = int(code)
        motion = [[(x-v)*1000./ev.UNITS for x, v in zip(vals, ex["basis"], strict=True)] for vals in pair]
        for m, seq in zip(motion, streams, strict=True):
            need(m == ev.displacement(seq, t))
        flags = g.check(motion[0], selected, motion[1])
        row = trial(g, *motion)
        need(("wrong_rms" in flags) == (row["adverse"]["delta_mse_mm2"] > 0))
        actual[t] = dict(weight=ev.weight(t), flags=flags, **row)
    need(any(x["nominal_worse"] for x in actual.values()))
    need(any(not x["flags"] and x["weight"] == 1 for x in actual.values()))
    return dict(label=ex["label"], failed_ranges=out["failed_ranges"],
                certified_from=ev.weight(1+out["failed_ranges"][-1][1]), actual=actual)
