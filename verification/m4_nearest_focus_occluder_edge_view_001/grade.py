"""Use one frozen rubric for installed software and original native evidence."""

import argparse
from fractions import Fraction as F
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import math
from pathlib import Path

import numpy as np


BATCH='M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'
PREVIOUS='M4-NEAREST-FOCUS-TASK-GEOMETRY-001'
PLAN='20ed8e49b8b2df534811cc9597a87c2e6725daea59c552fdda2bba6f579779c8'
A_COMMIT='6cd7456c7defab4082ca45dcd89d5e470e357034'
A_RUNTIME='90608258f1b6881cd2d999f97227f6326c794e4c761b3a4f467658173f169f40'
A_WHEEL='be8c629b6fc657cd611e002589a702cab16271ddb8feda62bf28576ba14a94b5'
FROZEN_GRADE='b7be5200e182989ef77b6c254996f891b3d92eacd466990809566c179737f944'
FROZEN_GEOMETRY='28448343570bef87e412647df3322469f7ce3cc6da6c10817ef08a0b6d613682'
REPORT_DENSE='6b2876cef7c017549d18d50173b2161dba6c24b34fc64875d4a2b9474e54c19f'
INPUT_DENSE='ed0b76fbaad5f08379d0b23971ed124ffcc3124c3aad48497702e24272344cbe'
STOCK_HOST='395a8982905cd2220a754369b5e15e5d9cb4f4ff8d56b3ec7ef0449765ff1cc3'
DEFAULT='r02'
PRIMARY=(DEFAULT,'ROTATED','CLOSED','THICK_COVER','SELF_OCCLUSION','VISIBLE')
ORDER=(DEFAULT,DEFAULT+'_WARM',DEFAULT+'_NO_IMAGE',*PRIMARY[1:])
OCCLUDED=('CLOSED','SELF_OCCLUSION')
RASTERS=11
CAL='edge_view_calibration'
SOFTWARE='occluder_edge_view_product_controls/owned_call_replay'


def load(path,name):
    spec=spec_from_file_location(name,path)
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def bind(root):
    global previous, oracle, prior, wire, old, region, pixel, frame_geometry, require, pin, read, emit
    past=root.parent/PREVIOUS
    frozen=past/'postflight/frozen_sources/verification/m4_nearest_focus_task_geometry_001'
    if digest(frozen/'grade.py')!=FROZEN_GRADE or digest(frozen/'geometry_oracle.py')!=FROZEN_GEOMETRY:
        raise ValueError('previous_same_host_source_or_frame_verifier_drifted')
    previous=load(frozen/'grade.py','sealed_previous_scope_proof')
    previous.bind(past)
    oracle=load(Path(__file__).with_name('contour_oracle.py'),'new_exact_contour_source_oracle')
    prior,wire,old,region,pixel,frame_geometry=(previous.prior,previous.older,previous.old,previous.base,
                                                previous.pixel,previous.oracle)
    require,pin,read,emit=oracle.require,previous.pin,previous.read,previous.emit
    for module in (prior,prior.last,wire):
        module.DEFAULT,module.PRIMARY,module.ORDER,module.RASTERS=DEFAULT,PRIMARY,ORDER,RASTERS
    wire.A_COMMIT,wire.A_RUNTIME,wire.A_WHEEL=A_COMMIT,A_RUNTIME,A_WHEEL
    wire.live_source=live_source
    wire.grade_case_entry=grade_case_entry
    wire.loc.describe_geometry=lambda d:d
    wire.read=prior.last.read=read


def case_key(label):
    return label.removesuffix('_WARM').removesuffix('_NO_IMAGE')


def check_installed_hosts(root):
    entries={}
    for arm in 'AB':
        path=(root.parent/PREVIOUS if arm=='A' else root)/'preflight/INSTALL_CUSTODY.json'
        receipt=read(path)
        local='human_eye_plugin/blender_host.py'
        source=pin(Path(receipt['installation']['path'])/local)
        require(source['sha256']==STOCK_HOST and [row['sha256'] for row in receipt['source_manifest'] if row['path']==local]==[STOCK_HOST]
                and (arm=='B' or receipt['candidate_commit']==A_COMMIT and receipt['source_sha256']==A_RUNTIME
                     and receipt['wheel']['sha256']==A_WHEEL),'actual_installed_stock_object_generation_or_order_contract_changed/'+arm)
        entries[arm]={'receipt':pin(path),'stock_blender_host':source,'runtime_sources':receipt['source_sha256']}
    return entries


def inputs(root):
    fixture_dir=root/'preflight/fixture'
    items={'blend':'main.blend','asset_binding':'ASSET_BINDING.json','requests':'REQUESTS.json',
           'truth':'TRUTH.json','source':'CURRENT_SOURCE.json'}
    fixture={k:pin(fixture_dir/v) for k,v in items.items()}
    raw,truth,authored=(read(fixture[k]['path']) for k in ('requests','truth','source'))
    require(root.name==BATCH and digest(root/'review/PLAN.md')==digest(root/'preflight/ADMIN_PLAN.md')==PLAN
            and truth['asset_sha256']==fixture['blend']['sha256'] and tuple(row['label'] for row in raw)==ORDER
            and authored['default_scenario']==DEFAULT and set(authored['scenarios'])==set(PRIMARY),
            'authoritative_public_plan_or_fixture_registration_changed')
    archived=root.parent/PREVIOUS/'review/admin'
    r02=pin(archived/'holdout_inputs/r02.json')
    limits=pin(archived/'LIMITS_REVIEW.json')
    require(r02['sha256']==INPUT_DENSE and limits['sha256']==REPORT_DENSE,'prior_actual_dense_r02_ordered_source_changed')
    sealed=read(r02['path'])
    require(len(sealed['capture']['meshes'])==21 and sum(len(m['faces']) for m in sealed['capture']['meshes'])==6162,
            'prior_dense_fixture_was_not_exact_21_objects_6162_faces')
    stock_index=pin(fixture_dir/'STOCK_CAPTURE_INDEX.json')
    stock=read(stock_index['path'])
    assets=read(fixture['asset_binding']['path'])
    require(previous.same_pin(assets['stock_capture_index'],stock_index) and stock['default_scenario']==DEFAULT
            and set(stock['scenarios'])==set(PRIMARY), 'current_shipped_stock_host_capture_index_not_part_of_fixture')
    for label,row in stock['scenarios'].items():
        actual=pin(fixture_dir/'stock_capture'/f'{label}.json')
        current=read(actual['path'])
        m=authored['scenarios'][label]
        require(previous.same_pin(row['raw'],actual) and oracle.persistent_sha(current)==row['capture_geometry_sha256']
                ==m['stock_normalized_geometry_sha256'] and [[q['name'],q['object_id']] for q in current['meshes']]
                ==m['stock_order']==row['stock_order'], 'actual_reopened_shipped_stock_order_or_full_source_mismatch/'+label)
    return fixture,truth,raw,authored,{'r02':r02,'limit_study':limits,'original':sealed,'stock_index':stock_index}


