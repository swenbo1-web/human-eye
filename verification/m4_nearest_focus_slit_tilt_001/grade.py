"""Grade installed nearest-surface tilt from original Blender geometry and wire frames."""
import argparse
import importlib.util
import itertools
import json
import math
from pathlib import Path

import numpy as np

PREVIOUS = Path(__file__).resolve().parents[1] / 'm4_nearest_focus_occlusion_move_001' / 'grade.py'
PREVIOUS_SHA = 'e511e03f9dc784e438a1acab2bda4cf1385f9b57208ee4f68ebeef19444339ea'
spec = importlib.util.spec_from_file_location('original_occlusion_grade', PREVIOUS)
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)

pin, require, read = old.pin, old.require, old.read
require(pin(PREVIOUS)['sha256'] == PREVIOUS_SHA, 'previous_original_frame_grader_changed')

BATCH = 'M4-NEAREST-FOCUS-SLIT-TILT-001'
PLAN_SHA = '09afcae6c417caeeb5e3f722c9dc7b403fdd43692de745df4637d54715488ce8'
A_COMMIT = '120b1e62142902908fdf101ec9759922d6d1dd57'
A_RUNTIME = '0e74f50e52da02d7c980a371168661c15dd44316fa17d46b3423ec5297439f51'
SLITS = ('SLIT_NEAR_NORMAL', 'SLIT_NEAR_TANGENT')
PRIMARY = (*SLITS, 'VISIBLE', 'SEALED', 'LEGACY_45')
ORDER = (SLITS[0], SLITS[0]+'_WARM', SLITS[0]+'_NO_IMAGE', *PRIMARY[1:])
THRESHOLD = 16
ATOL = 2e-12
LEGACY_DIRECTIONS = ('NORMAL', *(f'SIDE_{i}' for i in range(8)))
TILT_DIRECTIONS = (
    *(f'TILT_SHALLOW_{i}' for i in range(8)),
    *(f'TILT_STEEP_{i}' for i in range(8)),
)


def case_prefix(label):
    return label.removesuffix('_WARM').removesuffix('_NO_IMAGE')


def inclination(vector, normal):
    vector, normal = np.asarray(vector), np.asarray(normal)
    return math.degrees(math.acos(np.clip(np.dot(vector,normal),-1,1)))


def assert_orientation(direction, normal):
    d = np.asarray(direction, dtype=np.float64)
    require(d.shape==(3,) and np.all(np.isfinite(d)) and abs(np.linalg.norm(d)-1)<=ATOL,
            'camera_vector_is_not_actual_unit_direction')
    return inclination(d,normal)


def qualified_aperture(corners, panels):
    """Reconstruct the only interior hole of the +X wall from its evaluated rectangles."""
    axes = [(name,lo,hi) for name,(lo,hi,axis) in panels.items() if axis==0]
    plane = max(lo[0] for _,lo,_ in axes)
    wall = [(lo,hi) for _,lo,hi in axes if lo[0]==plane]
    y = sorted({p[1] for panel in wall for p in panel})
    z = sorted({p[2] for panel in wall for p in panel})
    uncovered = []
    for (a,b),(c,d) in itertools.product(itertools.pairwise(y),itertools.pairwise(z)):
        ym, zm = (a+b)/2, (c+d)/2
        if not any(lo[1] < ym < hi[1] and lo[2] < zm < hi[2] for lo,hi in wall):
            uncovered.append((a,b,c,d))
    require(len(uncovered)==1, 'slit_in_as_built_wall_not_one_rectangle')
    yl,yh,zl,zh = uncovered[0]
    require(y[0] < yl < yh < y[-1] and z[0] < zl < zh < z[-1], 'slit_reaches_wall_boundary')

    tx, ty, tz = [tuple(c[i] for c in corners) for i in range(3)]
    require(min(tz)==max(tz)<zl and max(tx)<plane, 'slit_not_above_and_ahead_of_current_face')
    y_near, y_far = max(yl-max(ty), min(ty)-yh,0), max(abs(yl-max(ty)),abs(yh-min(ty)))
    min_angle = math.degrees(math.atan2(math.hypot(plane-max(tx),y_near),zh-tz[0]))
    max_angle = math.degrees(math.atan2(math.hypot(plane-min(tx),y_far),zl-tz[0]))
    return {'plane_x_m':plane,'y_interval_m':(yl,yh),'z_interval_m':(zl,zh),
            'required_inclination_bound_deg':[min_angle,max_angle]}


