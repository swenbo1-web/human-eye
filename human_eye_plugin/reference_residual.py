"""Footprint-only quality and lower bounds for a historical, axial comparison.

These figures use a continuous affine field over the registered triangles.
They are not a strength request, a fitted healthy target or an edit permit.
"""
from math import fsum, isfinite

import numpy as np

from ._strip_geometry import require

TOLERANCE_MM = .105


def _cap(rows, level):
    """Fraction of each triangle where the signed affine field is strictly above level."""
    a,b,c = np.sort(rows,axis=1).T
    fraction = (a > level).astype(float)
    peak = (b <= level) & (level < c)
    fraction[peak] = ((c[peak]-level)/(c[peak]-a[peak]))*((c[peak]-level)/(c[peak]-b[peak]))
    base = (a <= level) & (level < b)
    fraction[base] = 1.-((level-a[base])/(b[base]-a[base]))*((level-a[base])/(c[base]-a[base]))
    return fraction


def excess_area_mm2(rows, areas, tolerance=TOLERANCE_MM):
    """Area on the historical surface, counting both tails outside the allowed band."""
    require(np.shape(rows)==(len(areas),3) and isfinite(tolerance) and tolerance>0
            and np.isfinite(rows).all() and np.isfinite(areas).all() and np.all(areas>0), "invalid_area")
    fractions = _cap(rows,tolerance)+_cap(-rows,tolerance)
    require(np.all((-1.e-12<=fractions) & (fractions<=1.+1.e-12)), "invalid_area")
    return float(np.clip(fractions,0.,1.) @ areas)


def assess_residual(*, before, remaining, moving, faces, historical_areas_mm2, scope):
    """A lower bound is necessary. It is not a certificate of feasibility."""
    d0, d1 = before[faces], remaining[faces]
    active = before[moving]
    require(len(moving)>0 and len(set(moving))==len(moving)
            and len(faces)>0 and not set(moving).difference(faces.ravel())
            and (min(active)>0 or max(active)<0), "mixed_change")
    fixed = np.setdiff1d(faces.ravel(),moving)
    require(np.array_equal(before[fixed],remaining[fixed]) and
            (not len(fixed) or np.max(abs(before[fixed]))<=scope.repeat_mm) and
            np.all(abs(d1)<=abs(d0)+1.e-9) and np.all(d0*d1>=-1.e-12), "invalid_estimate")
    # Extremal residuals of an affine function on a triangle occur at vertices.
    # Even ignoring bends, visibility, and the choice of a common scale, every
    # vertex outside the reference band must cover at least this distance.
    needed = np.maximum(0.,abs(active)-TOLERANCE_MM)
    total, peak = fsum(needed), float(np.max(needed))
    limits = dict(peak_mm=scope.peak_mm, total_mm=scope.total_mm)
    minimum = dict(peak_mm=peak, total_mm=total)
    shortfall = {k:max(0.,minimum[k]-v) for k,v in limits.items()}
    blocked = [k for k,v in shortfall.items() if v>1.e-9]
    maximum = float(np.max(abs(d1)))
    if maximum<=TOLERANCE_MM:
        require(not blocked, "contradictory_limits")
        status="within_reference_tolerance"
    elif blocked:
        status="partial_only_under_limits"
    else:
        status="outside_tolerance_feasibility_unknown"
    return dict(status=status, reference="designated_history", extent="affected_faces_only",
                direction_toward_reference="toward_front_camera" if min(active)>0 else "away_from_front_camera",
                tolerance_mm=TOLERANCE_MM, before_max_mm=float(np.max(abs(d0))),
                remaining_max_mm=maximum, limits=limits, necessary_minimum=minimum,
                shortfall=shortfall, insufficient_limits=blocked,
                before_excess_mm2=excess_area_mm2(d0,historical_areas_mm2),
                remaining_excess_mm2=excess_area_mm2(d1,historical_areas_mm2))
