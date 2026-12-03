"""Area scoring on frozen original skin with one actual independently reopened detail layer."""
from __future__ import annotations

from collections import Counter, defaultdict
from math import fsum, sqrt

import numpy as np

from material061 import require
from score060 import _affine_scalar_area
from score046 import (TOLERANCE_MM, AREA_SUBDIVISION_DEPTH, area_metrics,
                      exact_mean_squared, splits, unit_axis)

PAIRED_GUARD_MM=0.006


def _norm_bounds(nodes):
    lo,hi=nodes.min(axis=1),nodes.max(axis=1)
    floor=np.linalg.norm(np.maximum(np.maximum(lo,-hi),0.),axis=1)
    ceiling=np.linalg.norm(nodes,axis=2).max(axis=1)
    return floor,ceiling


def threshold_crossing(before, after, areas, tolerance, error):
    """Enclose area crossing strictly from above to within tolerance."""
    below,above=tolerance-error,tolerance+error
    definite,possible=[],[]
    for depth in range(AREA_SUBDIVISION_DEPTH+1):
        if not len(before):
            break
        old_lo,old_hi=_norm_bounds(before)
        now_lo,now_hi=_norm_bounds(after)
        # Small arithmetic guard for the newly computed subdivision bounds.
        guard=128*np.finfo(np.float64).eps*max(1.,float(old_hi.max()),float(now_hi.max()))
        all_down=(old_lo-guard>above)&(now_hi+guard<=below)
        none_down=(old_hi+guard<=below)|(now_lo-guard>above)
        definite.append(fsum(areas[all_down]))
        pending=~(all_down|none_down)
        fixed=np.all(before==before[:,:1],axis=(1,2)) & np.all(after==after[:,:1],axis=(1,2))
        # A constant interval with ambiguous metrology remains ambiguous
        # under refinement and must keep its area in the upper bound.
        split_count=pending & ~fixed
        if depth == AREA_SUBDIVISION_DEPTH:
            possible.append(fsum(areas[pending]))
        else:
            possible.append(fsum(areas[pending & fixed]))
            before,after,areas=splits(before[split_count]),splits(after[split_count]),np.tile(areas[split_count]/4,4)
    return [fsum(definite),fsum((*definite,*possible))]


def _metric(errors, area_vector, known, error):
    positions=np.arange(3*len(area_vector)).reshape(-1,3)
    domain={"face_ids":list(range(len(positions))),"vertex_ids":positions.ravel().tolist(),
            "areas_mm2":area_vector.tolist(),"area_mm2":fsum(area_vector)}
    flat=np.where(known[:,None,None],errors,np.nan).reshape(-1,3)
    return area_metrics(flat,positions,domain,TOLERANCE_MM,error)


def _state_errors(e, areas, known, error, axis):
    fixed=_metric(e,areas,known,error)
    if known.any():
        observed=_metric(e[known],areas[known],np.ones(known.sum(),dtype=bool),error)
        observed["denominator_meaning"]="Measured cells only, identical physical area in both states."
    else:
        observed=None
    directional=e[known]@axis
    axial={}
    for side,sign in (("inward_residual",-1.),("outward_overshoot",1.)):
        values=directional*sign
        masses=areas[known]
        lower=fsum(a*_affine_scalar_area(sample,TOLERANCE_MM+error) for a,sample in zip(masses,values,strict=True))
        upper=fsum(a*_affine_scalar_area(sample,TOLERANCE_MM-error) for a,sample in zip(masses,values,strict=True))
        axial[side]={"maximum_mm":float(np.maximum(0.,values).max()) if len(values) else None,
                     "observed_excess_area_bounds_mm2":[lower,upper],
                     "full_area_bounds_mm2":[lower,min(fixed["area_mm2"],upper+fixed["unknown_area_mm2"])]}
    return {"full_fixed_denominator":fixed,"known_joint_domain":observed,"signed_outward_axis":axial}


