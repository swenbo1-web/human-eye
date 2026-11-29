"""Independently grade actual dense-scope frame, wire and installation evidence."""

import argparse
from collections import Counter
from copy import deepcopy
from fractions import Fraction as F
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

import numpy as np


BATCH='M4-ACTIVE-OBSERVATION-DENSE-SCOPE-001'
PAST='M4-ACTIVE-OBSERVATION-CROSS-PLANE-001'
PLAN='187300aafc4a66c0fc6202f6a81c6e787d501577f14de302c6ecedf168e928d9'
PAST_GRADE='fa238284858ecaaa3d0a2e58a86c8b55f0e0c89ad12371994248d0f1e5f94746'
PAST_ORACLE='0ed5932c7b01d977240f405b3d7ed61548b8da8e472aba841e0fd9e88c79df11'
INSTALL_A=('11d00968815f93f14285b517adfa6d5c2c2f2336',
           '19d6570a36d9241b0598e61c306ae83b8740ca94363813f299b5edbb3056d6ce')
ARCHIVES={
    'coarse':'fa0ac40f01156c51a95b63857ee1067e9b0ac440d3be4d7a85a59363269114c7',
    'boundary512':'92bfd57045bd8e0769cac9d52688587746e818ca4b8368d650a9a57b121842a6',
    'boundary513':'791b13c492c7001bedf2e7a32df28e2e6235566d09cd58a9b13a689d13871113',
    'dense':'8b4831cc24dbcd67cbf3167285a731642c521e145a5c9454617ddd8ffa929a31',
    'hidden_dense':'6e0f3a67a6458b8b225675de5983e152257709461dd62b9e46bc789926e12132',
}
PRIOR_RESULT='e67f121664b55d9d08854b890938a8ce09ed0b7793828cbef8a2fe7fbee1e795'
PRIOR_TRUTH='41d4674306a6d708b9494da915c66ba2449863b87a616fc7ada9ab8bba03a988'
TASKS=(*ARCHIVES,'dense_same_mesh','dense_blocked','dense_self_blocked')
NEGATIVES=('dense_blocked','dense_self_blocked')
SCOPES=('RAIL','EASY',*TASKS)
CAL='dense_scope_calibration'
NORMAL=('RAIL_DEFAULT','RAIL_DIRECTORY','RAIL_NEAREST','RAIL_WARM','RAIL_NO_IMAGE',
        'RAIL_REF_CURRENT','EASY_DIRECTORY','RAIL_STALE_REF','EASY_RECOVERY')


def load(path,name):
    spec=spec_from_file_location(name,path)
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def bind(root):
    global prev, dense, geometry, visual, thin, pin, read, emit, flow, old_chart, old_evidence, nearest_cache
    f=root.parent/PAST/'postflight/frozen_sources/verification/m4_active_observation_cross_plane_001'
    require((digest(f/'grade.py'),digest(f/'cross_plane_oracle.py'))==(PAST_GRADE,PAST_ORACLE),
            'immutable_prior_full_depth_source_or_analytic_camera_oracle_changed')
    prev=load(f/'grade.py','frozen_cross_plane_scoring')
    prev.bind(root.parent/PAST)
    dense=load(Path(__file__).with_name('dense_scope_oracle.py'),'current_dense_scope_oracle')
    geometry,visual,thin=prev.oracle,prev.visual,prev.thin
    pin,read,emit,flow=prev.pin,prev.read,prev.emit,prev.flow
    old_chart,old_evidence=prev.cross.chart_proof,prev.cross.evidence_proof
    nearest_cache={}
    visual.OCCLUDED=NEGATIVES
    visual.basic_probe=lambda arm,*args:prev.basic_probe('B',*args)
    visual.verify_contour=observe_cross_plane
    prev.cross.physical_rays=lambda c,s,a,d,g,t:dense.physical_rays(c,s,a,d,g,t,prev.cross.exact_ray_hit)
    prev.cross.chart_proof=dense_chart
    prev.cross.evidence_proof=dense_origin
    prev.physical_scene=lambda cap,label,truth,native,dependencies:geometry_scope(cap,label,truth,native)
    prev.TASKS=TASKS


def installed(root,arm):
    f=(root.parent/PAST if arm=='A' else root)/'preflight/INSTALL_CUSTODY.json'
    obj=read(f)
    require(obj['passed'] and (arm!='A' or (obj['candidate_commit'],obj['source_sha256'])==INSTALL_A),
            'official_read_only_installed_baseline_or_current_candidate_identity_wrong')
    return pin(f),obj


