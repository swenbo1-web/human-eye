"""Grade the installed CLI's original observations, scope and continued-camera evidence."""

import argparse
from copy import deepcopy
from fractions import Fraction as F
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

import numpy as np


BATCH='M4-ACTIVE-OBSERVATION-USABILITY-001'
PREVIOUS='M4-NEAREST-FOCUS-CONNECTED-OCCLUDER-PATCH-001'
PLAN='6dc90929b563ee9bae73d591c62136aedd5383680862d3085617fc459d055229'
A_COMMIT='357d1f7302a6e3e88a899d592c3d8e45c13913fe'
A_RUNTIME='bb9985e89603a263d4976ae6442e9360f7ef762e159ced716db8c02aef7c359c'
PREVIOUS_GRADE='27c5dc9c4978b1d856a838c1166d4044752ac051c358dff29169b5a2fbf76ee0'
PREVIOUS_ORACLE='7427f6559d4418cd1800394b7a7d1ad269b323c689f6da46cf2c971a6e9bfb01'
ARCHIVES={'p05s':'d5e20ea7b1815fba64b60980d5bfefaa89d79155bfcb5fa6f40c98d735d6efd6',
          'p05w':'2e0bdc1bbc1a4b4c46db480a2570a2cb93251f6625ba89837f9fc630bb070ff7',
          'p07w':'c1accf05b4519a529e8484cabef648a66f1dbb9cd2764d57e88c4b9eb202a0f7'}
CERTIFICATES='df453657edc795afc01ab1db8fde132315bcba4164bf8ebfea97e468a25cf703'
GUIDES='37d7691cc9156ad1e1a6cc32628e7183f066a8bc7894e711228d76adb9602085'
PRIORITY=('p05s','p05s_WARM','p05s_NO_IMAGE','p05w','ROTATED_OPEN','CLOSED')
SCOPES=('EASY','p05s','p05w','ROTATED_OPEN','CLOSED')
SOFTWARE=('p05s','p05w','ROTATED_OPEN','CLOSED','EASY')
SOFTWARE_WARM=(*PRIORITY,'EASY')
CAL='usability_calibration'


def load(path,name):
    spec=spec_from_file_location(name,path)
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def bind(root):
    global prev, pg, old, oracle, patch, serial, pin, read, emit, require, co, pixel, thin
    past=root.parent/PREVIOUS
    ref=past/'postflight/frozen_sources/verification/m4_nearest_focus_connected_occluder_patch_001'
    if (digest(ref/'grade.py'),digest(ref/'patch_oracle.py'))!=(PREVIOUS_GRADE,PREVIOUS_ORACLE):
        raise ValueError('prior_actual_independent_audit_code_or_exact_full_depth_changed')
    prev=load(ref/'grade.py','previous_actual_welded_scope_grader')
    prev.bind(past)
    co=load(Path(__file__).with_name('continuation_oracle.py'),'current_continued_camera_exact_geometry')
    pg,old,oracle,patch,serial=(prev.prior,prev.old,prev.oracle,prev.patch,prev.full)
    pixel,thin=prev.pixel,serial.thin
    pin,read,emit,require=prev.pin,prev.read,prev.emit,co.require
    pg.OCCLUDED=('CLOSED',)
    pg.ORDER=SOFTWARE_WARM
    pg.basic_probe=probe_baseline
    pg.verify_contour=check_continuation
    prev.ARCHIVES={}


def prior_source(root):
    directory=root.parent/PREVIOUS/'review/admin'
    references={}
    for case,expected in ARCHIVES.items():
        path=directory/'holdout_inputs'/f'{case}.json'
        record=pin(path)
        require(record['sha256']==expected,'prior_discovered_current_source_geometry_differs/'+case)
        references[case]={'record':record,'raw':read(record['path'])}
    calibrated,cert=(pin(directory/n) for n in ('CALIBRATED.json','PATCH_CERTIFICATES.json'))
    require(calibrated['sha256']==GUIDES and cert['sha256']==CERTIFICATES,'previous_real_calibration_or_shapes_changed')
    p5=read(calibrated['path'])['p05']
    require(p5['identical_complete_depth_owner_source_directions']==7 and p5['calibrated']['near_opening']==2886,
            'prior_measured_p05_true_opening_was_not_2886_actual_pixels')
    return directory,references,calibrated,cert


def diagnose_prior(root):
    directory,data,cal,cert=prior_source(root)
    reports={}
    for case in ('p05s','p05w'):
        parent=directory/'holdout_runs/B'/case
        prod,reply=(read(parent/n) for n in ('PRODUCER.json','RESPONSE.json'))
        c=data[case]['raw']['capture']
        outcome,images=old.public_payload(reply)
        require(outcome['status']=='unknown' and len(images)==1 and prod['work']['raster_completed']==2,
                'old_genuine_p05_seam_or_welded_discovery_miss_not_preserved')
        target_oid,_=old.named(c,'Component A')
        source={'winning_current_object_index':target_oid,'source_triangle_index':0}
        actual=[old.audit_frame(parent,frame,c,prod,target_oid,0) for frame in prod['constructed_frames']]
        require([x['winning_source_pixels'] for x in actual]==[0,0],'old_p05_true_owner_source_count_changed')
        trace=prod['focus_occluder_edge']
        seeds=pg.contour_first_frame(trace,c,source,prod['constructed_frames'][0],actual[0],outcome)
        require(len(seeds)==16 and {c['meshes'][v['object_index']]['name'] for v in seeds}=={'J3'},
                'previous_first_real_p05_evidence_does_not_identify_only_J3')
        part=trace['patch_fallback']
        valid=[]
        for batch in part['foreground_feedback']['batches']:
            tag=batch['candidate']
            m=part['candidates'][tag]
            lo,hi=batch['sample_range']
            samples=m['samples'][lo:hi]
            if len(samples)==8 and all(f.get('owner_object_index')==2 and f.get('owner_source_triangle_index')==21 for f in samples):
                valid.append({'camera':tag,'source_row':21,'owner':'J1','first_depth_points':samples})
        require(len(valid)==1,'previous_8_actual_full_scene_J1_source_21_batch_not_found_on_same_view')
        reports[case]={'source':data[case]['record'],'actual_frames':actual,'original_first_scene_J3':seeds,
                       'actual_failed_camera_J1_batch':valid[0],'raw_producer':pin(parent/'PRODUCER.json'),
                       'original_public_reply':pin(parent/'RESPONSE.json')}
    return {'historical_calibration':cal,'geometry_certificates':cert,'historically_proved_p05':reports}