def summarize(tiles, scale, read_error, outward):
    if not tiles:
        return {"status":"empty_scoring_area","cells":0}
    axis=unit_axis(outward)
    before,after,reference=[np.stack([getattr(tile,key) for tile in tiles])
                            for key in ("before","current","target")]
    areas=np.asarray([tile.area_mm2 for tile in tiles])
    known=np.asarray([tile.known for tile in tiles],dtype=bool)
    old,new=(before-reference)*scale,(after-reference)*scale
    base=_state_errors(old,areas,known,read_error,axis)
    current=_state_errors(new,areas,known,read_error,axis)
    # Prefer a separately visible repeat-based result, retaining the fixed
    # historical paired metrology sensitivity rather than claiming noise-free improvement.
    sensitivity_error=max(read_error,PAIRED_GUARD_MM/2.)
    a,b=base["known_joint_domain"],current["known_joint_domain"]
    old_seen,new_seen=old[known],new[known]
    observed_areas=areas[known]
    if a is not None:
        rms_gain=a["rms_mm"]-b["rms_mm"]
        robust_a,robust_b=(_metric(data,observed_areas,np.ones(known.sum(),dtype=bool),sensitivity_error)
                           for data in (old_seen,new_seen))
        excess_bound=robust_a["excess_area_bounds_with_metrology_mm2"][0]-robust_b["excess_area_bounds_with_metrology_mm2"][1]
    else:
        rms_gain,excess_bound=None,None
    m0,m1=exact_mean_squared(old_seen),exact_mean_squared(new_seen)
    valid_scores=defaultdict(list)
    partial=Counter()
    for index,tile in enumerate(tiles):
        if not tile.known:
            partial[tile.parent]+=1
        else:
            valid_scores[tile.parent].append(index)
    old_norm=np.sqrt(m0)
    new_norm=np.sqrt(m1)
    delta=old_norm-new_norm
    moved=(after[known]-before[known])*scale
    pure_normal=np.linalg.norm(old_seen,axis=2).max(axis=1)+sensitivity_error<=TOLERANCE_MM
    normal_area=fsum(observed_areas[pure_normal])
    normal_motion_rms=(sqrt(fsum(exact_mean_squared(moved[pure_normal])*observed_areas[pure_normal])/normal_area)
                      if normal_area else None)
    whole_row_old=exact_mean_squared(old)
    whole_row_new=exact_mean_squared(new)
    by_parent={}
    for row, indexes in sorted(valid_scores.items()):
        scale_area=fsum(areas[indexes])
        gain=sqrt(fsum(whole_row_old[indexes]*areas[indexes])/scale_area)-sqrt(fsum(whole_row_new[indexes]*areas[indexes])/scale_area)
        by_parent[row]={"known_area_mm2":scale_area,"gain_mm":gain,"complete":not bool(partial[row])}
    pair_guard=2*sensitivity_error
    down=threshold_crossing(old_seen,new_seen,observed_areas,TOLERANCE_MM,sensitivity_error)
    up=threshold_crossing(new_seen,old_seen,observed_areas,TOLERANCE_MM,sensitivity_error)
    unknown=base["full_fixed_denominator"]["unknown_area_mm2"]
    return {"status":"measured_partial_domain" if unknown else "measured_full_domain",
            "cells":len(tiles),"unknown_areas_by_parent_mm2":{
                row:fsum(tile.area_mm2 for tile in tiles if tile.parent==row and not tile.known) for row in sorted(partial)},
            "before":base,"current":current,"known_rms_gain_mm":rms_gain,
            "proven_known_excess_area_reduction_mm2":excess_bound,
            "single_state_repeat_error_mm":read_error,"paired_qualification_guard_mm":pair_guard,
            "known_crossing_out_of_excess_mm2":down,"known_crossing_into_excess_mm2":up,
            "measured_area_weighted_motion_rms_mm":sqrt(fsum(exact_mean_squared(moved)*observed_areas)/fsum(observed_areas)) if len(moved) else None,
            "normal_area": {"certified_pure_normal_healthy_weight_mm2":normal_area,
                             "measured_motion_rms_mm":normal_motion_rms,
                             "largest_motion_mm":float(np.linalg.norm(moved[pure_normal],axis=2).max()) if normal_area else None,
                             "scope":"A conservative subset whose entire before cell lies within the tolerance guard."},
            "per_native_parent":by_parent,
            "improved_parents":[row for row,item in by_parent.items() if item["complete"] and item["gain_mm"]>pair_guard],
            "worsened_parents":[row for row,item in by_parent.items() if item["complete"] and item["gain_mm"]< -pair_guard],
            "measured_tile_area_improved_mm2":fsum(observed_areas[delta>pair_guard]),
            "measured_tile_area_worsened_mm2":fsum(observed_areas[delta< -pair_guard]),
            "known_scope_both_metrics_pass":rms_gain is not None and rms_gain>pair_guard and excess_bound>0,
            "entire_domain_comparable":not bool(unknown)}


def all_domains(tiles, excluded_parents, strict_excluded_parents, scale, repeat_mm, outward):
    original_area=fsum(tile.area_mm2 for tile in tiles)
    require(original_area>=0.,"Fixed material inspection area invalid")
    primary=[tile for tile in tiles if tile.parent not in excluded_parents or not tile.known]
    common=[tile for tile in tiles if tile.parent not in (excluded_parents | strict_excluded_parents) or not tile.known]
    disjoint=[tile for tile in tiles if not tile.touches_input or not tile.known]
    return {"inspection_area_mm2":original_area,
            "point_or_line_support_overlap_has_zero_exact_area":True,
            "scope_text":"Point and line measure zero in the complete area integral. The incident-cell result applies the broader frozen direct exclusion.",
            "point_and_line_punctured_area":summarize(tiles,scale,repeat_mm,outward),
            "omit_incident_cells":{"excluded_mm2":fsum(tile.area_mm2 for tile in tiles if tile.touches_input and tile.known),
                                   "assessment":summarize(disjoint,scale,repeat_mm,outward)},
            "primary_excluding_input_parent_faces":{"excluded_parent_rows":sorted(excluded_parents),
                                                   "excluded_mm2":fsum(tile.area_mm2 for tile in tiles
                                                       if tile.parent in excluded_parents and tile.known),
                                                   "assessment":summarize(primary,scale,repeat_mm,outward)},
            "strict_historical_common_corner":{"excluded_parent_rows":sorted(excluded_parents|strict_excluded_parents),
                                                 "excluded_mm2":fsum(tile.area_mm2 for tile in tiles
                                                                      if tile.parent in (excluded_parents|strict_excluded_parents) and tile.known),
                                                 "assessment":summarize(common,scale,repeat_mm,outward)}}
