"""Independent scoring of actual native recovery and bounded rotated-focus views."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image


BATCH='M4-ACTIVE-OBSERVATION-ROTATED-FOCUS-001'
PRIOR='M4-ACTIVE-OBSERVATION-REACHABLE-VIEWS-001'
PLAN='f424718cb19de15654912e44a4d4b11ed8733e6027ff896f5edbeff1d3bf7da9'
ADMISSION='8cd89798b967b48cdb83d90a622f7c67a5ff43a309f8ccbb035c123e60060b80'
PREVIOUS_GRADER='a25b6e437027a9560e352fbd2a38075885fc977ee153aec9058391cf018ddb3d'
PREVIOUS_ORACLE='65ab2631399f1ecae2dea3303887d023ece63755e7a8305ab99199f87371e3ba'
RECOVERY=('RAIL_NATURAL','RAIL_EXPLICIT','RAIL_WARM','RAIL_NO_IMAGE','h13','h14')
ROTATION=('r02','r04')


def require(condition,reason):
    if not condition:
        raise ValueError(reason)


def dig(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def load(path,module_name):
    spec=spec_from_file_location(module_name,path)
    mod=module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def bind(root):
    global prior,old,flow,view,ray,pin,read
    p=root.parent/PRIOR/'postflight/frozen_sources/verification/m4_active_observation_reachable_views_001'
    require((dig(p/'grade.py'),dig(p/'ray_oracle.py'))==(PREVIOUS_GRADER,PREVIOUS_ORACLE),
            'accepted_baseline_independent_current_source_ray_and_full_scene_optical_grader_changed')
    prior=load(p/'grade.py','last_actual_source_and_probe_grader')
    prior.bind(root.parent/PRIOR)
    old,flow,view,ray,pin,read=prior.old,prior.flow,prior.view,prior.ray,prior.pin,prior.read


def parse_plan(root):
    fields={k:pin(root/'preflight'/v) for k,v in {'plan':'ADMIN_PLAN.md','admission':'ADMIN_ADMISSION.json'}.items()}
    require(root.name==BATCH and (fields['plan']['sha256'],fields['admission']['sha256'])==(PLAN,ADMISSION)
            and dig(root/'review/PLAN.md')==PLAN and dig(root/'review/ADMISSION.json')==ADMISSION,
            'signed_current_two_phase_frozen_plan_or_original_admission_changed')
    admitted=read(fields['admission']['path'])
    require(admitted['plan_sha256']==PLAN and admitted['old_qualification_slots_started']==0
            and admitted['counts']=={'labels':194,'packets':388,'previous_complete':146,
                'originally_missing_recovered':6,'additional_under_budget':1,'prior_blind':4},
            'old_blocked_frozen_pair_or_completed_sealed_geometry_counts_changed')
    return fields,admitted


def previous_public(root,admitted):
    old_root=root.parent/PRIOR
    gauge=old_root/'review/admin'
    provenance={}
    for label,expected in admitted['w'].items():
        row=pin(gauge/label)
        require(row['sha256']==expected,'explicitly_disclosed_prior_review_proof_changed/'+label)
        provenance[label]=row
    frozen_failure=pin(old_root/'preflight/ARCHIVED_INSTALLED_AB_AUDIT_FAILED.json')
    require(frozen_failure['sha256']==admitted['original_failure_sha256'] and not read(frozen_failure['path'])['passed'],
            'original_old_nonadmission_receipt_changed_or_overwritten')
    return {'prior_independent_disclosed_receipts':provenance,'unmodified_old_closed_denial':frozen_failure}


def evidence_pin(record):
    return prior.checked(record)


def palettes(winning_frame,target,source):
    with np.load(winning_frame['NPZ']['path'],allow_pickle=False) as arrays, Image.open(winning_frame['PNG']['path']) as native:
        rgb=arrays['color']
        mask=(arrays['owners']==target)&(arrays['triangle_ids']==arrays['face_patch_offsets'][target]+source)
        require(np.array_equal(np.asarray(native),rgb) and int(mask.sum())==winning_frame['winning_source_pixels'],
                'colour_contrast_not_same_real_owned_pixel_mask_and_RGB')
        edges=0
        different=0
        channel_delta=[]
        for axis in (0,1):
            aa=[slice(None),slice(None)]
            bb=aa.copy()
            aa[axis]=slice(None,-1)
            bb[axis]=slice(1,None)
            a,b=tuple(aa),tuple(bb)
            boundary=mask[a]^mask[b]
            edges+=int(np.count_nonzero(boundary))
            delta=np.abs(rgb[a][boundary].astype(np.int16)-rgb[b][boundary].astype(np.int16))
            different+=int(np.count_nonzero(np.any(delta>0,axis=1)))
            channel_delta.append(int(delta.max()) if delta.size else 0)
        values,counts=np.unique(rgb.reshape(-1,3),axis=0,return_counts=True)
        return {'source_pixels':int(mask.sum()),'target_four_neighbor_boundary_edges':edges,
                'rgb_different_four_neighbor_edges':different,'max_boundary_channel_delta':max(channel_delta),
                'pixels_in_actual_rgb_triplets':[{ 'RGB':list(map(int,v)),'pixels':int(n)}
                    for n,v in sorted(zip(counts,values),key=lambda e:-int(e[0]))],
                'actual_NPZ_and_PNG':{'PNG':winning_frame['PNG'],'NPZ':winning_frame['NPZ']}}


def add_readability(obs):
    n=obs['nearest']
    source=n['target_index'],n['source_rows'][0]
    obs['actual_rgb_readability']=[palettes(row,*source) for row in obs['constructed_frames']]
    return obs


def archived_file(root,admitted,rel):
    previous=root.parent/PRIOR
    meta=admitted['independent_artifact']
    index=previous/'sealed/INDEPENDENT_INDEX.json'
    require(dig(index)==meta['index_sha256'],'previous_publicly_revealed_independent_manifest_changed')
    mark=read(index)['files'][rel]
    p=previous/rel
    raw=p.read_bytes()
    require(len(raw)==mark['bytes'] and sha256(raw).hexdigest()==mark['sha256'],
            'revealed_old_input_not_unchanged_original_manifest_member/'+rel)
    return p


def intended_code(tag):
    return len(tag)==3 and all(i in '01' for i in tag)


def old_origin(root,admitted,label):
    if label in ('r01','r02','r03','r04'):
        f=archived_file(root,admitted,f'review/admin/inputs/{label}.json')
        x=read(f)
        return x['capture'],x['arguments'],pin(f)
    require(intended_code(label),'unknown_disclosed_rotation_label')
    if label=='111':
        return old_origin(root,admitted,'r02')
    if label=='000':
        scope=root.parent/PRIOR/'preflight/history_paired/independent_63/h05/B'
        tx=json.loads((scope/'TX.bin').read_bytes().splitlines()[1])
        return read(scope/'CAPTURE.json'),tx['params']['arguments'],pin(scope/'CAPTURE.json')
    prefix=f'review/admin/diagnostic_rotations/{label}'
    f=archived_file(root,admitted,prefix+'/CAPTURE.json')
    tx=read(archived_file(root,admitted,prefix+'/observe/TX.bin'))
    cap,=read(f)['scenarios'].values()
    return cap,tx['params']['arguments'],pin(f)


def chart_stop(prod,cap,optical,arm):
    edge=prod.get('focus_occluder_edge') or {}
    chart=edge.get('cross_plane') or {}
    ex=chart.get('chart_extension') or {}
    stop=ex.get('preparation_stop')
    if stop is None:
        return prior.probe(prod,cap,optical['nearest'],optical)
    require(arm=='C' and stop['reason']=='scanline_limit' and stop['scanline_limit']==2048
            and stop['scanlines_before']<=stop['scanlines_checked']==ex['scanlines_checked']==2048,
            'completed_chart_candidates_reused_for_non_work_limit_or_unmetered_scan_budget')
    name=stop['candidate']
    pending=ex['candidates'][name]
    trials=stop['retained_candidates']
    require(len(trials)==len(set(trials)) and name not in trials and pending['state']=='scanline_limit'
            and not pending['samples'] and not pending['hits']
            and {k for k in trials}<=(ex['candidates'].keys()-{name})
            and all(ex['candidates'][k]['pose'] and ex['candidates'][k]['eligible_pixel_centres']>=16 for k in trials),
            'unprepared_or_half_proven_candidate_was_retained_sampled_or_selected')
    used=(ex.get('foreground_feedback') or {}).get('batches',[])
    require(all(b['candidate'] in trials for b in used) and (ex.get('selected_candidate') is None or
            ex['selected_candidate'] in trials),'actual_post_budget_dispatch_uses_noncommitted_chart')
    evaluated=dict(ex,candidates={k:v for k,v in ex['candidates'].items() if k!=name})
    nearest=optical['nearest']
    geometry=prior.alternate_chart(evaluated,chart,edge,cap,(nearest['target_index'],nearest['source_rows'][0]),optical,
                                   optical['local_and_ordinary_work'])
    return {'proved_preparation_stop':stop,'initial_stop_unprepared_original_camera_has_no_samples':True,
            'remaining_bounded_trial_and_actual_current_source_checks':geometry}


def focus(scope,arm,cap,prod,body,images):
    witness=prior.nearest(cap,prod,body)
    optical=add_readability(prior.frames(scope,prod,body,images,cap,witness))
    optical['actual_proposals']=chart_stop(prod,cap,optical,arm)
    return optical


def old_replay(root,admitted,case,cap,arguments):
    past=root.parent/PRIOR
    if case=='000':
        folder=past/'preflight/history_paired/independent_63/h05/B'
        return add_readability(prior.archived_scope(folder,{'capture':cap,'arguments':arguments}))
    label='r02' if case=='111' else case
    combo=intended_code(label)
    rel=f'review/admin/diagnostic_rotations/{label}' if combo else f'review/admin/candidate/{label}'
    tag='observe' if combo else 'task'
    closed=read(archived_file(root,admitted,rel+'/PROCESS_CLOSE.json'))
    folder=past/rel
    cap_file=archived_file(root,admitted,rel+'/CAPTURE.json')
    sc,=read(cap_file)['scenarios'].values()
    txp=archived_file(root,admitted,rel+'/'+tag+'/TX.bin')
    rxp=archived_file(root,admitted,rel+'/'+tag+'/RX.bin')
    prod=archived_file(root,admitted,rel+'/'+tag+'/PRODUCER.json')
    tx,rx=read(txp),read(rxp)
    require(closed['input_eof'] and closed['output_eof'] and closed['returncode']==0 and
            sc==cap and tx['params']['arguments']==arguments and tx['id']==rx['id'],
            'old_disclosed_installed_current_scope_not_same_immutable_original_request_geometry_and_close')
    body,images=view.old.public_payload(rx)
    val=focus(folder,'B',sc,read(prod),body,images)
    return {**val,'old_actual_original_capture':pin(cap_file),'old_actual_original_TX':pin(txp),'old_actual_original_RX':pin(rxp),
            'old_actual_original_producer':pin(prod)}


def rotation_archived(root):
    f,admitted=parse_plan(root)
    scope=root/'preflight/rotation/disclosed_C'
    result=read(scope/'RESULT.json')
    cap=read(scope/'CAPTURE.json')['scenarios']
    requests={x['label']:x for x in read(scope/'REQUESTS.json')}
    variants=[f'{i:03b}' for i in range(8)]
    labels=('r01','r02','r03','r04',*('combo'+x for x in variants))
    require(set(requests)==set(labels)==set(result['cases']) and result['closed_process_exit']==0
            and result['passed'] and result['source_host_closed'] and result['formal_Blender']==result['model_calls']==0,
            'exact_four_originals_and_eight_rotation_combo_closed_actual_installed_C_denominator')
    observed=read(scope/'STARTUP/initialize_RX.bin')['result']['_meta']['human_eye']
    require(observed['source_sha256']==installation(root,'C')[1]['source_sha256'] and observed['source_kind']=='installed_distribution',
            'new_rotation_real_measurements_were_not_loaded_from_the_one_installed_candidate')
    require(result['capture_sha256']==dig(scope/'CAPTURE.json') and result['request_sha256']==dig(scope/'REQUESTS.json'),
            'rotation_captured_source_or_requests_no_longer_authentic_actual_fixture_cases')
    previous=previous_public(root,admitted)
    old_runtime=root.parent/PRIOR/'review/admin'
    prior_blind=read(old_runtime/'BLIND_SCORE.json')
    prior_combos=read(old_runtime/'ROTATION_CONTROLS.json')
    cases={}
    for label in labels:
        name=label[4:] if label.startswith('combo') else label
        sealed_cap,args,source=old_origin(root,admitted,name)
        here=scope/label
        tx,rx=read(here/'TX.bin'),read(here/'RX.bin')
        b=old_replay(root,admitted,name,sealed_cap,args)
        actual=cap[requests[label]['asset']]
        require(actual==sealed_cap and requests[label]['arguments']==tx['params']['arguments']==args
                and tx['id']==rx['id'] and tx['params']['name']=='human_eye_scene_observe',
                'rotation_rename_or_reorder_control_not_exact_original_geometry_and_task')
        p=read(here/'PRODUCER.json')
        body,images=view.old.public_payload(rx)
        c=focus(scope,'C',actual,p,body,images)
        s0=b['constructed_frames'][0]
        s1=c['constructed_frames'][0]
        require(b['nearest']==c['nearest'] and s0['PNG']['sha256']==s1['PNG']['sha256']
                and prior.raster_arrays_equal(s0,s1) and s0['same_actual_camera_matrices']==s1['same_actual_camera_matrices']
                and result['cases'][label]['actual_rasters']==c['actual_rasters'],
                'rotation_recovery_lost_actual_B_nearest_source_or_changed_first_scene_raster')
        if label.startswith('combo'):
            require(b['actual_source_pixel_counts']==prior_combos[name]['actual_views'] and b['status']==prior_combos[name]['status'],
                    'old_rotation_attribute_combination_mislabeled_or_differs_from_independent_baseline')
        else:
            require(b['actual_source_pixel_counts']==prior_blind[label]['frames'] and b['status']==prior_blind[label]['status'],
                    'old_four_independently_revealed_native_disposition_mislabeled')
        if name in ('r02','111'):
            require(b['actual_source_pixel_counts']==[0,0] and c['first_valid_frame']==2
                    and c['actual_proposals']['proved_preparation_stop']['retained_candidates'],
                    'known_rotated_actual_budget_boundary_miss_not_recovered_through_full_proven_old_candidate')
        if name=='r04':
            require(c['status']=='unknown' and c['actual_source_pixel_counts']==[0,0],
                    'proven_full_enclosure_changed_to_claimed_true_source_appearance')
        if b['status']=='complete':
            require(c['status']=='complete' and b['delivered']['PNG']['sha256']==c['delivered']['PNG']['sha256']
                    and prior.raster_arrays_equal(b['delivered'],c['delivered']),
                    'retained_rotation_old_success_original_frame_or_same_pose_depth_array_changed')
        cases[label]={'B':b,'C':c,'exact_input':source,'current_TX':pin(here/'TX.bin'),'current_RX':pin(here/'RX.bin')}
    return {'passed':True,'fixture':f,**previous,'four_independent_old_inputs':{k:cases[k] for k in labels[:4]},
            'eight_one_attribute_rotation_and_rename_cases':{k:cases[k] for k in labels[4:]},
            'actual_installed_source':pin(scope/'RESULT.json'),'formal_Blender':0,'models':0,'audit_script':pin(__file__)}


def installation(root,arm):
    base=root.parent/PRIOR
    sources={
        'A':base.parent/'M4-ACTIVE-OBSERVATION-TASK-FOCUS-RECOVERY-001/preflight/INSTALL_CUSTODY.json',
        'B':base/'preflight/INSTALL_CUSTODY.json',
        'C':root/'preflight/INSTALL_CUSTODY.json',
    }
    mark=pin(sources[arm])
    value=read(mark['path'])
    require(value['passed'],'bad_private_isolated_install_custody')
    if arm in 'AB':
        a=read(root/'preflight/ADMIN_ADMISSION.json')[arm]
        require(value['candidate_commit']==a['commit'] and value['source_sha256']==a['source_sha256']
                and value['wheel']['sha256']==a['wheel_sha256'] and value['runtime_sources']==a['runtime_files'],
                'first_phase_actual_old_product_not_both_unchanged_original_wheels')
    return mark,value


def recovery_fixture(root):
    p=root/'preflight/recovery'
    fixture=pin(p/'ASSET_BINDING.json')
    reused=read(p/'FIXTURE_REUSE.json')
    base=root.parent/PRIOR
    require(reused['passed'] and reused['authoring_saves']==reused['authoring_processes']==0
            and reused['old_original_binding']==pin(base/'preflight/fixture/ASSET_BINDING.json')
            and reused['reused_binding']==fixture and fixture['sha256']==reused['old_original_binding']['sha256'],
            'existing_native_asset_reuse_attempt_would_have_resaved_or_changed_original_prior_capture')
    mark=read(fixture['path'])
    require(mark==read(reused['old_original_binding']['path']),
            'the_two_previous_bound_native_asset_stock_ordinal_and_role_requests_are_no_longer_bit_identical')
    for k,v in mark.items():
        if k in ('builder','builder_dependency'):
            recorded=reused['retained_previous_scripts'][k]
            evidence_pin(recorded)
            require((recorded['sha256'],recorded['bytes'])==(v['sha256'],v['bytes']),
                    'recovery_preserved_copy_of_prior_immutable_authoring_dependency_differs_from_original')
        elif isinstance(v,dict):
            evidence_pin(v)
    stock=read(mark['stock']['path'])['scenarios']
    requests=read(mark['requests']['path'])['arguments']
    require(set(stock)=={'RAIL','h13','h14'} and set(requests)=={'RAIL_NATURAL','h13','h14'}
            and requests['h13']==requests['h14'] and
            requests['h13']==prior.plan_inputs(base)[2]['arguments'],
            'real_reuse_must_bind_unchanged_exact_same_public_task_and_opened_fixture_scope')
    return fixture,mark,stock,requests


def rotation_fixture(root):
    p=root/'preflight/rotation'
    fixture=pin(p/'ASSET_BINDING.json')
    mark=read(fixture['path'])
    require(mark['passed'] and mark['save_count']==mark['source_authoring_saves']==1 and mark['rasters']==0
            and mark['reopened_source_exact'],'derived_rotated_blend_not_the_single_genuine_reopen_artifact')
    for k in ('asset','stock','requests','scopes','proof','authoring'):
        evidence_pin(mark[k])
    stock=read(mark['stock']['path'])['scenarios']
    req=read(mark['requests']['path'])['arguments']
    require(set(stock)==set(req)==set(ROTATION),'rotated_open_and_fully_closed_native_scope_identity')
    return fixture,mark,stock,req


def generic_receipt(root,phase,arm,folder,fixture,roster,*,replay):
    install,current=installation(root,arm)
    result,reg,idx,ready,closed=(read(folder/k) for k in
                                  ('RESULT.json','REGISTERED.json','WIRE_INDEX.json','HOST_READY.json','HOST_CLOSED.json'))
    a,b=('A','B') if phase=='recovery' else ('B','C')
    frozen=None if replay else pin(root/'preflight'/phase/('FROZEN_BASELINE.json' if arm==a else 'FROZEN_CANDIDATE.json'))
    require(arm in (a,b) and result['passed'] and not result['failures'] and result['replay_only'] is replay
            and result['blender_started'] is not replay and reg['models']==result['model']==0
            and result['actual_public_wire_calls' if 'actual_public_wire_calls' in result else 'public_wire_calls']==len(idx)==len(roster)+2
            and result['actual_business_calls']==len(roster)
            and tuple(reg['public_business'])==tuple(result['actual_business_labels'])==roster
            and reg['arm']==arm and reg['fixture']==fixture and reg['installation']==install
            and reg['stage']==('qualify' if replay else 'run') and reg['freeze']==frozen,
            'actual_public_installed_two_phase_arm_is_not_original_fixed_roster_asset_and_native_permission')
    return {'install':install,'runtime':current,'result':result,'ready':ready,'closed':closed,
            'wire_index':idx,'freeze':frozen}


def replay_optics(root,phase,arm,folder,*,replay):
    recover=phase=='recovery'
    fixture,mark,stock,requests=(recovery_fixture(root) if recover else rotation_fixture(root))
    roster=RECOVERY if recover else ROTATION
    ctx=generic_receipt(root,phase,arm,folder,fixture,roster,replay=replay)
    ready,closed=ctx['ready'],ctx['closed']
    if recover:
        end=prior.native_close(folder,replay,ctx['runtime'],mark,stock,ready,closed)
    else:
        end=rotation_close(folder,replay,ctx['runtime'],mark,stock,ready,closed)
    tcp=flow.stock_tcp(folder,closed,pin,read,replay=replay)
    require(len(tcp)==len(roster)
            and tuple(q['event']['scenario'] for q in tcp)==(('RAIL',)*4+('h13','h14') if recover else ROTATION),
            'actual_stock_capture_requests_drift_off_public_arm_roster')
    for row in tcp:
        require(row['event']['command']=='capture' and row['actual_stock_capture'] is not None,
                'owned_product_command_was_not_full_readonly_ordered_capture')
        prior.verify_capture(row['actual_stock_capture'],row['event']['scenario'],stock)
    wires=flow.public_transactions(folder,ctx['wire_index'],pin,read,ctx['runtime']['source_sha256'])
    require(tuple(k for k,v in wires.items() if v['tx']['method']=='tools/call')==roster,
            'baseline_or_C_native_public_wire_order_changed')
    private=flow.verify_profile(folder,wires,pin,read,ctx['runtime'])
    scores={}
    for label in roster:
        w=wires[label]
        err=w['receipt']
        p=private['observed'][err['id']]
        retained=old.matched_capture(tcp,w,replay)
        scenario='RAIL' if label.startswith('RAIL_') else label
        require(retained is not None and not err['rejected'],'actual_native_read_current_source_role_unjustified_or_tool_error')
        prior.verify_capture(retained,scenario,stock)
        arguments=w['tx']['params']['arguments']
        if label=='RAIL_EXPLICIT' or not recover:
            q=arguments['query']
            i,j=prior.source_role(retained,w['body']['facts']['focus'])
            require('task_instruction' not in arguments and arguments['include_image'] is True
                    and q['mode']=='active_observation' and len(q['objects'])==1
                    and q['focus']['task_region']['relation']=='nearest_surface',
                    'current_public_explicit_control_attempt_smuggled_guide_pose_or_raw_source_answer')
            old.known_selector(q['objects'][0],retained,i)
            old.known_selector(q['focus']['task_region']['reference'],retained,j)
            if recover:
                require(scores['RAIL_NATURAL']['nearest']['objects']==[retained['meshes'][k]['name'] for k in (i,j)],
                        'existing_rail_explicit_task_selected_different_current_pair')
            else:
                require(arguments==requests[label],'rotated_native_explicit_case_not_the_exact_frozen_task_source_args')
        else:
            expected=requests['RAIL_NATURAL'] if scenario=='RAIL' else requests[label]
            require(arguments=={**expected,'include_image':label!='RAIL_NO_IMAGE'}
                    and arguments['query']=={'mode':'active_observation'},'natural_task_contains_camera_role_or_known_intermediate_answer')
            i,j=prior.native_roles(w,retained,scenario,mark)
        prod=p['producer']
        nearest=prior.nearest(retained,prod,w['body'],(i,j))
        if label=='RAIL_WARM':
            first=wires['RAIL_NATURAL']
            require(w['body']['status']=='complete' and prod['work']['raster_completed']==0
                    and prod['work']['result_cache_hit'] and prod['work']['frame_reuses']==1
                    and w['images']==first['images'] and w['body']['facts']['focus']['sample']==first['body']['facts']['focus']['sample'],
                    'ordinary_warm_reuse_newly_rasterized_or_stale_source_image')
            score={'status':'complete','actual_rasters':0,'nearest':nearest,
                   'retained_original_frame':scores['RAIL_NATURAL']['delivered']['PNG']}
        elif label=='RAIL_NO_IMAGE':
            require(w['body']['status']=='predicted' and not w['images'] and not w['body']['frames']
                    and prod['work']['raster_completed']==0 and w['body']['facts']['focus']['sample'] is None,
                    'ordinary_noimage_generated_a_picture_or_current_optical_claim')
            score={'status':'predicted','actual_rasters':0,'nearest':nearest}
        else:
            score=focus(folder,arm,retained,prod,w['body'],w['images'])
            if scenario=='RAIL':
                require(score['first_valid_frame']==1 and nearest['distance_m']==.5,
                        'recover_preserved_ordinary_native_first_eye_and_exact_surface_measurement_failed')
            else:
                require(nearest['source_rows']==[0,0] and abs(nearest['distance_m']-.03125)<=1e-7,
                        'native_narrow_slot_real_first_surface_pair_or_stated_gap_changed')
                if label in ('h14','r04'):
                    require(score['status']=='unknown' and score['actual_source_pixel_counts']==[0,0],
                            'fully_closed_negative_has_no_original_selected_source_pixels')
        scores[label]={**score,'public_TX':err['tx'],'public_RX':err['rx'],'private_original':p['file'],
                       'actual_round_trip_ns':err['closed_ns']-err['started_ns']}
    meter=pin(folder/'probed/audit.jsonl')
    physical=sum(json.loads(line)['event']=='active_observation_render_attempt' for line in Path(meter['path']).read_bytes().splitlines())
    order=tuple(k for k,w in wires.items() if w['images'])
    reopens=old.opened_files(folder,wires,end['closed_timestamp'],order)
    require(ctx['result']['originals_reopened']==len(order) and physical==sum(v['actual_rasters'] for v in scores.values()),
            'ordinary_or_rotated_closed_reopen_count_and_original_actual_draw_ledger_disagree')
    return {'passed':True,'phase':phase,'arm':arm,'formal_Blender':int(not replay),'models':0,'actual_rasters':physical,
            'actual_business_calls':len(roster),'actual_stdio_envelopes':len(ctx['wire_index']),
            'actual_stock_TCP_calls':len(tcp),'slot_elapsed_ns':ctx['result']['complete_slot_ns'],'cases':scores,
            'transport_and_native_close':end,'immutable_input_fixture':fixture,'install':ctx['install'],
            'original_meter':meter,'same_path_closed_images':reopens,'original_native_result':pin(folder/'RESULT.json'),
            'actual_frozen_slot_permission':ctx['freeze'],'audit_script':pin(__file__)}


def totals(arms):
    return {k:sum(v[k] for v in arms.values()) for k in ('actual_rasters','actual_business_calls','actual_stdio_envelopes',
                                                       'actual_stock_TCP_calls','formal_Blender','models')}


def paired_results(arms,first,second,tags):
    a,b=(arms[arm]['cases'] for arm in (first,second))
    cases={}
    for label in tags:
        x,y=a[label],b[label]
        af,bf=x['constructed_frames'][0],y['constructed_frames'][0]
        require(x['public_TX']['sha256']==y['public_TX']['sha256']
                and x['nearest']['distance_squared_m2_exact']==y['nearest']['distance_squared_m2_exact']
                and x['nearest']['source_rows']==y['nearest']['source_rows']==[0,0]
                and af['same_actual_camera_matrices']==bf['same_actual_camera_matrices']
                and af['PNG']['sha256']==bf['PNG']['sha256'] and prior.raster_arrays_equal(af,bf),
                'first_actual_view_original_mesh_metric_or_same_public_request_changed_between_arms')
        if y['first_valid_frame']==2:
            first_frame,followup=y['constructed_frames']
            require(first_frame['frame_identity']!=followup['frame_identity'] and 
                    not prior.same_pose(first_frame['same_actual_camera_matrices'],followup['same_actual_camera_matrices'])
                    and not prior.raster_arrays_equal(first_frame,followup),
                    'candidate_reused_first_original_raster_as_false_verified_second_eye')
        cases[label]={'A_or_B_starting_original_pixels':x['actual_source_pixel_counts'],
                      'B_or_C_candidate_real_source_pixels':y['actual_source_pixel_counts'],
                      'new_native_recovery':x['first_valid_frame'] is None and y['first_valid_frame'] is not None,
                      'public_final_disposition':y['status'],'public_stop_reason':y['reason'],
                      'original_same_frame_delivery_PNG':y['delivered']['PNG'],'same_first_camera_and_physical_arrays':True,
                      'final_different_RGB_neighbour_edges':next(p['rgb_different_four_neighbor_edges'] for p in y['actual_rgb_readability']
                                      if p['actual_NPZ_and_PNG']['NPZ']==y['delivered']['NPZ']),
                      'final_target_neighbour_edges':next(p['target_four_neighbor_boundary_edges'] for p in y['actual_rgb_readability']
                                      if p['actual_NPZ_and_PNG']['NPZ']==y['delivered']['NPZ'])}
    return cases


def recovery_common(root):
    plan,a=parse_plan(root)
    custody=previous_public(root,a)
    proof=pin(root/'preflight/RECOVERY_ADMISSION.json')
    entry=read(proof['path'])
    require(entry['passed'] is True,'new_counterfactual_fixed_camera_audit_not_passing_no_recovery_permission')
    fixture,mark,stock,req=recovery_fixture(root)
    guides=prior.verify_native_calibration(root.parent/PRIOR,mark,stock)
    return {'frozen_plan':plan,'prior_custody':custody,'admission':proof,'reused_native_fixture':fixture,
            'reused_reopened_guide_proof':guides,'audit_script':pin(__file__),'actual_anchor_frame_verifier':PREVIOUS_GRADER}


def recovery_check(rows):
    report=paired_results(rows,'A','B',('h13','h14'))
    require(report['h13']['new_native_recovery']
            and rows['B']['cases']['h13']['first_valid_frame']==2 and report['h14']['public_final_disposition']=='unknown',
            'recovery_stage_original_installed_B_did_not_actually_find_prior_reopened_slit_or_reject_closure')
    for k in ('RAIL_NATURAL','RAIL_EXPLICIT'):
        a,b=(rows[v]['cases'][k] for v in 'AB')
        require(a['delivered']['PNG']['sha256']==b['delivered']['PNG']['sha256']
                and prior.raster_arrays_equal(a['delivered'],b['delivered']),
                'recovery_changed_existing_ordinary_natural_or_explicit_path_image')
    return report


def recovery_qualify(root):
    sources=recovery_common(root)
    scope=root/'preflight/recovery/production_replay_qualification'
    arms={a:replay_optics(root,'recovery',a,scope/a,replay=True) for a in 'AB'}
    return {'passed':True,'proof_kind':'actual_installed_stdio_TCP_replay_zero_native_formal_Blender',
            'arms':arms,**totals(arms),'source_custody':sources,'pair':recovery_check(arms)}


def phase_gate(root,phase,arm):
    first,second=('A','B') if phase=='recovery' else ('B','C')
    require(arm in (first,second),'phase_uses_unsupported_installed_runtime')
    stem=root/'preflight'/phase
    chosen=pin(stem/('FROZEN_BASELINE.json' if arm==first else 'FROZEN_CANDIDATE.json'))
    gate=read(chosen['path'])
    fixture=(recovery_fixture if phase=='recovery' else rotation_fixture)(root)[0]
    require(gate['batch']==BATCH and gate['asset_binding']==fixture
            and gate['baseline_installation']==installation(root,first)[0]
            and gate['candidate_installation']==installation(root,second)[0]
            and pin(__file__) in gate['inputs'],
            'formal_two_phase_roster_runtime_or_current_independent_verifier_missing_from_permission')
    for child in gate['inputs']:
        evidence_pin(child)
    return chosen,gate


def recovery_formal(root,phase):
    sources=recovery_common(root)
    gate,data=phase_gate(root,'recovery','A')
    directory=root/'recovery/slots'
    if phase=='recovery-A':
        a=replay_optics(root,'recovery','A',directory/'A',replay=False)
        return {**a,'source_custody':sources,'frozen_A':gate,
                'closed_original_A_bytes':old.past.closed_inventory(directory/'A')}
    b_gate,candidate=phase_gate(root,'recovery','B')
    mark=pin(root/'preflight/RECOVERY_NATIVE_A_AUDIT.json')
    a=read(mark['path'])
    require(candidate['baseline_freeze']==gate and candidate['baseline_audit']==mark and mark in candidate['inputs']
            and a['passed'] and a['arm']=='A' and a['formal_Blender']==1 and a['models']==0
            and a['frozen_A']==gate and a['source_custody']==sources and a['audit_script']==pin(__file__)
            and a['original_native_result']==pin(directory/'A/RESULT.json')
            and a['closed_original_A_bytes']==old.past.closed_inventory(directory/'A'),
            'formal_reuse_would_apply_before_immutable_A_host_native_close_and_raw_readback')
    b=replay_optics(root,'recovery','B',directory/'B',replay=False)
    arms={'A':a,'B':b}
    return {'passed':True,'arms':arms,'pair':recovery_check(arms),**totals(arms),
            'source_custody':sources,'exact_frozen_A_audit':mark,'frozen_B':b_gate,'audit_script':pin(__file__)}


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    cli.add_argument('phase',choices=('recovery-qualify','recovery-A','recovery-AB','rotation-archive'))
    cli.add_argument('output',type=lambda p:Path(p).resolve())
    job=cli.parse_args()
    require(job.output.is_relative_to(job.root) and not job.output.is_relative_to(job.root/'review/admin'),
            'requested_artifact_outside_current_allowed_implementation_evidence')
    bind(job.root)
    if job.phase=='recovery-qualify':
        result=recovery_qualify(job.root)
    elif job.phase=='rotation-archive':
        result=rotation_archived(job.root)
    else:
        result=recovery_formal(job.root,job.phase)
    print(json.dumps(old.save(job.output,result),ensure_ascii=False),flush=True)