def probe_baseline(arm,label,producer,checks):
    stage=producer['stages'].get('focus_view_direction_selection')
    selected=stage.get('chosen_candidate') if stage else None
    if selected!='OCCLUDER_CONTINUATION_0':
        return prev.basic_probe('B',label,producer,checks)
    require(arm=='B' and len(checks)==2 and not any(stage['votes'].values()),
            'new_secondary_camera_ran_before_original_uniform_probe_exhaustion')
    current=max(stage['votes'],key=stage['votes'].__getitem__)
    projected={**producer,'stages':{**producer['stages'],
        'focus_view_direction_selection':{**stage,'chosen_candidate':current}}}
    frames=[checks[0],{**checks[1],'target_to_eye_unit':stage['directions_world'][current]}]
    return {**prev.original_probes('B',label,projected,frames),'old_choice':selected}


def check_continuation(arm,label,producer,capture,source,body,checks,probes,done):
    trace=producer.get('focus_occluder_edge')
    stage=trace.get('continuation') if trace else None
    work=producer['work']
    if label.endswith('_WARM') and stage is not None:
        same=done[label.removesuffix('_WARM')]['contour']
        require(trace==same['trace'] and work.get('focus_occluder_continuation_probe_samples',0)==0,
                'warm_read_changed_pinned_original_two_layer_measurements_or_paid_another_probe')
    if stage is None or label.endswith('_WARM'):
        return prev.verify_contour('B',label,producer,capture,source,body,checks,probes,done)
    top=producer['stages']['focus_view_direction_selection']
    part=trace.get('patch_fallback')
    before=probes['real_old_local_samples']
    consumed=trace['edge_local_samples']
    extra=stage['edge_local_samples']
    patch_count=part['edge_local_samples'] if part else 0
    whole_count=consumed-extra-patch_count
    require(arm=='B' and len(checks)==2 and stage['schema']=='observed-occluder-continuation-v1'
            and stage['view_limit']==1 and stage['row_check_limit']==1024 and 0<=len(stage['candidates'])<=1
            and 0<=before==trace['previous_local_samples'] and 0<=whole_count and 0<=extra
            and before+consumed<=64 and stage['previous_local_samples']==before+whole_count+patch_count
            and 64-stage['previous_local_samples']>=16 and stage['previous_rows_checked']==(part['rows_checked'] if part else 0)
            and 0<=stage['rows_checked']<=1024-stage['previous_rows_checked']
            and 0<=stage['mesh_faces_scanned']<=trace['mesh_faces_scanned']<=4096
            and work.get('focus_occluder_continuation_probe_samples')==extra
            and work['focus_occluder_edge_probe_samples']==consumed
            and work['focus_total_probe_samples']==probes['old_uniform_samples']+before+consumed
            and not any(top['votes'].values())
            and top['started_ns']<=trace['started_ns']<=stage['started_ns']<=stage['closed_ns']<=trace['closed_ns']<=top['closed_ns'],
            'new_continuation_spent_more_than_the_unchanged_64_guard_or_used_an_earlier_successful_stage')
    blockers=pg.contour_first_frame(trace,capture,source,producer['constructed_frames'][0],checks[0],body)
    n=body['facts']['focus']['front_normal_world']
    components,edges=pg.contours(trace,capture,source,n)
    if part:
        require(part['previous_local_samples']==before+whole_count and not part.get('selected_candidate'),
                'continued_camera_discarded_completed_original_connected_patch_success')
        patch_proof=prev.verify_retained_patch(part,trace,capture,source,n)
        patch_samples=prev.original_samples(capture,source,part,part['previous_local_samples'])
    else:
        patch_proof=patch_samples=None
    whole_samples=prev.original_samples(capture,source,{**trace,'selected_candidate':None,'edge_local_samples':whole_count},before)
    continued=prev.original_samples(capture,source,stage,stage['previous_local_samples'])
    attempts=[]
    for i,item in enumerate(stage['attempts']):
        candidate=next((c for c in stage['candidates'].values() if c['lead_index']==i),None)
        record,parent=co.prove_lead(item,trace,capture,source,oracle,pixel,thin,pg.independent_sample)
        shape=co.support_geometry(item,record,capture,source,n,oracle,patch) if 'forward_source_triangle_indices' in item else None
        require((item['state']=='supported')==(candidate is not None), 'selected_or_unmodeled_secondary_continuation_lead')
        tested=co.prove_pose(item,candidate,record,parent,shape,oracle) if candidate is not None else None
        attempts.append({'preceding_stage':item['preceding_stage'],'old_camera':item['preceding_candidate'],
                         'new_owner':item['object_index'],'owner_name':capture['meshes'][item['object_index']]['name'],
                         'new_source_triangle':item['source_triangle_index'],'actual_old_8_observed_depth_centres':item['samples'],
                         'actual_camera_proof':tested,'decision':item['state']})
    chosen=stage.get('selected_candidate')
    require(chosen==trace.get('selected_candidate') and len(attempts)>0 and (chosen is None or chosen=='OCCLUDER_CONTINUATION_0'),
            'genuine_secondary_camera_selection_drifted_from_sample_ledger')
    if chosen:
        camera=stage['candidates'][chosen]
        final=producer['constructed_frames'][1]
        require(top['chosen_candidate']==chosen and trace['state']==stage['state']=='matched'
                and continued['only_selected_camera_owned_pixels']>=16
                and {k:v for k,v in final['pose'].items() if k!='name'}=={k:v for k,v in camera['pose'].items() if k!='name'},
                'actual_second_frame_was_not_the_proven_original_continued_pose_with_same_view_16')
        with np.load(checks[1]['NPZ']['path'],allow_pickle=False) as original:
            for point in camera['samples']:
                rc=point['row'],point['column']
                owner=int(original['owners'][rc])
                row=int(original['triangle_ids'][rc]-original['face_patch_offsets'][owner]) if owner>=0 else None
                require((None if owner<0 else owner)==point['owner_object_index'] and row==point['owner_source_triangle_index']
                        and (abs(float(original['depth'][rc])-point['depth_m'])<=5e-10 if owner>=0 else point['depth_m'] is None),
                        'new_candidate_against_full_scene_did_not_reproduce_the_actual_published_frame_depth_and_sources')
    else:
        require(top['chosen_candidate'] in top['votes'] and stage['state']!='matched',
                'honest_unknown_with_unproven_continue_was_changed_to_claimed_new_view_success')
    return {'trace':trace,'actual_first_frame_foreground':blockers,'actual_connected_current_blockers':components,
            'true_indexed_exterior_edges':edges,'actual_scheduled_extra_sparse_probes':whole_samples,
            'patch_proof':patch_proof,'patch_probe_measurements':patch_samples,'continuation_attempts':attempts,
            'continuation_probes':continued,'all_extra_source_samples':consumed+before}


