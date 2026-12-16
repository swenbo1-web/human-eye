"""Sufficient intervals for a one-bin shape key against the common key.

The two endpoints are *two separate keys*, evaluated at the same weight.
The carrier is the frozen, unchanged chart. There is no authorization.
No result for arbitrary modifiers, multi-key mixing, transformed objects,
other storage intervals or GPU render coordinates is implied.
"""
from fractions import Fraction as F
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from integer_surface import GridCheck, benefit, need, ANG, upper_octagon
from itertools import product

TICK_MM = F(1000, 2**26)
ANCHORS = sorted({F(1, 2**j) for j in range(1, 17)} |
                 {1-F(1, 2**j) for j in range(1, 17)} | {F(1)})


def upper_quadratic(a, b, c, lo, hi):
    need(0 <= lo <= hi <= 1)
    vals = [(a*x+b)*x+c for x in (lo, hi)]
    if a < 0:
        vertex = F(-b, 2*a)
        if lo < vertex < hi:
            vals.append((a*vertex+b)*vertex+c)
    return max(vals)


def mul(x, y):
    return sum(a*b for a, b in zip(x, y))


def mass(surface, x, faces):
    out = [0]*len(x)
    for f in faces:
        tri, size = surface.faces[f], surface.area[f]
        total = sum(x[j] for j in tri)
        for j in tri:
            out[j] += size*(total+x[j])
    return out


def uniform_slope(gate, lift, tick):
    # Cross-check the effect of a cube of independent +/- 0.51-step errors.
    # The norm is convex, hence its maximum on the box is at a corner.
    adjacent = {}
    for (i, j, k), area in zip(gate.faces, gate.area):
        if lift[i] == lift[j] == lift[k] == 0:
            continue
        (x, y), (u, v), (a, b) = gate.xy[i], gate.xy[j], gate.xy[k]
        def grad(d, e, factor):
            return upper_octagon(d*(b-y)-e*(v-y), e*(u-x)-d*(a-x), area*factor)
        tip = grad(lift[j]-lift[i], lift[k]-lift[i], 1)
        # All eight combinations, including the two zero gradients.
        margin = max(grad((q-p)*tick*51, (r-p)*tick*51, 100)
                     for p, q, r in product((-1, 1), repeat=3))
        total = tip+margin
        for p, q in ((i, j), (j, k), (k, i)):
            if total+adjacent.get((q, p), 0) > ANG:
                return False
            adjacent[p, q] = total
    return True


class Interval:
    """Requires already checked binary32 mesh and nominal offsets in mm."""
    def __init__(self, gate, z_m, answer_mm, common_mm, selected):
        need(type(gate) is GridCheck and len(selected) == len(gate.r) and any(selected))
        need(not gate.check(common_mm, [True]*len(gate.r)))
        need(not gate.check(answer_mm, selected, common_mm))
        self.g = gate
        self.b = b = [gate.ticks(x) for x in answer_mm]
        self.c = c = [gate.ticks(x) for x in common_mm]
        need(len(z_m) == len(b) == len(c))
        unit = gate.unit*TICK_MM
        need(unit.denominator == 1)
        tick = int(unit)
        for z, u, v in zip(z_m, b, c):
            coord = F(float(z))*1000*gate.unit
            for d in (0, u, v):
                need((coord+d) % tick == 0 and 125*gate.unit <= coord+d < 250*gate.unit)
                need(abs(d) <= 40266*tick)
        # Round the product in single precision, then round addition back
        # to the bin. Subtraction is exact here. The product error is bounded
        # in units of the bin step, including tiny/subnormal products.
        need(F(40266, 2**24)+F(1, 2**100) < F(1, 100))
        self.slope = uniform_slope(gate, b, tick)
        active = [i for i, t in enumerate(gate.faces) if any(b[j] != c[j] for j in t)]
        self.active = active
        # If all three keys agree, their evaluations coincide on the whole
        # face. Cancel it exactly, including for the unknown true target.
        eb, ec = [[51*tick if v else 0 for v in h] for h in (b, c)]
        self.radius = sum(gate.area[i]*sum(eb[j]+ec[j] for j in gate.faces[i]) for i in active)
        mb, mc, rb, rc = [mass(gate, x, active) for x in (b, c, eb, ec)]
        md = [x-y for x, y in zip(mb, mc)]
        # Polynomial coefficients are scaled by 100^2. The endpoint mass
        # matrix here includes no 1/(12*total area) factor.
        self.a = 10000*(mul(b, mb)-mul(c, mc))
        self.q = []
        for row in gate.r:
            r = [abs(x)+gate.e for x in row]
            linear = 20000*(gate.e*sum(map(abs, md))-mul(row, md))
            tol = sum(mul([200*(a+abs(h))+v for a, h, v in zip(r, val, e)], re)
                      for val, e, re in ((b, eb, rb), (c, ec, rc)))
            self.q.append((linear, tol))
        self.sign = [1 if max(b[j] for j in f) > 0 else -1 for f in gate.faces]
        self.cache = {}

    def squared(self, lo, hi):
        return all(upper_quadratic(self.a, linear, tol, lo, hi) <= 0 for linear, tol in self.q)

    def absolute(self, weight):
        """A sufficient lower bound for an ideal weight with rounding uncertainty."""
        if weight in self.cache:
            return self.cache[weight]
        n, d = weight.numerator, weight.denominator
        g = self.g
        gains = [0]*len(g.r)
        prior = 0
        for i in self.active:
            f, area, sign = g.faces[i], g.area[i], self.sign[i]
            h = [n*abs(self.b[j]) for j in f]
            prior += n*area*sum(abs(self.c[j]) for j in f)
            if max(h) == 0:
                continue
            for k, r in enumerate(g.r):
                v = [d*(sign*r[j]-g.e) for j in f]
                gains[k] += area*benefit(h, v)
        ok = 100*(min(gains)-prior) >= d*self.radius
        self.cache[weight] = ok
        return ok

    def proves(self, lo, hi):
        need(type(lo) is F and type(hi) is F and 0 <= lo <= hi <= 1)
        return (self.slope and self.squared(lo, hi)
                and self.absolute(lo) and self.absolute(hi))

    def interval(self):
        """Find a broad certified band. Search is deliberately not exhaustive."""
        if not self.slope or not self.active:
            return None
        ends = [x for x in ANCHORS if self.squared(x, x) and self.absolute(x)]
        if len(ends) < 2:
            return None
        if self.proves(ends[0], ends[-1]):
            return ends[0], ends[-1]
        opts = [(l, r) for i, l in enumerate(ends) for r in ends[i+1:] if self.squared(l, r)]
        return max(opts, key=lambda e: e[1]-e[0]) if opts else None

    def record(self):
        span = self.interval()
        return dict(extra=bool(self.active), angle=self.slope, active_faces=len(self.active),
                    span=list(map(float, span)) if span else None,
                    exact_endpoints=list(map(str, span)) if span else None,
                    covers_quarter_full=self.proves(F(1, 4), F(1)))
