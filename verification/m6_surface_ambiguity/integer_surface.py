"""Check dyadic material coordinates, rational limits and independent error boxes.

Independent of the LP. All decisions use integer or rational arithmetic.
Inputs are trusted analytic charts and Blender readbacks from this study.
"""
from fractions import Fraction as F
from itertools import combinations
from math import isfinite


def need(value):
    if not value:
        raise ValueError("unverified material input")


def positive(t):
    """Three times the mean positive part of a linear function on a triangle."""
    a, b, c = sorted(t)
    if c <= 0:
        return 0
    if a >= 0:
        return a+b+c
    if b <= 0:
        return F(c**3, (c-a)*(c-b))
    return a+b+c+F((-a)**3, (b-a)*(c-a))


def benefit(h, v):
    """Three times the minimum gain when signed residuals are at least v."""
    if all(x >= y for x, y in zip(v, h)):
        return sum(h)
    if max(v) <= 0:
        return -sum(h)
    return sum(h)-2*(positive([x-y for x, y in zip(h, v)])-positive([-q for q in v]))


def exposed(h, v, permitted):
    """h >= 0. Detect h(x) > max(v(x),0) + permitted."""
    if any(x > max(0, y)+permitted for x, y in zip(h, v)):
        return True
    for i, j in combinations(range(3), 2):
        if v[i]*v[j] < 0 and (h[i]*abs(v[j])+h[j]*abs(v[i]) >
                               permitted*(abs(v[i])+abs(v[j]))):
            return True
    return False


# Integer lower bounds at scale 10^15, verified by squaring (positive terms).
U = 10**15
SQ2, COS, PI = 1414213562373095, 923879532511286, 3141592653589793
need(SQ2**2 < 2*U*U and 4*COS**2 < 2*U**2+SQ2*U)
ANG = 8*PI//180


def upper_octagon(x, y, denom):
    """Upward rounding of the octagonal gradient norm in 10^-15 radians."""
    a = max(abs(x), abs(y))
    b = abs(x)+abs(y)
    return -((-max(a*SQ2, b*U)*U**2)//(denom*COS*SQ2))


class GridCheck:
    """Axial displacement from exactly stored coordinates on one graph.

    Strict checks use a sign-uniform sufficient condition on each moved face.
    For excluded targets the worst signed residual can be set independently
    on each face for MAE. The squared constraint preserves vertex coupling.
    """
    def __init__(self, xy, faces, free, family, error=F(3, 1000), allowed=F(1, 125)):
        need(type(error) is F and type(allowed) is F and error > 0 and allowed >= 0)
        self.n = n = len(xy)
        need(len(free) == n and len(family) > 0 and all(len(row) == n for row in family))
        self.free = tuple(bool(x) for x in free)
        # Binary32 readbacks in [0.125,0.25) metres need only 26 exponent bits.
        exponent = max([26]+[float(x).as_integer_ratio()[1].bit_length()-1
                             for row in list(xy)+list(family) for x in row])
        need(exponent <= 512 and 1000 % error.denominator == 0 and 1000 % allowed.denominator == 0)
        self.unit = unit = 1000 << exponent
        self.e, self.bound = int(error*unit), int(allowed*unit)
        self.r = [[self.ticks(v) for v in row] for row in family]
        self.xy = [(self.ticks(x), self.ticks(y)) for x, y in xy]
        self.faces = [tuple(map(int, f)) for f in faces]
        self.area = []
        self.edges = set()
        self.mass = [0]*n
        for i, j, k in self.faces:
            need(min(i, j, k) >= 0 and max(i, j, k) < n)
            (x, y), (u, v), (a, b) = self.xy[i], self.xy[j], self.xy[k]
            size = (u-x)*(b-y)-(v-y)*(a-x)
            need(size > 0)
            self.area.append(size)
            for p, q in ((i, j), (j, k), (k, i)):
                self.mass[p] += size
                need((p, q) not in self.edges)
                self.edges.add((p, q))
        need(min(self.mass) > 0)
        self.total = sum(self.area)

    def ticks(self, value):
        need(isfinite(value))
        top, den = float(value).as_integer_ratio()
        need(self.unit % den == 0)
        return top*(self.unit//den)

    def mean(self, step):
        return sum(a*abs(t) for a, t in zip(self.mass, step))

    def slopes(self, lift):
        pairs = {}
        for (i, j, k), size in zip(self.faces, self.area):
            if lift[i] == lift[j] == lift[k]:
                continue
            (x, y), (u, v), (a, b) = self.xy[i], self.xy[j], self.xy[k]
            t, z = lift[j]-lift[i], lift[k]-lift[i]
            h = upper_octagon(t*(b-y)-z*(v-y), z*(u-x)-t*(a-x), size)
            if h > ANG:
                return False
            for p, q in ((i, j), (j, k), (k, i)):
                if h+pairs.get((q, p), 0) > ANG:
                    return False
                pairs[p, q] = h
        return True

    def second(self, step, baseline):
        diff = [a-b for a, b in zip(step, baseline)]
        mass = [0]*self.n
        for tri, area in zip(self.faces, self.area):
            mean = sum(diff[i] for i in tri)
            for i in tri:
                mass[i] += area*(diff[i]+mean)
        adverse = min(sum(q*m for q, m in zip(row, mass)) for row in self.r)
        return (sum((a+b)*m for a, b, m in zip(step, baseline, mass))
                -2*adverse+2*self.e*sum(map(abs, mass)))

    def check(self, values, selected, baseline=None):
        """Empty flags certify all tested inequalities. Check baseline first."""
        need(len(values) == self.n and len(selected) == len(self.r) and any(selected))
        step = [self.ticks(x) for x in values]
        base = [0]*self.n if baseline is None else [self.ticks(x) for x in baseline]
        need(len(base) == self.n)
        flags = set()
        if any(x and not m for x, m in zip(step, self.free)):
            flags.add("fixed")
        if (5*max(map(abs, step)) > 3*self.unit or sum(map(abs, step)) > 16*self.unit):
            flags.add("amount")
        if not self.slopes(step):
            flags.add("slope")
        gains = [0]*len(self.r)
        for tri, size in zip(self.faces, self.area):
            d = [step[j] for j in tri]
            if not any(d):
                continue
            if min(d) < 0 < max(d):
                return ["mixed_signs"]
            s = -1 if min(d) < 0 else 1
            h = [s*x for x in d]
            for k, row in enumerate(self.r):
                v = [s*row[j]-self.e for j in tri]
                if selected[k]:
                    # All points in every moved triangle are certified.
                    if any(a < b for a, b in zip(v, h)):
                        flags.add("strict")
                    gains[k] += size*sum(h)
                else:
                    if exposed(h, v, self.bound):
                        flags.add("wrong_peak")
                    gains[k] += size*benefit(h, v)
        if min(gains) < self.mean(base):
            flags.add("wrong_mean")
        if self.second(step, base) > 0:
            flags.add("wrong_rms")
        return sorted(flags)