def earlier(root):
    p=root.parent/PAST/'review/admin/density_boundary'
    result,truth=(pin(p/f) for f in ('RESULT.json','TRUTH.json'))
    require((result['sha256'],truth['sha256'])==(PRIOR_RESULT,PRIOR_TRUTH),'known_density_boundary_diagnosis_changed')
    old=read(result['path'])
    cases={}
    ordinal_counts=(159,512,513,1181,157)
    for (label,h),count in zip(ARCHIVES.items(),ordinal_counts,strict=True):
        original=pin(p/'holdout_inputs'/f'{label}.json')
        require(original['sha256']==h,'previous_original_below_above_boundary_source_changed')
        source=read(original['path'])
        where=p/'holdout_runs/B'/label
        row=pin(where/'PRODUCER.json')
        producer=read(row['path'])
        stage=producer['focus_occluder_edge']['cross_plane']
        shown=thin.side_map(source['capture'])
        found=sum(len(m['faces']) for m in source['capture']['meshes'] if shown[m['object_id']])
        desired=count<=512
        require(found==count==stage['input_faces']==old[label]['displayed_face_count']
                and old[label]['remaining_open_control_pixels']==4095 and old[label]['reference_depth_equal']
                and old[label]['actual_rasters']==len(producer['constructed_frames'])==2
                and old[label]['selected']==producer['facts']['focus']['sample']['primary_surface_pixels']==(4095 if desired else 0)
                and stage['state']==old[label]['stage']==('matched' if desired else 'face_limit'),
                'previous_baseline_was_not_the_actual_true_512_face_budget_boundary')
        cases[label]={'original_input':original,'actual_original_producer':row,
                      'actual_original_reply':pin(where/'RESPONSE.json'),
                      'displayed_faces':found,'old_real_target_pixels':old[label]['selected'],
                      'old_detailed_rows':stage['faces_scanned'],'old_stage':stage['state'],
                      'independent_known_reachable_pixels':4095}
    return {'previous_actual_density_table':result,'previous_truth_index':truth,'cases':cases}


def documents(root):
    p=root/'preflight/fixture'
    mark={key:pin(p/name) for key,name in {
        'blend':'main.blend','asset_binding':'ASSET_BINDING.json','truth':'TRUTH.json',
        'requests':'REQUESTS.json','source':'CURRENT_SOURCE.json','stock':'STOCK_CAPTURE_INDEX.json',
    }.items()}
    a,t,c,n=(read(mark[k]['path']) for k in ('asset_binding','truth','requests','source'))
    require(root.name==BATCH and digest(root/'review/PLAN.md')==digest(root/'preflight/ADMIN_PLAN.md')==PLAN
            and a['reopened_source_exact'] and a['save_count']==1
            and prev.base.serial.same_pin(a['stock'],mark['stock'])
            and set(n['scenarios'])==set(SCOPES) and t['asset_sha256']==mark['blend']['sha256'],
            'current_frozen_plan_or_actual_native_authored_fixture_roster_changed')
    return mark,t,c,n


def geometry_scope(cap,label,t,n):
    if label=='RAIL':
        return prev.rail_scene(cap,t,n)
    scene=n['scenarios'][label]
    case=t['cases'][label]
    ordered=geometry.scene_binding(cap,scene,thin.side_map(cap),label)
    exact_geometry=geometry.persistent_sha(cap)
    require(cap['unit']=='m' and cap['coordinate_frame']=='world' and cap['source']=='blender'
            and exact_geometry==scene['stock_normalized_geometry_sha256']
            and [[r['object_name'],r['object_id']] for r in ordered]==scene['stock_order'],
            'actual_native_capture_does_not_own_all_reopened_current_ordered_sources_and_display/'+label)
    oi,target=prev.base.old.named(cap,case['target'])
    ri,ref=prev.base.old.named(cap,case['reference'])
    nearest_key=exact_geometry,oi,ri
    if nearest_key not in nearest_cache:
        nearest_cache[nearest_key]=geometry.exact_nearest(target,ref)
    measure,witness=nearest_cache[nearest_key]
    require(any(d[0]==0 for d in witness),'independent_current_native_nearest_source_0_is_not_legitimate/'+label)
    displayed=thin.side_map(cap)
    return {'current_actual_source_order':ordered,'winning_current_object_index':oi,'reference_current_object_index':ri,
            'source_triangle_index':0,'exact_gap_squared_m2':str(measure),'legal_nearest_source_pairs':sorted(witness),
            'current_mesh_counts':[len(cap['meshes']),sum(len(m['vertices']) for m in cap['meshes']),
                                  sum(len(m['faces']) for m in cap['meshes'])],
            'displayed_face_count':sum(len(m['faces']) for m in cap['meshes'] if displayed[m['object_id']])}


def current(root,truth,native):
    f=pin(root/'preflight'/CAL/'CAPTURE.json')
    cap=read(f['path'])['scenarios']
    require(set(cap)==set(SCOPES),'current_closed_mount_has_wrong_input_scopes')
    proof={name:geometry_scope(geom,name,truth,native) for name,geom in cap.items()}
    require([proof[name]['displayed_face_count'] for name in ARCHIVES]==[159,512,513,1181,157],
            'real_current_native_mesh_budget_threshold_or_hidden_control_was_aliased')
    return f,cap,proof