def stringify_slit(slit):
    return {'plane_x_m':str(slit['plane_x_m']),
            'y_interval_m':list(map(str,slit['y_interval_m'])),
            'z_interval_m':list(map(str,slit['z_interval_m'])),
            'required_inclination_bound_deg':slit['required_inclination_bound_deg']}


def crossing(point, direction, slit):
    plane=slit['plane_x_m']
    if direction[0]<=0:
        return None
    travel=(plane-point[0])/direction[0]
    if travel<=0:
        return None
    hit=tuple(p+travel*d for p,d in zip(point,direction,strict=True))
    y,z=slit['y_interval_m'],slit['z_interval_m']
    if y[0]<=hit[1]<=y[1] and z[0]<=hit[2]<=z[1]:
        return hit
    return None


def live_truth(capture,native,truth):
    require(capture['unit']=='m' and capture['coordinate_frame']=='world' and capture['source']=='blender'
            and native['scale_length']==1 and capture['host_identity']['capture_scope']=='complete_scene_meshes',
            'native_live_capture_scope_or_units')
    display={obj['host_id']:obj for obj in capture['display_snapshot']['objects']}
    require(len(capture['meshes'])==len(native['objects']) and
            {mesh['name'] for mesh in capture['meshes']}=={obj['name'] for obj in native['objects']},
            'live_fixture_object_scope_changed')
    for saved in native['objects']:
        _,mesh=old.named(capture,saved['name'])
        surface=saved['evaluated']
        require(mesh['vertices']==surface['vertices_world'] and mesh['faces']==surface['triangles']
                and display[mesh['object_id']]['visible_get']==saved['visible'],
                'live_source_rows_or_display_drift/'+mesh['name'])
    mask=[display[mesh['object_id']]['visible_get'] for mesh in capture['meshes']]
    sizes={}
    for label in PRIMARY:
        case=truth['cases'][label]
        oid,target=old.named(capture,case['target'])
        _,reference=old.named(capture,case['reference'])
        winner,=case['expected_source_triangle_indices']
        corners=old.source_triangle(target,winner)
        gap_sq=old.exact_gap(target,reference,winner)
        require(gap_sq==old.Fraction(case['distance_exact_m'])**2,'frozen_exact_distance_changed/'+label)
        panels={name:old.prove_panel_bound(capture,name,panel) for name,panel in case['panels'].items()}
        blockers={key:old.full_panel_blockers(corners,direction,panels)
                  for key,direction in truth['default_view_directions'].items()}
        require(blockers=={key:sorted(rows) for key,rows in case['exact_full_face_blockers_by_ray'].items()},
                'as_built_ray_blocker_proof_changed/'+label)
        row={'full_face_blockers':blockers,'exact_distance_sq_m2':str(gap_sq)}
        if label in SLITS:
            slit=qualified_aperture(corners,panels)
            frozen=case['slit']
            low,high=slit['required_inclination_bound_deg']
            require(slit['plane_x_m']==old.Fraction(frozen['plane_x_m'])
                    and slit['y_interval_m']==old.rational_point(frozen['y_interval_m'])
                    and slit['z_interval_m']==old.rational_point(frozen['z_interval_m'])
                    and np.allclose(frozen['possible_tilt_deg'],[low,high],rtol=0,atol=ATOL)
                    and all(blockers[key] for key in truth['baseline_views'])
                    and (high<45 if label==SLITS[0] else low>45),
                    'as_built_aperture_angle_or_legacy_blocker_not_same_frozen_truth/'+label)
            ray=old.rational_point(frozen['nominal_direction'])
            hits=[crossing(corner,ray,slit) for corner in corners]
            require(all(hit is not None for hit in hits)
                    and [list(map(str,hit[1:])) for hit in hits]==frozen['nominal_full_face_entry_yz_m'],
                    'as_built_nominal_rays_do_not_enter_frozen_aperture/'+label)
            focus=tuple(sum(c[i] for c in corners)/3 for i in range(3))
            require(old.independently_unblocked(np.asarray(focus,dtype=np.float64),np.asarray(ray,dtype=np.float64),
                                              capture,mask,oid,winner),
                    'independent_aimed_ray_intersects_displayed_geometry/'+label)
            row['slit']=slit
        sizes[label]=row
    return sizes


