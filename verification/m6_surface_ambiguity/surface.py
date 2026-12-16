"""Offline research on scalar fields on an already registered triangle chart.

No source lookup, editing, intent detection or permission granting. All distances
are mm. r = current depth - target depth. b is a *decrease* in current depth.
The caller must establish common material points and the candidate family.
"""
from dataclasses import dataclass
from fractions import Fraction
import math

import numpy as np


def _numeric(x):
    v = np.asarray(x)
    if v.dtype.kind not in "iuf" or not np.isfinite(v).all():
        raise ValueError("finite numerical data required")
    return np.array(v, dtype=np.float64, copy=True)


def _positive(x, allow_zero=False):
    x = _numeric(x)
    if x.ndim or x < 0 or (not allow_zero and x == 0):
        raise ValueError("invalid scalar bound")
    return float(x)


class Chart:
    """A finite, consistently oriented single graph. Certified charts are an input.

    The tests below reject local failures. They cannot establish correspondence,
    global injectivity, complete coverage, layer identity, or absence of occluders.
    """
    def __init__(self, xy, faces, free, *, peak=.6, total=16., bend=8.):
        self.xy = _numeric(xy)
        self.faces = np.array(faces, copy=True)
        self.free = np.array(free, copy=True)
        self.peak, self.total, self.bend = map(_positive, (peak, total, bend))
        if self.xy.ndim != 2 or self.xy.shape[1] != 2 or self.bend > 8.:
            raise ValueError("chart dimensions or angle")
        self.n = len(self.xy)
        f = self.faces
        if (self.free.dtype.kind != "b" or self.free.shape != (self.n,) or f.ndim != 2
                or f.shape[1] != 3 or len(f) == 0 or f.dtype.kind not in "iu"
                or f.min() < 0 or f.max() >= self.n or np.unique(f).size != self.n):
            raise ValueError("incomplete indexed surface")
        v = self.xy[f]
        D = v[:, 1:] - v[:, :1]
        self.area = np.linalg.det(D) * .5
        if not np.all(self.area > 1e-10):
            raise ValueError("degenerate or inverted projected triangle")
        self.grad = np.linalg.inv(D) @ np.array([[-1., 1., 0.], [-1., 0., 1.]])
        owners = {}
        for i, (a, b, c) in enumerate(f.tolist()):
            for j, k in ((a, b), (b, c), (c, a)):
                edge = (min(j, k), max(j, k))
                bucket = owners.setdefault(edge, [])
                if len(bucket) >= 2 or (bucket and bucket[0][1] == j):
                    raise ValueError("bad edge incidence")
                bucket.append((i, j))
        self.edges = np.array(sorted(owners), dtype=int)
        self.sides = np.array([[a[0][0], a[1][0]] for a in owners.values()
                               if len(a) == 2], dtype=int).reshape(-1, 2)
        self.lumped = np.bincount(f.ravel().astype(int), np.repeat(self.area/3, 3))
        self.lumped /= self.area.sum()
        for array in (self.xy, self.free, self.faces, self.area, self.grad,
                      self.edges, self.sides, self.lumped):
            array.setflags(write=False)


def bounds(chart, residuals, error_mm=0.):
    """Two envelopes per target suffice, including independent vertex intervals."""
    r, e = _numeric(residuals), _numeric(error_mm)
    if (r.ndim != 2 or not len(r) or r.shape[1] != chart.n or
            e.shape not in [(), (chart.n,), r.shape] or np.any(e < 0)):
        raise ValueError("empty or malformed target family")
    q = np.vstack((r-e, r+e)) if e.any() else r
    if not np.isfinite(q).all():
        raise ValueError("invalid interval arithmetic")
    return q


def vertices(chart, q, direction=0):
    """Endpoint displacement of greatest magnitude without overshooting any target."""
    if type(direction) is not int or direction not in (-1, 0, 1):
        raise ValueError("direction")
    pos = np.maximum(q.min(axis=0), 0.) if direction >= 0 else 0.
    neg = np.minimum(q.max(axis=0), 0.) if direction <= 0 else 0.
    return np.where(chart.free, np.clip(pos + neg, -chart.peak, chart.peak), 0.)


def crossings(chart, q):
    """Return every straddling edge, positive end first, with positive magnitudes."""
    a, b = chart.edges.T
    for field in q:
        for i, j in ((a, b), (b, a)):
            cut = (field[i] > 0.) & (field[j] < 0.)
            if cut.any():
                yield i[cut], j[cut], field[i[cut]], -field[j[cut]]


def directional_caps(chart, q, direction, slack_mm):
    """Sharp one-direction caps with unrelaxed endpoints and interior slack."""
    t = _positive(slack_mm, True)
    if type(direction) is not int or direction not in (-1, 1):
        raise ValueError("requires one direction")
    mag = np.abs(vertices(chart, q, direction))
    for i, _, a, b in crossings(chart, q*direction):
        np.minimum.at(mag, i, t*(a+b)/b)
    return direction*mag


