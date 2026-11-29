"""Grade aperture search against the disclosed controls and the original Blender asset."""

import argparse
from copy import deepcopy
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from math import inf,nextafter
from pathlib import Path
from zipfile import ZipFile


BATCH='M4-ACTIVE-OBSERVATION-APERTURE-SEARCH-001'
PAST='M4-ACTIVE-OBSERVATION-TESSELLATED-OCCLUSION-001'
PLAN='53bfc6c7a46e7e86b8d6580b740f5485126b3b7f76074b3e8d7d45549c95bec6'
BASELINE=('9b53cf1366cbb1eb9466b7598569ded7597f74f1','2ee61e9a49f59958dc5da006af297087eac331af62df08686b3e0c47e8d886c9')
PAST_GRADE='5ca3698a8033371f86870288febeabccc1d6a1b9af52258055db5a3fdd33c948'
PAST_ORACLE='fbd004d6daccc00993bf839f8b4063041b59c29fa25cb5ec7234d2ab8d2f852a'
PAST_ASSET='6fc3e9af6f172c266897384888760123cbce60f02bc3cbc0c3e70e50cf642958'
PAST_CAPTURE='1134f214dc7061e6a470dc3fa67c747af519f2886c7368a28928a31b31af6673'
PAST_NATIVE_GRADE='44b0c65c8e7f183d2e686476021d86b4641a7c8000fc1af61deb4b1c5b9408cc'
NATIVE=('hole_open','hole_filled','closed_self')
NEGATIVES=('w03','hole_filled','closed_self')
SCOPES=('RAIL','EASY',*NATIVE)
DISCLOSED=('w01','w02','w03','w04')
EXPECTED_OLD_W=(0,6435,0,4095)
ORIGINAL_W_GUIDE=(8499,6289,0,4095)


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
    global old, aperture, pin, read, emit, dense, view, flow, geom, predecessor_compression, original_contour
    scripts=root.parent/PAST/'postflight/frozen_sources/verification/m4_active_observation_tessellated_occlusion_001'
    require((digest(scripts/'grade.py'),digest(scripts/'tessellation_oracle.py'))==(PAST_GRADE,PAST_ORACLE),
            'earlier_independent_complete_original_frame_or_tessellation_math_changed')
    old=load(scripts/'grade.py','prior_frozen_tessellation_evidence')
    old.bind(root.parent/PAST)
    aperture=load(Path(__file__).with_name('aperture_oracle.py'),'current_exact_original_aperture_proof')
    dense=old.past
    view,flow,geom=dense.visual,dense.flow,dense.geometry
    pin,read,emit=old.pin,old.read,old.emit
    predecessor_compression=old.topo.verify_compression
    original_contour=old.inspect_compression
    old.topo.verify_compression=verify_compression
    view.OCCLUDED=NEGATIVES
    view.verify_contour=inspect_current
    dense.prev.TASKS=NATIVE


def installation(root,arm):
    path=(root.parent/PAST if arm=='A' else root)/'preflight/INSTALL_CUSTODY.json'
    found=read(path)
    require(found['passed'] and (arm!='A' or (found['candidate_commit'],found['source_sha256'])==BASELINE),
            'physical_run_was_not_from_the_bound_origin_prior_candidate_and_one_current_wheel')
    return pin(path),found