def live_source(capture,native,truth,archive,label):
    require(capture['source']=='blender' and capture['unit']=='m' and capture['coordinate_frame']=='world'
            and capture['host_identity']['capture_scope']=='complete_scene_meshes' and native['scale_length']==1,
            'replay_or_native_source_is_not_independent_complete_current_mesh_world')
    display=previous.thin.side_map(capture)
    order=oracle.scene_binding(capture,native,display,label)
    require([[r['object_name'],r['object_id']] for r in order]==native['stock_order']
            and oracle.persistent_sha(capture)==native['stock_normalized_geometry_sha256'],
            'actual_stock_order_or_complete_capture_is_different_from_true_prefreeze_host_reopen/'+label)
    case=truth['cases'][label]
    oid,target=old.named(capture,case['target'])
    rid,reference=old.named(capture,case['reference'])
    gap,pairs=oracle.exact_nearest(target,reference)
    winner,=case['expected_source_triangle_indices']
    expected_gap=case.get('distance_squared_m_exact')
    require(any(a==winner for a,b in pairs) and (expected_gap is None or F(expected_gap)==gap),
            'frozen_winning_source_not_independent_exact_global_nearest/'+label)
    if label==DEFAULT:
        old_by={row['name']:row for row in archive['original']['capture']['meshes']}
        old_visible=previous.thin.side_map(archive['original']['capture'])
        require(len(capture['meshes'])==21 and sum(len(row['faces']) for row in capture['meshes'])==6162
                and set(old_by)=={row['name'] for row in capture['meshes']} and gap==F(3218,1024)
                and all(m['vertices']==old_by[m['name']]['vertices'] and m['faces']==old_by[m['name']]['faces']
                        and display[m['object_id']]==old_visible[old_by[m['name']]['object_id']]
                        for m in capture['meshes']), 'new_primary_r02_world_pose_or_original_source_rows_changed')
    if label not in (DEFAULT,'VISIBLE'):
        control_geometry(capture,archive['original']['capture'],case,label)
    return {label:{'current_actual_source_order':order,'winning_current_object_index':oid,
                   'reference_current_object_index':rid,'source_triangle_index':winner,
                   'exact_gap_squared_m2':str(gap),'legal_nearest_source_pairs':sorted(pairs)}}


def control_geometry(capture,archive,case,label):
    suffix=' '+label.lower()
    map_names={m['name']:m for m in capture['meshes']}
    require(len(map_names)==len(archive['meshes'])+(label=='CLOSED') and
            previous.same_pin(case['shape_origin'],pin(case['shape_origin']['path'])) and case['shape_origin']['sha256']==INPUT_DENSE,
            'control_no_longer_same_original_dense_assembly_geometry_family/'+label)
    for former in archive['meshes']:
        name=former['name']
        m=map_names[name+suffix]
        points=former['vertices']
        changed=(label=='THICK_COVER' and name=='M4_Far_00') or (label=='SELF_OCCLUSION' and name=='S034')
        if label=='ROTATED':
            points=[[previous.thin.float32(v) for v in (2-y,x-1+(.125 if name=='M4_Far_00' and i in range(289,293) else 0),z)]
                    for i,(x,y,z) in enumerate(points)]
        require(m['vertices'][:len(points)]==points and m['faces'][:len(former['faces'])]==former['faces']
                and (changed or (m['vertices'],m['faces'])==(points,former['faces'])),
                'formal_rotation_kept_wrong_world_orientation_or_other_control_changed_historical_source_rows/'+name)
    selected=map_names[case['target']]
    z=oracle.triangle(selected,0)[0][2]
    if label=='THICK_COVER':
        thick=map_names[case['roof_owner']]
        bounds=oracle.box_closed(thick,range(512,524))
        require(len(thick['faces'])==524 and bounds[2][0]-z==F(1,16) and bounds[2][1]-z==F(1,8),
                'thick_control_does_not_retain_original_roof_plus_closer_linked_solid')
    elif label in OCCLUDED:
        closed=selected if label=='SELF_OCCLUSION' else map_names['Opaque enclosure']
        require(len(closed['faces'])==12,'control_shell_has_missing_or_extra_current_faces')
        bounds=oracle.box_closed(closed,range(12))
        target=oracle.triangle(selected,0)
        if label=='SELF_OCCLUSION':
            require(all(p[2]==bounds[2][0] for p in target),'same_object_case_target_no_longer_on_the_actual_lower_cage_face')
        else:
            require(all(all(lo<x<hi for x,(lo,hi) in zip(p,bounds,strict=True)) for p in target),
                    'closed_case_original_task_source_not_actually_inside_closed_display_enclosure')


def public_nearest(capture,producer,body,source):
    require(body['facts']['focus']==producer['facts']['focus'], 'public_focus_not_same_retained_producer')
    focus=body['facts']['focus']
    near=focus['nearest_surface']
    witness=near['witness']
    instances=capture['host_identity']['object_instances']
    meshes=capture['meshes']
    ordered=[{'host_id':m['object_id'],'instance_id':instances[m['object_id']],
              'vertices':m['vertices'],'faces':m['faces']} for m in meshes]
    r=focus['region_ref']
    context=body['binding']
    generation={k:capture['capture_state'][k] for k in ('instance_id','epoch','revision')}
    require(near['status']=='measured' and witness['ordered_geometry_sha256']==old.fingerprint(ordered)
            and witness['ordered_geometry_sha256']==r['ordered_geometry_sha256']
            and context['capture_state']==capture['capture_state'] and context['scene_revision']==capture['revision']
            and r['document_epoch']==capture['host_identity']['document_epoch'] and r['capture_generation']==generation
            and r['region_id']=='source-region:'+old.fingerprint({k:v for k,v in r.items() if k!='region_id'}),
            'public_nearest_false_document_scope_or_ordered_sources')
    oi,ri=(source[k] for k in ('winning_current_object_index','reference_current_object_index'))
    ta,ref=meshes[oi],meshes[ri]
    winner=source['source_triangle_index']
    require(focus['primary_source_triangle_index']==winner==witness['a']['source_triangle_index']
            and focus['task_source_triangle_indices']==r['source_triangle_indices']==[winner]
            and r['host_id']==ta['object_id'] and r['instance_id']==instances[ta['object_id']]
            and focus['reference']['host_id']==ref['object_id'] and focus['reference']['instance_id']==instances[ref['object_id']],
            'nearest_or_focus_wrong_current_task_object_or_source_row')
    pair=[]
    world=[]
    for key,mesh in zip(('a','b'),(ta,ref),strict=True):
        q=witness[key]
        row=q['source_triangle_index']
        point=oracle.point(q['point_m'])
        require(type(row) is int and 0<=row<len(mesh['faces']) and q['host_id']==mesh['object_id']
                and q['instance_id']==instances[mesh['object_id']] and oracle.inside(point,oracle.triangle(mesh,row)),
                'published_nearest_endpoint_not_on_bound_actual_original_face/'+key)
        pair.append(row)
        world.append(point)
    length=oracle.norm_sq(oracle.sub(*world))
    require(length==F(source['exact_gap_squared_m2']) and tuple(pair) in source['legal_nearest_source_pairs']
            and math.isclose(near['distance_m'],math.sqrt(float(length)),rel_tol=2e-15,abs_tol=1e-15),
            'published_current_point_pair_is_not_exact_global_nearest')
    normal=np.asarray(oracle.cross(oracle.sub(oracle.triangle(ta,winner)[1],oracle.triangle(ta,winner)[0]),
                                   oracle.sub(oracle.triangle(ta,winner)[2],oracle.triangle(ta,winner)[0])),dtype=np.float64)
    normal/=np.linalg.norm(normal)
    require(np.allclose(focus['front_normal_world'],normal,rtol=0,atol=2e-13),'actual_look_winding_changed')
    return {'points_world_m_exact':[list(map(str,p)) for p in world],'source_rows':pair,
            'distance_sq_m2':str(length),'distance_m':near['distance_m'],'front_normal_world':normal.tolist()}


