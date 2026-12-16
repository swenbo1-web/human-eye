"""Pure Python check of the two numerical witnesses shipped with this study.

Does not import NumPy, Blender, a geometry package or an optimizer. All tests
use rational arithmetic on the actual parsed binary coordinates. The input is
a closed set of synthetic study files. This is not a parser for untrusted data.
"""
from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
import json
from math import comb
from pathlib import Path
from struct import pack, unpack
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import certificate as cert
from certificate import dot, minus, need, high_root, low_root, triangle_above

CAPTURE = "710c2df2b14292532833199d2a7367c387e6849e3c1f71fd9415af5d6ba8edf6"


def normal(verts, face):
    a, b, c = (verts[i] for i in face)
    u, v = minus(b, a), minus(c, a)
    w = tuple(u[i-2]*v[i-1]-u[i-1]*v[i-2] for i in range(3))
    need(w[2] > 0)
    return w


def shape(verts, face, w):
    """All sines exceed sin(15 degrees) on this triangle."""
    i, j, k = face
    sides = [minus(verts[a], verts[b]) for a, b in ((j, i), (k, j), (i, k))]
    squared = sorted(dot(u, u) for u in sides)
    need(dot(w, w) > squared[1]*squared[2]*(2-low_root(F(3)))/4)


def angle_constants(degrees):
    # A rational lower bound for pi; cosine above and sine below on this range.
    x = degrees*F(314159265358979, 10**14)/180
    need(0 < x < F(1, 5))
    return 1-x*x/2+x**4/24-x**6/720+x**8/40320, x-x**3/6+x**5/120-x**7/5040


def cos2_upper(u, v, cs):
    """Upper bound cos^2(initial angle + budget) for an acute angle sum."""
    c, s = cs
    a, a2 = dot(u, v), dot(u, u)*dot(v, v)
    need(a > 0)
    return max(F(0), c*a-s*low_root(a2-a*a))**2/a2


BEND = angle_constants(F(40292, 10000))
TURN = angle_constants(F(70269, 10000))


def polynomial(u, v, y, z):
    # Power coefficients for the dot of the two affine normals.
    a, b = minus(v, u), minus(z, y)
    return [dot(u, y), dot(a, y)+dot(b, u), dot(a, b)]


def product(p, q):
    a = [F(0)]*(len(p)+len(q)-1)
    for i, x in enumerate(p):
        for j, y in enumerate(q):
            a[i+j] += x*y
    return a


def positive(power):
    n = len(power)-1
    bern = [sum(power[i]*F(comb(k, i), comb(n, i)) for i in range(k+1)) for k in range(n+1)]

    def check(values, remain):
        if min(values) > 0:
            return
        need(remain > 0 and values[0] > 0 and values[-1] > 0)
        rows = [values]
        while len(rows[-1]) > 1:
            r = rows[-1]
            rows.append([(a+b)/2 for a, b in zip(r[:-1], r[1:])])
        check([r[0] for r in rows], remain-1)
        check([r[-1] for r in rows[::-1]], remain-1)
    check(bern, 12)


def hinge_path(u, v, y, z, bound):
    d = polynomial(u, v, y, z)
    positive(d)
    a = product(polynomial(u, v, u, v), polynomial(y, z, y, z))
    positive([w-bound*t for w, t in zip(product(d, d), a)])


def f32(x):
    return unpack("<f", pack("<f", x))[0]


def coord(x):
    need(type(x) in (float, int) and f32(x) == x)
    return F(x)*1000


def mapping(core, saved):
    """Check the subdivision as a material refinement, before binary32 storage."""
    need(saved["input_sha256"] == cert.INPUT_SHA256)
    original = [tuple(F(v) for v in p) for p in core["xyzr"]]
    vertices = original[:]
    support = [frozenset([i]) for i in range(len(vertices))]
    cuts = {}
    for i, j, k, t in saved["cuts"]:
        need(k == len(vertices) and i in core["free"] and j not in core["free"])
        need(0 < t < 1 and F(t*32).denominator == 1)
        need(original[i][3] > 0 > original[j][3] and (i, j) not in cuts)
        v = tuple(a+(b-a)*F(t) for a, b in zip(original[i], original[j]))
        need(v[3] > 0)
        vertices.append(v)
        support.append(frozenset((i, j)))
        cuts[i, j] = k
    base = [tuple(coord(x) for x in row) for row in saved["basis_m"]]
    need(len(base) == len(vertices) and all(len(v) == 3 for v in base))
    need(base[:len(original)] == [v[:3] for v in original])
    goal = [(x, y, z+r) for x, y, z, r in vertices]
    drift = [minus(v, row[:3]) for v, row in zip(base, vertices)]
    radii = [high_root(dot(v, v)) for v in drift if any(v)]
    need(max(radii) < F(1, 10**6))
    faces = saved["faces"]
    fans = [[] for _ in core["faces"]]
    oriented = Counter()
    for i, (f, p) in enumerate(zip(faces, saved["parents"], strict=True)):
        need(len(f) == 3 and all(0 <= j < len(base) for j in f))
        need(0 <= p < len(fans) and (i < saved["count"]) == (p < core["footprint_count"]))
        need(all(support[j] <= set(core["faces"][p]) for j in f))
        fans[p].append(f)
        for e in zip(f, f[1:]+f[:1]):
            oriented[e] += 1
            need(oriented[e] == 1)
    for i, parent in enumerate(core["faces"]):
        fan = fans[i]
        boundary = Counter()
        for a, b in zip(parent, parent[1:]+parent[:1]):
            k = cuts.get((a, b), cuts.get((b, a)))
            if k is None:
                boundary[a, b] += 1
            else:
                boundary[a, k] += 1
                boundary[k, b] += 1
        need(len(fan) == len(boundary)-2)
        edges = Counter(e for f in fan for e in zip(f, f[1:]+f[:1]))
        need(edges-Counter({(b, a): 1 for a, b in edges}) == boundary)
        target = normal(goal, parent)
        total = [normal(goal, f) for f in fan]
        need(tuple(sum(v) for v in zip(*total)) == target)
    return base, goal, max(radii), sum(radii)