def earlier(root):
    f=root/'preflight/ADMIN_ADMISSION.json'
    a=read(f)
    require(a['plan_sha256']==PLAN and a['candidate_parent']==BASELINE[0]
            and a['baseline_source']['source_sha256']==BASELINE[1]
            and a['invariance_same_physical_scenes']==3 and a['baseline_positive_misses']==2
            and a['baseline_closed_controls']==1,
            'signed_disclosed_baseline_admission_plan_one_candidate_and_controls_not_same')
    p=root.parent/PAST
    authorized=a['disclosed_native_and_blind_inputs']
    proof=pin(p/'postflight/FORMAL_AUDIT.json')
    optical=pin(p/'review/admin/APERTURE_REVIEW.json')
    labelled=pin(p/'review/admin/OUTLINE_DIAGNOSTIC.json')
    custody=installation(root,'A')[1]
    require(proof['sha256']==PAST_NATIVE_GRADE and optical['sha256']==a['known_open_and_fill_rays']
            and labelled['sha256']==a['labelled_geometry_counterfactual']
            and custody['wheel']['sha256']==a['baseline_source']['wheel_sha256']
            and custody['runtime_sources']==a['baseline_source']['runtime_files']==146,
            'prior_full_scene_aperture_control_or_authorized_baseline_installation_changed')
    native_slot=p/'slots/B'
    original=read(proof['path'])['arms']['B']
    wires={e['label']:e for e in read(native_slot/'WIRE_INDEX.json')}
    host=read(native_slot/'HOST_CLOSED.json')
    directed={}
    for case in NATIVE:
        w=wires[case]
        e=next(e for e in host['events'] if e['scenario']==case and e['command']=='capture')
        source=pin(native_slot/'private_returns'/f"{w['id']:03d}"/'PRODUCER_1.json')
        saved={'TX.bin':w['tx'],'RX.bin':w['rx'],'producer':source,'native_rx':e['rx']}
        require({k:v['sha256'] for k,v in saved.items()}==authorized[case]
                and all(pin(v['path'])==v for v in saved.values())
                and original['case_dispositions'][case]['pixels']==[0,0]
                and original['case_dispositions'][case]['original_angular_state']=='cell_check_limit',
                'disclosed_native_calibration_not_same_real_frozen_slot_and_prior_opening_failure/'+case)
        directed[case]=saved
    rail=pin(native_slot/'wire/005/TX.bin')
    require(rail['sha256']==a['normal_rail_request'],'unchanged_real_discovery_to_rail_request_admission_changed')
    q=p/'review/admin/qualified'
    baseline=pin(q/'BASELINE.json')
    optics=pin(q/'OPTICS.json')
    known,pixels=read(baseline['path']),read(optics['path'])
    require((baseline['sha256'],optics['sha256'])==(
        '81d838ac6db97076ca5d9d07eb46e3e0813b6758f3681702c9c2e113adde25be',
        '79f4706f61c8ee646e1beb2d843ad73720efb4f8cd0ce3f3e72c9cd66bd6653f'),
        'prior_independent_qualified_original_baseline_or_optics_changed')
    recorded=pin(p/'sealed/INDEPENDENT_RUNTIME.zip')
    require(recorded['sha256']==a['admin_archive'],'disclosed_previous_review_archive_changed')
    configured={}
    with ZipFile(recorded['path']) as z:
        for case,e,t in zip(DISCLOSED,EXPECTED_OLD_W,ORIGINAL_W_GUIDE,strict=True):
            source=pin(q/'holdout_inputs'/f'{case}.json')
            require(source['sha256']==authorized[case] and known[case]['pixels']==e and pixels[case]['selected']==t,
                    'disclosed_original_software_qualification_bytes_or_independent_original_pixels_mismatch')
            originals={name:pin(q/'holdout_runs/B'/case/name) for name in known[case]['bindings']}
            for row in originals.values():
                path=Path(row['path'])
                require(z.read(path.relative_to(p).as_posix())==path.read_bytes(),
                        'actual_previous_control_has_different_bytes_from_the_verified_published_archive')
            rr=read(originals['REQUEST.json']['path'])
            outcome=read(originals['PRODUCER.json']['path'])
            observed=outcome['facts']['focus']['sample']['primary_surface_pixels']
            require(rr['params']['arguments']==read(source['path'])['arguments']
                    and observed==e and outcome['status']==known[case]['status'],
                    'sealed_prior_original_status_or_actual_first_then_second_source_pixels_mismatch')
            configured[case]={'source':source,'actual_archive_wires_and_producer':originals,
                              'summary_binding_byte_discrepancies':
                                  sorted(k for k,v in originals.items() if known[case]['bindings'][k]!=v['sha256']),
                              'prior_actual_pixels':e,'independent_current_geometry_witness_pixels':t}
    return {'actual_previous_native_closed_grade':proof,'authorized_original_admission':pin(f),
            'native_cases':directed,'prior_actual_rail_request':rail,'same_camera_open_and_filled':optical,
            'authorized_prior_labelled_counterfactual_only':labelled,'software_disclosed':configured,
            'actual_disclosed_qualified_archive':recorded}


def verify_compression(stage,capture,source,thin):
    detail=stage['tessellation']
    if 'original_contour_scope' not in detail:
        return predecessor_compression(stage,capture,source,thin)
    return aperture.verify(stage,capture,source,thin,old.topo)


def inspect_current(arm,label,producer,capture,source,body,checks,probes,done):
    stage=producer.get('focus_occluder_edge',{}).get('cross_plane',{})
    special=stage.get('tessellation',{}).get('original_contour_scope')
    require(special is None or arm=='B','actual_predecessor_A_used_the_current_private_original_scope_index')
    # Both arms already include the earlier, frozen tessellation product. Its
    # actual raster and sparse validation remain the same for both.
    result=original_contour('B',label,producer,capture,source,body,checks,probes,done)
    if special is not None:
        require(stage['previous_local_samples']+stage['edge_local_samples']<=64
                and len(producer['constructed_frames'])==2,
                'new_original_contour_index_does_not_authorize_new_actual_samples_or_a_third_frame')
    return result


