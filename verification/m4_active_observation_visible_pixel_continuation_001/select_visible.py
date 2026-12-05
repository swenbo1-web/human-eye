"""Choose one pixel from a common full-display, first-hit-admitted pool."""

from collections import Counter
import hashlib

import numpy as np

POLICY={
    "physical_radii_m":[.015,.03],
    "outer_rings_fraction":[.6,.94],
    "sectors_each_ring":12,
    "separate_postchoice_support_square_px":3,
    "minimum_each_ring":7,
    "minimum_clear_ring_fraction":.68,
    "minimum_radial_samples":16,
    "max_condition":45.,
    "peak_slope":1.6,
    "roughness_fraction":.10,
    "roughness_floor_m":.0012,
    "allowed_context_band_fraction":.67,
    "evidence_floor_m":.00125,
    "context_noise_penalty":2.75,
    "min_salience_to_override_m":.00025,
    "secondary_scale_weight":.25,
    "fixed_uniform_seed":"visible-centres-v1-736",
}

ANGLES=np.arange(POLICY["sectors_each_ring"])*(2*np.pi/POLICY["sectors_each_ring"])
VECTORS=np.column_stack((np.sin(ANGLES),np.cos(ANGLES)))


def address(row):
    return int(row["yaw"]), int(row["row"]), int(row["column"])


def pool_keys(candidates):
    keys=[address(c) for c in candidates]
    if len(set(keys))!=len(keys):
        raise ValueError("shared pool repeated a registered address")
    return sorted(keys)


def _draw(size):
    if not size:
        return None
    # Rejection sampling gives each admitted address the same integer slot.
    span=1<<64
    bound=span-(span%size)
    for trial in range(128):
        value=int.from_bytes(hashlib.sha256((POLICY["fixed_uniform_seed"]+":"+str(trial)).encode("ascii")).digest()[:8],
                             byteorder="big")
        if value<bound:
            return value%size
    raise ArithmeticError("fixed uniform draw could not be reduced")


def uniform(candidates):
    keys=pool_keys(candidates)
    ordinal=_draw(len(keys))
    return {"mode":"U","reason":"fixed_uniform_draw_from_admitted_equal_weight_pixels" if keys else
            "no_new_qualified_visible_pixel","candidate_count":len(keys),
            "selected_address":list(keys[ordinal]) if keys else None,"assigned_ordinal":ordinal}


def _design(uv):
    y,x=uv.T
    return np.column_stack((np.ones(len(uv)),y,x,y*y,x*y,x*x))


