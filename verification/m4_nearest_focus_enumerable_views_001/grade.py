"""Grade actual native frames and enumerable camera scheduling from current source evidence."""

import argparse
from fractions import Fraction as F
import importlib.util
import json
from pathlib import Path

import numpy as np

BATCH='M4-NEAREST-FOCUS-ENUMERABLE-VIEWS-001'
PLAN='99e87f7708ddfac38795189ce9cde819ed0d442ce5820656f34ccc58ed7c8e94'
PREVIOUS='M4-NEAREST-FOCUS-CAMERA-ALLOCATION-001'
PREVIOUS_GRADE='ffbc704947e8d143dc05464cfab0ccf2bf3c0b6134b1f26e3468405d592d3a59'
PREVIOUS_ORACLE='bab212c9da8db58ac1d9e82791813500f1ae2b13a79d84bac951e8d2a2ad033f'
A_COMMIT='1b33f5b88c16c364413ba63258f3f46e50a52b1b'
A_RUNTIME='7fe13cca97682e21719a008debde02b5b30e321d7c8a444592e907ccf10c70f7'
A_WHEEL='34f64d476d965a4b1e6289cb7e3d85f5df433fa09f8a9a3d480a131a631ee8a0'
DEFAULT='a06'
CHANNEL=(DEFAULT,'t18','t13','t09','a12','THRESHOLD','ENUMERABLE_BLOCKED')
PRIMARY=(*CHANNEL,'VISIBLE','SEALED')
ORDER=(DEFAULT,DEFAULT+'_WARM',DEFAULT+'_NO_IMAGE',*PRIMARY[1:])
NEGATIVE=('THRESHOLD','ENUMERABLE_BLOCKED')
LAYERS=dict(zip(CHANNEL,(17,18,17,18,18,17,17),strict=True))
AREA=dict.fromkeys(CHANNEL,F(49,1024))
AREA.update(dict.fromkeys(('t18','t09','a12'),F(100489,1044480)))
COUNTS=dict(zip(CHANNEL,(17,99,16,39,32,15,9),strict=True))
RASTERS=17
SOFTWARE='enumerable_views_product_controls/owned_call_replay'

SOURCE={
    'a06':('M4-NEAREST-FOCUS-FOREGROUND-FEEDBACK-001','review/admin/holdout_inputs/a06.json',
           '128d92f39e73dddb91e3248c06faaefe287739d83f2a27f3c75e40d5494f2dd8'),
    't18':(PREVIOUS,'preflight/fixture/sealed_holdout/t18.json',
           '2fe83e9ccff4c243f9ef8f5a7268f955709dc1cede702f311e52f546ac53871a'),
    't13':(PREVIOUS,'preflight/fixture/sealed_holdout/t13.json',
           'b555a2e121e8d5cec6212ead945d4561721f650e3a16e230277d08eed2508ce8'),
    't09':(PREVIOUS,'preflight/fixture/sealed_holdout/t09.json',
           '48a9b7d4df2b18aee1394ab3719857b19b371e9b6aafb6dc33eb4188e0193f42'),
    'a12':(PREVIOUS,'preflight/fixture/sealed_holdout/a12.json',
           '301ccc331f958c80ddebe8e64bbb89d2f7f14a4299d3b88f30c8825e70e963b9'),
    'THRESHOLD':(PREVIOUS,'preflight/fixture/sealed_holdout/THRESHOLD.json',
           '70c31d2abd5df69c06568facecaf3ad982d74a998c58c2fc97c4ccb1b4c8bcd6'),
}


