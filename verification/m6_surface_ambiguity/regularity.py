"""Further checks on surface orientation and small-scale shape. Research only."""
from pathlib import Path
import sys
import math
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from independent import angle, normals
from matched import solve, triangle_quality


def normal_change(data, b):
    x, f, _, count = data
    sel = f[:count]
    cur = x[:, :3]
    goal = cur.copy()
    goal[:, 2] += x[:, 3]
    after = cur.copy()
    after[:, 2] += b
    a, b0, c = goal[sel].transpose(1, 0, 2)
    area = np.linalg.norm(np.cross(b0-a, c-a), axis=1)*.5
    prev, final, want = [normals(t, sel) for t in (cur, after, goal)]
    stats = {}
    for name, u, v in (("initial", prev, want), ("motion", prev, final), ("residual", final, want)):
        d = angle(u, v)
        stats[name] = dict(mean_deg=float(np.average(d, weights=area)),
                           rms_deg=math.sqrt(np.average(d*d, weights=area)),
                           peak_deg=float(d.max()))
    change = angle(final, want)-angle(prev, want)
    stats["regressed_mm2"] = float(area[change > 1e-7].sum())
    stats["max_regression_deg"] = float(max(0., change.max()))
    stats["final_shape"] = triangle_quality((np.column_stack((after, x[:, 3])), f, data[2], count))
    return stats


def objective(d, *, mass=1., slope=0., motion=0., gain=0., power=0., band=.105):
    """Mixed objective over the target surface area. Weights are design choices.

    mass*||r-b||_L2^2 + slope*||grad(r-b)||_L2^2 +
    motion*||grad b||_L2^2 - 2*gain*integral b.
    Mass may optionally be weighted by 1/(band+mean(|r|))**power.
    Gradients are in the xy domain, not a measurement of normal angle.
    """
    ch, q, motion_basis, _, _, _, area = d
    f = ch.faces[:len(area)]
    B, base = motion_basis[f], q[f]
    weight = area*1000.
    mass_factor = (band+np.mean(abs(base), axis=1))**(-power)
    P = B+B.sum(axis=1)[:, None, :]
    P *= (weight*mass*mass_factor/12.)[:, None, None]
    hessian = np.einsum("ijk,ijl->kl", P, B)
    cost = -np.einsum("ijk,ij->k", P, base)
    cost -= gain*np.einsum("i,ijk->k", weight/3., B)
    G = np.einsum("ijk,ikl->ijl", ch.grad[:len(f)], B)
    slopes = np.einsum("ijk,ik->ij", ch.grad[:len(f)], base)
    P = weight[:, None, None]*G
    hessian += (slope+motion)*np.einsum("ijk,ijl->kl", P, G)
    cost -= slope*np.einsum("ijk,ij->k", P, slopes)
    return cost, hessian


def elastic(d, **kwargs):
    return solve(d, *objective(d, **kwargs))


def with_normal_guard(d, divisions=12, reserve=1e-5, *, cap_deg=None):
    """Inscribed cone around each target normal, with a vertex at the old normal.

    Initial and target are unnormalized normals u=(-grad z,1), v=(-grad(z+q),1).
    Inscribe a polygon in the allowed circular cross-section on the plane
    perpendicular to v. Use homogeneous inequalities, valid throughout a linear
    motion. A reserve on nonzero slopes compensates for numerical fit only.
    """
    if divisions < 4 or not 0 <= reserve < .1:
        raise ValueError("normal cone discretization")
    ch, q, motion_basis, mat, low, high, area = d
    mask = (np.arange(len(ch.faces)) < len(area) if cap_deg is not None
            else nonzero_faces(ch.faces, motion_basis))
    positions = np.flatnonzero(mask)
    f = ch.faces[positions]
    grad = ch.grad[positions]
    z = ch.start_z
    g = np.einsum("ijk,ik->ij", grad, z[f])
    r = np.einsum("ijk,ik->ij", grad, q[f])
    unit = lambda x: x/np.linalg.norm(x, axis=1)[:, None]
    U = np.column_stack((-g, np.ones(len(g))))
    N = unit(np.column_stack((-g-r, np.ones(len(g)))))
    depth = (N*U).sum(axis=1)
    if depth.min() <= 0.:
        raise ValueError("target angle is obtuse")
    tangent = U-depth[:, None]*N
    height = np.linalg.norm(tangent, axis=1)
    moving = np.einsum("ijk,ikl->ijl", grad, motion_basis[f])
    zero = height < 1e-10
    fixed = moving[zero].reshape(-1, motion_basis.shape[1])
    take = ~zero
    T = unit(tangent[take])
    normal = N[take]
    S = np.cross(normal, T)
    h = height[take]
    angle = (np.arange(divisions)*2+1)*math.pi/divisions
    k = math.cos(math.pi/divisions)
    axes = np.cos(angle)[None, :, None]*T[:, None, :]+np.sin(angle)[None, :, None]*S[:, None, :]
    radius = h.copy()
    if cap_deg is not None:
        if not 0. < cap_deg < 90.:
            raise ValueError("endpoint angular ceiling")
        radius = np.minimum(radius, depth[take]*math.tan(math.radians(cap_deg)))
    walls = axes-(k*radius/depth[take])[:, None, None]*normal[:, None, :]
    blocks = -np.einsum("ijk,ikl->ijl", walls[:, :, :2], moving[take])
    # Margin proportional to local action, so that stationary faces can tie.
    blocks += reserve*motion_basis[f[take]].sum(axis=1)[:, None, :]
    new = blocks.reshape(-1, mat.shape[1])
    rhs = h[:, None]*np.maximum(0., k-np.cos(angle))[None, :] + k*(radius-h)[:, None]
    # If the endpoint must also meet a tighter absolute cap, the old normal
    # remains in the original cone. Only this relative condition holds on
    # the entire path.
    return (ch, q, motion_basis, np.vstack((mat, fixed, new)),
            np.r_[low, np.zeros(len(fixed)), np.full(len(new), -np.inf)],
            np.r_[high, np.zeros(len(fixed)), rhs.ravel()], area)


def nonzero_faces(f, basis):
    return np.any(np.any(basis != 0., axis=1)[f], axis=1)
