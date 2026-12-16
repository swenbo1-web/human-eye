"""Second research candidate. Replace separate face rotations by a shared-edge bound.

No new measurement, correspondence, edit scope or action. Refuse a steep
initial chart when the sufficient condition itself is not applicable.
"""
import math
import numpy as np

from surface import bounds, signed_rays, benefit, witness


class Inconclusive(Exception):
    pass


def _matrix(ch, z, rays):
    """Mixed triangles have one coupled amplitude per consistent component."""
    x, g = rays.extreme, rays.group
    p = int(g.max())+1
    affected = np.any(x[ch.faces] != 0, axis=1)
    pairs = ch.sides[affected[ch.sides].any(axis=1)]
    todo = np.unique(np.r_[np.flatnonzero(affected), pairs.reshape(-1)])
    if len(todo) > 2048 or p > 1024:
        raise Inconclusive("illustrative LP budget")
    inv = np.full(len(ch.faces), -1, dtype=int)
    inv[todo] = np.arange(len(todo))
    ii, jj = inv[pairs].T
    f = ch.faces[todo]
    base = np.einsum("ijk,ik->ij", ch.grad[todo], z[f])
    slopes = np.zeros((len(todo), 2, p))
    for k in range(3):
        v = f[:, k]
        mask = np.flatnonzero(x[v] != 0)
        slopes[mask, :, g[v[mask]]] += ch.grad[todo[mask], :, k]*x[v[mask], None]

    # Adjacent continuous graphs have identical slope along their common edge.
    # Only the perpendicular component contributes to the gradient jump.
    shared = np.array([sorted(set(ch.faces[i]).intersection(ch.faces[j]))
                       for i, j in pairs], dtype=int).reshape(-1, 2)
    e = ch.xy[shared[:, 1]]-ch.xy[shared[:, 0]]
    normal = np.column_stack((-e[:, 1], e[:, 0]))/np.linalg.norm(e, axis=1)[:, None]
    jump0 = ((base[ii]-base[jj])*normal).sum(axis=1)
    jump = np.einsum("ij,ijk->ik", normal, slopes[ii]-slopes[jj])
    n = np.column_stack((-base, np.ones(len(todo))))
    initial = np.arctan2(np.linalg.norm(np.cross(n[ii], n[jj]), axis=1),
                         (n[ii]*n[jj]).sum(axis=1))
    theta = np.minimum(np.pi-1e-6, initial+math.radians(ch.bend)-2e-7)
    limit = 2*np.tan(theta*.5)
    if np.any(limit < np.abs(jump0)):
        raise Inconclusive("shared-edge sufficient bound already too large")
    # n_0 dot n_t must remain positive. Both sides are affine in t.
    guard = np.einsum("ij,ijk->ik", base, slopes)
    inside = np.flatnonzero(affected[todo])
    lo_orient = 1e-6-(n[inside]**2).sum(axis=1)
    cost = np.bincount(g[x != 0], abs(x[x != 0]))
    mat = np.vstack([jump, guard[inside], cost])
    lower = np.r_[-limit-jump0, lo_orient, 0.]
    upper = np.r_[limit-jump0, np.full(len(inside), np.inf), ch.total]
    return mat, lower, upper


def solve_hinge(chart, z, family, *, error_mm=0.):
    """Maximize area-integrated strict depth benefit in the shared-edge restriction.

    Returned floating values are research proposals. Use independent checks
    on the actual representation before drawing conclusions about a trajectory.
    """
    import highspy as hp
    z = np.asarray(z, dtype=float)
    if z.shape != (chart.n,) or not np.isfinite(z).all():
        raise ValueError("height mismatch")
    q = bounds(chart, family, error_mm)
    rays = signed_rays(chart, q)
    if not rays.extreme.any():
        return rays.extreme.copy()
    mat, low, high = _matrix(chart, z, rays)
    obj = -1000.*benefit(chart, rays, True)
    lp = hp.Highs()
    for k, v in (("output_flag", False), ("threads", 1), ("random_seed", 0),
                 ("solver", "simplex"), ("primal_feasibility_tolerance", 1e-9),
                 ("dual_feasibility_tolerance", 1e-9)):
        if lp.setOptionValue(k, v) != hp.HighsStatus.kOk:
            raise Inconclusive("LP configuration")
    cols = len(obj)
    r, c = np.nonzero(mat)
    ptr = np.r_[0, np.cumsum(np.bincount(r, minlength=len(mat)))]
    ok = hp.HighsStatus.kOk
    if (lp.addCols(cols, obj, np.zeros(cols), np.ones(cols), 0, [], [], []) != ok
            or lp.addRows(len(mat), low, high, len(c), ptr, c, mat[r, c]) == hp.HighsStatus.kError
            or lp.run() != ok or lp.getModelStatus() != hp.HighsModelStatus.kOptimal):
        raise Inconclusive("LP not solved")
    f = np.clip(np.asarray(lp.getSolution().col_value), 0., 1.)
    b = rays.extreme*f[np.maximum(0, rays.group)]
    if np.sum(abs(b)) > chart.total:
        b *= chart.total/np.sum(abs(b))
    value = mat@f
    if (not np.isfinite(b).all() or (value < low-1e-8).any() or (value > high+1e-8).any()
            or np.any(b[~chart.free]) or np.max(abs(b)) > chart.peak+1e-9
            or max(witness(chart, q, b)) > 1e-9):
        raise Inconclusive("feasibility check")
    return b