def module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def bind(root):
    global last,earlier,old,base,loc,thin,pixel,front,geometry,policy,pin,read,require,previous_source
    p=root.parent/PREVIOUS
    g=p/'postflight/frozen_sources/verification/m4_nearest_focus_camera_allocation_001/grade.py'
    last=module(g,'frozen_previous_camera_allocation_grade')
    last.bind(p)
    earlier=last.previous
    old,base,loc,thin,pixel,front,geometry=(last.old,last.base,last.loc,last.thin,last.pixel,last.front,last.geometry)
    pin,read,require=last.pin,last.read,last.require
    require(pin(g)['sha256']==PREVIOUS_GRADE and pin(last.policy.__file__)['sha256']==PREVIOUS_ORACLE,
            'prior_sealed_camera_grading_or_closed_raster_oracle_changed')
    policy=module(Path(__file__).with_name('enumerable_oracle.py'),'current_enumerable_camera_audit')
    last.DEFAULT,last.CHANNEL,last.PRIMARY,last.ORDER=DEFAULT,CHANNEL,PRIMARY,ORDER
    last.RASTERS=RASTERS
    earlier.CHANNEL,earlier.PRIMARY,earlier.ORDER,earlier.RASTERS=CHANNEL,PRIMARY,ORDER,RASTERS
    earlier.A_COMMIT,earlier.A_RUNTIME,earlier.A_WHEEL=A_COMMIT,A_RUNTIME,A_WHEEL
    earlier.AREA,earlier.LAYERS=AREA,LAYERS
    loc.CHANNEL,loc.PRIMARY,loc.NEGATIVE,loc.ORDER,loc.AREA,loc.RINGS=CHANNEL,PRIMARY,NEGATIVE,ORDER,AREA,LAYERS
    base.NEGATIVE=NEGATIVE
    last.policy.replay=allocation
    earlier.verify_trial=verify_trial
    previous_source=earlier.live_source
    earlier.live_source=live_source


def allocation(arm,feedback,local,eligible,front,geometry):
    return policy.replay(arm,feedback,local,eligible,front,geometry,last.policy.spread_out)


def target_lattice(capture,source,pose):
    shape=pixel.support(source['source_corners'],source['sections'],pose)
    trials=front.intervals(shape,pixel,pose['size_px'])
    display=thin.side_map(capture)
    scene=pixel.triangles(capture,pose,display)
    target=(source['oid'],0)
    geometric=set()
    for rc in trials:
        winner,_=pixel.nearest(pixel.pixel_center(*rc),scene)
        if winner and winner[1:3]==target:
            geometric.add(rc)
    return geometric


def verify_trial(arm,label,producer,capture,source,case):
    result=last.verify_trial(arm,label,producer,capture,source,case)
    if label=='ENUMERABLE_BLOCKED':
        pose=case['probe']['rectangular_stage']['localized_probe']['uniform_poses']
        numeric_counts={name:len(target_lattice(capture,source,p)) for name,p in pose.items()}
        required=dict(zip(pose,(9,15,9),strict=True))
        require(numeric_counts==required and max(numeric_counts.values())==15
                and result['actual_scheduling']['selected_camera'] is None and case['status']=='unknown',
                'enumerable_frontier_control_changed_actual_subthreshold_source_evidence')
        if arm=='B':
            first=next(row for row in result['actual_scheduling']['actual_decisions']
                       if row['allocation']['reason']=='enumerable_view')
            before=next(row for row in first['allocation']['candidates'] if row['candidate']==first['selected_camera'])
            require(before['pending_centres']==17 and before['hits']==0 and before['excluded_centres']==430
                    and first['true_hits_this_camera']==4,'having_few_remaining_centres_did_not_exercise_declared_trap')
            result['enumerable_control_first_exploration']=first
        result['exact_actual_target_pixels_by_all_proposed_cameras']=numeric_counts
    return result


