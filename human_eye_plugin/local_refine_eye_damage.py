"""Calibrated local depression evidence from two current skin-depth lattices."""
from __future__ import annotations

import numpy as np


RADII_MM = (1.5, 2., 2.75)
DETECTION_PRIOR_RADIUS_MM = 3.75
CONTROL_DISTANCE_MM = 4.5
DEPTH_FLOOR_MM = .135
MAX_SINGLE_RELIEF_MM = .70
MIN_RING_COLUMNS = 6
MIN_CONTROL_GROUP = 6
MIN_CONNECTED_SITES = 4


def _curves(relative):
    x,y = relative.T
    return np.column_stack((np.ones(len(relative)),x,y,x*x,x*y,y*y))


def _fit(design, depths, *, quadratic):
    columns = MIN_RING_COLUMNS if quadratic else 3
    model = design[:, :columns]
    ridge = [.0, .012, .012] + ([.32, .24, .32] if quadratic else [])
    normal = model.T @ model + np.diag(ridge)
    if np.linalg.cond(normal) > 5e4:
        return None, None
    beta = np.linalg.solve(normal, model.T @ depths)
    residues = model @ beta-depths
    return beta, float(np.quantile(np.abs(residues), .72))


def _witness(xy, depth, center_id, radius):
    if not np.isfinite(depth[center_id]):
        return None
    relative = (xy - xy[center_id])/radius
    length = np.linalg.norm(relative,axis=1)
    ring = (length >= .85) & (length <= 1.45) & np.isfinite(depth)
    angles = np.arctan2(relative[ring,1],relative[ring,0])
    sectors = np.floor((angles+np.pi) * (4/np.pi)).astype(np.int32) % 8
    membership = np.bincount(sectors,minlength=8) > 0
    # Respect a missing quadrant but do not fit one narrow strip as a surface.
    spread = np.ptp(relative[ring],axis=0) if ring.any() else [0,0]
    if int(ring.sum()) < 18 or int(membership.sum()) < 5 or min(spread) < 1.35:
        return None
    design = _curves(relative)
    coeff, fit_error = _fit(design[ring],depth[ring],quadratic=True)
    if coeff is None:
        return None
    return {"ring":ring,"design":design,"coeff":coeff,"fit_error":fit_error,"sector":membership,
            "center_gap":float(coeff[0]-depth[center_id]),"predicted":float(coeff[0])}


def _calibration(xy, own, opposite, center_id, support, own_controls, opposite_controls):
    y_center = xy[center_id,1]
    band = np.abs(xy[:,1]-y_center) <= 1.5
    # Missing top or bottom support must have a counterpart with the same
    # observed direction. At most two sector differences permit angular noise.
    wanted = support["sector"]
    counts = []
    errors = []
    for controls in (own_controls, opposite_controls):
        this = [abs(value["center_gap"]) for i,value in controls
                if band[i] and np.count_nonzero(wanted ^ value["sector"]) <= 2
                and bool(np.any(wanted[:4])) == bool(np.any(value["sector"][:4]))
                and bool(np.any(wanted[4:])) == bool(np.any(value["sector"][4:]))]
        counts.append(len(this))
        errors.extend(this)
    if min(counts) < 2 or len(errors) < MIN_CONTROL_GROUP:
        return None
    return DEPTH_FLOOR_MM + float(np.quantile(errors,.85)), counts


def _chord_confirms(xy, depth, center_id, witness, radius, pitch_mm, absolute_gap):
    delta = xy-xy[center_id]
    residual = witness["design"] @ witness["coeff"] - depth
    axes = np.array([[1.,0.],[0.,1.],[1.,1.],[-1.,1.]], dtype=np.float64)
    axes /= np.linalg.norm(axes,axis=1)[:,None]
    secure = []
    for axis in axes:
        ids = [int(np.argmin(np.linalg.norm(delta - sign*.70*radius*axis,axis=1))) for sign in (-1,1)]
        points = delta[ids]
        side_hits = (np.linalg.norm(points[0]+.70*radius*axis) <= .8*pitch_mm
                     and np.linalg.norm(points[1]-.70*radius*axis) <= .8*pitch_mm)
        secure.append(side_hits and np.isfinite(residual[ids]).all()
                      and residual[center_id]-residual[ids].mean() > max(.045,.16*absolute_gap))
    return bool((secure[0] and secure[1]) or (secure[2] and secure[3]))


