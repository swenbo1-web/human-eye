"""Independently audit six genuinely reachable views and the closed native pair."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image


BATCH='M4-ACTIVE-OBSERVATION-REACHABLE-VIEWS-001'
PRIOR='M4-ACTIVE-OBSERVATION-TASK-FOCUS-RECOVERY-001'
PLAN='fc414ca376aff6dc586fab868abcbd611d1a2fc2eb98b2581b11a0fcea1d5e08'
ADMISSION='73772560694a2cc071b01cd3dc5446be5564380e4ebaffef18ac93b2010235b7'
BASE=('bd6f9066877cbb8a40cece4343ae0be0e6fbffec','960856b6e659547ff9f8ae733afa4839f643e3595b94bb955e9ce4040585f7ba')
SOURCE={
    's03':('historical_107','M4-NEAREST-FOCUS-CAMERA-ALLOCATION-001'),
    's15':('historical_107','M4-NEAREST-FOCUS-CAMERA-ALLOCATION-001'),
    't08':('historical_107','M4-NEAREST-FOCUS-ITERATIVE-FEEDBACK-001'),
    'h05':('independent_63','M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'),
    'h09':('independent_63','M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'),
    'h13':('independent_63','M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'),
}
ROSTER=('RAIL_NATURAL','RAIL_EXPLICIT','RAIL_WARM','RAIL_NO_IMAGE','h13','h14')
LOCAL=('focus_localized_probe_samples','focus_occluder_edge_probe_samples',
       'focus_occluder_continuation_probe_samples','focus_occluder_cross_plane_probe_samples')


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def load(path,name):
    spec=spec_from_file_location(name,path)
    mod=module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def bind(root):
    global g,old,flow,ray,view,geometry,roles,material,pin,read
    path=root.parent/PRIOR/'postflight/frozen_sources/verification/m4_active_observation_task_focus_recovery_001'
    require(digest(path/'grade.py')=='a07cbd7a85d287c0a1032f6f340b42a2c648f038a35f1815d8c72058fd3a93e2'
            and digest(path/'material_oracle.py')=='4cfb36d019c0d9679b03ec64860f95db2997f1037a80f59b63ddb6972999ccb0',
            'accepted_previous_full_frame_source_and_independent_role_geometry_verifier_changed')
    g=load(path/'grade.py','previous_frozen_actual_frame_task_resolution')
    g.bind(root.parent/PRIOR)
    old,flow,view,geometry,roles,material,pin,read=g.prior,g.flow,g.view,g.geometry,g.roles,g.material,g.pin,g.read
    ray=load(Path(__file__).with_name('ray_oracle.py'),'independent_world_ray_and_depth_geometry')


def checked(pin_record):
    require(pin(pin_record['path'])==pin_record,'artifact_drift/'+Path(pin_record['path']).name)
    return Path(pin_record['path'])


def script_pins():
    return {'audit_script':pin(__file__),'ray_oracle':pin(ray.__file__)}


def official(root,arm):
    path=(root.parent/PRIOR if arm=='A' else root)/'preflight/INSTALL_CUSTODY.json'
    found=read(path)
    require(found['passed'] and (arm!='A' or (found['candidate_commit'],found['source_sha256'])==BASE),
            'actual_process_not_fixed_isolated_installed_version')
    return pin(path),found


def plan_inputs(root):
    names={'plan':'PLAN.md','admission':'ADMISSION.json','natural_task':'PUBLIC_TASK.json',
           'ray_calibrated':'RAY_DIAGNOSIS.json','chart_calibrated':'CHART_DIAGNOSIS.json'}
    pre=root/'preflight'
    pins={key:pin(pre/(('ADMIN_' if key in ('plan','admission') else '')+name)) for key,name in names.items()}
    require(root.name==BATCH and pins['plan']['sha256']==PLAN and pins['admission']['sha256']==ADMISSION,
            'current_signed_public_plan_or_exact_original_observer_inputs_wrong')
    require(all(digest(root/'review'/names[key])==mark['sha256'] for key,mark in pins.items()),
            'consulted_public_planning_input_is_not_exact_frozen_same_bytes')
    a=read(pins['admission']['path'])
    require((a['product'],a['source_sha256'])==BASE and a['plan_sha256']==PLAN
            and a['full_history_labels']==194 and a['prior_source_focus_holdouts']==5
            and set(a['disclosed'])==set(SOURCE)
            and a['ray_diagnosis_sha256']==pins['ray_calibrated']['sha256']
            and a['chart_diagnosis_sha256']==pins['chart_calibrated']['sha256']
            and a['public_task_sha256']==pins['natural_task']['sha256'],
            'public_frozen_fixture_admission_broke_proven_existence_and_prior_regression_denominators')
    return pins,a,read(pins['natural_task']['path'])


def ident(rows,value):
    oid=value.get('host_id',value.get('object_id'))
    found=[i for i,m in enumerate(rows) if m['object_id']==oid]
    require(len(found)==1,'claim_does_not_resolve_current_original_mesh_object_ID')
    i,=found
    return i


def source_role(cap,focus):
    m=cap['meshes']
    return ident(m,focus['object']),ident(m,focus['reference'])


def nearest(cap,producer,body,expected=None):
    focus=body['facts']['focus']
    require(focus==producer['facts']['focus'],'public_point_pair_not_same_original_selected_producer')
    i,j=source_role(cap,focus)
    if expected is not None:
        require((i,j)==expected,'untargeted_role_selection_or_natural_task_chose_wrong_reference')
    m=cap['meshes']
    instances=cap['host_identity']['object_instances']
    ordered=[{'host_id':x['object_id'],'instance_id':instances[x['object_id']],'vertices':x['vertices'],'faces':x['faces']} for x in m]
    binding=body['binding']
    region=focus['region_ref']
    n=focus['nearest_surface']
    pair=n['witness']
    ordered_hash=view.old.fingerprint(ordered)
    token=cap['capture_state']
    require(binding['capture_state']==token and binding['scene_revision']==cap['revision']
            and region['document_epoch']==binding['document_epoch']==cap['host_identity']['document_epoch']
            and region['capture_generation']=={k:token[k] for k in ('instance_id','epoch','revision')}
            and pair['ordered_geometry_sha256']==region['ordered_geometry_sha256']==ordered_hash
            and n['status']=='measured'
            and region['region_id']=='source-region:'+view.old.fingerprint({k:v for k,v in region.items() if k!='region_id'}),
            'point_pair_not_the_actual_original_current_capture_and_ordered_triangle_instances')
    d,legal=material.exact_nearest(m[i],m[j],geometry)
    rows=(pair['a']['source_triangle_index'],pair['b']['source_triangle_index'])
    require(rows in legal and region['source_triangle_indices']==focus['task_source_triangle_indices']==[rows[0]]
            and focus['primary_source_triangle_index']==rows[0],
            'actual_reported_pair_not_a_true_global_nearest_surface_or_legal_tied_source_row')
    coords=[]
    residuals=[]
    for idx,key,k in zip((i,j),('a','b'),rows,strict=True):
        endpoint=pair[key]
        xyz=tuple(map(ray.Q,endpoint['point_m']))
        tri=ray.triangle(m[idx],k)
        scale=max(ray.Q(1),*(abs(v) for coord in tri for v in coord))
        residual=geometry.point_triangle_sq(xyz,tri)
        require(endpoint['host_id']==m[idx]['object_id'] and endpoint['instance_id']==instances[m[idx]['object_id']]
                and residual<=(scale*ray.Q(1,2**46))**2,
                'actual_nearest_world_point_is_not_on_its_reported_current_evaluated_source_triangle')
        residuals.append(str(residual))
        coords.append(xyz)
    est=math.sqrt(float(d))
    calc=math.sqrt(float(ray.dot(ray.sub(*coords),ray.sub(*coords))))
    require(math.isclose(n['distance_m'],est,rel_tol=2e-14,abs_tol=1e-14)
            and math.isclose(calc,est,rel_tol=2e-14,abs_tol=1e-14),
            'actual_reported_distance_or_point_pair_diverges_from_exact_whole_surface_shortest_gap')
    return {'target_index':i,'reference_index':j,'objects':[m[ordinal]['name'] for ordinal in (i,j)],
            'source_rows':list(rows),'point_membership_residual_squared_m2_exact':residuals,
            'distance_m':n['distance_m'],'distance_squared_m2_exact':str(d),
            'points_world_m_exact':[list(map(str,v)) for v in coords]}


def local_work(producer):
    w=producer['work']
    phases={k:w.get(k,0) for k in LOCAL}
    side=phases['focus_occluder_edge_probe_samples']
    nested=phases['focus_occluder_continuation_probe_samples']+phases['focus_occluder_cross_plane_probe_samples']
    total=side+phases['focus_localized_probe_samples']
    require(all(type(v) is int and v>=0 for v in phases.values()) and nested<=side and total<=64,
            'extra_local_real_depth_query_cap_exceeded')
    require(w.get('focus_total_probe_samples',w.get('focus_view_probe_samples',0)+total)
            ==w.get('focus_view_probe_samples',0)+total,
            'full_original_uniform_and_local_probe_work_ledger_does_not_sum')
    return {'phases':phases,'local_total':total,'same_direction_uniform_work':w.get('focus_view_probe_samples',0)}


def resolve_depth_exception(cap,pose,display,projected,at,source,depth):
    proposal,ties=view.pixel.nearest(view.pixel.pixel_center(*at),projected)
    if proposal is not None and len(ties)>1 and source in {k[1:3] for k in ties}:
        require(math.isclose(depth,float(proposal[0]),rel_tol=2e-13,abs_tol=2e-13),
                'actual_equally_near_source_pixel_native_depth_does_not_match_exact_multisurface_hit')
        return {'row':at[0],'column':at[1],'exact_coplanar_source_ties':[list(k[1:3]) for k in ties],
                'source_in_original_array':list(source),'nearest_depth_m_exact':str(proposal[0])}
    return view.prior.last.prove_near_edge(cap,pose,display,at,source,depth)


def frames(folder,prod,body,images,cap,witness):
    w=prod['work']
    frames=prod['constructed_frames']
    require(1<=len(frames)==w['raster_attempts']==w['raster_completed']<=2
            and len(images)==len(body['frames'])==len(prod['frames'])==1
            and prod['status']==body['status'] in ('complete','unknown')
            and frames[0]['view_name']=='SCENE' and (len(frames)==1 or frames[1]['view_name']=='FOCUS'),
            'unexpected_original_raster_inventory_delivery_status_or_two_render_cap')
    f=body['facts']['focus']
    source=witness['target_index'],witness['source_rows'][0]
    raw=[]
    screen=old.dense.thin.side_map(cap)
    sample=f['sample']
    for item in frames:
        active=item['frame_identity']==sample['frame_identity']
        anchor=sample.get('sampled_pixel') if active else None
        val=view.old.audit_frame(folder,item,cap,prod,*source,None)
        projected=view.pixel.triangles(cap,item['pose'],screen)
        if anchor is not None:
            y,x=anchor['row'],anchor['column']
            require(type(y) is type(x) is int and 0<=x<512 and 0<=y<512
                    and anchor['source_triangle_index']==source[1],
                    'actual_public_optical_source_pixel_coordinates_invalid')
            closest,ties=view.pixel.nearest(view.pixel.pixel_center(y,x),projected)
            require(closest is not None and closest[1:3]==source,
                    'current_sampled_anchor_not_real_first_stable_source_under_exact_depth')
            with np.load(val['NPZ']['path'],allow_pickle=False) as n:
                require(n['owners'][y,x]==source[0]
                        and n['triangle_ids'][y,x]==n['face_patch_offsets'][source[0]]+source[1]
                        and math.isclose(float(n['depth'][y,x]),float(closest[0]),rel_tol=2e-13,abs_tol=2e-13),
                        'optical_anchor_current_original_arrays_do_not_reproduce_the_current_geometric_first_hit')
            val['actual_current_anchor_exact_tied_rows']=[list(q[1:3]) for q in ties]
        val['complete_native_scene']=view.frame_geometry.frame_scene_arrays(val,cap,screen)
        val['independent_actual_current_npz_depth']=view.oracle.validate_frame_pixels(val,item['pose'],cap,*source,screen,
            lambda at,depth:resolve_depth_exception(cap,item['pose'],screen,projected,at,source,depth))
        val['same_actual_camera_matrices']=item['pose']
        raw.append(val)
    counts=[x['winning_source_pixels'] for x in raw]
    found=next((i for i,count in enumerate(counts) if count>=16),None)
    attachment,=body['frames']
    original,=prod['frames']
    delivered,=[x for x in raw if x['frame_identity']==attachment['frame_identity']]
    require(f['minimum_sample_pixels']==16 and f['complete_surface_visibility'] in ('unknown','partial','verified')
            and counts==[v['primary_verified_pixels'] for v in f['views']]
            and all(attachment[k]==original[k] for k in ('frame_identity','image_ref','image_sha256'))
            and attachment['image_ref']==delivered['image_ref']
            and Path(attachment['image_path']).resolve()==Path(delivered['PNG']['path'])
            and attachment['image_sha256']==delivered['PNG']['sha256']==sha256(images[0]).hexdigest()
            and Path(delivered['PNG']['path']).read_bytes()==images[0]
            and sample['frame_identity']==delivered['frame_identity']
            and sample['primary_surface_pixels']==sample['selected_surface_pixels']==delivered['winning_source_pixels']
            and ((found is None and body['status']=='unknown' and f['stop_reason']) or
                 (found is not None and raw[found]==delivered and body['status']=='complete')),
            'public_result_not_the_same_first_supported_scene_frame_or_honest_unknown_original')
    return {'status':body['status'],'reason':f['stop_reason'],'nearest':witness,'actual_rasters':len(frames),
            'constructed_frames':raw,'delivered':delivered,'actual_source_pixel_counts':counts,
            'first_valid_frame':None if found is None else found+1,'local_and_ordinary_work':local_work(prod),
            'optical_source_evidence':view.region.pixel_tiers(original,delivered,cap,*source)}


def sample_pixels(candidates,cap,target):
    all_samples={}
    pixel=view.pixel
    display=old.dense.thin.side_map(cap)
    for name,c in candidates.items():
        claimed=c['samples']
        pose=c['pose']
        scene=pixel.triangles(cap,pose,display)
        positions=set()
        hits=0
        for q in claimed:
            y,x=q['row'],q['column']
            require(type(x) is type(y) is int and 0<=x<512 and 0<=y<512 and (y,x) not in positions,
                    'same_camera_extra_sparse_addresses_repeated_or_outside_original_image')
            positions.add((y,x))
            picked=(q['owner_object_index'],q['owner_source_triangle_index'])
            first,ties=pixel.nearest(pixel.pixel_center(y,x),scene)
            if first is None:
                require(picked in ((None,None),(-1,-1)) and q['depth_m'] is None and not q['target_hit'],
                        'absent_actual_full_scene_depth_falsely_reported_as_real_probe_owner')
            else:
                require(picked in {t[1:3] for t in ties}
                        and math.isclose(q['depth_m'],float(first[0]),rel_tol=2e-13,abs_tol=2e-13)
                        and bool(q['target_hit'])==(picked==target),
                        'extra_sparse_sample_target_or_first_depth_source_does_not_match_actual_closed_current_scene')
            hits+=int(q['target_hit'])
        require(hits==c['hits'],'claimed_distinct_current_target_source_hits_do_not_equal_reprojected_raw_samples')
        all_samples[name]={'address_count':len(positions),'actual_target_hits':hits}
    return all_samples


def excluded_spans(cap,pose,target,reported):
    pixel=view.pixel
    display=old.dense.thin.side_map(cap)
    scene={r[:2]:r for r in pixel.triangles(cap,pose,display)}
    original=scene[target]
    excluded=set()
    for row in reported:
        who=row['object_index'],row['source_triangle_index']
        require(who!=target and who in scene,'new_proposal_excludes_an_unseen_virtual_or_selected_source_triangle')
        outside=scene[who]
        window=[tuple(map(ray.Q,p)) for p in row['excluded_xy_px_exact']]
        guard=ray.Q(row['depth_guard_m_exact'])
        for y,left,right in row['excluded_spans']:
            require(type(y) is type(left) is type(right) is int and 0<=y<512 and 0<=left<=right<512,
                    'certified_exclusion_is_not_original_integer_pixel_span')
            pts={pixel.pixel_center(y,x) for x in (left,right)}
            for p in pts:
                fg,_=pixel.nearest(p,[outside])
                select,_=pixel.nearest(p,[original])
                require(pixel.inside(p,window) and fg is not None and select is not None and select[0]-fg[0]>guard,
                        'proposed_exclusion_not_bound_to_strictly_in_front_same_current_original_source_on_actual_camera_ray')
            q={(y,x) for x in range(left,right+1)}
            require(not excluded&q,'same_refinement_source_support_exclusion_charged_twice')
            excluded.update(q)
    return excluded


def same_pose(actual,nominal):
    return {k:v for k,v in actual.items() if k!='name'}=={k:v for k,v in nominal.items() if k!='name'}


def interior_probe(loc,cap,source,optics,work):
    trace=loc.get('interior_refinement')
    if trace is None:
        return None
    require(trace['faces_scanned']<=trace['face_limit']==512
            and trace['previous_local_samples']<=work['local_total']<=64 and trace['elapsed_ns']>=0,
            'interior_refinement_widened_limit_or_charged_new_unrecorded_local_samples')
    if trace['state']!='ready':
        return {'state':trace['state'],'actual_faces_scanned':trace['faces_scanned']}
    name=trace['candidate']
    chosen=loc['candidates'][name]
    report=loc['foreground_feedback']
    samples=sample_pixels(loc['candidates'],cap,source)
    gone=excluded_spans(cap,chosen['pose'],source,trace['blocked_sources'])
    retained={(y,x) for y,a,b in trace['retained_spans'] for x in range(a,b+1)}
    require(len(retained)==trace['remaining_pixel_centres'] and not retained&gone,
            'blocked_source_pixels_remained_in_refined_original_current_support')
    ends={}
    total=0
    covered=0
    for n,batch in enumerate(report['batches']):
        k=batch['candidate']
        a,b=batch['sample_range']
        entries=loc['candidates'][k]['samples'][a:b]
        require(batch['batch_index']==n and a==ends.get(k,0) and 0<b-a<=8
                and len(entries)==b-a and sum(int(x['target_hit']) for x in entries)==batch['hits_in_batch'],
                'projection_refinement_used_unmetered_or_mystery_sparse_point_batches')
        if total>=trace['previous_local_samples'] and k==name:
            require(all((x['row'],x['column']) in retained for x in entries),
                    'new_refined_sample_not_in_remaining_current_visible_source_projection')
            covered+=len(entries)
        total+=b-a
        ends[k]=b
        require(batch['total_samples']==total,'extra_sparse_address_batch_cumulative_budget_invalid')
    require(total==loc['samples_checked']==sum(x['address_count'] for x in samples.values())<=64 and covered>0,
            'interior_refinement_never_dispatched_or_charged_beyond_old_shared_extra_local_budget')
    winner=loc['selected_candidate']
    require(winner is None or (samples[winner]['actual_target_hits']>=16 and optics['first_valid_frame']==2
            and same_pose(optics['constructed_frames'][1]['same_actual_camera_matrices'],loc['candidates'][winner]['pose'])),
            'interior_refinement_declared_success_without_16_actual_same_camera_source_pixels_or_moved_final_focus')
    return {'state':trace['state'],'witnessed_strict_front_excluded_pixels':len(gone),
            'remaining_refined_support':len(retained),'actual_new_local_addresses':covered,
            'previous_local_samples':trace['previous_local_samples'],'actual_depth_probe_counts':samples,
            'actually_selected_same_camera':winner}


def probe(prod,cap,witness,optics):
    selection=prod['stages'].get('focus_view_direction_selection') or {}
    loc=(selection.get('rectangular_channel') or {}).get('localized_probe') or {}
    source=witness['target_index'],witness['source_rows'][0]
    work=optics['local_and_ordinary_work']
    report=interior_probe(loc,cap,source,optics,work)
    edge=prod.get('focus_occluder_edge') or {}
    angular=edge.get('cross_plane') or {}
    extension=angular.get('chart_extension')
    if extension:
        current=prod['constructed_frames'][0]
        require(edge['first_frame']=={k:current[k] for k in
                    ('frame_identity','image_ref','arrays_sha256','host_binding_sha256','display_identity','source_revision')}
                and edge['source_ref']==prod['facts']['focus']['region_ref'],
                'alternate_chart_did_not_start_from_its_actual_original_SCENE_return_and_bound_current_source')
    return {'projection_interior_refinement':report,
            'alternate_chart_extension':alternate_chart(extension,angular,edge,cap,source,optics,work) if extension else None}


def alternate_chart(ex,angular,edge,cap,source,optics,work):
    require(ex['schema']=='reachable-view-charts-v1' and ex['face_limit']==512 and ex['cell_check_limit']==4096
            and ex['cell_limit']==64 and ex['peak_cells']<=64
            and ex['initial_faces']==angular['faces_scanned'] and angular['final_cells']==0
            and ex['initial_cell_checks']==angular['cell_checks']<=ex['cell_checks']<=4096
            and ex['initial_faces']+ex['faces_scanned']<=512 and len(ex['source_rows'])==ex['faces_scanned']
            and ex['edge_local_samples']<=work['local_total']<=64
            and len(ex['candidates'])<=ex['view_limit'],
            'alternate_direction_chart_did_not_respect_original_angular_cells_source_rows_and_total_probe_budgets')
    original=ray.triangle(cap['meshes'][source[0]],source[1])
    anchor=ray.bary_world(original,(ray.Q(1,3),)*3)
    require(anchor==tuple(map(ray.Q,angular['anchor_world_exact'])),
            'alternate_chart_claimed_repositioned_or_artificial_source_origin')
    display=old.dense.thin.side_map(cap)
    listed=set()
    for i,j,rank in ex['source_rows']:
        require((i,j) not in listed and 0<=i<len(cap['meshes']) and 0<=j<len(cap['meshes'][i]['faces'])
                and display[cap['meshes'][i]['object_id']] and rank in (0,1,3),
                'alternate_chart_uses_hidden_scope_generated_or_duplicate_input_triangle_as_original_blocker')
        listed.add((i,j))
    if not ex['candidates']:
        require(ex.get('selected_candidate') is None and ex['edge_local_samples']==0,
                'all_angular_cells_refused_but_address_or_success_claimed')
        return {'state':ex['state'],'actual_original_rows':len(listed)}
    expected={(i,j) for i,m in enumerate(cap['meshes']) if display[m['object_id']] for j in range(len(m['faces']))}
    require(listed==expected,'selected_chart_proposal_did_not_check_every_original_displayed_face')
    out={}
    for key,entry in ex['candidates'].items():
        chart=ex['charts'][entry['chart']]
        u,v,n=(tuple(map(ray.Q,vector)) for vector in chart['basis_world_exact'])
        p=tuple(map(ray.Q,entry['slopes_exact']))
        cell=[tuple(map(ray.Q,row)) for row in entry['cell_xy_exact']]
        window=[tuple(map(ray.Q,row)) for row in chart['window_xy_exact']]
        directions=tuple(map(ray.Q,entry['ray_world_exact']))
        require(chart['completed'] and chart['final_cells']>0 and view.pixel.inside(p,cell,strict=True)
                and all(view.pixel.inside(q,window) for q in cell)
                and all(d==w+a*p[0]+b*p[1] for d,w,a,b in zip(directions,n,u,v,strict=True)),
                'claimed_current_candidate_not_inside_proved_actual_alternate_chart_cell')
        pose=entry['pose']
        _,actual,_=ray.eye_ray(pose)
        lhs=np.array(list(map(float,actual)))
        rhs=np.array(list(map(float,directions)))
        blocker=ray.nearest_ray(cap,display,anchor,actual,exclude=source)
        refused=entry['state']=='camera_clearance_uncertain'
        require(np.allclose(lhs/np.linalg.norm(lhs),rhs/np.linalg.norm(rhs),rtol=0,atol=2e-13)
                and ((refused and not entry['samples'] and not entry['hits']) or (not refused and blocker is None)),
                'productive_alternate_chart_world_direction_or_original_centroid_ray_blocked_by_real_scene')
        out[key]={'source_current_centroid_proven_clear_here':blocker is None,'candidate_refused':refused,
                  'exact_angular_proposal':list(map(str,directions)),'chart':entry['chart']}
    samples=sample_pixels(ex['candidates'],cap,source)
    batches=(ex.get('foreground_feedback') or {}).get('batches',[])
    require(ex['edge_local_samples']==sum(row['address_count'] for row in samples.values())
            ==sum(b['sample_range'][1]-b['sample_range'][0] for b in batches)
            and all(0<b['sample_range'][1]-b['sample_range'][0]<=8 for b in batches),
            'one_extra_local_angular_query_contains_unmetered_probes')
    win=ex.get('selected_candidate')
    if win is not None:
        require(samples[win]['actual_target_hits']>=16 and win==edge['selected_candidate']
                and optics['first_valid_frame']==2 and same_pose(ex['candidates'][win]['pose'],optics['constructed_frames'][1]['same_actual_camera_matrices']),
                'alternate_chart_claim_cross_pooled_16_or_wrong_actual_raster_camera')
    else:
        require(all(q['actual_target_hits']<16 for q in samples.values()),
                'unselected_camera_reports_qualified_pixels_but_no_actual_scope_result')
    return {'state':ex['state'],'actual_original_rows':len(listed),'original_source_cone_directions':out,
            'actual_depth_probe_counts':samples,'actually_selected_same_camera':win}


def authorized_source(root,label,a):
    suite,prior=SOURCE[label]
    p=root.parent/prior/'review/admin/holdout_inputs'/f'{label}.json'
    old=root.parent/PRIOR/'preflight/history_paired'/suite/label/'B'
    inp=pin(p)
    witness=pin(old/'RX.bin')
    require(inp['sha256']==a['disclosed'][label]['input_sha256']
            and witness['sha256']==a['disclosed'][label]['mcp_sha256'],
            'prior_disclosed_calibration_input_or_actual_closed_original_MCP_bytes_changed')
    expected=read(p)
    require(expected['capture']==read(old/'CAPTURE.json')
            and expected['arguments']==json.loads((old/'TX.bin').read_bytes().splitlines()[1])['params']['arguments'],
            'old_signed_reachable_optical_proof_not_same_original_full_capture_and_arguments')
    return expected,inp,old


def calibration(root):
    files,a,request=plan_inputs(root)
    signed_rays=read(files['ray_calibrated']['path'])
    signed_charts=read(files['chart_calibrated']['path'])
    result={}
    for label,(suite,past) in SOURCE.items():
        raw,inp,old_path=authorized_source(root,label,a)
        capture=raw['capture']
        display=old.dense.thin.side_map(capture)
        candidate=a['disclosed'][label]
        r=signed_rays[label]
        cal=root.parent/past/'review/admin/holdout_runs/CAL'/label
        frame=read(cal/'FRAME.json')
        its_png=pin(frame['image_path'])
        its_npz=pin(frame['arrays_path'])
        f=read(old_path/'WORK.json')['producer'][0]['facts']['focus']
        target=source_role(capture,f)[0]
        face=f['primary_source_triangle_index']
        y,x=r['visible_pixel']
        require(its_png['sha256']==frame['image_sha256']==r['certified_image_sha256']
                and its_npz['sha256']==frame['arrays_sha256'] and face==r['source'],
                'guide_software_actual_original_PNG_or_current_selected_face_not_the_known_saved_source')
        with np.load(its_npz['path'],allow_pickle=False) as n, Image.open(its_png['path']) as rgb:
            idx=int(n['face_patch_offsets'][target])+face
            mask=(n['owners']==target)&(n['triangle_ids']==idx)
            pixels=int(mask.sum())
            require(pixels==candidate['calibration']==r['calibrated_pixels'] and pixels>=16
                    and mask[y,x] and np.array_equal(np.asarray(rgb),n['color'])
                    and list(n['display_object_mask'])==[display[m['object_id']] for m in capture['meshes']],
                    'actual_certified_guide_current_exact_source_pixel_area_or_display_mismatch')
            calc=ray.proof_at_pixel(capture,display,frame['pose'],(target,face),y,x)
            require(calc['actual_intersection'] is None and
                    math.isclose(float(n['depth'][y,x]),float(ray.Q(calc['positive_eye_depth_m_exact'])),rel_tol=2e-13,abs_tol=1e-13),
                    'guide_ray_is_not_independently_clear_to_original_selected_surface_with_actual_depth')
        midpoint=calc.pop('centroid_intersection')
        if midpoint is not None:
            depth,i,j=midpoint
            blocker={'object':capture['meshes'][i]['name'],'original_source_row':j,'parameter_exact':str(depth)}
        else:
            blocker=None
        require((blocker is None)==r['centroid_clear'] and (blocker is None or
                (blocker['object'],blocker['original_source_row'])==(r['centroid_front']['object'],r['centroid_front']['source'])),
                'actual_old_witness_centroid_blocker_differs_from_independent_original_ray')
        chart=None
        if label in signed_charts:
            trace=read(old_path/'WORK.json')['producer'][0]['focus_occluder_edge']['cross_plane']
            axis=[tuple(map(ray.Q,p)) for p in trace['chart_basis_world_exact']]
            z,slopes=ray.slope(axis,list(map(ray.Q,calc['ray_world_exact'])))
            require(trace['state']=='no_open_cell' and trace['slope_limit']==16 and
                    (z<0 or max(map(abs,slopes))>16) and (z>0)==signed_charts[label]['front'],
                    'old_16_slope_domain_did_not_independently_exclude_actual_reachable_view')
            chart={'forward_normal_coefficient_exact':str(z),'two_slopes_exact':list(map(str,slopes)),'old_slope_limit':16}
        result[label]={'source_input':inp,'guide_frame':pin(cal/'FRAME.json'),'guide_PNG':its_png,'guide_NPZ':its_npz,
                       'six_source_pixel_reference_only':pixels,'orthographic_original_ray':calc,
                       'centroid_original_front_blocker':blocker,'original_chart_miss':chart,'guide_runtime_usage':False}
    return {'passed':True,'fixture':files,'reference_only_actual_original_views':result,
            'actual_software_draws':0,'formal_Blender':0,'model_calls':0,**script_pins()}


def archived_scope(r,params):
    x=read(r/'WORK.json')
    cap=read(r/'CAPTURE.json')
    px=read(r/'PROCESS.json')
    tx=[json.loads(s) for s in (r/'TX.bin').read_bytes().splitlines()]
    rx=[json.loads(s) for s in (r/'RX.bin').read_bytes().splitlines()]
    require(px['exit']==0 and x['closed']==['stdio_eof'] and len(x['producer'])==1 and len(tx)==len(rx)>=2
            and tx[1]['method']=='tools/call' and tx[1]['params']['name']=='human_eye_scene_observe'
            and tx[1]['params']['arguments']==params['arguments'] and cap==params['capture']
            and all(a['id']==b['id'] for a,b in zip(tx,rx,strict=True)),
            'archive_receiver_is_not_actual_closed_zero_host_subprocess_with_exact_original_capture_and_arguments')
    source=old.view.old.public_payload(rx[1])
    body,images=source
    p,=x['producer']
    proof=nearest(cap,p,body)
    actual=frames(r,p,body,images,cap,proof)
    require(len(x['rasters'])==actual['actual_rasters'],
            'archive_raster_count_is_not_real_original_recorded_actual_draws')
    return {**actual,'original_TX':pin(r/'TX.bin'),'original_RX':pin(r/'RX.bin'),'actual_work_and_producer':pin(r/'WORK.json'),
            'original_runtime_binary_capture':pin(r/'CAPTURE.json'),'closed_actual_process':pin(r/'PROCESS.json'),
            'product_probe_provenance':probe(p,cap,proof,actual)}


def archived(root):
    files,a,_=plan_inputs(root)
    history=root/'preflight/history_paired/RESULT.json'
    record=read(history)
    _,match=official(root,'B')
    require(record['passed'] and record['processes']==388 and record['Blender']==record['models']==0
            and record['source']=={'A':BASE[1],'B':match['source_sha256']},
            'complete_194_independent_sealed_production_history_replay_did_not_close_without_loss')
    results={}
    for lab,(suite,_) in SOURCE.items():
        answers,raw,old_origin=authorized_source(root,lab,a)
        r=root/'preflight'
        runs={'A':r/'history_baseline'/suite/lab,'B':r/'history_paired'/suite/lab/'B'}
        score={arm:archived_scope(p,answers) for arm,p in runs.items()}
        old_counts=a['disclosed'][lab]['baseline_pixels']
        require(score['A']['actual_source_pixel_counts']==old_counts==[0,0]
                and score['A']['status']=='unknown'
                and score['A']['local_and_ordinary_work']['local_total']==a['disclosed'][lab]['additional_local_samples']
                and score['A']['nearest']==score['B']['nearest'],
                'actual_original_current_baseline_or_true_measured_role_gap_changed_between_installed_arms')
        x,y=(score[k]['constructed_frames'][0] for k in 'AB')
        require(x['PNG']['sha256']==y['PNG']['sha256'] and
                x['same_actual_camera_matrices']==y['same_actual_camera_matrices'] and raster_arrays_equal(x,y),
                'overridden_or_replaced_first_same_asset_picture_would_not_prove_second_eye_recovery')
        results[lab]={'source_original':raw,'runs':score,'recovered':score['B']['first_valid_frame'] is not None,
                      'remaining_reason':score['B']['reason'] if score['B']['first_valid_frame'] is None else None}
    gained=[k for k,result in results.items() if result['recovered']]
    miss=[k for k,result in results.items() if not result['recovered']]
    if 'r03' in record['suites']['independent_63']:
        detail=record['suites']['independent_63']['r03']
        if detail['A']['status']=='unknown' and detail['B']['status']=='complete':
            source=root/'preflight/history_baseline/independent_63/r03'
            historical={'capture':read(source/'CAPTURE.json'),'arguments':
                        json.loads((source/'TX.bin').read_bytes().splitlines()[1])['params']['arguments']}
            before=archived_scope(source,historical)
            after=archived_scope(root/'preflight/history_paired/independent_63/r03/B',historical)
            extra={'label':'r03','actual_independently_verified_new_observation':after,'original_baseline':before}
        else:
            extra={'label':'r03','baseline':detail['A']['status'],'candidate':detail['B']['status']}
    else:
        extra=None
    return {'passed':True,'archived_positive_denominator':len(SOURCE),'actual_recovered':gained,'remaining_unknown':miss,
            'closed_source_194_AB':pin(history),'separate_archived_cases':results,'formal_Blender':0,'model_calls':0,
            'earlier_known_reachable_outside_fixed_six':extra,'original_public_inputs':files,**script_pins()}


def raster_arrays_equal(x,y):
    fields=('color','depth','owners','triangle_ids','face_patch_offsets','display_object_mask')
    with np.load(x['NPZ']['path'],allow_pickle=False) as first,np.load(y['NPZ']['path'],allow_pickle=False) as second:
        return all(first[k].dtype==second[k].dtype and first[k].shape==second[k].shape
                   and first[k].tobytes()==second[k].tobytes() for k in fields)


def fixture(root):
    files,a,public=plan_inputs(root)
    raw=pin(root/'preflight/fixture/ASSET_BINDING.json')
    mark=read(raw['path'])
    require(mark['passed'] and mark['save_count']==mark['source_authoring_saves']==1 and mark['rasters']==0
            and mark['reopened_source_exact'] and mark['plan']['sha256']==PLAN,
            'product_used_an_unfrozen_or_resaved_stock_fixture')
    for name in ('asset','ordinary_rail_asset','stock','requests','scopes','proof','authoring','plan','prior_formal_source','builder','builder_dependency'):
        checked(mark[name])
    stock=read(mark['stock']['path'])['scenarios']
    q=read(mark['requests']['path'])
    require(set(stock)=={'RAIL','h13','h14'} and set(q['arguments'])=={'RAIL_NATURAL','h13','h14'}
            and q['arguments']['h13']==q['arguments']['h14']==public['arguments']
            and read(checked(q['ordinary_original']))['arguments']['role01']==q['arguments']['RAIL_NATURAL']
            and read(checked(q['original_same_public_task']))==public,
            'frozen_same_natural_literal_or_ordinary_natural_role_control_changed')
    return {**files,'asset_binding':raw,'stock':mark['stock'],'requests':mark['requests']},mark,stock,q['arguments']


def verify_capture(cap,scope,stock):
    pinned=stock[scope]
    stored=read(checked(pinned['raw']))
    mesh=cap['meshes']
    ids=[m['object_id'] for m in mesh]
    actual=[[m['name'],m['object_id']] for m in mesh]
    require(ids==[geometry.object_id(m['name']) for m in mesh]==sorted(set(ids))
            and actual==pinned['stock_order']
            and geometry.persistent_sha(cap)==geometry.persistent_sha(stored)
            and set(ids)==set(cap['host_identity']['object_instances']),
            'actual_current_native_capture_is_not_the_frozen_sorted_stock_order_full_geometry_display')


def verify_native_calibration(root,mark,stock):
    proof=read(checked(mark['proof']))
    p=root/'preflight/native_calibration/RESULT.json'
    r=read(p)
    votes={}
    for name,q in r['scopes'].items():
        require(q['exact_reopened_source']==stock[name]['raw'] and q['measured_rasters']==1,
                'native_reopened_optical_existence_raster_not_bound_to_actual_current_meshes')
        c=read(checked(q['exact_reopened_source']))
        verify_capture(c,name,stock)
        target=proof['archive_object_role_map'][name]['Component A']['host_id']
        index=ident(c['meshes'],{'host_id':target})
        topology=ray.bounded_chamber(c,proof['archive_object_role_map'][name],proof['construction_local_grid_denominator'],name=='h14')
        old_cal=read(checked(q['same_archived_pose_identity']))
        f=read(checked(q['frame_record']))['frame']
        npz,png=pin(f['arrays_path']),pin(f['image_path'])
        require(r['passed'] and f['pose']==old_cal['pose']
                and f['image_sha256']==png['sha256'] and f['arrays_sha256']==npz['sha256'],
                'native_existence_measurement_does_not_hold_actual_same_optical_camera_and_its_full_arrays')
        with np.load(npz['path'],allow_pickle=False) as n,Image.open(png['path']) as im:
            owned=(n['owners']==index)&(n['triangle_ids']==n['face_patch_offsets'][index])
            pixels=int(owned.sum())
            require(np.array_equal(np.asarray(im),n['color']) and pixels==q['selected_source_pixels']
                    and ((pixels>=16) if name=='h13' else pixels==0),
                    'native_guide_open_or_fully_closed_pixels_not_actual_same_current_source_mask')
            if name=='h13':
                y,x=(int(i) for i in np.argwhere(owned)[len(np.argwhere(owned))//2])
                checked_ray=ray.proof_at_pixel(c,old.dense.thin.side_map(c),f['pose'],(index,0),y,x)
                require(checked_ray['actual_intersection'] is None,
                        'witness_actual_current_open_native_camera_has_a_nearer_real_face')
                checked_ray.pop('centroid_intersection')
            else:
                checked_ray=None
        votes[name]={'optical_reference_only_frame':q['frame_record'],'original_png':png,'actual_arrays':npz,
                     'native_open_or_closed_geometry':topology,'actual_guide_source_pixels':pixels,
                     'one_independent_original_interior_ray':checked_ray}
    require(set(votes)=={'h13','h14'},'missing_independent_physical_opening_and_full_closure_reopen')
    return {'pinned_calibration':pin(p),'pair':votes}


def native_roles(w,cap,scope,mark):
    f=w['body']['facts']['task_focus']
    ref=w['body']['binding']
    require(f['status']=='resolved' and all(f['binding'][k]==ref[k] for k in ('capture_state','document_epoch','source_binding_sha256','scene_revision')),
            'current_language_task_did_not_resolve_bound_active_observation_roles')
    if scope=='RAIL':
        proof=material.exact_roles(cap,'role01',roles,geometry)
        allowed=proof['target'],proof['winners'][0]
        require(proof['actual_target_name']=='M21' and proof['actual_reference_names']==['M13'],
                'existing_natural_rail_geometric_role_control_changed')
    else:
        sizes=tuple(ray.Q(x,10**6) for x in (104055,60551,15967))
        t=ray.Q(1,10**6)
        m=cap['meshes']
        boxes=[roles.bounds(mesh) for mesh in m]
        possible=[i for i,b in enumerate(boxes) if roles.match(b,sizes,t)]
        focal=[i for i in possible if old.dense.thin.side_map(cap)[m[i]['object_id']]]
        i,=focal
        refs=[j for j in possible if boxes[j][2][1]<boxes[i][2][0]]
        j,=refs
        allowed=i,j
        expected=read(mark['proof']['path'])['archive_object_role_map'][scope]
        require(m[i]['object_id']==expected['Component A']['host_id'] and m[j]['object_id']==expected['Component B']['host_id'],
                'exact_native_quantized_dimensions_and_negative_Z_ref_disagree_with_authoring_ancestry')
    require(allowed==(old.role_value(f['focal']['selected'],cap),old.role_value(f['reference']['selected'],cap)),
            'actual_public_semantic_roles_are_not_the_unique_geometry_current_selected_instances')
    return allowed


def native_close(folder,replay,installed,mark,stock,ready,closed):
    spawned=read(folder/'probed/SPAWN.json')
    term=read(folder/'probed/CLOSED.json')
    host=read(folder/'HOST_EXIT.json')
    cfg=read(checked(spawned['normal_production_config']))
    require(spawned['pid']==term['pid'] and term['closed_from_public_eof']
            and term['process_exit']==term['trailing_bytes']==host['returncode']==0
            and (folder/'probed/TRAILING_STDOUT.bin').stat().st_size==0
            and host['read_only_close']==closed and closed['raw_host_geometry_unchanged']
            and spawned['installed_production_source']==pin(Path(installed['installation']['path'])/'human_eye_plugin/production_server.py')
            and Path(cfg['project_root']).resolve()==Path(installed['installation']['path']).resolve()
            and cfg['blender']['host']=='127.0.0.1' and cfg['blender']['port']==ready['port']
            and ready['initial_scope']=='RAIL',
            'actual_normal_installed_packaged_CLI_readonly_TCP_ownership_and_process_EOF_close_wrong')
    moves=closed['controls'] if replay else closed['scope_controls']
    require([(x['operation'],x['before'],x['after']) for x in moves]==[('switch','RAIL','h13'),('switch','h13','h14'),('finish','h14','RAIL')],
            'true_cold_native_host_did_not_open_ordered_distinct_scenarios_then_restore_actual_rail')
    if replay:
        require(closed['read_only_replay'] and closed['closure_requested'] and closed['scenario']=='RAIL'
                and ready['asset']==mark['asset'] and ready['rail_asset']==mark['ordinary_rail_asset'],
                'zero_Blender_qualification_peer_masqueraded_as_original_native_capture')
        terminal=term['closed_ns']
    else:
        z=read(folder/'BLENDER_SPAWN.json')
        require(z['pid']==ready['pid']==host['pid']==closed['pid'] and closed['failure'] is None
                and closed['restored_scope']=='RAIL',
                'genuine_owned_native_Blender_PID_or_restore_receipt_invalid')
        for filename,key,slot_key in (('input.blend','asset','asset'),
                                      ('ordinary_rail.blend','ordinary_rail_asset','rail_asset')):
            own=pin(folder/filename)
            require(own==ready[slot_key]==closed[slot_key+'_before']==closed[slot_key+'_after']
                    and own['sha256']==mark[key]['sha256'],'true_native_asset_changed_during_ordinary_or_focus_task')
        verify_capture(read(checked(closed['initial'])),'RAIL',stock)
        verify_capture(read(checked(closed['final'])),'RAIL',stock)
        for k,row in enumerate(moves,1):
            require(read(folder/'control'/f'{k:03d}_RX.json')==row and checked(row['request']).parent==folder/'control',
                    'actual_native_ordered_switch_no_original_closed_control_packet')
            verify_capture(read(checked(row['before_capture'])),row['before'],stock)
            verify_capture(read(checked(row['after_capture'])),row['after'],stock)
        terminal=closed['close_ns']
    return {'actual_process_close':pin(folder/'probed/CLOSED.json'),'owned_HOST_EXIT':pin(folder/'HOST_EXIT.json'),
            'host_lifecycle':pin(folder/'HOST_CLOSED.json'),'closed_timestamp':terminal}


def actual(root,arm,folder,args,*,replay):
    files,mark,stock,expected=args
    install,site=official(root,arm)
    result,reg,idx,ready,closed=(read(folder/p) for p in
        ('RESULT.json','REGISTERED.json','WIRE_INDEX.json','HOST_READY.json','HOST_CLOSED.json'))
    stage='FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json'
    require(result['passed'] and not result['failures'] and result['blender_started'] is not replay
            and result['replay_only']==replay and tuple(result['actual_business_labels'])==tuple(reg['public_business'])==ROSTER
            and result['public_wire_calls']==len(idx)==8 and result['actual_business_calls']==6
            and reg['installation']==install and reg['arm']==arm and reg['fixture']==files['asset_binding']
            and result['immutable_original_fixture']==mark['asset'] and result['immutable_ordinary_asset']==mark['ordinary_rail_asset']
            and result['model']==reg['models']==0 and reg['stage']==('qualify' if replay else 'run')
            and reg['freeze']==(None if replay else pin(root/'preflight'/stage)),
            'actual_formal_or_software_closed_install_asset_or_work_denominator_mismatch')
    terminal=native_close(folder,replay,site,mark,stock,ready,closed)
    host=flow.stock_tcp(folder,closed,pin,read,replay=replay)
    require(tuple(h['event']['scenario'] for h in host)==('RAIL',)*4+('h13','h14')
            and all(r['event']['command']=='capture' for r in host),
            'normal_stock_TCP_hid_extra_geometry_reads_or_negative_scope')
    for item in host:
        c=item['actual_stock_capture']
        verify_capture(c,item['event']['scenario'],stock)
    wires=flow.public_transactions(folder,idx,pin,read,site['source_sha256'])
    require(tuple(k for k,w in wires.items() if w['tx']['method']=='tools/call')==ROSTER,
            'installed_original_public_MCP_scope_request_count_drift')
    trace=flow.verify_profile(folder,wires,pin,read,site)
    observed=trace['observed']
    scored={}
    for name in ROSTER:
        w=wires[name]
        rec=w['receipt']
        ax=w['tx']['params']['arguments']
        scope='RAIL' if name.startswith('RAIL_') else name
        prod=observed[rec['id']]['producer']
        cap=old.matched_capture(host,w,replay)
        require(cap is not None and not rec['rejected'],'formal_current_task_source_missing_or_false_public_rejection')
        verify_capture(cap,scope,stock)
        if name=='RAIL_EXPLICIT':
            i,j=source_role(cap,w['body']['facts']['focus'])
            q=ax['query']
            require('task_instruction' not in ax and ax['include_image'] is True and q['mode']=='active_observation'
                    and q['focus']['task_region']['relation']=='nearest_surface' and len(q['objects'])==1
                    and scored['RAIL_NATURAL']['nearest']['objects']==[cap['meshes'][k]['name'] for k in (i,j)],
                    'same_existing_direct_selector_Control_was_not_the_real_ordinary_natural_task_surface')
            old.known_selector(q['objects'][0],cap,i)
            old.known_selector(q['focus']['task_region']['reference'],cap,j)
        else:
            original=expected['RAIL_NATURAL'] if scope=='RAIL' else expected[name]
            current={**original,'include_image':name!='RAIL_NO_IMAGE'}
            require(ax==current and ax['query']=={'mode':'active_observation'},'natural_task_tx_contains_role_camera_source_or_guide')
            i,j=native_roles(w,cap,scope,mark)
        witness=nearest(cap,prod,w['body'],(i,j))
        if name=='RAIL_WARM':
            reference=scored['RAIL_NATURAL']
            require(prod['work']['result_cache_hit'] and prod['work']['frame_reuses']==1
                    and prod['work']['raster_completed']==0 and w['images']==wires['RAIL_NATURAL']['images']
                    and w['body']['facts']['focus']['sample']==wires['RAIL_NATURAL']['body']['facts']['focus']['sample'],
                    'ordinary_warm_natural_request_re_drew_or_lost_original_source_png')
            proof={'status':'complete','actual_rasters':0,'nearest':witness,
                   'reused_original_frame':reference['delivered']['PNG']}
        elif name=='RAIL_NO_IMAGE':
            require(w['body']['status']=='predicted' and prod['work']['raster_completed']==0 and not w['images']
                    and not w['body']['frames'] and w['body']['facts']['focus']['sample'] is None,
                    'ordinary_semantic_noimage_claims_raster_evidence')
            proof={'status':'predicted','actual_rasters':0,'nearest':witness}
        else:
            proof=frames(folder,prod,w['body'],w['images'],cap,witness)
            proof['product_probe_provenance']=probe(prod,cap,witness,proof)
            if scope=='RAIL':
                require(proof['status']=='complete' and proof['first_valid_frame']==1 and proof['actual_source_pixel_counts'][0]>=16
                        and witness['distance_m']==.5,'ordinary_first_native_geometry_source_role_or_valid_image_regression')
            else:
                require(witness['source_rows']==[0,0] and math.isclose(witness['distance_m'],.03125,rel_tol=0,abs_tol=1e-7),
                        'h13_or_h14_actual_original_true_task_pairs_or_native_quantized_surface_gap_missed')
                if name=='h14':
                    require(proof['status']=='unknown' and proof['actual_source_pixel_counts']==[0,0],
                            'fully_closed_native_negative_claimed_visible_current_source')
        scored[name]={**proof,'original_TX':rec['tx'],'original_RX':rec['rx'],'original_private':observed[rec['id']]['file']}
    meter=pin(folder/'probed/audit.jsonl')
    renders=sum(json.loads(row)['event']=='active_observation_render_attempt' for row in Path(meter['path']).read_bytes().splitlines())
    reopens=prior_reopens(folder,wires,terminal['closed_timestamp'])
    require(renders==sum(q['actual_rasters'] for q in scored.values()) and result['originals_reopened']==len(reopens),
            'observed_actual_raster_and_original_path_receipts_incomplete')
    return {'passed':True,'arm':arm,'formal_Blender':int(not replay),'model_calls':0,'actual_rasters':renders,
            'actual_public_business_calls':len(ROSTER),'actual_public_wire_calls':len(idx),'actual_stock_TCP_calls':len(host),
            'slot_elapsed_ns':result['complete_slot_ns'],'cases':scored,'original_images_reopened':reopens,
            'actual_terminal_process_proof':terminal,'exact_runtime':install,'actual_native_wire_index':pin(folder/'WIRE_INDEX.json'),
            'actual_RESULT':pin(folder/'RESULT.json'),'actual_raster_meter':meter,'passive_producer':trace['raw_receipt']}


def prior_reopens(folder,wires,terminal):
    selected=tuple(k for k,v in wires.items() if v['images'])
    return old.opened_files(folder,wires,terminal,selected)['actual_same_host_png_paths']


def earlier_task_controls(root):
    base=root/'preflight/disclosed_replay'
    before,after=(base/a for a in 'AB')
    make=load(Path(__file__).with_name('disclosed_replay.py'),'actual_prior_archive_persisted_task_inputs')
    archived_inputs,archived_requests,original=make.frozen_inputs(root)
    roster=[x['label'] for x in archived_requests]
    require(len(roster)==len(set(roster))==16 and set(archived_inputs['scenarios'])==set(roster)
            and sum(x.startswith('prior_k') for x in roster)==5,
            'prior_public_archive_and_independent_five_control_denominator_wrong')
    known={}
    account={}
    for side in 'AB':
        p=base/side
        _,install=official(root,side)
        result=read(p/'RESULT.json')
        m=read(p/'OBSERVED.json')
        require(result['passed'] and result['closed_process_exit']==0 and result['source_host_closed']
                and result['model_calls']==result['formal_Blender']==0
                and m['source_sha256']==install['source_sha256'] and m['actual_business_calls']==16 and m['passed']
                and read(p/'CAPTURE.json')==archived_inputs and read(p/'REQUESTS.json')==archived_requests,
                'actual_prior_task_production_archive_not_the_same_original_five_and_preceding_11_inputs')
        account[side]=pin(p/'RESULT.json')
    for item in archived_requests:
        k=item['label']
        cap=archived_inputs['scenarios'][item['asset']]
        arms={}
        for a,p in zip('AB',(before,after),strict=True):
            tx=read(p/k/'TX.bin')
            b,imgs=view.old.public_payload(read(p/k/'RX.bin'))
            require(tx['params']['arguments']==item['arguments'] and tx['params']['name']=='human_eye_scene_observe',
                    'unchanged_optical_task_regression_positive_used_same_authorized_raw_TX_without_hidden_roles')
            t=b['facts']['task_focus']
            row={'observation':b['status'],'task_reason':t['reason'],'true_public_image_count':len(imgs),
                 'raw_TX':pin(p/k/'TX.bin'),'raw_RX':pin(p/k/'RX.bin')}
            require(b['status']==original[k]['observation'] and t['status']==original[k]['resolution']
                    and t['reason']==original[k]['reason']
                    and [sha256(im).hexdigest() for im in imgs]==original[k]['image_sha256'],
                    'original_previous_private_now_released_controls_were_not_preserved_in_exact_raw_public_reply')
            if b['status']=='complete':
                v=read(p/k/'PRODUCER.json')
                i=old.role_value(t['focal']['selected'],cap)
                j=old.role_value(t['reference']['selected'],cap)
                nn=nearest(cap,v,b,(i,j))
                f=frames(p,v,b,imgs,cap,nn)
                require(f['first_valid_frame'] is not None and t['status']=='resolved',
                        'unchanged_source_focus_control_claimed_lost_or_invalid_actual_owner')
                row['closed_original_optical_png']=f['delivered']['PNG']
                row['actual_pixels']=f['delivered']['winning_source_pixels']
                row['nearest']=nn
            else:
                require(not imgs and t['status']=='unknown' and b['status']=='unknown',
                        'known_resolver_negative_or_unhandled_constraint_fabricated_a_visible_image')
            arms[a]=row
        x,y=(arms[a] for a in 'AB')
        require(x['observation']==y['observation'] and x['task_reason']==y['task_reason']
                and x['true_public_image_count']==y['true_public_image_count']
                and (not x.get('closed_original_optical_png') or (x['closed_original_optical_png']['sha256']
                     ==y['closed_original_optical_png']['sha256'] and x['nearest']==y['nearest'])),
                'affected_or_lost_prior_task_independent_authored_unknown_or_complete_original')
        known[k]=arms
    return {'known_16_closed_original_processes':account,'cases':known,'prior_source_focus_5':
            [k for k in roster if k.startswith('prior_k')],'earlier_task_11':[k for k in roster if not k.startswith('prior_k')]}


def totals(rows):
    return {k:sum(r[k] for r in rows.values()) for k in ('actual_rasters','formal_Blender','model_calls',
            'actual_public_business_calls','actual_public_wire_calls','actual_stock_TCP_calls')}


def pair_native(rows):
    first,second=(rows[a]['cases'] for a in 'AB')
    merged={}
    for tag in ('h13','h14'):
        x,y=(rows[tag] for rows in (first,second))
        require(x['original_TX']['sha256']==y['original_TX']['sha256']
                and x['nearest']['distance_squared_m2_exact']==y['nearest']['distance_squared_m2_exact']
                and x['nearest']['source_rows']==y['nearest']['source_rows']==[0,0]
                and x['constructed_frames'][0]['PNG']['sha256']==y['constructed_frames'][0]['PNG']['sha256']
                and raster_arrays_equal(x['constructed_frames'][0],y['constructed_frames'][0]),
                'original_native_A_B_task_frame_source_or_current_exact_distance_changed')
        merged[tag]={'baseline_source_pixels':x['actual_source_pixel_counts'],
                     'candidate_source_pixels':y['actual_source_pixel_counts'],
                     'actual_status':y['status'],'actual_stop_reason':y['reason'],
                     'native_new_recovery':x['first_valid_frame'] is None and y['first_valid_frame'] is not None,
                     'candidate_original_image':y['delivered']['PNG']}
        if y['first_valid_frame']==2:
            a,b=y['constructed_frames']
            require(a['frame_identity']!=b['frame_identity']
                    and not same_pose(a['same_actual_camera_matrices'],b['same_actual_camera_matrices'])
                    and not raster_arrays_equal(a,b),
                    'identical_RGB_cannot_be_used_as_evidence_without_different_owned_source_pixels_depth_and_camera')
            merged[tag]['uniform_rgb_png_matches_first_view']=a['PNG']['sha256']==b['PNG']['sha256']
            merged[tag]['different_actual_scoped_owner_source_and_depth_array_receipt']=[a['NPZ'],b['NPZ']]
    require(first['RAIL_NATURAL']['delivered']['PNG']['sha256']==second['RAIL_NATURAL']['delivered']['PNG']['sha256']
            and first['RAIL_EXPLICIT']['delivered']['PNG']['sha256']==second['RAIL_EXPLICIT']['delivered']['PNG']['sha256'],
            'old_rail_natural_or_existing_explicit_ordinary_current_image_lost')
    return merged


def qualify(root):
    f=fixture(root)
    path=root/'preflight/production_replay_qualification_final'
    rows={a:actual(root,a,path/a,f,replay=True) for a in 'AB'}
    return {'passed':True,'arms':rows,'fixture':f[0],**script_pins(),**totals(rows),
            'same_scope_optical_A_B':pair_native(rows),'actual_native_source_guide_validation':verify_native_calibration(root,*f[1:3]),
            'installed_separate_16_archived_task_controls':earlier_task_controls(root)}


def gate(root,arm,f):
    path=root/'preflight'/('FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json')
    d=read(path)
    members=d['inputs']
    require(d['batch']==BATCH and d['stage']==('baseline' if arm=='A' else 'candidate')
            and d['asset_binding']==f['asset_binding'] and d['task_matrix']==f['requests']
            and d['baseline_installation']==official(root,'A')[0] and d['candidate_installation']==official(root,'B')[0]
            and d['limits']=={'native_slots':2,'model_calls':0,'actual_rasters_per_request':2,'additional_local_points':64}
            and all(v in members for v in script_pins().values()),'wrong_actual_formal_source_runtime_and_budgets')
    for item in members:
        checked(item)
    return pin(path),d


def formal(root,phase):
    f=fixture(root)
    ack,baseline=gate(root,'A',f[0])
    a=root/'slots/A'
    if phase=='A':
        data=actual(root,'A',a,f,replay=False)
        return {**data,'exact_A_gate':ack,'asset_and_admission':f[0],'original_closed_A_file_inventory':old.past.closed_inventory(a),
                **script_pins()}
    candidate,step=gate(root,'B',f[0])
    known=pin(root/'preflight/A_AUDIT.json')
    accepted=read(known['path'])
    require(step['baseline_freeze']==ack and step['baseline_audit']==known and known in step['inputs']
            and accepted['passed'] and accepted['arm']=='A' and accepted['formal_Blender']==1
            and accepted['actual_RESULT']==pin(a/'RESULT.json') and accepted['exact_A_gate']==ack
            and accepted['asset_and_admission']==f[0] and all(accepted[k]==v for k,v in script_pins().items())
            and accepted['original_closed_A_file_inventory']==old.past.closed_inventory(a),
            'true_baseline_accepted_raw_byte_inventory_changed_before_paired_current_B')
    b=actual(root,'B',root/'slots/B',f,replay=False)
    rows={'A':accepted,'B':b}
    return {'passed':True,'arms':rows,**script_pins(),**totals(rows),'same_native_optical_A_B':pair_native(rows),
            'retained_original_A_audit_at_exact_candidate_freeze':known,'exact_B_gate':candidate,
            'closed_original_positive_archive_receipt':pin(root/'preflight/ARCHIVED_INSTALLED_AB_AUDIT.json')}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda x:Path(x).resolve(strict=True))
    parser.add_argument('phase',choices=('calibrate','archive','qualify','A','AB'))
    parser.add_argument('output',type=lambda x:Path(x).resolve())
    job=parser.parse_args()
    require(job.output.is_relative_to(job.root) and not job.output.is_relative_to(job.root/'review/admin'),
            'audit_receipt_path_not_current_authorized_run_root')
    bind(job.root)
    if job.phase in ('A','AB'):
        doc=formal(job.root,job.phase)
    else:
        doc={'calibrate':calibration,'archive':archived,'qualify':qualify}[job.phase](job.root)
    print(json.dumps(old.save(job.output,doc),ensure_ascii=False),flush=True)
