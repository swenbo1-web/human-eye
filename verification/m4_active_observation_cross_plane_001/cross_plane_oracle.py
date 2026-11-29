"""Independent ray and source-row tests for the projective cross-plane fallback."""

from fractions import Fraction as F
from math import ulp

import numpy as np


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def selected(name):
    return isinstance(name,str) and name.startswith(('OCCLUDER_CROSS_PLANE_','CROSS_PLANE_'))


def normalized(vector):
    number = np.asarray(vector,dtype=np.float64)
    return number/np.linalg.norm(number)


def visible_rows(capture, source, thin):
    active=thin.side_map(capture)
    subject=(source['winning_current_object_index'],source['source_triangle_index'])
    return {(i,j) for i,m in enumerate(capture['meshes']) if active[m['object_id']]
            for j in range(len(m['faces'])) if (i,j)!=subject}


def exact_ray_hit(anchor, direction, triangle, geometry):
    """Intersect the original physical triangle using rational ray coordinates."""
    a,b,c=triangle
    e0,e1=geometry.sub(b,a),geometry.sub(c,a)
    perpendicular=geometry.cross(e0,e1)
    denominator=geometry.dot(perpendicular,direction)
    if not denominator:
        return None
    parameter=geometry.dot(perpendicular,geometry.sub(a,anchor))/denominator
    if parameter<=0:
        return None
    at=geometry.shift(anchor,direction,parameter)
    orientation=geometry.dot(perpendicular,perpendicular)
    areas=[geometry.dot(perpendicular,geometry.cross(geometry.sub(v,u),geometry.sub(at,u)))
           for u,v in ((a,b),(b,c),(c,a))]
    if min(areas)<0:
        return None
    require(sum(areas)==orientation, 'independent_physical_ray_barycentric_triangle_partition_failed')
    return parameter,tuple(x==0 for x in areas)


def physical_rays(capture, source, anchor, direction, geo, thin):
    hits=[]
    for i,j in sorted(visible_rows(capture,source,thin)):
        triangle=geo.triangle(capture['meshes'][i],j)
        hit=exact_ray_hit(anchor,direction,triangle,geo)
        if hit is not None:
            hits.append((i,j,*hit))
    return hits


def source_row(capture, frame, owner, row):
    require(type(owner) is int and type(row) is int and 0<=owner<len(capture['meshes'])
            and 0<=row<len(capture['meshes'][owner]['faces']), 'projective_source_row_did_not_come_from_the_actual_current_mesh')
    return {'object_index':owner,'source_triangle_index':row,'original_vertex_indices':capture['meshes'][owner]['faces'][row],
            'frame_role':frame}


def chart_proof(stage, capture, source, front, geo, thin):
    anchor=geo.point(stage['anchor_world_exact'])
    basis=tuple(map(geo.point,stage['chart_basis_world_exact']))
    target=geo.triangle(capture['meshes'][source['winning_current_object_index']],source['source_triangle_index'])
    centre=tuple(sum(axis)/3 for axis in zip(*target,strict=True))
    rounded_centre=tuple(F(x) for x in (np.asarray(target,dtype=np.float64)/3).sum(axis=0))
    require(anchor in (centre,rounded_centre) and len(basis)==3
            and all(geo.norm_sq(v)>0 for v in basis)
            and all(geo.dot(basis[i],basis[j])==0 for i,j in ((0,1),(0,2),(1,2)))
            and np.allclose(normalized(basis[2]),normalized(front),atol=2e-12,rtol=0),
            'actual_chart_origin_or_positive_source_normal_does_not_physically_bind_selected_surface')
    active=thin.side_map(capture)
    displayed={(i,j) for i,m in enumerate(capture['meshes']) if active[m['object_id']] for j in range(len(m['faces']))}
    rows=stage['source_rows']
    require(len(rows)==stage['faces_scanned'] and len(rows)<=stage['face_limit']==512
            and len({(r[0],r[1]) for r in rows})==len(rows)
            and all((r[0],r[1]) in displayed for r in rows)
            and stage['cell_check_limit']==4096 and 0<=stage['cell_checks']<=stage['cell_check_limit']
            and stage['cell_limit']==64 and 0<=stage['final_cells']<=stage['peak_cells']<=stage['cell_limit'],
            'cross_plane_analytic_guard_or_current_full_display_row_inventory_mismatch')
    if stage['candidates']:
        require({(r[0],r[1]) for r in rows}==displayed,'served_projective_candidate_skipped_original_displayed_geometry')
    reported={}
    for i,j,state in rows:
        relative=[geo.sub(v,anchor) for v in geo.triangle(capture['meshes'][i],j)]
        level=[geo.dot(v,basis[2]) for v in relative]
        determinant=geo.dot(relative[0],geo.cross(relative[1],relative[2]))
        require(state in ('behind_anchor','anchor_plane','angular_shadow','outside_chart')
                and (state!='behind_anchor' or max(level)<=0)
                and (state!='anchor_plane' or determinant==0)
                and (state not in ('angular_shadow','outside_chart') or determinant!=0 and max(level)>0),
                'analytical_shadow_has_no_corresponding_original_current_source_plane')
        reported[(i,j)]=(state,relative)
    return anchor,basis,reported


