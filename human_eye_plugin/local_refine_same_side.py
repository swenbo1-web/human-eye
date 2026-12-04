"""Rebase a confirmed historical skin surface using disjoint current landmarks."""
import numpy as np


def rebase(current, historical, frame, fit, held, evaluate, repeat):
    """Estimate low-frequency pose offsets, with no fitting to the edited surface."""
    if (current.shape != historical.shape or np.any(fit & held)
            or np.any((fit | held) & evaluate)):
        raise ValueError("same_side_domains_overlap_or_shape_changed")
    note = {"fit_vertices": int(fit.sum()), "independent_boundary_vertices": int(held.sum()),
            "evaluation_vertices": int(evaluate.sum()), "repeat_world_mm": repeat}
    if fit.sum() < 12 or held.sum() < 8:
        return None, {**note, "status": "unknown", "reason": "same_side_insufficient_visible_boundary"}
    center = historical[fit].mean(axis=0)
    local = (historical-center) @ frame
    width = np.linalg.norm(local[fit, :2], axis=1).max()
    if width <= repeat:
        return None, {**note, "status": "unknown", "reason": "same_side_boundary_scale_unverified"}
    # Checking quadrants prevents a well-fitted one-sided sliver from
    # determining the unknown shape of the entire patch.
    sectors = (local[:, 0] >= 0.).astype(np.intp) + 2 * (local[:, 1] >= 0.).astype(np.intp)
    if any(np.bincount(sectors[ring], minlength=4).min() < 2 for ring in (fit, held)):
        return None, {**note, "status": "unknown", "reason": "same_side_boundary_sector_missing"}
    x, y = (local[:, :2] / width).T
    design = np.column_stack((np.ones(len(x)), x, y))
    delta = (current-historical) @ frame
    beta, _, rank, singular = np.linalg.lstsq(design[fit], delta[fit], rcond=None)
    if rank != 3 or singular[-1] < singular[0]/20.:
        return None, {**note, "status": "unknown", "reason": "same_side_boundary_affine_unverified"}
    mapped_delta = design @ beta
    miss = delta[held] - mapped_delta[held]
    move = mapped_delta @ frame.T
    variants = [mapped_delta[:, 2]]
    for sector in range(4):
        keep = fit & (sectors != sector)
        alternate, _, rank, _ = np.linalg.lstsq(design[keep], delta[keep], rcond=None)
        if rank != 3:
            return None, {**note, "status": "unknown", "reason": "same_side_withheld_sector_unresolved"}
        variants.append(design @ alternate[:, 2])
    # Conditional interval. Held error and admissible registrations are kept
    # separately from the apparent central depression.
    depth_error = float(np.max(np.abs(miss[:, 2])))
    tangent_error = float(np.max(np.linalg.norm(miss[:, :2], axis=1)))
    variant_spread = np.max(np.abs(np.stack(variants) - variants[0]), axis=0)
    interval = repeat + depth_error + variant_spread
    gap = (historical + move - current) @ frame[:, 2]
    chart_move = float(np.max(np.linalg.norm(delta[fit | held, :2], axis=1)))
    supported = depth_error <= 3. * repeat and tangent_error <= 3. * repeat and chart_move <= 4. * repeat
    ordinal = np.flatnonzero(evaluate)
    center_id = int(ordinal[np.argmin(np.linalg.norm(local[ordinal, :2], axis=1))]) if len(ordinal) else None
    note.update(status="registered_same_pose_surface" if supported else "historical_shape_only",
                boundary_held_max_depth_error_mm=depth_error, boundary_held_max_tangential_error_mm=tangent_error,
                maximum_current_historical_boundary_tangent_mm=chart_move,
                sensitivity_max_mm=float(variant_spread[evaluate].max(initial=0.)),
                representative_gap_mm=float(gap[center_id]) if center_id is not None else None,
                representative_interval_mm=[float(gap[center_id]-interval[center_id]),
                                            float(gap[center_id]+interval[center_id])] if center_id is not None else None)
    return {"gap": gap, "half_interval": interval, "supported": bool(supported),
            "transported_depth": (historical+move) @ frame[:, 2]}, note