def inputs(root):
    places=root/'preflight/fixture'
    fixture={key:pin(places/name) for key,name in {'blend':'main.blend','asset_binding':'ASSET_BINDING.json',
             'requests':'REQUESTS.json','truth':'TRUTH.json','source':'CURRENT_SOURCE.json'}.items()}
    truth,corpus,native=(read(fixture[k]['path']) for k in ('truth','requests','source'))
    idx=pin(places/'STOCK_CAPTURE_INDEX.json')
    stock=read(idx['path'])
    asset=read(fixture['asset_binding']['path'])
    require(root.name==BATCH and digest(root/'review/PLAN.md')==digest(root/'preflight/ADMIN_PLAN.md')==PLAN
            and serial.same_pin(asset['stock'],idx) and truth['asset_sha256']==fixture['blend']['sha256']
            and tuple(z['label'] for z in corpus)==SOFTWARE and set(stock['scenarios'])==set(native['scenarios'])==set(SCOPES),
            'actual_frozen_plan_or_current_native_scene_inventory_changed')
    for name,entry in stock['scenarios'].items():
        live=pin(places/'stock_capture'/f'{name}.json')
        c=read(live['path'])
        expect=native['scenarios'][name]
        require(serial.same_pin(entry['raw'],live) and oracle.persistent_sha(c)==entry['capture_geometry_sha256']
                ==expect['stock_normalized_geometry_sha256'] and [[r['name'],r['object_id']] for r in c['meshes']]
                ==entry['stock_order']==expect['stock_order'],'actual_shipped_native_stock_binding_not_frozen/'+name)
    _,reference,_,_=prior_source(root)
    prior_capture=root.parent/PREVIOUS/'preflight/fixture/stock_capture/VISIBLE.json'
    reference['visible']={'record':pin(prior_capture),'raw':{'capture':read(prior_capture)}}
    return fixture,truth,corpus,native,{'stock_index':idx,'official_reopened_prior_sources':reference,
                                      'pairs':pin(places/'PAIR_GEOMETRY.json')}


