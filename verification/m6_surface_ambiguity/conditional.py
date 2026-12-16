"""Read-only conditional estimates with a pointwise and a whole-chart floor.

Reduces the question to convex feasibility for a finite declared family on one
material chart. No parsing of intent, trust or permissions. No Blender writes.
"""
import math
from pathlib import Path
import sys

import numpy as np
import highspy as hp

sys.path.insert(0, str(Path(__file__).resolve().parent))
import surface
from decision import area_mean, NUM
from independent import integral, parts, clip


def moment(rows):
    """Integral mean of sign(w)*barycentric on every triangle.

    Entry j is the j-th derivative of mean(abs(w)). At a zero face we
    take sign(0) = -1, a member of the subdifferential. Repeated and zero
    vertex values are allowed. No division across an edge of zero length.
    """
    i, j, k = np.argsort(rows, axis=1).T
    ids = np.arange(len(rows))
    a, c = rows[ids, i], rows[ids, k]
    out = np.repeat(np.where(c <= 0, -1/3, 1/3)[:, None], 3, axis=1)
    mixed = (a < 0) & (c > 0)
    if not mixed.any():
        return out
    idx = ids[mixed]
    # The vertex of the minority sign and the two other corners.
    first = rows[idx, j[idx]] >= 0
    u = np.where(first, i[idx], k[idx])
    v = j[idx]
    w = np.where(first, k[idx], i[idx])
    h = rows[idx, u]
    t, z = h/(h-rows[idx, v]), h/(h-rows[idx, w])
    s = np.sign(h)
    piece = 2*s*t*z/3
    out[idx, u] = -s/3+piece*(3-t-z)
    out[idx, v] = -s/3+piece*t
    out[idx, w] = -s/3+piece*z
    return out


def tiles(ch, field):
    """Cut once where the direction changes. Each interior has a fixed sign."""
    faces, maps, weights = [], [], []
    corners = np.eye(3)
    for face, area in zip(ch.faces, ch.area):
        x = field[face]
        if not x.any():
            continue
        if min(x) >= 0 or max(x) <= 0:
            faces.append(face)
            maps.append(corners if max(x) > 0 else -corners)
            weights.append(area)
            continue
        # Use barycentric coordinates as the reference triangle.
        for side in (-1, 1):
            for size, tri in parts(clip(list(corners), lambda v: side*np.dot(x, v))):
                faces.append(face)
                maps.append(side*np.asarray(tri))
                weights.append(area*size)
    return (np.asarray(faces, int).reshape(-1, 3), np.asarray(maps).reshape(-1, 3, 3),
            np.array(weights)/ch.area.sum())


class Alternative:
    """Lower bound on total MAE reduction for every possible wrong-side target.

    On a tile s*b is nonnegative. For h=s*b, max loss over vertex errors
    bounded by e occurs pointwise at v=s*r-e. Indeed |v|-|v-h| is nondecreasing
    in v. We may relax the coupling of errors across tiles (conservative).
    """
    def __init__(self, ch, selected, contrary, error):
        self.n = ch.n
        self.faces, self.maps, self.weight = tiles(ch, selected.extreme)
        self.v = np.einsum("ijk,tik->tij", self.maps, contrary[:, self.faces])-error
        self.old = np.array([surface.abs_integral_mean(x)@self.weight for x in self.v])

    def gain(self, b, *, check=False):
        h = np.einsum("ijk,ik->ij", self.maps, b[self.faces])
        if np.any(h < -NUM):
            raise ArithmeticError("effect changed sign at a fixed crossing")
        if check:
            return np.array([(integral(row)-integral(row-h))@self.weight for row in self.v])
        return self.old-np.array([surface.abs_integral_mean(row-h)@self.weight for row in self.v])

    def plane(self, b, i):
        """Linear upper support of the concave gain at b."""
        h = np.einsum("ijk,ik->ij", self.maps, b[self.faces])
        g = np.einsum("ijk,ij,i->ik", self.maps, moment(self.v[i]-h), self.weight)
        return np.bincount(self.faces.ravel(), g.ravel(), minlength=self.n)


