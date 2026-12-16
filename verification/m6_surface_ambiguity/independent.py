"""Independent polygon clipping and integration. No optimizer imports."""
from fractions import Fraction
import math
import numpy as np


def clip(poly, side):
    """Half-plane cut in the unit barycentric chart. Coordinates may be rational."""
    if not poly:
        return []
    out = []
    u, a = poly[-1], side(poly[-1])
    for v in poly:
        b = side(v)
        if (a > 0) != (b > 0):
            t = a/(a-b)
            out.append(tuple(x+t*(y-x) for x, y in zip(u, v)))
        if b > 0:
            out.append(v)
        u, a = v, b
    return out


def parts(poly):
    for i in range(2, len(poly)):
        a, b, c = poly[0], poly[i-1], poly[i]
        fraction = abs((b[0]-a[0])*(c[1]-a[1]) - (c[0]-a[0])*(b[1]-a[1]))
        if fraction:
            yield fraction, (a, b, c)


def triangle(r, b, threshold=0):
    """Peak distance out of the no-overshoot interval, peak absolute loss and its area.

    Clip first by old residual, then by new residual for the extrema.
    Area uses exact planar cuts for |r-b| > |r| + threshold.
    """
    base = [(0, 0, r[0], b[0]), (1, 0, r[1], b[1]), (0, 1, r[2], b[2])]
    candidates = base[:]
    fraction = 0
    for sign in (-1, 1):
        pre = clip(base, lambda v: sign*v[2])
        candidates.extend(pre)
        for post in (-1, 1):
            candidates.extend(clip(pre, lambda v: post*(v[2]-v[3])))
        large = clip(base, lambda v: sign*v[3]-threshold)
        bad = clip(large, lambda v: sign*(v[3]-2*v[2])-threshold)
        fraction += sum(w for w, _ in parts(bad))
    gap = max(max(0, step-max(0, q), min(0, q)-step) for _, _, q, step in candidates)
    harm = max([0] + [abs(q-step)-abs(q) for _, _, q, step in candidates])
    return gap, harm, fraction


def rational_triangle(r, b):
    return triangle([Fraction(float(x)) for x in r], [Fraction(float(x)) for x in b])


def integral(rows):
    # Integral on each normalized triangle by a two-sided polygon fan.
    out = np.abs(rows.mean(axis=1))
    mixed = (rows.min(axis=1) < 0) & (rows.max(axis=1) > 0)
    for i in np.flatnonzero(mixed):
        a, b, c = rows[i].tolist()
        poly = [(0, 0, a), (1, 0, b), (0, 1, c)]
        out[i] = sum(w*sum(abs(v[2]) for v in vs)/3 for sign in (-1, 1)
                     for w, vs in parts(clip(poly, lambda v: sign*v[2])))
    return out


def depth_metrics(faces, area, h):
    corners = h[faces]
    # Mid-edge quadrature integrates any quadratic exactly, including h^2.
    m = (corners+corners[:, [1, 2, 0]])*.5
    rms = math.sqrt(float(np.average((m*m).mean(axis=1), weights=area)))
    return float(np.average(integral(corners), weights=area)), rms


def losses(faces, area, r, b, threshold=1e-9):
    """No inference from sample positions. Direct half-plane cuts for nontrivial faces."""
    rv, bv = r[faces], b[faces]
    potentially = np.max(abs(bv), axis=1) > 0.
    # When old, new, and correction all have the same sign on the full face,
    # neither overshoot nor degradation can occur. This test is sufficient only.
    for s in (-1., 1.):
        potentially &= ~(((s*bv >= 0) & (s*(rv-bv) >= 0)).all(axis=1))
    index = np.flatnonzero(potentially)
    gap = peak = bad_area = 0.
    witness = -1
    for k in index:
        g, h, w = triangle(rv[k].tolist(), bv[k].tolist(), threshold)
        gap = max(gap, float(g))
        if h > peak:
            peak, witness = float(h), int(k)
        bad_area += w*area[k]
    return dict(outside_mm=gap, harm_mm=peak, face=witness,
                harm_mm2=float(bad_area), harm_ratio=float(bad_area/area.sum()))


def score(faces, area, r, b, threshold=1e-9):
    aa, rr = depth_metrics(faces, area, r)
    za, zr = depth_metrics(faces, area, r-b)
    return dict(mae_mm=za, rms_mm=zr, mae_gain_mm=aa-za, rms_gain_mm=rr-zr,
                **losses(faces, area, r, b, threshold))


def normals(xyz, faces):
    x, y, z = xyz[faces].transpose(1, 0, 2)
    n = np.cross(y-x, z-x)
    return n/np.linalg.norm(n, axis=1)[:, None]


def angle(u, v):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(u, v), axis=1), (u*v).sum(axis=1)))


def path_check(chart, z, correction, fractions=(.125, .25, .5, .75, 1.)):
    """Independent discrete pose checks. The analytic bound also covers all t in [0,1]."""
    left, right = chart.sides.T
    old = normals(np.column_stack((chart.xy, z)), chart.faces)
    old_bend = angle(old[left], old[right])
    bend = turn = 0.
    for s in fractions:
        # z is world elevation. Positive correction moves toward the front camera.
        trial = normals(np.column_stack((chart.xy, z+s*correction)), chart.faces)
        bend = max(bend, float((angle(trial[left], trial[right])-old_bend).max(initial=0.)))
        turn = max(turn, float(angle(trial, old).max(initial=0.)))
    return dict(added_deg=bend, rotation_deg=turn, peak_mm=float(abs(correction).max()),
                total_mm=float(abs(correction).sum()), moved=int(np.count_nonzero(correction)),
                fixed_moves=int(np.count_nonzero(correction[~chart.free])))
