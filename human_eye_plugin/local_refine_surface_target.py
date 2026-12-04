"""Infer a bounded depth field from an eye chart and visible healthy surroundings."""
from time import perf_counter_ns

import numpy as np


METHODS = ("ring", "paired", "modes")
MIN_RING = 24
MIN_CHECK = 12
MIN_PER_QUADRANT = 4
MAX_HALF_BAND = .045  # depth / inner-canthus span
MIN_VALID_TARGET = .8
MIN_DISTINCT_TARGET_FACES = 12
MIN_DISTINCT_SECTION_FACES = 12
PITCH = .0125


def chart_grid():
    x, y = np.meshgrid(np.arange(-20, 21) * PITCH, np.arange(2, 32) * PITCH)
    xy = np.column_stack((x.ravel(), y.ravel()))
    u, v = xy.T
    q = np.hypot(u/.135, (v-.190)/.105)
    fixed = (v < .052) | (u < -.205)
    return {"uv": xy, "target": q <= 1., "fit_ring": (q >= 1.12) & (q <= 1.58) & ~fixed,
            "validation_ring": (q >= 1.59) & (q <= 1.82) & ~fixed, "hard_protection": fixed,
            "line_h": np.isclose(v, .1875) & (q <= 1.), "line_v": (u == 0.) & (q <= 1.),
            "line_p": np.isclose(v, .2500) & (q <= 1.), "areas": np.full(len(u), PITCH**2),
            "raster_shape": x.shape}


def design(uv, center, scale, degree):
    x, y = ((uv - center) / scale).T
    affine = [np.ones(len(uv)), x, y]
    if degree == 1:
        return np.column_stack(affine)
    quadratic = affine + [x*x, x*y, y*y]
    if degree == 2:
        return np.column_stack(quadratic)
    return np.column_stack(quadratic + [x*x*x, x*x*y, x*y*y, y*y*y])


def _fitted(matrix, z, subset, sector, repeat):
    groups = sector[subset]
    counts = np.bincount(groups, minlength=4)
    if len(groups) < MIN_RING or counts.min() < MIN_PER_QUADRANT:
        return None
    mx, observed = matrix[subset], z[subset]
    balanced = 1. / counts[groups]
    weight = balanced
    for _ in range(4):
        root = np.sqrt(weight)
        beta, _, rank, singular = np.linalg.lstsq(mx * root[:, None], observed * root, rcond=None)
        if rank != matrix.shape[1] or singular[-1] < singular[0] / 100.:
            return None
        residual = np.abs(mx @ beta - observed)
        cutoff = max(3. * repeat, 1.5 * float(np.median(residual)))
        weight = balanced * np.minimum(1., cutoff / np.maximum(residual, 1e-12))
    return matrix @ beta