def inputs(root):
    d=root/'preflight/fixture'
    files={'blend':'main.blend','asset_binding':'ASSET_BINDING.json','truth':'TRUTH.json','requests':'REQUESTS.json',
           'source':'CURRENT_SOURCE.json'}
    fixture={k:pin(d/v) for k,v in files.items()}
    truth,corpus,native=(read(fixture[k]['path']) for k in ('truth','requests','source'))
    require(root.name==BATCH and pin(root/'preflight/ADMIN_PLAN.md')['sha256']==PLAN
            and truth['asset_sha256']==fixture['blend']['sha256'] and tuple(i['label'] for i in corpus)==ORDER
            and native['default_scenario']==DEFAULT and set(native['scenarios'])==set(PRIMARY),
            'actual_formal_fixture_or_case_order_differs_from_frozen_task')
    old_source={}
    for key,(run,path,sha) in SOURCE.items():
        rec=pin(root.parent/run/path)
        require(rec['sha256']==sha,'old_independent_ordered_capture_for_this_case_changed/'+key)
        old_source[key]={'pin':rec,'original':read(rec['path'])}
    trap='ENUMERABLE_BLOCKED'
    blocked=truth['cases'][trap]['sealed_source']
    original=old_source['a06']
    design=pin(d/'BLOCKER_SCREEN.json')
    asset_ref=read(fixture['asset_binding']['path'])['blocker_geometry']
    require(Path(blocked['path']).resolve(strict=True)==Path(original['pin']['path'])
            and all(blocked[k]==original['pin'][k] for k in ('bytes','sha256'))
            and Path(asset_ref['path']).resolve(strict=True)==Path(design['path'])
            and all(asset_ref[k]==design[k] for k in ('bytes','sha256')),
            'current_frozen_control_does_not_derive_from_authenticated_a06_plus_authored_screen')
    old_source[trap]={**original,'screen_receipt':design}
    return fixture,truth,corpus,native,old_source


def live_source(capture,native,truth,archive,label):
    confirmed=previous_source(capture,native,truth,archive,label)
    if label=='ENUMERABLE_BLOCKED':
        ref=archive[label]['screen_receipt']
        evidence=read(ref['path'])
        case=truth['cases'][label]
        design=case['authored_screen']
        oid,cap=old.named(capture,design['mesh_name'])
        item,=[obj for obj in native['objects'] if obj['name']==design['mesh_name']]
        f32=[[thin.float32(v) for v in p] for p in design['vertices']]
        require(design==evidence['design'] and item['evaluated']==evidence['actual_reopened_mesh']
                and item['evaluated']['vertices_local_m']==cap['vertices']==f32
                and cap['faces']==design['triangles'] and thin.side_map(capture)[cap['object_id']]
                and all(F(p[2])==F(design['plane_z_m_exact']) for p in f32),
                'actual_evaluated_independent_insulator_geometry_or_visibility_not_frozen')
        confirmed[label]['new_screen_source']=ref
        confirmed[label]['new_screen_object_index']=oid
    return confirmed


def older_a06(root):
    d=root.parent/PREVIOUS/'preflight/installed_regression/a06'
    observations={}
    for arm in 'AB':
        scope=d/arm
        capture=read(scope/'CAPTURE.json')
        receipt=read(scope/'WORK.json')
        p,=receipt['producer']
        require(receipt['closed']==['stdio_eof'] and read(scope/'PROCESS.json')['exit']==0,
                'previous_a06_archive_regression_actual_cold_process_not_closed')
        data=[json.loads(line) for line in (scope/'RX.bin').read_bytes().splitlines()]
        require(len(data)==2 and data[0]['id']==1 and data[1]['id']==2,'previous_a06_raw_public_wire_changed')
        body,images=old.public_payload(data[1])
        oid,near=base.audit_nearest(capture,p,body,'Piece','Reference',0)
        sample=body['facts']['focus']['sample']
        f=[old.audit_frame(scope,row,capture,p,oid,0,sample.get('sampled_pixel')
                           if row['frame_identity']==sample['frame_identity'] else None) for row in p['constructed_frames']]
        require(len(images)==1 and any(row['frame_identity']==sample['frame_identity']
                                      and Path(row['PNG']['path']).read_bytes()==images[0] for row in f),
                'previous_a06_report_lacks_actual_matching_delivered_original_image')
        counters=p['stages']['focus_view_direction_selection']['rectangular_channel']['localized_probe']
        observations[arm]={'capture':pin(scope/'CAPTURE.json'),'actual_rx':pin(scope/'RX.bin'),'last_frames':f,'nearest':near,
                           'actual_samples':counters['samples_checked'],'final_hits':{n:v['hits'] for n,v in counters['candidates'].items()},
                           'original_batch_order':counters['foreground_feedback']['batches']}
    require([[q['winning_source_pixels'] for q in v['last_frames']] for v in observations.values()]==[[0,17],[0,0]]
            and observations['A']['capture']['sha256']==observations['B']['capture']['sha256'],
            'previous_a06_actual_secondary_evidence_tradeoff_not_reproduced')
    return observations