def basic_probe(arm,label,producer,checks):
    work=producer['work']
    selection=producer['stages'].get('focus_view_direction_selection')
    local=0
    if len(checks)==2 and not label.endswith('_WARM'):
        require(selection is not None,'no_actual_selection_stage_before_second_raster')
        votes=selection['votes']
        require(selection['grid_size']==8 and 0<len(votes)<=73 and all(type(v) is int and 0<=v<=64 for v in votes.values())
                and work['focus_view_probe_views']==len(votes) and work['focus_view_probe_samples']==64*len(votes),
                'old_uniform_selection_work_or_original_bounded_directions_wrong')
        old_local=(selection.get('rectangular_channel') or {}).get('localized_probe')
        if old_local:
            local=old_local['samples_checked']
            require(local==sum(len(row['samples']) for row in old_local['candidates'].values())
                    ==work['focus_localized_probe_samples'] and 0<=local<=64,
                    'old_local_candidates_did_not_charge_each_actual_address')
        choice=selection['chosen_candidate']
        # New fallback owns its own sparse counts. Uniform winners and their
        # original meter must remain available even when the fallback wins.
        if choice in votes:
            old_selected=old_local['selected_candidate'] if old_local and old_local['selected_candidate'] else None
            require(choice==(old_selected or max(votes,key=votes.__getitem__))
                    and np.allclose(selection['directions_world'][choice],checks[1]['target_to_eye_unit'],rtol=0,atol=2e-12),
                    'old_selected_camera_or_original_old_voting_priority_changed')
        else:
            require(arm=='B' and choice.startswith('OCCLUDER_EDGE_') and not any(votes.values())
                    and (not old_local or old_local['selected_candidate'] is None),
                    'new_candidate_superseded_actual_old_success_or_old_arm_could_select_new_camera')
    else:
        require(selection is None and not work.get('focus_view_probe_samples',0)
                and not work.get('focus_localized_probe_samples',0),
                'noimage_hot_or_first_frame_success_paid_original_view_work')
    return {'old_uniform_samples':work.get('focus_view_probe_samples',0), 'real_old_local_samples':local,
            'old_choice':selection['chosen_candidate'] if selection else None}


def grade_case_entry(arm,label,scope,tx,rx,producer,capture,rtt,truth,proof,done,raster_events):
    require(label==ORDER[len(done)] and type(rtt) is int and rtt>=0,'actual_shared_case_scoring_order_or_elapsed_clock')
    key=case_key(label)
    row=truth['cases'][key]
    source=proof[key]
    arguments=tx['params']['arguments']
    require(tx['method']=='tools/call' and tx['params']['name']=='human_eye_scene_observe' and tx['id']==rx['id']
            and arguments['query']=={'mode':'active_observation','objects':[{'name':row['target']}],
                                     'focus':{'task_region':{'reference':{'name':row['reference']},'relation':'nearest_surface'}}},
            'actual_public_task_did_not_use_frozen_natural_target_reference/'+label)
    body,images=old.public_payload(rx)
    public=wire.prev.public_keys(body)
    require(not {'focus_occluder_edge','first_frame_pixels','occluding_component_source_rows','foreground_feedback',
                 'excluded_xy_px_exact','seed_samples','excluded_spans','localized_probe','uniform_poses'}.intersection(public),
            'new_private_first_frame_source_edges_or_pixel_search_escaped_public_tool')
    focus=body['facts']['focus']
    nearest=public_nearest(capture,producer,body,source)
    frames=producer['constructed_frames']
    sample=focus['sample']
    has_image=not label.endswith('_NO_IMAGE')
    hot=label.endswith('_WARM')
    work=producer['work']
    require(arguments['include_image'] is has_image and body['status']==producer['status']
            and len(frames)<=2 and work['raster_attempts']==work['raster_completed']==raster_events<=2
            and focus['minimum_sample_pixels']==16,'actual_frame_mode_case_or_two_render_guard_changed/'+label)
    checks=[]
    display=previous.thin.side_map(capture)
    pos=source['winning_current_object_index']
    idx=source['source_triangle_index']
    for frame in frames:
        current=sample is not None and frame['frame_identity']==sample['frame_identity']
        anchor=sample.get('sampled_pixel') if current else None
        checked=old.audit_frame(scope,frame,capture,producer,pos,idx,anchor)
        checked['complete_native_scene']=frame_geometry.frame_scene_arrays(checked,capture,display)
        checked['independent_pixel_depth']=oracle.validate_frame_pixels(checked,frame['pose'],capture,pos,idx,display,
            lambda at,depth:prior.last.prove_near_edge(capture,frame['pose'],display,at,(pos,idx),depth))
        if current:
            count=checked['winning_source_pixels']
            require(sample['primary_surface_pixels']==sample['selected_surface_pixels']==count
                    and (type(anchor) is dict if count else anchor is None), 'invalid_public_current_source_sample_anchor/'+label)
        checks.append(checked)
    first=next((i for i,x in enumerate(checks,1) if x['winning_source_pixels']>=16),None)
    if has_image:
        require([(v['view_name'],v['verified_pixels'],v['primary_verified_pixels']) for v in focus['views']]
                ==[(f['view'],f['winning_source_pixels'],f['winning_source_pixels']) for f in checks],
                'public_selected_source_pixel_trace_differs_from_original_raster/'+label)
        require(len(images)==len(body['frames'])==len(producer['frames'])==1 and sample is not None,
                'original_image_public_content_inventory_changed/'+label)
        original,=producer['frames']
        rendered=next(f for f in checks if f['frame_identity']==original['frame_identity'])
        attachment,=body['frames']
        require(all(original[k]==attachment[k]==sample[k] for k in ('view_name','frame_identity','image_ref'))
                and original['image_sha256']==attachment['image_sha256']==old.hash_bytes(images[0])==rendered['PNG']['sha256']
                and Path(attachment['image_path']).resolve(strict=True)==Path(rendered['PNG']['path'])
                and Path(rendered['PNG']['path']).read_bytes()==images[0]
                and (checks[first-1]==rendered if first else body['status']=='unknown')
                and (body['status']=='complete' if first else True),
                'actual_returned_original_frame_is_not_first_supported_current_image_or_honest_unknown/'+label)
        optics=region.pixel_tiers(original,rendered,capture,pos,idx)
        connected=previous.geom.pixel_regions(rendered,pos)
        require(sum(v['pixels'] for v in connected)==rendered['winning_source_pixels'],
                'independent_actual_original_source_image_components_do_not_cover_mask')
    else:
        require(not frames and not producer['frames'] and not body['frames'] and not images and sample is None
                and body['status']=='predicted' and focus['stop_reason']=='image_not_requested',
                'explicit_no_image_produced_an_image_or_unknown_measurement')
        rendered=optics=None
        connected=[]
    if hot or not has_image:
        require(raster_events==0,'hot_or_no_image_dispatched_a_render')
        if hot:
            cold=done[key]
            require(work['result_cache_hit'] and work['frame_reuses']==1 and checks==cold['constructed_frames']
                    and rendered==cold['delivered'] and nearest==cold['nearest'],'hot_response_not_original_same_scope_frame')
    else:
        require(len(frames)==raster_events and checks[0]['view']=='SCENE','true_first_raster_inventory_or_original_scene_order')
    if label=='VISIBLE':
        require(raster_events==1 and first==1,'old_direct_visible_control_did_not_stop_on_original_scene')
    if key in OCCLUDED:
        require(first is None and body['status']=='unknown','false_same_object_or_sealed_cage_answer')
    probes=basic_probe(arm,label,producer,checks)
    contour=verify_contour(arm,label,producer,capture,source,body,checks,probes,done)
    started,_,elapsed=old.interval(producer['stages']['service_total'],'service_total')
    first_ns=None if not first or hot else old.interval(producer['stages']['frame_validation_and_selected_pixels_'+checks[first-1]['view']],
                                                        'first_qualified_frame')[1]-started
    require(first_ns is None or 0<=first_ns<=elapsed,'independent_first_qualified_clock_outside_actual_service')
    return {'status':body['status'],'stop_reason':focus['stop_reason'],'nearest':nearest,'constructed_frames':checks,
            'actual_rasters':raster_events,'delivered':rendered,'first_valid_frame':first,'observed_rtt_ns':rtt,
            'service_ns':elapsed,'first_valid_service_ns':first_ns,'original_probe':probes,'contour':contour,
            'returned_anchor':sample.get('sampled_pixel') if sample else None,'image_evidence':optics,
            'connected_source_regions':connected}