def infer(packet, learnt=None):
    """Return numerical estimates even when private scoring or local action is unavailable."""
    xy = packet["uv"]
    observed = packet["current"]
    seen, fit, check = (packet[k] for k in ("valid", "fit_ring", "validation_ring"))
    target, protected = (packet[k] for k in ("target", "hard_protection"))
    repeat = float(packet["repeat_u"])
    center = xy[target].mean(axis=0)
    extent = float(np.linalg.norm(xy[fit | check] - center, axis=1).max())
    sectors = ((xy[:, 0] >= center[0]) + 2 * (xy[:, 1] >= center[1])).astype(np.intp)
    known = seen & target
    sections = {line: int(len(np.unique(packet["source_ids"][seen & packet["line_" + line]])))
                for line in ("h", "v", "p")}
    geometry = {"target_count": int(target.sum()), "target_visible": int(known.sum()),
                "target_protected_count": int((target & protected).sum()),
                "distinct_target_source_faces": int(len(np.unique(packet["source_ids"][known]))),
                "distinct_source_faces_by_section": sections,
                "fit_ring_requested": int(fit.sum()), "fit_ring_visible": int((fit & seen).sum()),
                "validation_ring_requested": int(check.sum()), "validation_ring_visible": int((check & seen).sum())}
    qualified = (known.sum() >= MIN_VALID_TARGET * target.sum()
                 and geometry["distinct_target_source_faces"] >= MIN_DISTINCT_TARGET_FACES
                 and min(sections.values()) >= MIN_DISTINCT_SECTION_FACES
                 and geometry["validation_ring_visible"] >= MIN_CHECK)
    chosen = {"geometry": geometry, "resolved_coverage": bool(qualified), "methods": {}}
    if not seen.any() or extent <= 0.:
        return chosen
    ring = _fitted(design(xy, center, extent, 2), observed, seen & fit, sectors, repeat)
    if ring is not None and int((seen & check).sum()) >= MIN_CHECK:
        chosen["methods"]["ring"] = (ring, seen.copy(), np.zeros(len(xy)))
    affine = design(xy, center, extent, 1)
    counterpart = packet["peer_variants"]
    paired = seen & packet["peer_valid"] & np.isfinite(counterpart).all(axis=0)
    if (paired & check).sum() < MIN_CHECK:
        return chosen
    rows = []
    for peer in counterpart:
        correction = _fitted(affine, observed-peer, paired & fit, sectors, repeat)
        if correction is None:
            return chosen
        rows.append(peer + correction)
    paired_rows = np.stack(rows)
    nominal = paired_rows[0]
    swing = np.full(len(xy), np.nan)
    swing[paired] = np.max(np.abs(paired_rows[:, paired] - nominal[paired]), axis=0)
    chosen["methods"]["paired"] = (nominal, paired, swing)
    if learnt is not None:
        features = design(xy, center, extent, 3)
        mean = features @ np.asarray(learnt["mean"], dtype=float)
        modes = features @ np.asarray(learnt["modes"], dtype=float).T
        keep = paired & fit
        fit_modes = modes[keep]
        lhs = fit_modes.T @ fit_modes + len(fit_modes) * repeat**2 * np.eye(modes.shape[1])
        coefficients = np.linalg.solve(lhs, fit_modes.T @ (observed[keep] - nominal[keep] - mean[keep]))
        learned = nominal + mean + modes @ np.clip(coefficients, -2., 2.)
        chosen["methods"]["modes"] = (learned, paired, swing)
    return chosen


def assess(packet, calibration):
    began = perf_counter_ns()
    sn = infer(packet, calibration.get("prior"))
    current = packet["current"]
    checkpoint = packet["validation_ring"]
    writable_evidence = packet["target"] & ~packet["hard_protection"]
    repeat = float(packet["repeat_u"])
    methods = {}
    for name, (height, visible, swing) in sn["methods"].items():
        band = float(calibration["half_band_u"][name])
        validation = visible & checkpoint
        cv = float(np.quantile(np.abs(height[validation] - current[validation]), .90))
        half = np.maximum(band, cv) + repeat + swing
        lower, upper = height - half, height + half
        usable = visible & writable_evidence & (half <= MAX_HALF_BAND) & sn["resolved_coverage"]
        inward = usable & (current < lower - repeat)
        outward = usable & (current > upper + repeat)
        if name != "ring" and "ring" in methods:
            original = methods["ring"]
            # Disagreement between valid information sources with non-overlapping
            # bands is a documented conflict, even if one predicts an outward move.
            conflict = (visible & original["visible"] &
                        ((lower > original["upper"]) | (upper < original["lower"])))
            inward &= ~conflict
            outward &= ~conflict
            usable &= ~conflict
        else:
            conflict = np.zeros_like(visible)
        methods[name] = {"height": height, "lower": lower, "upper": upper, "visible": visible,
                         "usable": usable, "inward": inward, "outward": outward, "conflict": conflict,
                         "withheld_ring_p90_u": cv, "half_band_dev_u": band}
    return {**sn, "methods": methods, "elapsed_ns": perf_counter_ns() - began}