def inputs(root):
    here=root/'preflight/fixture'
    past=root.parent/PAST/'preflight'
    source={key:pin(here/path) for key,path in {
        'blend':'main.blend','asset_binding':'ASSET_BINDING.json','truth':'TRUTH.json',
        'requests':'REQUESTS.json','source':'CURRENT_SOURCE.json','stock':'STOCK_CAPTURE_INDEX.json',
    }.items()}
    a,t,r,n=(read(source[k]['path']) for k in ('asset_binding','truth','requests','source'))
    prior=past/'fixture'
    require(root.name==BATCH and digest(root/'review/PLAN.md')==digest(root/'preflight/ADMIN_PLAN.md')==PLAN
            and source['blend']['sha256']==digest(prior/'main.blend')==PAST_ASSET==t['asset_sha256']
            and a['asset']['sha256']==PAST_ASSET and a['save_count']==a['source_authoring_saves']==0
            and a['reused_exact_reopened_fixture'],
            'current_late_aperture_task_not_the_original_frozen_asset')
    origin=here/'PRIOR_SOURCE_CUSTODY.json'
    require(a['prior_binding']==pin(prior/'ASSET_BINDING.json') and a['prior_formal_source']==pin(origin)
            and read(origin)['passed'] and read(origin)['source_authoring_saves']==0,
            'copied_fixture_claims_prior_native_origin_without_actual_closed_original_source_custody')
    prior_truth,prior_source=(read(prior/p) for p in ('TRUTH.json','CURRENT_SOURCE.json'))
    prior_requests={q['label']:q['arguments'] for q in read(prior/'REQUESTS.json')}
    args={q['label']:q['arguments'] for q in r}
    require(all(n['scenarios'][k]==prior_source['scenarios'][k] and t['cases'][k]==prior_truth['cases'][k]
                and args[k]==prior_requests[k] for k in SCOPES),
            'original_ordinary_or_aperture_native_task_geometry_roles_or_public_args_rewritten')
    prior_cap=pin(past/'tessellated_calibration/CAPTURE.json')
    require(prior_cap['sha256']==PAST_CAPTURE,'prior_actual_reopened_capture_changed')
    retained=read(prior_cap['path'])['scenarios']
    scene={name:retained[name] for name in SCOPES}
    independent={name:dense.geometry_scope(cap,name,t,n) for name,cap in scene.items()}
    return source,t,args,n,scene,independent,prior_cap


def counts(arm,checked,labels):
    report={}
    for name in labels:
        row=checked[name]
        counts=[f['winning_source_pixels'] for f in row['constructed_frames']]
        passed=len(counts)==2 and counts[1]>=16
        require(len(counts)==2 and counts[0]==0 and row['first_valid_frame']==(2 if passed else None),
                'true_current_scene_did_not_have_same_source_first_then_at_most_one_physical_follow_up/'+name)
        trace=row['contour'] or {}
        details=trace.get('trace',{}).get('cross_plane',{})
        if name in NEGATIVES:
            require(counts==[0,0] and row['status']=='unknown','one_of_the_three_authentic_closed_controls_claimed_false_visibility')
        if arm=='A' and name=='hole_open':
            require(counts==[0,0] and row['status']=='unknown' and details.get('state')=='cell_check_limit',
                    'real_current_original_open_geometry_baseline_failed_to_reproduce_actual_old_binding_and_miss')
        elif arm=='B' and name in ('w01','hole_open'):
            require(passed and row['status']=='complete' and
                    trace.get('native_tessellation_proof',{}).get('original_contour_proven'),
                    'known_true_original_aperture_miss_not_fixed_with_actual_second_source_pixels_and_current_boundary_proof')
        if name in ('w02','w04'):
            require(passed and row['status']=='complete','previous_disclosed_open_success_lost_in_current_sample')
        report[name]={'actual_source_frames':counts,'qualified':passed,'status':row['status'],
                      'stop_reason':row['stop_reason'],'old_or_new_cross_plane_phase':details.get('state'),
                      'actual_original_contour_index_proof':trace.get('native_tessellation_proof')}
    return report


def score_one(arm,name,scope,wire,source,truth,proof,rtt,producer):
    view.ORDER=(name,)
    resolution=dense.prev.one_task(arm,name,scope,wire['tx'],wire['rx'],producer,source,rtt,truth,proof,{},
                                   producer['work']['raster_completed'])
    require(producer['work']['raster_completed']==2,'quality_control_lost_the_original_two_observation_phases')
    return resolution