def contour_first_frame(stats,capture,source,original,checked,body):
    require(stats['first_frame']=={k:original[k] for k in ('frame_identity','image_ref','arrays_sha256',
                    'host_binding_sha256','display_identity','source_revision')}
            and stats['source_ref']==body['facts']['focus']['region_ref'] and checked['view']=='SCENE',
            'claimed_first_frame_occluder_not_bound_to_actual_original_same_scope_image')
    pose=original['pose']
    display=previous.thin.side_map(capture)
    scene=pixel.triangles(capture,pose,display)
    target_id=(source['winning_current_object_index'],source['source_triangle_index'])
    region_row=[r for r in scene if r[:2]==target_id]
    require(len(stats['frame_points'])<=16,'more_than_sixteen_same_scene_scout_addresses')
    seen=set()
    blockers=[]
    with np.load(checked['NPZ']['path'],allow_pickle=False) as arrays:
        for row in stats['frame_points']:
            rc=row['row'],row['column']
            require(rc not in seen and all(type(x) is int and 0<=x<512 for x in rc),
                    'duplicate_or_invalid_actual_scene_first_frame_address')
            seen.add(rc)
            xy=pixel.pixel_center(*rc)
            intended,_=pixel.nearest(xy,region_row)
            require(intended is not None and intended[0]==F(row['target_depth_m_exact']),
                    'projected_first_frame_ray_does_not_actually_cross_current_task_triangular_source')
            retrieved=int(arrays['owners'][rc])
            if retrieved<0:
                require(row['state']=='no_verified_foreground' and 'owner_object_index' not in row,
                        'background_pixel_claimed_actual_foreground')
                continue
            owner,idx=retrieved,int(arrays['triangle_ids'][rc]-arrays['face_patch_offsets'][retrieved])
            depth=float(arrays['depth'][rc])
            independent_sample(capture,pose,display,scene,rc,(owner,idx),depth)
            delta=intended[0]-F(depth)
            guard=max(F(1),intended[0],F(depth))/(1<<36)
            state='selected_source' if (owner,idx)==target_id else ('verified_foreground' if delta>guard else 'no_verified_foreground')
            require((owner,idx)==(row['owner_object_index'],row['owner_source_triangle_index'])
                    and row['depth_m']==depth and row['state']==state,
                    'private_first_frame_owner_source_or_exact_depth_not_actual_published_native_array')
            if state=='verified_foreground':
                blockers.append({'row':rc[0],'column':rc[1],'object_index':owner,'source_triangle_index':idx,
                                 'occlusion_gap_exact':str(delta)})
    return blockers


def independent_sample(capture,pose,display,scene,rc,claimed,depth):
    nearest,ties=pixel.nearest(pixel.pixel_center(*rc),scene)
    if claimed==(None,None):
        require(nearest is None and depth is None,'sparse_background_claim_ignored_current_foreground_triangle')
    elif nearest is None or claimed not in {t[1:3] for t in ties}:
        prior.last.prove_near_edge(capture,pose,display,rc,claimed,depth)
    else:
        require(abs(float(nearest[0])-depth)<=5e-10, 'independent_full_scene_first_depth_differed_from_recorded_sample')


def contours(stats,capture,source,normal):
    target_mesh=capture['meshes'][source['winning_current_object_index']]
    targets=oracle.triangle(target_mesh,source['source_triangle_index'])
    all_components={}
    checked=[]
    seeds=stats['frame_points']
    n=oracle.point(normal)
    for i,path in enumerate(stats['components']):
        oi=path['object_index']
        require(0<=oi<len(capture['meshes']), 'proposed_blocker_mesh_not_original_current_scene')
        mesh=capture['meshes'][oi]
        state=path['state']
        if state=='mesh_face_limit':
            require(len(mesh['faces'])+stats['mesh_faces_scanned']>stats['mesh_face_limit']
                    and any(p.get('owner_object_index')==oi and p['state']=='verified_foreground' for p in seeds),
                    'mesh_limit_not_caused_by_an_actual_observed_foreground_object')
            checked.append({'object_index':oi,'state':state})
            continue
        j,rid=(path[k] for k in ('frame_point_index','seed_source_triangle_index'))
        require(type(j) is int and 0<=j<len(seeds) and
                (seeds[j]['owner_object_index'],seeds[j]['owner_source_triangle_index'],seeds[j]['state'])
                ==(oi,rid,'verified_foreground'), 'component_not_attributable_to_actual_initial_frame_occluding_source')
        found,incidence=oracle.component_of(mesh,rid)
        if 'source_triangle_indices' not in path:
            require(state in ('nonmanifold_component','component_face_limit','degenerate_component_edge'),
                    'component_trace_was_incomplete_without_a_specific_actual_guard')
            if state=='component_face_limit':
                require(len(found)>stats['component_face_limit'],'false_component_face_guard')
            if state=='nonmanifold_component':
                require(any(len(e)>2 and any(row in found for row,_,_ in e) for e in incidence.values()),
                        'false_nonmanifold_guard')
            checked.append({'object_index':oi,'state':state})
            continue
        require(found==sorted(path['source_triangle_indices']) and len(found)<=256,
                'occluding_linked_component_omitted_actual_thickness_or_used_other_object_source')
        vertices={v for r in found for v in mesh['faces'][r]}
        points=[oracle.point(mesh['vertices'][v]) for v in vertices]
        actual_height=min(oracle.dot(n,p) for p in points)-max(oracle.dot(n,p) for p in targets)
        scale=max(F(1),*(abs(x) for p in (*points,*targets) for x in p))
        guard=scale*sum(map(abs,n))/(1<<40)
        require(actual_height==F(path['axial_clearance_exact']) and guard==F(path['axial_guard_exact'])
                and (actual_height<=guard)==(state=='no_strict_axial_clearance'),
                'actual_connected_blocker_front_and_back_thickness_or_guard_mismatch')
        all_components[i]=(mesh,found,points,actual_height,scale)
        checked.append({'object_index':oi,'state':state,'actual_connected_rows':found,
                        'minimum_forward_gap_m':str(actual_height),
                        'whole_component_normal_extent_m':[str(min(oracle.dot(n,p) for p in points)),
                                                          str(max(oracle.dot(n,p) for p in points))]})
    candidates={}
    for tag,candidate in stats['candidates'].items():
        mesh,component,points,height,scale=all_components[candidate['component_index']]
        edge=candidate['edge_vertex_indices']
        t=oracle.point(candidate['outward_world_exact'])
        witness=candidate['edge_source_triangle_index']
        require(witness in component and set(edge)<=set(mesh['faces'][witness]),
                'reported_adaptive_edge_has_no_current_local_source_triangle_parent')
        actual=oracle.actual_edge_support(mesh,edge,component,t,n)
        a,b=(oracle.point(mesh['vertices'][i]) for i in edge)
        outward=oracle.cross(oracle.sub(b,a),n)
        require(t in (outward,tuple(-x for x in outward)),'supplied_contour_not_from_current_original_indexed_segment')
        signed=[oracle.dot(oracle.sub(q,a),t) for q in points]
        require(min(signed)<0==max(signed),'selected_non_exterior_projected_internal_edge')
        levels=[oracle.dot(p,t) for p in targets]
        delta=oracle.dot(a,t)-min(levels)
        guard=scale*sum(map(abs,t))/(1<<40)
        width=max(levels)-min(levels)
        ray=oracle.point(candidate['proposed_ray_world_exact'])
        aim=oracle.point(candidate['pose']['target_to_eye_unit'])
        require(delta==F(candidate['required_lateral_exact']) and guard==F(candidate['lateral_guard_exact']) and
                width==F(candidate['target_lateral_width_exact']) and height>0 and
                ray==oracle.shift(n,t,(delta+width+guard)*oracle.norm_sq(n)/(height*oracle.norm_sq(t))) and
                oracle.dot(aim,n)>0 and height*oracle.dot(aim,t)>(delta+guard)*oracle.dot(aim,n),
                'computed_second_view_does_not_prove_first_linked_blocker_can_clear_actual_outline')
        candidates[tag]={**actual,'original_contour_vertex_indices':edge,'current_edge_seed_source_row':witness,
                          'valid_camera_clears_actual_component_at_its_nearest_axial_extent':True}
    return checked,candidates