def check_probe(arm,label,normal,work,stages,second):
    prefix=case_prefix(label)
    stage_name='focus_view_direction_selection'
    if second is None:
        require(all(work.get(key,0)==0 for key in ('focus_view_probe_views','focus_view_probe_samples',
                     'focus_tilt_probe_views','focus_tilt_probe_samples')) and stage_name not in stages,
                'search_performed_without_uncertain_cold_first_frame/'+label)
        return {'views':0,'samples':0,'selection_ns':0,'baseline_views':0,'added_views':0}
    stage=stages[stage_name]
    grid=stage['grid_size']
    votes=stage['votes']
    directions=stage['directions_world']
    choice=stage['chosen_candidate']
    expected=LEGACY_DIRECTIONS
    fallback_run=arm=='B' and prefix in (*SLITS,'SEALED')
    if fallback_run:
        expected=(*LEGACY_DIRECTIONS,*TILT_DIRECTIONS)
    count=work['focus_view_probe_views']
    samples=work['focus_view_probe_samples']
    require(grid==8 and type(count) is type(samples) is int and count==len(votes)==len(expected)
            and samples==len(votes)*64 and set(votes)==set(directions)==set(expected)
            and all(type(v) is int and 0<=v<=grid**2 for v in votes.values())
            and choice in votes and votes[choice]==max(votes.values())
            and np.allclose(directions[choice],second['target_to_eye_unit'],rtol=0,atol=ATOL),
            'unexpected_probe_budget_vote_or_actual_camera/'+label)
    baseline={name:votes[name] for name in LEGACY_DIRECTIONS}
    alt={name:votes[name] for name in TILT_DIRECTIONS if name in votes}
    for name,direction in directions.items():
        expect=0 if name=='NORMAL' else 45 if name.startswith('SIDE_') else 22.5 if 'SHALLOW' in name else 67.5
        require(abs(assert_orientation(direction,normal)-expect)<1e-9,'reported_candidate_direction_wrong/'+name)
    if arm=='B':
        t=stage['tilt']
        require(t['baseline_views']==9 and t['baseline_samples']==576
                and t['fallback_views']==len(alt)==work['focus_tilt_probe_views']
                and t['fallback_samples']==len(alt)*64==work['focus_tilt_probe_samples']
                and t['inclinations_deg']==[22.5,67.5]
                and (not alt or not any(baseline.values())),
                'fallback_violated_old_positive_selection_or_caps/'+label)
    else:
        require('tilt' not in stage and not alt,'baseline_contains_new_tilt_search/'+label)
    ordered=(*LEGACY_DIRECTIONS,*(TILT_DIRECTIONS if alt else ()))
    require(choice==max(ordered,key=votes.__getitem__), 'selection_order_not_reproducible/'+label)
    if prefix in SLITS:
        require(not any(baseline.values()) and
                (choice=='NORMAL' if arm=='A' else choice.startswith('TILT_') and votes[choice]>0),
                'slit_positive_without_matching_fallback/'+label)
    elif prefix=='LEGACY_45':
        require(any(baseline.values()) and choice.startswith('SIDE_') and not alt,
                'working_45_path_was_replaced/'+label)
    elif prefix=='SEALED':
        require(not any(votes.values()) and choice=='NORMAL','closed_case_invented_probe_hit/'+label)
    return {'views':count,'samples':samples,'selection_ns':old.interval(stage,stage_name)[2],
            'baseline_views':len(baseline),'added_views':len(alt),'added_samples':len(alt)*64,
            'votes':votes,'directions_world':directions,'chosen_candidate':choice,
            'mode':stage.get('tilt',{}).get('fallback_state')}