def source_proof(cap,case,authored,name,sources):
    visible=thin.side_map(cap)
    order=oracle.scene_binding(cap,authored,visible,name)
    require(cap['unit']=='m' and cap['coordinate_frame']=='world' and cap['source']=='blender'
            and oracle.persistent_sha(cap)==authored['stock_normalized_geometry_sha256']
            and [[r['object_name'],r['object_id']] for r in order]==authored['stock_order'],
            'current_complete_scene_differs_from_authenticated_reopened_stock_meshes_display_and_face_rows/'+name)
    family={'EASY':'visible','ROTATED_OPEN':'p05w','CLOSED':'p07w'}.get(name,name)
    former=sources[family]
    require(serial.same_pin(case['archive'],former['record']),'current_control_not_bound_to_actual_reference_capture/'+name)
    h=former['raw']['capture']
    prior_display=thin.side_map(h)
    actual=authored['objects']
    bodies={r['name']:r for r in actual}
    mapped=[]
    matrix=case['authored_matrix']
    applied=case['concatenated_native_world_matrix']
    f32=thin.float32
    expected_applied=[[f32(x) for x in row] for row in matrix]
    if name=='ROTATED_OPEN':
        expected_applied[0][:3]=[-v for v in expected_applied[1][:3]]
        expected_applied[1][:3]=[f32(x) for x in matrix[0][:3]]
    require(applied==expected_applied,'same_source_world_transform_is_not_frozen_original_or_exact_quarter_turn')
    require(len(h['meshes'])==len(cap['meshes'])==len(case['role_mapping']), 'current_original_per_mesh_ordinal_domain_changed')
    for i,(origin,m,role) in enumerate(zip(h['meshes'],cap['meshes'],case['role_mapping'],strict=True)):
        p=origin['vertices']
        if case['anchored_local_basis']:
            m0=matrix[:3]
            t=[r[3] for r in m0]
            local=[[round(sum(m0[r][c]*(pnt[r]-t[r]) for r in range(3)),12) for c in range(3)] for pnt in p]
        else:
            local=p
        local=[[f32(x) for x in xyz] for xyz in local]
        world=[[sum(r[k]*q[k] for k in range(3))+r[3] for r in applied[:3]] for q in local]
        b=bodies[m['name']]
        require(role['old_row']==i and role['archived_name']==origin['name'] and role['archived_id']==origin['object_id']
                and role['current_id']==m['object_id'] and role['current_name']==m['name']
                and b['matrix_world']==applied and b['evaluated']['vertices_local_m']==local
                and m['vertices']==world and m['faces']==origin['faces']
                and visible[m['object_id']]==prior_display[origin['object_id']],
                'current_object_role_changed_actual_same_shape_sources_or_independent_stock_transform/'+name+'/'+origin['name'])
        mapped.append({'object_index':i,'role':role['archived_name'],'current_name':m['name'],'source_rows':len(m['faces'])})
    oid,target=old.named(cap,case['target'])
    rid,ref=old.named(cap,case['reference'])
    gap,pairs=oracle.exact_nearest(target,ref)
    require(any(x[0]==0 for x in pairs),'independently_recomputed_exact_global_nearest_does_not_use_original_source_0')
    return {'current_actual_source_order':order,'winning_current_object_index':oid,'reference_current_object_index':rid,
            'source_triangle_index':0,'exact_gap_squared_m2':str(gap),'legal_nearest_source_pairs':sorted(pairs),
            'triangles_bound_to_archived_binary32_world_rows':mapped}


def verify_selector(selector,capture,expected):
    require(type(selector) is dict and len(selector)==1 and next(iter(selector)) in ('name','id'),
            'public_task_selector_did_not_match_supported_name_or_runtime_id')
    key,value=next(iter(selector.items()))
    field='object_id' if key=='id' else key
    actual=[r for r in capture['meshes'] if r[field]==value]
    require(len(actual)==1 and actual[0]['name']==expected,'actual_public_selector_not_from_same_current_native_named_object')
    return {'selector':selector,'actual_stock_name':expected,'actual_stock_id':actual[0]['object_id']}


def priority_case(arm,label,scope,tx,rx,producer,cap,rtt,truth,proof,done,rasters):
    prefix=label.removesuffix('_WARM').removesuffix('_NO_IMAGE')
    evidence=truth['cases'][prefix]
    actual=tx['params']['arguments']['query']
    require(actual['mode']=='active_observation' and len(actual['objects'])==1
            and set(actual['focus'])=={'task_region'} and actual['focus']['task_region']['relation']=='nearest_surface',
            'actual_repeated_active_nearest_surface_request_changed_or_injected_a_camera')
    selected,reference=(verify_selector(selector,cap,name) for selector,name in (
        (actual['objects'][0],evidence['target']),(actual['focus']['task_region']['reference'],evidence['reference'])))
    # The preceding rubric receives the authenticated name alias for its old
    # input parser. Raw selector proof and complete physical results stay original.
    adapted=deepcopy(tx)
    q=adapted['params']['arguments']['query']
    q['objects']=[{'name':selected['actual_stock_name']}]
    q['focus']['task_region']['reference']={'name':reference['actual_stock_name']}
    t={**truth,'cases':{**truth['cases'],prefix:{**evidence,'expected_source_triangle_indices':[0]}}}
    result=prev.grade_case(arm,label,scope,adapted,rx,producer,cap,rtt,t,proof,done,rasters)
    result['actual_public_bindings']={'target':selected,'reference':reference}
    if label in ('p05s','p05w'):
        contour=result['contour']
        if contour:
            by_index={v['object_index']:v['role'] for v in proof[prefix]['triangles_bound_to_archived_binary32_world_rows']}
            root_roles=sorted({by_index[p['object_index']] for p in contour['actual_first_frame_foreground']})
            leads=[{**row,'role':by_index[row['new_owner']]} for row in contour.get('continuation_attempts',[])]
            supported=[r for r in leads if r['actual_camera_proof'] is not None]
            first_owner={by_index[r['object_index']] for r in result['actual_first_frame_owner_proof']['actual_foreground_local_source_triangles']}
            result['original_qualified_causal_sequence']={'SCENE_sample_roles':root_roles,
                'original_SCENE_target_footprint_roles':sorted(first_owner),'secondary_observed_roles':[r['role'] for r in supported],
                'actual_original_J3_then_observed_J1':root_roles==['J3'] and [v['role'] for v in supported]==['J1']}
    return result


def compare(a,b,names):
    out={}
    for label in names:
        l,r=(side[label] for side in (a,b))
        x,y=(case['constructed_frames'][0] for case in (l,r))
        require(l['nearest']==r['nearest'] and x['target_to_eye_unit']==y['target_to_eye_unit']
                and x['PNG']['sha256']==y['PNG']['sha256'],'two_isolated_current_host_closest_source_or_first_scene_pose_changed/'+label)
        with np.load(x['NPZ']['path'],allow_pickle=False) as p,np.load(y['NPZ']['path'],allow_pickle=False) as q:
            require(all(p[k].tobytes()==q[k].tobytes() for k in ('color','depth','owners','triangle_ids','face_patch_offsets','display_object_mask')),
                    'first_scene_all_raw_rgb_depth_owners_source_and_order_arrays_changed/'+label)
        out[label]={'first_png_all_depth_owner_source_equal':True,
            'A_source_pixel_frames':[c['winning_source_pixels'] for c in l['constructed_frames']],
            'B_source_pixel_frames':[c['winning_source_pixels'] for c in r['constructed_frames']],
            'A_first_valid_frame':l['first_valid_frame'],'B_first_valid_frame':r['first_valid_frame']}
    return out


