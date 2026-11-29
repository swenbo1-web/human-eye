"""Verify conservative proposal exclusions and independently certify full-scene rays."""

from fractions import Fraction as F

import numpy as np


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def outward_interval(value):
    try:
        centre=float(value)
    except OverflowError:
        return None
    if not np.isfinite(centre):
        return None
    return np.nextafter(centre,-np.inf),np.nextafter(centre,np.inf)


def subtract_interval(low, high, exact):
    bound=outward_interval(exact)
    if bound is None:
        return -np.inf,np.inf
    with np.errstate(over='ignore',invalid='ignore'):
        return np.nextafter(low-bound[1],-np.inf),np.nextafter(high-bound[0],np.inf)


def divide_interval(low, high, exact):
    bound=outward_interval(exact)
    if bound is None or bound[0]<=0<=bound[1]:
        return -np.inf,np.inf
    with np.errstate(over='ignore',invalid='ignore',divide='ignore'):
        corners=np.stack([v/d for v in (low,high) for d in bound])
        lower=np.nextafter(np.min(corners,axis=0),-np.inf)
        upper=np.nextafter(np.max(corners,axis=0),np.inf)
    return np.where(np.isnan(lower),-np.inf,lower),np.where(np.isnan(upper),np.inf,upper)


def physical_rays(capture, source, anchor, direction, geometry, thin, exact_hit):
    """Directed upper/lower intervals may avoid exact tests, never classify a hit."""
    display=thin.side_map(capture)
    selected=(source['winning_current_object_index'],source['source_triangle_index'])
    hits=[]
    for i,mesh in enumerate(capture['meshes']):
        if not display[mesh['object_id']] or not mesh['faces']:
            continue
        faces=np.asarray(mesh['faces'],dtype=np.int64)
        v=np.asarray(mesh['vertices'],dtype=np.float64)[faces]
        lows,highs=v.min(axis=1),v.max(axis=1)
        lower=np.zeros(len(faces))
        upper=np.full(len(faces),np.inf)
        possible=np.ones(len(faces),dtype=np.bool_)
        for dim,(a,d) in enumerate(zip(anchor,direction,strict=True)):
            lo,hi=subtract_interval(lows[:,dim],highs[:,dim],a)
            if not d:
                possible&=(lo<=0)&(0<=hi)
            else:
                start,stop=divide_interval(lo,hi,d)
                lower=np.maximum(lower,start)
                upper=np.minimum(upper,stop)
        for j in np.flatnonzero(possible&(lower<=upper)):
            row=int(j)
            if (i,row)==selected:
                continue
            hit=exact_hit(anchor,direction,geometry.triangle(mesh,row),geometry)
            if hit is not None:
                hits.append((i,row,*hit))
    return hits


def chart_planes(basis,limit,geo):
    u,v,n=basis
    n2=geo.norm_sq(n)
    planes=[n]
    for s in (u,v):
        s2=geo.norm_sq(s)
        for sign in (-1,1):
            planes.append(tuple(limit*s2*nv+sign*n2*sv for nv,sv in zip(n,s,strict=True)))
    return (n, *(tuple(e/max(map(abs,p)) for e in p) for p in planes[1:]))


def world_bounds(mesh):
    return tuple(zip(*(tuple(q(axis) for axis in zip(*mesh['vertices'],strict=True))
                       for q in (min,max)),strict=True))


def aabb_support(mesh,plane,anchor,geometry):
    box=world_bounds(mesh)
    corner=tuple(F(b[1 if p>=0 else 0]) for p,b in zip(plane,box,strict=True))
    return geometry.dot(plane,geometry.sub(corner,anchor))


def source_vertex_support(mesh,row,plane,anchor,geometry):
    return [geometry.dot(plane,geometry.sub(v,anchor)) for v in geometry.triangle(mesh,row)]