@dataclass
class Rays:
    # b_i = extreme_i * fraction[group_i], 0 <= fraction <= 1.
    extreme: np.ndarray
    group: np.ndarray
    coupled: int = 0
    inconsistent: int = 0
    fixed_chains: int = 0


def separated(d):
    return Rays(d, np.cumsum(d != 0).astype(int) * (d != 0) - 1)


def signed_rays(chart, q):
    """Exact zero-line incidence for signed corrections in the input dyadic model.

    For a straddling edge, b_i / r_i = b_j / r_j. A cycle inconsistent
    even by one representable bit has zero strict freedom. No implicit epsilon.
    """
    cap = vertices(chart, q)
    out = np.zeros(chart.n)
    group = np.full(chart.n, -1, dtype=int)
    graph = {}
    for i, j, a, b in crossings(chart, q):
        for u, v, x, y in zip(i.tolist(), j.tolist(), a.tolist(), b.tolist()):
            ratio = Fraction(y) / Fraction(x)
            graph.setdefault(u, []).append((v, ratio))
            graph.setdefault(v, []).append((u, 1/ratio))
    seen = set()
    coupled = inconsistent = fixed = count = 0
    for u in sorted(graph):
        if u in seen:
            continue
        ratios, stack, conflict = {u: Fraction(1)}, [u], False
        while stack:
            v = stack.pop()
            for w, ratio in graph[v]:
                proposed = ratios[v]*ratio
                if w in ratios:
                    conflict |= proposed != ratios[w]
                else:
                    ratios[w] = proposed
                    stack.append(w)
        seen.update(ratios)
        if conflict:
            inconsistent += 1
            continue
        if any(cap[v] == 0 for v in ratios):
            fixed += 1
            continue
        coupled += 1
        level = min(Fraction(abs(float(cap[v]))) / ratio for v, ratio in ratios.items())
        for v, ratio in ratios.items():
            out[v] = math.copysign(float(level*ratio), cap[v])
            group[v] = count
        count += 1
    for u in np.flatnonzero(cap != 0):
        if u not in seen:
            out[u], group[u] = cap[u], count
            count += 1
    return Rays(out, group, coupled, inconsistent, fixed)


def abs_integral_mean(rows):
    """Mean absolute value of an affine function over each triangle.

    Cut the non-majority sign's corner and integrate its small triangle.
    """
    a, b, c = np.sort(rows, axis=1).T
    avg = (a+b+c)/3.
    ans = np.abs(avg)
    low = (a < 0) & (b >= 0)
    high = (b < 0) & (c > 0)
    if low.any():
        x, y, z = a[low], b[low], c[low]
        ans[low] = avg[low] - (2/3)*x*(x/(y-x))*(x/(z-x))
    if high.any():
        x, y, z = a[high], b[high], c[high]
        ans[high] = -avg[high] + (2/3)*z*(z/(z-x))*(z/(z-y))
    return ans


def benefit(chart, rays, strict):
    """Projected mean |b| is linear in the fractions under strict zero-line coupling.

    On an uncertified baseline the objective is only vertex-lumped amplitude.
    """
    x, g = rays.extreme, rays.group
    active = x != 0
    gains = np.bincount(g[active], np.abs(x[active])*chart.lumped[active])
    if strict:
        rows = x[chart.faces]
        cuts = (rows.min(axis=1) < 0) & (rows.max(axis=1) > 0)
        if cuts.any():
            rows = rows[cuts]
            diff = np.abs(rows).mean(axis=1) - abs_integral_mean(rows)
            keys = g[chart.faces[cuts]]
            ids = keys.max(axis=1)
            if not np.all((keys < 0) | (keys == ids[:, None])):
                raise ArithmeticError("incompatible zero line")
            np.add.at(gains, ids, -diff*chart.area[cuts]/chart.area.sum())
    return gains


def _slope_constraints(chart):
    # A circumscribed octagonal norm. Every bound t bounds ||grad b||_2.
    angles = np.arange(4)*(np.pi/4)
    basis = np.column_stack((np.cos(angles), np.sin(angles)))/math.cos(np.pi/8)
    return (basis[None, :, :] @ chart.grad)


def slope_loads(chart, b):
    slopes = np.max(abs(np.einsum("fij,fj->fi", _slope_constraints(chart), b[chart.faces])), axis=1)
    return np.r_[slopes, slopes[chart.sides].sum(axis=1)]


def uniform(chart, pattern):
    """Best continuous global scalar under the same sufficient slope and area-independent budgets."""
    peak, total = float(np.max(abs(pattern))), float(np.sum(abs(pattern)))
    if total == 0:
        return np.zeros(chart.n)
    slope = float(max(slope_loads(chart, pattern)))
    return pattern*min(1., chart.peak/peak, chart.total/total,
                       math.radians(chart.bend)/slope if slope else 1.)