def mesh_for(cap,truth,label,alias):
    role=next(row for row in truth['cases'][label]['role_mapping'] if row['archived_name']==alias)
    found=[m for m in cap[label]['meshes'] if (m['name'],m['object_id'])==(role['current_name'],role['current_id'])]
    require(len(found)==1,'authored_historical_mesh_name_alias_not_bound_to_current_stock_original/'+label+'/'+alias)
    return found[0]


def triangle_corners(mesh,rows=None):
    faces=mesh['faces'] if rows is None else [mesh['faces'][i] for i in rows]
    return [[mesh['vertices'][i] for i in f] for f in faces]


def frozen_rectangle(mesh):
    extent=((F(9,4),F(11,4)),(F(3,4),F(1)),(F(-3,2),F(-3,2)))
    values=[geometry.point(v) for v in mesh['vertices']]
    require(all((min(a),max(a))==b for a,b in zip(zip(*values,strict=True),extent,strict=True)),
            'original_density_variants_changed_distant_occupied_rectangle_position')
    edge=Counter()
    doubled_area=[]
    for f in mesh['faces']:
        a,b,c=(values[i][:2] for i in f)
        doubled_area.append((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))
        for pair in ((a,b),(b,c),(c,a)):
            edge[pair]+=1
    sign=1 if doubled_area[0]>0 else -1
    require(all(sign*x>0 for x in doubled_area) and sign*sum(doubled_area)==F(1,4),
            'raw_same_shape_planar_tessellations_have_overlap_orientation_or_uncovered_area')
    edges=[(a,b) for (a,b),count in edge.items() if count-edge[b,a]==1]
    require(all(abs(v-edge[b,a])<=1 for (a,b),v in edge.items()),
            'density_fixture_plane_has_overlapping_replica_source_boundaries')
    for dim in (0,1):
        other=1-dim
        for boundary in extent[dim]:
            pieces=sorted((min(a[other],b[other]),max(a[other],b[other]))
                          for a,b in edges if a[dim]==b[dim]==boundary)
            require(pieces and pieces[0][0]==extent[other][0] and pieces[-1][1]==extent[other][1]
                    and all(p[1]==q[0] for p,q in zip(pieces,pieces[1:])),
                    'changed_density_plane_boundary_instead_of_pure_tessellation')
    require(all(any(a[k]==b[k] and a[k] in extent[k] for k in (0,1)) for a,b in edges),
            'density_tessellation_contains_internal_uncovered_seam')
    return {'actual_planar_double_area_m2':str(sign*sum(doubled_area)),'oriented_triangle_count':len(doubled_area),
            'original_boundary_segments':len(edges),'unchanged_plane_z_exact_m':str(extent[2][0])}


def shape_controls(cap,truth,proof):
    core=truth['cases']['dense']
    target=next(x['archived_name'] for x in core['role_mapping'] if x['current_name']==core['target'])
    other=[r['archived_name'] for r in core['role_mapping'] if r['archived_name']!='Ancillary plate']
    held={}
    for label in ARCHIVES:
        for alias in other:
            a,b=(mesh_for(cap,truth,l,alias) for l in ('dense',label))
            require(a['vertices']==b['vertices'] and a['faces']==b['faces']
                    and thin.side_map(cap['dense'])[a['object_id']]==thin.side_map(cap[label])[b['object_id']],
                    'density_only_control_modified_another_actual_body_order_or_display/'+label)
        plane=mesh_for(cap,truth,label,'Ancillary plate')
        require(thin.side_map(cap[label])[plane['object_id']]==(label!='hidden_dense'),
                'actual_hidden_dense_control_still_participates_in_complete_scene_display')
        held[label]={**frozen_rectangle(plane),'full_displayed_faces':proof[label]['displayed_face_count']}
    p=mesh_for(cap,truth,'dense','Ancillary plate')
    a=np.asarray(triangle_corners(p))
    base=mesh_for(cap,truth,'dense',target)
    for label in ('dense_same_mesh','dense_self_blocked'):
        row=truth['cases'][label]['derived_variant']
        v=mesh_for(cap,truth,label,target)
        start,stop=row['ancillary_target_source_row_interval']
        chosen=np.asarray(triangle_corners(v,range(start,stop)))
        delta=float(np.max(np.abs(a-chosen)))
        require((start,stop)==(1,1025) and v['faces'][0]==base['faces'][0] and
                triangle_corners(v,[0])==triangle_corners(base) and delta<=4e-7
                and len(v['vertices'])>len(base['vertices']),
                'same_target_far_rows_changed_the_original_task_signature_or_remotely_placed_panel')
        held[label]={'far_merged_actual_source_range':[start,stop],'max_native_world_corner_delta_m':delta,
                     'task_original_source_row_preserved':0}
    outside=mesh_for(cap,truth,'dense_blocked','Front closure')
    inside=mesh_for(cap,truth,'dense_self_blocked',target)
    start,stop=truth['cases']['dense_self_blocked']['derived_variant']['blocker_target_source_row_interval']
    require(len(outside['faces'])==stop-start==12 and triangle_corners(outside)==triangle_corners(inside,range(start,stop)),
            'external_and_same_object_opaque_blocks_not_same_effective_original_world_triangles')
    held['dense_blocked']={'physical_front_cap_world_source_faces':12,'same_world_shape_as_embedded':True}
    held['dense_self_blocked'].update({'same_actual_opaque_cap_source_range':[start,stop],'same_world_shape_as_external':True})
    return held