def fixed_camera_guide(root,case,capture,source,ledger,*,view=None):
    from PIL import Image
    d=root/'preflight/enumerable_calibration' if view is None else root/'preflight/blocked_all_probe_views'
    ref=pin(d/(view or case)/'FRAME.json')
    item=read(ref['path'])
    row=ledger['cases'][case] if view is None else ledger['raster_controls'][view]
    require(ref==row['frame_record'],'guide_case_transaction_mismatch')
    f=item['frame']
    pose=f['pose']
    direction,view_matrix,projection=old.verify_pose(f)
    png,arrays=(pin(f[k]) for k in ('image_path','arrays_path'))
    require(png['sha256']==f['image_sha256'] and arrays['sha256']==f['arrays_sha256']
            and (item['work']['raster_attempts']==item['work']['raster_completed']==1 if view is None
                 else item['PNG']==png and item['NPZ']==arrays),
            'fixed_camera_not_actual_isolated_original_raster')
    oid=source['oid']
    shape=pixel.support(source['source_corners'],source['sections'],pose)
    trials=front.intervals(shape,pixel,pose['size_px'])
    display=thin.side_map(capture)
    scene=pixel.triangles(capture,pose,display)
    geometric=set()
    for rc in trials:
        winner,_=pixel.nearest(pixel.pixel_center(*rc),scene)
        if winner and winner[1:3]==(oid,0):
            geometric.add(rc)
    borderline=[]
    trace=None
    with np.load(arrays['path'],allow_pickle=False) as a,Image.open(png['path']) as rgba:
        mask=(a['owners']==oid)&(a['triangle_ids']==a['face_patch_offsets'][oid])&np.isfinite(a['depth'])&(a['depth']>0)
        captured=set(zip(*np.nonzero(mask),strict=True))
        require(np.array_equal(a['color'],np.asarray(rgba)) and len(captured)==row['confirmed_source_pixels'],
                'actual_fixed_camera_pixels_differ_from_current_original_frame_png_or_source')
        for row,column in sorted(captured^geometric):
            i,j=int(a['owners'][row,column]),int(a['triangle_ids'][row,column])
            require(i>=0,'unexplained_binary64_current_guide_projected_source_edge')
            source_id=(i,j-int(a['face_patch_offsets'][i]))
            borderline.append(last.prove_near_edge(capture,pose,display,(row,column),source_id,float(a['depth'][row,column])))
        expected=COUNTS[case] if view is None else dict(zip(ledger['raster_controls'],(9,15,9),strict=True))[view]
        require((len(captured)<16 if case in NEGATIVE else len(captured)>=16),
                'nominal_current_independent_camera_no_longer_supports_expected_fixture_quality_class/'+case)
        mark=item['sample'].get('sampled_pixel')
        if captured:
            require(mark and mark['source_triangle_index']==0 and (mark['row'],mark['column']) in captured,
                    'fixed_camera_returned_anchor_not_current_exact_source')
            point=old.pixel_points(np.array([mark['row']]),np.array([mark['column']]),a['depth'],view_matrix,projection)[0]
            trace=base.ray_unblocked(old.rational_point(point),old.rational_point(direction),
                                     source['sections'],capture,oid,0)
    current={'NPZ':arrays,'winning_source_pixels':len(captured)}
    return {'current_software_guide':ref,'same_frame_original_PNG':png,'same_frame_depth_sourced_NPZ':arrays,
            'known_old_calibration_pixels':expected,'current_calibration_pixels':len(captured),
            'current_minus_reference_pixels':len(captured)-expected,
            'sampled_original_target_points':sorted(captured),'exact_pixel_vs_raster_boundary_reconciliations':borderline,
            'actual_projective_witness_ray':trace,'source_rgb_edges':base.pixel_tiers(f,current,capture,oid),
            'connected_source_regions':geometry.pixel_regions(current,oid)}