def _context(depth,row,column,pitch,radius):
    centre=float(depth[row,column])
    if not np.isfinite(centre):
        return {"status":"archived_centre_lacks_depth"}
    offsets=np.rint((radius/pitch)*np.vstack(
        [scale*VECTORS for scale in POLICY["outer_rings_fraction"]])).astype(np.int64)
    samples={}
    ring_size=POLICY["sectors_each_ring"]
    for i,(dy,dx) in enumerate(offsets):
        rr,cc=row+int(dy),column+int(dx)
        if (max(abs(dy),abs(dx))<=POLICY["separate_postchoice_support_square_px"]
                or not (0<=rr<depth.shape[0] and 0<=cc<depth.shape[1])):
            continue
        val=float(depth[rr,cc])
        if np.isfinite(val):
            samples.setdefault((rr,cc), (i//ring_size,i%ring_size,val))
    if len(samples)<POLICY["minimum_radial_samples"]:
        return {"status":"not_enough_finite_outer_depths","outer_count":len(samples)}
    ij=np.asarray(list(samples))
    marks=np.asarray(list(samples.values()))
    rings,sectors=marks[:,:2].astype(int).T
    z=marks[:,2]
    med=np.median(z)
    clean=np.abs(z-med)<=max(2*pitch,POLICY["allowed_context_band_fraction"]*radius)
    if np.sum(clean)<max(POLICY["minimum_radial_samples"],POLICY["minimum_clear_ring_fraction"]*len(z)):
        return {"status":"outer_depth_segments_disagree","outer_count":len(z)}
    uv=(ij-np.array([row,column]))*(pitch/radius)
    design=_design(uv)
    fit,_,rank,singular=np.linalg.lstsq(design[clean],z[clean]-med,rcond=None)
    if rank!=6 or singular[-1]<=0 or singular[0]/singular[-1]>POLICY["max_condition"]:
        return {"status":"annular_quadratic_ill_conditioned","outer_count":len(z)}
    intermediate=np.abs(z-med-design@fit)
    noise=float(np.quantile(intermediate[clean],.5))
    inlier=clean & (intermediate<=max(.0015,3.5*noise))
    ring_count=[int(np.sum(inlier & (rings==i))) for i in range(2)]
    if (min(ring_count)<POLICY["minimum_each_ring"] or np.sum(inlier)<POLICY["minimum_radial_samples"]
            or len(set(sectors[inlier]))<8):
        return {"status":"outer_context_does_not_surround_centre","outer_count":len(z)}
    fit,_,rank,singular=np.linalg.lstsq(design[inlier],z[inlier]-med,rcond=None)
    if rank!=6 or singular[-1]<=0 or singular[0]/singular[-1]>POLICY["max_condition"]:
        return {"status":"retained_annulus_ill_conditioned","outer_count":len(z)}
    spread=float(np.quantile(np.abs(z[inlier]-med-design[inlier]@fit),.9))
    if (not np.isfinite(spread) or spread>max(POLICY["roughness_floor_m"],POLICY["roughness_fraction"]*radius)
            or np.linalg.norm(fit[1:3])/radius>POLICY["peak_slope"]):
        return {"status":"outer_surface_too_rough_or_grazing","outer_count":len(z)}
    predicted=float(med+fit[0])
    residual=centre-predicted
    salience=max(0.,abs(residual)-max(POLICY["evidence_floor_m"],POLICY["context_noise_penalty"]*spread))
    return {"status":"context_fitted","radius_m":radius,"outer_count":len(z),"retained":int(np.sum(inlier)),
            "ring_counts":ring_count,"context_p90_error_m":spread,"centre_depth_m":centre,"predicted_depth_m":predicted,
            "signed_depth_difference_m":residual,"salience_m":salience,"discrete_annulus":ij[inlier].tolist()}


def rank_visible(candidates,depths):
    sorted_pool=pool_keys(candidates)
    records={address(p):p for p in candidates}
    packed=[]
    status=Counter()
    full={}
    for key in sorted_pool:
        yaw,row,col=key
        pitch=float(records[key]["meters_per_pixel"])
        if pitch<=0 or not np.isfinite(pitch):
            raise ValueError("common registered pixel pitch is not physical")
        scales=[_context(depths[yaw],row,col,pitch,radius) for radius in POLICY["physical_radii_m"]]
        status.update(m["status"] for m in scales)
        fit=[m for m in scales if m["status"]=="context_fitted"]
        full[key]=scales
        score=0.
        same=True
        if len(fit)==2:
            same=(fit[0]["signed_depth_difference_m"]*fit[1]["signed_depth_difference_m"]>0)
        if fit and (same or not all(m["salience_m"]>0 for m in fit)):
            scores=sorted((m["salience_m"] for m in fit),reverse=True)
            score=scores[0]+(POLICY["secondary_scale_weight"]*scores[1] if len(scores)==2 else 0.)
        packed.append({"address":list(key),"cue_m":score,"scale_consistent":bool(same),
                       "context_status":[m["status"] for m in scales]})
    ranked=sorted(packed,key=lambda r:(-round(r["cue_m"],9),tuple(r["address"])))
    if ranked and ranked[0]["cue_m"]>=POLICY["min_salience_to_override_m"]:
        selected=ranked[0]["address"]
        reason="strongest_archived_annular_depth_cue_at_qualified_current_pixel"
    else:
        selected=uniform(candidates)["selected_address"]
        reason="no_stable_differential_cue_use_uniform_coverage" if candidates else "no_new_qualified_visible_pixel"
    return {"mode":"B","reason":reason,"candidate_count":len(sorted_pool),"selected_address":selected,
            "scale_checks":sum(status.values()),"scale_status_counts":dict(status),"ranked_cues":ranked,
            "selected_optical_context":full[tuple(selected)] if selected is not None else None,
            "ranking_cue_is_not_material_or_first_hit_proof":True}
