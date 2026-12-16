"""Compact owner-side measurements for the model. Never an editing interface.

The only caller is review_region, immediately after its verified measurement
and optional scoped study. No file paths, input identifiers or live tickets
are needed here. Numbers describe one snapshot of one orthographic view.
"""
from math import dist, fsum, isfinite

from ._strip_geometry import require
from .reference_residual import TOLERANCE_MM
from .reference_snapshot import RESOLUTION_MM, VIEWS


def _number(x, digits=9):
    require(isfinite(x), "nonfinite_measurement")
    return round(float(x), digits) or 0.0


def _chord(values, positions):
    """Depth minus linear interpolation on the *actual* projected stations."""
    if len(values) == 1:
        return [None]
    span = positions[-1] - positions[0]
    require(span > 0, "invalid_span")
    result = [0.]
    for s, value in zip(positions[1:-1], values[1:-1]):
        t = (s - positions[0]) / span
        result.append((value - values[0]) - t * (values[-1] - values[0]))
    return result + [0.]


def _measure(profile, observation, context):
    line = profile.get("profile")
    points = [s["point"] for s in line["stations"]] if line else [profile["point"]]
    axis = line["image_axis"] if line else None
    view = observation["current"]["views"]["front"]
    primary = len(points) // 2
    step = 1000 * view["scale"] / view["full_resolution"][0]
    probes = observation["profile"]["stations"] if line else [observation["point"]["front"]]
    require(len(probes) == len(points) == len(context["stations"]) == (5 if line else 1)
            and profile["binding_sha256"] == context["binding_sha256"], "different_context")
    positions = [p["pixel"][int(axis == "y")] for p in points]
    depths = [1000 * p["front"]["depth_m"] for p in points]
    peer = [1000 * p["depth_m"] for p in probes]
    differences = _chord(depths, positions)
    peer_diff = _chord(peer, positions)
    rows = []
    for i, p in enumerate(points):
        proof = context["stations"][i]
        require(proof["pixel"] == p["pixel"] and proof["triangle"] == p["triangle"]
                and proof["index"] == i and proof["primary"] is (i == primary), "different_station")
        rows.append(dict(index=i, pixel=list(p["pixel"]), triangle=p["triangle"],
                         offset_mm=_number((positions[i] - positions[primary]) * step),
                         depth_mm=_number(depths[i]),
                         minus_chord_mm=_number(differences[i]) if line else None,
                         m4_depth_gap_mm=_number(abs(depths[i]-peer[i]), 12),
                         native_gap_mm=_number(max(p[v]["native_hit_error_mm"] for v in VIEWS), 12)))
    # These are agreement checks on the same asset, not an accuracy claim.
    gap = dist(profile["point"]["world_m"], observation["point"]["world_m"]) * 1000
    chord_check = None
    if line:
        # Endpoint interpolation is convex. Two readings each within e at all
        # stations can disagree on a chord residual by at most 2e.
        band = 2 * RESOLUTION_MM
        a, b = differences[primary], peer_diff[primary]
        relation = "deeper" if min(a,b) > band else "nearer" if max(a,b) < -band else "unresolved"
        chord_check = dict(primary_relative_to_endpoints=relation, comparison_band_mm=band,
                           max_m4_m6_gap_mm=_number(max(abs(x-y) for x,y in zip(differences,peer_diff)), 12))
    center = context["stations"][primary]
    fit = dict(status=center["status"], reason=center.get("reason"))
    if "centre_minus_fit_mm" in center:
        fit.update(minus_local_fit_mm=_number(center["centre_minus_fit_mm"]),
                   radius_mm=_number(center["radius_mm"]),
                   heldout_quadrant_p90_mm=_number(center["heldout_p90_mm"]["quadrant"]),
                   review_threshold_mm=_number(center["threshold_mm"]))
    return dict(region_xyxy_px=list(observation["request"]["region_xyxy_px"]),
                image_size_px=list(view["full_resolution"]), primary_index=primary,
                image_axis=axis, mm_per_px=_number(step, 12),
                span_mm=_number((positions[-1]-positions[0])*step) if line else None,
                stations=rows, match_limit_mm=RESOLUTION_MM, primary_world_gap_mm=_number(gap, 12),
                absolute_uncertainty_mm=None, chord_check=chord_check,
                primary_fit=fit, coverage="two_views_at_stations_only")


def _project_stations(current, old, points, report, candidate, scope):
    """Private summary for an already accepted analytical state of _study.

    The old and current surfaces have exactly the same projected coordinates.
    Only corners in the actual moving set follow the scaled depth difference.
    """
    moving = set(report["vertices"])
    faces = set(report["affected_faces"])
    require(not moving.intersection(scope.held) and moving.issubset(scope.licensed)
            and not moving.intersection(report["fixed_boundary"]), "invalid_estimate")
    change = []
    for pt, evidence in zip(points, report["stations"], strict=True):
        if pt["triangle"] not in faces or "current_minus_old_mm" not in evidence:
            change.append(None)
            continue
        terms = ((old.front.depth[v] - current.front.depth[v]) * w
                 for w, v in zip(pt["barycentric"], pt["ordered_vertices"], strict=True)
                 if v in moving)
        offset = fsum(terms) * 1000 * candidate["fraction"]
        require(abs(offset) <= candidate["peak_mm"]+1.e-9, "invalid_estimate")
        change.append(float(offset))
    return dict(depth_change_mm=change, fixed_control_points=len(scope.held),
                allowed_vertices=len(scope.licensed), repeat_mm=scope.repeat_mm,
                max_radius_mm=scope.radius_mm)