def calibrate(root):
    fixture,truth,_,native,archived=inputs(root)
    dir=root/'preflight/enumerable_calibration'
    cap=pin(dir/'CAPTURE.json')
    stable=read(cap['path'])
    guide=read(dir/'RESULT.json')
    require(stable['default_scenario']==DEFAULT and set(stable['scenarios'])==set(PRIMARY)
            and guide['passed'] and guide['Blender']==guide['models']==0 and guide['capture']==cap
            and guide['runtime_sources']==A_RUNTIME and guide['actual_calibration_rasters']==len(CHANNEL),
            'fixed_current_independent_camera_calibration_runtime_or_scope_changed')
    source={}
    for case in PRIMARY:
        source.update(earlier.live_source(stable['scenarios'][case],native['scenarios'][case],truth,archived,case))
    by_case={key:fixed_camera_guide(root,key,stable['scenarios'][key],source[key],guide) for key in CHANNEL}
    trap='ENUMERABLE_BLOCKED'
    views=root/'preflight/blocked_all_probe_views/RESULT.json'
    proof=read(views)
    require(proof['passed'] and proof['same_actual_A_and_B_poses'] and proof['actual_calibration_rasters']==3
            and proof['Blender']==proof['models']==0 and pin(proof['capture']['path'])==proof['capture'],
            'all_negative_candidate_camera_controls_missing_real_measurements')
    others=read(proof['capture']['path'])['scenarios'][trap]
    live=stable['scenarios'][trap]
    require(others['meshes']==live['meshes'] and thin.side_map(others)==thin.side_map(live),
            'photos_of_all_candidate_angles_not_evaluated_same_exact_current_panel_geometry')
    rebounded={view:fixed_camera_guide(root,trap,live,source[trap],proof,view=view)
               for view in proof['raster_controls']}
    require([output['current_calibration_pixels'] for output in rebounded.values()]==[9,15,9],
            'specific_enumerable_trap_reference_no_longer_has_three_fully_measured_subthreshold_cameras')
    references=older_a06(root)
    history=pin(root.parent/PREVIOUS/'postflight/FORMAL_AUDIT.json')
    retained=read(history['path'])
    require(history['sha256']=='2f70cdfd1951baed6d539845c08e803aadd434cf4297c6a78ed127361da08a4b'
            and retained['passed'] and retained['arms']['B']['cases']['t18']['delivered']['winning_source_pixels']==99,
            'previous_formal_t18_original_positive_raster_missing')
    return {'passed':True,'formal_Blender':0,'models':0,'actual_guide_rasters':len(CHANNEL),'fixture':fixture,
            'bound_actual_software_guide_receipt':pin(dir/'RESULT.json'),'bound_scope_capture':cap,
            'current_guide':by_case,'blocked_all_retained_cameras_receipt':pin(views),'blocked_all_retained_cameras':rebounded,
            'current_geometry':loc.describe_geometry(source),'older_a06_true_two_arm':references,
            'earlier_true_t18':history,'audit_script':pin(__file__),'oracle':pin(policy.__file__),
            'prior_grade':pin(last.__file__),'prior_numeric_and_address_oracle':pin(last.policy.__file__)}