def public_summary(packet, fit, *, points=False):
    area = packet["areas"]
    target = packet["target"]
    uv = packet["uv"]
    center = uv[target].mean(axis=0)
    centre = int(np.flatnonzero(target)[np.argmin(np.linalg.norm(uv[target] - center, axis=1))])
    rollup = {}
    sections = {}
    for method, row in fit["methods"].items():
        numeric = packet["valid"] & row["visible"]

        def sample(index):
            if not numeric[index]:
                return {"status": "first_layer_or_matching_source_unverified"}
            direction = ("inward_of_conditional_band" if row["inward"][index] else
                         "outward_of_conditional_band" if row["outward"][index] else
                         "current_within_band" if row["usable"][index] else
                         "unresolved_due_to_coverage_band_or_registration")
            return {"status": direction, "current_u": float(packet["current"][index]),
                    "height_u": float(row["height"][index]),
                    "relative_to_current_interval_u": [float(row[x][index] - packet["current"][index])
                                                        for x in ("lower", "upper")]}

        rollup[method] = {"usable_area_u2": float(area[row["usable"]].sum()),
                          "supported_inward_area_u2": float(area[row["inward"]].sum()),
                          "supported_outward_area_u2": float(area[row["outward"]].sum()),
                          "conflicting_area_u2": float(area[target & row["conflict"]].sum()),
                          "held_ring_p90_u": row["withheld_ring_p90_u"],
                          "development_half_band_u": row["half_band_dev_u"], "center": sample(centre)}
        for name, condition in (("nasal", uv[:, 0] < 0.), ("outer", uv[:, 0] >= 0.),
                                ("near_lid", uv[:, 1] < center[1]), ("cheekward", uv[:, 1] >= center[1])):
            rollup[method][name + "_inward_area_u2"] = float(area[condition & row["inward"]].sum())
        vertical = np.flatnonzero(packet["line_v"])
        one, two = vertical[:-1], vertical[1:]
        continuous = numeric[one] & numeric[two]
        slopes = (packet["current"][two][continuous] - packet["current"][one][continuous]) / PITCH
        slope_min = (row["lower"][two][continuous] - row["upper"][one][continuous]) / PITCH
        slope_max = (row["upper"][two][continuous] - row["lower"][one][continuous]) / PITCH
        name = "cheekward_section"
        rollup[method][name] = {"adjacent_samples_observed": int(continuous.sum()), "adjacent_samples_requested": len(one),
            "median_current_sample_slope": float(np.median(slopes)) if len(slopes) else None,
            "conditional_slope": ("outward" if len(slopes) == len(one) and np.all(slope_min > 0.) else
                                  "inward" if len(slopes) == len(one) and np.all(slope_max < 0.) else
                                  "not_determined_for_full_section")}
        if points:
            sections[method] = {axis: [{"uv": uv[i].tolist(), "source_triangle": int(packet["source_ids"][i]),
                                       **sample(i)} for i in np.flatnonzero(packet["line_" + axis])]
                                for axis in ("h", "v", "p")}

    sufficiently_supported = any(r["supported_inward_area_u2"] > 0. for r in rollup.values())
    return {"target_status": "conditional_inward_areas" if sufficiently_supported else "target_unknown_or_unneeded",
            "native_coverage": fit["geometry"], "measured_visible_target_surface_area_u2": float(area[target].sum()),
            "planned_projected_area_u2": float(PITCH**2 * target.sum()),
            "native_resolution_qualifies": fit["resolved_coverage"],
            "estimators": rollup, "section_points": sections if points else None,
            "basis": "outer-canthus separation; positive towards the front camera; same-pose registered skin",
            "protected_and_other_layers_writable": False, "geometry_edit_authorized": False, "writes": 0,
            "compute_ns": fit["elapsed_ns"]}
