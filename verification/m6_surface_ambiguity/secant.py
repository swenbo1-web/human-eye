"""A local impossibility test on a material triangle, independent of the solver.

A subdivision has to preserve the graph coordinates, the selected fixed
vertices and the original affine target on each parent. It may introduce
any finite number of new degrees of freedom. This is a necessary test only.
All pass/fail comparisons are rational. Angles in degrees are for display.
"""
from fractions import Fraction as F
from hashlib import sha256
from itertools import combinations
from math import asin, degrees, isqrt, sqrt
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from audit import normal
from certificate import INPUT_SHA256, dot, minus, need

EPS = F(1, 10**9)  # mm, used only for a separate numerical comparison
TO_DEG_EPS = F(2, 10**9)  # generous radians above 1e-7 degrees


def interpolate(a, b, t):
    return tuple(x+t*(y-x) for x, y in zip(a, b))


def zero_line(xyz, r, tri):
    pts = [xyz[i] for i in tri if r[i] == 0]
    for i, j in combinations(tri, 2):
        if r[i]*r[j] < 0:
            pts.append(interpolate(xyz[i], xyz[j], -r[i]/(r[j]-r[i])))
    return pts


def secants(xyz, r, tri, fixed):
    """Fixed corner to either end or nearest point on the target intersection."""
    pts = zero_line(xyz, r, tri)
    if not pts or len(pts) > 2:
        return
    for j in tri:
        if j not in fixed or r[j] == 0:
            continue
        a = minus(pts[0], xyz[j])
        yield j, a
        if len(pts) == 2:
            b = minus(pts[1], xyz[j])
            yield j, b
            d = minus(b, a)
            t = -dot(a, d)/dot(d, d)
            if 0 < t < 1:
                yield j, interpolate(a, b, t)


def angle2(n, other):
    """Sine squared of acute angle."""
    need(dot(n, other) > 0)
    return 1-dot(n, other)**2/(dot(n, n)*dot(other, other))


def polynomial(n, v, cap):
    """For an intersection point moving u in z, Q(u) <= 0 is necessary."""
    h, k = dot(n, v), cap*dot(n, n)
    return n[2]**2-k, n[2]*h-k*v[2], h*h-k*dot(v, v)


def excludes(poly, delta):
    """Exact interval check even if the quadratic is degenerate."""
    a, b, c = poly
    need(delta >= 0)
    if a > 0 and abs(b) <= a*delta:
        return a*c > b*b
    return c-2*abs(b)*delta+a*delta*delta > 0


def floor_delta(poly):
    """Strict lower enclosure at 1e-10 mm, or zero if not certified."""
    a, b, c = poly
    if c <= 0:
        return F(0)
    # The compared plan itself supplies a feasible value of u.
    d = b*b-a*c
    need(d >= 0)
    s = 10**48
    root_up = F(isqrt(d.numerator*s*s//d.denominator)+1, s)
    low = c/(abs(b)+root_up)
    result = F(low*10**10//1, 10**10)
    need(excludes(poly, result))
    return result


def deg(sine2):
    return degrees(asin(sqrt(float(sine2))))


def analyze(core, fraction, *, actual=None):
    """Bound the minimum worst residual angle at zero continuous regression.

    The ideal A uses fraction*r on free vertices. To match a binary in-memory
    calculation exactly callers can instead pass the resolved displacements.
    """
    rows = [tuple(F(x) for x in row) for row in core["xyzr"]]
    xyz = [row[:3] for row in rows]
    r = [row[3] for row in rows]
    tris = core["faces"][:core["footprint_count"]]
    fixed = set(range(len(r)))-set(core["free"])
    need(0 <= fraction <= 1 and len(tris) > 0 and all(r[j] > 0 for j in core["free"]))
    b = [r[i]*F(fraction) if i not in fixed else F(0) for i in range(len(r))]
    if actual is not None:
        b = list(map(F, actual))
        need(len(b) == len(r) and all(b[i] == 0 for i in fixed))
    target = [(x, y, z+q) for (x, y, z), q in zip(xyz, r)]
    original = [(x, y, z+u) for (x, y, z), u in zip(xyz, b)]
    targets = [normal(target, t) for t in tris]
    cap = max(angle2(n, normal(original, t)) for n, t in zip(targets, tris))
    # sin^2(alpha + e) <= sin^2(alpha) + e. e > 1e-7 deg expressed in radians.
    loose = cap+TO_DEG_EPS
    need(loose < 1)
    worst, one_way, lower = F(0), F(0), F(0)
    peak_witness = delta_witness = None
    count = 0
    conflicting, numerical = set(), set()
    for index, (tri, n) in enumerate(zip(tris, targets)):
        if min(r[j] for j in tri) < 0:
            # In the open r<0 subset any nonnegative correction must be zero.
            one_way = max(one_way, angle2(n, normal(xyz, tri)))
        for j, v in secants(xyz, r, tri, fixed):
            count += 1
            need(dot(n, v) == n[2]*r[j] and v[0]**2+v[1]**2 > 0)
            witness = dict(parent=index, fixed=j, secant_mm=list(map(float, v)))
            s2 = dot(n, v)**2/(dot(n, n)*dot(v, v))
            if s2 > worst:
                worst, peak_witness = s2, witness
            if s2 <= cap:
                continue
            conflicting.add(index)
            if excludes(polynomial(n, v, loose), EPS):
                numerical.add(index)
            floor = floor_delta(polynomial(n, v, cap))
            if floor > lower:
                lower, delta_witness = floor, witness
    return dict(baseline_deg=deg(cap), signed_floor_deg=deg(worst),
                positive_only_floor_deg=deg(one_way), witnesses_tested=count,
                conflicting_parents=len(conflicting), incompatible=bool(conflicting),
                incompatible_with_numeric_margin=bool(numerical),
                one_way_incompatible=(one_way > cap),
                tradeoff_floor_mm=float(lower), peak_witness=peak_witness,
                tradeoff_witness=delta_witness)


def development():
    core = json.loads((HERE/"bound.json").read_bytes())["input"]
    raw = json.dumps(core, sort_keys=True, separators=(",", ":")).encode()
    need(sha256(raw).hexdigest() == INPUT_SHA256)
    return analyze(core, F(38, 64))


if __name__ == "__main__":
    print(json.dumps(development(), indent=2))