def candidate_samples(capture,source,stats,old_local):
    display=previous.thin.side_map(capture)
    target=(source['winning_current_object_index'],source['source_triangle_index'])
    corners=oracle.triangle(capture['meshes'][target[0]],target[1])
    traces=stats.get('foreground_feedback')
    states={}
    unique=set()
    for name,row in stats['candidates'].items():
        pose=row['pose']
        shape=pixel.support(corners,[],pose)
        available=previous.front.intervals(shape,pixel,pose['size_px'])-set(pixel.uniform_positions(pose))
        require(row['eligible_pixel_centres']==len(available),'edge_sparse_centres_not_original_projected_actual_source_triangle')
        if len(available)>=16:
            states[name]={'available':available,'shape':shape,'seen':set(),'observed':set(),'proposed':{},
                          'hits':0,'excluded':0,'samples':0,'seeds':0,'sources':0,'sampler_available':True}
        else:
            require(not row['samples'],'ineligible_pose_dispatched_additional_probes')
        if row['samples']:
            scene=pixel.triangles(capture,pose,display)
            camera=old.fingerprint({k:pose[k] for k in ('size_px','view_matrix','projection_matrix')})
            for p in row['samples']:
                rc=p['row'],p['column']
                require(rc in available and (camera,rc) not in unique,'duplicated_or_out_of_scope_extra_same_camera_pixel')
                unique.add((camera,rc))
                claimed=p.get('owner_object_index'),p.get('owner_source_triangle_index')
                if p.get('status')=='unverified':
                    require(claimed==(None,None) and p.get('depth_m') is None and not p.get('target_hit'),
                            'unavailable_sampler_claimed_a_true_first_depth_sample')
                    continue
                independent_sample(capture,pose,display,scene,rc,claimed,p['depth_m'])
                require(p['target_hit']==(claimed==target),'additional_local_samples_claimed_other_source_or_owner')
    count=len(unique)
    if traces is None:
        require(not states and count==stats['edge_local_samples']==0,'unattached_edge_sample_dispatch_or_unmodeled_eligible_camera')
        return {'verified_extra_samples':0,'batches':0,'only_selected_camera_owned_pixels':None}
    require(list(traces['candidates'])==list(states) and 0<count<=64-old_local
            and traces['batch_limit']==8 and traces['owner_limit']==4 and traces['face_limit']==128
            and traces['proof_limit']==192 and traces['scanline_limit']==traces['span_check_limit']==8192,
            'edge_candidate_eligibility_original_scheduler_or_unchanged_work_budget_changed')
    visited_total=0
    chosen=None
    audited=[]
    for ordinal,batch in enumerate(traces['batches']):
        name=batch['candidate']
        require(chosen is None and batch['batch_index']==ordinal,'edge_candidates_continued_after_same_camera_true_16')
        state=states[name]
        row=stats['candidates'][name]
        recorder=traces['candidates'][name]
        remaining=64-old_local-visited_total
        snapshot=[]
        for candidate,v in states.items():
            pending=len(v['available'])
            can=(v['sampler_available'] and pending>0 and remaining>0 and v['hits']+min(pending,remaining)>=16)
            snapshot.append({'candidate':candidate,'pending_centres':pending,'hits':v['hits'],'excluded_centres':v['excluded'],
                             'sampler_available':v['sampler_available'],'feasible':can,
                             'enumerable':can and v['excluded']>0 and pending<=remaining})
        supplied=batch['allocation']
        require(supplied['remaining_samples']==remaining and supplied['candidates']==snapshot
                and next(x for x in snapshot if x['candidate']==name)['feasible'],
                'additional_pose_allocation_borrowed_other_camera_hits_spent_guard_or_unavailable_sampler')
        start,end=batch['sample_range']
        require(start==state['samples'] and 1<=end-start<=min(8,remaining),'out_of_order_or_oversized_additional_depth_batch')
        samples=row['samples'][start:end]
        positions={(p['row'],p['column']) for p in samples}
        require(len(positions)==end-start and positions<=state['available'] and batch['available_before']==len(state['available']),
                'sparse_address_was_reused_excluded_from_same_camera_or_overstated')
        state['available'].difference_update(positions)
        require(batch['available_after_samples']==len(state['available']),'false_actual_sample_batch_position_changes')
        seed_start,seed_end=batch['seed_range']
        require(seed_start==state['seeds'] and seed_start<=seed_end<=len(recorder['seed_samples']),
                'candidate_seed_range_not_chronological')
        for s in recorder['seed_samples'][seed_start:seed_end]:
            index=s['sample_index']
            require(0<=index<end and s['batch_index']==ordinal,'edge_proof_seed_reads_a_future_sample')
            actual=row['samples'][index]
            pair=s['object_index'],s['source_triangle_index']
            require(not actual['target_hit'] and pair not in state['observed'] and pair==(actual['owner_object_index'],actual['owner_source_triangle_index'])
                    and all(actual[k]==s[k] for k in ('row','column','depth_m')), 'derived_exclusion_has_no_actual_foreground_source_seed')
            state['observed'].add(pair)
        res_start,res_end=batch['source_range']
        require(res_start==state['sources'] and res_start<=res_end<=len(recorder['sources']),
                'candidate_source_range_not_chronological')
        exclusions=[]
        for s in recorder['sources'][res_start:res_end]:
            require(s['batch_index']==ordinal,'edge_current_pose_geometry_used_another_batch_certification')
            proof,removed=wire.check_proof(s,state,row['pose'],capture,{'oid':target[0]},display)
            state['available'].difference_update(removed)
            state['excluded']+=len(removed)
            exclusions.append(proof)
        hits=sum(p.get('target_hit',False) for p in samples)
        visited_total+=len(positions)
        state['hits']+=hits
        state['samples'],state['seeds'],state['sources']=end,seed_end,res_end
        if any(p.get('status')=='unverified' for p in samples):
            require(all(p.get('status')=='unverified' for p in samples) and not exclusions,
                    'failed_actual_sparse_owner_raster_claimed_partial_true_evidence')
            state['sampler_available']=False
        require(batch['hits_in_batch']==hits and batch['candidate_hits']==state['hits']
                and batch['total_samples']==old_local+visited_total and batch['reserved_samples']==0
                and batch['available_after_update']==len(state['available']),
                'sparse_total_count_or_same_candidate_verified_source_counts_changed')
        chosen=name if state['hits']>=16 else None
        audited.append({'candidate':name,'batch_addresses':len(positions),'batch_hits':hits,'excluded_source_proofs':exclusions})
    for name,state in states.items():
        row=stats['candidates'][name]
        recorder=traces['candidates'][name]
        require(row['hits']==state['hits'] and len(row['samples'])==state['samples']
                and len(recorder['seed_samples'])==state['seeds'] and len(recorder['sources'])==state['sources'] and
                recorder['excluded_centres']==state['excluded'],'actual_per_camera_sample_seed_exclusion_ledger_incomplete')
    picked=stats.get('selected_candidate')
    require(count==visited_total==stats['edge_local_samples'] and chosen==picked
            and 0<=traces['faces_checked']<=traces['face_limit']
            and 0<=traces['scanlines_checked']<=traces['scanline_limit'] and 0<=traces['span_checks']<=traces['span_check_limit']
            and 0<=traces['proofs_checked']<=traces['proof_limit'], 'actual_edge_search_selected_from_pooled_quota_or_unknown_counters')
    return {'verified_extra_samples':count,'batches':len(audited),'actual_batches':audited,
            'only_selected_camera_owned_pixels':None if picked is None else states[picked]['hits'],
            'actual_per_camera_hits':{name:x['hits'] for name,x in states.items()}}


