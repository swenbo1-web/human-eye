"""Closed-form residual RMS bound on any proposed line from a safe baseline.

All trust and authority are outside this offline study. No product defaults.
The mass matrix of a triangle integrates linear-field products exactly.
"""
import math
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from surface import bounds, check_limits, witness


def mass(ch, x):
    f = ch.faces
    local = x[f]
    values = (local+local.sum(axis=1)[:, None])*(ch.area/(12*ch.area.sum()))[:, None]
    return np.bincount(f.ravel(), values.ravel(), minlength=ch.n)


def coefficients(ch, family, common, direction, error):
    """Worst increase of mean squared error at alpha >= 0 is a*z*z+b*z.

    Each candidate has an independent interval of +/- error per vertex.
    Maximize the linear term analytically with the signs of M*direction.
    The quadratic term does not depend on the chosen target.
    """
    md = mass(ch, direction)
    a = direction@md
    b = 2*(np.max((common-family)@md)+error*np.abs(md).sum())
    return float(a), float(b)


def shorten(ch, family, common, proposed, *, error):
    if type(error) not in (float, int) or not math.isfinite(error) or error < 0.:
        raise ValueError("unknown numerical uncertainty")
    all_q = bounds(ch, family, error)
    family = np.asarray(family)
    pair = np.array([common, proposed], dtype=float)
    if pair.shape != (2, ch.n) or not np.isfinite(pair).all():
        raise ValueError("bad field")
    start, end = pair
    for b in pair:
        check_limits(ch, b)
    if max(witness(ch, all_q, start)) > 1e-9:
        raise ValueError("non-consensus start")
    d = end-start
    if not d.any():
        return start.copy(), 0.
    a, b = coefficients(ch, family, start, d, error)
    if not math.isfinite(a+b) or a <= 0.:
        raise ArithmeticError("degenerate line")
    t = min(1., max(0., -b/a))
    return start+t*d, t


class Quadratic:
    """A second epigraph, integrated on edges instead of minimizing a lumped error.

    RMS for all fields is constrained relative to the same previous plan. Sharing
    one column per edge avoids both a separate quadratic per target and a separate
    linear constraint for every combination of vertex errors.
    """
    def __init__(self, opt, family, common, error):
        import highspy as hp
        self.opt = opt
        ch, lp, field = opt.ch, opt.lp, opt.field
        pairs = ch.faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
        edges, k = np.unique(np.sort(pairs, axis=1), axis=0, return_inverse=True)
        w = np.bincount(k.ravel(), np.repeat(ch.area, 3))/(3*ch.area.sum())
        shape = field[edges].mean(axis=1)
        mid = common[edges].mean(axis=1)
        live = np.any(shape != 0, axis=1) | (mid != 0)
        self.weight = w[live]
        self.edge = edges[live]
        self.shape = shape[live]
        self.mid = mid[live]
        self.start = common
        self.family = family
        self.error = error
        # Column j is M times the jth unit movement. Only live rows enter the L1 bound.
        mat = np.column_stack([mass(ch, col) for col in field.T])
        base = mass(ch, common)
        idx = np.flatnonzero((base != 0) | np.any(mat != 0, axis=1)) if error else np.array([], int)
        add = len(idx)+len(self.edge)
        start = lp.getNumCol()
        if lp.addCols(add, np.zeros(add), np.zeros(add), np.full(add, hp.kHighsInf),
                      0, [], [], []) != hp.HighsStatus.kOk:
            raise ArithmeticError("quadratic epigraph")
        absolutes = np.arange(start, start+len(idx))
        self.cols = start+len(idx)+np.arange(len(self.edge))
        for i, abs_id in zip(idx, absolutes):
            ids = np.flatnonzero(mat[i])
            for s in (-1., 1.):
                opt.add_lower(np.r_[ids, abs_id], np.r_[s*mat[i, ids], 1.], s*base[i])
        for r in family:
            linear = (common-r)*2.
            opt.add_lower(np.r_[np.arange(opt.p), absolutes, self.cols],
                          np.r_[-linear@mat, np.full(len(idx), -2*error), -self.weight],
                          -linear@base)

    def cut(self, b):
        d = b-self.start
        co = coefficients(self.opt.ch, self.family, self.start, d, self.error)
        if sum(co) <= 1e-12:
            return 0
        mid = d[self.edge].mean(axis=1)
        old = np.asarray(self.opt.lp.getSolution().col_value)[self.cols]
        fail = np.flatnonzero(mid**2 > old+5e-14)
        if not len(fail):
            raise ArithmeticError("unresolved second moment")
        for j in fail:
            slope = 2*mid[j]
            v = self.shape[j]
            ids = np.flatnonzero(v)
            self.opt.add_lower(np.r_[ids, self.cols[j]], np.r_[-slope*v[ids], 1.],
                               -slope*self.mid[j]-mid[j]**2)
        return len(fail)