def dispositions(arm,cases):
    for label in ('p05s','p05w','ROTATED_OPEN','CLOSED'):
        case=cases[label]
        pixels=[z['winning_source_pixels'] for z in case['constructed_frames']]
        should_see=label=='ROTATED_OPEN' or arm=='B' and label.startswith('p05')
        require(len(pixels)==2 and pixels[0]==0 and (pixels[1]>=16 if should_see else pixels[1]==0)
                and case['first_valid_frame']==(2 if should_see else None),
                'current_fixed_case_did_not_hold_actual_positive_or_enclosed_control/'+label)
        if arm=='B' and label.startswith('p05'):
            require(case['original_qualified_causal_sequence']['actual_original_J3_then_observed_J1'],
                    'new_second_view_was_not_preceded_by_verified_SCENE_J3_then_failed_sparse_J1/'+label)


def base_custody(root,arm):
    pre=(root.parent/PREVIOUS if arm=='A' else root)/'preflight'
    custody=pin(pre/'INSTALL_CUSTODY.json')
    entry=read(custody['path'])
    require(entry['passed'] and (arm=='B' or entry['candidate_commit']==A_COMMIT and entry['source_sha256']==A_RUNTIME),
            'actual_official_installed_arm_not_registered')
    return custody,entry


def mount_sources(root,truth,native,info):
    f=pin(root/'preflight'/CAL/'CAPTURE.json')
    capture=read(f['path'])['scenarios']
    require(set(capture)==set(SCOPES),'current_reopened_stock_calibration_not_full_scenario_inventory')
    proofs={name:source_proof(z,truth['cases'][name],native['scenarios'][name],name,info['official_reopened_prior_sources'])
            for name,z in capture.items()}
    a,b=(capture[n] for n in ('p05s','p05w'))
    variants=[]
    for i,(l,r) in enumerate(zip(a['meshes'],b['meshes'],strict=True)):
        require(patch.world_source(l)==patch.world_source(r) and l['color_rgb']==r['color_rgb']
                and thin.side_map(a)[l['object_id']]==thin.side_map(b)[r['object_id']],
                'seam_and_weld_same_shapes_do_not_actually_present_same_world_triangles_or_visibility')
        if l['faces']!=r['faces']:
            variants.append((i,sum(x!=y for x,y in zip(l['faces'],r['faces'],strict=True))))
    require(variants==[(2,84)], 'unplanned_current_topology_change_beyond_J1_indexing')
    return f,capture,proofs


def score_software(root,arms,namespace,*,installed=True):
    fixture,truth,corpus,native,data=inputs(root)
    cap,scene,proof=mount_sources(root,truth,native,data)
    expected={c['label']:c['arguments'] for c in corpus}
    known={}
    for arm in arms:
        folder=root/'preflight'/namespace/arm
        source=pin(folder/'CAPTURE.json')
        close,cases=(read(folder/f) for f in ('CHILD_CLOSE.json','RESULT.json'))
        labels=tuple(cases['cases'])
        require(labels in (SOFTWARE,SOFTWARE_WARM) and cap['sha256']==source['sha256']==close['capture_sha256']
                ==cases['capture_sha256'] and close['host_reads']==cases['host_reads']==len(labels)
                and close['passed'] and close['source_host_closed'] and cases['source_host_closed']
                and cases['closed_process_exit']==cases['formal_Blender']==cases['model_calls']==0
                and cases['public_envelopes']==len(labels)+2
                and all(all(cases['cases'][event['label']][k]==v for k,v in event.items()) for event in close['events']),
                'software_actual_read_pipe_render_denominator_or_normal_shutdown_wrong')
        init,catalog=(read(folder/'STARTUP'/f'{n}_RX.bin') for n in ('initialize','tools_list'))
        meta=init['result']['_meta']['human_eye']
        if installed:
            _,install=base_custody(root,arm)
            require(meta['source_kind']=='installed_distribution' and meta['source_sha256']==install['source_sha256'],
                    'actual_current_software_arms_use_wrong_product_runtime_identity')
        pg.ORDER=labels
        checked={}
        raw={}
        for label in labels:
            role=label.removesuffix('_WARM').removesuffix('_NO_IMAGE')
            call=folder/label
            tx,rx,producer,captured=(read(call/n) for n in ('TX.bin','RX.bin','PRODUCER.json','CAPTURE.json'))
            row=cases['cases'][label]
            params=expected[role]
            if label.endswith('_NO_IMAGE'):
                params={**params,'include_image':False}
            require(captured==scene[role] and tx['params']['arguments']==params,
                    'closed_software_qualification_reopened_capture_or_exact_call_parameters_changed/'+label)
            t=priority_case(arm,label,folder,tx,rx,producer,captured,row['elapsed_ns'],truth,proof,checked,row['actual_rasters'])
            require(not row['actual_rasters'] or [a['view'] for a in row['raster_events']]==[z['view'] for z in t['constructed_frames']],
                    'actual_software_output_same_rate_raster_monitor_inventory_mismatch')
            checked[label]=t
            raw[label]={k:pin(call/k) for k in ('TX.bin','RX.bin','PRODUCER.json','CAPTURE.json')}
            require(raw[label]['TX.bin']['bytes']==row['request_bytes'] and raw[label]['RX.bin']['bytes']==row['response_bytes'],
                    'actual_original_child_reply_bytes_not_same_software_wire_count')
        require(sum(row['actual_rasters'] for row in checked.values())==9,'actual_software_priority_raster_count_changed')
        dispositions(arm,checked)
        known[arm]={'formal_case_results':checked,'actual_software_result':pin(folder/'RESULT.json'),'capture':source,
                    'original_wires':raw,'actual_installed_sources':meta,'tool_directory_sha256':old.fingerprint(catalog['result']['tools'])}
    out=compare(*(r['formal_case_results'] for r in known.values()),SOFTWARE) if arms=='AB' else None
    return {'passed':True,'fixture':fixture,'arms':known,'cross_arm':out,'offline_actual_rasters':9*len(arms),
            'models':0,'formal_Blender':0,'audit_script':pin(__file__),'oracle':pin(co.__file__)}