def verify_contour(arm,label,producer,capture,source,body,checks,probes,done):
    work=producer['work']
    stats=producer.get('focus_occluder_edge')
    meters=('focus_occluder_frame_points','focus_occluder_support_checks','focus_occluder_edge_probe_samples')
    if label.endswith('_WARM') and stats is not None:
        earlier=done[case_key(label)]['contour']
        require(earlier is not None and earlier['trace']==stats and work['raster_completed']==0
                and not any(work.get(k,0) for k in meters),'hot_reply_claimed_new_scene_occluding_edge_proof_or_work')
        return {**earlier,'only_original_warm_reuse':True}
    st=producer['stages'].get('focus_view_direction_selection',{})
    local=(st.get('rectangular_channel') or {}).get('localized_probe') or {}
    previously=probes['real_old_local_samples']
    expected=(arm=='B' and len(checks)==2 and not label.endswith('_WARM') and bool(st)
              and not any(st['votes'].values()) and not local.get('selected_candidate')
              and st['tilt']['fallback_state']=='sampled' and 64-previously>=16)
    require((stats is not None)==expected,'occluder_contour_before_complete_old_guard_or_absent_on_actual_allowed_fallback')
    if stats is None:
        require(not any(work.get(k,0) for k in meters),'missing_edge_trace_has_positive_edge_work')
        return None
    limits={'frame_point_limit':16,'view_limit':4,'mesh_face_limit':4096,'component_face_limit':256,'support_check_limit':24576}
    require(stats['schema']=='directed-focus-occluder-edge-v1' and all(stats[k]==v for k,v in limits.items())
            and stats['previous_local_samples']==previously and 0<=stats['mesh_faces_scanned']<=stats['mesh_face_limit']
            and 0<=stats['support_checks']==work[meters[1]]<=stats['support_check_limit']
            and len(stats['frame_points'])==work[meters[0]]<=stats['frame_point_limit']
            and len(stats['candidates'])<=stats['view_limit']
            and previously+stats['edge_local_samples']<=64 and work[meters[2]]==stats['edge_local_samples']
            and work['focus_total_probe_samples']==probes['old_uniform_samples']+previously+stats['edge_local_samples']
            and st['started_ns']<=stats['started_ns']<=stats['closed_ns']<=st['closed_ns']
            and stats['elapsed_ns']==stats['closed_ns']-stats['started_ns'] and 0<=stats['proposal_ns']<=stats['elapsed_ns'],
            'private_first_frame_or_extra_sparse_real_counter_time_and_bounds_mismatch')
    original=producer['constructed_frames'][0]
    blockers=contour_first_frame(stats,capture,source,original,checks[0],body)
    normal=body['facts']['focus']['front_normal_world']
    paths,rays=contours(stats,capture,source,normal)
    digital=candidate_samples(capture,source,stats,previously)
    picked=stats.get('selected_candidate')
    if picked:
        pose=stats['candidates'][picked]['pose']
        final=producer['constructed_frames'][1]
        require(picked==st['chosen_candidate'] and st['reason']=='occluder_edge_view_ahead'
                and stats['state']=='matched' and digital['only_selected_camera_owned_pixels']>=16
                and {k:v for k,v in pose.items() if k!='name'}=={k:v for k,v in final['pose'].items() if k!='name'},
                'actual_second_raster_not_from_reverified_alternative_same_view_candidate')
        with np.load(checks[1]['NPZ']['path'],allow_pickle=False) as a:
            for p in stats['candidates'][picked]['samples']:
                rc=p['row'],p['column']
                i=int(a['owners'][rc])
                uid=int(a['triangle_ids'][rc]-a['face_patch_offsets'][i]) if i>=0 else None
                require((i if i>=0 else None)==p['owner_object_index'] and uid==p['owner_source_triangle_index']
                        and (abs(float(a['depth'][rc])-p['depth_m'])<=5e-10 if i>=0 else p['depth_m'] is None),
                        'actual_second_original_png_source_depth_at_verified_candidate_pixel_drifted')
    else:
        require(st['chosen_candidate'] in st['votes'] and stats['state']!='matched','unknown_edge_search_latched_unproven_camera')
    return {'trace':stats,'actual_first_frame_foreground':blockers,'actual_connected_current_blockers':paths,
            'true_indexed_exterior_edges':rays,'actual_scheduled_extra_sparse_probes':digital}


def compare(a,b):
    require(a['tool_directory_sha256']==b['tool_directory_sha256'],'original_public_tool_directory_changed')
    compare={}
    for label in PRIMARY:
        left,right=(side['cases'][label] for side in (a,b))
        x,y=(row['constructed_frames'][0] for row in (left,right))
        require(left['nearest']==right['nearest'] and x['target_to_eye_unit']==y['target_to_eye_unit']
                and x['PNG']['sha256']==y['PNG']['sha256'],'same_task_original_nearest_or_first_scene_pose_or_png_changed/'+label)
        with np.load(x['NPZ']['path'],allow_pickle=False) as u,np.load(y['NPZ']['path'],allow_pickle=False) as v:
            vals=('color','depth','owners','triangle_ids','face_patch_offsets','display_object_mask')
            require(all(u[key].tobytes()==v[key].tobytes() for key in vals), 'A_B_actual_original_first_scene_source_ordinal_bytes_changed/'+label)
        compare[label]={'first_scene_pose_png_rgb_depth_owner_offset_exact_equal':True,
                        'A_source_pixel_frames':[c['winning_source_pixels'] for c in left['constructed_frames']],
                        'B_source_pixel_frames':[c['winning_source_pixels'] for c in right['constructed_frames']],
                        'A_first_valid_frame':left['first_valid_frame'],'B_first_valid_frame':right['first_valid_frame']}
    return compare


def calibrate(root):
    fixture,truth,_,authored,archive=inputs(root)
    pre=root/'preflight'/CAL
    receipt=read(pre/'RESULT.json')
    captured=pin(pre/'CAPTURE.json')
    scopes=read(captured['path'])['scenarios']
    require(receipt['passed'] and previous.same_pin(receipt['source'],captured) and receipt['models']==receipt['Blender_launches']==0
            and receipt['actual_calibration_rasters']==20 and set(scopes)==set(PRIMARY),
            'genuine_current_fixed_guide_receipt_or_denominator_changed')
    current_expected={'r02':{'SIDE_X':6743,'HIGH_X':19600,'NORMAL':0},
        'ROTATED':{'OPEN_SIDE':26130,'OPPOSED':0,'LATERAL_X':0,'LATERAL_NEG_X':0,'NORMAL':0},
        'THICK_COVER':{'SIDE_X':6743,'HIGH_X':0},
        **{n:dict.fromkeys(('POS_X','NEG_X','POS_Y','NEG_Y','NORMAL'),0) for n in OCCLUDED}}
    require(receipt['counts']==current_expected,'reopened_real_known_reachability_or_negative_fixed_view_counts_changed')
    same_stock={}
    evidence={}
    for label in PRIMARY:
        cap=scopes[label]
        source=live_source(cap,authored['scenarios'][label],truth,archive,label)[label]
        same_stock[label]=source
        if label not in current_expected:
            continue
        display=previous.thin.side_map(cap)
        for key,count in current_expected[label].items():
            rec=pin(pre/label/key/'FRAME.json')
            stored=read(rec['path'])
            frame=stored['frame']
            png,npz=(pin(frame[name]) for name in ('image_path','arrays_path'))
            require(receipt['frames'][label][key]['source0_pixels']==count==stored['verified_target_source0_count']
                    and previous.same_pin(rec,receipt['frames'][label][key]['record'])
                    and previous.same_pin(png,stored['PNG']) and previous.same_pin(npz,stored['NPZ'])
                    and png['sha256']==frame['image_sha256'] and npz['sha256']==frame['arrays_sha256']
                    and stored['stock_capture_geometry_sha256']==authored['scenarios'][label]['stock_normalized_geometry_sha256'],
                    'actual_independent_camera_calibration_original_arrays_or_source_mismatch/'+label+'/'+key)
            checked={'PNG':png,'NPZ':npz,'winning_source_pixels':count}
            camera=frame['pose']
            i=source['winning_current_object_index']
            independent=oracle.validate_frame_pixels(checked,camera,cap,i,source['source_triangle_index'],display,
                       lambda at,depth:prior.last.prove_near_edge(cap,camera,display,at,(i,0),depth))
            evidence[label+'/'+key]={'actual_original':rec,'pixel_depth':independent,
                                   'current_pose_world':camera['target_to_eye_unit']}
    return {'passed':True,'fixture':fixture,'original_software_calibration':pin(pre/'RESULT.json'),
            'actual_guide_rasters':20,'full_stock_fixture_order_and_mesh_proof':same_stock,'reference_actual_guide_frames':evidence,
            'stock_index':archive['stock_index'],'audit_script':pin(__file__),'oracle':pin(oracle.__file__),
            'formal_Blender':0,'models':0}


