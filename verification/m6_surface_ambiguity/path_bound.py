"""An analytic path check for a z-graph, not collision detection.

Fast floating filter for proposal search. A separate rational implementation
checks the eight-degree dihedral bound on selected encoded trajectories.
"""
from fractions import Fraction as F
from math import comb, isqrt, radians
import numpy as np


def _dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def _quad(p, u, q, v):
    return np.column_stack((_dot(p, q), (_dot(p, v)+_dot(q, u))/2, _dot(u, v)))


def _product(a, b):
    a0, a1, a2 = a.T
    b0, b1, b2 = b.T
    return np.column_stack((a0*b0, (a0*b1+a1*b0)/2, (a0*b2+4*a1*b1+a2*b0)/6,
                            (a1*b2+a2*b1)/2, a2*b2))


def _all_positive(coeff, eps, remaining=9):
    if not len(coeff):
        return True
    ambiguous = coeff.min(axis=1) <= eps
    if not np.any(ambiguous):
        return True
    x = coeff[ambiguous]
    if not remaining or (x[:, [0, -1]] <= eps).any():
        return False
    left, right = [], []
    while x.shape[1]:
        left.append(x[:, 0])
        right.append(x[:, -1])
        x = (x[:, :-1]+x[:, 1:])*.5
    return _all_positive(np.concatenate([np.stack(left, 1), np.stack(right[::-1], 1)]),
                         eps, remaining-1)


class Prefix:
    """Find a feasible prefix along a given ray. Rejection can be conservative."""
    def __init__(self, chart, z, b):
        dx = np.einsum("ijk,ik->ij", chart.grad, b[chart.faces])
        g = np.einsum("ijk,ik->ij", chart.grad, z[chart.faces])
        self.u = np.column_stack((-g, np.ones(len(g))))
        self.v = np.column_stack((-dx, np.zeros(len(g))))
        pairs = chart.sides[np.any(np.any(dx != 0, axis=1)[chart.sides], axis=1)]
        self.i, self.j = pairs.T
        a, c = self.u[self.i], self.u[self.j]
        angle = np.arctan2(np.linalg.norm(np.cross(a, c), axis=1), _dot(a, c))
        self.bound = np.maximum(0., np.cos(np.minimum(np.pi, angle+radians(chart.bend))))**2
        self.b = b

    def accepts(self, t):
        if t == 0:
            return True
        final = self.u + t*self.v
        if np.any(_dot(self.u, final) <= 1e-12):
            return False
        a, c, u, w = self.u[self.i], self.u[self.j], final[self.i], final[self.j]
        d = _quad(a, u, c, w)
        sizes = _product(_quad(a, u, a, u), _quad(c, w, c, w))
        test = _product(d, d)-self.bound[:, None]*sizes
        scale = np.maximum(1., np.abs(sizes).max(axis=1))
        return _all_positive(d, 1e-12) and _all_positive(test/scale[:, None], 1e-12)

    def safe(self):
        if self.accepts(1.):
            return self.b.copy()
        lo, hi = 0., 1.
        for _ in range(25):
            mid = (lo+hi)*.5
            if self.accepts(mid):
                lo = mid
            else:
                hi = mid
        return lo*self.b


def line(chart, z, pattern):
    """Only for an already constrained direction and a complete registered chart."""
    if not np.isfinite(pattern).all() or not np.isfinite(z).all() or np.any(pattern[~chart.free]):
        raise ValueError("invalid proposed field")
    if not np.any(pattern):
        return pattern.copy()
    b = pattern*min(1., chart.total/abs(pattern).sum(), chart.peak/abs(pattern).max())
    return Prefix(chart, z, b).safe()


# Independent form using cross products of exact input coordinates in R^3.
def _rnormal(xyz):
    a, b, c = xyz
    u, v = [i-j for i, j in zip(b, a)], [i-j for i, j in zip(c, a)]
    return (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])


def _rdot(x, y):
    return sum(i*j for i, j in zip(x, y))


def _rdots(a, b):
    return [_rdot(a[0], b[0]), (_rdot(a[0], b[1])+_rdot(a[1], b[0]))/2,
            _rdot(a[1], b[1])]


def _rprod(a, b):
    return [sum(a[i]*b[k-i]*comb(2, i)*comb(2, k-i) for i in range(3)
                if 0 <= k-i <= 2)/comb(4, k) for k in range(5)]


def _positive(c, levels=12):
    if min(c) >= 0:
        return True
    if levels == 0 or min(c[0], c[-1]) < 0:
        return False
    left, right = [], []
    while c:
        left.append(c[0])
        right.append(c[-1])
        c = [(a+b)/2 for a, b in zip(c[:-1], c[1:])]
    return _positive(left, levels-1) and _positive(right[::-1], levels-1)


def rational_path(xy, faces, z0, z1):
    """Certify a chord between *stored* endpoint coordinates, not an evaluated animation.

    For acute starting pairs use rigorous cos/sin bounds at eight degrees.
    Enforce positive dot along the path, and the squared inequality. Return
    a refusal on an obtuse start, unmatched indexing or inconclusive bound.
    Assumes a validated chart with common xy. Uses the exact binary64 inputs.
    """
    xy = [[F(float(x)), F(float(y))] for x, y in xy]
    z0, z1 = [[F(float(x)) for x in z] for z in (z0, z1)]
    # pi > 3.14159265358979. Alternating series at this positive lower argument.
    x = F(314159265358979, 10**14)*F(2, 45)
    cos_upper = 1-x**2/2+x**4/24-x**6/720+x**8/40320
    sin_lower = x-x**3/6+x**5/120-x**7/5040
    pairs, edges, normal = [], {}, {}
    change = set()
    for i, row in enumerate(faces.tolist()):
        if any(z0[j] != z1[j] for j in row):
            change.add(i)
        for j, k in zip(row, row[1:]+row[:1]):
            key = frozenset((j, k))
            if key in edges:
                pairs.append((i, edges[key]))
            else:
                edges[key] = i

    def ends(i):
        if i not in normal:
            normal[i] = [_rnormal([(*xy[j], z[j]) for j in faces[i]]) for z in (z0, z1)]
        return normal[i]

    if any(_rdot(*ends(i)) <= 0 or ends(i)[0][2] <= 0 for i in change):
        return False, 0
    done = 0
    for i, j in pairs:
        if i not in change and j not in change:
            continue
        u, v = ends(i), ends(j)
        a, b, d = _rdots(u, u), _rdots(v, v), _rdots(u, v)
        if d[0] <= 0 or not _positive(d):
            return False, done
        w = a[0]*b[0]
        cross_squared = w-d[0]**2
        scale = 10**40
        lower = F(isqrt(int(cross_squared*scale**2)), scale)
        upper = max(F(0), d[0]*cos_upper-lower*sin_lower)**2
        p = [w*dd-upper*ab for dd, ab in zip(_rprod(d, d), _rprod(a, b))]
        if not _positive(p):
            return False, done
        done += 1
    return True, done