def audit_call(arm,label,scope,tx,reply,producer,capture,rtt,case,independent):
    target, reference = case['target'],case['reference']
    winner,=case['expected_source_triangle_indices']
    args=tx['params']['arguments']
    q=args['query']
    include_image=args['include_image']
    require(tx['id']==reply['id'] and tx['method']=='tools/call'
            and tx['params']['name']=='human_eye_scene_observe' and q=={
                'mode':'active_observation','objects':[{'name':target}],
                'focus':{'task_region':{'reference':{'name':reference},'relation':'nearest_surface'}}},
            'request_not_only_target_and_reference/'+label)
    body,images=old.public_payload(reply)
    oid,nearest=old.audit_nearest(capture,producer,body,target,reference,winner)
    a,b=(old.rational_point(p) for p in nearest['points_m'])
    direction=tuple(float(x)/nearest['distance_m'] for x in old.vsub(b,a))
    require(direction==(0,0,-1),'as_built_directed_distance_changed/'+label)
    nearest['a_to_b_direction_world']=list(direction)
    focus=body['facts']['focus']
    corners=old.source_triangle(capture['meshes'][oid],winner)
    x,y,z=corners
    normal=np.asarray(old.vcross(old.vsub(y,x),old.vsub(z,x)),dtype=np.float64)
    normal/=np.linalg.norm(normal)
    require(np.allclose(focus['front_normal_world'],normal,rtol=0,atol=ATOL),
            'wrong_observation_normal_from_winding/'+label)
    warm, no_image=label.endswith('_WARM'),label.endswith('_NO_IMAGE')
    prefix=case_prefix(label)
    status=body['status']
    stages,work=producer['stages'],producer['work']
    sample=focus['sample']
    emitted=producer['frames']
    physical=producer['constructed_frames']
    require(include_image is not no_image and status==producer['status']
            and focus['minimum_sample_pixels']==THRESHOLD and len(physical)<=2,
            'incorrect_image_mode_status_or_physical_limit/'+label)
    checked=[]
    for frame in physical:
        is_sample=isinstance(sample,dict) and frame['frame_identity']==sample['frame_identity']
        anchor=sample.get('sampled_pixel') if is_sample else None
        row=old.audit_frame(scope,frame,capture,producer,oid,winner,anchor)
        row['inclination_from_face_normal_deg']=assert_orientation(row['target_to_eye_unit'],normal)
        if is_sample:
            count=row['winning_source_pixels']
            require(sample['primary_surface_pixels']==sample['selected_surface_pixels']==count and
                    (anchor is None if count==0 else type(anchor) is dict),
                    'omitted_or_invalid_pixel_anchor_on_nonzero_source/'+label)
        checked.append(row)
    require(no_image or [(v['view_name'],v['verified_pixels'],v['primary_verified_pixels']) for v in focus['views']]
            ==[(row['view'],row['winning_source_pixels'],row['winning_source_pixels']) for row in checked],
            'public_counts_disagree_with_closed_arrays/'+label)
    first=next((i for i,row in enumerate(checked,1) if row['winning_source_pixels']>=THRESHOLD),None)
    if include_image:
        require(len(emitted)==len(images)==len(body['frames'])==1 and isinstance(sample,dict),
                'public_image_or_bound_frame_inventory/'+label)
        frame,=emitted
        public,=body['frames']
        picked=next(row for row in checked if row['frame_identity']==frame['frame_identity'])
        require(all(frame[key]==public[key]==sample[key] for key in ('view_name','frame_identity','image_ref'))
                and frame['image_sha256']==public['image_sha256']==old.hash_bytes(images[0])==picked['PNG']['sha256']
                and Path(public['image_path']).resolve(strict=True)==Path(picked['PNG']['path'])
                and images[0]==Path(picked['PNG']['path']).read_bytes()
                and sample['selected_surface_pixels']==sample['primary_surface_pixels']==picked['winning_source_pixels']
                and (sample.get('sampled_pixel') is None if not picked['winning_source_pixels']
                     else type(sample.get('sampled_pixel')) is dict)
                and np.allclose(sample['target_to_eye_unit'],picked['target_to_eye_unit'],rtol=0,atol=ATOL),
                'public_delivery_not_matching_exact_current_frame/'+label)
        if first:
            require(picked==checked[first-1], 'returned_frame_not_first_qualified_frame/'+label)
    else:
        picked=None
        require(not emitted and not images and not body['frames'] and sample is None and not checked,
                'unexpected_delivery_without_requested_image/'+label)
    if warm or no_image:
        require(work['raster_attempts']==work['raster_completed']==0,'warm_or_no_image_constructed_raster/'+label)
        if warm:
            require(work['result_cache_hit'] and work['frame_reuses']==1,'warm_frame_not_resident_reuse')
        else:
            require(status=='predicted' and focus['stop_reason']=='image_not_requested','no_image_read_status')
    else:
        require(work['raster_attempts']==work['raster_completed']==len(checked) and checked[0]['view']=='SCENE',
                'actual_first_raster_missing/'+label)
    probe=check_probe(arm,label,normal,work,stages,checked[1] if not warm and not no_image and len(checked)==2 else None)
    hit=None
    if not warm and not no_image:
        if prefix=='VISIBLE':
            require(status=='complete' and first==1 and len(checked)==1,'visible_not_first_eye')
        elif prefix=='SEALED':
            require(status=='unknown' and first is None and len(checked)==2
                    and all(row['winning_source_pixels']==0 for row in checked),'closed_false_positive')
        elif prefix=='LEGACY_45':
            require(status=='complete' and first==2 and len(checked)==2
                    and abs(checked[1]['inclination_from_face_normal_deg']-45)<1e-9,'legacy_45_regression')
        elif prefix in SLITS:
            require(len(checked)==2 and checked[0]['winning_source_pixels']==0,'slit_without_two_real_frames')
            if arm=='A':
                require(status=='unknown' and first is None and checked[1]['winning_source_pixels']==0
                        and abs(checked[1]['inclination_from_face_normal_deg'])<1e-9,'baseline_had_valid_slit_evidence')
            else:
                require(status=='complete' and first==2,'candidate_failed_second_eye_slit')
                phi=checked[1]['inclination_from_face_normal_deg']
                band=independent['slit']['required_inclination_bound_deg']
                require(band[0]<=phi<=band[1],'actual_camera_inclination_outside_as_built_slit_band')
                d,view,projection=old.verify_pose(frame)
                anchor=sample['sampled_pixel']
                with np.load(picked['NPZ']['path'],allow_pickle=False) as npz:
                    world=old.pixel_points(np.asarray([anchor['row']]),np.asarray([anchor['column']]),
                                           npz['depth'],view,projection)[0]
                hit=crossing(old.rational_point(world.tolist()),old.rational_point(d.tolist()),independent['slit'])
                require(hit is not None,'actual_public_anchor_ray_does_not_cross_current_slit')
                hit=list(map(float,hit))
    service_start,_,service_ns=old.interval(stages['service_total'],'service_total')
    valid_ns=None
    if first is not None and not warm:
        key='frame_validation_and_selected_pixels_'+checked[first-1]['view']
        valid_ns=old.interval(stages[key],key)[1]-service_start
        require(0<=valid_ns<=service_ns,'effective_image_time_outside_service/'+label)
    return {'status':status,'stop_reason':focus['stop_reason'],'nearest':nearest,'constructed_frames':checked,
            'actual_rasters':work['raster_attempts'],'delivered':picked,'first_valid_frame':first,
            'first_valid_service_ns':valid_ns,'service_ns':service_ns,'observed_rtt_ns':rtt,
            'probe':probe,'returned_anchor':sample.get('sampled_pixel') if sample else None,
            'slit_intersection_world_m':hit}