def compare(a,b):
    effect=loc.compare(a,b)
    for label in CHANNEL:
        left,right=(arm['cases'][label]['probe']['rectangular_stage']['localized_probe'] for arm in (a,b))
        require(left['uniform_poses']==right['uniform_poses'] and left['uniform_votes']==right['uniform_votes']
                and set(left['candidates'])==set(right['candidates']),
                'camera_allocation_only_comparison_changed_original_supported_cameras/'+label)
        counts={}
        for name,x in left['candidates'].items():
            y=right['candidates'][name]
            require(x['eligible_pixel_centres']==y['eligible_pixel_centres'] and x['samples'][:8]==y['samples'][:8],
                    'allocation_shift_altered_initial_same_view_sample_positions_depth_or_original_source/'+label)
            counts[name]=len(x['samples'][:8])
        effect[label]['same_original_first_batch_by_camera']=counts
    return effect


def offline(root,arms):
    fixture,truth,corpus,native,archive=inputs(root)
    sealed=pin(root/'preflight/enumerable_calibration/CAPTURE.json')
    report={}
    for arm in arms:
        d=root/'preflight'/SOFTWARE/arm
        cap=pin(d/'CAPTURE.json')
        captured=read(cap['path'])
        fixture_scopes=captured['scenarios']
        require(cap['sha256']==sealed['sha256'] and captured['default_scenario']==DEFAULT
                and set(fixture_scopes)==set(PRIMARY),'actual_closed_software_wrong_original_scope_capture')
        receipt,close=(read(d/f) for f in ('RESULT.json','CHILD_CLOSE.json'))
        scopes=[last.case_key(l) for l in ORDER]
        require(receipt['closed_process_exit']==receipt['formal_Blender']==receipt['model_calls']==0
                and close['passed'] and close['source_host_closed'] and receipt['source_host_closed']
                and close['host_reads']==receipt['host_reads']==len(ORDER)
                and close['expected_scenarios']==close['actual_read_scenarios']==scopes
                and receipt['expected_scenarios']==receipt['actual_read_scenarios']==scopes
                and tuple(e['label'] for e in close['events'])==ORDER
                and all(all(receipt['cases'][e['label']][k]==v for k,v in e.items()) for e in close['events'])
                and receipt['public_envelopes']==len(ORDER)+2 and receipt['capture_sha256']==cap['sha256'],
                'actual_software_close_scope_sequence_or_public_inventory_changed')
        init,tools=(read(d/'STARTUP'/n) for n in ('initialize_RX.bin','tools_list_RX.bin'))
        h=init['result']['_meta']['human_eye']
        require(h['source_kind']=='installed_distribution' and (arm!='A' or h['source_sha256']==A_RUNTIME),
                'offline_capture_was_not_actual_frozen_installed_runtime')
        cases={}
        originals={}
        proof={}
        for label in PRIMARY:
            proof.update(earlier.live_source(fixture_scopes[label],native['scenarios'][label],truth,archive,label))
        for req in corpus:
            label=req['label']
            key=last.case_key(label)
            q=d/label
            capture=read(q/'CAPTURE.json')
            t,r,p=(read(q/name) for name in ('TX.bin','RX.bin','PRODUCER.json'))
            row=receipt['cases'][label]
            require(capture==fixture_scopes[key] and row['source_scenario']==key and row['source_reads']==[key]
                    and row['source_sha256']==pin(q/'CAPTURE.json')['sha256'] and t['params']['arguments']==req['arguments'],
                    'public_qualification_input_received_wrong_native_geometry_or_nonblind_parameters')
            cases[label]=last.grade_case_entry(arm,label,d,t,r,p,capture,row['elapsed_ns'],truth,
                                               proof,cases,row['actual_rasters'])
            if row['actual_rasters']:
                require([r['view'] for r in row['raster_events']]==[f['view'] for f in cases[label]['constructed_frames']],
                        'case_frozen_software_raster_events_not_bound_to_same_response')
            originals[label]={name:pin(q/name) for name in ('TX.bin','RX.bin','PRODUCER.json','CAPTURE.json')}
            require(originals[label]['TX.bin']['bytes']==row['request_bytes']
                    and originals[label]['RX.bin']['bytes']==row['response_bytes'],
                    'actual_closed_case_software_byte_count_wrong')
        require(sum(v['actual_rasters'] for v in cases.values())==RASTERS,'offline_software_actual_raster_denominator_changed')
        report[arm]={'current_owned_software_closed':pin(d/'RESULT.json'),'captured_actual_fixture_scenarios':cap,
                     'case_originals':originals,'formal_case_results':cases,'actual_software_runtime':h,
                     'tool_directory_sha256':old.fingerprint(tools['result']['tools'])}
    if arms=='AB':
        compare({**report['A'],'cases':report['A']['formal_case_results']},
                {**report['B'],'cases':report['B']['formal_case_results']})
    return {'passed':True,'scope':'closed subprocess stdio using frozen per-case captures, software rasters separate from Blender',
            'fixture':fixture,'arms':report,'offline_actual_rasters':RASTERS*len(arms),'formal_Blender':0,'models':0,
            'audit_script':pin(__file__),'oracle':pin(policy.__file__),'prior_grade':pin(last.__file__)}


