"""Check the exact scanline work, same-frame optics, and actual cold C/D pair."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec,spec_from_file_location
import json
import math
from pathlib import Path


BATCH='M4-ACTIVE-OBSERVATION-BOUNDED-SCANLINES-001'
PRIOR='M4-ACTIVE-OBSERVATION-ROTATED-FOCUS-001'
PLAN='d8e03aa1b1dac764035c7c0e27b4e42e0f03155a2acbd35f0c0ab72be5f8c82e'
ADMISSION='f225d9262686675ab635290bf61f728bf669b80fb4e54ba83e08c10323d8d105'
GRADER='9c6afe4e246f4cef492910d60ba8adcb8265c40aa26a881126cfa5f8f02743ad'
BASE=('15e83026826f64f792833b09c878066ab75068dd','aee0f1904aeec3264cb1e4c412ea127b79c033ce54c3ec55e9b2202ddf0e8c67')
ORDER=('RAIL_NATURAL','RAIL_EXPLICIT','RAIL_WARM','RAIL_NO_IMAGE','v01','v02')


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def sha(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def load(path,name):
    spec=spec_from_file_location(name,path)
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def bind(root):
    global older,base,view,flow,read,pin,ray
    p=root.parent/PRIOR/'postflight/frozen_sources/verification/m4_active_observation_rotated_focus_001/grade.py'
    require(sha(p)==GRADER,'previous_independent_exact_q_original_frame_and_postclose_geometry_auditor_changed')
    older=load(p,'locked_independent_full_frame_and_closed_scope')
    older.bind(root.parent/PRIOR)
    base,view,flow,read,pin,ray=older.prior,older.view,older.flow,older.read,older.pin,older.ray


def pinned(mark):
    return older.evidence_pin(mark)


def sign(root):
    before=root/'preflight'
    plan=pin(before/'ADMIN_PLAN.md')
    admit=pin(before/'ADMIN_ADMISSION.json')
    require(root.name==BATCH and (plan['sha256'],admit['sha256'])==(PLAN,ADMISSION)
            and (sha(root/'review/PLAN.md'),sha(root/'review/ADMISSION.json'))==(PLAN,ADMISSION),
            'new_public_signed_version_or_original_prior_current_admission_changed')
    a=read(admit['path'])
    require(a['plan_sha256']==PLAN and (a['base']['commit'],a['base']['source_sha256'])==BASE
            and (a['max_scanlines'],a['max_extra_samples'],a['max_rendered_frames'],a['minimum_true_target_pixels'])==(2048,64,2,16)
            and a['additional_blind_cases']==0 and a['one_engineering_candidate'] is True
            and set(a['disclosed_inputs'])=={'v01','v02'},
            'not_the_fixed_open_and_closed_original_pair_or_shared_work_budgets')
    return {'plan':plan,'admission':admit},a


def installation(root,arm):
    path=(root.parent/PRIOR if arm=='C' else root)/'preflight/INSTALL_CUSTODY.json'
    mark=pin(path)
    receipt=read(path)
    require(receipt['passed'] and (arm!='C' or (receipt['candidate_commit'],receipt['source_sha256'])==BASE),
            'actual_original_and_single_candidate_runtime_not_exact_isolated_installed_versions')
    return mark,receipt


def archived_member(root,a,relative):
    before=root.parent/PRIOR
    meta=a['formal_prior']['derived_local_archive']
    index=before/'sealed/INDEPENDENT_INDEX.json'
    require(sha(index)==meta['index_sha256'],'last_sealed_independent_input_original_index_changed')
    row=read(index)['files'][relative]
    local=pin(before/relative)
    require((row['bytes'],row['sha256'])==(local['bytes'],local['sha256']),
            'known_before_release_original_does_not_match_previous_independently_sealed_exact_member/'+relative)
    return local


def disclosed(root,a,label):
    raw=archived_member(root,a,f'review/admin/inputs/{label}.json')
    old=read(raw['path'])
    require(raw['sha256']==a['disclosed_inputs'][label]['file_sha'],
            'original_v_input_changed_after_authorized_disclosure')
    return raw,old


def censor_name(current):
    return current.get('focus_occluder_edge',{}).get('cross_plane',{}).get('chart_extension')


def strict_source_spans(poses,source,checked):
    """Count strictly interior original pixel centres independently by edge signs."""
    center=view.pixel.pixel_center
    width,height=poses['size_px']
    uniform=set(view.pixel.uniform_positions(poses))
    poly=[x[:2] for x in view.pixel.project(source,poses)]
    y0,y1=min(v[1] for v in poly),max(v[1] for v in poly)
    rows=[r for r in range(height) if y0<center(r,0)[1]<y1]
    centroid=sum(v[1] for v in poly)/3
    seek=sorted(rows,key=lambda k:(abs(center(k,0)[1]-centroid),k))
    keep=set()
    totals=[]
    for y in checked:
        on={(y,x) for x in range(width) if (y,x) not in uniform and view.pixel.inside(center(y,x),poly,strict=True)}
        totals.append(len(on))
        keep.update(on)
    low=max(0,math.floor(y0-ray.Q(1,2))+1)
    high=min(height-1,math.ceil(y1-ray.Q(1,2))-1)
    return (low,high),centroid,seek,keep,totals


def audit_bounded(prod,cap,obs,arm):
    whole=prod.get('focus_occluder_edge') or {}
    cp=whole.get('cross_plane') or {}
    ex=cp.get('chart_extension')
    found=[]
    if ex:
        found=[(name,item) for name,item in ex['candidates'].items() if 'bounded_scanlines' in item]
    if not found:
        return older.chart_stop(prod,cap,obs,'C')
    require(arm=='D' and len(found)==1,'actual_bounded_trial_used_more_than_once_or_appeared_in_old_baseline')
    name,entry=found[0]
    detail=entry['bounded_scanlines']
    seq=detail['checked_rows']
    source=obs['nearest']['target_index'],obs['nearest']['source_rows'][0]
    points=ray.triangle(cap['meshes'][source[0]],source[1])
    bounds,centroid,expected,eligible,counts=strict_source_spans(entry['pose'],points,seq)
    require((detail['first_row'],detail['last_row'])==bounds
            and ray.Q(detail['anchor_y_px_exact'])==centroid
            and all(type(y) is int for y in seq) and seq==expected[:len(seq)]
            and len(seq)==len(set(seq))
            and detail['scanline_limit']==2048
            and detail['scanlines_before']+len(seq)==detail['scanlines_checked']<=ex['scanlines_checked']<=2048
            and 0<=detail['scanlines_before']<2048
            and detail['eligible_pixel_centres']==entry['eligible_pixel_centres']==len(eligible),
            'actual_bounded_scanline_count_centroid_priority_or_exact_current_source_interiors_do_not_reproduce')
    future_limit=detail['target_centres']
    stage_before=obs['local_and_ordinary_work']['local_total']-ex['edge_local_samples']
    require(future_limit==64-stage_before and 16<=future_limit<=64
            and detail['state'] in ('enough_centres','scanline_limit','rows_complete')
            and (not seq or sum(counts[:-1])<future_limit)
            and (detail['state']!='enough_centres' or len(eligible)>=future_limit)
            and (detail['state']!='scanline_limit' or detail['scanlines_checked']==2048)
            and (detail['state']!='rows_complete' or len(seq)==len(expected)),
            'point_or_scanline_work_not_actually_incrementally_enumerated_with_existing_remaining_budget')
    samples=entry['samples']
    require(all((x['row'],x['column']) in eligible for x in samples),
            'binned_candidate_sample_points_not_in_formally_recorded_exact_checked_source_interiors')
    prepared=base.probe(prod,cap,obs['nearest'],obs)
    require(ex.get('selected_candidate')!=name or (obs['first_valid_frame']==2 and entry['hits']>=16),
            'bounded_approximate_work_alone_falsely_certified_a_real_current_source_image')
    return {'actual_independent_bounded_scanned_rows':seq,'row_capacity_by_actual_projection':counts,
            'independently_counted_eligible_strict_source_centres':len(eligible),'before_after_shared_budget':[
                detail['scanlines_before'],detail['scanlines_checked']],
            'actual_source_work_receipt':detail,'exact_same_candidate_full_scene_probe':prepared}


def observe(folder,arm,capture,producer,body,images):
    near=base.nearest(capture,producer,body)
    proof=older.add_readability(base.frames(folder,producer,body,images,capture,near))
    proof['actual_bounded_work']=audit_bounded(producer,capture,proof,arm)
    return proof


def prior_pair(root,a,label):
    ref,inputs=disclosed(root,a,label)
    group=f'review/admin/candidate/{label}'
    get=lambda filename:archived_member(root,a,group+'/'+filename)
    p,b=(get(k) for k in ('task/TX.bin','task/RX.bin'))
    capture=get('CAPTURE.json')
    original,=read(capture['path'])['scenarios'].values()
    tx,rx=read(p['path']),read(b['path'])
    close=read(get('PROCESS_CLOSE.json')['path'])
    require(b['sha256']==a['disclosed_inputs'][label]['C_actual_RX'] and tx['id']==rx['id']
            and tx['params']['arguments']==inputs['arguments'] and original==inputs['capture']
            and close['returncode']==0 and close['input_eof'] and close['output_eof'],
            'last_verified_C_scope_not_original_request_capture_digest_or_stdio_normal_close')
    p=get('task/PRODUCER.json')
    original_producer=read(p['path'])
    body,images=view.old.public_payload(rx)
    proof=observe(Path(capture['path']).parent,'C',original,original_producer,body,images)
    require(proof['status']=='unknown' and proof['actual_source_pixel_counts']==[0,0],
            'disclosed_last_original_C_loss_or_closed_baseline_changed')
    return ref,inputs,original_producer,proof


def prior_row_witness(root,a,scored):
    p=archived_member(root,a,'review/admin/ROW_DIAGNOSTIC.json')
    signed=read(p['path'])
    require(p['sha256']==a['diagnostic_sha256']['ROW_DIAGNOSTIC.json'],'older_same_ray_diagnostic_changed')
    original=scored['v01'][2]
    activation=censor_name(original)
    cause=activation['preparation_stop']
    pose=activation['candidates'][cause['candidate']]['pose']
    require(cause['scanline_limit']==cause['scanlines_checked']==2048
            and cause['scanlines_before']==2033 and cause['retained_candidates']==[],
            'original_C_loss_was_not_first_insufficient_preparation_with_15_SHARED_ROWS_remaining')
    common=None
    validated={}
    pixel=view.pixel
    for label,(_,payload,_,proof) in scored.items():
        z=archived_member(root,a,f'review/admin/row_diagnostic_verified/{label}/ROW_WITNESS.json')
        rows=read(z['path'])
        if common is None:
            common=rows['addresses']
        require(common==rows['addresses'] and len(common)==len({tuple(x) for x in common})==16
                and len(rows['rows'])==1 and all(y in rows['rows'] for y,x in common),
                'original_open_and_closed_diagnostic_not_same_sixteen_distinct_real_centres_one_row')
        cap=payload['capture']
        near=proof['nearest']
        scene=pixel.triangles(cap,pose,older.old.dense.thin.side_map(cap))
        target=near['target_index'],near['source_rows'][0]
        own=0
        for i,(y,x) in enumerate(common):
            first,_=pixel.nearest(pixel.pixel_center(y,x),scene)
            require(first is not None and first[1:3]==(rows['winning_owners'][i],rows['winning_source_rows'][i])
                    and abs(float(first[0])-rows['winning_depth'][i])<=1e-10,
                    'independently_recomputed_original_guide_row_first_occupied_source_or_depth_differs')
            own+=int(first[1:3]==target)
        require(own==signed[label]['verified_hits']==(16 if label=='v01' else 0),
                'known_single_row_two_real_scenes_same_guide_should_not_change_occlusion_disposition')
        validated[label]={'actual_same_row_recomputed_source_hits':own,'original_row_receipt':z,'viewport':pose['size_px']}
    return {'fixed_same_camera_only_for_independent_existence':True,'old_failed_first_trial_preparation_stop':cause,
            'signed_confirmed_case_statistics':p,'actual_closed_row_pair':validated}


def software_cases(root,folder,expected):
    install=installation(root,'D')[1]
    result=read(folder/'RESULT.json')
    manifest=read(folder/'CAPTURE.json')['scenarios']
    requests=read(folder/'REQUESTS.json')
    opened=read(folder/'STARTUP/initialize_RX.bin')['result']['_meta']['human_eye']
    require(result['passed'] and result['closed_process_exit']==0 and result['source_host_closed']
            and result['formal_Blender']==result['model_calls']==0
            and opened['source_sha256']==install['source_sha256'] and opened['source_kind']=='installed_distribution'
            and result['capture_sha256']==sha(folder/'CAPTURE.json') and result['request_sha256']==sha(folder/'REQUESTS.json')
            and set(expected)=={q['label'] for q in requests}==set(result['cases']),
            'closed_offline_path_is_not_actual_installed_D_ordinary_stdio_with_exact_captured_roles')
    found={}
    for i,record in enumerate(requests,3):
        label=record['label']
        wanted,arguments=expected[label]
        cap=manifest[record['asset']]
        slot=folder/label
        tx,rx=(read(slot/f'{m}.bin') for m in ('TX','RX'))
        require(tx['id']==rx['id']==i and tx['params']['name']=='human_eye_scene_observe'
                and cap==wanted and tx['params']['arguments']==record['arguments']==arguments,
                'installed_replay_held_a_guide_or_unapproved_camera_or_adjusted_real_capture_instead')
        producer=read(slot/'PRODUCER.json')
        body,images=view.old.public_payload(rx)
        obs=observe(folder,'D',wanted,producer,body,images)
        ledger=result['cases'][label]
        require(obs['actual_rasters']==ledger['actual_rasters'] and ledger['host_reads']==1,
                'true_stdIO_software_frame_count_and_probe_scope_not_declared_current_single_capture')
        found[label]={**obs,'original_TX':pin(slot/'TX.bin'),'original_RX':pin(slot/'RX.bin'),
                      'private_current_producer':pin(slot/'PRODUCER.json')}
    return found,pin(folder/'RESULT.json')


def equivalent_first(before,after):
    a,b=(x['constructed_frames'][0] for x in (before,after))
    return (before['nearest']==after['nearest'] and a['same_actual_camera_matrices']==b['same_actual_camera_matrices']
            and a['PNG']['sha256']==b['PNG']['sha256'] and base.raster_arrays_equal(a,b))


def exact_optical_retention(before,after):
    return (equivalent_first(before,after)
            and before['status']==after['status'] and before['actual_source_pixel_counts']==after['actual_source_pixel_counts']
            and before['delivered']['PNG']['sha256']==after['delivered']['PNG']['sha256']
            and before['delivered']['same_actual_camera_matrices']==after['delivered']['same_actual_camera_matrices']
            and base.raster_arrays_equal(before['delivered'],after['delivered']))


def exact_closure(mesh,target):
    from itertools import product
    vertices=[tuple(map(ray.Q,q)) for q in mesh['vertices']]
    bounds=[(min(a),max(a)) for a in zip(*vertices,strict=True)]
    topology=ray.closed_manifold(mesh)
    require(topology is not None and set(vertices)==set(product(*bounds)) and len(vertices)==8,
            'new_native_same_scope_negative_body_is_not_a_volumetric_closed_shell')
    sides={}
    for f in mesh['faces']:
        piece={vertices[i] for i in f}
        face,=[(i,j) for i,b in enumerate(bounds) for j,z in enumerate(b) if all(q[i]==z for q in piece)]
        sides.setdefault(face,[]).append(piece)
    require(len(sides)==6,'actual_closed_world_box_missing_real_source_side')
    for (axis,_),triangles in sides.items():
        a,b=triangles
        shared=a&b
        require(len(a|b)==4 and len(shared)==2 and
                all(len({v[i] for v in shared})==2 for i in range(3) if i!=axis),
                'actual_closed_mesh_pair_does_not_tile_exact_rectangle')
    require(all(lo<axis<hi for v in target for axis,(lo,hi) in zip(v,bounds,strict=True)),
            'current_selected_source_triangle_not_actually_inside_real_positive_depth_closed_wall')
    return {'topology':topology,'bounds_xyz_exact':[[str(a),str(b)] for a,b in bounds],'actual_strict_interior_of_source_triangle':True}


def current_fixture(root):
    source,admitted=sign(root)
    p=root/'preflight/fixture'
    receipt=pin(p/'ASSET_BINDING.json')
    mark=read(receipt['path'])
    require(mark['passed'] and mark['save_count']==mark['source_authoring_saves']==1 and mark['rasters']==0
            and mark['reopened_source_exact']
            and (mark['plan']['sha256'],mark['admission']['sha256'])==(PLAN,ADMISSION),
            'actually_authored_native_source_or_reference_different_from_frozen_original_free_of_guide')
    for field in ('asset','ordinary_rail_asset','stock','requests','scopes','proof','authoring','prior_formal_source'):
        pinned(mark[field])
    raw=read(mark['stock']['path'])['scenarios']
    requests=read(mark['requests']['path'])['arguments']
    projection=read(mark['proof']['path'])
    require(set(raw)=={'RAIL','v01','v02'} and set(requests)=={'RAIL_NATURAL','v01','v02'}
            and projection['passed'] and not projection['archived_poses_used_as_runtime_request_input'],
            'unexpected_fixture_case_or_hidden_precomputed_ray')
    for label,row in raw.items():
        cap=read(pinned(row['raw']))
        base.verify_capture(cap,label,raw)
    records={}
    native={k:read(row['raw']['path']) for k,row in raw.items()}
    for label in ('v01','v02'):
        seen,arch=disclosed(root,admitted,label)
        a=native[label]
        roles=projection['roles'][label]
        require(requests[label]==arch['arguments'] and projection['source_cases'][label]==seen
                and roles['source_triangle_index']==0,
                'reopened_native public_original_args_or_exact_case_source_ids_changed')
        mapping={}
        for n,row in roles['objects'].items():
            before=arch['capture']['meshes'][row['archived_index']]
            after=a['meshes'][row['stock_index']]
            delta=max(abs(x-y) for v,w in zip(before['vertices'],after['vertices'],strict=True) for x,y in zip(v,w,strict=True))
            require(before['name']==after['name']==n and before['object_id']==row['old_object_id']
                    and after['object_id']==row['object_id'] and before['faces']==after['faces']
                    and delta==row['maximum_coordinate_delta_m'] and delta<=3e-7,
                    'retesselated_or_deformed_native_source_frame_does_not_match_authorized_float32_archive_lineage')
            mapping[n]={'archived_index':row['archived_index'],'stock_index':row['stock_index'],'float32_max_shift_m':delta}
        require(len(mapping)==len(a['meshes'])==len(arch['capture']['meshes'])
                and {r['stock_index'] for r in mapping.values()}==set(range(len(mapping)))
                and {r['archived_index'] for r in mapping.values()}==set(range(len(mapping))),
                'new_stock_projection_map_dropped_or_duplicated_original_meshes')
        records[label]={'same_archive_argument_source':seen,'exact_remapped_rows':mapping,'actual_capture':raw[label]['raw']}
    before,after=({m['name']:m for m in native[tag]['meshes']} for tag in ('v01','v02'))
    extra,=set(after)-set(before)
    require(set(before)==set(after)-{extra} and all(
        {k:v for k,v in m.items() if k!='mark_label'}=={k:v for k,v in after[name].items() if k!='mark_label'} for name,m in before.items()),
        'native_open_closed_control_changes_public_shared_original_scene_geometry_beyond_single_closure')
    require(older.old.dense.thin.side_map(native['v02'])[after[extra]['object_id']],
            'actual_extra_closed_native_wall_is_invisible_or_not_in_full_scene')
    target=projection['roles']['v02']['target']
    records['closed_volume']=exact_closure(after[extra],ray.triangle(after[target],0))
    return {**source,'fixture':receipt,'bounded_source_roles':mark['proof']},mark,raw,requests,records


def actual(root,arm,folder,args,*,replay):
    files,mark,stock,expected,records=args
    install,site=installation(root,arm)
    rc,reg,idx,ready,closed=(read(folder/key) for key in
             ('RESULT.json','REGISTERED.json','WIRE_INDEX.json','HOST_READY.json','HOST_CLOSED.json'))
    admit=None if replay else pin(root/'preflight'/('FROZEN_BASELINE.json' if arm=='C' else 'FROZEN_CANDIDATE.json'))
    require(rc['passed'] and not rc['failures'] and rc['blender_started'] is not replay and rc['replay_only'] is replay
            and reg['arm']==arm and reg['stage']==('qualify' if replay else 'run') and reg['freeze']==admit
            and tuple(rc['actual_business_labels'])==tuple(reg['public_business'])==ORDER and rc['actual_business_calls']==len(ORDER)
            and rc['public_wire_calls']==len(idx)==len(ORDER)+2
            and reg['installation']==install and reg['fixture']==files['fixture'] and rc['model']==reg['models']==0,
            'actual_native_task_not_allowed_frozen_public_order_or_exact_installed_runtime_when_readback')
    custody=close_arm(folder,replay,site,mark,stock,ready,closed)
    tcp=flow.stock_tcp(folder,closed,pin,read,replay=replay)
    require(tuple(x['event']['scenario'] for x in tcp)==('RAIL',)*4+('v01','v02')
            and all(t['event']['command']=='capture' for t in tcp),
            'ordinary_or_bounded_native_did_not_only_make_six_original_readonly_full_stock_captures')
    for x in tcp:
        base.verify_capture(x['actual_stock_capture'],x['event']['scenario'],stock)
    wires=flow.public_transactions(folder,idx,pin,read,site['source_sha256'])
    v=flow.verify_profile(folder,wires,pin,read,site)
    scored={}
    require(tuple(k for k,x in wires.items() if x['tx']['method']=='tools/call')==ORDER,
            'public_wire_contains_unexpected_other_task_dispatch')
    for label in ORDER:
        wb=wires[label]
        rec=wb['receipt']
        cap=older.old.matched_capture(tcp,wb,replay)
        k='RAIL' if label.startswith('RAIL') else label
        base.verify_capture(cap,k,stock)
        obs=v['observed'][rec['id']]
        prod=obs['producer']
        ax=wb['tx']['params']['arguments']
        if label in ('RAIL_NATURAL','RAIL_WARM','RAIL_NO_IMAGE'):
            require(ax=={**expected['RAIL_NATURAL'],'include_image':label!='RAIL_NO_IMAGE'} and ax['query']=={'mode':'active_observation'},
                    'ordinary_natural_task_leaks_precomputed_roles_or_original_camera')
            i,j=base.native_roles(wb,cap,'RAIL',mark)
        else:
            q=ax['query']
            i,j=base.source_role(cap,wb['body']['facts']['focus'])
            require('task_instruction' not in ax and ax['include_image'] is True and q['mode']=='active_observation' and len(q['objects'])==1
                    and q['focus']['task_region']['relation']=='nearest_surface'
                    and set(q)=={'mode','objects','focus'},
                    'bounded_explicit_native_request_contains_initial_answer_or_camera')
            older.old.known_selector(q['objects'][0],cap,i)
            older.old.known_selector(q['focus']['task_region']['reference'],cap,j)
            if label in ('v01','v02'):
                require(ax==expected[label],'native_open_or_closed_request_bytes_or_truth_roles_changed')
            else:
                require(scored['RAIL_NATURAL']['nearest']['objects']==[cap['meshes'][i]['name'],cap['meshes'][j]['name']],
                        'ordinary_explicit_task_not_the_same_current_surface_reference')
        witness=base.nearest(cap,prod,wb['body'],(i,j))
        if label=='RAIL_WARM':
            require(wb['body']['status']=='complete' and prod['work']['result_cache_hit'] and prod['work']['frame_reuses']==1
                    and prod['work']['raster_completed']==0 and wb['images']==wires['RAIL_NATURAL']['images']
                    and wb['body']['facts']['focus']['sample']==wires['RAIL_NATURAL']['body']['facts']['focus']['sample'],
                    'ordinary_actual_warm_image_failed_reuse_honesty')
            row={'nearest':witness,'status':'complete','actual_rasters':0,
                 'actual_reused_original':scored['RAIL_NATURAL']['delivered']['PNG']}
        elif label=='RAIL_NO_IMAGE':
            require(wb['body']['status']=='predicted' and not wb['images'] and not wb['body']['frames']
                    and prod['work']['raster_completed']==0 and wb['body']['facts']['focus']['sample'] is None,
                    'ordinary_noimage_claim_not_in_expected_predicted_no_frame_disposition')
            row={'nearest':witness,'status':'predicted','actual_rasters':0}
        else:
            row=older.add_readability(base.frames(folder,prod,wb['body'],wb['images'],cap,witness))
            row['actual_bounded_work']=audit_bounded(prod,cap,row,arm)
            if k=='RAIL':
                require(row['first_valid_frame']==1 and witness['distance_m']==.5,
                       'ordinary_original_live_rail_material_source_plane_no_longer_meets_control')
            else:
                require(witness['source_rows']==[0,0] and abs(witness['distance_m']-.03125)<1e-7,
                        'raw_native_pair_original_nearest_surface_points_or_two_object_source_triangles_wrong')
            if label=='v02':
                require(row['status']=='unknown' and row['actual_source_pixel_counts']==[0,0],
                        'exact_named_negative_did_return_public_supported_owned_source_inside_closed_volume')
        scored[label]={**row,'public_TX':rec['tx'],'public_RX':rec['rx'],'private_original':obs['file'],
                       'actual_public_wall_ns':rec['closed_ns']-rec['started_ns']}
    rlog=pin(folder/'probed/audit.jsonl')
    count=sum(json.loads(r)['event']=='active_observation_render_attempt' for r in Path(rlog['path']).read_bytes().splitlines())
    marked=tuple(k for k,w in wires.items() if w['images'])
    reopens=older.old.opened_files(folder,wires,custody['closed_timestamp'],marked)
    require(rc['originals_reopened']==len(marked) and count==sum(q['actual_rasters'] for q in scored.values()),
            'same_path_post_exit_raw_PNG_or_actual_render_attempt_count_wrong')
    return {'passed':True,'arm':arm,'formal_Blender':int(not replay),'models':0,
            'actual_rasters':count,'business_calls':len(ORDER),'public_stdio':len(idx),'stock_TCP':len(tcp),
            'closed_original_result':pin(folder/'RESULT.json'),'last_actual_process':custody,'cases':scored,
            'software_or_live_closed_same_path_reads':reopens,'current_asset_proof':records,
            'private_host_trace':v['raw_receipt'],'actual_wall_ns':rc['complete_slot_ns'],'exact_install':install,
            'grade_script':pin(__file__),'frozen_phase':admit}


def close_arm(folder,replay,site,mark,stock,ready,closed):
    spawn=read(folder/'probed/SPAWN.json')
    process=read(folder/'probed/CLOSED.json')
    host=read(folder/'HOST_EXIT.json')
    cfg=read(pinned(spawn['normal_production_config']))
    install=Path(site['installation']['path']).resolve(strict=True)
    require(spawn['pid']==process['pid'] and process['closed_from_public_eof']
            and process['process_exit']==process['trailing_bytes']==host['returncode']==0
            and (folder/'probed/TRAILING_STDOUT.bin').stat().st_size==0
            and host['read_only_close']==closed and closed['raw_host_geometry_unchanged']
            and spawn['installed_production_source']==pin(install/'human_eye_plugin/production_server.py')
            and Path(cfg['project_root']).resolve()==install and cfg['blender']['host']=='127.0.0.1'
            and cfg['blender']['port']==ready['port'] and ready['initial_scope']=='RAIL',
            'actual_owned_normal_packaged_CLI_did_not_read_closed_native_host_and_same_installed_product')
    moves=closed['controls'] if replay else closed['scope_controls']
    require([(x['operation'],x['before'],x['after']) for x in moves]==[('switch','RAIL','v01'),('switch','v01','v02'),('finish','v02','RAIL')],
            'actual_same_process_open_closed_and_restored_rail_order_not_preserved')
    if replay:
        require(closed['read_only_replay'] and closed['closure_requested'] and closed['scenario']=='RAIL'
                and ready['asset']==mark['asset'] and ready['rail_asset']==mark['ordinary_rail_asset'],
                'software_only_loopback_endpoint_falsely_claimed_a_true_ownership_frame')
        end=process['closed_ns']
    else:
        opened=read(folder/'BLENDER_SPAWN.json')
        require(opened['pid']==ready['pid']==host['pid']==closed['pid']
                and closed['failure'] is None and closed['restored_scope']=='RAIL',
                'official_cold_probe_does_not_bind_genuine_owned_native_Blender_and_process_close')
        for key,src,name in (('asset','asset','input.blend'),('rail_asset','ordinary_rail_asset','ordinary_rail.blend')):
            local=pin(folder/name)
            require(ready[key]==closed[key+'_before']==closed[key+'_after']==local and local['sha256']==mark[src]['sha256'],
                    'same_native_stage_asset_changed_during_actual_current_authorized_readonly_entry')
        base.verify_capture(read(pinned(closed['initial'])),'RAIL',stock)
        base.verify_capture(read(pinned(closed['final'])),'RAIL',stock)
        for n,event in enumerate(moves,1):
            require(read(folder/'control'/f'{n:03d}_RX.json')==event
                    and pinned(event['request']).parent==folder/'control',
                    'actual_owned_native_scope_switch_control_not_closed_matching_original_packet')
            for side in ('before','after'):
                base.verify_capture(read(pinned(event[side+'_capture'])),event[side],stock)
        end=closed['close_ns']
    return {'host_lifecycle':pin(folder/'HOST_CLOSED.json'),'actual_process_close':pin(folder/'probed/CLOSED.json'),
            'owned_HOST_EXIT':pin(folder/'HOST_EXIT.json'),'closed_timestamp':end}


def directed(root):
    p=root/'preflight/product_controls/DIRECTED_SCANS.json'
    t=read(p)
    loaded={x['path']:x['sha256'] for x in installation(root,'D')[1]['source_manifest']}
    require(t['software_rasters']==t['formal_Blender']==t['model_calls']==0
            and t['source_sha256']==loaded['human_eye_plugin/observation_focus.py'],
            'low_zero_exact_and_failure_controls_were_not_the_identical_candidate_mathematics')
    controls=t['proof']
    expected={'zero_rows':(0,0,'rows_complete'),'zero_pixels_counted_rows':(2,0,'scanline_limit'),
              'few':(2,6,'scanline_limit'),'exact':(1,16,'enough_centres'),'zero_allowance':(0,0,'scanline_limit')}
    for name,(n,centres,state) in expected.items():
        o=controls[name]
        r=o['trace']
        spans={(y,x) for y,a,b in o['valid_spans'] for x in range(a,b+1)}
        require(r['scanline_limit']==2048 and r['target_centres']==16
                and r['state']==state and len(spans)==r['eligible_pixel_centres']==centres
                and r['scanlines_checked']-r['scanlines_before']==len(set(r['checked_rows']))==n
                and {y for y,x in spans}<=set(r['checked_rows'])
                and (state!='scanline_limit' or r['scanlines_checked']==2048),
                'zero_few_or_exact_remaining_row_tests_do_not_bind_actual_scanned_work_and_strict_support')
    require(controls['deadline_start']['propagated']==controls['deadline_end']['propagated']=='RequestBudgetError'
            and controls['deadline_start']['scanlines_checked']==2047
            and controls['deadline_end']['scanlines_checked']==2048
            and controls['cancel_before_limit']['propagated']=='CancelledError'
            and controls['cancel_before_limit']['scanlines_checked']==2048,
            'hard_request_deadline_or_cancellation_masqueraded_as_successful_partial_preparation')
    return pin(p)


def reported_previous(root,cohort,label,cap):
    previous=root.parent/PRIOR
    if cohort=='disclosed_D':
        folder=previous/'preflight/rotation/disclosed_C'
        p=folder/label/'PRODUCER.json'
        rx=folder/label/'RX.bin'
    else:
        r='recovery' if label.startswith('h') else 'rotation'
        arm='B' if r=='recovery' else 'C'
        folder=previous/f'preflight/{r}/production_replay_qualification'/arm
        i,=[q for q in read(folder/'WIRE_INDEX.json') if q['label']==label]
        rx=pinned(i['rx'])
        p=folder/'private_returns'/f"{i['id']:03d}"/'PRODUCER_1.json'
        if not p.is_file():
            private=read(folder/'private_returns/PROFILE_CLOSE.json')
            q,=[x for x in private['events'] if x['request_id']==i['id']]
            p=Path(q['private_file'])
            require(sha(p)==q['private_sha256'],'older_sealed_scope_private_producer_changed')
    body,images=view.old.public_payload(read(rx))
    return observe(folder,'C',cap,read(p),body,images)


def archives(root):
    files,a=sign(root)
    mark=pin(root/'preflight/BASE_CUSTODY.json')
    custody=read(mark['path'])
    require(custody['passed'] and custody['old_closed_native_slots']==4 and custody['old_blind_qualification']=={'passed':1,'total':2}
            and custody['original_history_actual_packets_reused']==194 and custody['new_blind_cases']==0,
            'past_last_pair_and_four_native_slots_boundary_were_not_independently_preserved')
    c={label:prior_pair(root,a,label) for label in ('v01','v02')}
    earlier_rows=prior_row_witness(root,a,c)
    wing=root/'preflight/replays'
    supplied={k:(v[1]['capture'],v[1]['arguments']) for k,v in c.items()}
    gap,proof=software_cases(root,wing/'gap_D',supplied)
    for label,row in gap.items():
        old=c[label][3]
        require(equivalent_first(old,row) and row['nearest']['source_rows']==[0,0],
                'frozen_last_two_real_original_source_rays_and_first_frames_changed')
    require(gap['v01']['first_valid_frame']==2 and gap['v01']['delivered']['winning_source_pixels']>=16
            and gap['v01']['actual_bounded_work']['actual_independent_bounded_scanned_rows']
            and gap['v02']['status']=='unknown' and gap['v02']['actual_source_pixel_counts']==[0,0],
            'bounded_original_v01_not_actually_resolved_or_v02_incorrectly_claims_visible_pixels')
    baseline_trace=censor_name(c['v01'][2])
    old_pose=baseline_trace['candidates'][baseline_trace['preparation_stop']['candidate']]['pose']
    actual_focus=gap['v01']['constructed_frames'][1]['same_actual_camera_matrices']
    origin_matches=base.same_pose(old_pose,actual_focus)
    expect_replay=load(Path(__file__).with_name('disclosed_replay.py'),'authorized_sealed_archive_expected_inputs')
    other={}
    for cohort,count in (('disclosed_D',12),('prior_native_replay_D',4)):
        geometry,requests,_=expect_replay.frozen_inputs(root,cohort)
        expected={row['label']:(geometry['scenarios'][row['asset']],row['arguments']) for row in requests}
        require(len(expected)==count,'actual_older_four_and_eight_denominator_changed')
        closed,receipt=software_cases(root,wing/cohort,expected)
        graded={}
        for label,now in closed.items():
            past=reported_previous(root,cohort,label,expected[label][0])
            require(exact_optical_retention(past,now),
                    'preserved_prior_selected_surface_or_same_held_native_png_and_depth_changed/'+label)
            graded[label]={'earlier_source_pixels':past['actual_source_pixel_counts'],'candidate_original_optical_grading':now}
        other[cohort]={'verified':graded,'actual_closed_installed_D':receipt}
    geometry,request,_=expect_replay.frozen_inputs(root,'old_tasks_D')
    p=wing/'old_tasks_D'
    require(read(p/'CAPTURE.json')==geometry and read(p/'REQUESTS.json')==request
            and read(p/'RESULT.json')['closed_process_exit']==0 and read(p/'OBSERVED.json')['passed']
            and len(request)==16 and read(p/'OBSERVED.json')['source_sha256']==installation(root,'D')[1]['source_sha256'],
            'prior_task_argument_and_current_readonly_installed_preservation_denominator_changed')
    return {'passed':True,'fixture_and_admission':files,'prior_artifact_custody':mark,
            'archived_gap_C_D':{m:{'C':c[m][3],'D':row,'original_case':c[m][0]} for m,row in gap.items()},
            'actual_C_original_confirmed_row_diagnostic':earlier_rows,'actual_gap_D_installed':proof,
            'selected_D_second_camera_equals_prior_C_unfinished_proposal':origin_matches,
            'other_former_original_scopes_exact_unchanged':other,'old_actual_16_task_replay':pin(p/'OBSERVED.json'),
            'constrained_directed_work_and_cancel_deadline':directed(root),'formal_Blender':0,'models':0,'audit_script':pin(__file__)}


def summarize(arms):
    a,b=(v['cases'] for v in (arms['C'],arms['D']))
    require(all(exact_optical_retention(a[k],b[k]) for k in ('RAIL_NATURAL','RAIL_EXPLICIT','v02')),
            'ordinary_original_user_path_or_fully_enclosed_native_negative_changed')
    out={}
    for k in ('v01','v02'):
        x,y=a[k],b[k]
        require(x['public_TX']['sha256']==y['public_TX']['sha256'] and equivalent_first(x,y),
                'paired_native_same_asset_and_request_lost_original_first_geometric_packet')
        if x['first_valid_frame'] is None and k=='v01':
            require(y['first_valid_frame']==2,'actual_original_native_open_should_get_true_supported_matched_second_render')
        else:
            require(exact_optical_retention(x,y),'already_visible_original_quantized_native_D_did_not_retain_exact_current_optical_source')
        counts=next(v for v in y['actual_rgb_readability'] if v['actual_NPZ_and_PNG']['NPZ']==y['delivered']['NPZ'])
        out[k]={'C_pixels':x['actual_source_pixel_counts'],'D_pixels':y['actual_source_pixel_counts'],
                'new_native_recovery':x['first_valid_frame'] is None and y['first_valid_frame'] is not None,
                'claimed_actual_D_status':y['status'],'selected_original_D_PNG':y['delivered']['PNG'],
                'same_D_source_four_neighbour_RGB_boundary_counts':[
                    counts['rgb_different_four_neighbor_edges'],counts['target_four_neighbor_boundary_edges']],
                'actual_unique_current_source_world_pairs':y['nearest']}
    return out


def combined(arms):
    return {k:sum(rec[k] for rec in arms.values()) for k in
            ('formal_Blender','models','actual_rasters','business_calls','public_stdio','stock_TCP')}


def qualify(root):
    f=current_fixture(root)
    scope=root/'preflight/production_replay_qualification'
    arms={a:actual(root,a,scope/a,f,replay=True) for a in 'CD'}
    return {'passed':True,'fixture':f[0],'audit_script':pin(__file__),'arms':arms,
            'native_geometry_comparison_using_no_Blender':summarize(arms),'limits':directed(root),**combined(arms)}


def gate(root,phase,fixture):
    p=root/'preflight'/('FROZEN_BASELINE.json' if phase=='C' else 'FROZEN_CANDIDATE.json')
    ack=pin(p)
    record=read(ack['path'])
    require(record['batch']==BATCH and record['stage']==('baseline' if phase=='C' else 'candidate')
            and record['asset_binding']==fixture['fixture'] and record['baseline_installation']==installation(root,'C')[0]
            and record['candidate_installation']==installation(root,'D')[0] and pin(__file__) in record['inputs']
            and record['limits']=={'owned_slots':2,'model_calls':0,'actual_rasters_per_request':2,'additional_local_points':64,
                                  'scanlines':2048,'new_blind_cases':0},'actual_native_gate_does_not_bind_true_existing_policy')
    for item in record['inputs']:
        pinned(item)
    return ack,record


def final(root,phase):
    f=current_fixture(root)
    allow,initial=gate(root,'C',f[0])
    depart=root/'slots'
    if phase=='C':
        return {**actual(root,'C',depart/'C',f,replay=False),'closed_C_file_inventory':older.old.past.closed_inventory(depart/'C'),
                'exact_C_stage_admission':allow,'fixture':f[0],'grade_script':pin(__file__)}
    approved,follow=gate(root,'D',f[0])
    c_file=pin(root/'preflight/NATIVE_C_AUDIT.json')
    c=read(c_file['path'])
    require(follow['baseline_freeze']==allow and follow['baseline_audit']==c_file and c_file in follow['inputs']
            and c['passed'] and c['arm']=='C' and c['formal_Blender']==1 and c['models']==0
            and c['exact_C_stage_admission']==allow and c['fixture']==f[0] and c['grade_script']==pin(__file__)
            and c['closed_C_file_inventory']==older.old.past.closed_inventory(depart/'C'),
            'prior_real_C_native_before_D_gate_export_bytes_changed')
    arms={'C':c,'D':actual(root,'D',depart/'D',f,replay=False)}
    return {'passed':True,'arms':arms,'paired_native':summarize(arms),'exact_candidate_admission':approved,
            'truthful_archived_exact_input_recovery':pin(root/'preflight/ARCHIVED_AUDIT.json'),
            'original_native_C_reused_sealed_byte_receipt':c_file,'grade_script':pin(__file__),**combined(arms)}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('phase',choices=('archives','qualify','C','CD'))
    parser.add_argument('output',type=lambda p:Path(p).resolve())
    job=parser.parse_args()
    require(job.output.is_relative_to(job.root) and not job.output.is_relative_to(job.root/'review/admin'),
            'evidence_receipt_not_authorized_current_output')
    bind(job.root)
    if job.phase in ('C','CD'):
        doc=final(job.root,job.phase)
    else:
        doc=archives(job.root) if job.phase=='archives' else qualify(job.root)
    print(json.dumps(older.old.save(job.output,doc),ensure_ascii=False),flush=True)