def dense_chart(stage,capture,source,normal,geo,view):
    if 'geometry_scope' not in stage:
        return old_chart(stage,capture,source,normal,geo,view)
    # The parent verifier's scene-inventory proof expects unfiltered rows. Reuse
    # its exact geometry math on the actual detailed subset. The independent
    # coarse proof below separately accounts for every original excluded row.
    return old_chart({**stage,'candidates':{}},capture,source,normal,geo,view)


def dense_origin(stage,trace,capture,source,normal,geo,base,visual,pixel,view):
    record=stage['evidence']
    first,extra=[],[]
    limits={'mesh_face_limit','component_face_limit','support_limit','row_limit'}
    for e in record['first_frame']:
        owner,row=e['object_index'],e['source_triangle_index']
        if any(x['object_index']==owner and x['state']=='no_strict_axial_clearance'
                and row in x['source_triangle_indices'] for x in trace['components']):
            first.append(e)
        else:
            extra.append(e)
    if not extra:
        return old_evidence(stage,trace,capture,source,normal,geo,base,visual,pixel,view)
    capped=[x for x in (*trace['components'],*trace.get('patch_fallback',{}).get('components',[]))
            if x['state'] in limits]
    require(stage['input_faces']>512 and capped,'dense_fallback_first_origin_appeared_without_actual_previous_verified_cost_guard')
    accepted=[]
    for e in extra:
        i=e['frame_point_index']
        seed=trace['frame_points'][i]
        owner,row=e['object_index'],e['source_triangle_index']
        matched=seed['owner_object_index'],seed['owner_source_triangle_index']
        require(matched==(owner,row) and seed['state']=='verified_foreground'
                and not any(x['state']=='verified_foreground' and (x['owner_object_index'],x['owner_source_triangle_index'])==matched
                            for x in trace['frame_points'][:i]),
                'dense_fallback_source_not_first_actual_unaliased_original_frame_depth_for_its_mesh_row')
        accepted.append({**prev.cross.source_row(capture,'original_SCENE_after_exact_earlier_guard',owner,row),
                         'actual_original_same_frame_depth':seed,'older_reported_guard_states':[x['state'] for x in capped]})
    inner={**stage,'evidence':{**record,'first_frame':first}}
    old=old_evidence(inner,trace,capture,source,normal,geo,base,visual,pixel,view) if first or record['later_probe'] else {}
    return {**old,'actual_scene_foreground_after_prior_work_guard':accepted}


def observe_cross_plane(arm,label,producer,capture,source,body,checks,probes,done):
    stats=producer.get('focus_occluder_edge',{}).get('cross_plane')
    scoped=stats.get('geometry_scope') if stats else None
    require(scoped is None or arm=='B','baseline_was_not_the_registered_previous_non_scoped_install')
    observed=prev.inspect_contour('B',label,producer,capture,source,body,checks,probes,done)
    if scoped is not None and label.endswith('_WARM'):
        require(stats==done[label.removesuffix('_WARM')]['contour']['trace']['cross_plane'],
                'warm_used_different_current_source_geometry_scope_or_geometry_search')
    if scoped is not None and not label.endswith('_WARM'):
        details=dense.audit_scope(stats,capture,source,body['facts']['focus']['front_normal_world'],geometry,thin)
        observed['new_dense_scope_proof']=details
    return observed


def dispositions(arm,scores):
    out={}
    for label in TASKS:
        claim=scores[label]
        counts=[row['winning_source_pixels'] for row in claim['constructed_frames']]
        require(len(counts)==2 and counts[0]==0 and claim['first_valid_frame']==(2 if counts[1]>=16 else None),
                'dense_native_actual_first_second_source_ownership_does_not_support_claim/'+label)
        if label in ('coarse','boundary512','hidden_dense'):
            require(counts[1]>=16,'previous_valid_density_boundary_used_to_lose_route/'+label)
        if label in NEGATIVES:
            require(counts[1]==0 and claim['status']=='unknown','external_or_target_self_occlusion_reported_false_positive/'+label)
        trace=claim['contour'] or {}
        filtered=trace.get('new_dense_scope_proof')
        if arm=='B' and label=='dense_same_mesh' and counts[1]>=16:
            require(filtered and filtered['same_target_excluded_faces']>=1024
                    and filtered['proof_uses_original_source_rows'],'winning_same_mesh_density_case_did_not_prove_its_own_1024_remote_rows_excluded')
        out[label]={'pixels':counts,'qualified':counts[1]>=16,'stop':claim['stop_reason'],'scope':filtered,
                    'original_cross_plane_state':trace.get('trace',{}).get('cross_plane',{}).get('state')}
    return out