def audit_slot(root,arm,folder,fixture,truth,native,data,scenes,*,replay=False):
    flow=load(Path(__file__).with_name('public_flow_audit.py'),'actual_public_flow')
    inst,installation=base_custody(root,arm)
    result,index,registered,ready,closed=(read(folder/f) for f in
        ('RESULT.json','WIRE_INDEX.json','REGISTERED.json','HOST_READY.json','HOST_CLOSED.json'))
    require(result['passed'] and result['failures']==[] and result['replay_only']==replay
            and result['actual_business_calls']==len(registered['public_business'])==21
            and result['actual_business_labels']==registered['public_business'] and result['public_wire_calls']==len(index)==25
            and result['blender_started'] is not replay and result['model']==registered['models']==0
            and result['immutable_original_fixture']==fixture['blend'] and result['originals_reopened']==6
            and registered['arm']==arm and registered['installation']==inst and registered['fixture']==fixture['asset_binding'],
            'actual_public_business_original_fixture_or_denominator_not_registered')
    if replay:
        require(registered['stage']=='qualify' and registered['freeze'] is None,'loopback_qualification_claims_a_formal_registration')
    else:
        gate=root/'preflight'/('FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json')
        require(registered['stage']=='run' and registered['freeze']==pin(gate),'real_public_host_slot_uses_wrong_frozen_approval')
    processes=flow.close_processes(folder,installation,ready,closed,pin,read,replay=replay)
    tcp=flow.stock_tcp(folder,closed,pin,read,replay=replay)
    wires=flow.public_transactions(folder,index,pin,read,installation['source_sha256'])
    require([name for name,w in wires.items() if w['tx']['method']=='tools/call']==registered['public_business'],
            'real_public_tools_attempt_or_order_changed')
    catalogs=[wires[k+'_TOOLS_LIST']['rx']['result']['tools'] for k in ('ordinary','probed')]
    require(catalogs[0]==catalogs[1] and sum(t['name']=='human_eye_scene_observe' for t in catalogs[0])==1,
            'passive_probe_changed_normal_tool_directory')
    scope_rows=closed['controls' if replay else 'scope_controls']
    require([(e['operation'],e['before'],e['after']) for e in scope_rows]==[
            ('fresh_connector','EASY','EASY'),*[('switch',a,b) for a,b in zip(SCOPES,SCOPES[1:])],
            ('finish','CLOSED','EASY')],'genuine_scope_brackets_or_final_restoration_missing')
    if not replay:
        for i,e in enumerate(scope_rows,1):
            require(read(folder/'control'/f'{i:03d}_RX.json')==e and e['request']==pin(e['request']['path'])
                    and ready['opened_ns']<=e['started_ns']<=e['closed_ns']<=closed['close_ns'],
                    'actual_owned_native_scope_phase_or_identity_changed')
            for phase in ('before','after'):
                if e['operation']=='fresh_connector':
                    continue
                row=e[phase+'_capture']
                require(row==pin(row['path']),'actual_public_test_scope_capture_link_changed')
                scope=e[phase]
                source_proof(read(row['path']),truth['cases'][scope],native['scenarios'][scope],scope,
                             data['official_reopened_prior_sources'])

    def timed_capture(wire,scope):
        rec=wire['receipt']
        actual=[z['actual_stock_capture'] for z in tcp if z['event']['scenario']==scope
                and z['event']['command']=='capture' and z['actual_stock_capture'] is not None
                and (replay or rec['started_ns']<=z['event']['started_ns']<=z['event']['stock_host_done_ns']<=rec['closed_ns'])]
        epoch=wire['body']['binding']['capture_state']
        actual=[p for p in actual if p['capture_state']==epoch]
        require(actual and (replay or len(actual)==1),'full_actual_TCP_capture_missing_or_crossed_public_slot/'+rec['label'])
        source_proof(actual[-1],truth['cases'][scope],native['scenarios'][scope],scope,
                     data['official_reopened_prior_sources'])
        return actual[-1]

    roles=flow.discovery_map(folder,wires,scenes,pin,read)
    easy=timed_capture(wires['EASY_NEAREST'],'EASY')
    proofs={n:source_proof(scenes[n],truth['cases'][n],native['scenarios'][n],n,data['official_reopened_prior_sources']) for n in SCOPES}
    normal=flow.ordinary_modes(folder,wires,scenes['EASY'],roles['scopes']['EASY'],
                               proofs['EASY'],truth,pin,prev.public_nearest,easy)
    private=flow.verify_profile(folder,wires,pin,read,installation)
    pg.ORDER=PRIORITY
    cases={}
    addresses={}
    rendered=[]
    for label in PRIORITY:
        wire=wires[label]
        scope=label.removesuffix('_WARM').removesuffix('_NO_IMAGE')
        ids=roles['scopes'][scope]
        w=wire['receipt']
        args=wire['tx']['params']['arguments']
        require(args=={'query':{'mode':'active_observation','objects':[ids['target']],
                               'focus':{'task_region':{'reference':ids['reference'],'relation':'nearest_surface'}}},
                       'include_image':not label.endswith('_NO_IMAGE'),'response_detail':'full'}
                and w['scope']==scope and w['run']=='probed' and ids['wire_id']<w['id'] and not w['rejected'],
                'true_public_task_parameters_not_exact_discovery_bound_same_human_entry/'+label)
        proof=private['observed'][w['id']]
        producer=proof['producer']
        cap=timed_capture(wire,scope)
        sproof=source_proof(cap,truth['cases'][scope],native['scenarios'][scope],scope,data['official_reopened_prior_sources'])
        support={**proofs,scope:sproof}
        raster=producer['work']['raster_completed']
        grade=priority_case(arm,label,folder,wire['tx'],wire['rx'],producer,cap,w['closed_ns']-w['started_ns'],
                            truth,support,cases,raster)
        require(raster==wire['body']['image_delivery']['new_raster_attempts']<=2,
                'public_actual_render_receipt_does_not_match_original_private_work_counter')
        if raster:
            rendered.extend((i+1,c['view']) for i,c in enumerate(grade['constructed_frames']))
        cases[label]=grade
        addresses[label]={'original_TX':w['tx'],'original_RX':w['rx'],'original_actual_return':proof['file']}

    exact=wires['p05s']['body']['facts']['focus']['region_ref']
    references={}
    for label,scope in (('p05s_REF_CURRENT','p05s'),('p05w_STALE_REF','p05w')):
        w=wires[label]
        require(w['tx']['params']['arguments']=={'query':{'mode':'source_region','region_ref':exact,
                'reference':roles['scopes'][scope]['reference'],'requested_facts':['surface_proximity']},
                'include_image':False,'response_detail':'full'} and not w['images'],
                'current_or_stale_public_region_ref_was_rewritten_or_used_other_scope')
        body=w['body']
        if label.endswith('_CURRENT'):
            task=body['task_result']
            measure=task['facts']['surface_proximity']
            require(body['status']==task['status']=='complete' and task['region_ref']==exact
                    and measure['status']=='measured' and abs(measure['value']['distance_m']-0.03125)<1e-8,
                    'actual_current_public_region_ref_not_reusable_with_same_exact_source_distance')
        else:
            require(w['receipt']['rejected'] and body['status']=='error'
                    and body['error']=='source_region_ref_document_epoch_changed',
                    'old_scene_source_region_ref_was_accepted_after_real_scope_switch')
            measure=None
        references[label]={'reply':w['receipt']['rx'],'status':body['status'],'measurement':measure}

    def raster_log(run,expected):
        log=folder/run/'audit.jsonl'
        rows=[json.loads(line) for line in log.read_bytes().splitlines()]
        attempts=[(r['attempt'],r['view_name']) for r in rows if r['event']=='active_observation_render_attempt']
        require(attempts==expected,'ordinary_installed_actual_software_raster_log_differs_from_claimed_frame_precise_order')
        return {'audit':pin(log),'count':len(attempts),'views':attempts}

    ordinary_events=raster_log('ordinary',[(1,'SCENE')]*5)
    probes_events=raster_log('probed',rendered)
    require(probes_events['count']==8 and sum(c['actual_rasters'] for c in cases.values())==8,
            'priority_actual_8_rasters_or_warm_zero_reuses_changed')
    dispositions(arm,cases)
    stop=read(folder/'probed/CLOSED.json')['closed_ns'] if replay else closed['close_ns']
    reopened=flow.original_image_paths(folder,wires,pin,read,stop)
    return {'passed':True,'arm':arm,'model_calls':0,'formal_Blender':int(not replay),'actual_rasters':13,
            'complete_slot_ns':result['complete_slot_ns'],'actual_public_business_calls':21,'actual_public_wire_calls':25,
            'source_sha256':installation['source_sha256'],'output':pin(folder/'RESULT.json'),
            'closed':pin(folder/'HOST_EXIT.json'),'public_wires':pin(folder/'WIRE_INDEX.json'),
            'tool_directory_sha256':old.fingerprint(catalogs[0]),'cases':cases,'case_raw_addresses':addresses,
            'native_worker_wire':{'transport':'stock_BlenderMCPHost_loopback_TCP',
               'host_source':'readonly_replay' if replay else 'genuine_owned_stock_Blender',
               'calls':len(tcp),'TX_bytes':sum(t['event']['tx']['bytes'] for t in tcp),
               'RX_bytes':sum(t['event']['rx']['bytes'] for t in tcp),'scope_switches':len(scope_rows)-1,
               'closed_host':pin(folder/'HOST_CLOSED.json'),'processes':processes},
            'public_flow':{'ordinary':normal,'directories':roles,'original_images':reopened,
                'region_reference_reuse_and_stale':references,'passive_runtime_trace':private['raw_receipt'],
                'private_profile_writes_ns':private['measured_writes_ns'],'actual_ordinary_rasters':ordinary_events,
                'actual_probed_rasters':probes_events}}


