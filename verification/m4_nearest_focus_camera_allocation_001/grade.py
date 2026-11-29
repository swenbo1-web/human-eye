"""Audit real camera allocation with exact inherited scene, depth and frame verification."""

import argparse
from fractions import Fraction as F
import importlib.util
import itertools
import json
from pathlib import Path

import numpy as np

BATCH='M4-NEAREST-FOCUS-CAMERA-ALLOCATION-001'
PLAN='08b7af51c7a061562917854777aaf5976016d36b8d964b633a3c24edb9625d18'
PREVIOUS='M4-NEAREST-FOCUS-ITERATIVE-FEEDBACK-001'
PREVIOUS_GRADE='b3f54b1ba091731b10d42e90e187cf8e0249a0a7ab9dd800db869d84f3e9a36f'
PREVIOUS_ORACLE='1762b8d62dfb6be9d0658ac6fb8fc901f97f18f83e649053521a229b723e81f2'
A_COMMIT='37185a2e273e104dbfc5e245d2a327bcd69f50dc'
A_RUNTIME='39ce3b1525528a5627d267cb4f16347b0d426b8e7a82235c56554619120cbf67'
A_WHEEL='691bb326d9dd48c04b1a60a9afeeb62612bd239f3f26e47d72afde35d5dcd8d6'
DEFAULT='t18'
CHANNEL=(DEFAULT,'t13','t09','a12','THRESHOLD')
PRIMARY=(*CHANNEL,'VISIBLE','SEALED')
ORDER=(DEFAULT,DEFAULT+'_WARM',DEFAULT+'_NO_IMAGE',*PRIMARY[1:])
COUNTS=dict(zip(CHANNEL,(99,16,39,32,15),strict=True))
LAYERS=dict(zip(CHANNEL,(18,17,18,18,17),strict=True))
AREA=dict(zip(CHANNEL,map(F,('100489/1044480','49/1024','100489/1044480','100489/1044480','49/1024')),strict=True))
SOURCE={
    't18':('review/admin/holdout_inputs/t18.json','2fe83e9ccff4c243f9ef8f5a7268f955709dc1cede702f311e52f546ac53871a'),
    't13':('review/admin/holdout_inputs/t13.json','b555a2e121e8d5cec6212ead945d4561721f650e3a16e230277d08eed2508ce8'),
    't09':('review/admin/holdout_inputs/t09.json','48a9b7d4df2b18aee1394ab3719857b19b371e9b6aafb6dc33eb4188e0193f42'),
    'a12':('preflight/fixture/sealed_holdout/a12.json','301ccc331f958c80ddebe8e64bbb89d2f7f14a4299d3b88f30c8825e70e963b9'),
    'THRESHOLD':('preflight/fixture/sealed_holdout/THRESHOLD.json','70c31d2abd5df69c06568facecaf3ad982d74a998c58c2fc97c4ccb1b4c8bcd6'),
}
RASTERS=13
OFFLINE='camera_allocation_product_controls/owned_call_replay'


def load_module(path,name):
    meta=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(meta)
    meta.loader.exec_module(mod)
    return mod


def case_key(label):
    return label.removesuffix('_WARM').removesuffix('_NO_IMAGE')


def bind(root):
    global previous,old,base,loc,thin,pixel,front,geometry,policy,pin,read,require,previous_trial,previous_observed
    that=root.parent/PREVIOUS
    source=that/'postflight/frozen_sources/verification/m4_nearest_focus_iterative_feedback_001/grade.py'
    previous=load_module(source,'sealed_iterative_grader')
    previous.bind(that)
    old,base,loc,thin,pixel,front,geometry=(
        previous.old,previous.base,previous.loc,previous.thin,previous.pixel,previous.front,previous.oracle)
    pin,read,require=previous.pin,previous.read,previous.require
    require(pin(source)['sha256']==PREVIOUS_GRADE and pin(geometry.__file__)['sha256']==PREVIOUS_ORACLE,
            'previous_exact_iterative_audit_or_proof_algorithm_changed')
    policy=load_module(Path(__file__).with_name('allocation_oracle.py'),'allocation_timed_policy')
    previous_trial=previous.verify_trial
    previous.ORDER,previous.CHANNEL,previous.PRIMARY,previous.RASTERS=ORDER,CHANNEL,PRIMARY,RASTERS
    previous.A_COMMIT,previous.A_RUNTIME,previous.A_WHEEL=A_COMMIT,A_RUNTIME,A_WHEEL
    previous.LAYERS,previous.AREA=LAYERS,AREA
    previous.verify_trial=verify_trial
    previous.verify_scoped_native=verify_scoped_native
    previous.grade_case_entry=grade_case_entry
    base.slit.case_prefix=case_key
    loc.CHANNEL,loc.PRIMARY,loc.ORDER,loc.NEGATIVE,loc.AREA,loc.RINGS=CHANNEL,PRIMARY,ORDER,('THRESHOLD',),AREA,LAYERS
    previous_observed=loc.observed_probe_pose
    loc.observed_probe_pose=observed_probe_pose