def _matched_radius(xy, own, reference, index, radius, pitch, own_shape, ref_shape, controls):
    if own_shape is None or ref_shape is None:
        return None, "missing_surface_or_annulus"
    pair = own_shape["ring"] & ref_shape["ring"]
    if int(pair.sum()) < 14:
        return None, "missing_bilateral_ring_correspondences"
    transfer, transfer_noise = _fit(own_shape["design"][pair], own[pair]-reference[pair],quadratic=False)
    if transfer is None:
        return None, "opposite_transfer_rank_unknown"
    predicted = float(transfer[0]+reference[index])
    local_gap, mirrored_gap = own_shape["center_gap"], float(predicted-own[index])
    limit = _calibration(xy, own, reference, index, own_shape, *controls)
    if limit is None:
        return None, "similar_ring_support_controls_missing"
    margin, calibration_counts = limit
    uncertainty = max(margin, DEPTH_FLOOR_MM + 1.25*own_shape["fit_error"],
                      DEPTH_FLOOR_MM + 1.25*transfer_noise)
    disagreement = float(abs(own_shape["predicted"]-predicted))
    if disagreement > .23 + .65*max(uncertainty,min(local_gap,mirrored_gap)):
        return None, "own_and_opposite_surface_predictions_disagree"
    current_min = min(local_gap,mirrored_gap)
    if current_min <= uncertainty:
        return None, "depth_inside_calibrated_natural_range"
    if not _chord_confirms(xy,own,index,own_shape,radius,pitch,current_min):
        return None, "localized_curvature_not_independent_in_two_directions"
    excess = current_min - uncertainty
    return {"radius_mm":radius,"same_side_depth_mm":local_gap,"opposite_depth_mm":mirrored_gap,
            "depth_limit_mm":uncertainty,"outward_excess_mm":excess,
            "paired_ring_count":int(pair.sum()),"calibration_count":calibration_counts,
            "target_prediction_disagreement_mm":disagreement}, None


def _components(xy, accepted, pitch):
    groups = []
    remaining = set(accepted)
    for first in accepted:
        if first not in remaining:
            continue
        pending = [first]
        group = []
        remaining.remove(first)
        while pending:
            cell = pending.pop()
            group.append(cell)
            neighbors = [other for other in remaining if np.linalg.norm(xy[cell]-xy[other]) <= 1.43*pitch]
            pending.extend(sorted(neighbors))
            remaining.difference_update(neighbors)
        if len(group) >= MIN_CONNECTED_SITES:
            groups.append(group)
    return groups