def arm_audit(root,arm,fixture,truth,corpus,native):
    scope=root/'slots'/arm
    pre=root/'preflight'
    phase='BASELINE' if arm=='A' else 'CANDIDATE'
    freeze_path=pre/('FROZEN_'+phase+'.json')
    freeze=read(freeze_path)
    reg=read(scope/'REGISTERED.json')
    require(reg['arm']==arm and reg['freeze']==pin(freeze_path),'frozen_registration_changed/'+arm)
    custody_pin=freeze['baseline_installation'] if arm=='A' else freeze['candidate_installation']
    require(pin(custody_pin['path'])==custody_pin,'closed_install_custody_changed/'+arm)
    custody=read(custody_pin['path'])
    if arm=='A':
        require(custody['candidate_commit']==A_COMMIT and custody['source_sha256']==A_RUNTIME,
                'wrong_installed_baseline')
    else:
        require(read(custody['build']['path'])['parent_commit']==A_COMMIT,'candidate_not_direct_child')
    ready=read(scope/'ready.json')
    result=read(scope/'RESULT.json')
    closed=read(scope/'closed.json')
    initial,post=(read(scope/name) for name in ('initial_capture.json','post_capture.json'))
    require(result['arm']==arm and result['passed'] and result['closed']==closed and result['worker_exit']==0
            and result['model_consumers']==0 and result['confirmed_wire_exchanges']==len(corpus)+2
            and closed['native_spawned'] and closed['blender_exit']==0 and not closed['failure']
            and closed['pid']==ready['pid'] and closed['same_before_after_capture'] and initial==post
            and closed['post_capture']==pin(scope/'post_capture.json')
            and ready['initial_capture']==pin(scope/'initial_capture.json')
            and ready['fixture']['sha256']==closed['fixture_sha256_before']==closed['fixture_sha256_after']
            ==fixture['blend']['sha256'] and pin(ready['fixture']['path'])==ready['fixture'],
            'closed_asset_process_or_count_changed/'+arm)
    require(ready['source']['source_sha256']==custody['source_sha256']
            and ready['source']['source_files']==custody['source_manifest'],
            'actual_loaded_runtime_changed/'+arm)
    proof=live_truth(initial,native,truth)
    inventory=scope/'wire'/'INDEX.jsonl'
    rows=[json.loads(line) for line in inventory.read_bytes().splitlines()]
    require(tuple(row['label'] for row in rows)==('INITIALIZE','DIRECTORY',*ORDER),
            'actual_public_order_or_inventory_changed/'+arm)
    trace=[]
    previous=0
    for index,row in enumerate(rows,1):
        wire=scope/'wire'/f'{index:03d}'
        tx_pin,rx_pin=(pin(wire/name) for name in ('TX.bin','RX.bin'))
        require(tx_pin==row['tx'] and rx_pin==row['rx'] and row['success']
                and previous<=row['sent_ns']<=row['received_ns'] and row['id']==index,
                'actual_tx_rx_hash_or_time_chain_changed/'+row['label'])
        tx,rx=(read(item['path']) for item in (tx_pin,rx_pin))
        require(tx['id']==rx['id']==index and tx['jsonrpc']==rx['jsonrpc']=='2.0','MCP_id_contract')
        trace.append((tx,rx,row['received_ns']-row['sent_ns']))
        previous=row['received_ns']
    meta=trace[0][1]['result']['_meta']['human_eye']
    tools=trace[1][1]['result']['tools']
    require(meta['source_kind']=='installed_distribution' and meta['source_sha256']==custody['source_sha256']
            and trace[1][0]['method']=='tools/list'
            and [tool['name'] for tool in tools].count('human_eye_scene_observe')==1,
            'actual_install_or_catalog_did_not_arrive')
    cases={}
    for row,(tx,rx,rtt) in zip(corpus,trace[2:],strict=True):
        label=row['label']
        prefix=case_prefix(label)
        folder=scope/'cases'/label
        case=truth['cases'][prefix]
        require(tx['params']['arguments']==row['arguments'],'actual_parameters_differ_from_frozen/'+label)
        producer,work,frames=(read(folder/name) for name in ('PRODUCER.json','WORK.json','FRAMES.json'))
        current=audit_call(arm,label,scope,tx,rx,producer,initial,rtt,case,proof[prefix])
        monitor=work['raster_calls']
        oid,_=old.named(initial,case['target'])
        require(work['label']==label and work['completion_error'] is None
                and len(monitor)==len(frames)==current['actual_rasters']<=2
                and work['service_started_ns']<=work['service_returned_ns'],
                'actual_raster_calls_not_instrumented_one_to_one/'+label)
        winner,=case['expected_source_triangle_indices']
        offsets=list(itertools.accumulate((len(m['faces']) for m in initial['meshes']),initial=0))
        for seq,(event,frame) in enumerate(zip(monitor,frames,strict=True)):
            original=producer['constructed_frames'][seq]
            verified=current['constructed_frames'][seq]
            require(event['completed']
                    and work['service_started_ns']<=frame['started_ns']<=event['started_ns']
                    <=event['closed_ns']<=frame['completed_ns']<=work['service_returned_ns']
                    and frame['frame']==original and frame['object_index']==oid
                    and frame['source_triangle_indices']==[winner]
                    and frame['sample']['primary_surface_pixels']==verified['winning_source_pixels']
                    and frame['sample']['selected_surface_pixels']==verified['winning_source_pixels']
                    and frame['face_patch_offsets']==offsets
                    and frame['png']==verified['PNG'] and frame['npz']==verified['NPZ'],
                    'physical_record_not_same_real_raster_source/'+label)
        if label.endswith('_WARM'):
            earlier=cases[prefix]
            require(current['delivered']==earlier['delivered']
                    and current['constructed_frames']==earlier['constructed_frames']
                    and current['nearest']==earlier['nearest'],'warm_frame_reloaded_different_source')
        cases[label]=current
    for key in SLITS:
        proof[key]['slit']=stringify_slit(proof[key]['slit'])
    return {'passed':True,'arm':arm,'runtime_source_sha256':custody['source_sha256'],
            'product_commit':custody['candidate_commit'],'truth':proof,'cases':cases,
            'wire':pin(inventory),'ready':pin(scope/'ready.json'),'closed':pin(scope/'closed.json'),
            'output':pin(scope/'RESULT.json'),'tool_directory_sha256':old.fingerprint(tools),
            'formal_Blender':1,'model_calls':0}