def inputs(root):
    f=root/'preflight/fixture'
    fixture={k:pin(f/n) for k,n in {'blend':'main.blend','asset_binding':'ASSET_BINDING.json','source':'CURRENT_SOURCE.json',
                                    'truth':'TRUTH.json','requests':'REQUESTS.json'}.items()}
    truth,corpus,native=(read(fixture[key]['path']) for key in ('truth','requests','source'))
    require(root.name==BATCH and pin(root/'preflight/ADMIN_PLAN.md')['sha256']==PLAN
            and fixture['blend']['sha256']==truth['asset_sha256']
            and native['default_scenario']==DEFAULT and set(native['scenarios'])==set(PRIMARY)
            and tuple(r['label'] for r in corpus)==ORDER,'fixed_asset_source_case_order_or_plan_changed')
    archives={}
    for k,(relative,digest) in SOURCE.items():
        ref=pin(root.parent/PREVIOUS/relative)
        require(ref['sha256']==digest,'preceding_actual_holdout_source_changed/'+k)
        archives[k]={'pin':ref,'original':read(ref['path'])}
    return fixture,truth,corpus,native,archives


def verify_trial(arm,label,producer,capture,source,case):
    result=previous_trial('B',label,producer,capture,source,case)
    if label not in CHANNEL:
        require(result is None,'allocation_replayed_on_non_cold_unresolved_scope')
        return None
    local=case['probe']['rectangular_stage']['localized_probe']
    sample_proof=local['foreground_feedback']
    eligible={}
    for name,r in local['candidates'].items():
        pose=r['pose']
        shape=pixel.support(source['source_corners'],source['sections'],pose)
        eligible[name]=front.intervals(shape,pixel,pose['size_px'])-set(pixel.uniform_positions(pose))
    require(list(sample_proof['candidates'])==[name for name in local['uniform_poses'] if len(eligible[name])>=16],
            'nominal_order_or_trial_eligibility_changed_before_first_scout')
    result['actual_scheduling']=policy.replay(arm,sample_proof,local,eligible,front,geometry)
    return result


def grade_case_entry(arm,label,scope,tx,rx,producer,capture,rtt,truth,proof,done,raster_events):
    require(label==ORDER[len(done)] and type(rtt) is int and rtt>=0,'real_common_solver_case_or_clock_out_of_scope')
    key=case_key(label)
    reported,_=old.public_payload(rx)
    require(not {'foreground_feedback','excluded_xy_px_exact','seed_samples','excluded_spans',
                 'localized_probe','uniform_poses'}.intersection(previous.prev.public_keys(reported)),
            'private_current_camera_and_source_trace_escaped_public_tool')
    # The earlier fixture had no baseline successes in this stage. A successful
    # camera is admissible in either arm here, and gets the same actual ray check.
    visible_contract='A' if reported['status']=='unknown' and label in CHANNEL else 'B'
    case=base.audit_call(visible_contract,label,scope,tx,rx,producer,capture,rtt,truth['cases'][key],proof[key])
    require(case['actual_rasters']==raster_events<=2,'actual_draw_budget_or_reported_frame_inventory_changed')
    if label.endswith('_WARM'):
        require(all(case[k]==done[key][k] for k in ('delivered','nearest','constructed_frames')),
                'hot_observation_did_not_reuse_the_actual_default_scope_image')
    it=verify_trial(arm,label,producer,capture,proof[key],case)
    case['iterative_verification']=it
    if label in CHANNEL:
        case['localized_verification']=it
    delivered=case['delivered']
    cid=old.named(capture,truth['cases'][key]['target'])[0]
    case['connected_source_regions']=geometry.pixel_regions(delivered,cid) if delivered else []
    if delivered:
        require(sum(x['pixels'] for x in case['connected_source_regions'])==delivered['winning_source_pixels'],
                'actual_source_component_counts_drift_from_normal_frame_array')
    return case