def calibrate(root):
    fixture,truth,_,native,data=inputs(root)
    cap,scenes,proofs=mount_sources(root,truth,native,data)
    guide=pin(root/'preflight'/CAL/'RESULT.json')
    table=read(guide['path'])
    expected={'near_opening':2886,'oblique':2695,'away':0,'side1':0,'side2':0,'above':0,'high':0}
    require(table['passed'] and table['model']==table['actual_blender']==0 and table['raster_count']==28
            and table['source']==cap and set(table['cases'])==set(('p05s','p05w','ROTATED_OPEN','CLOSED')),
            'actual_current_fixed_direction_calibration_denominator_or_source_changed')
    for label,rows in table['cases'].items():
        require(set(rows)==set(expected),'actual_fixed_view_comparison_missing')
        oid=proofs[label]['winning_current_object_index']
        offsets=np.r_[0,np.cumsum([len(m['faces']) for m in scenes[label]['meshes']])]
        for name,mark in rows.items():
            record=mark['frame_record']
            require(record==pin(record['path']),'fixed_guide_frame_record_no_longer_original')
            frame=read(record['path'])
            require(frame['PNG']==pin(frame['PNG']['path']) and frame['NPZ']==pin(frame['NPZ']['path'])
                    and frame['target_current_object_index']==oid and frame['target_source_triangle_index']==0,
                    'actual_fixed_view_guide_has_wrong_nearest_ordered_source_or_bound_file')
            with np.load(frame['NPZ']['path'],allow_pickle=False) as npz:
                mask=(npz['owners']==oid)&(npz['triangle_ids']==offsets[oid])
                require(np.array_equal(offsets,npz['face_patch_offsets'])
                        and frame['task_owner_mask_sha256']==sha256(mask.tobytes()).hexdigest()
                        and int(mask.sum())==frame['source0_pixels']==mark['pixels']==(0 if label=='CLOSED' else expected[name]),
                        'original_fixed_guide_pixel_evidence_does_not_reproduce_true_open_or_enclosed_control')
    return {'passed':True,'plan_sha256':PLAN,'fixture':fixture,'actual_software_calibration':guide,
            'native_reopen_capture':cap,'per_scope_source_proof':proofs,'historical':diagnose_prior(root),
            'original_independent_grader':pin(__file__),'continuation_oracle':pin(co.__file__),
            'live_entry_oracle':pin(Path(__file__).with_name('public_flow_audit.py')),'formal_Blender':0,'models':0}