def compare(a,b):
    prior=prev.base.compare(a,b,TASKS)
    lhs,rhs=(dispositions(arm,x) for arm,x in zip('AB',(a,b),strict=True))
    for name,row in prior.items():
        gain=rhs[name]['qualified'] and not lhs[name]['qualified']
        require(not gain or rhs[name]['scope'] and rhs[name]['scope']['independent_directional_coarse_proof_exact'],
                'wider_actual_native_success_was_not_earned_by_any_proven_geometry_scope/'+name)
        row.update(gain=gain,A_scope=lhs[name]['scope'],B_scope=rhs[name]['scope'])
    return prior


def score_cases(arm,location,labels,records,cap,truth,proofs,current_args):
    visual.ORDER=labels
    scored={}
    render=[]
    addresses={}
    for label in labels:
        row=records[label]
        tx,rx,producer=row['tx'],row['rx'],row['producer']
        key=label.removesuffix('_WARM').removesuffix('_NO_IMAGE')
        expected=current_args.get(label,current_args[key])
        require(prev.tool_args({'tx':tx})==expected and row['raster_count']<=2,
                'actual_original_producer_case_bad_registered_public_request_or_raster_limit/'+label)
        data=prev.one_task(arm,label,location,tx,rx,producer,cap[key],row['rt_ns'],truth,proofs,scored,row['raster_count'])
        if row['raster_count']:
            render.extend((i+1,f['view']) for i,f in enumerate(data['constructed_frames']))
        scored[label]=data
        addresses[label]=row['raw']
    dispositions(arm,scored)
    return scored,render,addresses


def software(root,arms):
    fixture,truth,requests,native=documents(root)
    cap,scope,proof=current(root,truth,native)
    args={r['label']:r['arguments'] for r in requests}
    grades={}
    for arm in arms:
        folder=root/'preflight/dense_scope_controls/owned_call_replay'/arm
        result,closed=(read(folder/k) for k in ('RESULT.json','CHILD_CLOSE.json'))
        input_pin=pin(folder/'CAPTURE.json')
        labs=tuple(result['cases'])
        require(set(labs)==set(SCOPES) and read(input_pin['path'])['scenarios']==scope
                and input_pin['sha256']==result['capture_sha256']==closed['capture_sha256']
                and closed['passed'] and closed['source_host_closed'] and result['source_host_closed']
                and result['closed_process_exit']==result['model_calls']==result['formal_Blender']==0
                and result['host_reads']==closed['host_reads']==len(labs) and result['public_envelopes']==len(labs)+2
                and all(all(result['cases'][x['label']][k]==v for k,v in x.items()) for x in closed['events']),
                'actual_software_same_frozen_geometry_number_of_public_reads_or_child_normal_shutdown_not_valid')
        init=read(folder/'STARTUP/initialize_RX.bin')['result']['_meta']['human_eye']
        _,custody=installed(root,arm)
        require(init['source_kind']=='installed_distribution' and init['source_sha256']==custody['source_sha256'],
                'current_software_corpus_not_the_official_actual_installed_runtime')
        packets={}
        for label in labs:
            call=folder/label
            m={k:pin(call/f) for k,f in {'tx':'TX.bin','rx':'RX.bin','producer':'PRODUCER.json'}.items()}
            actual=result['cases'][label]
            require(m['tx']['bytes']==actual['request_bytes'] and m['rx']['bytes']==actual['response_bytes'],
                    'original_public_software_bytes_do_not_match_current_receipts')
            packets[label]={**{k:read(value['path']) for k,value in m.items()},'raw':m,
                            'raster_count':actual['actual_rasters'],'rt_ns':actual['elapsed_ns']}
        scored,views,original=score_cases(arm,folder,labs,packets,scope,truth,proof,args)
        require(len(views)==18 and [v for _,v in views]==[e['view'] for p in result['cases'].values() for e in p['raster_events']],
                'actual_frame_draw_logs_wrong_or_offline_raster_denominator_changed')
        grades[arm]={'formal_case_results':scored,'actual_software_draws':len(views),'case_dispositions':dispositions(arm,scored),
                     'actual_installed_source':init,'actual_result':pin(folder/'RESULT.json'),'original_public_wire_and_producer':original}
    pair=compare(grades['A']['formal_case_results'],grades['B']['formal_case_results']) if arms=='AB' else None
    return {'passed':True,'fixture':fixture,'arms':grades,'cross_arm':pair,'capture':cap,
            'formal_Blender':0,'models':0,'offline_actual_rasters':18*len(arms),
            'audit_script':pin(__file__),'dense_scope_oracle':pin(dense.__file__)}