def compare(core, saved):
    base, goal, max_drift, sum_drift = mapping(core, saved)
    f, footprint = saved["faces"], saved["count"]
    free = set(core["free"])
    raw = saved["z_m"]
    need([w for w, _ in raw] == [0., .25, .5, .75, 1., .375, f32(.37), 0.])
    need(raw[0] == raw[-1])
    before = [normal(base, face) for face in f]
    target = [normal(goal, face) for face in f]
    area2 = [dot(w, w)/4 for w in target[:footprint]]
    initial = [g[2]-v[2] for g, v in zip(goal, base)]
    used, adjacent = {}, []
    for i, tri in enumerate(f):
        for a, b in zip(tri, tri[1:]+tri[:1]):
            if (b, a) in used:
                j = used[b, a]
                adjacent.append((i, j, cos2_upper(before[i], before[j], BEND)))
            used[a, b] = i
    stats = {}
    full = None
    for w, raw_z in raw[:-1]:
        z = [coord(v) for v in raw_z]
        need(len(z) == len(base))
        updated = [(v[0], v[1], t) for v, t in zip(base, z)]
        moved = [a-v[2] for a, v in zip(z, base)]
        iv = {i for i, b in enumerate(moved) if b}
        need(iv <= free and (bool(w) == bool(iv)))
        need(max(moved) < F(538918, 10**6) and sum(moved)+sum_drift < F(1593323, 10**5))
        if w == 1.:
            full = moved
        normals, changed = [], []
        for i, tri in enumerate(f):
            # Nonnegative affine fields at all corners of every moving face
            # imply 0 <= b <= r throughout the entire triangle.
            if iv.intersection(tri):
                need(i < footprint and all(0 <= moved[k] <= initial[k] for k in tri))
                changed.append(i)
            v = normal(updated, tri)
            u, g = before[i], target[i]
            shape(updated, tri, v)
            need(dot(v, g) > 0 and dot(v, g)**2*dot(u, u) >= dot(u, g)**2*dot(v, v))
            need(dot(u, v) > 0 and dot(u, v)**2 >= TURN[0]**2*dot(u, u)*dot(v, v))
            normals.append(v)
        active = set(changed)
        pairs = 0
        for i, j, limit in adjacent:
            if i not in active and j not in active:
                continue
            pairs += 1
            a, b = normals[i], normals[j]
            need(dot(a, b) > 0 and dot(a, b)**2 >= limit*dot(a, a)*dot(b, b))
            if w == 1.:
                hinge_path(before[i], a, before[j], b, limit)
        residual = [a-b for a, b in zip(initial, moved)]
        area = sq = F(0)
        for k in range(footprint):
            h = [residual[j] for j in f[k]]
            area += high_root(area2[k])*sum(triangle_above([s*v for v in h]) for s in (-1, 1))
            sq += high_root(area2[k])*(dot(h, h)+sum(h)**2)/12
        rms = high_root(sq/sum(low_root(a) for a in area2))
        if w == 1.:
            need(area < F(92187, 1000) and rms < F(157543, 10**6))
        stats[str(w)] = dict(moved=len(iv), active_faces=len(changed), checked_pairs=pairs,
                             excess_upper_mm2=float(cert.up(area)), rms_upper_mm=float(rms))
    need(full is not None)
    # Every readback agrees with the simple binary32 relative-key model here.
    # Under that model monotone rounding also brackets all other weights.
    model = [f32(v[2]/1000) for v in base]
    delta = [f32(b-a) for a, b in zip(model, raw[4][1])]
    for w, z in raw:
        need([f32(a+f32(w*d)) for a, d in zip(model, delta)] == z)
    return dict(added=len(base)-len(core["xyzr"]), footprint=footprint,
                max_drift_upper_mm=float(max_drift), total_drift_upper_mm=float(sum_drift),
                real_straight_hinge_increase_limit_deg=4.0292, stored_values=stats)


def run():
    a = json.loads((HERE/"bound.json").read_bytes())
    data = (HERE/"capture.json").read_bytes()
    need(sha256(data).hexdigest() == CAPTURE)
    bounds = cert.check(a)
    need(all(row["strictly_larger"] for row in bounds.values()))
    return dict(coarse=bounds, encoded=compare(a["input"], json.loads(data)))


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, allow_nan=False))
