"""A conservative dihedral cone which always contains the unedited graph.

The oriented normal of a fixed-xy triangle is affine in its axial correction.
Rescale each incident normal by its immutable starting length. A rotated
octahedron is inscribed in the allowable half-angle cone with its first axis
along the original difference. At rest the bound is tight, even on steep faces.
"""
from itertools import product
import math
import numpy as np
from hinge import Inconclusive


def _unit(a):
    return a/np.linalg.norm(a, axis=1)[:, None]


def cone(ch, z, rays):
    x, g = rays.extreme, rays.group
    p = int(g.max())+1
    affected = np.any(x[ch.faces] != 0, axis=1)
    links = ch.sides[affected[ch.sides].any(axis=1)]
    todo = np.unique(np.r_[np.flatnonzero(affected), links.reshape(-1)])
    if len(todo) > 2048 or p > 1024:
        raise Inconclusive("illustrative cone budget")
    ids = np.full(len(ch.faces), -1, int)
    ids[todo] = np.arange(len(todo))
    a, b = ids[links].T
    f = ch.faces[todo]
    start = np.einsum("ijk,ik->ij", ch.grad[todo], z[f])
    normal = np.column_stack((-start, np.ones(len(f))))
    norm = np.linalg.norm(normal, axis=1)
    N = normal/norm[:, None]
    D = np.zeros((len(todo), 2, p))
    for k in range(3):
        v = f[:, k]
        mask = np.flatnonzero(x[v] != 0)
        D[mask, :, g[v[mask]]] -= ch.grad[todo[mask], :, k]*x[v[mask], None]/norm[mask, None]

    diff, combo = N[a]-N[b], N[a]+N[b]
    d = np.linalg.norm(diff, axis=1)
    L = np.linalg.norm(combo, axis=1)
    if np.any(L <= 1.e-5) or ch.bend < .0001:
        raise Inconclusive("angle at precision limit")
    u = _unit(combo)
    # On a flat pair use the normal to the projected common edge. For all
    # other pairs the original difference and sum are perpendicular.
    along = diff.copy()
    for i in np.flatnonzero(d < 1e-9):
        h, k = sorted(set(f[a[i]]) & set(f[b[i]]))
        dx, dy = ch.xy[k]-ch.xy[h]
        along[i] = (-dy, dx, 0.)
    along -= (along*u).sum(axis=1)[:, None]*u
    along = _unit(along)
    tangent = _unit(np.cross(u, along))
    R = np.stack([along, tangent, u], axis=1)
    half_angle = np.arctan2(d, L)
    radius = np.tan(np.minimum(math.pi/2.-1e-6, half_angle+math.radians(ch.bend)*.5-1e-7))
    motion = D[a]-D[b]
    bound = radius[:, None]*np.einsum("ij,ijl->il", u[:, :2], D[a]+D[b])
    rows, rhs = [], []
    for signs in product((-1., 1.), repeat=3):
        vec = np.einsum("i,kij->kj", signs, R)
        rows.append(np.einsum("ij,ijl->il", vec[:, :2], motion)-bound)
        rhs.append(radius*L-(vec*diff).sum(axis=1))
    mat, h = np.vstack(rows), np.concatenate(rhs)
    if not np.isfinite(mat).all() or np.any(h < 0.):
        raise Inconclusive("initial orientation cone not established")
    active = affected[todo]
    direct = np.einsum("ij,ijl->il", -N[active, :2], D[active])
    price = np.bincount(g[x != 0], abs(x[x != 0]))
    system = np.vstack([mat, direct, price])
    return system, np.full(len(system), -np.inf), np.r_[h, np.full(len(direct), .999999), ch.total]