def actual_slot(root,arm,path,fixture,truth,native,scope,args,*,replay):
    custody,install=installed(root,arm)
    result,idx,registered,ready,closed=(read(path/f) for f in
        ('RESULT.json','WIRE_INDEX.json','REGISTERED.json','HOST_READY.json','HOST_CLOSED.json'))
    business=(*NORMAL,*TASKS)
    require(result['passed'] and not result['failures'] and result['blender_started'] is not replay and result['replay_only']==replay
            and result['immutable_original_fixture']==fixture['blend']
            and result['immutable_ordinary_asset']==truth['cases']['RAIL']['archive'] and result['originals_reopened']==11
            and result['actual_business_calls']==17 and result['public_wire_calls']==len(idx)==21
            and tuple(result['actual_business_labels'])==tuple(registered['public_business'])==business
            and registered['arm']==arm and registered['installation']==custody and registered['fixture']==fixture['asset_binding']
            and registered['models']==result['model']==0,'actual_native_public_full_case_roster_or_assets_changed')
    gate=root/'preflight'/('FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json')
    require(registered['stage']==('qualify' if replay else 'run')
            and registered['freeze']==(None if replay else pin(gate)),'actual_slot_registration_uses_wrong_wheel_approval')
    processes=prev.audit_process_stages(path,install,ready,closed,replay=replay)
    tcp=flow.stock_tcp(path,closed,pin,read,replay=replay)
    require(len(tcp)==17,'actual_stock_peer_observation_count_changed')
    control=closed['controls' if replay else 'scope_controls']
    expected=[('switch','RAIL','EASY'),('fresh_connector','EASY','EASY'),
              *[('switch',x,y) for x,y in zip(SCOPES[1:],SCOPES[2:])],('finish',SCOPES[-1],'RAIL')]
    require([(x['operation'],x['before'],x['after']) for x in control]==expected,
            'actual_normal_ordinary_document_transition_and_measured_dense_scope_order_changed')
    if not replay:
        for i,state in enumerate(control,1):
            require(read(path/'control'/f'{i:03d}_RX.json')==state and state['request']==pin(state['request']['path'])
                    and ready['opened_ns']<=state['started_ns']<=state['closed_ns']<=closed['close_ns'],
                    'actual_native_scope_control_after_owned_close_or_missing_frozen_wire')
            if state['operation']!='fresh_connector':
                for phase in ('before','after'):
                    pinrow=state[phase+'_capture']
                    require(pinrow==pin(pinrow['path']),'actual_native_readonly_bracket_source_digest_changed')
                    geometry_scope(read(pinrow['path']),state[phase],truth,native)
    wires=flow.public_transactions(path,idx,pin,read,install['source_sha256'])
    require(tuple(name for name,z in wires.items() if z['tx']['method']=='tools/call')==business,'actual_stdio_registered_call_order_changed')
    tools=[wires[f'{phase}_TOOLS_LIST']['rx']['result']['tools'] for phase in ('ordinary','probed')]
    require(tools[0]==tools[1] and sum(t['name']=='human_eye_scene_observe' for t in tools[0])==1,
            'actual_profiled_branch_replaced_public_ordinary_tool_schema')
    ordinary=prev.rail_public(path,wires,tcp,truth,native,scope,None,replay)
    profile=flow.verify_profile(path,wires,pin,read,install)
    require(set(profile['observed'])=={wires[label]['receipt']['id'] for label in TASKS},
            'scoped_passive_probe_writer_does_not_match_exact_original_public_requests')
    packets,actual,proof={},{},{}
    for label in TASKS:
        w=wires[label]
        rec=w['receipt']
        mark=profile['observed'][rec['id']]
        require(rec['run']=='probed' and rec['scope']==label and not rec['rejected'],
                'actual_frozen_dense_case_received_wrong_document_or_rewritten_parameters')
        actual[label]=prev.observe_stock_cap(tcp,w,label,replay=replay)
        proof[label]=geometry_scope(actual[label],label,truth,native)
        producer=mark['producer']
        draws=producer['work']['raster_completed']
        require(draws==w['body']['image_delivery']['new_raster_attempts']==2,'actually_issued_second_frame_missing_or_more_than_two')
        packets[label]={'tx':w['tx'],'rx':w['rx'],'producer':producer,'raster_count':draws,'rt_ns':rec['closed_ns']-rec['started_ns'],
                        'raw':{'TX':rec['tx'],'RX':rec['rx'],'producer':mark['file']}}
    cases,render,addresses=score_cases(arm,path,TASKS,packets,actual,truth,proof,args)
    log={}
    for kind,need in (('ordinary',[(1,'SCENE')]*2),('probed',render)):
        recorded=pin(path/kind/'audit.jsonl')
        clocks=[json.loads(b) for b in Path(recorded['path']).read_bytes().splitlines()]
        rows=[(p['attempt'],p['view_name']) for p in clocks if p['event']=='active_observation_render_attempt']
        require(rows==need,'measured_real_product_draw_phase_receipt_does_not_match_the_physical_score')
        log[kind]={'ledger':recorded,'renders':len(rows)}
    require(len(render)==16,'fixed_host_dense_actual_raster_inventory_changed')
    reopened=prev.image_readbacks(path,wires,read(path/'probed/CLOSED.json')['closed_ns'] if replay else closed['close_ns'])
    return {'passed':True,'arm':arm,'formal_Blender':int(not replay),'model_calls':0,'actual_rasters':18,
            'actual_public_business_calls':17,'actual_public_wire_calls':21,'complete_slot_ns':result['complete_slot_ns'],
            'runtime_source_sha256':install['source_sha256'],'run_result':pin(path/'RESULT.json'),
            'closed':pin(path/'HOST_EXIT.json'),'public_wires':pin(path/'WIRE_INDEX.json'),
            'cases':cases,'case_raw_addresses':addresses,'case_dispositions':dispositions(arm,cases),
            'tool_directory_sha256':prev.base.old.fingerprint(tools[0]),
            'native_worker_wire':{'transport':'stock_BlenderMCPHost_loopback_TCP','calls':len(tcp),
               'host_source':'readonly_replay' if replay else 'genuine_owned_stock_Blender',
               'TX_bytes':sum(e['event']['tx']['bytes'] for e in tcp),
               'RX_bytes':sum(e['event']['rx']['bytes'] for e in tcp),'processes':processes,'closed_stock_peer':pin(path/'HOST_CLOSED.json')},
            'public_flow':{'ordinary':ordinary,'passive_runtime_trace':profile['raw_receipt'],
              'private_profile_writes_ns':profile['measured_writes_ns'],'raster_audits':log,'image_readbacks':reopened}}