def prove_near_edge(capture,pose,screen,location,claimed,depth):
    require(claimed is not None and screen[capture['meshes'][claimed[0]]['object_id']],
            'numeric_boundary_case_has_no_actual_reported_visible_source')
    tri=front.face(capture,pose,claimed,pixel)
    point=pixel.pixel_center(*location)
    bary=front.barycentric(point,tri,pixel)
    require(min(bary)>=-1e-10 and
            (min(map(abs,bary))<=1e-10 or abs(front.interpolate(point,tri,2,pixel)-1)<=1e-10
             or abs(front.interpolate(point,tri,2,pixel)+1)<=1e-10),
            'first_depth_disagreed_away_from_an_actual_source_boundary')
    numeric=policy.binary64_first_depth(capture,pose,screen,location)
    require(numeric is not None and tuple(numeric[:2])==claimed and abs(numeric[2]-depth)<=5e-10,
            'binary64_shared_boundary_does_not_reproduce_actual_claimed_owner_source_and_depth')
    return {'row':location[0],'column':location[1],'reported_original_source':list(claimed),'nearest_z_m':numeric[2],
            'requested_source_barycentric_exact':list(map(str,bary))}


def observed_probe_pose(label,candidate,row,capture,source,uniform_votes):
    try:
        out=previous_observed(label,candidate,row,capture,source,uniform_votes)
    except ValueError as exc:
        if not str(exc).startswith('failed_exact_localized_nearest_source_and_depth/'):
            raise
        out=previous_observed(label,candidate,{**row,'samples':[],'hits':0},capture,source,uniform_votes)
    else:
        out['numeric_source_boundary_reconciliations']=[]
        return out
    pose=row['pose']
    screen=thin.side_map(capture)
    projected=pixel.triangles(capture,pose,screen)
    shape=pixel.support(source['source_corners'],source['sections'],pose)
    legal=front.intervals(shape,pixel,pose['size_px'])-set(pixel.uniform_positions(pose))
    coords=front.addresses(row['samples'])
    require(len(coords)==len(set(coords)) and set(coords)<=legal,'invalid_unique_actual_candidate_pixels_at_boundary_recheck')
    proof=[]
    target=source['oid'],0
    ties=0
    for item,location in zip(row['samples'],coords,strict=True):
        result,same=pixel.nearest(pixel.pixel_center(*location),projected)
        claimed=item['owner_object_index'],item['owner_source_triangle_index']
        require(item['target_hit']==(claimed==target),'foreground_boundary_changed_actual_winning_source_boolean')
        if result is None and claimed==(None,None):
            require(item['depth_m'] is None,'unowned_numeric_border_acquired_depth')
            continue
        possible={v[1:3] for v in same}
        if claimed in possible and len({q==target for q in possible})==1:
            require(abs(float(result[0])-item['depth_m'])<=5e-10,'actual_exact_pixel_depth_shifted_during_boundary_recheck')
            ties+=len(same)>1
        else:
            proof.append(prove_near_edge(capture,pose,screen,location,claimed,item['depth_m']))
    count=sum(item['target_hit'] for item in row['samples'])
    require(row['hits']==count and proof,'boundary_escape_used_without_real_independent_reconciliation')
    out.update(samples_checked=len(coords),hits=count,owners=pixel.summarize_owners(row['samples']),
               sample_rows=row['samples'],equal_source_depth_samples=ties,numeric_source_boundary_reconciliations=proof)
    return out


def preceding_case(root,label,archived):
    d=root.parent/PREVIOUS/'review/admin/holdout_runs/B'/label
    t,r,p=(read(d/n) for n in ('REQUEST.json','RESPONSE.json','PRODUCER.json'))
    frozen=archived[label]['original']
    capture=frozen['capture']
    require(t['params']['arguments']==frozen['arguments'],'archived_public_scope_no_longer_matches_original')
    body,pictures=old.public_payload(r)
    oid,nearest=base.audit_nearest(capture,p,body,'Piece','Reference',0)
    selected=body['facts']['focus']['sample']
    actual=[old.audit_frame(d,f,capture,p,oid,0,selected.get('sampled_pixel')
                            if selected['frame_identity']==f['frame_identity'] else None)
            for f in p['constructed_frames']]
    counts=[f['winning_source_pixels'] for f in actual]
    require(counts=={'t18':[0,0],'t13':[0,16],'t09':[0,39]}[label]
            and len(pictures)==1 and any(f['frame_identity']==selected['frame_identity']
                                              and Path(f['PNG']['path']).read_bytes()==pictures[0] for f in actual),
            'previous_subject_adjudication_not_based_on_original_png_and_actual_current_owner')
    source=loc.current_rectangles(capture,{'target':'Piece','housing':'Shell'},label)
    focus=p['stages']['focus_view_direction_selection']
    rect=focus['rectangular_channel']
    local=rect['localized_probe']
    _,sample_proof=previous.prev.private_samples(label,local,focus,rect,capture,source)
    geometry_proof=previous.verify_batches(label,local['foreground_feedback'],local,capture,source,p['work'])
    eligible={}
    for name,row in local['candidates'].items():
        pose=row['pose']
        patch=pixel.support(source['source_corners'],source['sections'],pose)
        eligible[name]=front.intervals(patch,pixel,pose['size_px'])-set(pixel.uniform_positions(pose))
    allocation=policy.replay('A',local['foreground_feedback'],local,eligible,front,geometry)
    return {'raw':{n:pin(d/n) for n in ('REQUEST.json','RESPONSE.json','PRODUCER.json')},
            'frozen_native_source':archived[label]['pin'],'constructed_frames':actual,'computed_nearest':nearest,
            'pixel_hits':{n:q['hits'] for n,q in sample_proof.items()},'exact_foreground_rounds':geometry_proof,
            'independent_original_scheduler':allocation}