def maximize(chart, rays, *, strict):
    """Sparse LP over connected-component amplitudes and face slope bounds.

    The angle limit is sufficient, not necessary. No claim of an optimum for
    the original nonlinear bending problem. Never hands back a mesh or permit.
    """
    x, g = rays.extreme, rays.group
    if not x.any():
        return np.zeros_like(x)
    import highspy as hp
    gain = benefit(chart, rays, strict)
    p = len(gain)
    # One slack per possibly moving face, exterior faces have slope zero.
    move = np.any(x[chart.faces] != 0, axis=1)
    m = int(move.sum())
    fid = np.where(move, np.cumsum(move)-1+p, -1)
    angle = math.radians(chart.bend)
    # COO-like input with one compact dict per row to combine coupled vertices.
    indptr, indices, values, upper = [0], [], [], []

    def add(cols, vals, bound):
        row = {}
        for col, a in zip(cols, vals):
            if col >= 0 and a:
                row[col] = row.get(col, 0.) + a
        for col, v in row.items():
            if v:
                indices.append(col)
                values.append(v)
        indptr.append(len(indices))
        upper.append(bound)

    active = x != 0
    add(range(p), np.bincount(g[active], np.abs(x[active])), chart.total)
    normals = _slope_constraints(chart)[move]*x[chart.faces[move]][:, None, :]
    for ids, aux, coeff in zip(g[chart.faces[move]].tolist(), fid[move].tolist(), normals.tolist()):
        cols = ids + [aux]
        for u, v, w in coeff:
            add(cols, (u, v, w, -1.), 0.)
            add(cols, (-u, -v, -w, -1.), 0.)
    pairs = fid[chart.sides]
    for pair in pairs[(pairs >= 0).all(axis=1)].tolist():
        add(pair, (1., 1.), angle)

    solver = hp.Highs()
    ok = hp.HighsStatus.kOk
    for key, value in [("output_flag", False), ("threads", 1), ("solver", "simplex"),
                       ("primal_feasibility_tolerance", 1e-9),
                       ("dual_feasibility_tolerance", 1e-9), ("random_seed", 0)]:
        if solver.setOptionValue(key, value) != ok:
            raise RuntimeError("LP configuration failed")
    costs = np.r_[-gain*1000., np.zeros(m)]
    bounds_hi = np.r_[np.ones(p), np.full(m, angle)]
    if solver.addCols(p+m, costs, np.zeros(p+m), bounds_hi, 0, [], [], []) != ok:
        raise RuntimeError("LP variables")
    status = solver.addRows(len(upper), np.full(len(upper), -hp.kHighsInf), upper,
                            len(values), indptr, indices, values)
    if (status == hp.HighsStatus.kError or solver.run() != ok
            or solver.getModelStatus() != hp.HighsModelStatus.kOptimal):
        raise RuntimeError("unresolved LP")
    frac = np.array(solver.getSolution().col_value[:p])
    if not np.isfinite(frac).all() or frac.min() < -1e-8 or frac.max() > 1.+1e-8:
        raise ArithmeticError("LP amplitude drift")
    b = np.zeros_like(x)
    b[active] = x[active]*np.clip(frac[g[active]], 0., 1.)
    # Project tiny solver violations back by one scale factor. Keep ratios.
    result = uniform(chart, b)
    if np.max(abs(result-b)) > 1e-7:
        raise ArithmeticError("LP feasibility drift")
    return result


def check_limits(chart, b, tol=1e-9):
    if (b.shape != (chart.n,) or not np.isfinite(b).all()
            or np.any(b[~chart.free] != 0) or np.max(abs(b)) > chart.peak+tol
            or np.sum(abs(b)) > chart.total+tol
            or max(slope_loads(chart, b)) > math.radians(chart.bend)+tol):
        raise ArithmeticError("budget or shape bound")


def witness(chart, q, b):
    """Max distance outside the safe segment [0, r(x)] over all points.
    Also returns the largest increase in absolute error, without area averaging.
    Both are attained at vertices or at zero crossings along material edges.
    """
    low = np.minimum(q, 0.)
    high = np.maximum(q, 0.)
    gap = float(max(0., (low-b).max(), (b-high).max()))
    harm = float(max(0., (abs(q-b)-abs(q)).max()))
    for i, j, u, v in crossings(chart, q):
        at_zero = np.abs((b[i]*v + b[j]*u)/(u+v))
        w = float(at_zero.max())
        gap, harm = max(gap, w), max(harm, w)
    return gap, harm


def solve(chart, residuals, *, error_mm=0., direction=0, slack_mm=0.):
    """Offline robust estimate only. Strict mode permits either or one sign.

    Zero target evidence is a refusal, never inferred from shape. Nonzero
    slack is an explicit ablation for a single direction only.
    """
    q = bounds(chart, residuals, error_mm)
    slack = _positive(slack_mm, True)
    if type(direction) is not int or direction not in (-1, 0, 1):
        raise ValueError("direction")
    if direction == 0:
        if slack:
            raise ValueError("mixed slack outside study")
        rays = signed_rays(chart, q)
    else:
        rays = separated(directional_caps(chart, q, direction, slack))
    b = maximize(chart, rays, strict=slack == 0.)
    check_limits(chart, b)
    gap, harm = witness(chart, q, b)
    if max(gap, harm) > slack + 1e-9:
        raise ArithmeticError("surface exceeds research tolerance")
    return b