def compare(a,b):
    require(a['tool_directory_sha256']==b['tool_directory_sha256'],'public_tool_catalog_changed_between_arms')
    result={}
    for label in PRIMARY:
        x,y=(arm['cases'][label] for arm in (a,b))
        af,bf=(c['constructed_frames'][0] for c in (x,y))
        require(x['nearest']==y['nearest'] and af['view']==bf['view']=='SCENE'
                and af['target_to_eye_unit']==bf['target_to_eye_unit'] and af['PNG']['sha256']==bf['PNG']['sha256'],
                'nearest_or_first_frame_camera_changed/'+label)
        with np.load(af['NPZ']['path'],allow_pickle=False) as left,np.load(bf['NPZ']['path'],allow_pickle=False) as right:
            require(all(np.array_equal(left[k],right[k]) for k in ('color','depth','owners','triangle_ids','face_patch_offsets')),
                    'original_scene_arrays_changed/'+label)
        if label=='LEGACY_45':
            at,bt=(c['constructed_frames'][1] for c in (x,y))
            require(at['target_to_eye_unit']==bt['target_to_eye_unit']
                    and at['winning_source_pixels']==bt['winning_source_pixels']
                    and at['PNG']['sha256']==bt['PNG']['sha256']
                    and x['probe']['votes']==y['probe']['votes']
                    and x['probe']['chosen_candidate']==y['probe']['chosen_candidate'],
                    'working_a_45_second_frame_changed')
        result[label]={'same_first_frame_color_depth_owners_source':True,'same_nearest':True,
                       'A_first_valid_frame':x['first_valid_frame'],'B_first_valid_frame':y['first_valid_frame']}
    lt,ht=(b['cases'][label]['constructed_frames'][1] for label in SLITS)
    azimuths=[np.asarray(row['target_to_eye_unit'][:2]) for row in (lt,ht)]
    angle_gap=(ht['inclination_from_face_normal_deg']-lt['inclination_from_face_normal_deg'])
    require(lt['inclination_from_face_normal_deg']<45<ht['inclination_from_face_normal_deg']
            and angle_gap>0 and all(d[0]>0 for d in azimuths)
            and np.allclose(azimuths[0]/np.linalg.norm(azimuths[0]),azimuths[1]/np.linalg.norm(azimuths[1]),
                            rtol=0,atol=ATOL),'not_distinct_slit_inclinations_in_shared_azimuth')
    return result