def qualify(root,arms):
    fixture,truth,corpus,authored,archive=inputs(root)
    pre=root/'preflight'
    sealed=pin(pre/CAL/'CAPTURE.json')
    installations=check_installed_hosts(root)
    report={}
    for arm in arms:
        q=pre/SOFTWARE/arm
        cap=pin(q/'CAPTURE.json')
        current=read(cap['path'])
        receipt,closed=(read(q/p) for p in ('RESULT.json','CHILD_CLOSE.json'))
        ordered=[case_key(v) for v in ORDER]
        require(cap['sha256']==sealed['sha256']==receipt['capture_sha256']
                and current['default_scenario']==DEFAULT and set(current['scenarios'])==set(PRIMARY)
                and receipt['closed_process_exit']==receipt['formal_Blender']==receipt['model_calls']==0
                and closed['passed'] and closed['source_host_closed'] and receipt['source_host_closed']
                and closed['host_reads']==receipt['host_reads']==len(ORDER)
                and closed['expected_scenarios']==closed['actual_read_scenarios']==ordered
                and receipt['expected_scenarios']==receipt['actual_read_scenarios']==ordered
                and tuple(e['label'] for e in closed['events'])==ORDER
                and all(all(receipt['cases'][e['label']][k]==v for k,v in e.items()) for e in closed['events'])
                and receipt['public_envelopes']==len(ORDER)+2,'actual_closed_software_host_bounded_capture_order_or_wall_clock_wrong')
        init,cat=(read(q/'STARTUP'/f'{n}_RX.bin') for n in ('initialize','tools_list'))
        tx0,tx1=(read(q/'STARTUP'/f'{n}_TX.bin') for n in ('initialize','tools_list'))
        meta=init['result']['_meta']['human_eye']
        require(tx0['id']==init['id'] and tx0['method']=='initialize' and tx1['id']==cat['id'] and tx1['method']=='tools/list'
                and meta['source_kind']=='installed_distribution' and meta['source_sha256']==installations[arm]['runtime_sources'],
                'actual_owned_software_calls_not_the_correct_installed_runtime_inventory')
        proof={}
        cases={}
        raw={}
        for label in PRIMARY:
            proof.update(live_source(current['scenarios'][label],authored['scenarios'][label],truth,archive,label))
        for req in corpus:
            label=req['label']
            key=case_key(label)
            d=q/label
            t,r,producer,capture=(read(d/n) for n in ('TX.bin','RX.bin','PRODUCER.json','CAPTURE.json'))
            row=receipt['cases'][label]
            require(capture==current['scenarios'][key] and row['source_scenario']==key and row['source_reads']==[key]
                    and row['source_sha256']==pin(d/'CAPTURE.json')['sha256'] and t['params']['arguments']==req['arguments'],
                    'software_mcp_case_has_wrong_frozen_original_arguments_or_current_scene_binding/'+label)
            cases[label]=grade_case_entry(arm,label,q,t,r,producer,capture,row['elapsed_ns'],truth,proof,cases,row['actual_rasters'])
            require(not row['actual_rasters'] or [ev['view'] for ev in row['raster_events']]==[f['view'] for f in cases[label]['constructed_frames']],
                    'actual_software_raster_monitor_not_same_before_after_current_service_case')
            raw[label]={n:pin(d/n) for n in ('TX.bin','RX.bin','PRODUCER.json','CAPTURE.json')}
            require(raw[label]['TX.bin']['bytes']==row['request_bytes'] and raw[label]['RX.bin']['bytes']==row['response_bytes'],
                    'actual_software_capture_or_mcp_original_byte_count_changed')
        require(sum(c['actual_rasters'] for c in cases.values())==RASTERS,'actual_offline_raster_denominator_changed')
        report[arm]={'formal_case_results':cases,'case_originals':raw,'capture':cap,'actual_installed_sources':meta,
                     'runtime_source_sha256':meta['source_sha256'],'worker_close':pin(q/'CHILD_CLOSE.json'),
                     'actual_software_result':pin(q/'RESULT.json'),'tool_directory_sha256':old.fingerprint(cat['result']['tools'])}
    delta=compare(*({**v,'cases':v['formal_case_results']} for v in report.values())) if arms=='AB' else None
    return {'passed':True,'fixture':fixture,'arms':report,'offline_actual_rasters':RASTERS*len(arms),
            'cross_arm':delta,'formal_Blender':0,'models':0,'audit_script':pin(__file__),'oracle':pin(oracle.__file__)}