def audit_guide(root,label,capture,source,receipt):
    from PIL import Image
    d=root/'preflight/allocation_calibration'
    path=pin(d/label/'FRAME.json')
    raw=read(path['path'])
    former=root.parent/PREVIOUS
    if label.startswith('t'):
        prior_path=former/'review/admin/holdout_runs/CAL'/label/'FRAME.json'
    else:
        prior_path=former/'preflight/iterative_calibration'/label/'FRAME.json'
    original=read(prior_path)
    original=original.get('frame',original)
    f=raw['frame']
    pose=f['pose']
    direction,view,proj=old.verify_pose(f)
    png,arrays=(pin(f[k]) for k in ('image_path','arrays_path'))
    require(path==receipt['cases'][label]['frame_record'] and png['sha256']==f['image_sha256']
            and arrays['sha256']==f['arrays_sha256'] and raw['work']['raster_attempts']==raw['work']['raster_completed']==1,
            'software_fixed_camera_not_actual_current_bound_original_arrays')
    cid=source['oid']
    shape=pixel.support(source['source_corners'],source['sections'],pose)
    lattice=front.intervals(shape,pixel,pose['size_px'])
    projected=pixel.triangles(capture,pose,thin.side_map(capture))
    visible=set()
    for location in lattice:
        first,tied=pixel.nearest(pixel.pixel_center(*location),projected)
        if first and first[1:3]==(cid,0):
            require({q[1:3] for q in tied}=={(cid,0)},'guide_unresolved_equal_depth_at_true_witness')
            visible.add(location)
    with np.load(arrays['path'],allow_pickle=False) as a,Image.open(png['path']) as image:
        mask=(a['owners']==cid)&(a['triangle_ids']==a['face_patch_offsets'][cid])&np.isfinite(a['depth'])&(a['depth']>0)
        ys,xs=np.nonzero(mask)
        require(np.array_equal(a['color'],np.asarray(image)) and len(ys)==raw['confirmed_source_pixels']
                and set(zip(ys,xs,strict=True))==visible and (len(ys)<16 if label=='THRESHOLD' else len(ys)>=16),
                'current_actual_guide_lattice_or_visible_class_changes_archived_eligibility/'+label)
        anchor=raw['sample']['sampled_pixel']
        require(anchor['source_triangle_index']==0 and (anchor['row'],anchor['column']) in visible,
                'external_calibration_pixel_not_bound_current_source')
        hit=old.pixel_points(np.array([anchor['row']]),np.array([anchor['column']]),a['depth'],view,proj)[0]
    ray=base.ray_unblocked(old.rational_point(hit),old.rational_point(direction),source['sections'],capture,cid,0)
    checked={'winning_source_pixels':len(visible),'NPZ':arrays}
    return {'current_calibration_frame':path,'previous_original':pin(prior_path),'current_PNG':png,'current_NPZ':arrays,
            'old_guide_pixels':COUNTS[label],'current_guide_pixels':len(visible),
            'native_current_mask_pixels_delta':len(visible)-COUNTS[label],
            'exact_historical_png_digest':png['sha256']==original['image_sha256'],
            'same_camera_known_pixels':sorted(visible),'ray':ray,
            'image_evidence':base.pixel_tiers(f,checked,capture,cid),
            'connected_current_source_regions':geometry.pixel_regions(checked,cid)}


