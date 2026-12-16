"""Offline trials under matched upper bounds. Positive free vertices only.

The target is explicit, the chart is a single graph, and every entry is in mm.
No grant of rights to add topology, trial, or commit any such result.
"""
from pathlib import Path
import sys
import math
import json

import highspy as hp
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from representation import split, control, metric, profiles
from surface import Chart, signed_rays, witness, separated, directional_caps
from hinge import _matrix, Inconclusive


def basis(data, peak, total, degrees, turn, *, directions=16, slack=0., oriented=False):
    """Column j describes the lift obtained by setting fraction j to 1."""
    x, f, free, count = data
    z, q = x[:, 2], x[:, 3]
    if min(q[free]) <= 0 or not 0. < turn < 90. or directions < 4:
        raise ValueError("positive one-direction study")
    ch = Chart(x[:, :2], f, free, peak=peak, total=total, bend=degrees)
    rays = (signed_rays(ch, q[None]) if slack == 0 else
            separated(directional_caps(ch, q[None], 1, slack)))
    ch.point_budget = slack
    ch.start_z = z.copy()
    group = rays.group
    if not rays.extreme.any():
        raise Inconclusive("no usable variables")
    if oriented:
        from oriented_hinge import cone
        mat, low, high = cone(ch, z, rays)
    else:
        mat, low, high = _matrix(ch, z, rays)
    motion = np.zeros((len(x), mat.shape[1]))
    live = np.flatnonzero(rays.extreme)
    motion[live, group[live]] = rays.extreme[live]
    active = np.flatnonzero((group[f] >= 0).any(axis=1))
    change = np.einsum("ijk,ikl->ijl", ch.grad[active], motion[f[active]])
    # d/dt of the unit normal has norm at most the norm of the slope change.
    # Inscribe a regular polygon inside the disk of admissible slope changes.
    alpha = 2.*np.pi*np.arange(directions)/directions
    axes = np.column_stack((np.cos(alpha), np.sin(alpha)))
    moves = np.einsum("ij,kjl->kil", axes, change).reshape(-1, len(motion[0]))
    bound = (math.radians(turn)-2e-7)*math.cos(math.pi/directions)
    mat = np.vstack([mat, moves])
    low = np.r_[low, np.full(len(moves), -np.inf)]
    high = np.r_[high, np.full(len(moves), bound)]
    vertices = np.column_stack((ch.xy, z+q))[f[:count]]
    v, w = vertices[:, 1]-vertices[:, 0], vertices[:, 2]-vertices[:, 0]
    area = .5*np.linalg.norm(np.cross(v, w), axis=1)
    return ch, q, motion, mat, low, high, area


def solve(d, cost, hessian=None):
    ch, q, motion, mat, low, high, area = d
    lp = hp.Highs()
    ok = hp.HighsStatus.kOk
    for k, v in (("output_flag", False), ("threads", 1), ("random_seed", 0),
                 ("primal_feasibility_tolerance", 1e-9), ("dual_feasibility_tolerance", 1e-9),
                 ("time_limit", 10.)):
        if lp.setOptionValue(k, v) != ok:
            raise Inconclusive("configuration")
    cols = len(cost)
    r, c = np.nonzero(mat)
    ptr = np.r_[0, np.cumsum(np.bincount(r, minlength=len(mat)))]
    if (lp.addCols(cols, cost, np.zeros(cols), np.ones(cols), 0, [], [], []) != ok
            or lp.addRows(len(mat), low, high, len(c), ptr, c, mat[r, c]) == hp.HighsStatus.kError):
        raise Inconclusive("matrix")
    if hessian is not None:
        c, r = np.nonzero(np.tril(hessian).T)
        ptr = np.r_[0, np.cumsum(np.bincount(c, minlength=cols))]
        if lp.passHessian(cols, len(c), hp.HessianFormat.kTriangular,
                          ptr, r, hessian[r, c]) != ok:
            raise Inconclusive("Hessian")
    if lp.run() != ok or lp.getModelStatus() != hp.HighsModelStatus.kOptimal:
        raise Inconclusive("optimization status: "+str(lp.getModelStatus()))
    f = np.clip(np.asarray(lp.getSolution().col_value), 0., 1.)
    b = motion@f
    if abs(b).sum() > ch.total:
        f *= ch.total/abs(b).sum()
        b = motion@f
    value = mat@f
    if (not np.isfinite(b).all() or (value < low-1e-8).any() or (value > high+1e-8).any()
            or np.any(b[~ch.free]) or abs(b).max() > ch.peak+1e-9
            or max(witness(ch, q[None], b)) > ch.point_budget+1e-9):
        raise Inconclusive("feasibility")
    return b


def propose(d, power=None, *, band=.105):
    ch, q, motion, mat, low, high, area = d
    faces = ch.faces[:len(area)]
    base = q[faces]
    B = motion[faces]
    if power is None:
        return solve(d, -1000.*np.einsum("i,ijk->k", area/3., B))
    # A positive weight per face, inversely related to local residual scale.
    # The unweighted case is the exact P1 surface-integrated squared error.
    weight = ((band+abs(base).mean(axis=1))**(-power))*area*1000./12.
    P = B+B.sum(axis=1)[:, None, :]
    P *= weight[:, None, None]
    hessian = np.einsum("ijk,ijl->kl", P, B)
    cost = -np.einsum("ijk,ij->k", P, base)
    return solve(d, cost, hessian)


def triangle_quality(data):
    x, f, _, _ = data
    v = x[f, :3]
    u = np.roll(v, -1, axis=1)-v
    length = np.linalg.norm(u, axis=2)
    a2 = np.linalg.norm(np.cross(u[:, 0], u[:, 1]), axis=1)
    s = (a2[:, None]/(length*np.roll(length, 1, axis=1))).min()
    return dict(min_angle_deg=math.degrees(math.asin(np.clip(s, 0., 1.))),
                min_altitude_mm=float((a2/length.max(axis=1)).min()),
                shortest_mm=float(length.min()))


def original():
    data = control(json.loads((HERE/"bound.json").read_bytes()))
    x, _, free, _ = data
    b = np.where(free, x[:, 3]*38/64., 0.)
    return data, b


def limits(before):
    return dict(peak=before["peak_mm"]-1e-6, total=before["total_mm"]-4e-6,
                degrees=before["added_deg"]-1e-5, turn=before["rotation_deg"]-1e-5)