def software(root,gate,arms,field):
    candidate=pin(root/'preflight'/('OFFLINE_FULL_CASE_QUALIFICATION_'+arms+'.json'))
    r=read(candidate['path'])
    require(candidate==gate[field] and candidate in gate['inputs'] and r['passed']
            and r['audit_script']==pin(__file__) and r['oracle']==pin(policy.__file__)
            and set(r['arms'])==set(arms) and r['offline_actual_rasters']==RASTERS*len(arms)
            and r['formal_Blender']==r['models']==0,'actual_native_slots_did_not_share_valid_closed_case_rubric')


def check_history(gate,b_source):
    ref=gate['regression']
    data=read(ref['path'])
    require(pin(ref['path'])==ref and data['passed'] and data['arms']=={'A':A_RUNTIME,'B':b_source}
            and len(data['cases'])==64 and data['processes']==128 and data['Blender']==data['models']==0
            and set(data['assessment'])==set(data['cases'])==set(data['historical_references']),
            'actual_64_paired_installed_case_history_or_two_reference_union_changed')
    lost_union=[]
    union=0
    legacy=0
    for label,both in data['cases'].items():
        x,y=(both[k] for k in ('A','B'))
        older=data['historical_references'][label]
        grade=data['assessment'][label]
        must='complete' in (older['early_status'],older['direct_status'])
        if must:
            union+=1
        if older['legacy_24']:
            legacy+=1
        lost=must and y['status']!='complete'
        if lost:
            lost_union.append(label)
        require(x['capture_sha256']==y['capture_sha256'] and x['visible_truth']==y['visible_truth']
                and grade['must_preserve_historical_union']==must and grade['lost_historical_union']==lost,
                'historical_union_quality_did_not_use_same_source_or_actual_cases/'+label)
    require(union==51 and legacy==24 and sorted(lost_union)==data['lost_historical_union'],
            'previous_historical_reference_union_or_loss_denominator_changed')
    return {'closed_installed_history':ref,'distinct_two_reference_successes':union,'legacy_successes':legacy,
            'lost_historical_union':sorted(lost_union),'observed_history_denominators':data['denominators'],
            'old_vs_candidate_recovered':data['recovered'],'new_false_positive':data['false_positive'],
            'new_tool_error':data['new_tool_error']}


