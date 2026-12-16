"""Advisory calculation for one owner-verified M6 axial estimate.

This file has no dependency on the experimental solvers. It accepts in-memory
values from a *trusted* M6 owner immediately after the original checks. It does
not authenticate receipts, accept model-selected identities, or operate a host.
The interval and area describe an ideal mathematical fraction of the registered
difference, not a saved key, measured noise, or a safe-to-execute operation.
"""
from fractions import Fraction
from math import ceil, isfinite
from operator import index

_SCALE = 10**10  # upward rounding for presentation, in mm
_MAX_FACES = 512


def _need(ok):
    if not ok:
        raise ValueError("unsupported evidence")


def _scalar(x):
    _need(isfinite(x) and abs(x) < 1e8 and not isinstance(x, bool))
    return Fraction(float(x))


def _negative_fraction(values):
    a, b, c = sorted(values)
    if a >= 0:
        return 0
    if c <= 0:
        return 1
    if b < 0:
        return 1-c*c/((c-a)*(c-b))
    return a*a/((b-a)*(c-a))


def _tails(r, fraction, active):
    """r and fraction are rationals. Active corners have positive r.

    Let A be the affine interpolation of only the active corner differences.
    Strict local loss is |r-kA|>|r|, equivalent a.e. to 2r-kA<0.
    Max loss is attained at a zero of r along a sign-changing edge.
    """
    _need(any(active))
    gain = [v*fraction if m else 0 for v, m in zip(r, active)]
    part = _negative_fraction([2*x-b for x, b in zip(r, gain)])
    peak = max([0]+[fraction*x*y/(y-x) for x, m in zip(r, active) if m
                    for y in r if y < 0])
    return part, peak


def _empty(reason):
    return dict(schema="m6.research.pointwise.v1", read_only=True, writes=0,
                geometry_edit_authorized=False, trial_authorized=False, health="unknown",
                status="unknown", reason=reason, axial=None)


def _evaluate(deltas, triangles, areas, moving, fraction, repeat):
    """Trusted unit conversion is complete before entry. Areas weight, not count."""
    _need(len(triangles) == len(areas) and 0 < len(triangles) <= _MAX_FACES and len(moving))
    _need(len(set(moving)) == len(moving) and 0 < fraction <= 1 and 0 < repeat < .105)
    free = set(moving)
    _need(all(type(i) is int and 0 <= i < len(deltas) for i in free))
    sign = 1 if deltas[moving[0]] > 0 else -1
    k = _scalar(fraction)
    limit = _scalar(repeat)
    cache, affected = {}, set()
    area = risk = peak = Fraction(0)
    count = 0
    for face, a in zip(triangles, areas, strict=True):
        _need(len(face) == 3 and len(set(face)) == 3)
        roles, r = [], []
        for j in face:
            i = index(j)
            _need(0 <= i < len(deltas))
            if i not in cache:
                q = sign*_scalar(deltas[i])
                _need(q > limit if i in free else abs(q) <= limit)
                cache[i] = q
            if i in free:
                affected.add(i)
            roles.append(i in free)
            r.append(cache[i])
        a = _scalar(a)
        _need(a > 0)
        w, e = _tails(r, k, roles)
        area += a
        risk += w*a
        peak = max(peak, e)
        count += int(w > 0)
    _need(affected == free and peak <= k*limit)
    out = _empty(None)
    out.update(status="ideal_fraction_only", axial=dict(
        axis="registered_front_depth", unit="mm", compared_to="designated_history",
        footprint_faces=len(areas), footprint_mm2=round(float(area), 8),
        any_distance_increase=bool(peak), faces_with_increase=count,
        area_with_increase_mm2=round(float(risk), 8),
        worst_increase_upper_mm=ceil(peak*_SCALE)/_SCALE,
        resolution_comparison_only_mm=float(repeat),
        meets_zero_increase_on_entire_footprint=not bool(peak),
        positive_common_fraction_can_meet_zero_increase=not bool(peak),
        accepted_error_budget_mm=None))
    return out


def review(verified):
    """Consume the owner's just-validated (current, target, primary, scope, study).

    Use None when the owner has not established a current point and a registered
    historical estimate. This offline research adapter can only return bounded
    advisory numbers or unknown. Do not expose this input contract to an agent.
    """
    if verified is None:
        return _empty("no_verified_estimate")
    import numpy as np
    from dataclasses import asdict
    from human_eye_plugin.reference_footprint import pair_delta
    from human_eye_plugin.reference_snapshot import digest
    try:
        current, old, _, scope, study = verified
        _need(study["status"] == "bounded_estimate" and study["read_only"] is True and
              not study["writes"] and study["trial_authorized"] is False and
              study["geometry_edit_authorized"] is False and study["health"] == "unknown" and
              study["source_scope_sha256"] == digest(asdict(scope)))
        scope.check(scope.pair_sha256, current, old, scope.region)
        r, c = study["report"], study["candidate"]
        _need(r["stage"] == "complete" and set(r["proof"]) == {"current", "historical", "estimated"}
              and c["geometry"] == "analytical_estimate_only"
              and c["type"] == "fraction_of_registered_axial_difference" and c["denominator"] == 64
              and type(c["numerator"]) is int and 1 <= c["numerator"] <= 64
              and c["fraction"] == c["numerator"]/64)
        ids, moving = r["affected_faces"], r["vertices"]
        _need(0 < len(ids) <= _MAX_FACES and set(moving) <= set(scope.licensed)
              and ids == np.flatnonzero(np.isin(current.faces, moving).any(axis=1)).tolist())
        faces = current.faces[ids]
        a, b, z = old.world[faces].transpose(1, 0, 2)
        areas = np.linalg.norm(np.cross(b-a, z-a), axis=1)*5.e5
        _need(abs(sum(areas)-r["comparison_area_mm2"]) <= 1.e-8)
        delta = pair_delta(current, old)
        _need(abs(c["peak_mm"]-c["fraction"]*max(abs(delta[moving]))) <= 1.e-9 and
              abs(c["total_mm"]-c["fraction"]*sum(abs(delta[moving]))) <= 1.e-8)
        return _evaluate(delta, faces, areas, moving, c["fraction"], scope.repeat_mm)
    except (AttributeError, KeyError, TypeError, ArithmeticError, ValueError, IndexError):
        return _empty("mismatched_or_unsupported_evidence")
