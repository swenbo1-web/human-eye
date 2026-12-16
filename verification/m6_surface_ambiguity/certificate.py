"""Check a lower bound on unavoidable residual area, using only Python integers.

The verifier trusts neither an LP optimum, Blender, nor any floating solution.
The input explicitly fixes one synthetic degree-of-freedom set. It proves
nothing about missing topology, a different target, or a different edit model.
"""
from fractions import Fraction as F
from itertools import product
from math import isqrt
from pathlib import Path
import json
import hashlib
import sys

S = 10**10
BAND = F(105, 1000)
PEAK = F(3, 5)


def need(condition):
    if not condition:
        raise ValueError("invalid certificate")


def up(v):
    return F(-((-v.numerator*S)//v.denominator), S)


def low_root(square):
    return F(isqrt((square.numerator*S**2)//square.denominator), S)


def high_root(square):
    return low_root(square)+F(1, S)


def dot(v, w):
    return sum(x*y for x, y in zip(v, w))


def minus(v, w):
    return tuple(x-y for x, y in zip(v, w))


def plane(rows, h):
    return tuple(sum(col[k]*h[i] for i, col in rows.items()) for k in (0, 1))


def derivatives(xy, f):
    i, j, k = f
    (x, y), (u, v) = minus(xy[j], xy[i]), minus(xy[k], xy[i])
    det = x*v-y*u
    need(det > 0)
    return {i: ((y-v)/det, (u-x)/det), j: (v/det, -u/det), k: (-y/det, x/det)}, det


def triangle_above(vals):
    """Exact area fraction with field strictly greater than BAND."""
    a, b, c = sorted(vals)
    if a > BAND:
        return F(1)
    if c <= BAND:
        return F(0)
    if b <= BAND:
        return (c-BAND)**2/((c-a)*(c-b))
    return 1-(BAND-a)**2/((c-a)*(b-a))


class Problem:
    def __init__(self, core, slack):
        self.xyz = [tuple(F(x) for x in vertex) for vertex in core["xyzr"]]
        self.faces = [tuple(f) for f in core["faces"]]
        self.n = len(self.xyz)
        self.count = core["footprint_count"]
        self.free = set(core["free"])
        self.xy = [p[:2] for p in self.xyz]
        self.z = [p[2] for p in self.xyz]
        self.r = [p[3] for p in self.xyz]
        need(self.count == 185 and len(self.free) == 74 and len(self.xyz) == 138)
        need(all(self.r[i] > 0 for i in self.free) and slack >= 0)
        need(self.free == set(i for f in self.faces[:self.count] for i in f if i in self.free))
        need(not any(self.free.intersection(f) for f in self.faces[self.count:]))
        self.grads, self.base, self.areas = [], [], []
        self.sides = []
        edges = {}
        h = [a+b for a, b in zip(self.z, self.r)]
        cap = [min(PEAK, self.r[i]) if i in self.free else F(0) for i in range(self.n)]
        for number, face in enumerate(self.faces):
            rows, det = derivatives(self.xy, face)
            self.grads.append(rows)
            self.base.append(plane(rows, self.z))
            old_g = plane(rows, h)
            self.areas.append(det**2*(1+dot(old_g, old_g))/4)
            for i, j in zip(face, face[1:]+face[:1]):
                edge = (min(i, j), max(i, j))
                if edge in edges:
                    need(edges[edge] is not None)
                    self.sides.append((edges[edge], number, edge))
                    edges[edge] = None
                else:
                    edges[edge] = number
                # At the zero of r, correction itself is the absolute loss.
                u, v = (i, j) if self.r[i] > 0 else (j, i)
                if self.r[u] > 0 > self.r[v]:
                    need(v not in self.free)
                    cap[u] = min(cap[u], slack*(self.r[u]-self.r[v])/(-self.r[v]))
        self.initial = cap
        self.indices = [i for i, x in enumerate(cap) if x]
        live = set(self.indices)
        self.constraints = []
        for i, j, (u, v) in self.sides:
            cols = sorted(live.intersection(self.faces[i]+self.faces[j]))
            if not cols:
                continue
            x, y = minus(self.xy[v], self.xy[u])
            normal = (-y, x)
            offset = dot(normal, minus(self.base[i], self.base[j]))
            row = {k: dot(normal, minus(self.grads[i].get(k, (0, 0)), self.grads[j].get(k, (0, 0))))
                   for k in cols}
            p, q = self.base[i], self.base[j]
            c = 1+dot(p, q)
            length = (1+dot(p, p))*(1+dot(q, q))
            sine = high_root(1-c*c/length) if c > 0 else F(1)
            # sin(theta') <= sin(theta0) + 8*pi/180 < sin(theta0)+.14
            # for an acute original pair (and trivially <= 1 otherwise).
            factor = high_root(x*x+y*y)*min(F(1), sine+F(14, 100))
            self.constraints.append((i, j, row, offset, up(factor)))
        self.rows = [signed for _, _, row, _, _ in self.constraints
                     for signed in (row, {i: -a for i, a in row.items()})]

    def right_sides(self, hi):
        """Convex squared normal length takes a maximum at a box corner."""
        top = []
        for face, rows in zip(self.faces, self.grads):
            corners = []
            for bits in product((0, 1), repeat=3):
                h = {i: self.z[i]+bit*hi[i] for i, bit in zip(face, bits)}
                g = plane(rows, h)
                corners.append(1+dot(g, g))
            top.append(max(corners))
        right = []
        for i, j, _, offset, factor in self.constraints:
            width = factor*high_root(top[i]*top[j])
            right.extend((up(width-offset), up(width+offset)))
        need(all(v >= 0 for v in right))
        return right

    def upper(self, previous, right, multipliers):
        """For each component certify x_i <= y d + (e_i - y A)_+ previous."""
        need(len(multipliers) == len(self.indices))
        hi = previous[:]
        for i, pairs in zip(self.indices, multipliers):
            residual = {i: F(1)}
            bound = F(0)
            for row, count in pairs:
                need(type(row) is int and 0 <= row < len(right)
                     and type(count) is int and count >= 0)
                y = F(count, S)
                bound += y*right[row]
                for j, value in self.rows[row].items():
                    residual[j] = residual.get(j, F(0)) - y*value
            bound += sum(a*previous[j] for j, a in residual.items() if a > 0)
            hi[i] = min(previous[i], up(bound))
        return hi

    def lower_area(self, hi):
        # Positive tail alone suffices for a lower bound. Every actual
        # residual >= r-hi pointwise. The upper box need not be realizable.
        return sum(triangle_above([self.r[j]-hi[j] for j in self.faces[i]])*low_root(self.areas[i])
                   for i in range(self.count))

    def original_upper(self):
        rem = [r*F(26, 64) if i in self.free else r for i, r in enumerate(self.r)]
        return sum(sum(triangle_above([s*rem[j] for j in self.faces[i]]) for s in (-1, 1))
                   * high_root(self.areas[i]) for i in range(self.count))


INPUT_SHA256 = "8e3062b791ddc1ce894936ba53fb78e24cf168a47fe7da3db44cb5c9d2bc8e59"


def check(doc):
    need(doc["sha256"] == INPUT_SHA256)
    need(set(doc["bounds"]) == {"0", "1/2000"})
    need(all(len(item) == 4 for item in doc["bounds"].values()))
    raw = json.dumps(doc["input"], sort_keys=True, separators=(",", ":")).encode()
    need(hashlib.sha256(raw).hexdigest() == doc["sha256"])
    results = {}
    for tol, plan in doc["bounds"].items():
        problem = Problem(doc["input"], F(tol))
        hi = problem.initial
        for multipliers in plan:
            hi = problem.upper(hi, problem.right_sides(hi), multipliers)
        lower, old = problem.lower_area(hi), problem.original_upper()
        results[tol] = dict(lower_mm2=float(lower), original_upper_mm2=float(old),
                            strictly_larger=lower > old, variable_vertices=len(problem.indices))
    return results


if __name__ == "__main__":
    file = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("bound.json")
    print(json.dumps(check(json.loads(file.read_bytes())), indent=2))
