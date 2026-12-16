"""Operator-designated comparison of the 25 existing v4 measurement centres.

This lookup is a reason to remeasure one location. It never establishes a
live hit, a direction of restoration, a trustworthy target or a write scope.
No historical shape is inferred. There is no scene or model API here.
"""
from collections import Counter
from dataclasses import asdict
from math import dist

from ._strip_geometry import Unproved, require
from .assisted_focus import DECLINE, GRID_POLICY, menu_for
from .reference_footprint import pair_delta
from .reference_snapshot import RESOLUTION_MM, Surface, digest
from .registered_strip import _registered_pair
from .surface_reference import ReferenceIntent


def designation_id(designated):
    if designated is None:
        return None
    require(type(designated) is dict and set(designated) == {"registration", "intent"}
            and type(designated["intent"]) is ReferenceIntent, "explicit_designation_required")
    return digest([designated["registration"], asdict(designated["intent"])])


def load_designated(current, designated):
    """Verify the complete pair, even if the registered front pictures match."""
    key = designation_id(designated)
    require(key is not None, "explicit_designation_required")
    intent = designated["intent"]
    _, _, meshes, sources, cameras = _registered_pair(
        designated["registration"], intent.provenance, intent)
    require(digest(sources["current"]) == digest(current), "different_registered_current")
    return tuple(Surface(meshes[k], sources[k], cameras[k]) for k in ("current", "historical"))


def compare_centres(current, historical, region_xyxy_px):
    """Return a private audit. Only the suggested label may be given to an agent."""
    delta = pair_delta(current, historical)
    photo = current.source["views"]["front"]
    layout = menu_for("", photo["file"]["sha256"], region_xyxy_px, policy=GRID_POLICY)
    require(all(b <= n for b, n in zip(region_xyxy_px[2:], photo["full_resolution"])),
            "outside_registered_view")
    views = (current.front, current.side, historical.front, historical.side)
    before = [v.rays for v in views]
    rows, valid, reasons = [], [], Counter()
    for j, y in enumerate(layout["rows_y_px"]):
        for i, x in enumerate(layout["columns_x_px"]):
            label = layout["rows"][j][i]
            row = dict(label=label)
            rows.append(row)
            stage = "current"
            try:
                face, w, z, side, _ = current.dual_hit([x, y])
                stage = "historical"
                old_face, old_w, old_z, old_side, _ = historical.dual_hit([x, y])
                stage = "correspondence"
                require(face == old_face and dist(w, old_w) <= 1e-7, "different_material_point")
                mm = float(w @ delta[current.faces[face]])
                require(abs(mm - 1000*(z-old_z)) <= 1e-7, "depth_disagrees")
            except Unproved as exc:
                row["unknown"] = stage + "/" + str(exc)
                reasons[row["unknown"]] += 1
                continue
            row.update(triangle=face, current_minus_reference_mm=mm,
                       current_oblique_px=side.tolist(), reference_oblique_px=old_side.tolist())
            valid.append((abs(mm), label))
    valid.sort(reverse=True)
    # Numeric equality is not a preference. Do not quietly resolve it by row order.
    outcome = "no_correspondence"
    if valid:
        if valid[0][0] <= RESOLUTION_MM:
            outcome = "within_recheck_resolution"
        elif len(valid) > 1 and valid[0][0] - valid[1][0] <= 1e-9:
            outcome = "tied_peak"
        else:
            outcome = "remeasure"
    rays = [v.rays-start for v, start in zip(views, before)]
    require(len(rows) == 25 and all(0 <= r <= 25 for r in rays), "lookup_budget")
    return dict(schema="m4.designated_centres.v1", rows=rows, eligible=len(valid),
                unknown=dict(reasons), rays=rays, reason=outcome,
                suggested=valid[0][1] if outcome == "remeasure" else DECLINE,
                live_evidence=False, geometry_edit_authorized=False, writes=0)
