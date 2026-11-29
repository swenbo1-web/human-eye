"""Independent proof of a second observed occluder and the continued camera."""

from fractions import Fraction as F

import numpy as np


def require(value, reason):
    if not value:
        raise ValueError(reason)


def prove_lead(lead, whole, capture, source, oracle, pixel, thin, first_depth):
    preceding=lead['preceding_stage']
    require(preceding in ('whole','patch_fallback'),'unregistered_preceding_occluder_sampling_stage')
    stage=whole if preceding=='whole' else whole[preceding]
    name=lead['preceding_candidate']
    record=stage['candidates'][name]
    parents=stage['components']
    parent=parents[record['component_index']]
    k=lead['preceding_batch_index']
    batch=stage['foreground_feedback']['batches'][k]
    a,b=lead['sample_range']
    exact_rows=record['samples'][a:b]
    identity=(lead['object_index'],lead['source_triangle_index'])
    require(batch['batch_index']==k and batch['candidate']==name and batch['sample_range']==[a,b]
            and b-a==8 and len(exact_rows)==len(lead['samples'])==8 and record['hits']==0
            and len({(p['row'],p['column']) for p in exact_rows})==8
            and (identity[0]!=parent['object_index'] or identity[1] not in parent['source_triangle_indices']),
            'continuation_not_proven_by_actual_same_camera_failed_batch_with_different_new_occluder')
    pose=record['pose']
    display=thin.side_map(capture)
    scene=pixel.triangles(capture,pose,display)
    selected=(source['winning_current_object_index'],source['source_triangle_index'])
    target=[s for s in scene if s[:2]==selected]
    require(len(target)==1 and display[capture['meshes'][identity[0]]['object_id']],
            'lead_not_in_original_display_or_actual_source_projection')
    for p,observed in zip(exact_rows,lead['samples'],strict=True):
        rc=(p['row'],p['column'])
        depth=F(p['depth_m'])
        nearer,alternatives=pixel.nearest(pixel.pixel_center(*rc),target)
        require(nearer is not None and nearer[0]==F(observed['target_depth_m_exact'])
                and nearer[0]-depth>max(F(1),nearer[0],depth)/(1<<36)
                and {k:v for k,v in observed.items() if k!='target_depth_m_exact'}==p
                and (p['owner_object_index'],p['owner_source_triangle_index'])==identity and not p['target_hit'],
                'invented_secondary_occluder_depth_or_nonuniform_actual_failed_batch')
        first_depth(capture,pose,display,scene,rc,identity,float(depth))
    return record,parent


def support_geometry(lead,record,capture,source,normal,oracle,patch):
    o=lead['object_index']
    s=lead['source_triangle_index']
    mesh=capture['meshes'][o]
    all_faces,_=oracle.component_of(mesh,s)
    require(all_faces==sorted(lead['component_source_triangle_indices']),
            'secondary_owner_whole_mesh_component_is_not_current_source_bound')
    n=oracle.point(normal)
    target=oracle.triangle(capture['meshes'][source['winning_current_object_index']],source['source_triangle_index'])
    vertices=[oracle.point(p) for p in mesh['vertices']]
    scope={j for i in all_faces for j in mesh['faces'][i]}
    numeric_scale=max(F(1),*(abs(c) for p in target for c in p),*(abs(c) for i in scope for c in vertices[i]))
    plane=max(oracle.dot(n,p) for p in target)
    guard=numeric_scale*sum(map(abs,n))/(1<<40)
    kept=[i for i in all_faces if all(oracle.dot(n,vertices[j])-plane>guard for j in mesh['faces'][i])]
    require(s in kept,'secondary_seed_is_partly_behind_the_actual_task_plane')
    supported=patch.adjacent_set(s,patch.indexed_edges(mesh['faces'],kept))
    require(supported==sorted(lead['forward_source_triangle_indices']),
            'continued_geometry_misses_secondary_foreground_connected_rows_or_expands_across_plane')
    points=[vertices[j] for j in {v for i in supported for v in mesh['faces'][i]}]
    old=oracle.point(record['pose']['target_to_eye_unit'])
    norm2=oracle.norm_sq(n)
    axial=oracle.dot(old,n)/norm2
    tangent=oracle.shift(old,n,-axial)
    lateral2=oracle.norm_sq(tangent)
    height=min(oracle.dot(n,p) for p in points)-plane
    reach=max(oracle.dot(tangent,p) for p in points)-min(oracle.dot(tangent,p) for p in target)
    reach_margin=numeric_scale*sum(map(abs,tangent))/(1<<40)
    require(axial>0 and lateral2>0 and height>guard and reach>reach_margin, 'unproven_positive_secondary_underpass_bounds')
    upper=(height-guard)*lateral2/((reach+reach_margin)*norm2)
    chosen=min(axial,upper)/2
    exact_ray=oracle.shift(tangent,n,chosen)
    expected={'target_plane_support_exact':plane,'axial_clearance_exact':height,'axial_guard_exact':guard,
              'reach_exact':reach,'reach_guard_exact':reach_margin,'old_axial_factor_exact':axial,
              'axial_factor_limit_exact':upper,'proposed_axial_factor_exact':chosen}
    require(all(F(lead[k])==v for k,v in expected.items()) and oracle.point(lead['tangent_world_exact'])==tangent
            and oracle.point(lead['proposed_ray_world_exact'])==exact_ray,
            'continued_camera_exact_slope_tangent_or_closest_secondary_plane_does_not_match_current_source_geometry')
    return n,tangent,height-guard,reach+reach_margin,exact_ray


def prove_pose(lead,candidate,record,parent,geometry,oracle):
    n,tangent,height,reach,exact_ray=geometry
    camera=oracle.point(candidate['pose']['target_to_eye_unit'])
    side=oracle.point(record['outward_world_exact'])
    initial=F(parent['axial_clearance_exact'])*oracle.dot(camera,side)-(
        F(record['required_lateral_exact'])+F(record['lateral_guard_exact']))*oracle.dot(camera,n)
    secondary=height*oracle.dot(camera,tangent)-reach*oracle.dot(camera,n)
    old=oracle.point(record['pose']['target_to_eye_unit'])
    proposed=np.asarray(exact_ray,dtype=np.float64)
    proposed/=np.linalg.norm(proposed)
    require(initial==F(lead['previous_edge_slack_exact'])>0 and secondary==F(lead['under_patch_slack_exact'])>0
            and 0<oracle.dot(camera,n)<oracle.dot(old,n) and oracle.dot(camera,tangent)>0
            and np.allclose(np.asarray(camera,dtype=np.float64),proposed,atol=2e-12,rtol=0),
            'actual_continued_camera_does_not_clear_first_occluder_and_pass_below_second')
    return {'original_look_unit':list(map(float,old)),'new_look_unit':list(map(float,camera)),
            'first_edge_clearance_exact':str(initial),'secondary_underpass_clearance_exact':str(secondary)}