def _reference(report, study, current):
    rows = []
    if "stations" in report:
        for now, pair in zip(current["stations"], report["stations"], strict=True):
            require(now["triangle"] == pair["triangle"] and now["index"] == pair["index"],
                    "different_station")
            delta = pair.get("current_minus_old_mm")
            rows.append(dict(index=pair["index"], reason=pair["reason"],
                             current_minus_target_mm=_number(delta) if delta is not None else None,
                             licensed_corners=pair["matched_corners"]))
    ref = dict(status=study["status"], stage=report["stage"], reason=study.get("reason"),
               anchor_index=report.get("anchor"), stations=rows or None)
    if rows:
        ref.update(target="designated_history", tolerance_mm=TOLERANCE_MM)
    if "outside_mm2" in report:
        ref["projection"] = dict(extent=report["extent"],
                                 projected_mm2=_number(report["projected_mm2"]),
                                 outside_mm2=_number(report["outside_mm2"]),
                                 extended_faces=len(report["extended_faces"]),
                                 outside_vertices=len(report["outside_vertices"]))
    return ref


def _estimate(report, trial, bend_limit):
    r = trial["reference_residual"]
    q = report["sample_projection"]
    predicted, remaining = [], []
    for station, step in zip(report["stations"], q["depth_change_mm"], strict=True):
        predicted.append(None if step is None else _number(step))
        remaining.append(None if step is None else _number(station["current_minus_old_mm"] + step))
    bounds = {key: {k: _number(v) for k, v in r[key].items()}
              for key in ("limits", "necessary_minimum", "shortfall")}
    return dict(kind="analytical_only", direction=r["direction_toward_reference"],
                outcome=r["status"], fraction=trial["fraction"], peak_mm=_number(trial["peak_mm"]),
                total_mm=_number(trial["total_mm"]), **bounds,
                insufficient_limits=list(r["insufficient_limits"]),
                moving_vertices=len(report["vertices"]), affected_faces=len(report["affected_faces"]),
                fixed_vertices=report["fixed_count"], fixed_boundary_vertices=len(report["fixed_boundary"]),
                boundary_length_mm=_number(report["boundary_mm"]),
                max_boundary_gap_mm=_number(report["max_boundary_change_mm"]),
                fixed_control_points=q["fixed_control_points"], allowed_vertices=q["allowed_vertices"],
                repeat_mm=q["repeat_mm"], max_radius_mm=q["max_radius_mm"],
                max_added_bend_deg=_number(trial["max_added_bend_deg"]), bend_limit_deg=bend_limit,
                station_depth_change_mm=predicted, station_remaining_mm=remaining,
                before_rms_mm=_number(report["before_rms_mm"]), after_rms_mm=_number(trial["after_rms_mm"]),
                before_excess_mm2=_number(r["before_excess_mm2"]),
                remaining_excess_mm2=_number(r["remaining_excess_mm2"]),
                remaining_max_mm=_number(r["remaining_max_mm"]))


def _surface_numbers(profile, observation, context, study, bend_limit):
    """Format the four local results of one invocation, never accept remote reports."""
    data = dict(schema="m6.surface_numbers.v1", status="unknown", reason=context.get("reason"),
                read_only=True, geometry_edit_authorized=False, trial_authorized=False, writes=0,
                health="unknown", current=None, reference=None, estimate=None)
    require(context["read_only"] is True and context["geometry_edit_authorized"] is False
            and context["writes"] == 0, "invalid_context")
    if not context["stations"]:
        require(study is None, "unconfirmed_current")
        return data
    current = _measure(profile, observation, context)
    data.update(status="measured", reason="no_designated_reference", current=current,
                view="front_orthographic_top_left_px_x_right_y_down",
                positive_depth="away_from_front_camera", chord_is_target=False)
    if study is None:
        return data
    require(study["read_only"] is True and study["geometry_edit_authorized"] is False
            and study["trial_authorized"] is False and study["writes"] == 0, "invalid_study")
    report = study["report"]
    data["reference"] = _reference(report, study, current)
    data["reason"] = study.get("reason")
    if study["status"] == "bounded_estimate":
        require(study["binding_sha256"] == context["binding_sha256"]
                and report["stage"] == "complete"
                and study["candidate"]["geometry"] == "analytical_estimate_only",
                "different_study")
        data["estimate"] = _estimate(report, study["candidate"], bend_limit)
    else:
        require(study["status"] == "unknown" and study["candidate"] is None, "invalid_study")
    return data