def detect_basin(xy_mm, target_depth_mm, reference_depth_mm, query_xy_mm):
    """Return a nonnegative relief demand at original control points and source coverage.

    Input is a verified fixed-eye 0.5 mm lattice. NaN marks an observation which
    must not be read or treated as a flat point. Query positions are inside the
    unchanged brush authority; the caller must still enforce native protection.
    """
    xy = np.asarray(xy_mm,dtype=np.float64)
    own = np.asarray(target_depth_mm,dtype=np.float64)
    ref = np.asarray(reference_depth_mm,dtype=np.float64)
    queries = np.asarray(query_xy_mm,dtype=np.float64)
    if (xy.ndim != 2 or xy.shape[1] != 2 or own.shape != (len(xy),) or ref.shape != own.shape
            or not np.isfinite(xy).all() or queries.ndim != 2 or queries.shape[1] != 2
            or not np.isfinite(queries).all() or np.any(np.isinf(own)) or np.any(np.isinf(ref)) or len(xy) > 2800):
        raise ValueError("local_refine_eye_damage_read_grid_invalid")
    x, y = (np.unique(xy[:,i]) for i in (0,1))
    if len(x) < 5 or len(y) < 5 or len(x)*len(y) != len(xy):
        raise ValueError("local_refine_eye_damage_requires_complete_coordinate_lattice")
    pitches = np.r_[np.diff(x),np.diff(y)]
    pitch = float(np.median(pitches))
    if not (.35 <= pitch <= .60 and np.max(np.abs(pitches-pitch)) < 1e-5):
        raise ValueError("local_refine_eye_damage_requires_calibrated_lattice_spacing")
    radial = np.linalg.norm(xy,axis=1)
    diagnostic = {"rule":"read_only_bilateral_annulus_calibrated_curvature",
                  "scale_radii_mm":list(RADII_MM),"target_visible":int(np.isfinite(own).sum()),
                  "reference_visible":int(np.isfinite(ref).sum()),"sample_total":len(xy),
                  "decision_reasons":{}}
    if not len(queries):
        return None, {**diagnostic,"reason":"original_authorized_brush_has_no_query_points"}
    want = np.linalg.norm(queries[:,None,:]-xy[None,:,:],axis=2).min(axis=0) <= .95*pitch
    searched = np.flatnonzero((radial < DETECTION_PRIOR_RADIUS_MM) & want)
    controls = ((np.abs(xy[:,0]) >= CONTROL_DISTANCE_MM) & (np.abs(xy[:,0]) < 6.75) &
                (np.abs(xy[:,1]) < 4.75))
    control_refs = ((np.abs(xy[:,0]) < 6.75) & (np.abs(xy[:,1]) < 4.75))
    scales_seen = {int(i):[] for i in searched}
    why = diagnostic["decision_reasons"]
    for radius in RADII_MM:
        # Reference controls use decimated same-role sites to reduce repetition of
        # one texture and avoid having a dense line dominate the error estimate.
        left_controls = [(int(i),_witness(xy,own,i,radius)) for i in np.flatnonzero(controls)[::3]]
        right_controls = [(int(i),_witness(xy,ref,i,radius)) for i in np.flatnonzero(control_refs)[::5]]
        approved = tuple([(i,v) for i,v in group if v is not None] for group in (left_controls,right_controls))
        for i in scales_seen:
            own_shape = _witness(xy,own,i,radius)
            ref_shape = _witness(xy,ref,i,radius)
            row, reason = _matched_radius(xy,own,ref,i,radius,pitch,own_shape,ref_shape,approved)
            if row is not None:
                scales_seen[i].append(row)
            else:
                why[reason] = why.get(reason,0)+1
    accepted = {i:rows for i,rows in scales_seen.items() if len(rows) >= 2}
    groups = _components(xy,accepted,pitch)
    def certainty(index):
        return min(row["outward_excess_mm"] for row in accepted[index])
    witnessed = sorted(accepted, key=lambda index: (-certainty(index), index))
    diagnostic["calibrated_sites_read_only"] = [
        {"position_xy_mm":xy[index].tolist(),"conservative_outward_excess_mm":certainty(index),
         "independent_scales":accepted[index]} for index in witnessed[:12]]
    diagnostic["omitted_calibrated_read_sites"] = max(0,len(witnessed)-12)
    diagnostic.update(authorized_test_sites=len(searched),verified_two_scale_sites=len(accepted),
                      supported_components=len(groups),visible_but_unproven_sites=len(searched)-len(accepted))
    if not groups:
        return None, {**diagnostic,"reason":"no_compact_depression_outside_calibrated_same_skin_baseline"}
    group = max(groups,key=lambda g: (max(map(certainty,g)),len(g),-min(g)))
    seed = max(group,key=lambda index:(certainty(index),-index))
    points = xy[group]
    dimensions = np.ptp(points,axis=0) + pitch
    if float(max(dimensions)/min(dimensions)) > 2.6:
        return None, {**diagnostic,"reason":"continuous_deviation_anisotropic_like_natural_fold"}
    gain = np.array([min(MAX_SINGLE_RELIEF_MM, .75*certainty(i)) for i in group], dtype=np.float64)
    # Distance to a rejected source site tapers the fitted field without
    # sampling unknown depths or using any previously healthy target vertex.
    unsupported = xy[~np.isin(np.arange(len(xy)),group)]
    fade = np.linalg.norm(points[:,None,:]-unsupported[None,:,:],axis=2).min(axis=1)
    gain *= np.minimum(1., fade/(3*pitch))**2
    distance = np.linalg.norm(queries[:,None,:]-points[None,:,:],axis=2)
    nearest = np.argmin(distance,axis=1)
    q = np.min(distance,axis=1)
    strength = np.where(q <= .72*pitch, gain[nearest],0.)
    diagnostic.update(seed_xy_mm=xy[seed].tolist(),seed_evidence=accepted[seed],region_sites=len(group),
                      region_bbox_xyxy_mm=[*points.min(axis=0).tolist(),*points.max(axis=0).tolist()],
                      confirmed_sites_xy_mm=points.tolist(),
                      requested_vertices=int(np.count_nonzero(strength>.005)),
                      lower_bound_conservative_peak_mm=float(np.max(strength)))
    return strength, diagnostic