def dual_guard(ch, family, selected, *, common, limit, error, rounds=48):
    """Intersect pointwise, absolute and squared-error constraints on estimates."""
    from conditional import ConditionalLP, Alternative
    from decision import area_mean
    from surface import signed_rays
    for x in (limit, error):
        if type(x) not in (int, float) or not math.isfinite(x) or x < 0:
            raise ValueError("must declare both uncertainty and local sensitivity")
    if type(rounds) is not int or not 1 <= rounds <= 80:
        raise ValueError("invalid iteration count")
    if (np.asarray(selected).dtype.kind != "b" or np.shape(selected) != (len(family),)
            or not 0 < np.count_nonzero(selected) < len(family)):
        raise ValueError("must supply a true split")
    shorten(ch, family, common, common, error=error)
    family, selected = np.asarray(family), np.asarray(selected)
    q = bounds(ch, family[selected], error)
    other = bounds(ch, family[~selected], error)
    common = np.asarray(common)
    floor = area_mean(ch, common)
    rays = signed_rays(ch, q)
    if not np.any(rays.extreme):
        if floor > 1e-9:
            raise ArithmeticError("non-nested baseline")
        return np.zeros(ch.n), dict(rounds=0, mean_cuts=0, rms_cuts=0, shorten=0., lp_gap_mm=0.)
    alt = Alternative(ch, rays, family[~selected], error)
    lp = ConditionalLP(ch, rays, other, limit)
    lp.separate(alt, floor)
    second = Quadratic(lp, family, common, error)
    count1 = count2 = 0
    for k in range(1, rounds+1):
        raw = lp.solve()
        y = alt.gain(raw)
        fail = np.flatnonzero(y < floor-1e-10)
        for i in fail:
            count1 += lp.cut(alt, raw, i)
        n = second.cut(raw)
        count2 += n
        if len(fail) or n:
            continue
        result, t = shorten(ch, family, common, raw, error=error)
        check_limits(ch, result)
        if (area_mean(ch, result) < floor-1e-9 or alt.gain(result, check=True).min() < floor-1e-9
                or max(witness(ch, q, result)) > 1e-9 or max(witness(ch, other, result)) > limit+1e-9
                or sum(coefficients(ch, family, common, result-common, error)) > 1e-13):
            raise ArithmeticError("joint numerical check")
        return result, dict(rounds=k, mean_cuts=count1, rms_cuts=count2, shorten=t,
                            lp_gap_mm=area_mean(ch, raw)-area_mean(ch, result))
    raise ArithmeticError("no confirmed solution in the iteration budget")


def integer_line(ch, family, common, proposed, *, error):
    """Exact RMS-only upper step in the real line through the binary inputs.

    Return (quadratic numerator, linear numerator, positive denominator, fraction).
    A stack of triangle mid-edge quadratures gives the integer mass product. Only
    plain Python integers enter the comparison. The fraction is not a stored edit.
    """
    from fractions import Fraction
    family = np.asarray(family)
    bounds(ch, family, error)
    b, c = map(np.asarray, (proposed, common))
    if b.shape != (ch.n,) or c.shape != (ch.n,) or type(error) not in (float, int):
        raise ValueError("incompatible fields")
    def scale(flat):
        a = [float(x).as_integer_ratio() for x in flat]
        factor = max(w for _, w in a)
        return [u*(factor//w) for u, w in a], factor
    xy, _ = scale(ch.xy.ravel())
    x, y = xy[::2], xy[1::2]
    n = ch.n
    all_fields, unit = scale([*c, *b, error, *family.ravel()])
    first, last, err = all_fields[:n], all_fields[n:2*n], all_fields[2*n]
    variants = [all_fields[j:j+n] for j in range(2*n+1, len(all_fields), n)]
    d = [z-p for p, z in zip(first, last)]
    dm = [0]*n
    total = 0
    for i, j, k in ch.faces.tolist():
        size = (x[j]-x[i])*(y[k]-y[i])-(x[k]-x[i])*(y[j]-y[i])
        if size <= 0:
            raise ArithmeticError("nonpositive triangle area in binary inputs")
        total += size
        for p, q in ((i, j), (j, k), (k, i)):
            a = size*(d[p]+d[q])
            dm[p] += a
            dm[q] += a
    qa = sum(h*w for h, w in zip(d, dm))
    qb = 2*(err*sum(map(abs, dm))+max(sum((p-r)*w for p, r, w in zip(first, row, dm))
                                       for row in variants))
    denom = 12*total*unit**2
    t = Fraction(0) if not qa else max(Fraction(0), min(Fraction(1), Fraction(-qb, qa)))
    if qa < 0 or t*(t*qa+qb) > 0:
        raise ArithmeticError("invalid quadratic")
    return qa, qb, denom, t