def run(root,phase):
    require(root.name==BATCH and pin(root/'preflight/ADMIN_PLAN.md')['sha256']==PLAN_SHA,
            'wrong_fixed_admin_batch')
    folder=root/'preflight/fixture'
    fixture={key:pin(folder/name) for key,name in (('blend','main.blend'),('truth','TRUTH.json'),
             ('requests','REQUESTS.json'),('source','CURRENT_SOURCE.json'),('asset_binding','ASSET_BINDING.json'))}
    frozen=read(root/'preflight/FROZEN_BASELINE.json')
    require(frozen['batch']==BATCH and frozen['fixture']==fixture
            and frozen['limits']=={'actual_rasters_per_request':2,'minimum_target_pixels':16,
                                  'formal_Blender':2,'model_calls':0},'fixture_or_frozen_budget_changed')
    truth,corpus,native=(read(fixture[key]['path']) for key in ('truth','requests','source'))
    require(truth['asset_sha256']==fixture['blend']['sha256'] and tuple(x['label'] for x in corpus)==ORDER,
            'truth_or_order_unbound_from_frozen_scene')
    a=arm_audit(root,'A',fixture,truth,corpus,native)
    if phase=='A':
        result=a
        result['baseline_blockers_observed']={key:[f['winning_source_pixels'] for f in a['cases'][key]['constructed_frames']]
                                              for key in SLITS}
    else:
        frozen_b=read(root/'preflight/FROZEN_CANDIDATE.json')
        a_pin,deadline_pin=(frozen_b[key] for key in ('baseline_audit','deadline_control'))
        require(pin(a_pin['path'])==a_pin and read(a_pin['path'])['passed']
                and pin(deadline_pin['path'])==deadline_pin,'prior_A_or_deadline_audit_changed')
        b=arm_audit(root,'B',fixture,truth,corpus,native)
        pair=compare(a,b)
        deadline=read(deadline_pin['path'])
        require(deadline['passed'] and deadline['zero_blender'] and deadline['zero_models']
                and deadline['identity']==b['runtime_source_sha256'],'deadline_did_not_run_installed_product')
        result={'passed':True,'arms':{'A':a,'B':b},'cross_arm':pair,
                'candidate_open_sides':sum(b['cases'][label]['first_valid_frame']==2 for label in SLITS),
                'declared_open_sides':len(SLITS),'formal_Blender':2,'model_calls':0,'deadline':deadline}
    result['fixture']=fixture
    result['audit_script']=pin(__file__)
    result['previous_exact_frame_verifier']=pin(PREVIOUS)
    return result