def actual_slot(root,arm,folder,fixture,truth,args,native,reference_sources,*,replay):
    custody,active=installation(root,arm)
    result,idx,registered,ready,closed=(read(folder/f) for f in
        ('RESULT.json','WIRE_INDEX.json','REGISTERED.json','HOST_READY.json','HOST_CLOSED.json'))
    business=(*dense.NORMAL,*NATIVE)
    total=len(business)
    png_count=3+len(NATIVE)
    slots=2+2*len(NATIVE)
    require(result['passed'] and not result['failures']
            and result['blender_started'] is not replay and result['replay_only']==replay
            and result['immutable_original_fixture']==fixture['blend']
            and result['immutable_ordinary_asset']==truth['cases']['RAIL']['archive']
            and result['actual_business_calls']==total and result['public_wire_calls']==len(idx)==total+4
            and result['originals_reopened']==png_count and result['model']==registered['models']==0
            and tuple(result['actual_business_labels'])==tuple(registered['public_business'])==business
            and registered['arm']==arm and registered['fixture']==fixture['asset_binding']
            and registered['installation']==custody,
            'actual_open_and_filled_program_native_call_record_denominator_or_frozen_asset_mismatch')
    gate=root/'preflight'/('FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json')
    require(registered['stage']==('qualify' if replay else 'run')
            and registered['freeze']==(None if replay else pin(gate)),
            'normal_installed_host_peer_uses_unapproved_native_experiment_candidate')
    phases=dense.prev.audit_process_stages(folder,active,ready,closed,replay=replay)
    tcp=flow.stock_tcp(folder,closed,pin,read,replay=replay)
    require(len(tcp)==total,'actual_full_stock_TCP_requests_not_bound_to_actual_staged_public_itinerary')
    ctl=closed['controls' if replay else 'scope_controls']
    expected=[('switch','RAIL','EASY'),('fresh_connector','EASY','EASY'),
              *[('switch',a,b) for a,b in zip(SCOPES[1:],SCOPES[2:])],('finish','closed_self','RAIL')]
    require([(z['operation'],z['before'],z['after']) for z in ctl]==expected,
            'actual_read_only_scope_sequence_changed_original_order_or_terminal_rail_restore')
    if not replay:
        for i,record in enumerate(ctl,1):
            require(read(folder/'control'/f'{i:03d}_RX.json')==record and record['request']==pin(record['request']['path'])
                    and ready['opened_ns']<=record['started_ns']<=record['closed_ns']<=closed['close_ns'],
                    'actual_native_scope_bracket_was_changed_or_did_not_close_in_real_slot')
            if record['operation']!='fresh_connector':
                for side in ('before','after'):
                    mark=record[side+'_capture']
                    require(mark==pin(mark['path']),'actual_current_reused_blend_scope_geometry_receipt_changed')
                    dense.geometry_scope(read(mark['path']),record[side],truth,native)
    wires=flow.public_transactions(folder,idx,pin,read,active['source_sha256'])
    require(tuple(name for name,w in wires.items() if w['tx']['method']=='tools/call')==business,
            'ordinary_and_directed_actual_stdio_geometry_request_order_changed')
    tools=[wires[x+'_TOOLS_LIST']['rx']['result']['tools'] for x in ('ordinary','probed')]
    require(tools[0]==tools[1] and sum(n['name']=='human_eye_scene_observe' for n in tools[0])==1,
            'passively_observing_actual_prototype_changed_option_or_public_ordinary_tool')
    ordinary=dense.prev.rail_public(folder,wires,tcp,truth,native,reference_sources,None,replay)
    require(wires['RAIL_NEAREST']['receipt']['tx']['sha256']==read(root/'preflight/ADMIN_ADMISSION.json')['normal_rail_request'],
            'ordinary_rail_discovery_bound_actual_public_call_no_longer_exact_same_request')
    profile=flow.verify_profile(folder,wires,pin,read,active)
    require(set(profile['observed'])=={wires[label]['receipt']['id'] for label in NATIVE},
            'actual_private_readonly_producer_hooks_cannot_relabel_or_omit_original_formal_cases')
    checked={}
    raw={}
    rendered=[]
    for name in NATIVE:
        w=wires[name]
        stamp=w['receipt']
        require(dense.prev.tool_args(w)==args[name] and stamp['scope']==name
                and stamp['run']=='probed' and not stamp['rejected'],
                'actual_directed_aperture_public_request_injected_a_private_selector_or_changed_current_expected_roles')
        c=dense.prev.observe_stock_cap(tcp,w,name,replay=replay)
        physical=dense.geometry_scope(c,name,truth,native)
        require(geom.persistent_sha(c)==geom.persistent_sha(reference_sources[name]),
                'native_producer_image_source_differs_from_actual_prior_complete_original_tessellated_fixture')
        observation=profile['observed'][stamp['id']]
        require(w['body']['image_delivery']['new_raster_attempts']==observation['producer']['work']['raster_completed']==2,
                'physical_original_Scene_Focus_pair_in_current_public_delivery_mismatch')
        row=score_one(arm,name,folder,w,c,truth,{name:physical},stamp['closed_ns']-stamp['started_ns'],observation['producer'])
        checked[name]=row
        raw[name]={'TX':stamp['tx'],'RX':stamp['rx'],'producer':observation['file']}
        rendered.extend((i+1,f['view']) for i,f in enumerate(row['constructed_frames']))
    logs={}
    for kind,reconstruct in (('ordinary',[(1,'SCENE')]*2),('probed',rendered)):
        src=pin(folder/kind/'audit.jsonl')
        q=[json.loads(line) for line in Path(src['path']).read_bytes().splitlines()]
        draws=[(row['attempt'],row['view_name']) for row in q if row['event']=='active_observation_render_attempt']
        require(draws==reconstruct, 'native_render_log_inconsistent_with_actual_same_public_wire_cold_two_frame_budget')
        logs[kind]={'actual_render_attempts':draws,'measured_clock':src}
    reopened=dense.prev.image_readbacks(folder,wires,
               read(folder/'probed/CLOSED.json')['closed_ns'] if replay else closed['close_ns'])
    require(len(reopened['direct_official_image_paths_after_close'])==png_count and len(rendered)==slots-2,
            'public_original_png_after_genuine_exit_and_raster_total_differ')
    return {'passed':True,'arm':arm,'formal_Blender':int(not replay),'model_calls':0,'actual_rasters':slots,
            'actual_public_business_calls':total,'actual_public_wire_calls':len(idx),'complete_slot_ns':result['complete_slot_ns'],
            'runtime_source_sha256':active['source_sha256'],'run_result':pin(folder/'RESULT.json'),
            'closed':pin(folder/'HOST_EXIT.json'),'public_wires':pin(folder/'WIRE_INDEX.json'),
            'cases':checked,'case_raw_addresses':raw,'case_dispositions':counts(arm,checked,NATIVE),
            'tool_directory_sha256':dense.prev.base.old.fingerprint(tools[0]),
            'native_worker_wire':{'transport':'stock_BlenderMCPHost_loopback_TCP','calls':len(tcp),
                'host_source':'readonly_replay' if replay else 'genuine_owned_stock_Blender','processes':phases,
                'TX_bytes':sum(e['event']['tx']['bytes'] for e in tcp),'RX_bytes':sum(e['event']['rx']['bytes'] for e in tcp),
                'closed_stock_peer':pin(folder/'HOST_CLOSED.json')},
            'public_flow':{'ordinary':ordinary,'passive_runtime_trace':profile['raw_receipt'],'raster_audits':logs,
                'private_profile_writes_ns':profile['measured_writes_ns'],'image_readbacks':reopened}}