def certify_guides(root,fixture,truth,scope,proof,cap):
    source=pin(root/'preflight'/CAL/'RESULT.json')
    bundle=read(source['path'])
    closure=pin(root/'preflight'/CAL/'CLOSED_CONTROL_PROOF.json')
    require(bundle['passed'] and bundle['actual_Blender']==bundle['model']==0 and bundle['raster_count']==32
            and bundle['source']==cap and set(bundle['cases'])==set(TASKS) and read(closure['path'])['passed'],
            'actual_fixed_original_camera_and_independent_close_calibration_did_not_complete')
    for name,rows in bundle['cases'].items():
        winner=proof[name]['winning_current_object_index']
        starts=np.r_[0,np.cumsum([len(m['faces']) for m in scope[name]['meshes']])]
        expected={k:0 for k in ('same_qualified_pose','lower_opening','upper_opening','behind')} if name in NEGATIVES else {
            'same_qualified_pose':4095,'lower_opening':3144,'upper_opening':6145,'behind':0}
        require({k:rows[k]['pixels'] for k in rows}==expected,'current_native_guides_genuine_open_or_sealed_owner_evidence_unexpected')
        for note in rows.values():
            f=note['frame_record']
            r=read(f['path'])
            require(f==pin(f['path']) and r['PNG']==pin(r['PNG']['path']) and r['NPZ']==pin(r['NPZ']['path'])
                    and r['target_current_object_index']==winner and r['target_source_triangle_index']==0,
                    'original_independent_fixed_direction_png_array_or_selected_source_revision_changed')
            with np.load(r['NPZ']['path'],allow_pickle=False) as a:
                mask=(a['owners']==winner)&(a['triangle_ids']==starts[winner])
                require(np.array_equal(a['face_patch_offsets'],starts) and int(mask.sum())==note['pixels']==r['source0_pixels']
                        and sha256(mask.tobytes()).hexdigest()==r['task_owner_mask_sha256'],
                        'fixed_source_owner_pixels_not_bound_to_true_candidate_side_control')
    return {'original_measured_32_guides':source,'readonly_negative_geometry_proof':closure}


def calibrate(root):
    fixture,truth,_,native=documents(root)
    c,scopes,derived=current(root,truth,native)
    return {'passed':True,'fixture':fixture,'historical':earlier(root),'actual_reopened':c,
            'current_geometry':derived,'different_tessellation_same_plane_controls':shape_controls(scopes,truth,derived),
            'original_fixed_guide_evidence':certify_guides(root,fixture,truth,scopes,derived,c),'models':0,'formal_Blender':0,
            'audit_script':pin(__file__),'dense_scope_oracle':pin(dense.__file__)}