def calibrate(root):
    fixture,truth,_,native,archive=inputs(root)
    plan=root/'preflight/allocation_calibration'
    capture_pin=pin(plan/'CAPTURE.json')
    capture=read(capture_pin['path'])
    receipt=read(plan/'RESULT.json')
    former=root.parent/PREVIOUS/'review/admin'
    study=pin(former/'CAMERA_ALLOCATION_STUDY.json')
    prior_truth=pin(former/'TRUTH.json')
    require(study['sha256']=='cc53b1e669292eed94ac91a2ca5e29b147e3ea92f4a7d9f56cb00ed06ecf789d'
            and prior_truth['sha256']=='184021455c01ed635dcec72144650b725d3b13f1293b5c46fd624eb79b85f56d',
            'old_independent_exploratory_schedule_or_calibration_truth_changed')
    require(receipt['passed'] and receipt['Blender']==receipt['models']==0 and receipt['actual_calibration_rasters']==len(CHANNEL)
            and receipt['runtime_sources']==A_RUNTIME and receipt['capture']==capture_pin
            and capture['default_scenario']==DEFAULT and set(capture['scenarios'])==set(PRIMARY),
            'current_independent_same_installed_fixed_camera_calibration_incomplete')
    proof={}
    for label in PRIMARY:
        proof.update(previous.live_source(capture['scenarios'][label],native['scenarios'][label],truth,archive,label))
    findings={label:audit_guide(root,label,capture['scenarios'][label],proof[label],receipt) for label in CHANNEL}
    old_qualified={label:preceding_case(root,label,archive) for label in ('t18','t13','t09')}
    return {'passed':True,'formal_Blender':0,'models':0,'actual_guide_rasters':len(CHANNEL),'fixture':fixture,
            'archive_guide_truth':prior_truth,'archive_exploratory_study':study,'actual_temporal_software_calibration_capture':capture_pin,
            'preceding_no_hint_actual_software_qualified_cases':old_qualified,'current_guides':findings,
            'scope_geometry':loc.describe_geometry(proof),'audit_script':pin(__file__),'oracle':pin(policy.__file__),
            'prior_grade':pin(previous.__file__),'prior_oracle':pin(geometry.__file__)}