def slope_cells(stage, cap, source, shape, geo, thin):
    anchor,basis,rows=shape
    level=F(stage['slope_limit'])
    require(level==16 and 0<=len(stage['candidates'])<=stage['view_limit']==3,
            'actual_cross_plane_candidate_limit_or_projective_domain_changed')
    output={}
    for name,item in stage['candidates'].items():
        require(selected(name),'unregistered_actual_cross_plane_candidate')
        cell=[tuple(map(F,p)) for p in item['cell_xy_exact']]
        slopes=tuple(map(F,item['slopes_exact']))
        centre=tuple(sum(p[i] for p in cell)/len(cell) for i in range(2))
        require(len(cell)>=3 and all(len(p)==2 and max(map(abs,p))<=level for p in cell)
                and all(abs(slopes[i]-centre[i])<=F(2*ulp(float(centre[i]))) for i in range(2)),
                'actual_cross_plane_candidate_not_the_witnessed_bounded_analytic_cell_centre')
        normals=[]
        for i,u in enumerate(cell):
            v=cell[(i+1)%len(cell)]
            w=cell[(i+2)%len(cell)]
            normals.append((v[0]-u[0])*(w[1]-v[1])-(v[1]-u[1])*(w[0]-v[0]))
        require((min(normals)>=0 or max(normals)<=0) and any(normals),
                'reported_projective_cell_is_inconsistent_with_finite_nondegenerate_convex_bounds')
        sided=[]
        for i,(u,v) in enumerate(zip(cell,(*cell[1:],cell[0]),strict=True)):
            sided.append((v[0]-u[0])*(slopes[1]-u[1])-(v[1]-u[1])*(slopes[0]-u[0]))
        require(min(sided)>0 or max(sided)<0,'rounded_nominal_slopes_touched_or_left_an_analytic_cut')
        ray=geo.shift(geo.shift(basis[2],basis[0],slopes[0]),basis[1],slopes[1])
        require(ray==geo.point(item['ray_world_exact']) and geo.dot(ray,basis[2])>0
                and np.allclose(normalized(ray),item['pose']['target_to_eye_unit'],atol=2e-12,rtol=0)
                and not physical_rays(cap,source,anchor,ray,geo,thin)
                and not physical_rays(cap,source,anchor,geo.point(item['pose']['target_to_eye_unit']),geo,thin),
                'proposed_or_actual_normalized_camera_ray_hits_a_real_current_solid_face')
        require(not any(k in item for k in ('edge_vertex_indices','edge_source_triangle_index','virtual_edge_source')),
                'computed_clipping_segment_cannot_be_published_as_an_actual_source_contour')
        output[name]={'cell_vert_count':len(cell),'current_full_display_source_rows':len(rows),
                      'virtual_construction_treated_as_analytic_only':True,'exact_ray_world':list(map(str,ray)),
                      'actual_target_to_eye_world':item['pose']['target_to_eye_unit'],
                      'analytic_and_rounded_ray_clear_of_all_original_displayed_triangles':True}
    return output