def acknowledge(root):
    from copy import deepcopy
    from tempfile import TemporaryDirectory

    _,truth,_,authored,archive=inputs(root)
    past=root.parent/PREVIOUS/'preflight'
    old_bad=pin(past/'A_BASELINE_AUDIT.json')
    old_truncated=pin(root.parent/'M4-NEAREST-FOCUS-ENUMERABLE-VIEWS-001'/'preflight/GRADER_CALIBRATION_FINAL.json')
    require(old_bad['sha256']=='0e9f1610a8460227c3c5f6a8a14e93d65226578c7fd344678fcf3fddb2aaf5a7'
            and old_truncated['sha256']=='3bfaf956b2fc98aab0457cc1269c0a31a3f3e05b3e6c24dfad0432061e6e8d17',
            'previous_actual_failed_native_and_incomplete_software_receipts_changed')
    strict=previous.strict_decode
    bad=previous.must_reject
    negatives={label:bad(fn,reason) for label,fn,reason in (
        ('old_actual_false_frozen_grade',lambda:require(read(old_bad['path'])['passed'],'actual_prior_failed_ack'),'actual_prior_failed_ack'),
        ('old_actual_truncated_json',lambda:read(old_truncated['path']),'char 3781'),
        ('duplicate',lambda:strict(b'{"passed":true,"passed":false}'),'duplicate_JSON_key'),
        ('trailing',lambda:strict(b'{"passed":true}{}'),'Extra data'),
    )}
    with TemporaryDirectory(prefix='occluder-json-ack-',dir=root/'preflight') as private:
        p=Path(private)/'good.json'
        good=emit(p,{'passed':True,'actual_numpy_source_row':np.int64(0),'depth_m':np.float64(1.625)})
        require(read(p)=={'passed':True,'actual_numpy_source_row':0,'depth_m':1.625}, 'full_valid_canonical_json_not_roundtripped')
        good={k:v for k,v in good.items() if k!='path'}
    directory=root/'preflight'/SOFTWARE/'B'/DEFAULT
    r,p,c=(read(directory/n) for n in ('RX.bin','PRODUCER.json','CAPTURE.json'))
    source=live_source(c,authored['scenarios'][DEFAULT],truth,archive,DEFAULT)[DEFAULT]
    dis=previous.thin.side_map(c)
    for name,reason in [('unsorted','not_original_stock_stable'),('duplicate_name','duplicate_missing_or_foreign'),
                        ('wrong_host_id','not_original_stock_stable'),('wrong_face','changed_source_or_visibility')]:
        v=deepcopy(c)
        m=v['meshes']
        if name=='unsorted': m[0],m[1]=m[1],m[0]
        elif name=='duplicate_name': m[0]['name']=m[1]['name']
        elif name=='wrong_host_id': m[0]['object_id']=m[1]['object_id']
        elif name=='wrong_face': m[0]['faces'][0]=list(reversed(m[0]['faces'][0]))
        negatives[name]=bad(lambda:oracle.scene_binding(v,authored['scenarios'][DEFAULT],dis,DEFAULT),reason)
    body,_=old.public_payload(r)
    frame=p['constructed_frames'][0]
    active=p['focus_occluder_edge']
    first={'NPZ':pin(frame['arrays_path']),'view':'SCENE'}
    contour_first_frame(active,c,source,frame,first,body)
    normal=body['facts']['focus']['front_normal_world']
    checked,edges=contours(active,c,source,normal)
    require(len(checked)>0 and active['selected_candidate'] in edges,'actual_evaluation_control_lacked_supported_contour')
    v=deepcopy(active)
    pick=v['candidates'][v['selected_candidate']]
    comp=v['components'][pick['component_index']]
    mesh=c['meshes'][comp['object_index']]
    first_row,second_row=comp['source_triangle_indices']
    pick['edge_vertex_indices']=sorted(set(mesh['faces'][first_row])&set(mesh['faces'][second_row]))
    pick['edge_source_triangle_index']=first_row
    target=oracle.triangle(c['meshes'][source['winning_current_object_index']],source['source_triangle_index'])
    a,b=(oracle.point(mesh['vertices'][i]) for i in pick['edge_vertex_indices'])
    axis=oracle.cross(oracle.sub(b,a),oracle.point(normal))
    pick['outward_world_exact']=list(map(str,axis))
    negatives['actual_internal_roof_triangulation_diagonal']=bad(lambda:contours(v,c,source,normal),'edge_claimed_as_occluder_contour')
    v=deepcopy(active)
    v['first_frame']['arrays_sha256']='0'*64
    negatives['wrong_first_frame_arrays']=bad(lambda:contour_first_frame(v,c,source,frame,first,body),'not_bound_to_actual_original')
    v=deepcopy(active)
    v['foreground_feedback']['batches'].append(v['foreground_feedback']['batches'][-1])
    negatives['did_not_stop_after_actual_same_camera_16']=bad(lambda:candidate_samples(c,source,v,0),'continued_after_same_camera_true_16')
    v=deepcopy(active)
    v['edge_local_samples']=65
    fake={**p,'focus_occluder_edge':v}
    prepared=[first,{'view':'FOCUS'}]
    probes={'real_old_local_samples':0,'old_uniform_samples':p['work']['focus_view_probe_samples']}
    negatives['combined_64_budget']=bad(lambda:verify_contour('B',DEFAULT,fake,c,source,body,prepared,probes,{}),
                                        'counter_time_and_bounds_mismatch')
    return {'passed':True,'canonical_complete_json':good,'actual_failed_old_native_ack':old_bad,
            'actual_old_truncated_calibration':old_truncated,'rejected_controls':negatives,
            'actual_original_current_producer':pin(directory/'PRODUCER.json'),'actual_original_stock_capture':pin(directory/'CAPTURE.json'),
            'actual_original_first_frame_NPZ':first['NPZ'],'audit_script':pin(__file__),'oracle':pin(oracle.__file__),
            'formal_Blender':0,'models':0,'new_rasters':0}


def software_gate(before,g,arms,field):
    p=pin(before/f'OFFLINE_FULL_CASE_QUALIFICATION_{arms}.json')
    data=read(p['path'])
    require(p==g[field] and p in g['inputs'] and data['passed'] and data['audit_script']==pin(__file__)
            and data['oracle']==pin(oracle.__file__) and set(data['arms'])==set(arms)
            and data['formal_Blender']==data['models']==0 and data['offline_actual_rasters']==RASTERS*len(arms),
            'formal_gate_was_not_qualified_on_same_whole_scorer_and_actually_closed_software_endpoints')


def formal(root,phase):
    fixture,truth,corpus,native,archive=inputs(root)
    pre=root/'preflight'
    a_key=pin(pre/'FROZEN_BASELINE.json')
    gate=read(a_key['path'])
    limits={'actual_rasters_per_request':2,'minimum_target_pixels':16,'formal_Blender':2,'model_calls':0,
            'additional_points':64,'batch_points':8}
    cal,ack=(pin(pre/f) for f in ('GRADER_CALIBRATION_FINAL.json','GRADER_ACK_CONTROLS.json'))
    require(gate['batch']==BATCH and gate['fixture']==fixture and gate['limits']==limits
            and all(x in gate['inputs'] for x in (cal,ack,archive['stock_index'],pin(__file__),pin(oracle.__file__),
                                               pin(pre/'fixture/SCENE_LAYERS.json')))
            and all(read(x['path'])['passed'] for x in (cal,ack)),
            'frozen_native_admission_did_not_bind_actual_stock_order_guards_and_current_rubric')
    software_gate(pre,gate,'A','software_qualification')
    software_gate(pre,gate,'AB','candidate_qualification')
    reg=gate['regression']
    history=read(reg['path'])
    hosts=check_installed_hosts(root)
    require(reg==pin(reg['path']) and history['passed'] and len(history['cases'])==80 and history['processes']==160
            and history['Blender']==history['models']==0 and history['arms']=={k:v['runtime_sources'] for k,v in hosts.items()},
            'actual_frozen_regression_original_s034_prior_78_or_g09_not_replayed_on_both_fixed_installed_versions')
    if phase=='A':
        data=wire.arm_audit(root,'A',fixture,truth,corpus,native,archive)
    else:
        candidate=read(pre/'FROZEN_CANDIDATE.json')
        require(candidate['baseline_freeze']==a_key and candidate['fixture']==fixture and candidate['regression']==reg
                and candidate['limits']==limits, 'candidate_does_not_use_same_current_stock_scope_and_original_tools')
        software_gate(pre,candidate,'AB','software_qualification')
        a=candidate['baseline_audit']
        left=read(a['path'])
        require(a==pin(a['path']) and left['arm']=='A' and left['passed'] and left['fixture']==fixture
                and left['audit_script']==pin(__file__) and left['oracle']==pin(oracle.__file__)
                and all(pin(left[k]['path'])==left[k] for k in ('wire','closed','output')), 'native_A_closed_scoring_pin_changed')
        right=wire.arm_audit(root,'B',fixture,truth,corpus,native,archive)
        require(right['runtime_source_sha256']==hosts['B']['runtime_sources'], 'formal_B_used_different_runtime')
        data={'passed':True,'arms':{'A':left,'B':right},'cross_arm':compare(left,right),'formal_Blender':2,'model_calls':0}
    data.update(fixture=fixture,audit_script=pin(__file__),oracle=pin(oracle.__file__),scope_order=archive['stock_index'],
                frozen_history=reg,frozen_calibration=cal,frozen_ack=ack,expected_rasters_per_arm=RASTERS)
    return data


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=lambda v:Path(v).resolve(strict=True))
    p.add_argument('phase',choices=('calibrate','ack','offline-A','offline-AB','A','AB'))
    p.add_argument('output',type=Path)
    args=p.parse_args()
    bind(args.root)
    try:
        if args.phase=='calibrate': result=calibrate(args.root)
        elif args.phase=='ack': result=acknowledge(args.root)
        elif args.phase.startswith('offline-'): result=qualify(args.root,args.phase.removeprefix('offline-'))
        else: result=formal(args.root,args.phase)
    except (ValueError,TypeError,OSError,IndexError,NameError,KeyError,StopIteration) as error:
        result={'passed':False,'phase':args.phase,'error':f'{type(error).__name__}: {error}'}
    print(json.dumps(emit(args.output,result)))
    if not result['passed']:
        print(result['error'])
        raise SystemExit(1)


if __name__=='__main__':
    main()
