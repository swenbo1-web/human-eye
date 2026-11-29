"""Independently grade language-only task focus and original closed stock frame custody."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import math
from pathlib import Path
import unicodedata

import numpy as np


BATCH='M4-ACTIVE-OBSERVATION-TASK-TO-FOCUS-001'
PAST='M4-ACTIVE-OBSERVATION-APERTURE-SEARCH-001'
PLAN='cfc30b2dd9f40ae347970a19e8c47c3a3e2714f4c4e1cd17219112dd53b1ac9e'
MATRIX='e1ba1411b0dca4b5acdb2d885d91a4b767c59970f38a97db0f3e84e3b262bea5'
ADMISSION='351f3cd57c4e0c49a972cc43198e91ce5eae6523baf60ce42e5372c96248c544'
PAST_GRADE='12c87c9f1dea82ce173ad80264341446d559dfd38dac5bcba0c29f317cd3a1e7'
PAST_ORACLE='bda633b029756f91698603da506eed35656d6f7db51bae3aad1d7163ef74d0dd'
BASE=('31b0fc03b2bba7d57ce3c506124fd52f78040e39','f75fa11a0639060920aee74b46daf77107bb966c0b3f8ecf4cb4cee671f8770e')
REJECTION='active_observation accepts visual observation without instruction, pair, goal or scene_delta'
CASES={'rail':('rail_panel','rail_floor','rail_none','rail_literal_square'),'assembly':('assembly_panel',)}
POSE_OK={'rail':('rail_panel','rail_floor'),'assembly':('assembly_panel',)}


def load(path,name):
    spec=spec_from_file_location(name,path)
    model=module_from_spec(spec)
    spec.loader.exec_module(model)
    return model


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def bind(root):
    global past, oracle, flow, dense, geometry, view, pin, read, emit
    f=root.parent/PAST/'postflight/frozen_sources/verification/m4_active_observation_aperture_search_001'
    require((digest(f/'grade.py'),digest(f/'aperture_oracle.py'))==(PAST_GRADE,PAST_ORACLE),
            'previous_physical_scene_depth_source_and_material_geometry_verifier_changed')
    past=load(f/'grade.py','frozen_original_aperture_scoring')
    past.bind(root.parent/PAST)
    oracle=load(Path(__file__).with_name('task_geometry_oracle.py'),'current_independent_task_role_geometry')
    flow,dense,geometry,view=past.flow,past.dense,past.geom,past.view
    pin,read,emit=past.pin,past.read,past.emit


def official(root,arm):
    f=(root.parent/PAST if arm=='A' else root)/'preflight/INSTALL_CUSTODY.json'
    active=read(f)
    require(active['passed'] and (arm!='A' or (active['candidate_commit'],active['source_sha256'])==BASE),
            'running_actual_A_or_B_is_not_the_exact_frozen_installed_product')
    return pin(f),active


def current(root):
    before=root/'preflight'
    plan,matrix,admission=(pin(before/n) for n in ('ADMIN_PLAN.md','TASK_MATRIX.json','ADMIN_ADMISSION.json'))
    require(root.name==BATCH and (plan['sha256'],matrix['sha256'],admission['sha256'])==(PLAN,MATRIX,ADMISSION)
            and digest(root/'review/PLAN.md')==PLAN and digest(root/'review/TASK_MATRIX.json')==MATRIX,
            'published_task_matrix_or_frozen_original_admission_changed')
    task=read(matrix['path'])
    frozen=read(admission['path'])
    require(frozen['candidate_parent']==BASE[0] and frozen['public_tasks_sha256']==MATRIX
            and frozen['frozen_plan_sha256']==PLAN and frozen['new_Blender_in_admission']==frozen['new_model']==0
            and set(frozen['base_real_public_calls'])==set(task['cases']),
            'original_public_qualification_has_wrong_explicit_or_baseline_denominator')
    assets=pin(before/'fixture/ASSET_BINDING.json')
    stock=pin(before/'fixture/STOCK_CAPTURE_INDEX.json')
    binds=read(assets['path'])
    scopes=read(stock['path'])['scenarios']
    refs=pin(before/'fixture/REFERENCE_CONTROL_INDEX.json')
    require(binds['passed'] and binds['save_count']==binds['source_authoring_saves']==binds['rasters']==0
            and binds['baseline']==official(root,'A')[0] and set(binds['assets'])==set(scopes)==set(CASES)
            and binds['plan']==plan and binds['matrix']==matrix and binds['admission']==admission,
            'true_historical_asset_sources_or_original_task_geometry_capture_changed')
    for label in CASES:
        mark=binds['assets'][label]
        require(all(pin(v['path'])==v for v in mark.values())
                and mark['asset']['sha256']==frozen['assets_sha256'][label]==task['assets'][label]
                and mark['original_capture']==scopes[label]['raw'],
                'actual_private_asset_and_stock_provider_original_closed_geometry_not_the_frozen_pair')
    for label,raw in frozen['base_real_public_calls'].items():
        require(raw['error']==REJECTION and raw['host_commands']==[] and raw['exit']==0,
                'original_installed_language_only_baseline_pre_host_rejection_not_frozen/'+label)
    return {'plan':plan,'matrix':matrix,'admission':admission,'asset_binding':assets,'stock':stock,'reference_control':refs},task,binds,scopes


def scene_source(cap,mark,asset):
    previous=read(mark['original_capture']['path'])
    instances=cap['host_identity']['object_instances']
    mesh_ids=[m['object_id'] for m in cap['meshes']]
    names=[m['name'] for m in cap['meshes']]
    require(geometry.persistent_sha(cap)==geometry.persistent_sha(previous)
            and mesh_ids==sorted(set(mesh_ids)) and len(names)==len(set(names))
            and mesh_ids==[geometry.object_id(v) for v in names]
            and set(instances)==set(mesh_ids)==set(dense.thin.side_map(cap)),
            'actual_owned_capture_reordered_changed_world_meshes_display_or_local_source_occurrences/'+asset)
    counts=(len(mesh_ids),sum(len(m['vertices']) for m in cap['meshes']),sum(len(m['faces']) for m in cap['meshes']))
    require(counts=={'rail':(21,148,184),'assembly':(28,416,744)}[asset],
            'actual_stock_scene_inventory_incorrect')
    return {'complete_ordered_scene_geometry_sha256':geometry.persistent_sha(cap),
            'actual_counts_objects_vertices_faces':list(counts),'native_object_ids_in_current_sequence':mesh_ids}


def no_hidden_roles(w,expected):
    args=w['tx']['params']['arguments']
    require(args==expected and set(args)=={'query','task_instruction','include_image','response_detail'}
            and args['query']=={'mode':'active_observation'} and args['include_image'] is True
            and args['response_detail']=='full',
            'raw_task_instruction_was_modified_or_already_supplied_product_focus_ids_source_or_camera')
    text=unicodedata.normalize('NFC',args['task_instruction'])
    require(text==args['task_instruction'] and text.strip(),
            'published_task_text_missing_or_changed_from_original_user_literals')


def calibration(root):
    files,table,binding,stock=current(root)
    exact={}
    for asset,labels in CASES.items():
        mark=binding['assets'][asset]
        c=read(mark['original_capture']['path'])
        actual=scene_source(c,mark,asset)
        order=[[m['name'],m['object_id']] for m in c['meshes']]
        require(order==stock[asset]['stock_order'],'current_admitted_stock_source_ordinal_metadata_not_exact')
        for case in labels:
            row=table['cases'][case]
            no_hidden_roles({'tx':{'params':{'arguments':row['arguments']}}},row['arguments'])
            exact[case]={'independent_current_role_and_shape':oracle.exact_roles(c,case,row['expected'],geometry),
                         'known_capture':mark['original_capture'],'source_scope':actual}
    return {'passed':True,'fixture':files,'actual_independent_corpus':exact,
            'true_native_rasters':0,'models':0,'formal_Blender':0,'audit_script':pin(__file__),'oracle':pin(oracle.__file__)}


def full_source_proof(capture,independent,body):
    focus=body['facts']['focus']
    distance=focus['nearest_surface']
    who=independent['target']
    j,=independent['winners']
    pairs=independent['source_row_pairs'][str(j)]
    endpoints=distance['witness']
    actual=(endpoints['a']['source_triangle_index'],endpoints['b']['source_triangle_index'])
    require(actual in pairs and focus['primary_source_triangle_index']==actual[0],
            'actual_original_full_mesh_nearest_selected_unsanctioned_source_pair_or_influenced_image')
    return {'winning_current_object_index':who,'reference_current_object_index':j,
            'source_triangle_index':actual[0],'legal_nearest_source_pairs':pairs,
            'exact_gap_squared_m2':independent['distance_sq_m2'],'actual_point_source_pair':actual}


def physical(arm,label,folder,wire,producer,capture,independent):
    original=wire['body']
    proof=full_source_proof(capture,independent,original)
    i=proof['winning_current_object_index']
    nearest=view.public_nearest(capture,producer,original,proof)
    w=producer['work']
    need=producer['work']['raster_completed']
    elapsed=wire['receipt']['closed_ns']-wire['receipt']['started_ns']
    frames=producer['constructed_frames']
    require(1<=len(frames)==need==w['raster_attempts']==original['image_delivery']['new_raster_attempts']<=2
            and frames[0]['view_name']=='SCENE' and len(wire['images'])==len(producer['frames'])==len(original['frames'])==1
            and original['status']==producer['status']=='complete',
            'actual_real_witness_and_role_found_but_current_original_delivery_lacks_supported_source_owned_pixels')
    focus=original['facts']['focus']
    idx=proof['source_triangle_index']
    display=dense.thin.side_map(capture)
    a=focus['sample']
    checked=[]
    for frame in frames:
        same=a['frame_identity']==frame['frame_identity']
        anchor=a['sampled_pixel'] if same else None
        actual=view.old.audit_frame(folder,frame,capture,producer,i,idx,anchor)
        actual['complete_native_scene']=view.frame_geometry.frame_scene_arrays(actual,capture,display)
        actual['independent_pixel_depth']=view.oracle.validate_frame_pixels(
            actual,frame['pose'],capture,i,idx,display,
            lambda at,depth: view.prior.last.prove_near_edge(capture,frame['pose'],display,at,(i,idx),depth))
        checked.append(actual)
    actual_first=next((i for i,r in enumerate(checked,1) if r['winning_source_pixels']>=16),None)
    require(actual_first is not None and focus['minimum_sample_pixels']==16
            and [(v['view_name'],v['verified_pixels'],v['primary_verified_pixels']) for v in focus['views']]
            ==[(x['view'],x['winning_source_pixels'],x['winning_source_pixels']) for x in checked],
            'independent_same_frame_selected_source_pixels_disagree_with_current_public_optical_observation')
    delivered=checked[actual_first-1]
    sample_frame,=producer['frames']
    attachment,=original['frames']
    require(all(a[k]==sample_frame[k]==attachment[k] for k in ('view_name','frame_identity','image_ref'))
            and delivered['frame_identity']==sample_frame['frame_identity']
            and a['primary_surface_pixels']==a['selected_surface_pixels']==delivered['winning_source_pixels']
            and attachment['image_sha256']==sample_frame['image_sha256']==delivered['PNG']['sha256']==sha256(wire['images'][0]).hexdigest()
            and Path(attachment['image_path']).resolve(strict=True)==Path(delivered['PNG']['path'])
            and wire['images'][0]==Path(delivered['PNG']['path']).read_bytes(),
            'published_original_PNG_is_not_the_first_supported_current_original_nearest_source_frame')
    probes=view.basic_probe('B',label,producer,checked)
    edge=producer.get('focus_occluder_edge') or {}
    require(probes['real_old_local_samples']+edge.get('edge_local_samples',0)<=64,
            'original_additional_sparse_points_exceed_cap')
    started,_,service=view.old.interval(producer['stages']['service_total'],'actual_active_observation_service')
    qualified_ns=view.old.interval(producer['stages']['frame_validation_and_selected_pixels_'+delivered['view']],
                                   'actual_current_winning_source_pixel_gate')[1]-started
    require(0<=qualified_ns<=service<=elapsed,'actual_original_render_or_service_clock_outside_public_round_trip')
    return {'status':original['status'],'stop_reason':focus['stop_reason'],'nearest':nearest,
            'constructed_frames':checked,'delivered':delivered,'first_valid_frame':actual_first,
            'actual_rasters':need,'observed_rtt_ns':elapsed,'actual_source_pixel_gate_ns':qualified_ns,
            'actual_product_service_ns':service,'original_probe':probes,
            'image_evidence':view.region.pixel_tiers(sample_frame,delivered,capture,i,idx)}


def role_value(row,capture):
    oid=row['object_index']
    require(type(oid) is int and 0<=oid<len(capture['meshes']),
            'role_occurrence_claimed_noncurrent_mesh_ordinal')
    m=capture['meshes'][oid]
    require(row['host_id']==m['object_id'] and row['object_name']==m['name']
            and row['instance_id']==capture['host_identity']['object_instances'][m['object_id']],
            'task_role_references_a_previous_hidden_or_same_named_wrong_original_instance')
    return oid


def role_list(role, capture):
    out=[role_value(p,capture) for p in role['candidates']]
    require(len(out)==len(set(out))==role['candidate_count']
            and (role['selected'] is None or role['selected'] in role['candidates']),
            'actual_reported_role_candidate_count_or_selected_unique_occurrence_wrong')
    return out


def role_measurements(focal, reference, capture, independent):
    meshes=capture['meshes']
    target=oracle.bounds(meshes[independent['target']])
    for role in (focal, reference):
        for item in role['candidates']:
            mesh=meshes[item['object_index']]
            exact=oracle.bounds(mesh)
            require(item['dimensions_m']==list(map(float,oracle.extent(exact))),
                    'candidate_published_dimensions_do_not_match_actual_world_extent')
            if role is focal and 'projected_area_m2_exact' in item:
                area=independent['rail_xy_area_by_object_m2'][mesh['name']]
                require(item['projected_area_m2_exact']==area and item['projected_area_m2']==float(oracle.F(area)),
                        'published_horizontal_area_is_bbox_or_skips_material_hole')
            if role is reference:
                lb=sum(max(p-s,r-q,0)**2 for (p,q),(r,s) in zip(target,exact,strict=True))
                require(oracle.F(item['aabb_lower_squared_m2'])==lb,
                        'reference_aabb_screen_is_not_supported_by_actual_original_bounds')
                if item['status']=='measured':
                    value=independent['comparisons'][mesh['name']]
                    require(item['exact_squared_m2']==value and math.isclose(item['distance_m'],math.sqrt(float(oracle.F(value))),
                        rel_tol=2e-15,abs_tol=1e-15),'candidate_distance_is_not_actual_whole_surface_distance')


def task_scope(w,cap,independent,label,producer):
    body=w['body']
    fork=body['facts']['task_focus']
    require(fork['schema']=='active-task-focus-v1' and fork['status'] in ('resolved','unknown'),
            'current_natural_reply_missing_explicit_task_focus_status_schema')
    target,ref=fork['focal'],fork['reference']
    if cap is None:
        require(label=='rail_literal_square' and producer is None and fork['status']=='unknown'
                and not fork.get('binding') and target['selected'] is ref['selected'] is None
                and not w['images'] and not body.get('frames'),
                'unsupported_literal_square_silently_reinterpreted_as_a_bbox_or_claimed_an_original_image')
        return fork
    actual=fork['binding']
    legacy=body['binding']
    ref_rows=[{'host_id':mesh['object_id'],'instance_id':cap['host_identity']['object_instances'][mesh['object_id']],
               'vertices':mesh['vertices'],'faces':mesh['faces']} for mesh in cap['meshes']]
    require(all(actual[k]==legacy[k] for k in ('capture_state','document_epoch','scene_revision','source_binding_sha256'))
            and actual['capture_state']==cap['capture_state']
            and actual['document_epoch']==cap['host_identity']['document_epoch']
            and actual['scene_revision']==cap['revision']
            and actual['ordered_geometry_sha256']==view.old.fingerprint(ref_rows)
            and producer is not None and fork==producer['facts']['task_focus'],
            'language_only_resolution_not_bound_to_real_one_original_host_capture_and_public_result')
    focal=role_list(target,cap)
    reference=role_list(ref,cap)
    equals=set(independent['focal'])==set(focal)
    if label=='rail_floor':
        names={cap['meshes'][i]['name'] for i in focal}
        equals=bool(independent['focal']) and set(independent['focal'])<=set(focal) and names<=set(independent['rail_xy_area_by_object_m2'])
    require(equals and set(reference)==set(independent['references']),
            'actual_geometric_task_resolver_title_had_incorrect_allowed_source_scope_or_role_matches')
    if independent['target'] is not None:
        role_measurements(target,ref,cap,independent)
    if label=='rail_none':
        require(body['status']=='unknown' and fork['status']=='unknown' and fork['reason']=='unmatched_reference'
                and target['status']=='resolved' and role_value(target['selected'],cap)==independent['target']
                and ref['status']=='unmatched' and ref['selected'] is None and not w['images'] and not body.get('frames')
                and producer['work']['raster_completed']==0,
                'missing_true_east_reference_gives_a_misleading_resolved_role_or_image')
        return fork
    if label=='rail_literal_square':
        require(body['status']=='unknown' and fork['status']=='unknown'
                and fork['reason']=='unmatched_focal' and target['status']=='unmatched' and ref['status']=='not_evaluated'
                and target['selected'] is ref['selected'] is None
                and not w['images'] and not body.get('frames') and producer['work']['raster_completed']==0,
                'material_hole_or_L_outline_reinterpreted_as_a_two_metre_filled_square')
        return fork
    focus=body['facts']['focus']
    require(fork['status']=='resolved' and target['status']==ref['status']=='resolved'
            and role_value(target['selected'],cap)==independent['target']
            and role_value(ref['selected'],cap) in independent['winners']
            and actual['ordered_geometry_sha256']==focus['region_ref']['ordered_geometry_sha256']
            ==focus['nearest_surface']['witness']['ordered_geometry_sha256'],
            'image_object_reference_witness_or_current_stock_order_not_the_true_resolved_role')
    require(producer['work'].get('task_focus_rank_witness_reused') is True,
            'resolved_whole_surface_rank_not_used_for_the_reported_actual_active_observation_witness')
    return fork


def matched_capture(tcp,w,replay):
    span=w['receipt']
    candidates=[row['actual_stock_capture'] for row in tcp if row['actual_stock_capture'] is not None
        and (replay or span['started_ns']<=row['event']['started_ns']<=row['event']['stock_host_done_ns']<=span['closed_ns'])]
    body=w['body']
    bind=body.get('binding',{})
    state=bind.get('capture_state')
    if state is not None:
        candidates=[c for c in candidates if c['capture_state']==state and c['host_identity']['document_epoch']==bind['document_epoch']]
    if not replay:
        require(len(candidates)<=1,'actual_public_task_hits_multiple_stock_mesh_captures_in_one_reported_role_resolution')
    return candidates[-1] if candidates else None


def opened_files(root,wires,native_close,present):
    file=pin(root/'IMAGE_REOPEN.json')
    refs=read(file['path'])
    require(tuple(x['label'] for x in refs)==present,'actual_public_source_image_reference_close_readback_denominator_or_order_changed')
    for r in refs:
        w=wires[r['label']]
        match=[f for f in w['body']['frames'] if f['frame_identity']==r['frame_identity']]
        require(len(match)==len(w['images'])==1 and pin(r['png']['path'])==r['png']
                and r['method']=='direct_same_host_file_from_public_full_image_path'
                and Path(r['png']['path']).is_relative_to(root)
                and r['reopened_ns']>=w['receipt']['closed_ns'] and r['closed_slot_reopened_ns']>=native_close
                and r['png']['sha256']==match[0]['image_sha256']==r['native_mcp_content_sha256']
                and r['image_ref']==match[0]['image_ref'] and r['public_rpc_id']==w['receipt']['id']
                and Path(r['png']['path']).read_bytes()==w['images'][0],
                'authentic_same_bound_task_original_png_no_longer_readable_after_current_native_close')
    return {'receipt':file,'actual_same_host_png_paths':refs}


def custody_scope(folder,installed,ready,closed,mark,asset,replay):
    spawn=read(folder/'probed/SPAWN.json')
    end=read(folder/'probed/CLOSED.json')
    config=read(spawn['normal_production_config']['path'])
    term=read(folder/'HOST_EXIT.json')
    require(spawn['pid']==end['pid'] and end['process_exit']==end['trailing_bytes']==term['returncode']==0
            and spawn['started_ns']<=end['close_started_ns']<=end['closed_ns']
            and end['closed_from_public_eof'] and spawn['profile'] and (folder/'probed/TRAILING_STDOUT.bin').stat().st_size==0
            and Path(config['project_root']).resolve(strict=True)==Path(installed['installation']['path']).resolve(strict=True)
            and config['blender']['host']=='127.0.0.1' and config['blender']['port']==ready['port']
            and spawn['normal_production_config']==pin(spawn['normal_production_config']['path'])
            and spawn['installed_production_source']==pin(Path(installed['installation']['path'])/'human_eye_plugin/production_server.py')
            and all(k not in config for k in ('region_task_evidence','source_region_measurement'))
            and term['read_only_close']==closed and closed['raw_host_geometry_unchanged']
            and ready['initial_scope']==closed['restored_scope']==asset,
            'normal_actual_original_owned_or_loopback_stock_process_not_readonly_fixed_install_and_graceful_close')
    if replay:
        require(closed['read_only_replay'] and closed['closure_requested'] and closed['scenario']==asset
                and ready['asset']==mark['asset'],'offline_normal_production_stock_replay_cannot_claim_true_blender_source')
        close_ns=end['closed_ns']
    else:
        local=pin(folder/'input.blend')
        blender=read(folder/'BLENDER_SPAWN.json')
        require(blender['pid']==ready['pid']==term['pid']==closed['pid'] and closed['failure'] is None
                and local==ready['asset']==closed['asset_before']==closed['asset_after']
                and local['sha256']==mark['asset']['sha256']
                and closed['initial']==ready['initial_capture']==pin(folder/'initial_capture.json')
                and closed['final']==pin(closed['final']['path']),
                'owned_actual_original_blend_file_is_changed_wrong_instance_or_not_closed_normally')
        scene_source(read(closed['initial']['path']),mark,asset)
        scene_source(read(closed['final']['path']),mark,asset)
        close_ns=closed['close_ns']
    return {'original_production_spawn':pin(folder/'probed/SPAWN.json'),'original_production_close':pin(folder/'probed/CLOSED.json'),
            'original_host_exit':pin(folder/'HOST_EXIT.json'),'actual_final_source_close':pin(folder/'HOST_CLOSED.json'),
            'actual_walls_ns':end['closed_ns']-spawn['started_ns'],'last_actual_close_ns':close_ns}


CONTROL=('EXPLICIT_WARM','EXPLICIT_NO_IMAGE','CURRENT_REF','STALE_REF','LEGACY_RECOVERY')


def known_selector(which,capture,i):
    require(type(which) is dict and len(which)==1,'ordinary_explicit_control_names_anonymous_or_multiple_current_mesh_ambiguities')
    m=capture['meshes'][i]
    require(which=={'id':m['object_id']} or which=={'name':m['name']},
            'explicit_baseline_uses_a_different_object_from_independent_current_natural_task')


def warm_image(label,w,precursor,producer,capture,proof):
    real=w['body']['facts']['focus']
    earlier=precursor['wire']['body']['facts']['focus']
    capture_frame=flow.public_frame(w,precursor['folder'],capture,pin,proof['winning_current_object_index'],
                                    proof['source_triangle_index'])
    require(producer['work']['raster_completed']==0 and producer['work']['result_cache_hit']
            and producer['work']['frame_reuses']==1 and w['body']['image_delivery']['new_raster_attempts']==0
            and real['region_ref']==earlier['region_ref'] and real['sample']==earlier['sample']
            and w['images']==precursor['wire']['images']
            and capture_frame[0]['png']['sha256']==precursor['grade']['delivered']['PNG']['sha256'],
            'warm_legitimate_mode_changed_selected_source_or_claimed_new_geometry_without_actual_render/'+label)
    return {**precursor['grade'],'actual_rasters':0,'verified_reuse_of_prior_actual_original_png':True}


def rejected_prehost(w,observed,tcp,replay):
    rec=w['receipt']
    require(rec['rejected'] and w['body']['status']=='error' and w['body']['error']==REJECTION
            and not w['images'] and not w['body'].get('frames') and rec['id'] not in observed,
            'actual_installed_predecessor_did_not_reject_plain_language_before_entering_geometry_route')
    if not replay:
        require(all(not rec['started_ns']<=h['event']['started_ns']<=rec['closed_ns'] for h in tcp),
                'predecessor_plain_instruction_received_stock_host_access_before_its_actual_rejection')
    return {'actual_public_state':'prehistorical_explicit_only_instruction_rejection',
            'error':REJECTION,'actual_images':0,'host_geometry_commands':0,
            'original_tx':rec['tx'],'original_rx':rec['rx']}


def process_controls(folder,wires,observed,tcp,root_scope,seed,base_case,replay):
    own=seed['wire']['body']['facts']['focus']
    region=own['region_ref']
    result={}
    for label in CONTROL:
        w=wires[label]
        q=w['tx']['params']['arguments']
        expected_scope=matched_capture(tcp,w,replay)
        rec=w['receipt']
        p=observed.get(rec['id'])
        b=w['body']
        if label=='EXPLICIT_WARM':
            require(q==seed['wire']['tx']['params']['arguments'] and p is not None,
                    'real_warm_control_changed_current_literal_public_explicit_request')
            proof=full_source_proof(expected_scope,base_case,b)
            validated=warm_image(label,w,seed,p['producer'],expected_scope,proof)
        elif label=='EXPLICIT_NO_IMAGE':
            require(not q['include_image'] and q['query']==seed['wire']['tx']['params']['arguments']['query']
                    and p is not None and p['producer']['work']['raster_completed']==0 and not w['images']
                    and not b['frames'] and b['status']=='predicted' and b['facts']['focus']['region_ref']==region,
                    'explicit_legacy_no_image_disposition_lost_current_source_or_constructed_an_image')
            validated={'status':b['status'],'scope':b['binding']}
        elif label=='CURRENT_REF':
            task=b['task_result']
            require(q['query']['mode']=='source_region' and q['query']['region_ref']==region
                    and not q['include_image'] and task['status']=='complete' and task['region_ref']==region
                    and task['facts']['surface_proximity']['status']=='measured' and not w['images'],
                    'real_current_reference_continuation_did_not_match_prior_official_object_and_original_generation')
            validated={'status':task['status'],'source_result':task['facts']['surface_proximity']}
        elif label=='STALE_REF':
            require(q['query']['mode']=='source_region' and q['query']['region_ref']['document_epoch']!=region['document_epoch']
                    and not w['images'] and rec['rejected'] and b['status']=='error'
                    and b['error']=='source_region_ref_document_epoch_changed',
                    'foreign_pinned_original_reference_was_not_rejected_after_actual_new_current_scope')
            validated={'status':b['status'],'error':b['error']}
        else:
            recovery=q['query']
            require(recovery['mode']=='active_observation'
                    and recovery['objects']==seed['wire']['tx']['params']['arguments']['query']['objects']
                    and recovery['focus']=={'source_triangle_index':own['primary_source_triangle_index']}
                    and not q['include_image']
                    and b['status']=='predicted' and b['facts']['focus']['region_ref']==region
                    and p is not None and p['producer']['work']['raster_completed']==0 and not w['images'],
                    'ordinary_legacy_explicit_read_only_path_did_not_recover_after_original_old_ref_rejection')
            validated={'status':b['status'],'scope':b['binding']}
        result[label]={'verified':validated,'original_tx':rec['tx'],'original_rx':rec['rx']}
    return result


def actual_slot(root,asset,arm,folder,files,table,binding,*,replay):
    cfg,installed=official(root,arm)
    mark=binding['assets'][asset]
    result,wire_index,reg,ready,closed=(read(folder/f) for f in
        ('RESULT.json','WIRE_INDEX.json','REGISTERED.json','HOST_READY.json','HOST_CLOSED.json'))
    natural=CASES[asset]
    controls=tuple(s+'_EXPLICIT' for s in POSE_OK[asset])
    roster=(*natural,*controls,*(CONTROL if replay else ()))
    require(result['passed'] and not result['failures'] and result['replay_only']==replay
            and result['blender_started'] is not replay and result['actual_business_calls']==len(roster)
            and tuple(result['actual_business_labels'])==tuple(reg['public_business'])==roster
            and result['public_wire_calls']==len(wire_index)==len(roster)+2
            and result['scope']==reg['scope']==asset and reg['arm']==arm and result['model']==reg['models']==0
            and result['immutable_original_fixture']==mark['asset']
            and reg['installation']==cfg and reg['fixture']==files['asset_binding'],
            'actual_native_goal_roster_frozen_files_installation_or_public_scope_counts_do_not_match_original')
    name='FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json'
    require(reg['stage']==('qualify' if replay else 'run')
            and reg['freeze']==(None if replay else pin(root/'preflight'/name)),
            'actual_registered_native_cold_slot_started_on_unfrozen_algorithm_or_replay')
    lifecycle=custody_scope(folder,installed,ready,closed,mark,asset,replay)
    transitions=closed['controls' if replay else 'scope_controls']
    require(len(transitions)==1 and [(x['operation'],x['before'],x['after']) for x in transitions]==[('finish',asset,asset)],
            'observed_native_cold_asset_not_single_unchanged_input_or_never_closed')
    tcp=flow.stock_tcp(folder,closed,pin,read,replay=replay)
    require(all(r['event']['scenario']==asset and r['event']['command']=='capture' for r in tcp),
            'natural_role_scope_actual_stock_host_served_offscope_directory_or_extra_geometry_traversals')
    for row in tcp:
        require(row['actual_stock_capture'] is not None,'actual_active_observation_host_read_lacks_full_evaluated_geometry_receipt')
        scene_source(row['actual_stock_capture'],mark,asset)
    wires=flow.public_transactions(folder,wire_index,pin,read,installed['source_sha256'])
    require(tuple(k for k,w in wires.items() if w['tx']['method']=='tools/call')==roster,'actual_raw_ordinary_mcp_business_order_wrong')
    tool_list=wires['probed_TOOLS_LIST']['rx']['result']['tools']
    scene_observe=[tool for tool in tool_list if tool['name']=='human_eye_scene_observe']
    require(len(scene_observe)==1,
            'real_task_to_focus_replaced_normal_single_observation_tool_with_different_surface')
    describe=scene_observe[0]['description']
    require(('Supported Chinese geometry instructions' in describe)==(arm=='B')
            and 'Directory query=' in describe and 'actual surface' in describe,
            'same_public_tool_did_not_retain_legacy_description_and_bounded_language_extension')
    recorded=flow.verify_profile(folder,wires,pin,read,installed)
    observed=recorded['observed']
    cap=read(mark['original_capture']['path'])
    independent={label:oracle.exact_roles(cap,label,table['cases'][label]['expected'],geometry) for label in natural}
    results,cold,real_draws,called={},{},[],set()
    for label in natural:
        w=wires[label]
        no_hidden_roles(w,table['cases'][label]['arguments'])
        if arm=='A':
            results[label]=rejected_prehost(w,observed,tcp,replay)
            continue
        rec=w['receipt']
        private=observed.get(rec['id'])
        owned=matched_capture(tcp,w,replay) if w['body'].get('binding') else None
        require(not rec['rejected'],'candidate_public_task_input_rejected_instead_of_resolving_or_reporting_uncertainty')
        if owned is not None:
            called.add(label)
        scoped=task_scope(w,owned,independent[label],label,private['producer'] if private else None)
        row=None
        if label in POSE_OK[asset]:
            row=physical(arm,label,folder,w,private['producer'],owned,independent[label])
            cold[label]={'wire':w,'grade':row,'folder':folder}
            real_draws.extend((i+1,c['view']) for i,c in enumerate(row['constructed_frames']))
        results[label]={'resolved_actual':scoped,'charge':{'images':len(w['images']),'host_full_captures':int(label in called)},
                        'actually_original_physical_source':row,'original_tx':rec['tx'],'original_rx':rec['rx'],
                        'private_original':None if private is None else private['file']}
    explicit={}
    for name,label in zip(POSE_OK[asset],controls,strict=True):
        w=wires[label]
        rec=w['receipt']
        args=w['tx']['params']['arguments']
        q=args['query']
        c=matched_capture(tcp,w,replay)
        require(c is not None and not rec['rejected'] and 'task_instruction' not in args and args['include_image'] is True
                and q['mode']=='active_observation' and len(q['objects'])==1 and q['focus']['task_region']['relation']=='nearest_surface',
                'ordinary_explicit_independent_positive_control_did_not_follow_preexisting_native_product_tool')
        i=independent[name]['target']
        j,=independent[name]['winners']
        known_selector(q['objects'][0],c,i)
        known_selector(q['focus']['task_region']['reference'],c,j)
        call=observed[rec['id']]
        p=call['producer']
        called.add(label)
        if p['work']['raster_completed']:
            score=physical(arm,label,folder,w,p,c,independent[name])
            real_draws.extend((k+1,r['view']) for k,r in enumerate(score['constructed_frames']))
        else:
            require(arm=='B' and name in cold,'explicit_baseline_got_no_actual_original_active_witness')
            score=warm_image(label,w,cold[name],p,c,full_source_proof(c,independent[name],w['body']))
        explicit[label]={'wire':w,'grade':score,'folder':folder}
    legacy=process_controls(folder,wires,observed,tcp,asset,explicit[controls[0]],independent[POSE_OK[asset][0]],replay) if replay else None
    if replay:
        called.update(CONTROL)
    require(len(tcp)==len(called),'actual_host_capture_ledger_disagrees_with_those_admitted_natural_or_explicit_requests')
    logfile=pin(folder/'probed/audit.jsonl')
    events=[json.loads(l) for l in Path(logfile['path']).read_bytes().splitlines()]
    draws=[(x['attempt'],x['view_name']) for x in events if x['event']=='active_observation_render_attempt']
    require(draws==real_draws,'actual_original_render_attempt_work_not_the_count_of_closed_full_scene_frames')
    all_pngs=tuple(label for label,w in wires.items() if w['images'])
    images=opened_files(folder,wires,lifecycle['last_actual_close_ns'],all_pngs)
    require(len(all_pngs)==result['originals_reopened'],'not_all_actual_public_frame_owners_reopen_after_real_protocol_close')
    return {'passed':True,'asset':asset,'arm':arm,'formal_Blender':int(not replay),'model_calls':0,'actual_rasters':len(draws),
            'actual_public_business_calls':len(roster),'actual_public_wire_calls':len(wire_index),'actual_stock_tcp_calls':len(tcp),
            'complete_slot_ns':result['complete_slot_ns'],'actual_original_result':pin(folder/'RESULT.json'),
            'actual_original_wire':pin(folder/'WIRE_INDEX.json'),'installed_source_sha256':installed['source_sha256'],
            'natural_tasks':results,'explicit_positive_controls':{k:v['grade'] for k,v in explicit.items()},
            'legacy_replay_controls':legacy,'independent_geometry':independent,
            'ordinary_original_full_scene_frames_after_close':images,'original_runtime_custody':lifecycle,
            'original_private_evidence':recorded['raw_receipt'],'actual_render_audit':logfile,
            'native_worker_wire':{'transport':'stock_BlenderMCPHost_loopback_TCP','calls':len(tcp),
               'TX_bytes':sum(r['event']['tx']['bytes'] for r in tcp),'RX_bytes':sum(r['event']['rx']['bytes'] for r in tcp)},
            'tool_directory_sha256':dense.prev.base.old.fingerprint(tool_list),
            'unchanged_companion_tools_sha256':dense.prev.base.old.fingerprint(
                [tool for tool in tool_list if tool['name']!='human_eye_scene_observe'])}


def source_pins():
    return {'audit_script':pin(__file__),'oracle':pin(oracle.__file__)}


def correct_totals(rows):
    return {name:sum(x[name] for x in rows.values()) for name in
            ('actual_rasters','actual_public_business_calls','actual_public_wire_calls','actual_stock_tcp_calls','formal_Blender','model_calls')}


def paired_outcome(rows):
    witnessed=[]
    unbound=[]
    fixtures=[]
    for asset,labels in CASES.items():
        a,b=(rows[f'{asset}_{x}'] for x in 'AB')
        require(a['unchanged_companion_tools_sha256']==b['unchanged_companion_tools_sha256'],
                'natural_task_replaced_unrelated_public_tool_contract')
        for label in labels:
            first=a['natural_tasks'][label]
            second=b['natural_tasks'][label]
            require(first['host_geometry_commands']==first['actual_images']==0 and first['error']==REJECTION,
                    'A_does_not_preserve_original_public_rejection')
            if label in POSE_OK[asset]:
                x=a['explicit_positive_controls'][label+'_EXPLICIT']
                y=second['actually_original_physical_source']
                require(x['nearest']['distance_sq_m2']==y['nearest']['distance_sq_m2']
                        and y['delivered']['winning_source_pixels']>=16,
                        'natural_task_current_distance_differs_from_independent_original_explicit_measurement')
                witnessed.append(label)
                fixtures.append({'label':label,'B_png_same_as_A_explicit':x['delivered']['PNG']['sha256']==y['delivered']['PNG']['sha256'],
                                 'A_explicit':x['delivered']['PNG'],'B_natural':y['delivered']['PNG'],
                                 'exact_gap_squared_m2':y['nearest']['distance_sq_m2'],
                                 'B_actual_source_pixels':y['delivered']['winning_source_pixels']})
            else:
                require(second['resolved_actual']['status']=='unknown'
                        and second['charge']['images']==0 and second['actually_original_physical_source'] is None,
                        'nonexistent_or_unmatched_task_role_issued_false_optical_evidence')
                unbound.append(label)
    return {'resolved_and_current_source_owned':witnessed,
            'safely_unresolved':unbound,'predecessor_explicit_controls_vs_actual_natural':fixtures}


def require_rejects(fn,reason):
    try:
        fn()
    except (ValueError,KeyError):
        return
    raise ValueError(reason)


def checks(files,binding):
    cap=read(binding['assets']['rail']['original_capture']['path'])
    incorrect={**cap,'meshes':list(reversed(cap['meshes']))}
    require_rejects(lambda:scene_source(incorrect,binding['assets']['rail'],'rail'),
                    'original_raw_native_ordinal_swapping_not_rejected')
    fake=load(Path(__file__).with_name('freeze.py'),'strict_independent_receipt_checks')
    for invalid in (b'{"passed":true',b'{"passed":false,"passed":true}',b'{"v":NaN}'):
        require_rejects(lambda:fake.decode(invalid),'ambiguous_truncated_or_nonfinite_receipt_passed')
    return {'wrong_stock_original_order_rejected':True,'three_truncated_duplicate_nonfinite_receipts_rejected':True,
            'actual_verified_stock_input':files['stock']}


def independent_synthetic(root):
    control=root/'preflight/product_controls'
    path=control/'controls_final/B'
    design=read(control/'controls.json')
    receipt=read(path/'RESULT.json')
    close=read(path/'CHILD_CLOSE.json')
    captured=read(path/'CAPTURE.json')['scenarios']
    requests={q['label']:q for q in design['requests']}
    require(receipt['passed'] and receipt['closed_process_exit']==0 and receipt['source_host_closed']
            and close['source_host_closed'] and receipt['formal_Blender']==receipt['model_calls']==0
            and receipt['capture_sha256']==digest(path/'CAPTURE.json') and set(captured)==set(design['captures'])
            and set(receipt['cases'])==set(requests),
            'derived_grammar_occurrence_tie_and_surface_order_assays_were_not_actual_closed_stdio')
    data={}
    standard=None
    for label,request in requests.items():
        args=read(path/label/'TX.bin')['params']['arguments']
        rx=read(path/label/'RX.bin')
        if label=='conflicting_roles':
            packet=rx['result']
            require(packet['isError'] and len(packet['content'])==1 and packet['content'][0]['type']=='text',
                    'explicit_role_conflict_produced_a_non_error_or_image')
            body,images=json.loads(packet['content'][0]['text']),[]
        else:
            body,images=view.old.public_payload(rx)
        entry=receipt['cases'][label]
        task=body.get('facts',{}).get('task_focus')
        cap=captured[request['asset']]
        meshes=cap['meshes']
        require(cap['meshes']==design['captures'][request['asset']]['meshes'] and args==request['arguments'],
                'derived_false_positive_aabb_rank_or_tie_test_source_did_not_enter_actual_installed_handler')
        if label in ('conflicting_roles','unsupported_extra'):
            require(not images and entry['host_reads']==entry['actual_rasters']==0
                    and ((label=='conflicting_roles' and rx['result']['isError'])
                    or (label=='unsupported_extra' and body['status']=='unknown' and task['reason']=='unsupported_instruction')),
                    'unadmitted_or_conflicting_literal_found_focal_role_or_raster')
        else:
            boxes=[oracle.bounds(m) for m in meshes]
            focal=[i for i,b in enumerate(boxes) if oracle.extent(b)==(2,2,0)]
            if label=='focal_tie':
                require(len(focal)==2 and body['status']=='unknown' and task['reason']=='ambiguous_focal'
                        and task['focal']['status']=='ambiguous' and task['reference']['status']=='not_evaluated'
                        and set(task['focal']['tied_object_indices'])==set(role_list(task['focal'],cap))==set(focal)
                        and task['focal']['selected'] is task['reference']['selected'] is None
                        and entry['host_reads']==1 and entry['actual_rasters']==0 and not images,
                        'duplicate_geometric_focal_was_resolved_by_name_or_source_order')
            else:
                i,=focal
                refs=[j for j,b in enumerate(boxes) if oracle.extent(b)==(1,11,6) and b[0][1]<boxes[i][0][0]]
                exacts={j:geometry.exact_nearest(meshes[i],meshes[j]) for j in refs}
                d=min(r[0] for r in exacts.values())
                wins=[j for j,(distance,_) in exacts.items() if distance==d]
                truth={'target':i,'comparisons':{meshes[j]['name']:str(x[0]) for j,x in exacts.items()}}
                if task is not None:
                    require(task['focal']['status']=='resolved' and role_list(task['focal'],cap)==[i]
                            and role_value(task['focal']['selected'],cap)==i and set(role_list(task['reference'],cap))==set(refs),
                            'current_synthetic_id_or_strict_axis_touch_focal_filter_not_geometrically_valid')
                    role_measurements(task['focal'],task['reference'],cap,truth)
                if label=='reference_tie':
                    require(len(wins)==2 and body['status']=='unknown' and task['reason']=='ambiguous_reference'
                            and task['reference']['status']=='ambiguous'
                            and set(task['reference']['tied_object_indices'])==set(wins)
                            and task['reference']['selected'] is None and entry['host_reads']==1
                            and entry['actual_rasters']==0 and not images,
                            'equal_true_reference_surfaces_chosen_by_order_or_emitted_fake_visible_sample')
                else:
                    j,=wins
                    if task is not None:
                        require(task['reference']['status']=='resolved' and role_value(task['reference']['selected'],cap)==j,
                                'synthetic_actual_nearest_surface_lost_to_bbox_wrong_renamed_object_or_role_id')
                    p=read(path/label/'PRODUCER.json')
                    witness={**truth,'winners':[j],'distance_sq_m2':str(d),'source_row_pairs':{str(j):sorted(exacts[j][1])}}
                    focus=full_source_proof(cap,witness,body)
                    view.public_nearest(cap,p,body,focus)
                    require(body['status']=='complete' and len(images)==1 and d==oracle.F(1,4)
                            and any(distance>d and boxes[k][0][1]>boxes[j][0][1] for k,(distance,_) in exacts.items()),
                            'actual_near_bbox_vs_far_surface_control_inequality_is_missing')
                    if label=='rank':
                        standard=(i,j,images[0])
                    if label=='rank_warm':
                        require((i,j,images[0])==standard and entry['actual_rasters']==0,
                                'repeat_natural_synthetic_did_not_reuse_original_bound_image')
                    if label=='rank_variant':
                        require((i,j)!=standard[:2] and images[0]==standard[2] and set(m['object_id'] for m in meshes).isdisjoint(
                            m['object_id'] for m in captured['rank']['meshes']),
                            'units_rephrase_rename_and_reorder_control_borrowed_original_role_owner_or_view')
        data[label]={'state':body['status'],'reason':task['reason'] if task else body.get('error'),
                     'TX':pin(path/label/'TX.bin'),'RX':pin(path/label/'RX.bin'),
                     'actual_rasters':entry['actual_rasters'],'host_reads':entry['host_reads']}
    return {'source_developer_endpoint':pin(path/'RESULT.json'),'close':pin(path/'CHILD_CLOSE.json'),
            'captured_controls':pin(path/'CAPTURE.json'),'actual_controls':data}


def natural_mode_controls(root,table,binding):
    path=root/'preflight/product_controls/natural_final2/B'
    result=read(path/'RESULT.json')
    close=read(path/'CHILD_CLOSE.json')
    _,installation=official(root,'B')
    parts={a['path']:a['sha256'] for a in installation['source_manifest']}
    require(result['closed_process_exit']==0 and close['source_host_closed']
            and all(result[key]['sha256']==parts['human_eye_plugin/'+Path(result[key]['path']).name]
                    for key in ('runtime_source','runtime_raster_source','runtime_mcp_source')),
            'natural_mode_replay_is_not_exact_source_installed_later_or_did_not_close')
    cap=read(binding['assets']['rail']['original_capture']['path'])
    proof=oracle.exact_roles(cap,'rail_panel',table['cases']['rail_panel']['expected'],geometry)
    original=table['cases']['rail_panel']['arguments']
    modes={}
    first=None
    for label in ('rail_panel','rail_panel_WARM','rail_panel_NO_IMAGE','rail_panel_BRIEF'):
        args=read(path/label/'TX.bin')['params']['arguments']
        body,images=view.old.public_payload(read(path/label/'RX.bin'))
        p=read(path/label/'PRODUCER.json')
        expected=original.copy()
        if label.endswith('_NO_IMAGE'):
            expected['include_image']=False
        if label.endswith('_BRIEF'):
            expected['response_detail']='brief'
        require(args==expected and p['work']['raster_completed']==result['cases'][label]['actual_rasters'],
                'natural_mode_offline_control_sneaked_role_or_camera_or_did_not_validate_work')
        fork=body['facts']['task_focus']
        require(fork['status']=='resolved' and role_value(fork['focal']['selected'],cap)==proof['target']
                and role_value(fork['reference']['selected'],cap) in proof['winners'],
                'brief_warm_or_noimage_natural_reply_loses_current_task_roles')
        if label=='rail_panel':
            require(body['status']=='complete' and len(images)==1 and p['work']['raster_completed']>=1,
                    'natural_mode_original_full_request_lacks_valid_current_image')
            first=body['frames'][0]['frame_identity'],images[0]
        elif label.endswith('_NO_IMAGE'):
            require(body['status']=='predicted' and not images and not body['frames'] and p['work']['raster_completed']==0
                    and body['facts']['focus']['sample'] is None,'natural_noimage_request_constructs_new_image_or_fake_optics')
        else:
            require(body['status']=='complete' and len(images)==1 and p['work']['raster_completed']==0
                    and p['work']['frame_reuses']==1 and (body['frames'][0]['frame_identity'],images[0])==first,
                    'actual_same_natural_role_brief_or_warm_reply_not_reusing_original_current_sample')
        modes[label]={'original_TX':pin(path/label/'TX.bin'),'original_RX':pin(path/label/'RX.bin'),
                      'actual_status':body['status'],'actual_rasters':p['work']['raster_completed']}
    return {'original_close':pin(path/'CHILD_CLOSE.json'),'original_process':pin(path/'RESULT.json'),'modes':modes}


def qualify(root):
    files,table,binding,_=current(root)
    replay=root/'preflight/production_replay_qualification'
    rows={f'{asset}_{arm}':actual_slot(root,asset,arm,replay/f'{asset}_{arm}',files,table,binding,replay=True)
          for asset in CASES for arm in 'AB'}
    return {'passed':True,'evidence_class':'installed_production_stdio_and_closed_loopback_stock_replay_zero_Blender',
            'arms':rows,'cross_arm':paired_outcome(rows),'fixture':files,'acknowledgment_controls':checks(files,binding),
            'synthetic_controls':independent_synthetic(root),'natural_mode_controls':natural_mode_controls(root,table,binding),
            **correct_totals(rows),**source_pins()}


def gate(root,arm,files):
    base=root/'preflight'
    name='FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json'
    frozen=pin(base/name)
    data=read(frozen['path'])
    marks=data['inputs']
    require(data['batch']==BATCH and data['stage']==('baseline' if arm=='A' else 'candidate')
            and data['limits']=={'native_slots':4,'model_calls':0,'actual_rasters_per_request':2,'additional_local_points':64}
            and data['asset_binding']==files['asset_binding'] and data['task_matrix']==files['matrix']
            and official(root,'A')[0]==data['baseline_installation']
            and official(root,'B')[0]==data['candidate_installation']
            and all(row in marks for row in source_pins().values())
            and all(pin(row['path'])==row for row in marks),
            'actual_original_native_admission_does_not_pin_current_tasks_installed_paths_independent_verifier_and_budgets')
    return frozen,data


def formal_a(root,asset):
    files,table,binding,_=current(root)
    frozen,_=gate(root,'A',files)
    slot=root/'slots'/f'{asset}_A'
    row=actual_slot(root,asset,'A',slot,files,table,binding,replay=False)
    return {**row,'formal_A_freeze':frozen,'fixture':files,**source_pins(),
            'closed_slot_original_manifest':past.closed_inventory(slot)}


def preserve_a(root,asset,base,candidate,files):
    name=root/'preflight'/f'A_{asset.upper()}_AUDIT.json'
    keep=pin(name)
    require(candidate['baseline_audits'][asset]==keep and keep in candidate['inputs'],
            'candidate_freeze_omits_the_original_closed_baseline_independent_verdict')
    entry=read(keep['path'])
    owned=root/'slots'/f'{asset}_A'
    require(entry['passed'] is True and entry['arm']=='A' and entry['asset']==asset
            and entry['formal_Blender']==1 and entry['model_calls']==0 and entry['fixture']==files
            and entry['formal_A_freeze']==base and all(entry[k]==v for k,v in source_pins().items())
            and entry['actual_original_result']==pin(owned/'RESULT.json')
            and entry['closed_slot_original_manifest']==past.closed_inventory(owned),
            'accepted_actual_cold_A_source_or_original_binary_artifacts_changed_after_independent_assessment')
    return entry,keep


def formal_ab(root):
    files,table,binding,_=current(root)
    base,_=gate(root,'A',files)
    frozen,candidate=gate(root,'B',files)
    require(candidate['baseline_freeze']==base and base in candidate['inputs']
            and set(candidate['baseline_audits'])==set(CASES),'candidate_not_bound_to_both_actual_closed_A_run_receipts')
    rows={}
    retained={}
    for asset in CASES:
        rows[f'{asset}_A'],retained[asset]=preserve_a(root,asset,base,candidate,files)
        rows[f'{asset}_B']=actual_slot(root,asset,'B',root/'slots'/f'{asset}_B',files,table,binding,replay=False)
    return {'passed':True,'arms':rows,'cross_arm':paired_outcome(rows),'fixture':files,'actual_A_audits_reused':retained,
            'exact_candidate_freeze':frozen,**correct_totals(rows),**source_pins()}


def encoder(value):
    if isinstance(value,np.generic):
        return value.item()
    raise TypeError(f'Unexpected artifact type {type(value).__name__}')


def save(output,value):
    strict=load(Path(__file__).with_name('freeze.py'),'strict_independent_receipt_writer')
    raw=(json.dumps(value,default=encoder,sort_keys=True,allow_nan=False,ensure_ascii=False,indent=2)+'\n').encode('utf8')
    full=strict.decode(raw)
    require(full['passed'] is True,'refuse_to_publish_empty_or_partial_independent_pass')
    with output.open('xb') as f:
        f.write(raw)
    require(output.read_bytes()==raw and strict.decode(output.read_bytes())==full,
            'serialized_complete_independent_JSON_differs_from_closed_readback')
    return pin(output)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    cli.add_argument('phase',choices=('calibrate','qualify','rail_A','assembly_A','AB'))
    cli.add_argument('output',type=lambda p:Path(p).resolve())
    job=cli.parse_args()
    require(job.output.is_relative_to(job.root) and not job.output.is_relative_to(job.root/'review/admin'),
            'acceptance_receipt_must_be_in_current_authorized_batch')
    bind(job.root)
    if job.phase in ('rail_A','assembly_A'):
        result=formal_a(job.root,job.phase[:-2])
    else:
        result={'calibrate':calibration,'qualify':qualify,'AB':formal_ab}[job.phase](job.root)
    print(json.dumps(save(job.output,result),ensure_ascii=False),flush=True)