def evidence_proof(stage, trace, capture, source, normal, geometry, base, visual, pixel, thin):
    first=[]
    later=[]
    n=geometry.point(normal)
    target=geometry.triangle(capture['meshes'][source['winning_current_object_index']],source['source_triangle_index'])
    plane=max(geometry.dot(n,p) for p in target)
    origin=stage['evidence']
    require(set(origin)=={'first_frame','later_probe'} and origin['first_frame']+origin['later_probe'],
            'cross_plane_scope_cannot_invent_proposal_without_actual_earlier_sample')
    for item in origin['first_frame']:
        i=item['frame_point_index']
        seed=trace['frame_points'][i]
        owner,row=item['object_index'],item['source_triangle_index']
        require(seed['state']=='verified_foreground' and (seed['owner_object_index'],seed['owner_source_triangle_index'])==(owner,row),
                'analytical_crossing_scope_not_seeded_by_exact_first_frame_depth_and_source')
        m=capture['meshes'][owner]
        parents=[p for p in trace['components'] if p['object_index']==owner and row in p['source_triangle_indices']]
        actual,_=geometry.component_of(m,row)
        require(any(p['state']=='no_strict_axial_clearance' and sorted(p['source_triangle_indices'])==actual for p in parents),
                'analytical_crossing_scope_was_not_an_actual_old_connected_component_rejection')
        rows=[geometry.triangle(m,j) for j in actual]
        level=[geometry.dot(n,v)-plane for tri in rows for v in tri]
        require(min(level)<=0<max(level),'actual_first_frame_seed_connected_component_does_not_cross_the_target_plane')
        first.append({**source_row(capture,'original_SCENE',owner,row),'same_object_self_occlusion':owner==source['winning_current_object_index'],
                      'full_current_indexed_component':actual,'first_frame_point':seed,'signed_plane_support_m_exact':list(map(str,(min(level),max(level))))})
    original=trace.get('continuation',{}).get('attempts',[])
    for item in origin['later_probe']:
        look=[p for p in original if all(p.get(k)==v for k,v in item.items())]
        require(len(look)==1 and look[0]['state']=='seed_crosses_target_plane','reported_later_origin_lacks_actual_old_probe_rejection')
        lead=look[0]
        base.co.prove_lead(lead,trace,capture,source,geometry,pixel,thin,visual.independent_sample)
        owner,row=lead['object_index'],lead['source_triangle_index']
        m=capture['meshes'][owner]
        signed=[geometry.dot(n,v)-plane for v in geometry.triangle(m,row)]
        require(min(signed)<=0<max(signed),'actual_later_eight_point_foreground_source_face_does_not_cross_the_target_plane')
        later.append({**source_row(capture,'original_failed_sparse_pose',owner,row),'sample_range':lead['sample_range'],
                      'original_preceding_candidate':lead['preceding_candidate'],'raw_exact_earlier_sample_centres':lead['samples'],
                      'signed_plane_vertex_positions_exact':list(map(str,signed))})
    return {'original_first_frame_cross_plane_components':first,'original_failed_eight_points_crossing_faces':later}


