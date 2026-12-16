"""Tiny owner-side read-only explanation. Research, no public RPC.

Only call with the immutable verified tuples of host_audit.inspect_slot or
None. Input files, evidence IDs, session state and user decisions stay with
the owner. A note is not a target choice and cannot authorize a future call.
"""
from fractions import Fraction as F
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from compare_estimates import compare, frozen, require
from patch_limit import limit
from patch_check import clip_record
from neighbourhood import display_bound


def explain(left, right):
    """Return a short factual note and, separately, an owner-local witness.

    An explanation can name an explicit alternative but never suppresses
    provenance requirements, infers a person's tolerance or issues a ticket.
    """
    base = dict(scope="shared_axial_estimate_only", unit="mm", read_only=True,
                trial_authorized=False, writes=0, target=None, edit_authorized=False,
                health="unknown", perceived_difference=None)

    def unknown(reason):
        return dict(base, status="unknown", reason=reason), None

    try:
        receipt = compare(left, right)
        if receipt["status"] == "unknown":
            return unknown(receipt["reason"])
        cur, _, anchor, scope, study = left
        effect = receipt["effect"]
        threshold = F(float(scope.repeat_mm))
        require(threshold > 0)
        base.update(faces=effect["faces"], changed_faces=effect["different_faces"],
                    reference_identity_equal=effect["same_target_source"],
                    stations_and_projections_equal=bool(effect["identical_stations"] and
                                                        effect["identical_station_projections"]),
                    comparison_scale_mm=float(threshold),
                    absolute_peak_upper_mm=effect["peak_difference_upper_mm"])
        if receipt["status"] == "same_local_estimate":
            return dict(base, status="equal_local_axial_effect"), None
        require(receipt["status"] == "different_estimates")
        w = effect["witness"]
        origin = tuple(map(F, w["origin_xy_px"]))
        ids = study["report"]["affected_faces"]
        faces = {i: tuple(map(int, cur.faces[i])) for i in ids}
        a, _ = frozen(left)
        b, _ = frozen(right)
        field = {i: (F(float(cur.front.xy[i, 0])), F(float(cur.front.xy[i, 1])),
                     a.get(i, F(0))-b.get(i, F(0)))
                 for tri in faces.values() for i in tri}
        record = limit(field, faces, origin, threshold)
        if record is None:
            return dict(base, status="no_interval_at_selected_point"), None
        # Choose the largest strictly internal half-pixel step. Do not infer
        # that no other location would work if this particular one fails.
        half = F(-((-2*record["radius"])//1)-1, 2)
        if half <= 0:
            return dict(base, status="no_half_pixel_box_at_selected_point"), None
        x0, y0, x1, y1 = scope.region
        x, y = origin
        require(x0 <= x-half and y0 <= y-half and x+half < x1 and y+half < y1)
        minimum, touched, n = clip_record(field, faces, origin, half, record["sign"])
        require(minimum > threshold and w["face"] in touched)
        centre = record["centre_field"]
        dz = [w[k]["depth_change_mm"] for k in ("left", "right")]
        require(abs(float(centre)-(dz[0]-dz[1])) < 1e-8)
        # Outward rounding is for display only. Avoid printing a '>' assertion
        # when the displayed lower bound equals the comparison scale.
        lower = display_bound(minimum)
        if F(lower) <= threshold:
            return unknown("insufficient_printed_precision")
        # No pixel, ID, path, hash or private token in the assistant's note.
        u, v = anchor["pixel"]
        note = dict(base, status="supported_difference",
                    offset_right_up_mm=[round(float(x-F(u))*cur.front.step*1000, 6),
                                        round(float(F(v)-y)*cur.front.step*1000, 6)],
                    axis="registered_front_depth_positive_away",
                    estimated_changes_mm=[round(z, 9) for z in dz],
                    square_side_px=float(2*half),
                    minimum_separation_mm=lower, covered_faces=n)
        local = dict(origin_xy_px=list(map(float, origin)), ordered_vertices=w["ordered_vertices"],
                     face=w["face"], barycentric=w["barycentric"], faces=sorted(touched),
                     role="display_only")
        return note, local
    except (IndexError, ArithmeticError, AttributeError, KeyError, ValueError, TypeError):
        return unknown("unsupported_verified_pair")