def audit_scope(stage,capture,source,normal,geo,view):
    ledger=stage['geometry_scope']
    mark=geo.point(stage['anchor_world_exact'])
    basis=tuple(map(geo.point,stage['chart_basis_world_exact']))
    planes=chart_planes(basis,F(stage['slope_limit']),geo)
    require(ledger['schema']=='strict-anchor-chart-scope-v1' and stage['face_limit']==512
            and tuple(map(geo.point,ledger['chart_planes_world_exact']))==planes,
            'coarse_scope_chart_is_not_the_bounded_cone_that_contains_actual_slope_pose')
    active=view.side_map(capture)
    displayed={i:m for i,m in enumerate(capture['meshes']) if active[m['object_id']] and m['faces']}
    full=set((i,j) for i,m in displayed.items() for j in range(len(m['faces'])))
    n=len(full)
    require(stage['input_faces']==ledger['input_faces']==n>512,
            'new_coarse_geometry_prepass_should_only_leave_original_boundary_domain_if_needed')
    rows=ledger['objects']
    require(len({x['object_index'] for x in rows})==len(rows) and set(x['object_index'] for x in rows)<=set(displayed),
            'coarse_geometry_exclusion_claims_unknown_or_hidden_display_occurrence')
    actual_rejected={}
    object_reject,partition_reject=0,0
    replayed=[]
    for row in rows:
        i=row['object_index']
        m=displayed[i]
        count=len(m['faces'])
        plane_id=row['aabb_plane_index']
        runs=row['rejected_runs']
        require(row['input_faces']==count,'coarse_scope_works_on_wrong_current_mesh_local_row_domain')
        dropped={}
        if plane_id is not None:
            require(type(plane_id) is int and 0<=plane_id<len(planes) and not runs and not row['partition_checked']
                    and aabb_support(m,planes[plane_id],mark,geo)<0,
                    'object_fully_culled_without_strict_directional_upper_bound')
            dropped=dict.fromkeys(range(count),plane_id)
            object_reject+=count
        else:
            last=0
            for start,stop,p in runs:
                require(row['partition_checked'] and all(type(x) is int for x in (start,stop,p)) and
                        last<=start<stop<=count and 0<=p<len(planes),
                        'original_source_runs_have_duplicate_invalid_or_misordered_rows')
                for j in range(start,stop):
                    ceilings=source_vertex_support(m,j,planes[p],mark,geo)
                    require(max(ceilings)<0,'same_mesh_partition_culled_touching_crossing_or_unknown_actual_triangle')
                    dropped[j]=p
                last=stop
            partition_reject+=len(dropped)
        require(row['retained_faces']==count-len(dropped),
                'reported_original_coarse_mesh_rows_kept_rejected_did_not_sum')
        actual_rejected.update({(i,j):p for j,p in dropped.items()})
        replayed.append({'object_index':i,'display_source_rows':count,'actual_strictly_excluded':len(dropped),
                         'retained_faces':row['retained_faces'],'whole_body_excluded':plane_id is not None})
    complete=ledger['state'] in ('within_detailed_limit','face_limit')
    require(ledger['state'] in ('within_detailed_limit','face_limit','coarse_face_limit','coarse_vertex_limit','coordinate_limit')
            and (not complete or set(displayed)=={r['object_index'] for r in rows})
            and (not complete or (ledger['state']=='within_detailed_limit')==(ledger['retained_faces']<=stage['face_limit']))
            and (complete or not stage['candidates'] and not stage['source_rows'] and not stage['faces_scanned'])
            and (ledger['object_rejected_faces']==object_reject and ledger['partition_rejected_faces']==partition_reject if complete else
                 ledger['object_rejected_faces']>=object_reject and ledger['partition_rejected_faces']>=partition_reject)
            and (not complete or ledger['retained_faces']==n-len(actual_rejected))
            and 0<=ledger['cheap_face_visits']<=ledger['coarse_face_limit']==16384
            and 0<=ledger['cheap_vertex_visits']<=ledger['coarse_vertex_limit']==65536
            and 0<=ledger['cheap_face_plane_tests']<=len(planes)*ledger['cheap_face_visits']
            and 0<=ledger['cheap_vertex_plane_tests']<=len(planes)*ledger['cheap_vertex_visits']
            and 0<=ledger['object_bounds_checked']<=len(displayed),
            'actual_conservative_geometry_meter_or_original_non_increased_detail_budget_is_wrong')
    examined={(i,j) for i,j,_ in stage['source_rows']}
    allowed=full-set(actual_rejected)
    require(examined<=allowed and stage['faces_scanned']==len(examined)<=512,
            'actual_detailed_scan_exceeded_count_or_used_row_already_ruled_out')
    if stage['candidates']:
        require(ledger['state']=='within_detailed_limit' and examined==allowed,
                'actual_projective_view_dispatched_with_unsurveyed_potential_blocking_geometry')
    strict_guard=[sum(map(abs,p))/(1<<36) for p in planes]
    for view in stage['candidates'].values():
        ray=geo.point(view['pose']['target_to_eye_unit'])
        require(all(geo.dot(p,ray)>guard for p,guard in zip(planes,strict_guard,strict=True)),
                'post_rounding_actual_camera_drifted_outside_the_proven_finite_coarse_chart')
    return {'input_faces':n,'retained_faces':len(allowed) if complete else None,'exactly_proven_irrelevant_faces':len(actual_rejected),
            'filtered_objects':replayed,'proof_uses_original_source_rows':True,'source_triangle_ordinal_remapped':False,
            'actual_detailed_faces':len(examined),'classification_state':ledger['state'],
            'same_object_subsets_verified':sum(0<x['retained_faces']<x['display_source_rows'] for x in replayed),
            'same_target_excluded_faces':sum(i==source['winning_current_object_index'] for (i,j) in actual_rejected),
            'independent_directional_coarse_proof_exact':True,'common_cone_of_all_camera_rays':bool(stage['candidates'])}