def runtime(root,arms,*,replay):
    fixture,truth,requests,native=documents(root)
    _,scopes,_=current(root,truth,native)
    args={r['label']:r['arguments'] for r in requests}
    results={}
    for arm in arms:
        if not replay:
            name='FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json'
            f=read(root/'preflight'/name)
            opts=f['limits']
            require(f['batch']==BATCH and opts['formal_Blender']==2 and opts['additional_points']==64
                    and opts['actual_rasters_per_request']==2 and opts['model_calls']==0,
                    'actual_registered_quality_or_cost_boundary_changed_before_native_slot')
            needed={Path(__file__).resolve(),Path(dense.__file__).resolve()}
            require(needed<={Path(z['path']) for z in f['inputs']} and all(pin(z['path'])==z for z in f['inputs']),
                    'original_frozen_scorer_dependencies_were_modified_before_real_grade')
        folder=root/('preflight/production_replay_qualification_final' if replay else 'slots')/arm
        results[arm]=actual_slot(root,arm,folder,fixture,truth,native,scopes,args,replay=replay)
    return results


def ack(root):
    qualify=runtime(root,'AB',replay=True)
    fixture,truth,_,native=documents(root)
    _,files,proof=current(root,truth,native)
    failure=root.parent/'M4-NEAREST-FOCUS-TASK-GEOMETRY-001/preflight/A_BASELINE_AUDIT.json'
    malformed=root.parent/'M4-NEAREST-FOCUS-ENUMERABLE-VIEWS-001/preflight/GRADER_CALIBRATION_FINAL.json'
    require(read(failure)['passed'] is False,'old_failed_admission_could_be_replayed_as_acceptance')
    try:
        read(malformed)
    except (ValueError,json.JSONDecodeError) as error:
        truncation=str(error)
    else:
        raise ValueError('earlier_frozen_full_invalid_json_was_accepted')
    wrong=deepcopy(files['dense'])
    wrong['meshes'][0],wrong['meshes'][1]=wrong['meshes'][1],wrong['meshes'][0]
    try:
        geometry_scope(wrong,'dense',truth,native)
    except ValueError as error:
        order=str(error)
    else:
        raise ValueError('actual_stock_order_incorrectly_reindexed_without_original_capture')
    row=qualify['B']['cases']['dense_same_mesh']['contour']
    forged=deepcopy(row['trace']['cross_plane'])
    wanted=proof['dense_same_mesh']['winning_current_object_index']
    bad=next(v for v in forged['geometry_scope']['objects'] if v['object_index']==wanted)
    bad['rejected_runs'].insert(0,[0,1,0])
    try:
        dense.audit_scope(forged,files['dense_same_mesh'],proof['dense_same_mesh'],
            qualify['B']['cases']['dense_same_mesh']['nearest']['front_normal_world'],geometry,thin)
    except ValueError as error:
        scope_refusal=str(error)
    else:
        raise ValueError('coarse_cut_could_wrongly_exclude_the_actual_original_task_triangle')
    return {'passed':True,'actual_unmodified_live_entry_preflight':qualify,'fixture':fixture,
            'formal_Blender':0,'models':0,'actual_software_cli_rasters':36,'malformed_prior_ack_sha256':digest(malformed),
            'prior_failed_verifier_ack':pin(failure),'truncation_refusal':truncation,'wrong_current_stock_order_refusal':order,
            'proved_coarse_scope_cannot_cull_touching_actual_task_geometry':scope_refusal,'audit_script':pin(__file__)}


def formal(root,arms):
    measured=runtime(root,arms,replay=False)
    if arms=='A':
        return {**measured['A'],'audit_script':pin(__file__)}
    pair=compare(*(x['cases'] for x in measured.values()))
    gains=[name for name,k in pair.items() if k['gain']]
    actual_B=measured['B']['case_dispositions']
    quality=all(actual_B[name]['qualified'] for name in TASKS if name not in NEGATIVES)
    return {'passed':True,'arms':measured,'cross_arm':pair,'new_native_recoveries':gains,
            'dense_meets_all_engineering_quality_cases':quality,'actual_rasters':36,'formal_Blender':2,'model_calls':0,
            'audit_script':pin(__file__),'dense_scope_oracle':pin(dense.__file__)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('phase',choices=('calibrate','ack','offline-A','offline-AB','A','AB'))
    parser.add_argument('output',type=Path)
    a=parser.parse_args()
    bind(a.root)
    if a.phase.startswith('offline-'):
        data=software(a.root,a.phase.split('-')[1])
    elif a.phase in ('calibrate','ack'):
        data=(calibrate if a.phase=='calibrate' else ack)(a.root)
    else:
        data=formal(a.root,a.phase)
    emit(a.output,data)


if __name__=='__main__':
    main()