def inspect(arm,label,producer,capture,source,body,checks,probes,done,
            base,connected,visual,geo,patch,pixel,thin):
    trace=producer.get('focus_occluder_edge')
    stage=trace.get('cross_plane') if trace else None
    work=producer['work']
    if stage is None:
        return base.check_continuation('B',label,producer,capture,source,body,checks,probes,done)
    require(arm=='B' and stage['schema']=='observed-cross-plane-angular-v1',
            'narrow_cross_plane_fallback_found_outside_current_isolated_candidate')
    if label.endswith('_WARM'):
        old=done[label.removesuffix('_WARM')]['contour']
        require(old['trace']==trace and work.get('focus_occluder_cross_plane_probe_samples',0)==0
                and work['raster_completed']==0,'warm_unchanged_capture_paid_for_fake_repeated_local_proof')
        return {**old,'reused_original_false_and_true_source_proofs':True}
    top=producer['stages']['focus_view_direction_selection']
    prior_base=probes['real_old_local_samples']
    total=trace['edge_local_samples']
    new=stage['edge_local_samples']
    thick=trace.get('patch_fallback',{})
    continuation=trace.get('continuation',{})
    patch_count=thick.get('edge_local_samples',0)
    continuation_count=continuation.get('edge_local_samples',0)
    whole=total-new-patch_count-continuation_count
    require(len(checks)==2 and not any(top['votes'].values()) and not thick.get('selected_candidate')
            and not continuation.get('selected_candidate')
            and 0<=prior_base==trace['previous_local_samples'] and whole>=0 and new>=0
            and prior_base+total<=64
            and stage['previous_local_samples']==prior_base+whole+patch_count+continuation_count
            and 64-stage['previous_local_samples']>=16
            and work.get('focus_occluder_cross_plane_probe_samples')==new
            and work['focus_occluder_edge_probe_samples']==total
            and work['focus_total_probe_samples']==probes['old_uniform_samples']+prior_base+total
            and top['started_ns']<=trace['started_ns']<=stage['started_ns']<=stage['closed_ns']<=trace['closed_ns']<=top['closed_ns'],
            'current_cross_plane_callback_exceeded_shared_64_or_overrode_previous_successful_view')
    blockers=visual.contour_first_frame(trace,capture,source,producer['constructed_frames'][0],checks[0],body)
    normal=body['facts']['focus']['front_normal_world']
    old_components,old_edges=visual.contours(trace,capture,source,normal)
    old_samples=connected.original_samples(capture,source,{**trace,'selected_candidate':None,'edge_local_samples':whole},prior_base)
    if thick:
        old_patch=connected.verify_retained_patch(thick,trace,capture,source,normal)
        patch_samples=connected.original_samples(capture,source,thick,prior_base+whole)
    else:
        old_patch=patch_samples=None
    previous_continuation=connected.original_samples(capture,source,continuation,prior_base+whole+patch_count) if continuation else None
    provenance=evidence_proof(stage,trace,capture,source,normal,geo,base,visual,pixel,thin)
    chart=chart_proof(stage,capture,source,normal,geo,thin) if 'anchor_world_exact' in stage else None
    rays=slope_cells(stage,capture,source,chart,geo,thin) if chart else {}
    sparse=connected.original_samples(capture,source,stage,stage['previous_local_samples'])
    winner=stage.get('selected_candidate')
    if winner:
        c=stage['candidates'][winner]
        final=producer['constructed_frames'][1]
        require(winner==trace['selected_candidate']==top['chosen_candidate'] and stage['state']=='matched'
                and sparse['only_selected_camera_owned_pixels']>=16
                and {k:v for k,v in final['pose'].items() if k!='name'}=={k:v for k,v in c['pose'].items() if k!='name'},
                'served_second_raster_did_not_take_actual_same_view_16_and_exact_projective_look')
        with np.load(checks[1]['NPZ']['path'],allow_pickle=False) as arr:
            for sample in c['samples']:
                ij=sample['row'],sample['column']
                owner=int(arr['owners'][ij])
                row=int(arr['triangle_ids'][ij]-arr['face_patch_offsets'][owner]) if owner>=0 else None
                require((None if owner<0 else owner)==sample['owner_object_index'] and row==sample['owner_source_triangle_index']
                        and (abs(float(arr['depth'][ij])-sample['depth_m'])<=5e-10 if owner>=0 else sample['depth_m'] is None),
                        'actual_winning_same_scope_sparse_owner_or_depth_not_equal_to_published_png_array_pixel')
    else:
        require(top['chosen_candidate'] in top['votes'] and stage['state']!='matched',
                'unqualified_projective_view_replaced_original_truthful_unknown')
    return {'trace':trace,'actual_first_frame_foreground':blockers,'actual_connected_current_blockers':old_components,
            'true_indexed_exterior_edges':old_edges,'actual_scheduled_extra_sparse_probes':old_samples,'patch_proof':old_patch,
            'patch_probe_measurements':patch_samples,'previous_continuation_probes':previous_continuation,
            'all_extra_source_samples':prior_base+total,'new_cross_plane_proof':{**provenance,'analytic_pose_evidence':rays,
               'local_samples':new,'previous_local_samples':stage['previous_local_samples'],'probe_proof':sparse,
               'selected_pose':rays.get(winner)}}