def verify_scoped_native(root,scope,ready,initial,post,corpus):
    packet,raw=previous.native_packets(scope)
    tx,rx=(packet[k] for k in ('TX','RX'))
    require(len(tx)==len(rx) and all('error' not in row for row in rx)
            and tx[0]['command']=='capabilities' and tx[-1]['command']=='shutdown'
            and rx[0]['result']['connection']=='owned_headless_process'
            and rx[0]['result']['process_id']==ready['pid'] and rx[-1]['result']['closed'] is True,
            'actual_same_owned_native_start_eof_or_close_changed')
    layer_file=pin(root/'preflight/fixture/SCENE_LAYERS.json')
    layers=read(layer_file['path'])
    proof_file=pin(scope/'SCOPES.json')
    proof=read(proof_file['path'])
    require(set(layers)==set(PRIMARY) and [r['scenario'] for r in proof['scenarios']]==list(PRIMARY)
            and proof['actual_switch_count']==len(PRIMARY)
            and proof['same_scope_comparison_ignores']==['capture_state','revision']
            and proof['restore_same_geometry_identities_display'],'native_scope_sequence_or_compare_policy_changed')
    stored={}
    frames=[]
    switches=[]
    next_id=2
    last_ns=0
    captures={}

    def capture(before,role):
        nonlocal next_id
        j=next_id-1
        require(tx[j]['command']=='capture','expected_stock_native_capture/'+role)
        frames.append({'command_id':next_id,'role':role,
                       **previous.decoded_capture(rx[j]['result'],stored,before)})
        next_id+=1

    def capture_receipt(receipt,path,scenario,role):
        nonlocal last_ns
        value=read(path)
        require(receipt['path']==pin(path) and receipt['command_id']==next_id
                and last_ns<=receipt['started_ns']<=receipt['closed_ns']
                and receipt['capture_state']==value['capture_state'] and receipt['revision']==value['revision']
                and receipt['display']==value['display_snapshot']['view_layer']
                and receipt['display']['name']==layers[scenario][1],
                'native_bound_scope_bracket_record_changed/'+scenario+'/'+role)
        last_ns=receipt['closed_ns']
        capture(value,scenario+'/'+role)
        return value

    def switch(path,prior,current):
        nonlocal next_id,last_ns
        receipt=read(path)
        req=tx[next_id-1]
        ans=rx[next_id-1]['result']
        require(receipt['command_id']==next_id and req['command']=='harness_select_fixture_scope'
                and req['params']=={'scenario':current}
                and ans==receipt['held_native_receipt'] and ans['scenario']==current
                and ans['before']==layers[prior] and ans['after']==layers[current] and ans['native_pid']==ready['pid']
                and last_ns<=receipt['sent_ns']<=ans['started_ns']<=ans['closed_ns']<=receipt['received_ns'],
                'typed_native_scope_change_was_not_actual_same_owned_process')
        last_ns=receipt['received_ns']
        switches.append({'command_id':next_id,'before':prior,'after':current,
                         'actual_roundtrip_ns':receipt['received_ns']-receipt['sent_ns'],
                         'actual_blender_switch_ns':ans['closed_ns']-ans['started_ns'],'receipt':pin(path)})
        next_id+=1

    active=DEFAULT
    for scenario,bracket in zip(PRIMARY,proof['scenarios'],strict=True):
        scope_dir=scope/'scenarios'/scenario
        require(read(scope_dir/'BRACKET.json')==bracket and bracket['same_geometry_identities_display'],
                'native_full_scene_before_after_bracket_not_retained')
        if scenario!=active:
            switch(scope_dir/'SWITCH.json',active,scenario)
        active=scenario
        scope_cap=capture_receipt(bracket['before'],scope_dir/'before.json',scenario,'before')
        captures[scenario]=scope_cap
        if scenario==DEFAULT:
            require(scope_cap==initial,'wrong_default_scope_on_initial_ready')
        for request in (row['label'] for row in corpus if case_key(row['label'])==scenario):
            work=read(scope/'cases'/request/'WORK.json')
            require(last_ns<=work['service_started_ns']<=work['service_returned_ns'] and work['completion_error'] is None,
                    'public_actual_source_read_outside_current_native_scope_bracket')
            capture(scope_cap,request+'/public_service_host_read')
            last_ns=work['service_returned_ns']
        after=capture_receipt(bracket['after'],scope_dir/'after.json',scenario,'after')
        require(previous.source_contents(scope_cap)==previous.source_contents(after),'real_scope_geometry_or_display_edited')
    switch(scope/'RESTORE.json',active,DEFAULT)
    restored=capture_receipt(proof['restore'],scope/'scenarios'/DEFAULT/'restore.json',DEFAULT,'restore')
    require(restored==post and previous.source_contents(initial)==previous.source_contents(post)
            and next_id==len(tx) and len(switches)==len(PRIMARY) and len(frames)==2*len(PRIMARY)+len(ORDER)+1,
            'actual_default_restore_or_native_public_capture_inventory_changed')
    return captures,{'transport':'owned Blender subprocess stdin/stdout','native_request_response_pairs':len(tx),
                     'scoped_actual_stock_capture_pairs':frames,'typed_private_native_switches':switches,
                     'raw':raw,'scopes':proof_file,'fixture_scope_names':layer_file,'normal_shutdown_ack':True}


