"""Independent actual-role, projected material and original frame audit."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import math
from pathlib import Path


BATCH='M4-ACTIVE-OBSERVATION-TASK-FOCUS-RECOVERY-001'
PAST='M4-ACTIVE-OBSERVATION-TASK-TO-FOCUS-001'
NAMESPACE='m4_active_observation_task_to_focus_001'
PLAN='a7b4e276292b37e0375541afea52883423c886eeb1e6b2e006466ae79bed20a4'
ADMISSION='45eef2e9199e337b72c61d9e65aba0c100a707b1f87b34bf336c6ab1b4ab084b'
INDEX='9a97c0b7efbdd3df0d7a24b31472f926a8da5ba1c2734fe99e5428bb51a7be82'
PRIOR_GRADE='0f9e251593064d60ae7206df060b05a32bcc3e30e487a47a04dfaa8504b75b21'
PRIOR_ORACLE='36fa79dc33259f52c852d5e4f687c28f635862c1baa227615b7f15e46bcd832b'
BASE=('b3639c44e02a72eb13c1d82261a1e478313b545d','10a4182abcfb7ddbf2f30d0e556ff9fac532e5a969acd06f1f32b6e2975eed95')
KNOWN=('role01','floor_with_tessellated_l_plate','floor_with_tessellated_ring')
LEGACY=('rail_panel','rail_floor','rail_none','rail_literal_square','assembly_panel')
ROLES=('role01','role02','role03','role04')
NATIVE={'original':'role01','dense':'dense_floor'}
FAIL={'role01':'unsupported_instruction','dense_floor':'projected_footprint_budget',
      **{label:'projected_footprint_budget' for label in KNOWN[1:]}}


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def load(path,name):
    spec=spec_from_file_location(name,path)
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def bind(root):
    global prior,material,pin,read,flow,geometry,roles,view
    earlier=root.parent/PAST/'postflight/frozen_sources/verification'/NAMESPACE
    old=earlier/'grade.py'
    require((digest(old),digest(earlier/'task_geometry_oracle.py'))==(PRIOR_GRADE,PRIOR_ORACLE),
            'accepted_previous_current_target_depth_and_active_frame_verifier_changed')
    prior=load(old,'previous_frozen_task_and_actual_frame_scoring')
    prior.bind(root.parent/PAST)
    material=load(Path(__file__).with_name('material_oracle.py'),'exact_independent_occupied_world_area')
    pin,read,flow,geometry,roles,view=prior.pin,prior.read,prior.flow,prior.geometry,prior.oracle,prior.view


def official(root,arm):
    f=(root.parent/PAST if arm=='A' else root)/'preflight/INSTALL_CUSTODY.json'
    doc=read(f)
    require(doc['passed'] and
            (arm!='A' or (doc['candidate_commit'],doc['source_sha256'])==BASE),
            'actual_evaluated_source_is_not_the_pinned_isolated_wheel')
    return pin(f),doc


def verified(record):
    require(pin(record['path'])==record,'pinned_source_or_original_input_changed/'+Path(record['path']).name)
    return Path(record['path'])


def scripts():
    return {'audit_script':pin(__file__),'material_oracle':pin(material.__file__)}


def inputs(root):
    pre,public=root/'preflight',root/'review'
    adm,plan,index=(pin(p) for p in (pre/'ADMIN_ADMISSION.json',pre/'ADMIN_PLAN.md',public/'disclosed_inputs/INDEX.json'))
    require(root.name==BATCH and (adm['sha256'],plan['sha256'],index['sha256'])==(ADMISSION,PLAN,INDEX)
            and digest(public/'PLAN.md')==PLAN and digest(public/'ADMISSION.json')==ADMISSION,
            'wrong_current_public_plan_or_exact_disclosed_original_inputs')
    admitted=read(adm['path'])
    items=read(index['path'])
    require(items==admitted['disclosed_cases'] and tuple(items)==KNOWN and admitted['plan_sha256']==PLAN
            and (admitted['product']['commit'],admitted['product']['source_sha256'])==BASE
            and admitted['existing_public_capabilities_retained']==194
            and admitted['new_preflight_Blender']==admitted['new_model']==0,
            'frozen_current_admission_is_not_the_exact_three_original_failure_cases')
    held={}
    for k,v in items.items():
        raw=pin(public/'disclosed_inputs'/v['file'])
        require(raw['sha256']==v['sha256'] and v['known_observed_reason']==FAIL[k],
                'known_geometric_input_unchanged_literal_reason_or_original_capture_invalid')
        held[k]=raw,read(raw['path'])
    return {'plan':plan,'admission':adm,'exact_disclosed_index':index},held


def natural(args,expected):
    require(args==expected and set(args)=={'query','task_instruction','include_image','response_detail'}
            and args['query']=={'mode':'active_observation'} and args['include_image'] is True
            and args['response_detail']=='full' and args['task_instruction'].strip(),
            'public_business_task_not_the_literal_original_language_only_with_no_prior_target_reference_or_camera')


def geometry_proof(capture,label):
    return material.exact_roles(capture,label,roles,geometry)


def verify_role_rows(fork,cap,proof):
    target,ref=fork['focal'],fork['reference']
    mesh=cap['meshes']
    ordered=[{'host_id':m['object_id'],'instance_id':cap['host_identity']['object_instances'][m['object_id']],
              'vertices':m['vertices'],'faces':m['faces']} for m in mesh]
    require(fork['schema']=='active-task-focus-v1' and target['status'] in ('resolved','unmatched','ambiguous','unknown')
            and fork['binding']['ordered_geometry_sha256']==view.old.fingerprint(ordered),
            'current_public_focal_resolution_is_not_bound_to_all_ordered_host_meshes')
    focal=prior.role_list(target,cap)
    refs=prior.role_list(ref,cap)
    if not proof['occupied_source_area_by_index'] or not proof['focal']:
        require(set(focal)==set(proof['focal']),'wrong_current_world_axis_dimensions_or_literal_square_material_role_candidates')
    else:
        require(set(proof['focal'])<=set(focal)<={int(i) for i in proof['occupied_source_area_by_index']},
                'projected_footprint_source_indices_lost_a_true_maximum_or_admitted_nonhorizontal_object')
    require(set(refs)==set(proof['references']),'incorrect_side_dimensions_references_excluded_from_exact_ranking')
    for row in target['candidates']:
        i=row['object_index']
        b=roles.bounds(mesh[i])
        require(row['dimensions_m']==list(map(float,roles.extent(b))),
                'candidate_dimensions_are_not_from_current_actual_world_aabb')
        if 'projected_area_m2_exact' in row:
            known=proof['occupied_source_area_by_index'][str(i)]['area_m2_exact']
            require(row['projected_area_m2_exact']==known and row['projected_area_m2']==float(material.Q(known)),
                    'published_exact_occupied_footprint_summed_overlap_or_filled_a_real_hole')
    if proof['target'] is not None:
        prior.role_measurements({'candidates':[]},ref,cap,proof)
    return focal,refs


def footprint_check(fork,producer,cap,proven):
    by_index=proven['occupied_source_area_by_index']
    rows=fork['focal']['candidates']
    rows_by_index={row['object_index']:row for row in rows}
    work=producer['work']['task_focus']
    pruned=[]
    certified=[]
    for row in rows:
        method=row.get('projected_area_method')
        i=row['object_index']
        truth=by_index[str(i)]
        if method=='exact_oriented_boundary':
            certified.append(i)
        if method=='strict_upper_bound':
            other=row['competing_object_index']
            winning=rows_by_index[other]
            upper=material.Q(truth['xy_box_area_m2_exact'])
            area=material.Q(by_index[str(other)]['area_m2_exact'])
            actual=material.Q(truth['area_m2_exact'])
            require(other!=i and truth['source_triangles']>=32 and winning.get('projected_area_m2_exact')==str(area)
                    and winning['projected_area_method'] in ('exact_polygon_union','exact_oriented_boundary')
                    and actual<=upper<area and row['projected_area_upper_m2_exact']==str(upper)
                    and row['competing_area_m2_exact']==str(area) and 'projected_area_m2_exact' not in row,
                    'pruning_proof_strict_exact_current_bounds_below_actual_certified_material_not_satisfied')
            pruned.append({'current_object_index':i,'competing_object_index':other,'exact_true_material_m2':str(actual),
                           'independent_exact_box_upper_m2':str(upper),'competing_exact_material_m2':str(area),
                           'avoided_source_rows':len(cap['meshes'][i]['faces'])})
        elif method is not None:
            require(method in ('exact_polygon_union','exact_oriented_boundary') and
                    row['projected_area_m2_exact']==truth['area_m2_exact'],
                    'claimed_certificate_disagrees_with_independent_vertical_interval_union')
    require(work['footprint_source_faces']<=4096
            and work['footprint_clip_checks']+work.get('footprint_boundary_checks',0)<=8192
            and work.get('footprint_bound_pruned_candidates',0)==len(pruned)
            and work.get('footprint_bound_pruned_faces',0)==sum(x['avoided_source_rows'] for x in pruned)
            and work.get('footprint_winding_certificates',0)==len(certified),
            'actual_source_bound_certificate_work_or_total_reported_clip_check_cap')
    return {'measured':work,'pruned':pruned,'certified_current_original_objects':certified}


def disposition(proof):
    if not proof['focal']:
        return 'unmatched_focal'
    if len(proof['focal'])>1:
        return 'ambiguous_focal'
    if not proof['references']:
        return 'unmatched_reference'
    if len(proof['winners'])>1:
        return 'ambiguous_reference'
    return None


def case_score(arm,label,folder,wire,producer,cap,truth,independent):
    body,images=wire['body'],wire['images']
    fork=body['facts']['task_focus']
    require(not wire['receipt'].get('rejected',False),'valid_bounded_task_demonstration_received_a_tool_protocol_error')
    if arm=='A' and label in FAIL and fork['reason']==FAIL[label]:
        require(body['status']==fork['status']=='unknown' and not images and not body.get('frames')
                and (producer is None if FAIL[label]=='unsupported_instruction' else producer['work']['raster_completed']==0),
                'actually_recorded_A_geometric_or_grammar_miss_returned_fabricated_bound_image')
        if FAIL[label]=='unsupported_instruction':
            require(not fork.get('binding') and not body.get('binding'),
                    'unsupported_baseline_grammar_contacted_host_or_bound_a_guess')
        else:
            require(producer['work']['task_focus']['footprint_clip_checks']==8192
                    and producer['work']['task_focus']['surface_pair_count']==0
                    and fork['focal']['status']=='unknown' and fork['focal']['selected'] is None
                    and fork['reference']['status']=='not_evaluated' and not body.get('facts',{}).get('focus'),
                    'claimed_failed_baseline_already_completed_material_selection_and_surface_proof')
        return {'status':body['status'],'reason':fork['reason'],'physical':None,'actual_rasters':0,
                'task_focus':fork,'unresolved_known_baseline':True,
                'footprint_work':producer['work']['task_focus'] if producer else None}
    require(producer is not None and body['binding']['capture_state']==cap['capture_state']
            and body['binding']['scene_revision']==cap['revision']
            and body['binding']['document_epoch']==cap['host_identity']['document_epoch']
            and producer['facts']['task_focus']==fork
            and all(fork['binding'][p]==body['binding'][p] for p in ('capture_state','scene_revision','document_epoch','source_binding_sha256')),
            'public_geometric_role_claim_lacks_actual_current_scene_capture_and_unmodified_original_return')
    verify_role_rows(fork,cap,truth)
    losing=disposition(truth)
    if losing is not None:
        target,ref=fork['focal'],fork['reference']
        require(body['status']==fork['status']=='unknown' and fork['reason']==losing
                and producer['work']['raster_completed']==0 and not images and not body.get('frames')
                and ref['selected'] is None,
                'unmatched_or_tied_role_displayed_other_object_or_claimed_false_source')
        if losing.endswith('_focal'):
            require(target['selected'] is None and ref['status']=='not_evaluated',
                    'tied_or_empty_target_gives_reference_selected')
        if losing=='ambiguous_focal':
            require(set(target['tied_object_indices'])==set(truth['focal']),'recorded_exact_same_max_tie_rows_incomplete')
        if losing=='ambiguous_reference':
            require(set(ref['tied_object_indices'])==set(truth['winners']),'recorded_exact_surface_tie_rows_incomplete')
        return {'status':body['status'],'reason':losing,'physical':None,'actual_rasters':0,'task_focus':fork}
    require(fork['status']=='resolved' and prior.role_value(fork['focal']['selected'],cap)==truth['target']
            and prior.role_value(fork['reference']['selected'],cap) in truth['winners'],
            'public_true_decisive_focus_or_reference_not_selected_from_geometric_winning_rows')
    footprint=footprint_check(fork,producer,cap,truth) if truth['occupied_source_area_by_index'] else None
    if arm=='B' and label in ('dense_floor','floor_with_tessellated_l_plate'):
        require(footprint['pruned'] and footprint['pruned'][0]['independent_exact_box_upper_m2']=='4'
                and footprint['pruned'][0]['competing_exact_material_m2']=='448'
                and footprint['pruned'][0]['avoided_source_rows']==256,
                'dense_distractor_was_not_avoided_by_strictly_dominated_certified_actual_occupied_area')
    if arm=='B' and label in ('dense_floor','floor_with_tessellated_ring'):
        require(truth['target'] in footprint['certified_current_original_objects']
                and footprint['measured']['footprint_boundary_checks']>0,
                'actual_dense_ring_recovery_did_not_certify_occupied_boundary_with_original_source_rows')
    physical=prior.physical(arm,label,folder,wire,producer,cap,truth)
    return {'status':body['status'],'reason':fork['reason'],'physical':physical,
            'actual_rasters':physical['actual_rasters'],'task_focus':fork,'surface_binding':independent,'footprint':footprint}


def fixture(root,files,held):
    cwd=root/'preflight/fixture'
    binding=pin(cwd/'ASSET_BINDING.json')
    stock=pin(cwd/'STOCK_CAPTURE_INDEX.json')
    marks=read(binding['path'])
    scenarios=read(stock['path'])['scenarios']
    require(marks['passed'] and marks['save_count']==marks['source_authoring_saves']==1 and marks['rasters']==0
            and set(marks['assets'])==set(scenarios)==set(NATIVE)
            and marks['stock']==stock and marks['baseline']==official(root,'A')[0]
            and marks['plan']==files['plan'] and marks['admission']==files['admission'],
            'actual_retessellated_same_asset_fixture_authority_not_pinned_to_original_readback')
    for mark in marks['assets'].values():
        for p in mark.values():
            verified(p)
    for name in ('authoring','proof','builder','builder_dependency','references','matrix'):
        verified(marks[name])
    statements=read(marks['matrix']['path'])
    require(set(statements['arguments'])==set(NATIVE.values())
            and statements['source']=={k:raw for k,(raw,_) in held.items()},
            'native_roster_does_not_reuse_signed_public_geometry_task_inputs')
    natural(statements['arguments']['role01'],held['role01'][1]['arguments'])
    natural(statements['arguments']['dense_floor'],held[KNOWN[1]][1]['arguments'])
    require(statements['arguments']['dense_floor']==held[KNOWN[2]][1]['arguments'],
            'native_dense_case_changed_closed_public_task_text_or_combination_meaning')
    return {**files,'asset_binding':binding,'stock':stock,'requests':marks['matrix'],'refs':marks['references'],
            'source_tessellation':marks['proof'],'initial_authoring':marks['authoring']},marks,scenarios,statements


def scene_source(cap,name,marks,scopes):
    p=scopes[name]
    mark=marks['assets'][name]
    require(mark['original_capture']==p['raw'],'current_native_object_rows_came_from_different_stock_capture')
    raw=read(verified(p['raw']))
    ids=[x['object_id'] for x in cap['meshes']]
    order=[[x['name'],x['object_id']] for x in cap['meshes']]
    require(order==p['stock_order'] and geometry.persistent_sha(cap)==geometry.persistent_sha(raw)
            and ids==sorted(set(ids)) and ids==[geometry.object_id(x['name']) for x in cap['meshes']]
            and set(cap['host_identity']['object_instances'])==set(ids)==set(prior.dense.thin.side_map(cap)),
            'actual_original_or_dense_stock_mesh_ordinal_vertices_source_faces_or_display_changed')
    totals=[len(ids),sum(len(x['vertices']) for x in cap['meshes']),sum(len(x['faces']) for x in cap['meshes'])]
    require(totals=={'original':[21,148,184],'dense':[21,575,940]}[name],
            'original_or_dense_pinned_stock_topology_denominator_changed')
    return {'independent_complete_ordered_geometry_sha256':geometry.persistent_sha(cap),
            'original_asset':mark['asset'],'stock_raw':p['raw'],'objects_vertices_faces':totals}


def physical_match(coarse,fine,changed):
    old={m['name']:m for m in coarse['meshes']}
    new={m['name']:m for m in fine['meshes']}
    require(old.keys()==new.keys() and list(old)==list(new),'retessellation_changed_native_owner_ordinals_or_objects')
    require(prior.dense.thin.side_map(coarse)==prior.dense.thin.side_map(fine),'original_visible_or_hidden_topology_roles_changed')
    proof={}
    for k,x in old.items():
        y=new[k]
        if k not in changed:
            require((x['vertices'],x['faces'])==(y['vertices'],y['faces']),
                    'only_specified_occupied_material_surface_may_be_retessellated')
        else:
            require(roles.bounds(x)==roles.bounds(y)
                    and all(v[2]==x['vertices'][0][2] for v in (*x['vertices'],*y['vertices'])),
                    'tessellated_world_surface_plane_or_footprint_world_bounds_changed')
            proof[k]=material.exact_partition(x,y)
            require(proof[k]['dense_triangles']==changed[k] and
                    all(len(children)==64 for children in proof[k]['dense_source_rows_by_original_parent']),
                    'independent_64_native_children_per_current_original_hole_or_L_source_missing')
    return proof


def calibration(root):
    a,held=inputs(root)
    files,marks,scopes,requests=fixture(root,a,held)
    current={k:read(p['raw']['path']) for k,p in scopes.items()}
    sources={k:scene_source(c,k,marks,scopes) for k,c in current.items()}
    proof={}
    geometry_laws={}
    for label in KNOWN:
        capture=held[label][1]['capture']
        args=held[label][1]['arguments']
        natural(args,args)
        name='M21' if label.endswith('l_plate') else 'M05'
        if label!='role01':
            count=256 if name=='M21' else 512
            geometry_laws[label]=physical_match(current['original'],capture,{name:count})
        proof[label]=geometry_proof(capture,label)
    native_shape=physical_match(current['original'],current['dense'],{'M05':512,'M21':256})
    floor=geometry_proof(current['dense'],'dense_floor')
    require((floor['actual_target_name'],floor['actual_reference_names'],floor['distance_sq_m2'])==('M05',['M12'],'1')
            and [156,0] in [list(a) for a in floor['source_row_pairs'][str(floor['winners'][0])]],
            'exact_current_dense_source_nearest_surface_support_does_not_preserve_prior_true_geometry')
    holes=material.assert_fixture_footprint(current['dense'],{'ring':'M05','l_shape':'M21'},roles)
    return {'passed':True,'formal_Blender':0,'models':0,'actual_rasters':0,'fixture':files,**scripts(),
            'native_ordered_captures':sources,'independent_material_coverage_after_real_reopen':holes,
            'retessellation_material_parent_source_rows':native_shape,'single_variable_actual_material_proofs':geometry_laws,
            'independent_scope_proofs':proof,
            'independent_native_roles':{name:geometry_proof(current[name],label) for name,label in NATIVE.items()}}


def archive_source(root):
    replay=load(Path(__file__).with_name('disclosed_replay.py'),'authorized_previous_review_archive_provenance')
    inventory,requests=replay.frozen_inputs(root)
    require(set(inventory['scenarios'])==set(LEGACY)|set(ROLES)|set(KNOWN),
            'public_baseline_plus_authorized_previous_four_plus_disclosed_three_requires_eleven_original_cases')
    return inventory,requests


def archive_arm(root,arm,inventory,requests):
    scope=root/'preflight/disclosed_replay'/arm
    installed,_site=official(root,arm)
    site=read(installed['path'])
    done=read(scope/'RESULT.json')
    child=read(scope/'CHILD_CLOSE.json')
    capture=read(scope/'CAPTURE.json')
    source=read(scope/'STARTUP/initialize_RX.bin')['result']['_meta']['human_eye']
    require(done['passed'] and done['closed_process_exit']==0 and child['source_host_closed']
            and done['formal_Blender']==child['formal_Blender']==done['model_calls']==child['model_calls']==0
            and capture==inventory and read(scope/'REQUESTS.json')==requests
            and done['capture_sha256']==child['capture_sha256']==digest(scope/'CAPTURE.json')
            and done['request_sha256']==digest(scope/'REQUESTS.json') and done['public_envelopes']==len(requests)+2
            and (scope/'PROCESS_STDERR.bin').stat().st_size==0 and source['production_mode']
            and source['source_sha256']==site['source_sha256'],
            'archive_grader_not_actual_isolated_installed_public_stdio_close_or_original_exact_geometry_arguments')
    assembled={}
    effects=[]
    for i,item in enumerate(requests,3):
        label=item['label']
        p=scope/label
        tx,rx=(read(p/f'{channel}.bin') for channel in ('TX','RX'))
        dispatched=read(p/'DISPATCH.json')
        entry=done['cases'][label]
        require(tx['id']==rx['id']==i and tx['method']=='tools/call'
                and tx['params']['name']=='human_eye_scene_observe'
                and all(dispatched[k]==entry[k] for k in dispatched),
                'actual_closed_process_archive_wire_or_raster_charge_out_of_order')
        natural(tx['params']['arguments'],item['arguments'])
        body,images=view.old.public_payload(rx)
        pfile=p/'PRODUCER.json'
        producer=read(pfile) if pfile.is_file() else None
        cap=capture['scenarios'][label]
        proof=geometry_proof(cap,label)
        wire={'body':body,'images':images,'tx':tx,'rx':rx,'receipt':{'started_ns':0,'closed_ns':entry['elapsed_ns']}}
        score=case_score(arm,label,scope,wire,producer,cap,proof,{'official_archive_capture':pin(scope/'CAPTURE.json')})
        require(entry['actual_rasters']==score['actual_rasters']<=2
                and entry['host_reads']==int(producer is not None) and len(entry.get('raster_events',[]))==entry['actual_rasters'],
                'archive_passive_raster_ledger_or_host_command_does_not_match_actual_current_task')
        effects.append((entry['actual_rasters'],entry['host_reads']))
        assembled[label]={'checked':score,'geometry':proof,'original_TX':pin(p/'TX.bin'),'original_RX':pin(p/'RX.bin'),
                          'actual_producer':pin(pfile) if producer is not None else None}
    return {'arm':arm,'cold_software_rasters':sum(x for x,_ in effects),'source_capture_reads':sum(x for _,x in effects),
            'exact_install':installed,'original_closed_replay':pin(scope/'RESULT.json'),
            'cases':assembled}


def archived(root):
    files,held=inputs(root)
    cap,req=archive_source(root)
    rows={a:archive_arm(root,a,cap,req) for a in 'AB'}
    a,b=(rows[x]['cases'] for x in 'AB')
    gains=[]
    for label in a:
        aa,bb=(x[label]['checked'] for x in (a,b))
        if label in KNOWN:
            require(aa.get('unresolved_known_baseline') is True and bb['status']=='complete'
                    and bb['physical']['delivered']['winning_source_pixels']>=16,
                    'disclosed_original_failure_did_not_independently_recover_an_actual_correct_TURN')
            gains.append(label)
        else:
            require(aa['status']==bb['status'] and aa['reason']==bb['reason'],
                    'original_five_or_previous_examined_inputs_lost_valid_semantics_or_negative_controls')
            if aa['physical']:
                require(aa['physical']['delivered']['PNG']['sha256']==bb['physical']['delivered']['PNG']['sha256'],
                        'prior_healthy_public_task_witness_png_changed')
    require(set(gains)==set(KNOWN),'disclosed_three_recovery_denominator_drift')
    return {'passed':True,'arms':rows,'formal_Blender':0,'model_calls':0,'archive_recoveries':gains,'fixture':files,
            'actual_software_rasters':sum(row['cold_software_rasters'] for row in rows.values()),**scripts()}


MODES=('NATURAL_WARM','NATURAL_NO_IMAGE')


def audit_natural_modes(arm,label,wires,observed,closed,cap,proof,first,folder):
    findings={}
    cold=wires[label]
    base=cold['tx']['params']['arguments']
    for mode in MODES:
        item=wires[mode]
        expected={**base,'include_image':mode=='NATURAL_WARM'}
        body=item['body']
        fork=body['facts']['task_focus']
        rc=item['receipt']
        selected=observed.get(rc['id'])
        p=selected['producer'] if selected else None
        require(item['tx']['params']['arguments']==expected and
                (p is None or p['work']['raster_completed']==0),'natural_mode_altered_literal_or_constructed_a_new_view')
        if arm=='A':
            why=first['reason']
            require(why==FAIL[label] and body['status']=='unknown' and fork['reason']==why
                    and not body.get('frames') and not item['images']
                    and (p is None if why=='unsupported_instruction' else
                         p['work']['task_focus']['result_cache_hit']),
                    'unresolved_baseline_warm_or_noimage_claims_a_bound_scene_or_changes_frozen_status')
        else:
            require(p is not None and fork['status']=='resolved'
                    and prior.role_value(fork['focal']['selected'],cap)==proof['target']
                    and prior.role_value(fork['reference']['selected'],cap) in proof['winners'],
                    'current_natural_warm_or_noimage_loses_binding_of_true_roles')
            if mode=='NATURAL_WARM':
                prior.warm_image(mode,item,{'wire':cold,'grade':first['physical'],'folder':folder},p,cap,
                                 prior.full_source_proof(cap,proof,body))
            else:
                require(body['status']=='predicted' and not body['frames'] and not item['images']
                        and body['facts']['focus']['sample'] is None
                        and body['facts']['focus']['region_ref']==cold['body']['facts']['focus']['region_ref'],
                        'no_image_natural_mode_created_pixels_or_no_longer_has_current_prior_source_ref')
        findings[mode]={'status':body['status'],'reason':fork['reason'],'host_reads':int(p is not None),
                        'original_tx':rc['tx'],'original_rx':rc['rx']}
    return findings


def actual_slot(root,name,arm,folder,files,marks,scopes,requests,*,replay):
    cfg,installed=official(root,arm)
    old_mark=marks['assets'][name]
    result,index,reg,ready,closed=(read(folder/key) for key in
        ('RESULT.json','WIRE_INDEX.json','REGISTERED.json','HOST_READY.json','HOST_CLOSED.json'))
    label=NATIVE[name]
    explicit=label+'_EXPLICIT'
    roster=(label,explicit,*(prior.CONTROL+MODES if replay else ()))
    gate_name='FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json'
    require(result['passed'] and not result['failures'] and result['replay_only']==replay
            and result['blender_started'] is not replay and result['actual_business_calls']==len(roster)
            and tuple(result['actual_business_labels'])==tuple(reg['public_business'])==roster
            and len(index)==result['public_wire_calls']==len(roster)+2
            and result['scope']==reg['scope']==name and reg['arm']==arm and result['model']==reg['models']==0
            and result['immutable_original_fixture']==old_mark['asset']
            and reg['fixture']==files['asset_binding'] and reg['installation']==cfg
            and reg['stage']==('qualify' if replay else 'run')
            and reg['freeze']==(None if replay else pin(root/'preflight'/gate_name)),
            'actual_closed_native_or_software_run_not_original_frozen_independent_scope_respecting_budget')
    # The inherited transport validator does not modify captured raw rows. Its
    # fixture callback uses this batch's exact reopened geometry and ordinals.
    prior.scene_source=lambda cap,_mark,scope:scene_source(cap,scope,marks,scopes)
    custody=prior.custody_scope(folder,installed,ready,closed,old_mark,name,replay)
    transitions=closed['controls' if replay else 'scope_controls']
    require([(x['operation'],x['before'],x['after']) for x in transitions]==[('finish',name,name)],
            'actual_native_cold_scope_swapped_assets_or_failed_to_readonly_close')
    tcp=flow.stock_tcp(folder,closed,pin,read,replay=replay)
    for row in tcp:
        c=row['actual_stock_capture']
        require(c is not None and row['event']['scenario']==name and row['event']['command']=='capture',
                'actual_stock_TCP_returned_incomplete_or_off_scope_current_original_geometry')
        scene_source(c,name,marks,scopes)
    wires=flow.public_transactions(folder,index,pin,read,installed['source_sha256'])
    require(tuple(x for x,w in wires.items() if w['tx']['method']=='tools/call')==roster,
            'actual_native_and_software_normal_public_tool_order_or_budget_changed')
    reports=flow.verify_profile(folder,wires,pin,read,installed)
    observed=reports['observed']
    w=wires[label]
    natural(w['tx']['params']['arguments'],requests['arguments'][label])
    have_profile=observed.get(w['receipt']['id'])
    p=have_profile['producer'] if have_profile else None
    actual=prior.matched_capture(tcp,w,replay) if w['body'].get('binding') else None
    require((actual is None)==(p is None),
            'actual_public_scope_is_neither_true_prehost_rejection_nor_a_single_bound_original_mesh_capture')
    known=read(old_mark['original_capture']['path'])
    truth=geometry_proof(known,label)
    first=case_score(arm,label,folder,w,p,actual,truth,old_mark['original_capture'])
    if arm=='B':
        require(first['physical'] is not None,'formal_native_candidate_does_not_actually_show_known_original_source')
    x=wires[explicit]
    args=x['tx']['params']['arguments']
    q=args['query']
    c=prior.matched_capture(tcp,x,replay)
    prior.known_selector(q['objects'][0],c,truth['target'])
    j,=truth['winners']
    prior.known_selector(q['focus']['task_region']['reference'],c,j)
    require(q['mode']=='active_observation' and q['focus']['task_region']['relation']=='nearest_surface'
            and len(q['objects'])==1 and args['include_image'] is True and 'task_instruction' not in args,
            'declared_old_native_display_control_already_chose_different_task_or_camera')
    old=observed[x['receipt']['id']]['producer']
    if old['work']['raster_completed']:
        control=prior.physical(arm,explicit,folder,x,old,c,truth)
    else:
        require(first['physical'] is not None,'cold_legacy_explicit_control_no_original_pixels')
        control=prior.warm_image(explicit,x,{'wire':w,'grade':first['physical'],'folder':folder},old,c,
                                prior.full_source_proof(c,truth,x['body']))
    related={'wire':x,'grade':control,'folder':folder}
    old_modes=prior.process_controls(folder,wires,observed,tcp,name,related,truth,replay) if replay else None
    modes=audit_natural_modes(arm,label,wires,observed,closed,known,truth,first,folder) if replay else {}
    valid_images=tuple(k for k,v in wires.items() if v['images'])
    reopened=prior.opened_files(folder,wires,custody['last_actual_close_ns'],valid_images)
    rlog=pin(folder/'probed/audit.jsonl')
    render_events=[event for raw in Path(rlog['path']).read_bytes().splitlines() if
                   (event:=json.loads(raw))['event']=='active_observation_render_attempt']
    expected_reads=int(p is not None)+1+(len(prior.CONTROL) if replay else 0)+sum(x['host_reads'] for x in modes.values())
    require(len(render_events)==first['actual_rasters']+control['actual_rasters']
            and len(valid_images)==result['originals_reopened'] and len(tcp)==expected_reads,
            'actual_hardware_work_scene_reads_or_postclosure_png_readback_denominator_changed')
    return {'passed':True,'arm':arm,'scope':name,'actual_rasters':len(render_events),
            'actual_public_business_calls':len(roster),'actual_public_wire_calls':len(index),'actual_stock_tcp_calls':len(tcp),
            'formal_Blender':int(not replay),'model_calls':0,'slot_elapsed_ns':result['complete_slot_ns'],
            'actual_original_result':pin(folder/'RESULT.json'),'closed_original_stock_index':pin(folder/'HOST_CLOSED.json'),
            'actual_original_wire_index':pin(folder/'WIRE_INDEX.json'),'active_runtime_source':cfg,
            'independent_roles_and_material':truth,'known_native_natural_task':first,
            'known_native_explicit_control':control,'actual_png_paths_rechecked_after_close':reopened,
            'process_custody':custody,'original_meter':rlog,'passive_private_producer':reports['raw_receipt'],
            'natural_original_request':w['receipt']['tx'],'natural_original_response':w['receipt']['rx'],
            'explicit_legacy_replay_controls':old_modes,'natural_warm_noimage_replay_controls':modes}


def public_controls(root):
    control=root/'preflight/product_controls'
    p=control/'controls/B'
    document=read(control/'controls.json')
    result=read(p/'RESULT.json')
    scope=read(p/'CAPTURE.json')['scenarios']
    require(result['passed'] and result['formal_Blender']==result['model_calls']==result['closed_process_exit']==0
            and result['source_host_closed'] and scope==document['captures']
            and document['requests']==read(p/'REQUESTS.json')
            and result['capture_sha256']==digest(p/'CAPTURE.json'),
            'ordered_raw_semantic_duplicate_and_equal_area_controls_did_not_close_real_stdio_with_exact_captures')
    evidence={}
    aliases={'equivalent_two_sentences':'role01','restored_two_sentences':'role01',
             'axis_reversal':'rail_none','equal_area_at_bound':KNOWN[2],'duplicate_in_dense_ring':KNOWN[2]}
    for n,item in enumerate(document['requests'],3):
        label=item['label']
        x=p/label
        tx,rx=read(x/'TX.bin'),read(x/'RX.bin')
        body,images=view.old.public_payload(rx)
        native=result['cases'][label]
        natural(tx['params']['arguments'],item['arguments'])
        require(tx['id']==rx['id']==n and tx['params']['name']=='human_eye_scene_observe',
                'actual_derived_control_live_original_tool_ID_or_reference_order_changed')
        if label=='unsupported_qualifier':
            require(not images and not body.get('binding') and not body.get('frames')
                    and body['status']=='unknown' and body['facts']['task_focus']['reason']=='unsupported_instruction'
                    and native['host_reads']==native['actual_rasters']==0,
                    'unhandled_condition_silently_ignored_and_used_to_bind_a_physical_figure')
            score={'status':body['status'],'reason':'unsupported_instruction'}
        else:
            case=aliases[label]
            c=scope[item['asset']]
            proof=geometry_proof(c,case)
            producer=read(x/'PRODUCER.json')
            if label=='restored_two_sentences' and native['actual_rasters']==0:
                require(body['status']=='complete' and len(images)==1 and producer['work']['frame_reuses']==1
                        and sha256(images[0]).hexdigest()==evidence['equivalent_two_sentences']['frame_sha256'],
                        'after_rejected_bad_instruction_original_public_path_never_recovered_previous_verified_source')
                score={'status':body['status'],'reason':None,'actual_rasters':0}
            else:
                w={'body':body,'images':images,'receipt':{'started_ns':0,'closed_ns':native['elapsed_ns']}}
                score=case_score('B',case,p,w,producer,c,proof,{'control_capture':pin(p/'CAPTURE.json')})
            if label=='equal_area_at_bound':
                require(score['reason']=='ambiguous_focal' and
                        {proof['occupied_source_area_by_index'][str(i)]['area_m2_exact'] for i in proof['focal']}=={'448'}
                        and not images and not any(row.get('projected_area_method')=='strict_upper_bound' for row in
                            body['facts']['task_focus']['focal']['candidates'] if row['object_index'] in proof['focal']),
                        'exact_equal_material_maximum_or_box_equality_was_pruned_or_emitted_a_false_image')
            elif label=='duplicate_in_dense_ring':
                tr=proof['occupied_source_area_by_index'][str(proof['target'])]
                require(tr['source_triangles']==513 and tr['unique_nondegenerate_xy_triangles']==512
                        and material.Q(tr['overlap_excess_m2_exact'])>0 and tr['area_m2_exact']=='448'
                        and producer['work']['task_focus']['footprint_duplicate_faces']==1,
                        'duplicate_projected_source_raised_true_union_area_reordered_owner_or_wrong_work_count')
            elif label=='axis_reversal':
                require(score['reason']=='unmatched_reference' and not images,
                        'reversed_side_was_ignored_or_silently_resolved_with_previous_reference')
        evidence[label]={'original_TX':pin(x/'TX.bin'),'original_RX':pin(x/'RX.bin'),
                         'status':score['status'],'reason':score['reason'],'raster_count':native['actual_rasters'],
                         'frame_sha256':sha256(images[0]).hexdigest() if images else None}
    return {'completed_source_control_process':pin(p/'RESULT.json'),'controls':evidence,
            'exact_same_source_area_controls':area_controls(control)}


def area_controls(control):
    actual=read(control/'EXACT_AREA_CONTROLS.json')
    def grid(origin,step,width,height,holes=()):
        x,y=map(material.Q,origin)
        dx,dy=map(material.Q,step)
        vertices=[(x+i*dx,y+j*dy,0) for j in range(height+1) for i in range(width+1)]
        k=width+1
        faces=[]
        for j in range(height):
            for i in range(width):
                if (i,j) not in holes:
                    a=j*k+i
                    faces.extend(((a,a+1,a+k+1),(a,a+k+1,a+k)))
        return {'vertices':vertices,'faces':faces}

    def combine(a,b):
        return {'vertices':a['vertices']+b['vertices'],'faces':a['faces']+
                [tuple(k+len(a['vertices']) for k in f) for f in b['faces']]}
    ring=grid((0,0),(1,1),8,8,{(i,j) for i in range(2,6) for j in range(2,6)})
    dupe={**ring,'faces':ring['faces']+[ring['faces'][0]]*20}
    island=combine(dupe,grid((3,3),('1/4','1/4'),4,4))
    plate=grid((0,0),('1/2','1/2'),4,4)
    proof={
        'ring':material.occupied_xy(ring,((4,4),(1,1))),
        'repeated_ring_sources':material.occupied_xy(dupe),
        'island_inside_hole':material.occupied_xy(island,((2.5,2.5),(3.5,3.5))),
        'real_overlap':material.occupied_xy(combine(plate,grid(('3/4','3/4'),('1/2','1/2'),4,4))),
        'point_touch':material.occupied_xy(combine(plate,grid((2,2),('1/2','1/2'),4,4)))}
    require(actual['software_rasters']==0 and set(proof)==set(actual['cases'])
            and all(row['area_m2_exact']==actual['cases'][k]['area']
                    and row['source_triangles']==actual['cases'][k]['footprint_source_faces'] for k,row in proof.items())
            and proof['ring']['query_occupied']==proof['island_inside_hole']['query_occupied']==[False,True]
            and proof['real_overlap']['overlap_excess_m2_exact']=='25/16'
            and actual['cases']['real_overlap']['method']=='exact_polygon_union',
            'overlap_dense_duplicate_ring_hole_island_or_point_touch_incorrect_after_independent_exact_union')
    return {'original_area_directed_assertions':pin(control/'EXACT_AREA_CONTROLS.json'),'independent_exact_xy':proof}


def aggregate(rows):
    return {name:sum(row[name] for row in rows.values()) for name in
            ('actual_rasters','actual_public_business_calls','actual_public_wire_calls','actual_stock_tcp_calls','formal_Blender','model_calls')}


def reconcile(rows):
    out={}
    for scope,label in NATIVE.items():
        old,new=(rows[scope+'_'+a] for a in 'AB')
        a,b=(row['known_native_natural_task'] for row in (old,new))
        focus=b['physical']
        control=old['known_native_explicit_control']
        require(old['natural_original_request']['sha256']==new['natural_original_request']['sha256']
                and b['status']=='complete' and len(b['task_focus']['focal']['candidates'])>0
                and focus['nearest']['distance_sq_m2']==control['nearest']['distance_sq_m2']
                and focus['delivered']['PNG']['sha256']==control['delivered']['PNG']['sha256'],
                'current_natural_recovery_witness_does_not_equal_independent_explicit_actual_original_source_and_bytes')
        out[scope]={'label':label,'A_actual_status':a['status'],'A_actual_reason':a['reason'],
                    'recovered_native':a['physical'] is None,'B_actual_status':b['status'],
                    'source_row':focus['nearest']['source_rows'][0],'B_first_valid_frame':focus['first_valid_frame'],
                    'B_source_pixels':focus['delivered']['winning_source_pixels'],
                    'B_png_equals_A_explicit':True,'original_png':focus['delivered']['PNG']}
    return out


def qualify(root):
    a,held=inputs(root)
    args=fixture(root,a,held)
    r=root/'preflight/production_replay_qualification'
    rows={f'{scope}_{arm}':actual_slot(root,scope,arm,r/f'{scope}_{arm}',*args,replay=True)
          for scope in NATIVE for arm in 'AB'}
    return {'passed':True,'arms':rows,**aggregate(rows),'fixture':args[0],**scripts(),
            'native_scope_rehearsal_without_Blender':reconcile(rows),'independent_public_and_area_controls':public_controls(root)}


def gate(root,arm,files):
    p=root/'preflight'/('FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json')
    admitted=pin(p)
    gate=read(p)
    marks=gate['inputs']
    require(gate['batch']==BATCH and gate['stage']==('baseline' if arm=='A' else 'candidate')
            and gate['asset_binding']==files['asset_binding'] and gate['task_matrix']==files['requests']
            and gate['baseline_installation']==official(root,'A')[0] and gate['candidate_installation']==official(root,'B')[0]
            and gate['limits']=={'native_slots':4,'model_calls':0,'actual_rasters_per_request':2,'additional_local_points':64}
            and all(p in marks for p in scripts().values()),
            'unfrozen_formal_execution_would_not_have_admitted_current_exact_source_or_budgets')
    for mark in marks:
        verified(mark)
    return admitted,gate


def inventory(folder):
    return prior.past.closed_inventory(folder)


def native_a(root,asset):
    a,held=inputs(root)
    args=fixture(root,a,held)
    f,_=gate(root,'A',args[0])
    folder=root/'slots'/f'{asset}_A'
    scored=actual_slot(root,asset,'A',folder,*args,replay=False)
    return {**scored,'formal_A_freeze':f,'closed_slot_original_manifest':inventory(folder),
            'fixture':args[0],**scripts()}


def native_ab(root):
    a,held=inputs(root)
    args=fixture(root,a,held)
    af,_=gate(root,'A',args[0])
    bf,approved=gate(root,'B',args[0])
    require(approved['baseline_freeze']==af and af in approved['inputs']
            and set(approved['baseline_audits'])==set(NATIVE),'actual_B_not_bound_to_both_closed_A_captures')
    rows={}
    retained={}
    for asset in NATIVE:
        a_f=approved['baseline_audits'][asset]
        expected=root/'preflight'/f'A_{asset.upper()}_AUDIT.json'
        recorded=verified(a_f)
        require(recorded==expected and a_f in approved['inputs'],'wrong_native_A_audit_input_receipt')
        row=read(recorded)
        old=root/'slots'/f'{asset}_A'
        require(row['passed'] and row['scope']==asset and row['arm']=='A' and row['formal_Blender']==1 and row['model_calls']==0
                and row['fixture']==args[0] and row['formal_A_freeze']==af and all(row[k]==v for k,v in scripts().items())
                and row['actual_original_result']==pin(old/'RESULT.json')
                and row['closed_slot_original_manifest']==inventory(old),'original_A_raw_bytes_changed_after_real_closure')
        rows[asset+'_A']=row
        retained[asset]=a_f
        rows[asset+'_B']=actual_slot(root,asset,'B',root/'slots'/f'{asset}_B',*args,replay=False)
    return {'passed':True,'arms':rows,**aggregate(rows),'fixture':args[0],**scripts(),
            'exact_candidate_freeze':bf,'acknowledged_original_A_audits':retained,'cross_arm':reconcile(rows)}


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    cli.add_argument('phase',choices=('calibrate','archive','qualify','original_A','dense_A','AB'))
    cli.add_argument('output',type=lambda p:Path(p).resolve())
    job=cli.parse_args()
    require(job.output.is_relative_to(job.root) and not job.output.is_relative_to(job.root/'review/admin'),
            'acceptance_receipt_path_outside_current_authorized_evidence')
    bind(job.root)
    if job.phase.endswith('_A'):
        report=native_a(job.root,job.phase[:-2])
    else:
        report={'calibrate':calibration,'archive':archived,'qualify':qualify,'AB':native_ab}[job.phase](job.root)
    print(json.dumps(prior.save(job.output,report),ensure_ascii=False),flush=True)