def archived(root):
    before=earlier(root)
    past=root.parent/PAST/'preflight'
    fixture=past/'fixture'
    true=read(fixture/'TRUTH.json')
    native=read(fixture/'CURRENT_SOURCE.json')
    current={q['label']:q['arguments'] for q in read(fixture/'REQUESTS.json')}
    prior_cap=pin(past/'tessellated_calibration/CAPTURE.json')
    asset=pin(fixture/'main.blend')
    require(prior_cap['sha256']==PAST_CAPTURE and asset['sha256']==PAST_ASSET,
            'archived_actual_native_source_reproduction_does_not_use_the_original_signed_assets')
    same=read(prior_cap['path'])['scenarios']
    runtimes={arm:installation(root,arm)[1]['source_sha256'] for arm in 'AB'}
    original=root/'preflight/known_aperture_failure'
    new=root/'preflight/installed_regression_final'
    both={}
    for group,labels in (('revealed_4',DISCLOSED),('native_source_3',NATIVE)):
        for name in labels:
            historical=read(before['software_disclosed'][name]['source']['path']) if group=='revealed_4' else None
            evidence={}
            cap_a=None
            for arm,d in (('A',original/group/name),('B',new/group/name/'B')):
                records={key:pin(d/f) for key,f in {'tx':'TX.bin','rx':'RX.bin','source':'CAPTURE.json',
                                                    'work':'WORK.json','process':'PROCESS.json'}.items()}
                packets={key:[json.loads(r) for r in Path(records[key]['path']).read_bytes().splitlines()] for key in ('tx','rx')}
                tx,rx=(packets[x][1] for x in ('tx','rx'))
                init=packets['rx'][0]['result']['_meta']['human_eye']
                clock=read(records['process']['path'])
                producer,=read(records['work']['path'])['producer']
                capture=read(records['source']['path'])
                if historical:
                    require(tx['params']['arguments']==historical['arguments'] and capture==historical['capture'],
                            'original_disclosed_W_software_replay_changed_the_frozen_source_or_public_role_selection')
                    q=historical['arguments']['query']
                    target,ref=q['objects'][0]['name'],q['focus']['task_region']['reference']['name']
                    i,a=dense.prev.base.old.named(capture,target)
                    j,b=dense.prev.base.old.named(capture,ref)
                    value,witness=geom.exact_nearest(a,b)
                    physical={'winning_current_object_index':i,'reference_current_object_index':j,
                              'source_triangle_index':0,'exact_gap_squared_m2':str(value),
                              'legal_nearest_source_pairs':sorted(witness)}
                    truth={'cases':{name:{'target':target,'reference':ref}}}
                else:
                    require(tx['params']['arguments']==current[name] and geom.persistent_sha(capture)==geom.persistent_sha(same[name]),
                            'archived_actual_native_source_replay_changed_the_current_original_complete_occluder_mesh')
                    physical=dense.geometry_scope(capture,name,true,native)
                    truth=true
                require(len(packets['tx'])==len(packets['rx'])==2 and tx['id']==rx['id']
                        and init['source_kind']=='installed_distribution' and init['source_sha256']==runtimes[arm] and clock['exit']==0,
                        'original_archived_software_before_and_after_does_not_own_real_installed_reply_and_exit')
                if arm=='A':
                    cap_a=records['source']
                else:
                    require(cap_a['sha256']==records['source']['sha256'],
                            'same_original_software_archived_A_B_did_not_observe_exact_same_raw_capture')
                evidence[arm]=score_one(arm,name,d,{'tx':tx,'rx':rx},capture,truth,
                                         {name:physical},clock['window_ns'],producer)
                evidence[arm]['authentic_raw_records']=records
                quality=counts(arm,{name:evidence[arm]},(name,))[name]
                if arm=='A' and historical:
                    require(quality['actual_source_frames']==[0,EXPECTED_OLD_W[DISCLOSED.index(name)]],
                            'actual_w_archive_baseline_did_not_reproduce_duration_inherited_ownership_and_pixels')
            exact=dense.prev.base.compare({name:evidence['A']},{name:evidence['B']},(name,))[name]
            if name in ('w02','w04'):
                p,q=(evidence[x]['constructed_frames'][1] for x in 'AB')
                require(p['PNG']['sha256']==q['PNG']['sha256'] and p['target_to_eye_unit']==q['target_to_eye_unit']
                        and p['winning_source_pixels']==q['winning_source_pixels'],
                        'already_successful_w02_w04_source_witness_changed_under_original_existing_route')
            both[name]={'actual_A_and_B':evidence,'original_first_arrays_and_real_new_source':exact,'scope':group}
    return {'passed':True,'cases':both,'actual_software_draws':28,'formal_Blender':0,'models':0,'runtime_sources':runtimes,
            'actual_archive_target_recoveries':['w01','hole_open'],'original_current_native_asset':asset,
            'original_prior_source':prior_cap,'audit_script':pin(__file__),'oracle':pin(aperture.__file__)}