def formal(root,phase):
    fixture,truth,corpus,native,archive=inputs(root)
    p=root/'preflight'
    baseline_pin=pin(p/'FROZEN_BASELINE.json')
    baseline=read(baseline_pin['path'])
    limits={'actual_rasters_per_request':2,'minimum_target_pixels':16,'formal_Blender':2,'model_calls':0,
            'additional_points':64,'batch_points':8}
    calibration=pin(p/'GRADER_CALIBRATION_FINAL.json')
    require(baseline['fixture']==fixture and baseline['limits']==limits and baseline['batch']==BATCH
            and all(f in baseline['inputs'] for f in (pin(__file__),pin(policy.__file__),calibration,
                                                       pin(p/'fixture/SCENE_LAYERS.json')))
            and read(calibration['path'])['passed'],'native_gate_fixture_plan_parameters_or_actual_rubric_not_frozen')
    software(root,baseline,'A','software_qualification')
    software(root,baseline,'AB','candidate_qualification')
    installed=read(baseline['candidate_installation']['path'])['source_sha256']
    history=check_history(baseline,installed)
    if phase=='A':
        out=earlier.arm_audit(root,'A',fixture,truth,corpus,native,archive)
    else:
        gate=read(p/'FROZEN_CANDIDATE.json')
        require(gate['baseline_freeze']==baseline_pin and gate['fixture']==fixture
                and gate['limits']==limits and gate['regression']==baseline['regression'],
                'candidate_could_not_reuse_exact_same_native_fixture_and_history')
        software(root,gate,'AB','software_qualification')
        a_ref=gate['baseline_audit']
        a=read(a_ref['path'])
        require(a_ref==pin(a_ref['path']) and a['passed'] and a['arm']=='A' and a['fixture']==fixture
                and a['audit_script']==pin(__file__) and a['oracle']==pin(policy.__file__)
                and all(pin(a[k]['path'])==a[k] for k in ('wire','closed','output')),
                'earlier_actual_successful_scope_before_after_audit_or_native_bytes_changed')
        b=earlier.arm_audit(root,'B',fixture,truth,corpus,native,archive)
        require(b['runtime_source_sha256']==installed,'actual_B_different_from_frozen_installed_candidate')
        quality={l:tuple(arm['cases'][l]['first_valid_frame'] is not None for arm in (a,b)) for l in PRIMARY}
        out={'passed':True,'arms':{'A':a,'B':b},'cross_arm':compare(a,b),'formal_Blender':2,'model_calls':0,
             'actual_native_recoveries':sorted(k for k,(x,y) in quality.items() if not x and y),
             'actual_native_losses':sorted(k for k,(x,y) in quality.items() if x and not y),'native_successes':quality}
    out.update(fixture=fixture,audit_script=pin(__file__),oracle=pin(policy.__file__),prior_grade=pin(last.__file__),
               frozen_calibration=calibration,actual_union_history=history,expected_rasters_per_arm=RASTERS)
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=lambda v:Path(v).resolve(strict=True))
    p.add_argument('phase',choices=('calibrate','offline-A','offline-AB','A','AB'))
    p.add_argument('output',type=Path)
    args=p.parse_args()
    bind(args.root)
    try:
        results=(calibrate(args.root) if args.phase=='calibrate' else
                 offline(args.root,args.phase.removeprefix('offline-')) if args.phase.startswith('offline-') else
                 formal(args.root,args.phase))
    except (KeyError,TypeError,ValueError,OSError,StopIteration,IndexError,NameError) as exc:
        results={'passed':False,'phase':args.phase,'error':f'{type(exc).__name__}: {exc}'}
    with args.output.open('x',encoding='utf8',newline='\n') as f:
        json.dump(results,f,sort_keys=True,ensure_ascii=False,allow_nan=False,indent=2)
        f.write('\n')
    print(json.dumps(pin(args.output)))
    if not results['passed']:
        print(results['error'])
        raise SystemExit(1)


if __name__=='__main__':
    main()