def ack(root):
    fixture,truth,_,native,data=inputs(root)
    _,scenes,_=mount_sources(root,truth,native,data)
    known=root/'preflight/production_replay_qualification_final'
    judged={a:audit_slot(root,a,known/a,fixture,truth,native,data,scenes,replay=True) for a in 'AB'}
    truncated=root.parent/'M4-NEAREST-FOCUS-ENUMERABLE-VIEWS-001/preflight/GRADER_CALIBRATION_FINAL.json'
    rejected=root.parent/'M4-NEAREST-FOCUS-TASK-GEOMETRY-001/preflight/A_BASELINE_AUDIT.json'
    try:
        read(truncated)
    except (ValueError,json.JSONDecodeError) as error:
        truncation=str(error)
    else:
        raise ValueError('old_genuine_truncated_full_acknowledgment_was_accepted')
    require(read(rejected)['passed'] is False,'genuine_old_failed_ack_was_accepted')
    bad=deepcopy(scenes['p05s'])
    bad['meshes'][0],bad['meshes'][1]=bad['meshes'][1],bad['meshes'][0]
    try:
        source_proof(bad,truth['cases']['p05s'],native['scenarios']['p05s'],'p05s',data['official_reopened_prior_sources'])
    except ValueError as error:
        wrong_sort=str(error)
    else:
        raise ValueError('actual_ordered_current_source_would_pass_without_correct_mesh_ordinals')
    return {'passed':True,'actual_unmodified_live_entry_preflight':judged,'models':0,'formal_Blender':0,
            'actual_software_cli_rasters':26,'malformed_prior_ack_sha256':digest(truncated),'truncation_refusal':truncation,
            'failed_prior_ack':pin(rejected),'wrong_current_native_order_refusal':wrong_sort,
            'scope_boundary':'loopback_replay_only'}


def formal(root,arms):
    fixture,truth,_,native,data=inputs(root)
    _,scenes,_=mount_sources(root,truth,native,data)
    for a in arms:
        name='FROZEN_BASELINE.json' if a=='A' else 'FROZEN_CANDIDATE.json'
        gate=read(root/'preflight'/name)
        require(gate['batch']==BATCH and gate['limits']['formal_Blender']==2 and gate['limits']['model_calls']==0
                and gate['limits']['additional_points']==64 and gate['limits']['batch_points']==8,
                'actual_frozen_native_slot_budget_incorrect')
        for r in gate['inputs']:
            require(pin(r['path'])==r,'actual_frozen_native_slot_dependency_mutated')
        required={Path(__file__).resolve(),Path(__file__).with_name('public_flow_audit.py').resolve(),Path(co.__file__).resolve()}
        require(required<={Path(r['path']) for r in gate['inputs']},'actual_shared_independent_grade_code_was_not_all_pinned')
    scores={a:audit_slot(root,a,root/'slots'/a,fixture,truth,native,data,scenes) for a in arms}
    if arms=='A':
        return {**scores['A'],'audit_script':pin(__file__)}
    pair=compare(*(r['cases'] for r in scores.values()),tuple(n for n in PRIORITY if not n.endswith(('_WARM','_NO_IMAGE'))))
    return {'passed':True,'arms':scores,'cross_arm':pair,'formal_Blender':2,'model_calls':0,
            'actual_rasters':26,'source_ordinal_and_first_raster_equivalent':True,'audit_script':pin(__file__)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('phase',choices=('calibrate','ack','offline-A','offline-AB','A','AB'))
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    bind(args.root)
    if args.phase.startswith('offline-'):
        data=score_software(args.root,args.phase.split('-')[1],'usability_product_controls/owned_call_replay')
    elif args.phase in ('calibrate','ack'):
        data={'calibrate':calibrate,'ack':ack}[args.phase](args.root)
    else:
        data=formal(args.root,args.phase)
    emit(args.output,data)


if __name__=='__main__':
    main()