class ConditionalLP:
    """Relax only the average-gain constraints, then add their supporting planes."""
    def __init__(self, ch, rays, other_q, limit):
        self.ch, self.rays = ch, rays
        gain = surface.benefit(ch, rays, strict=True)
        self.p = len(gain)
        x = rays.extreme
        live = np.flatnonzero(x)
        field = self.field = np.zeros((ch.n, self.p))
        field[live, rays.group[live]] = x[live]
        move = (x[ch.faces] != 0).any(axis=1)
        m = int(move.sum())
        cols = self.p+m
        max_angle = math.radians(ch.bend)
        self.lp = lp = hp.Highs()
        ok = hp.HighsStatus.kOk
        for k, v in (("threads", 1), ("output_flag", False), ("solver", "simplex"),
                     ("primal_feasibility_tolerance", 1e-10), ("dual_feasibility_tolerance", 1e-10),
                     ("random_seed", 0)):
            if lp.setOptionValue(k, v) != ok:
                raise RuntimeError("solver setup")
        if lp.addCols(cols, np.r_[-gain*1000., np.zeros(m)], np.zeros(cols),
                      np.r_[np.ones(self.p), np.full(m, max_angle)], 0, [], [], []) != ok:
            raise RuntimeError("solver columns")

        # Same cost, angular constraints and budgets as the earlier consensus.
        rows = []
        def add(a, high, aux=()):
            ids = np.flatnonzero(a)
            if not len(ids) and not aux and high >= 0.:
                return
            rows.append((ids.tolist()+[k for k, _ in aux],
                         a[ids].tolist()+[v for _, v in aux], float(high)))
        add(abs(field).sum(axis=0), ch.total)
        normals = np.einsum("ijk,ikl->ijl", surface._slope_constraints(ch)[move], field[ch.faces[move]])
        for j, directions in enumerate(normals):
            for d in directions:
                for side in (-1, 1):
                    add(side*d, 0., ((j+self.p, -1.),))
        fid = np.where(move, np.cumsum(move)-1+self.p, -1)
        for i, j in fid[ch.sides]:
            if min(i, j) >= 0:
                add(np.zeros(0), max_angle, ((int(i), 1.), (int(j), 1.)))
        # All excluded targets: allowed excess over the no-overshoot segment.
        for s in (-1, 1):
            cap = np.maximum(s*other_q, 0.).min(axis=0)+limit
            for j in live:
                add(s*field[j], cap[j])
        for i, j, u, v in surface.crossings(ch, other_q):
            k = np.flatnonzero((x[i] != 0) | (x[j] != 0))
            effect = (field[i[k]]*v[k, None]+field[j[k]]*u[k, None])/(u+v)[k, None]
            for row in effect:
                add(row, limit)
                add(-row, limit)

        idx, values, upper, start = [], [], [], [0]
        for js, vs, bound in rows:
            idx.extend(js)
            values.extend(1000.*np.array(vs))
            upper.append(bound*1000.)
            start.append(len(values))
        if lp.addRows(len(rows), np.full(len(rows), -hp.kHighsInf), upper,
                      len(values), start, idx, values) == hp.HighsStatus.kError:
            raise RuntimeError("solver rows")

    def add_lower(self, ids, a, lower):
        if self.lp.addRow(1000.*lower, hp.kHighsInf, len(ids), ids, a*1000.) == hp.HighsStatus.kError:
            raise ArithmeticError("support constraint")

    def separate(self, alt, target):
        """Disaggregate the epigraph over faces to avoid re-learning past cuts.

        mean gain = mean(h) - 2 * mean(max(0, h - positive_part(v))).
        Reserve one nonnegative deficit variable per ambiguous tile and goal.
        Discard always-zero tiles and eliminate always-linear ones.
        """
        self.dose = dose = np.einsum("ijk,ikl->ijl", alt.maps, self.field[alt.faces])
        maximum = dose.sum(axis=-1)
        if np.min(dose) < -NUM:
            raise ArithmeticError("inconsistent directions")
        per_face = dose.mean(axis=1)
        total = alt.weight@per_face
        self.index = []
        for row in alt.v:
            linear = row.max(axis=1) <= 0.
            curved = np.flatnonzero(~linear & np.any(row < maximum, axis=1))
            k = len(curved)
            start = self.lp.getNumCol()
            if k and self.lp.addCols(k, np.zeros(k), np.zeros(k), np.full(k, hp.kHighsInf),
                                     0, [], [], []) != hp.HighsStatus.kOk:
                raise ArithmeticError("deficit columns")
            corr = np.arange(start, start+k)
            self.index.append((curved, corr))
            coeff = total-2*(alt.weight[linear]@per_face[linear])
            self.add_lower(np.r_[np.arange(self.p), corr], np.r_[coeff, -2*alt.weight[curved]], target)

    def cut(self, alt, b, i):
        """Enforce all violated local deficit tangents, regardless of prior cuts."""
        ids, cols = self.index[i]
        h = np.einsum("ijk,ik->ij", alt.maps[ids], b[alt.faces[ids]])
        v = alt.v[i, ids]
        w = v-h
        d = (h.mean(axis=1)-surface.abs_integral_mean(v)+surface.abs_integral_mean(w))*.5
        deficits = np.array(self.lp.getSolution().col_value)[cols]
        fail = d > deficits+1e-12
        if not fail.any():
            raise ArithmeticError("no separating plane")
        p = (1/3-moment(w[fail]))*.5
        coefficients = np.einsum("ij,ijl->il", p, self.dose[ids[fail]])
        lower = d[fail]-(p*h[fail]).sum(axis=1)
        for col, c, rhs in zip(cols[fail], coefficients, lower):
            js = np.flatnonzero(c)
            self.add_lower(np.r_[js, col], np.r_[-c[js], 1.], rhs)
        return len(lower)

    def solve(self):
        lp = self.lp
        if lp.run() != hp.HighsStatus.kOk or lp.getModelStatus() != hp.HighsModelStatus.kOptimal:
            raise ArithmeticError("conditional LP unresolved")
        f = np.array(lp.getSolution().col_value[:self.p])
        if not np.isfinite(f).all() or np.min(f) < -1e-8 or np.max(f) > 1+1e-8:
            raise ArithmeticError("invalid amplitudes")
        return self.field@np.clip(f, 0., 1.)