def offline(root,arms):
    fixture,truth,corpus,native,archive=inputs(root)
    sealed=pin(root/'preflight/allocation_calibration/CAPTURE.json')
    result={}
    for arm in arms:
        d=root/'preflight'/OFFLINE/arm
        cap=pin(d/'CAPTURE.json')
        whole=read(cap['path'])
        require(cap['sha256']==sealed['sha256'] and whole['default_scenario']==DEFAULT
                and set(whole['scenarios'])==set(PRIMARY),'software_capture_not_fixed_native_reopened_scene_mapping')
        receipt,close=(read(d/f) for f in ('RESULT.json','CHILD_CLOSE.json'))
        expected=[case_key(l) for l in ORDER]
        require(receipt['closed_process_exit']==receipt['formal_Blender']==receipt['model_calls']==0
                and close['passed'] and close['source_host_closed'] and receipt['source_host_closed']
                and close['host_reads']==receipt['host_reads']==len(ORDER)
                and close['expected_scenarios']==close['actual_read_scenarios']==expected
                and receipt['expected_scenarios']==receipt['actual_read_scenarios']==expected
                and tuple(e['label'] for e in close['events'])==ORDER
                and all(all(receipt['cases'][e['label']][k]==v for k,v in e.items()) for e in close['events'])
                and receipt['public_envelopes']==len(ORDER)+2 and receipt['capture_sha256']==cap['sha256'],
                'actual_public_software_closed_with_wrong_source_order_count_or_work')
        start=d/'STARTUP'
        init,tools=(read(start/q) for q in ('initialize_RX.bin','tools_list_RX.bin'))
        meta=init['result']['_meta']['human_eye']
        require(arm=='B' or meta['source_kind']=='installed_distribution' and meta['source_sha256']==A_RUNTIME,
                'software_A_did_not_use_exact_fixed_installed_source')
        cases,originals,scopes={},{},{}
        for label in PRIMARY:
            scopes.update(previous.live_source(whole['scenarios'][label],native['scenarios'][label],truth,archive,label))
        for req in corpus:
            label=req['label']
            key=case_key(label)
            q=d/label
            packet=read(q/'CAPTURE.json')
            t,r,p=(read(q/name) for name in ('TX.bin','RX.bin','PRODUCER.json'))
            row=receipt['cases'][label]
            require(packet==whole['scenarios'][key] and row['source_scenario']==key and row['source_reads']==[key]
                    and row['source_sha256']==pin(q/'CAPTURE.json')['sha256'] and t['params']['arguments']==req['arguments'],
                    'current_raw_public_observation_preflight_wrong_data_scope')
            cases[label]=previous.grade_case_entry(arm,label,d,t,r,p,packet,row['elapsed_ns'],truth,
                                                  scopes,cases,row['actual_rasters'])
            if row['actual_rasters']:
                require([x['view'] for x in row['raster_events']]==[f['view'] for f in cases[label]['constructed_frames']],
                       'actual_qualification_case_software_and_producer_frame_trace_differ')
            originals[label]={name:pin(q/name) for name in ('TX.bin','RX.bin','PRODUCER.json','CAPTURE.json')}
            require(originals[label]['TX.bin']['bytes']==row['request_bytes']
                    and originals[label]['RX.bin']['bytes']==row['response_bytes'],'actual_closed_software_byte_inventory_changed')
        require(sum(v['actual_rasters'] for v in cases.values())==RASTERS,'closed_software_actual_raster_denominator_changed')
        result[arm]={'current_software_closed':pin(d/'RESULT.json'),'current_seven_scene_capture':cap,'case_originals':originals,
                     'formal_case_results':cases,'actual_software_runtime':meta,'tool_directory_sha256':old.fingerprint(tools['result']['tools'])}
    if arms=='AB':
        loc.compare({**result['A'],'cases':result['A']['formal_case_results']},
                    {**result['B'],'cases':result['B']['formal_case_results']})
    return {'passed':True,'scope':'actual stdio and original current software renders with prebound scope captures',
            'fixture':fixture,'arms':result,'offline_actual_rasters':RASTERS*len(arms),'models':0,'formal_Blender':0,
            'audit_script':pin(__file__),'oracle':pin(policy.__file__),'prior_grade':pin(previous.__file__)}


def software(root,gate,arms,field):
    item=pin(root/'preflight'/('OFFLINE_FULL_CASE_QUALIFICATION_'+arms+'.json'))
    q=read(item['path'])
    require(item==gate[field] and item in gate['inputs'] and q['passed']
            and q['audit_script']==pin(__file__) and q['oracle']==pin(policy.__file__)
            and set(q['arms'])==set(arms) and q['offline_actual_rasters']==RASTERS*len(arms)
            and q['models']==q['formal_Blender']==0,'actual_shared_full_case_software_grader_did_not_gate_current_native_slot')
    return item


def history_control(gate,a_sha,b_sha):
    control=gate['regression']
    r=read(control['path'])
    require(control==pin(control['path']) and r['passed'] and r['Blender']==r['models']==0
            and r['arms']=={'A':a_sha,'B':b_sha} and r['processes']==96
            and len(r['cases'])==48 and set(r['assessment'])==set(r['cases']),
            'previous_48_case_paired_installed_result_or_actual_runtime_identity_changed')
    groups={'lost_success':[],'recovered':[],'false_positive':[],'new_tool_error':[]}
    for name,values in r['cases'].items():
        a,b=(values[k] for k in ('A','B'))
        require(a['group']==b['group'] and a['capture_sha256']==b['capture_sha256']
                and a['visible_truth']==b['visible_truth'] and a['status']==a['baseline_expected_status']
                and all(0<=f['actual_rasters']<=f['raster_attempts']<=2 for f in (a,b)),
                'historical_before_after_capture_or_nearest_scope_denominator_changed/'+name)
        conditions={'lost_success':a['status']=='complete' and b['status']!='complete',
                    'recovered':a['status']!='complete' and b['status']=='complete' and b['visible_truth'],
                    'false_positive':b['status']=='complete' and not b['visible_truth'],
                    'new_tool_error':a['status']!='error' and b['status']=='error'}
        for key,value in conditions.items():
            if value:
                groups[key].append(name)
        require(all(r['assessment'][name][k]==bool(v) for k,v in conditions.items()),
                'historical_baseline_and_candidate_quality_assessment_changed/'+name)
    require(all(sorted(v)==r[k] for k,v in groups.items()),'historical_quality_failed_or_unreported_in_summary')
    return {'actual_previous_paired_receipt':control,'denominators':r['denominators'],
            **{k:sorted(v) for k,v in groups.items()}}


