"""Read-only geometric context for confirmed current points, without a reference.

The fit describes one possible mathematical continuation. Large signed residuals
can be intentional shape. This module never emits an edit target or permission.
"""
from math import cos, pi, sin

import numpy as np

from ._strip_geometry import Unproved, require
from .current_point_handoff import _Reject
from .local_refine_current_point import in_region
from .reference_snapshot import INVALID, RESOLUTION_MM, open_snapshot

BASE = dict(schema="m6.current_context.v1", read_only=True, writes=0,
            geometry_edit_authorized=False, historical_correspondence="unknown",
            repair_direction=None, target_surface=None, repair_boundary=None,
            strength_mm=None, health="unknown", evidence="registered_snapshot")


def fit_rings(samples, centre_depth_mm):
    """Test all three rings and four spatial folds. Coordinates have unit outer radius."""
    require(len(samples) == 36 and len(set(q["triangle"] for q in samples)) >= 8
            and all(len(set(q["triangle"] for q in samples if q["ring"] == r)) >= 3
                    for r in range(3)), "too_few_independent_faces")
    xy = np.asarray([q["relative"] for q in samples], dtype=float)
    z = np.asarray([q["depth_mm"] for q in samples], dtype=float) - centre_depth_mm
    x, y = xy.T
    design = np.column_stack((np.ones(len(z)), x, y, x*x, x*y, y*y))
    require(np.isfinite(design).all() and np.isfinite(z).all(), "nonfinite_ring")
    ring = np.array([q["ring"] for q in samples])
    quadrant = np.array([q["quadrant"] for q in samples])
    models = []
    errors = {"ring": [], "quadrant": []}
    for field, masks in (("all", [np.zeros(len(z), dtype=bool)]),
                         ("ring", [ring == j for j in range(3)]),
                         ("quadrant", [quadrant == j for j in range(4)])):
        for index, hold in enumerate(masks):
            coef, _, rank, singular = np.linalg.lstsq(design[~hold], z[~hold], rcond=None)
            require(rank == 6 and singular[0] <= 100*singular[-1], "ill_conditioned_surface")
            model = dict(omitted=field if field != "all" else None, index=index,
                         centre_delta_mm=float(-coef[0]), condition=float(singular[0]/singular[-1]))
            if field != "all":
                err = abs(design[hold] @ coef-z[hold])
                errors[field].extend(err.tolist())
                model["held_max_mm"] = float(max(err))
            models.append(model)
    low = min(m["centre_delta_mm"] for m in models)
    high = max(m["centre_delta_mm"] for m in models)
    p90 = {k: float(np.quantile(v, .9)) for k, v in errors.items()}
    threshold = 2*RESOLUTION_MM + p90["quadrant"]
    sign = 1 if low > threshold else -1 if high < -threshold else 0
    return dict(centre_minus_fit_mm=models[0]["centre_delta_mm"],
                centre_range_mm=[low, high], heldout_p90_mm=p90,
                threshold_mm=threshold, fits=models, review_sign=sign,
                status="review_shape" if sign else "inconclusive")


def _ring_samples(surface, point, box, row):
    u, v = point["pixel"]
    pitch = min(box[2]-box[0], box[3]-box[1])/13
    reach = min(u-box[0], box[2]-u, v-box[1], box[3]-v)
    radius = min(3.5*pitch, .999*reach)
    row.update(radius_px=radius, radius_mm=radius*surface.front.step*1000)
    require(radius >= 2*pitch, "insufficient_box_extent")
    origin = np.array([u, v])
    component = surface.connected(point["triangle"], origin-radius, origin+radius)
    for ring, size in enumerate((.5, .75, 1.)):
        for j in range(12):
            # An offset of 7.5 degrees keeps samples off quadrant boundaries.
            angle = pi / 24 * ((1 + 4*j + 2*ring) % 48)
            offset = [size*cos(angle), size*sin(angle)]
            pixel = [u+radius*offset[0], v+radius*offset[1]]
            require(in_region(pixel, box), "ring_outside_region")
            face, w, depth, side, side_z = surface.dual_hit(pixel)
            require(face in component and surface.slots[face] == point["material_slot"],
                    "different_surface_component")
            row["samples"].append(dict(ring=ring, quadrant=int(angle*2/pi), relative=offset,
                       pixel=pixel, triangle=face, barycentric=w.tolist(), depth_mm=1000*depth,
                       oblique_pixel=side.tolist(), oblique_depth_mm=1000*side_z))


def analyse_current(**owner_snapshot):
    """Read a sealed R3 result. All inputs are private owner values for open_snapshot."""
    try:
        surface, points = open_snapshot(**owner_snapshot)
    except INVALID as error:
        reason = str(error) if isinstance(error, (Unproved, _Reject)) else "invalid_receipt"
        return dict(BASE, status="unknown", reason=reason, stations=[], priority_indices=[])
    stats = {key: view.rays for key, view in surface.views.items()}
    rows = []
    for i, point in enumerate(points):
        row = dict(index=i, primary=i == len(points)//2, pixel=point["pixel"],
                   triangle=point["triangle"], samples=[], review_sign=0)
        try:
            _ring_samples(surface, point, owner_snapshot["region_xyxy_px"], row)
            row.update(fit_rings(row["samples"], point["front"]["depth_m"]*1000))
        except Unproved as error:
            row.update(status="unknown", reason=str(error))
        except (np.linalg.LinAlgError, FloatingPointError):
            row.update(status="unknown", reason="unresolved_fit")
        rows.append(row)
    indices = [q["index"] for q in rows if q["review_sign"]]
    adjacent = [[a["index"], b["index"]] for a, b in zip(rows, rows[1:])
                if a["review_sign"] and a["review_sign"] == b["review_sign"]]
    return dict(BASE, status="review_shape" if indices else "inconclusive" if
                any(q["status"] == "inconclusive" for q in rows) else "unknown",
                measured=len(points), stations=rows, priority_indices=indices,
                adjacent=adjacent, adjacent_distinct=[pair for pair in adjacent
                    if rows[pair[0]]["triangle"] != rows[pair[1]]["triangle"]],
                verification_rays=stats, context_rays={k: v.rays-stats[k] for k, v in surface.views.items()},
                sign="positive means deeper than a local quadratic continuation",
                extent="sampled positions only", binding_sha256=owner_snapshot["binding_sha256"])


def review_summary(result):
    """Compact, ticket-free facts for a caller. Omit private receipts and geometry arrays."""
    keep = ("index", "primary", "status", "pixel", "triangle", "radius_mm", "reason",
            "centre_minus_fit_mm", "centre_range_mm", "heldout_p90_mm", "threshold_mm", "review_sign")
    return {**{k: v for k, v in result.items() if k not in ("binding_sha256", "stations")},
            "stations": [{k: row[k] for k in keep if k in row} for row in result["stations"]]}