def closed_inventory(folder):
    base=folder.resolve(strict=True)
    actual={}
    for document in sorted(base.rglob('*')):
        if not document.is_file():
            continue
        target=document.resolve(strict=True)
        require(target.is_relative_to(base) and document==target,'actual_owned_native_slot_contains_unbound_symlink')
        bytes_on_disk=target.stat().st_size
        actual[target.relative_to(base).as_posix()]={'bytes':bytes_on_disk,'sha256':digest(target)}
    require({'RESULT.json','HOST_EXIT.json','HOST_CLOSED.json','WIRE_INDEX.json','REGISTERED.json'}<=actual.keys(),
            'cannot_select_prior_A_audit_if_actual_control_or_original_raster_ledger_is_missing')
    return actual


def native_gate(root,arm):
    where=root/'preflight'/('FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json')
    gate=read(where)
    lim=gate['limits']
    scripts={Path(__file__).resolve(),Path(aperture.__file__).resolve()}
    require(gate['batch']==BATCH and lim['formal_Blender']==2 and lim['model_calls']==0
            and lim['actual_rasters_per_request']==2 and lim['additional_points']==64 and lim['batch_points']==8
            and scripts<={Path(r['path']) for r in gate['inputs']} and all(pin(r['path'])==r for r in gate['inputs']),
            'actual_current_owned_host_scope_limits_or_immutable_verifier_changed')
    return where,gate


def retain_closed_a(root,original):
    ready,old_gate=native_gate(root,'A')
    a_file=root/'preflight/A_BASELINE_AUDIT.json'
    recorded=pin(a_file)
    require(original['baseline_freeze']==pin(ready) and original['baseline_audit']==recorded
            and recorded in original['inputs'],'candidate_gate_not_bound_to_actual_A_original_audit_bytes')
    a=read(recorded['path'])
    require(a['passed'] and a['arm']=='A' and a['formal_Blender']==1 and a['model_calls']==0
            and a['audit_script']==pin(__file__) and a['oracle']==pin(aperture.__file__)
            and a['closed_slot_original_manifest']==closed_inventory(root/'slots/A')
            and all(pin(r['path'])==r for r in a['archive_and_evidence_dependencies'])
            and a['actual_A_gate']==pin(ready),'saved_closed_A_physical_grade_no_longer_matches_each_original_input_or_raster_byte')
    return a,recorded


def formal(root,arms):
    f,t,arguments,n,scenes,_,old=inputs(root)
    where,gate=native_gate(root,arms[-1])
    if arms=='A':
        row=actual_slot(root,'A',root/'slots/A',f,t,arguments,n,scenes,replay=False)
        return {**row,'actual_A_gate':pin(where),'closed_slot_original_manifest':closed_inventory(root/'slots/A'),
                'archive_and_evidence_dependencies':[old,pin(root/'preflight/ADMIN_ADMISSION.json'),
                  pin(root.parent/PAST/'postflight/FORMAL_AUDIT.json')],
                'audit_script':pin(__file__),'oracle':pin(aperture.__file__)}
    a,exact=retain_closed_a(root,gate)
    b=actual_slot(root,'B',root/'slots/B',f,t,arguments,n,scenes,replay=False)
    physical=dense.prev.base.compare(a['cases'],b['cases'],NATIVE)
    require(physical['hole_open']['A_source_pixel_frames']==[0,0] and physical['hole_open']['B_first_valid_frame']==2,
            'live_actual_original_asset_pair_does_not_record_the_required_first_true_opening_witness')
    return {'passed':True,'arms':{'A':a,'B':b},'cross_arm':physical,
            'actual_rasters':a['actual_rasters']+b['actual_rasters'],'formal_Blender':2,'model_calls':0,
            'actual_same_recorded_native_A_reused_after_complete_byte_recheck':exact,
            'authentic_current_native_recoveries':['hole_open'],'audit_script':pin(__file__),'oracle':pin(aperture.__file__)}