def conditional(ch, family, selected, *, error, limit, common, floor="consensus", rounds=48):
    """A declared family and an explicit sensitivity bound are mandatory.

    The return value is a numerical estimate in memory. A convergence failure
    raises rather than silently substituting the last proposal. No right to use
    the bound or apply a result is ever implied.
    """
    for value in (error, limit):
        if type(value) not in (int, float) or value < 0. or not math.isfinite(value):
            raise ValueError("missing research bound")
    if type(rounds) is not int or not 1 <= rounds <= 100:
        raise ValueError("invalid iteration limit")
    all_q = surface.bounds(ch, family, error)
    sel = np.asarray(selected)
    if sel.shape != (len(family),) or sel.dtype.kind != "b" or not (sel.any() and not sel.all()):
        raise ValueError("missing groups")
    family = np.asarray(family)
    if not np.isfinite(common).all() or common.shape != (ch.n,):
        raise ValueError("invalid baseline")
    surface.check_limits(ch, common)
    if max(surface.witness(ch, all_q, common)) > NUM:
        raise ValueError("unsafe common estimate")
    target = {"none": None, "current": 0., "consensus": area_mean(ch, common)}[floor]
    q = surface.bounds(ch, family[sel], error)
    other_q = surface.bounds(ch, family[~sel], error)
    rays = surface.signed_rays(ch, q)
    if not np.any(rays.extreme):
        if area_mean(ch, common) > NUM:
            raise ArithmeticError("non-nested baseline")
        return rays.extreme.copy(), dict(rounds=0, worst_gain=0., cuts=0)
    alt = Alternative(ch, rays, family[~sel], error)
    opt = ConditionalLP(ch, rays, other_q, limit)
    if target is not None:
        opt.separate(alt, target)
    cuts = 0
    for j in range(1, rounds+1):
        b = opt.solve()
        y = alt.gain(b)
        fail = [] if target is None else np.flatnonzero(y < target-NUM/10)
        if not len(fail):
            surface.check_limits(ch, b)
            test = alt.gain(b, check=True)
            if (np.max(abs(y-test)) > NUM or (target is not None and np.min(test) < target-NUM)
                    or max(surface.witness(ch, q, b)) > NUM
                    or max(surface.witness(ch, other_q, b)) > limit+NUM
                    or area_mean(ch, b) < area_mean(ch, common)-NUM):
                raise ArithmeticError("conditional verification")
            return b, dict(rounds=j, cuts=cuts, worst_gain=float(np.min(test)))
        for i in fail:
            cuts += opt.cut(alt, b, i)
    raise ArithmeticError("conditional estimator did not converge")