def calibration(previous):
    fixture=previous/'preflight'/'fixture'
    closure=read(previous/'slots/B/closed.json')
    require(closure['blender_exit']==0 and closure['same_before_after_capture'],'old_calibration_host_not_complete')
    scope=previous/'slots/B'
    capture=read(scope/'initial_capture.json')
    truth=read(fixture/'TRUTH.json')
    rows={row['label']:row for row in map(json.loads,(scope/'wire/INDEX.jsonl').read_bytes().splitlines())}
    evidence={}
    for prior,label in (('SEALED','SEALED'),('VISIBLE','VISIBLE'),('OPEN_POS_X','LEGACY_45'),
                        ('OPEN_POS_X_WARM',SLITS[0]+'_WARM'),('OPEN_POS_X_NO_IMAGE',SLITS[0]+'_NO_IMAGE')):
        row=rows[prior]
        for f in (row['tx'],row['rx']):
            require(pin(f['path'])==f,'old_exact_calibration_wire_changed')
        tx,rx=(read(row[key]['path']) for key in ('tx','rx'))
        case=truth['cases'][case_prefix(prior)]
        producer=read(scope/'cases'/prior/'PRODUCER.json')
        checked=audit_call('A',label,scope,tx,rx,producer,capture,
                           row['received_ns']-row['sent_ns'],case,{})
        if label=='SEALED':
            body,_=old.public_payload(rx)
            require('sampled_pixel' not in body['facts']['focus']['sample'] and checked['returned_anchor'] is None
                    and all(v['winning_source_pixels']==0 for v in checked['constructed_frames']),
                    'real_historical_absent_anchor_control_not_reproduced')
        evidence[label]={'tx':row['tx'],'rx':row['rx'],'producer':pin(scope/'cases'/prior/'PRODUCER.json'),
                         'verified_pixels':[v['winning_source_pixels'] for v in checked['constructed_frames']],
                         'raster_attempts':checked['actual_rasters'],'first_valid_frame':checked['first_valid_frame']}
    return {'passed':True,'calibration_only':True,'formal_Blender':0,'model_calls':0,
            'actual_historical_wires':evidence,'audit_script':pin(__file__),
            'previous_exact_frame_verifier':pin(PREVIOUS)}


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda path:Path(path).resolve(strict=True))
    cli.add_argument('phase',choices=('A','AB','calibrate'))
    cli.add_argument('output',type=Path)
    args=cli.parse_args()
    try:
        result=calibration(args.root) if args.phase=='calibrate' else run(args.root,args.phase)
    except (KeyError,IndexError,TypeError,ValueError,OSError,StopIteration) as error:
        result={'passed':False,'phase':args.phase,'error':f'{type(error).__name__}: {error}'}
    with args.output.open('x',encoding='utf8',newline='\n') as f:
        json.dump(result,f,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=2)
        f.write('\n')
    if not result['passed']:
        print(result['error'])
        raise SystemExit(1)
    print(json.dumps(pin(args.output)))