def run(root,phase):
    fixture,truth,corpus,native,archive=inputs(root)
    p=root/'preflight'
    baseline_pin=pin(p/'FROZEN_BASELINE.json')
    baseline=read(baseline_pin['path'])
    limits={'actual_rasters_per_request':2,'minimum_target_pixels':16,'formal_Blender':2,'model_calls':0,
            'additional_points':64,'batch_points':8}
    calibration=pin(p/'GRADER_CALIBRATION_FINAL.json')
    require(baseline['fixture']==fixture and baseline['batch']==BATCH and baseline['limits']==limits
            and all(u in baseline['inputs'] for u in (pin(__file__),pin(policy.__file__),calibration,
                                                       pin(p/'fixture/SCENE_LAYERS.json')))
            and read(calibration['path'])['passed'],'wrong_frozen_same_input_native_fixture_corpus_or_actual_guide')
    software(root,baseline,'A','software_qualification')
    software(root,baseline,'AB','candidate_qualification')
    candidate_source=read(baseline['candidate_installation']['path'])['source_sha256']
    history=history_control(baseline,A_RUNTIME,candidate_source)
    if phase=='A':
        result=previous.arm_audit(root,'A',fixture,truth,corpus,native,archive)
    else:
        gate=read(p/'FROZEN_CANDIDATE.json')
        require(gate['baseline_freeze']==baseline_pin and gate['fixture']==fixture and gate['limits']==limits
                and gate['regression']==baseline['regression'],'candidate_changed_after_authentic_native_baseline')
        software(root,gate,'AB','software_qualification')
        a_pin=gate['baseline_audit']
        a=read(a_pin['path'])
        require(a_pin==pin(a_pin['path']) and a['passed'] and a['arm']=='A' and a['fixture']==fixture
                and a['audit_script']==pin(__file__) and a['oracle']==pin(policy.__file__)
                and all(pin(a[k]['path'])==a[k] for k in ('wire','closed','output')),
                'actual_earlier_closed_native_scope_or_original_grade_changed')
        b=previous.arm_audit(root,'B',fixture,truth,corpus,native,archive)
        require(b['runtime_source_sha256']==candidate_source,'actual_final_native_candidate_was_a_different_install')
        compared=loc.compare(a,b)
        found={label:(a['cases'][label]['first_valid_frame'] is not None,b['cases'][label]['first_valid_frame'] is not None)
               for label in PRIMARY}
        result={'passed':True,'arms':{'A':a,'B':b},'cross_arm':compared,'formal_Blender':2,'model_calls':0,
                'true_native_recoveries':sorted(label for label,(x,y) in found.items() if not x and y),
                'true_native_losses':sorted(label for label,(x,y) in found.items() if x and not y),
                'scope_qualified_pairs':found}
    result.update(fixture=fixture,prior_grade=pin(previous.__file__),prior_depth_oracle=pin(geometry.__file__),
                  audit_script=pin(__file__),oracle=pin(policy.__file__),frozen_calibration=calibration,
                  actual_48_case_history=history,expected_rasters_per_arm=RASTERS)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda s:Path(s).resolve(strict=True))
    parser.add_argument('phase',choices=('calibrate','offline-A','offline-AB','A','AB'))
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    bind(args.root)
    try:
        result=(calibrate(args.root) if args.phase=='calibrate' else
                offline(args.root,args.phase.removeprefix('offline-')) if args.phase.startswith('offline-') else
                run(args.root,args.phase))
    except (KeyError,TypeError,ValueError,OSError,StopIteration,IndexError,NameError) as err:
        result={'passed':False,'phase':args.phase,'error':f'{type(err).__name__}: {err}'}
    with args.output.open('x',encoding='utf-8',newline='\n') as stream:
        json.dump(result,stream,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False)
        stream.write('\n')
    print(json.dumps(pin(args.output)))
    if not result['passed']:
        print(result['error'])
        raise SystemExit(1)


if __name__=='__main__':
    main()