def calibration(root):
    f,t,_,native,scenes,known,capture=inputs(root)
    before=earlier(root)
    past=root.parent/PAST/'preflight/tessellated_calibration'
    proven=pin(past/'RESULT.json')
    require(proven['sha256']=='d1587fd167aba6218081ff846505aefe7b4456b306f025e4a032d0e25190b611',
            'previous_fixed_optical_aperture_software_calibration_identity_changed')
    rows=read(proven['path'])['frame_records']
    original={}
    for name in NATIVE:
        mark=rows[name]
        value=read(mark['path'])
        require(mark==pin(mark['path']) and value['PNG']==pin(value['PNG']['path'])
                and value['NPZ']==pin(value['NPZ']['path']) and
                value['pixels']==(4358 if name=='hole_open' else 0),
                'old_anchor_camera_actual_fixed_open_close_frame_source_ownership_or_raw_digest_changed')
        original[name]=value
    info={'open_owner':old.role(scenes,t,'hole_open','Perforated panel')[0],
          'filled_owner':old.role(scenes,t,'hole_filled','Perforated panel')[0],
          'self_owner':known['closed_self']['winning_current_object_index'],
          'original_ring_rows':[0,t['cases']['hole_open']['derived_variant']['ring_source_faces']],
          'front_fill_rows':t['cases']['hole_filled']['derived_variant']['fill_source_rows'],
          'self_rows':t['cases']['closed_self']['derived_variant']['self_owned_board_target_source_rows']}
    rays=old.fixed_ray_evidence(scenes,known,original,info)
    require(rays['common_qualifying_rays']==4358,'actual_old_opening_pixels_did_not_become_nearer_real_original_fill')
    return {'passed':True,'fixed_fixture':f,'authenticated_prior_original_cases':before,
            'actual_original_native_capture':capture,'same_camera_native_source_window':proven,
            'independent_same_actual_open_filled_and_self_ray_checks':rays,
            'readonly_reused_actual_geometry':known,'formal_Blender':0,'models':0,
            'audit_script':pin(__file__),'oracle':pin(aperture.__file__)}


def score_software(root,arms):
    f,t,args,n,reference,proof,prior_cap=inputs(root)
    got={}
    for arm in arms:
        folder=root/'preflight/aperture_controls/owned_call_replay'/arm
        result,closed=(read(folder/k) for k in ('RESULT.json','CHILD_CLOSE.json'))
        cap=pin(folder/'CAPTURE.json')
        mounted=read(cap['path'])['scenarios']
        roster=tuple(result['cases'])
        require(tuple(roster)==NATIVE and all(mounted[k]==reference[k] for k in SCOPES)
                and cap['sha256']==result['capture_sha256']==closed['capture_sha256']
                and closed['passed'] and closed['source_host_closed'] and result['source_host_closed']
                and result['closed_process_exit']==result['formal_Blender']==result['model_calls']==0
                and result['host_reads']==closed['host_reads']==len(roster)==len(NATIVE)
                and result['public_envelopes']==len(NATIVE)+2
                and all(tuple(s[k])==NATIVE for s in (result,closed) for k in ('expected_scenarios','actual_read_scenarios'))
                and all(all(result['cases'][x['label']][k]==v for k,v in x.items()) for x in closed['events']),
                'current_reopened_original_asset_offline_installed_child_or_denominator_not_genuinely_closed')
        ident=read(folder/'STARTUP/initialize_RX.bin')['result']['_meta']['human_eye']
        _,installed=installation(root,arm)
        require(ident['source_kind']=='installed_distribution' and ident['source_sha256']==installed['source_sha256'],
                'actual_baseline_or_candidate_not_the_official_installed_software_preflight')
        by_case={}
        records={}
        for name in roster:
            scope=folder/name
            wire={k:pin(scope/v) for k,v in {'tx':'TX.bin','rx':'RX.bin','producer':'PRODUCER.json'}.items()}
            loaded={k:read(v['path']) for k,v in wire.items()}
            seq=loaded['producer']['work']['raster_completed']
            status=result['cases'][name]
            require(loaded['tx']['params']['arguments']==args[name] and status['actual_rasters']==seq
                    and status['request_bytes']==wire['tx']['bytes'] and status['response_bytes']==wire['rx']['bytes'],
                    'mounted_same_input_child_public_arguments_or_actual_original_render_count_wrong')
            view.ORDER=(name,)
            grade=dense.prev.one_task(arm,name,folder,loaded['tx'],loaded['rx'],loaded['producer'],mounted[name],
                                      status['elapsed_ns'],t,proof,{},seq)
            require([x['view'] for x in grade['constructed_frames']]==[r['view'] for r in status['raster_events']],
                    'actual_software_new_camera_synthetic_or_missing_full_scene_frame')
            by_case[name]=grade
            records[name]=wire
        number=sum(x['actual_rasters'] for x in by_case.values())
        require(number==2*len(NATIVE),'actual_three_pure_directed_control_software_raster_inventory_incorrect')
        got[arm]={'formal_case_results':by_case,'actual_software_draws':number,'case_dispositions':counts(arm,by_case,NATIVE),
                  'actual_runtime_source':ident,'actual_records':records,'actual_install_result':pin(folder/'RESULT.json')}
    paired=dense.prev.base.compare(*(x['formal_case_results'] for x in got.values()),NATIVE) if arms=='AB' else None
    return {'passed':True,'arms':got,'cross_arm':paired,'fixture':f,'prior_native_capture':prior_cap,
            'models':0,'formal_Blender':0,'offline_actual_rasters':sum(x['actual_software_draws'] for x in got.values()),
            'audit_script':pin(__file__),'oracle':pin(aperture.__file__)}


def ack(root):
    f,t,args,n,scenes,proof,archive=inputs(root)
    run=root/'preflight/production_replay_qualification_final'
    judged={a:actual_slot(root,a,run/a,f,t,args,n,scenes,replay=True) for a in 'AB'}
    before=root.parent/'M4-NEAREST-FOCUS-TASK-GEOMETRY-001/preflight/A_BASELINE_AUDIT.json'
    truncate=root.parent/'M4-NEAREST-FOCUS-ENUMERABLE-VIEWS-001/preflight/GRADER_CALIBRATION_FINAL.json'
    require(read(before)['passed'] is False,'prior_false_workflow_ack_is_not_valid_acceptance')
    try:
        read(truncate)
    except (ValueError,json.JSONDecodeError) as exc:
        invalid=str(exc)
    else:
        raise ValueError('known_old_truncated_value_incorrectly_read_as_original_complete_frozen_json')
    capture=scenes['hole_open']
    trace=judged['B']['cases']['hole_open']['contour']['trace']['cross_plane']
    copied=deepcopy(trace)
    copied['tessellation']['original_contour_scope']['index_face_limit']=8193
    try:
        verify_compression(copied,capture,proof['hole_open'],dense.thin)
    except ValueError as exc:
        cap=str(exc)
    else:
        raise ValueError('same_noisy_scope_can_override_existing_bound')
    bad_scope=deepcopy(capture)
    rt=next(s for s in trace['tessellation']['patches'] if len(s['contour_loops'])==2)
    body=bad_scope['meshes'][rt['object_index']]
    point=body['vertices'][body['faces'][rt['source_triangle_indices'][0]][0]]
    axis=rt['projection_drop_axis']
    point[axis]=nextafter(point[axis],inf)
    try:
        verify_compression(trace,bad_scope,proof['hole_open'],dense.thin)
    except ValueError as exc:
        fold=str(exc)
    else:
        raise ValueError('actual_ulp_fold_near_plane_is_not_same_original_valid_contour')
    order=deepcopy(capture)
    order['meshes'][0],order['meshes'][1]=order['meshes'][1],order['meshes'][0]
    try:
        dense.geometry_scope(order,'hole_open',t,n)
    except ValueError as exc:
        reindex=str(exc)
    else:
        raise ValueError('actual_original_source_order_changed_under_old_file_identity')
    return {'passed':True,'actual_unmodified_live_entry_preflight':judged,'fixture':f,'prior_native_capture':archive,
            'models':0,'formal_Blender':0,'actual_software_cli_rasters':sum(v['actual_rasters'] for v in judged.values()),
            'old_invalid_ack':pin(before),'old_truncated_ack_sha256':digest(truncate),
            'bad_entire_reply_refused':invalid,'inflated_index_cap_refused':cap,'signed_one_ulp_original_fold_refused':fold,
            'changed_actual_stock_order_refused':reindex,'audit_script':pin(__file__),'oracle':pin(aperture.__file__)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('phase',choices=('calibrate','ack','archived','offline-A','offline-AB','A','AB'))
    parser.add_argument('output',type=Path)
    job=parser.parse_args()
    bind(job.root)
    if job.phase.startswith('offline-'):
        value=score_software(job.root,job.phase.split('-')[1])
    elif job.phase in ('calibrate','ack','archived'):
        value={'calibrate':calibration,'ack':ack,'archived':archived}[job.phase](job.root)
    else:
        value=formal(job.root,job.phase)
    emit(job.output,value)


if __name__=='__main__':
    main()
