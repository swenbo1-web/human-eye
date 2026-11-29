"""Independent grading of original cross-plane, stock TCP and public observations."""

import argparse
from copy import deepcopy
from fractions import Fraction as F
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

import numpy as np


BATCH = 'M4-ACTIVE-OBSERVATION-CROSS-PLANE-001'
PAST = 'M4-ACTIVE-OBSERVATION-USABILITY-001'
PLAN = '758633fb4aa1577da129c4a777fbc6cc7320bf3f57ac51e2fd20b81f9640d194'
A_COMMIT = '6250d1dc29bdc890f40d3e248f8bbd088da3168c'
A_RUNTIME = 'f6ea5967ff1049efa792276b1d34b23717895ad5ae3ba86de1d14fdd9451b089'
PAST_GRADER = '39e165a67aaf7e7355b631afff32c6af9c2b6f53ada2962f08698d7932182525'
PAST_FLOW = '4787bcca751e99b832b68f289261f293f5ec032b818d149756afc34c748b5c41'
PAST_FEEDBACK = '8742a87a84ad4f2c48948057c6b8df726bd4bb462eff36af843991da3d30557c'
PAST_GUIDES = 'a6824cc10bb169c91892ca3bb815cb1ab5f157ed8a111a79fab30908a1e70572'
Q = ('q02s', 'q02w', 'q03s', 'q03w', 'q05s', 'q05w')
KNOWN_RECOVERIES = set(Q) - {'q03s'}
TASKS = (*Q, 'CLOSED')
SCOPES = ('RAIL', 'EASY', *TASKS)
BASELINE_PIXELS = dict(zip(TASKS, (0, 0, 7769, 0, 0, 0, 0), strict=True))
ARCHIVES = {
    'q02s': 'c55422e9051f8cf92fac996957494f4d8e19f8b7f08c042851fdf582cd5a52a9',
    'q02w': '75e9456ff47e700cbbc40ae3b04e85dea5d2fc1c700685517780ac5d9899060d',
    'q03s': '39656ff5da6cc1198071bd1d675663238be80cded22fd9669595c44defafc08b',
    'q03w': 'ad353c9c52625f73772bb4a6568534f6ee5a044b92f966a2adf64693faf39297',
    'q05s': '524d1a3cb51afadbe83ce6f7962fc1ffed342b566b0ee6921a03fdc7780de40c',
    'q05w': '5f2368419380a091f7e6ff571d54a4867150c5e9d00f0dec6f52797f5549dbb6',
}


def load(path, name):
    spec = spec_from_file_location(name, path)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def bind(root):
    global base, connected, visual, oracle, patch, pixel, thin, flow, cross, pin, read, emit
    paths = root.parent / PAST / 'postflight/frozen_sources/verification/m4_active_observation_usability_001'
    require(digest(paths/'grade.py') == PAST_GRADER and digest(paths/'public_flow_audit.py') == PAST_FLOW,
            'frozen_independent_full_frame_or_public_flow_dependency_changed')
    base = load(paths/'grade.py', 'frozen_independent_usability')
    base.bind(root.parent/PAST)
    connected, visual = base.prev, base.pg
    oracle, patch, pixel, thin = base.oracle, base.patch, base.pixel, base.thin
    pin, read, emit = base.pin, base.read, base.emit
    flow = load(paths/'public_flow_audit.py', 'frozen_independent_public_flow')
    cross = load(Path(__file__).with_name('cross_plane_oracle.py'), 'current_exact_projective_ray_verifier')
    visual.OCCLUDED = ('CLOSED',)
    visual.basic_probe = basic_probe
    visual.verify_contour = inspect_contour


def installation(root, arm):
    path = (root.parent/PAST if arm == 'A' else root)/'preflight/INSTALL_CUSTODY.json'
    custody = read(path)
    require(custody['passed'] and (arm != 'A' or
            (custody['candidate_commit'], custody['source_sha256']) == (A_COMMIT, A_RUNTIME)),
            'actual_installed_A_not_previous_sealed_product')
    return pin(path), custody


def archive_documents(root):
    past = root.parent/PAST
    directory = past/'review/admin'
    paths = {name:directory/'holdout_inputs'/f'{name}.json' for name in (*Q, 'q07w')}
    paths['visible'] = root.parent/'M4-NEAREST-FOCUS-CONNECTED-OCCLUDER-PATCH-001/preflight/fixture/stock_capture/VISIBLE.json'
    out = {}
    for name, path in paths.items():
        original = pin(path)
        if name in ARCHIVES:
            require(original['sha256'] == ARCHIVES[name], 'published_prior_original_task_source_drift/'+name)
        value = read(path)
        out['p07w' if name == 'q07w' else name] = {
            'record':original, 'raw':value if 'capture' in value else {'capture':value},
        }
    return out


def authored(root):
    f = root/'preflight/fixture'
    files = {key:pin(f/name) for key, name in {
        'blend':'main.blend','asset_binding':'ASSET_BINDING.json','truth':'TRUTH.json',
        'requests':'REQUESTS.json','source':'CURRENT_SOURCE.json',
    }.items()}
    asset, truth, requests, native = (read(files[k]['path']) for k in ('asset_binding','truth','requests','source'))
    stock = pin(f/'STOCK_CAPTURE_INDEX.json')
    require(root.name == BATCH and digest(root/'review/PLAN.md') == digest(root/'preflight/ADMIN_PLAN.md') == PLAN
            and truth['asset_sha256'] == files['blend']['sha256'] and base.serial.same_pin(asset['stock'], stock),
            'actual_frozen_plan_or_stock_capture_is_not_same_authored_fixture')
    return files, truth, requests, native, archive_documents(root)


def earlier_misses(root):
    directory = root.parent/PAST/'review/admin'
    f, g = (pin(directory/name) for name in ('FEEDBACK_PROOF.json','CALIBRATED.json'))
    require((f['sha256'], g['sha256']) == (PAST_FEEDBACK, PAST_GUIDES), 'published_previous_independent_diagnosis_changed')
    proof, guides = read(f['path'])['B'], read(g['path'])
    reports = {}
    for name in Q:
        folder = directory/'holdout_runs/B'/name
        prod, reply = (read(folder/k) for k in ('PRODUCER.json','RESPONSE.json'))
        row = proof[name]
        expected_foreground, old_points = (('Item 368',4),0) if name.startswith('q02') else (
            (('Item 212',46),0) if name=='q03w' else ((('Item 290',63),8) if name.startswith('q05') else (None,24)))
        foreground = row['initial_foreground']
        require(row['additional_points']==old_points and
                (expected_foreground is None or [list(expected_foreground)+[16]]==foreground),
                'earlier_full_raster_blocker_not_the_genuine_source_row/'+name)
        if name.startswith('q05'):
            require(row['attempts']==[{'name':'Item 407','row':6,'state':'seed_crosses_target_plane','samples':8}],
                    'earlier_archived_actual_failed_eight_point_crossing_statement_wrong')
        decision = prod['facts']['focus']['sample']
        current = BASELINE_PIXELS[name]
        require(decision['primary_surface_pixels']==current and reply,
                'earlier_discovered_case_qualification_does_not_match_original_producer')
        reports[name] = {'original_archived_pixels':current,'original_frame_blockers':foreground,
            'actual_prior_rejected_leads':row['attempts'],'prior_local_samples':old_points,
            'producer':pin(folder/'PRODUCER.json'),'reply':pin(folder/'RESPONSE.json')}
    prior = {key:guides[key]['camera_pixels'] for key in ('q02','q03','q05')}
    require([prior[key]['opening_091'] for key in prior]==[6145,9058,10349]
            and prior['q05']['opening_024']==prior['q05']['opening_130']==0,
            'published_earlier_geometry_control_did_not_have_measured_open_interval')
    return {'measured_historical_rays':prior,'historical_per_case':reports,
            'original_independent_feedback':f,'original_independent_guides':g}


def physical_scene(cap, label, truth, native, sources):
    return base.source_proof(cap, truth['cases'][label], native['scenarios'][label], label, sources)


def capture_set(root, truth, native, sources):
    cap = pin(root/'preflight/cross_plane_calibration/CAPTURE.json')
    raw = read(cap['path'])['scenarios']
    proofs = {label:physical_scene(raw[label],label,truth,native,sources) for label in (*TASKS,'EASY')}
    proofs['RAIL']=rail_scene(raw['RAIL'],truth,native)
    exact_pairs = {}
    for tag in ('q02','q03','q05'):
        a, b = (raw[tag+s] for s in 'sw')
        roles = thin.side_map(a), thin.side_map(b)
        changes = []
        for i, (old,new) in enumerate(zip(a['meshes'], b['meshes'], strict=True)):
            require(patch.world_source(old)==patch.world_source(new) and old['color_rgb']==new['color_rgb']
                    and roles[0][old['object_id']]==roles[1][new['object_id']],
                    'same_geometry_native_seam_pair_has_different_actual_world_occlusion/'+tag)
            if old['faces']!=new['faces']:
                changes.append((i,sum(u!=v for u,v in zip(old['faces'],new['faces'],strict=True))))
        require(changes,'mate_pair_contains_no_actual_indexed_source_topology_difference/'+tag)
        exact_pairs[tag]=changes
    return cap, raw, proofs, exact_pairs


def basic_probe(arm, label, producer, checks):
    stage = producer.get('stages',{}).get('focus_view_direction_selection')
    name = stage.get('chosen_candidate') if stage else None
    if not cross.selected(name):
        return base.probe_baseline('B',label,producer,checks)
    require(arm=='B' and len(checks)==2 and not any(stage['votes'].values()),
            'cross_plane_camera_before_original_verified_focus_exhausted')
    classic = max(stage['votes'],key=stage['votes'].__getitem__)
    ordinary = {**producer,'stages':{**producer['stages'],
        'focus_view_direction_selection':{**stage,'chosen_candidate':classic}}}
    mapped = [checks[0],{**checks[1],'target_to_eye_unit':stage['directions_world'][classic]}]
    return {**connected.original_probes('B',label,ordinary,mapped),'old_choice':name}


def inspect_contour(arm,label,producer,capture,source,body,checks,probes,done):
    return cross.inspect(arm,label,producer,capture,source,body,checks,probes,done,
                         base,connected,visual,oracle,patch,pixel,thin)


def one_task(arm,label,folder,tx,rx,prod,capture,timing,truth,proofs,previous,rasters):
    key=label.removesuffix('_WARM').removesuffix('_NO_IMAGE')
    actual=tx['params']['arguments']['query']
    t=truth['cases'][key]
    require(actual['mode']=='active_observation' and len(actual['objects'])==1 and
            actual['focus']['task_region']['relation']=='nearest_surface' and set(actual['focus'])=={'task_region'},
            'bad_or_hint_injected_actual_public_selected_task')
    sel,ref=(base.verify_selector(s,capture,n) for s,n in (
        (actual['objects'][0],t['target']),(actual['focus']['task_region']['reference'],t['reference'])))
    adapted=deepcopy(tx)
    q=adapted['params']['arguments']['query']
    q['objects']=[{'name':sel['actual_stock_name']}]
    q['focus']['task_region']['reference']={'name':ref['actual_stock_name']}
    known={**truth,'cases':{**truth['cases'],key:{**t,'expected_source_triangle_indices':[0]}}}
    scored=connected.grade_case(arm,label,folder,adapted,rx,prod,capture,timing,known,proofs,previous,rasters)
    scored['actual_public_bindings']={'target':sel,'reference':ref}
    return scored


def task_results(arm,cases):
    out={}
    for label in TASKS:
        row=cases[label]
        counts=[z['winning_source_pixels'] for z in row['constructed_frames']]
        require(len(counts)==2 and counts[0]==0,'a_q_case_was_scored_without_actual_first_then_second_frames/'+label)
        earned=counts[1]>=16
        require(row['first_valid_frame']==(2 if earned else None),'reported_second_view_qualification_disagrees_with_full_owner_pixels')
        if label=='q03s':
            require(earned,'stock_current_preservation_positive_q03s_unexpectedly_lost')
        if label=='CLOSED':
            require(not earned and counts[1]==0 and row['status']=='unknown','actual_closed_control_claimed_fabricated_open_source')
        contour=row['contour'] or {}
        out[label]={'pixels':counts,'qualified':earned,'observed_stop':row['stop_reason'],
                    'previous_archived_qualified':BASELINE_PIXELS[label]>=16,
                    'independently_verified_new_stage':bool(contour.get('new_cross_plane_proof',{}).get('selected_pose'))}
    return out


def quality_comparison(a,b):
    out=base.compare(a,b,TASKS)
    av,bv=task_results('A',a),task_results('B',b)
    for label,case in out.items():
        won=not av[label]['qualified'] and bv[label]['qualified']
        require(not won or bv[label]['independently_verified_new_stage'],
                'actual_native_path_claims_witness_improvement_without_verified_cross_plane_proof/'+label)
        case.update(new_true_recovery=won, prior_archived_qualified=BASELINE_PIXELS[label]>=16,
                    native_A_passed_despite_archived_baseline_miss=av[label]['qualified'] and BASELINE_PIXELS[label]<16)
    return out


def score_software(root,arms,namespace='cross_plane_controls/owned_call_replay'):
    fixture,truth,corpus,native,sources=authored(root)
    cap,scenes,proofs,paired=capture_set(root,truth,native,sources)
    expected={row['label']:row['arguments'] for row in corpus}
    all_scores={}
    for arm in arms:
        location=root/'preflight'/namespace/arm
        source=pin(location/'CAPTURE.json')
        result,closed=(read(location/k) for k in ('RESULT.json','CHILD_CLOSE.json'))
        labels=tuple(result['cases'])
        require(set(SCOPES)=={key.removesuffix('_WARM').removesuffix('_NO_IMAGE') for key in labels}
                and source['sha256']==result['capture_sha256']==closed['capture_sha256']
                and read(source['path'])['scenarios']==scenes
                and closed['passed'] and closed['source_host_closed'] and result['source_host_closed']
                and result['closed_process_exit']==result['formal_Blender']==result['model_calls']==0
                and len(labels)==result['host_reads']==closed['host_reads'] and result['public_envelopes']==len(labels)+2
                and all(all(result['cases'][e['label']][k]==v for k,v in e.items()) for e in closed['events']),
                'actual_installed_software_source_runtime_or_real_closed_envelope_denominator_wrong')
        init,tools=(read(location/'STARTUP'/f'{n}_RX.bin') for n in ('initialize','tools_list'))
        meta=init['result']['_meta']['human_eye']
        _,installed=installation(root,arm)
        require(meta['source_kind']=='installed_distribution' and meta['source_sha256']==installed['source_sha256'],
                'software_rubric_cannot_qualify_without_installed_actual_runtime')
        visual.ORDER=labels
        checked={}
        originals={}
        for label in labels:
            key=label.removesuffix('_WARM').removesuffix('_NO_IMAGE')
            loc=location/label
            tx,rx,producer=(read(loc/n) for n in ('TX.bin','RX.bin','PRODUCER.json'))
            current=scenes[key]
            params=expected.get(label,expected[key])
            if label.endswith('_NO_IMAGE'):
                params={**params,'include_image':False}
            require(tx['params']['arguments']==params,
                    'offline_actual_call_or_captured_current_corpus_changed/'+label)
            row=result['cases'][label]
            grade=one_task(arm,label,location,tx,rx,producer,current,row['elapsed_ns'],truth,proofs,checked,row['actual_rasters'])
            require(not row['actual_rasters'] or [e['view'] for e in row['raster_events']]==
                    [e['view'] for e in grade['constructed_frames']], 'offline_real_renderer_call_inventory_not_same_as_original_result')
            checked[label]=grade
            originals[label]={k:pin(loc/k) for k in ('TX.bin','RX.bin','PRODUCER.json')}
            require(originals[label]['TX.bin']['bytes']==row['request_bytes'] and originals[label]['RX.bin']['bytes']==row['response_bytes'],
                    'actual_closed_software_public_wire_byte_count_inconsistent')
        rasters=sum(v['actual_rasters'] for v in checked.values())
        require(rasters==16,'unexpected_actual_software_quality_denominator')
        all_scores[arm]={'formal_case_results':checked,'case_dispositions':task_results(arm,checked),
                        'software_rasters':rasters,'software_result':pin(location/'RESULT.json'),'original_wires':originals,
                        'actual_installed_source':meta,'tool_directory_sha256':base.old.fingerprint(tools['result']['tools'])}
    congruence=quality_comparison(*(x['formal_case_results'] for x in all_scores.values())) if arms=='AB' else None
    return {'passed':True,'fixture':fixture,'same_shape_pairs':paired,'arms':all_scores,
            'cross_arm':congruence,'audit_script':pin(__file__),'oracle':pin(cross.__file__),
            'formal_Blender':0,'models':0,'offline_actual_rasters':sum(x['software_rasters'] for x in all_scores.values())}


def rail_choice(cap):
    """Apply the frozen world bounds rule to the raw full live rail inventory."""
    boxes=[]
    for i,row in enumerate(cap['meshes']):
        values=np.asarray(row['vertices'],dtype=np.float64)
        low,high=values.min(axis=0),values.max(axis=0)
        boxes.append((i,tuple(high-low),tuple((low+high)/2)))
    eligible=[x for x in boxes if x[1]==(2,2,0)]
    require(len(eligible)==1,'ordinary_rail_directory_rule_not_a_unique_actual_square_target')
    target=eligible[0]
    west=target[2][0]-target[1][0]/2
    refs=sorted((west-(x[2][0]+x[1][0]/2),x[0]) for x in boxes if x[1]==(1,11,6) and x[2][0]+x[1][0]/2<west)
    require(refs and (len(refs)==1 or refs[0][0]<refs[1][0]),'ordinary_rail_reference_not_unique_for_bound_decreasing_X_rule')
    return target[0],refs[0][1],[gap for gap,_ in refs]


def observe_stock_cap(tcp,w,scene,*,replay):
    rec=w['receipt']
    actual=[r['actual_stock_capture'] for r in tcp if r['event']['scenario']==scene
            and r['event']['command'] in ('capture','capture_active_observation') and r['actual_stock_capture'] is not None
            and (replay or rec['started_ns']<=r['event']['started_ns']<=r['event']['stock_host_done_ns']<=rec['closed_ns'])]
    expected=w['body']['binding']['capture_state']
    actual=[a for a in actual if a['capture_state']==expected]
    require(actual and (replay or len(actual)==1),'actual_current_full_TCP_geometry_not_bound_to_public_response/'+rec['label'])
    return actual[-1]


def audit_process_stages(folder,install,ready,closed,*,replay):
    evidence=[]
    for name in ('ordinary','probed'):
        d=folder/name
        sp,ex=(read(d/f) for f in ('SPAWN.json','CLOSED.json'))
        config=read(sp['normal_production_config']['path'])
        require(sp['pid']==ex['pid'] and ex['process_exit']==ex['trailing_bytes']==0
                and sp['started_ns']<=ex['close_started_ns']<=ex['closed_ns'] and ex['closed_from_public_eof']
                and (d/'TRAILING_STDOUT.bin').stat().st_size==0 and sp['profile']==(name=='probed')
                and config['blender']['host']=='127.0.0.1' and config['blender']['port']==ready['port']
                and all(k not in config for k in ('region_task_evidence','source_region_measurement'))
                and Path(config['project_root']).resolve(strict=True)==Path(install['installation']['path']).resolve(strict=True)
                and sp['normal_production_config']==pin(sp['normal_production_config']['path'])
                and sp['installed_production_source']==pin(Path(install['installation']['path'])/'human_eye_plugin/production_server.py'),
                'actual_ordinary_and_private_readonly_processes_changed_same_registered_wheel_or_failed_normal_eof')
        evidence.append({'phase':name,'spawn':pin(d/'SPAWN.json'),'close':pin(d/'CLOSED.json'),
                         'wall_ns':ex['closed_ns']-sp['started_ns']})
    stop=read(folder/'HOST_EXIT.json')
    require(stop['read_only_close']==closed and stop['returncode']==0 and ready['initial_scope']=='RAIL',
            'actual_stock_peer_or_loopback_did_not_close')
    if replay:
        require(closed['read_only_replay'] and closed['closure_requested'] and closed['scenario']=='RAIL',
                'offline_loopback_qualification_disposition_not_closed')
    else:
        spawn=read(folder/'BLENDER_SPAWN.json')
        require(ready['pid']==closed['pid']==stop['pid']==spawn['pid'] and closed['failure'] is None
                and closed['restored_scope']=='RAIL' and closed['raw_host_geometry_unchanged']
                and closed['asset_before']==closed['asset_after']==ready['asset']
                and closed['initial']==ready['initial_capture']==pin(closed['initial']['path'])
                and closed['final']==pin(closed['final']['path']),
                'actual_owned_Blend_and_original_RAIL_current_asset_or_read_only_close_changed')
    return evidence


def rail_scene(cap,truth,native):
    case=truth['cases']['RAIL']
    mark=case['archived_capture']
    require(mark==pin(mark['path']) and mark['sha256']=='e25186f04ac8aa65d286eb959419b8080575fe14960ec7edac5570d3e26afdcb'
            and case['archive']==pin(case['archive']['path'])
            and case['archive']['sha256']=='f5469ae84503fdad436f2d6dd86efaa6666f1af1fb80ef9b38af15cbc1ece8ce',
            'ordinary_scene_not_the_preexisting_fixed_original_rail_asset')
    lab=native['scenarios']['RAIL']
    old=read(mark['path'])
    live=thin.side_map(cap)
    original=thin.side_map(old)
    order=oracle.scene_binding(cap,lab,live,'RAIL')
    require(oracle.persistent_sha(cap)==lab['stock_normalized_geometry_sha256']
            and (len(cap['meshes']),sum(len(m['vertices']) for m in cap['meshes']),sum(len(m['faces']) for m in cap['meshes']))==(21,148,184)
            and all(all(a[k]==b[k] for k in ('object_id','name','vertices','faces','edges')) and live[a['object_id']]==original[b['object_id']]
                    for a,b in zip(cap['meshes'],old['meshes'],strict=True)),
            'actual_public_rail_uses_a_recreated_reordered_or_wrong_existing_evaluated_mesh_capture')
    oi,ri,gaps=rail_choice(cap)
    target,ref=(cap['meshes'][i] for i in (oi,ri))
    require(target['object_id']==case['current_target_id'] and ref['object_id']==case['current_ref_id'],
            'authored_role_truth_does_not_match_independent_actual_public_rail_bounds')
    gap,pairs=oracle.exact_nearest(target,ref)
    require(gap==F(1,4) and any(x[0]==0 for x in pairs),'independent_actual_rail_gap_is_not_half_metre_on_observed_source')
    return {'current_actual_source_order':order,'winning_current_object_index':oi,'reference_current_object_index':ri,
            'source_triangle_index':0,'exact_gap_squared_m2':str(gap),'legal_nearest_source_pairs':sorted(pairs),
            'ordinary_original_asset':case['archive'],'archived_complete_geometry':mark,'independent_west_wall_gaps':gaps}


def tool_args(w):
    return w['tx']['params']['arguments']


def callback_binding(scope,row,wires,cap):
    w=wires[scope+'_DIRECTORY']
    out=w['body']
    kinds={}
    require(w['receipt']['run']=='ordinary' and w['receipt']['scope']==scope and tool_args(w)['query']=={'mode':'directory'}
            and out['status']=='complete' and out['result_kind']=='scene_directory' and not w['images']
            and row['rpc_id']==w['receipt']['id'] and row['response_sha256']==w['receipt']['rx']['sha256']
            and out['directory_sha256']==row['directory_sha256'] and out['binding']==row['source_binding'],
            'ordinary_selected_roles_do_not_come_from_real_current_published_directory')
    for k in ('target','reference'):
        match=[m for m in cap['meshes'] if m['object_id']==row[k]['object_id']]
        require(len(match)==1 and row[k] in out['objects'] and match[0]['name']==row[k]['name'],
                'ordinary_selected_directory_id_or_name_is_not_current_stock_object')
        kinds[k]={'id':row[k]['object_id']}
    return kinds


def rail_public(folder,wires,tcp,truth,native,stock,source_docs,replay):
    raw=wires['RAIL_NEAREST']
    cap=observe_stock_cap(tcp,raw,'RAIL',replay=replay)
    physical=rail_scene(cap,truth,native)
    rows=read(folder/'DISCOVERY_BINDINGS.json')
    require({r['scenario'] for r in rows}=={'RAIL','EASY'} and len(rows)==2,
            'ordinary_public_discovery_receipt_wrong_scope_roster')
    details={r['scenario']:callback_binding(r['scenario'],r,wires,stock[r['scenario']]) for r in rows}
    rail=details['RAIL']
    public_objs=wires['RAIL_DIRECTORY']['body']['objects']
    by_id={m['object_id']:m for m in public_objs}
    require(len(by_id)==len(public_objs) and len(public_objs)==21,
            'actual_ordinary_asset_directory_did_not_publish_complete_identifier_inventory')
    for obj in cap['meshes']:
        item=by_id[obj['object_id']]
        coords=np.asarray(obj['vertices'])
        require(item['bbox_min']==coords.min(axis=0).tolist() and item['bbox_max']==coords.max(axis=0).tolist(),
                'actual_live_directory_bounds_not_same_as_current_full_rail_capture')
    selected=physical['winning_current_object_index'],physical['reference_current_object_index']
    require((rail['target']['id'],rail['reference']['id'])==tuple(cap['meshes'][i]['object_id'] for i in selected),
            'actual_rail_discovery_did_not_use_unique_size_and_nearest_lower_X_rule')
    rule=next(row['role_selection'] for row in rows if row['scenario']=='RAIL')
    require(rule['kind']=='unique_flat_2m_square_panel_and_nearest_west_side_wall'
            and rule['ordinary_wall_x_gaps_m']==physical['independent_west_wall_gaps']==[0.5,13.5],
            'bound_public_ordinary_rail_roles_selector_did_not_apply_the_documented_numeric_tie_break')
    seen=wires['RAIL_DEFAULT']
    require(tool_args(seen)=={'query':{'mode':'active_observation'},'include_image':False}
            and seen['body']['status'] in ('unknown','predicted') and not seen['body']['frames']
            and seen['body']['image_delivery']['new_raster_attempts']==0
            and not seen['images'] and wires['RAIL_DIRECTORY']['receipt']['id']<raw['receipt']['id'],
            'ordinary_default_empty_overview_or_real_directory_recovery_not_exercised')
    wanted={'mode':'active_observation','objects':[rail['target']],
            'focus':{'task_region':{'reference':rail['reference'],'relation':'nearest_surface'}}}
    for label in ('RAIL_NEAREST','RAIL_WARM','RAIL_NO_IMAGE'):
        w=wires[label]
        require(tool_args(w)=={'query':wanted,'include_image':label!='RAIL_NO_IMAGE','response_detail':'full'}
                and w['receipt']['run']=='ordinary' and w['receipt']['scope']=='RAIL' and not w['receipt']['rejected'],
                'a_routine_ordinary_observation_did_not_use_the_discovered_roles_or_exact_no_image_option')
    focus=raw['body']['facts']['focus']
    nearest=connected.public_nearest(cap,{'facts':{'focus':focus}},raw['body'],physical)
    frames=flow.public_frame(raw,folder,cap,pin,selected[0],0)
    hot=wires['RAIL_WARM']
    hot_frames=flow.public_frame(hot,folder,cap,pin,selected[0],0)
    none=wires['RAIL_NO_IMAGE']
    require(len(frames)==1 and frames==hot_frames and frames[0]['same_frame_primary_pixels']>=16
            and raw['body']['image_delivery']['new_raster_attempts']==1
            and hot['body']['image_delivery']['new_raster_attempts']==0 and not none['images'] and not none['body']['frames']
            and none['body']['image_delivery']['new_raster_attempts']==0,
            'ordinary_current_first_frame_sufficiency_or_same_original_warm_and_no_image_receipts_wrong')
    ref=focus['region_ref']
    results={}
    for label,scope,bound in (('RAIL_REF_CURRENT','RAIL',rail),('RAIL_STALE_REF','EASY',details['EASY'])):
        w=wires[label]
        require(tool_args(w)=={'query':{'mode':'source_region','region_ref':ref,'reference':bound['reference'],
                'requested_facts':['surface_proximity']},'include_image':False,'response_detail':'full'}
                and w['receipt']['scope']==scope and not w['images'],
                'actual_current_or_stale_ordinary_reference_not_the_original_read_only_return')
        body=w['body']
        if scope=='RAIL':
            measure=body['task_result']['facts']['surface_proximity']
            require(body['status']=='complete' and body['task_result']['region_ref']==ref
                    and measure['status']=='measured' and measure['value']['distance_m']==0.5,
                    'ordinary_same_generation_reference_is_not_accurate_original_half_metre_distance')
        else:
            measure=None
            require(w['receipt']['rejected'] and body['status']=='error' and body['error']=='source_region_ref_document_epoch_changed',
                    'ordinary_previous_asset_reference_not_rejected_on_real_next_document')
        results[label]={'public_reply':w['receipt']['rx'],'disposition':body['status'],'actual_reused_measurement':measure}
    recovered=wires['EASY_RECOVERY']
    args=tool_args(recovered)
    require(recovered['receipt']['scope']=='EASY' and recovered['receipt']['id']>wires['RAIL_STALE_REF']['receipt']['id']
            and args['query']['objects']==[details['EASY']['target']] and not recovered['receipt']['rejected']
            and args['query']['focus']=={'task_region':{'reference':details['EASY']['reference'],'relation':'nearest_surface'}}
            and recovered['body']['facts']['focus']['region_ref']['host_id']==details['EASY']['target']['id'],
            'same_normal_process_did_not_recover_with_current_source_bound_observation')
    easy=observe_stock_cap(tcp,recovered,'EASY',replay=replay)
    easy_source=physical_scene(easy,'EASY',truth,native,source_docs)
    eas=flow.public_frame(recovered,folder,easy,pin,easy_source['winning_current_object_index'],0)
    require(len(eas)==1 and eas[0]['same_frame_primary_pixels']>=16
            and recovered['body']['image_delivery']['new_raster_attempts']==1,
            'current_easy_recovery_after_stale_did_not_produce_one_actual_readable_source_frame')
    return {'public_default_overview_status':seen['body']['status'],'default_overview_public_wire':seen['receipt']['rx'],
            'directory_actual_role_bindings':details,'directory_original_receipt':pin(folder/'DISCOVERY_BINDINGS.json'),
            'actual_ordinary_first_frame':frames[0],'actual_ordinary_nearest':nearest,'actual_ordinary_geometry':physical,
            'warm_reused':True,'no_image_zero_raster':True,'real_current_and_stale_refs':results,
            'recovery_after_stale':recovered['receipt']['rx'],'actual_recovery_first_frame':eas[0]}


def image_readbacks(folder,wires,close_ns):
    source=pin(folder/'IMAGE_REOPEN.json')
    originals=read(source['path'])
    expected=('RAIL_NEAREST','RAIL_WARM','EASY_RECOVERY',*TASKS)
    require(tuple(z['label'].removesuffix('_IMAGE_REOPEN') for z in originals)==expected,
            'ordinary_rail_and_each_actual_directed_case_missing_same_host_closed_image_readbacks')
    for name,row in zip(expected,originals,strict=True):
        wire=wires[name]
        frames=[f for f in wire['body']['frames'] if f['frame_identity']==row['frame_identity']]
        actual=pin(row['png']['path'])
        require(len(frames)==len(wire['images'])==1 and actual==row['png']
                and wire['receipt']['id']==row['public_rpc_id']
                and Path(actual['path']).is_relative_to(folder) and frames[0]['image_ref']==row['image_ref']
                and frames[0]['image_sha256']==actual['sha256']==row['native_mcp_content_sha256']
                and Path(actual['path']).read_bytes()==wire['images'][0]
                and row['method']=='direct_same_host_file_from_public_full_image_path'
                and row['closed_slot_reopened_ns']>=close_ns and row['reopened_ns']>=wire['receipt']['closed_ns'],
                'actual_closed_direct_original_image_path_does_not_match_public_proven_source_png')
    return {'original_readback':source,'direct_official_image_paths_after_close':originals}


def audit_slot(root,arm,location,fixture,truth,corpus,native,source_docs,scenes,*,replay):
    baseline,installed=installation(root,arm)
    result,index,registered,ready,closed=(read(location/n) for n in
        ('RESULT.json','WIRE_INDEX.json','REGISTERED.json','HOST_READY.json','HOST_CLOSED.json'))
    business=('RAIL_DEFAULT','RAIL_DIRECTORY','RAIL_NEAREST','RAIL_WARM','RAIL_NO_IMAGE',
              'RAIL_REF_CURRENT','EASY_DIRECTORY','RAIL_STALE_REF','EASY_RECOVERY',*TASKS)
    require(result['passed'] is True and not result['failures'] and registered['arm']==arm
            and registered['fixture']==fixture['asset_binding'] and registered['installation']==baseline
            and tuple(result['actual_business_labels'])==tuple(registered['public_business'])==business
            and result['replay_only']==replay and result['blender_started'] is not replay
            and result['model']==registered['models']==0
            and result['actual_business_calls']==len(business)==16 and result['public_wire_calls']==len(index)==20
            and result['immutable_original_fixture']==fixture['blend']
            and result['immutable_ordinary_asset']==truth['cases']['RAIL']['archive']
            and result['originals_reopened']==10,
            'installed_ordinary_and_active_actual_work_denominator_or_independent_read_only_sources_changed')
    if replay:
        require(registered['stage']=='qualify' and registered['freeze'] is None,'replay_incorrectly_claims_frozen_live_approval')
    else:
        expected=root/'preflight'/('FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json')
        require(registered['stage']=='run' and registered['freeze']==pin(expected),'closed_live_slot_uses_unapproved_frozen_bytes')
    processes=audit_process_stages(location,installed,ready,closed,replay=replay)
    tcp=flow.stock_tcp(location,closed,pin,read,replay=replay)
    require(len(tcp)==16,'actual_stock_TCP_bridge_request_denominator_wrong')
    controls=closed['controls' if replay else 'scope_controls']
    expected=[('switch','RAIL','EASY'),('fresh_connector','EASY','EASY'),
              *[('switch',a,b) for a,b in zip(SCOPES[1:],SCOPES[2:])],('finish','CLOSED','RAIL')]
    require([(e['operation'],e['before'],e['after']) for e in controls]==expected,
            'private_owned_scene_switches_or_stock_original_rail_final_restore_not_in_fixed_sequence')
    if not replay:
        for i,e in enumerate(controls,1):
            require(read(location/'control'/f'{i:03d}_RX.json')==e and e['request']==pin(e['request']['path'])
                    and ready['opened_ns']<=e['started_ns']<=e['closed_ns']<=closed['close_ns'],
                    'actual_readonly_native_scope_phase_suspended_or_altered')
            if e['operation']=='fresh_connector':
                continue
            for phase in ('before','after'):
                mark=e[phase+'_capture']
                require(mark==pin(mark['path']),'closed_stock_source_scope_receipt_hash_wrong')
                src=read(mark['path'])
                if e[phase]=='RAIL':
                    rail_scene(src,truth,native)
                else:
                    physical_scene(src,e[phase],truth,native,source_docs)
    wires=flow.public_transactions(location,index,pin,read,installed['source_sha256'])
    require(tuple(label for label,w in wires.items() if w['tx']['method']=='tools/call')==business,
            'actual_public_tool_phase_order_was_not_the_registered_fixed_itinerary')
    tools=[wires[k+'_TOOLS_LIST']['rx']['result']['tools'] for k in ('ordinary','probed')]
    require(tools[0]==tools[1] and sum(t['name']=='human_eye_scene_observe' for t in tools[0])==1,
            'private_observed_returns_changed_public_ordinary_installed_registry')
    ordinary=rail_public(location,wires,tcp,truth,native,scenes,source_docs,replay)
    profile=flow.verify_profile(location,wires,pin,read,installed)
    require(set(profile['observed'])=={wires[label]['receipt']['id'] for label in TASKS},
            'private_actual_producer_capture_added_an_ordinary_user_path_or_omitted_priority_cases')
    expected_calls={r['label']:r['arguments'] for r in corpus}
    visual.ORDER=TASKS
    checked={}
    addresses={}
    render=[]
    for label in TASKS:
        w=wires[label]
        rec=w['receipt']
        require(rec['run']=='probed' and rec['scope']==label and not rec['rejected']
                and tool_args(w)==expected_calls[label],
                'original_prior_diagnosis_scene_does_not_receive_the_exact_named_current_binding_request')
        observed=profile['observed'][rec['id']]
        physical=observe_stock_cap(tcp,w,label,replay=replay)
        geometric=physical_scene(physical,label,truth,native,source_docs)
        producer=observed['producer']
        actual=producer['work']['raster_completed']
        grade=one_task(arm,label,location,w['tx'],w['rx'],producer,physical,
                       rec['closed_ns']-rec['started_ns'],truth,{label:geometric},checked,actual)
        require(actual==w['body']['image_delivery']['new_raster_attempts']==2,
                'actual_two_rasters_not_measured_on_same_scored_current_tool_request')
        checked[label]=grade
        render.extend((i+1,z['view']) for i,z in enumerate(grade['constructed_frames']))
        addresses[label]={'original_TX':rec['tx'],'original_RX':rec['rx'],'original_private_producer':observed['file']}
    render_audits={}
    for run,expected in (('ordinary',[(1,'SCENE')]*2),('probed',render)):
        log=pin(location/run/'audit.jsonl')
        events=[json.loads(r) for r in Path(log['path']).read_bytes().splitlines()]
        actual=[(e['attempt'],e['view_name']) for e in events if e['event']=='active_observation_render_attempt']
        require(actual==expected,'actual_installed_producer_draw_phase_log_disagrees_with_independent_raster_inventory')
        render_audits[run]={'original_log':log,'raster_attempts':actual}
    require(len(render)==14,'independent_fixed_native_raster_denominator_violates_per_case_limits')
    reopen=image_readbacks(location,wires,read(location/'probed/CLOSED.json')['closed_ns'] if replay else closed['close_ns'])
    return {'passed':True,'arm':arm,'model_calls':0,'formal_Blender':int(not replay),'actual_rasters':16,
            'actual_public_business_calls':16,'actual_public_wire_calls':20,'complete_slot_ns':result['complete_slot_ns'],
            'runtime_source_sha256':installed['source_sha256'],'run_result':pin(location/'RESULT.json'),
            'closed':pin(location/'HOST_EXIT.json'),'public_wires':pin(location/'WIRE_INDEX.json'),
            'cases':checked,'case_raw_addresses':addresses,'case_dispositions':task_results(arm,checked),
            'tool_directory_sha256':base.old.fingerprint(tools[0]),'native_worker_wire':{'transport':'stock_BlenderMCPHost_loopback_TCP',
               'host_source':'readonly_replay' if replay else 'genuine_owned_stock_Blender','calls':len(tcp),
               'TX_bytes':sum(e['event']['tx']['bytes'] for e in tcp),'RX_bytes':sum(e['event']['rx']['bytes'] for e in tcp),
               'processes':processes,'closed_stock_peer':pin(location/'HOST_CLOSED.json')},
            'public_flow':{'ordinary':ordinary,'passive_runtime_trace':profile['raw_receipt'],
                'private_profile_writes_ns':profile['measured_writes_ns'],'raster_audits':render_audits,'image_readbacks':reopen}}


def calibrate(root):
    fixture,truth,_,native,sources=authored(root)
    cap,scenes,proofs,pairs=capture_set(root,truth,native,sources)
    historical=earlier_misses(root)
    observed=pin(root/'preflight/cross_plane_calibration/RESULT.json')
    raw=read(observed['path'])
    require(raw['passed'] and raw['source']==cap and raw['model']==raw['actual_blender']==0
            and raw['raster_count']==77 and set(raw['cases'])==set(TASKS),
            'actual_open_and_closed_fixed_direction_calibration_bundle_wrong')
    fixed=historical['measured_historical_rays']
    for label,table in raw['cases'].items():
        original=fixed[label[:-1]] if label!='CLOSED' else {k:0 for k in fixed['q02']}
        offsets=np.r_[0,np.cumsum([len(x['faces']) for x in scenes[label]['meshes']])]
        oi=proofs[label]['winning_current_object_index']
        require(dict((k,n['pixels']) for k,n in table.items())==original,'native_fixed_guide_evidence_not_same_qualified_source_pixels')
        for guide in table.values():
            f=guide['frame_record']
            value=read(f['path'])
            require(pin(f['path'])==f and value['PNG']==pin(value['PNG']['path']) and value['NPZ']==pin(value['NPZ']['path'])
                    and value['target_current_object_index']==oi and value['target_source_triangle_index']==0,
                    'calibration_original_png_and_owner_arrays_do_not_bind_same_original_source')
            with np.load(value['NPZ']['path'],allow_pickle=False) as npz:
                mask=(npz['owners']==oi)&(npz['triangle_ids']==offsets[oi])
                require(np.array_equal(offsets,npz['face_patch_offsets']) and int(mask.sum())==guide['pixels']==value['source0_pixels']
                        and sha256(mask.tobytes()).hexdigest()==value['task_owner_mask_sha256'],
                        'current_fixed_pose_array_ground_truth_was_not_independent_correct_target_triangle')
    return {'passed':True,'fixture':fixture,'current_guide':observed,'current_guide_rasters':77,'historical':historical,
            'exact_current_per_scope_source':proofs,'same_shape_material_and_topology_only_pairs':pairs,
            'reopened_current_capture':cap,'original_grade':pin(__file__),'independent_cross_plane_oracle':pin(cross.__file__),
            'models':0,'formal_Blender':0}


def grade_runtime(root,arms,*,replay):
    fixture,truth,corpus,native,source_docs=authored(root)
    _,scenes,_,pairs=capture_set(root,truth,native,source_docs)
    scores={}
    for a in arms:
        if not replay:
            path=root/'preflight'/('FROZEN_BASELINE.json' if a=='A' else 'FROZEN_CANDIDATE.json')
            gate=read(path)
            require(gate['batch']==BATCH and gate['limits']['actual_rasters_per_request']==2
                    and gate['limits']['formal_Blender']==2 and gate['limits']['model_calls']==0
                    and gate['limits']['additional_points']==64 and gate['limits']['batch_points']==8,
                    'actual_approved_real_native_slot_limit_changed')
            required={Path(__file__).resolve(),Path(cross.__file__).resolve()}
            require(required<={Path(f['path']) for f in gate['inputs']}
                    and all(pin(f['path'])==f for f in gate['inputs']),'current_immutable_rubric_dependency_not_frozen_or_changed')
        parent=root/('preflight/production_replay_qualification_final' if replay else 'slots')
        scores[a]=audit_slot(root,a,parent/a,fixture,truth,corpus,native,source_docs,scenes,replay=replay)
    return scores,pairs


def acknowledge(root):
    judged,_=grade_runtime(root,'AB',replay=True)
    fixture,truth,_,native,sources=authored(root)
    _,scenes,_,_=capture_set(root,truth,native,sources)
    previous=root.parent/'M4-NEAREST-FOCUS-ENUMERABLE-VIEWS-001/preflight/GRADER_CALIBRATION_FINAL.json'
    failed=root.parent/'M4-NEAREST-FOCUS-TASK-GEOMETRY-001/preflight/A_BASELINE_AUDIT.json'
    try:
        read(previous)
    except (ValueError,json.JSONDecodeError) as error:
        bad_json=str(error)
    else:
        raise ValueError('malformed_frozen_prior_whole_json_accepted')
    require(read(failed)['passed'] is False,'earlier_failed_frozen_ack_is_not_a_good_admission')
    altered=deepcopy(scenes['q02s'])
    altered['meshes'][0],altered['meshes'][1]=altered['meshes'][1],altered['meshes'][0]
    try:
        physical_scene(altered,'q02s',truth,native,sources)
    except ValueError as error:
        bad_order=str(error)
    else:
        raise ValueError('invalid_current_owner_order_was_incorrectly_repaired_by_evidence_reader')
    return {'passed':True,'actual_unmodified_live_entry_preflight':judged,'formal_Blender':0,'models':0,
            'actual_software_cli_rasters':32,'truncation_refusal':bad_json,'incorrect_mesh_order_refusal':bad_order,
            'malformed_historical_input_sha256':digest(previous),'failed_original_ack':pin(failed),'fixture':fixture,
            'wrapped_same_active_scorer':pin(__file__),'current_cross_plane_oracle':pin(cross.__file__)}


def formal(root,arms):
    scores,shapes=grade_runtime(root,arms,replay=False)
    if arms=='A':
        return {**scores['A'],'audit_script':pin(__file__)}
    q=quality_comparison(scores['A']['cases'],scores['B']['cases'])
    return {'passed':True,'arms':scores,'cross_arm':q,'actual_rasters':32,'formal_Blender':2,'model_calls':0,
            'new_native_recoveries':[name for name,row in q.items() if row['new_true_recovery']],
            'historical_misses_already_visible_in_native_A':[name for name,row in q.items() if row['native_A_passed_despite_archived_baseline_miss']],
            'native_B_source_positive_count':sum(row['B_first_valid_frame']==2 for row in q.values()),
            'same_complete_pair_shape':shapes,'audit_script':pin(__file__)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('phase',choices=('calibrate','ack','offline-A','offline-AB','A','AB'))
    parser.add_argument('output',type=Path)
    job=parser.parse_args()
    bind(job.root)
    if job.phase.startswith('offline-'):
        outcome=score_software(job.root,job.phase.split('-')[1])
    elif job.phase in ('calibrate','ack'):
        outcome=(calibrate if job.phase=='calibrate' else acknowledge)(job.root)
    else:
        outcome=formal(job.root,job.phase)
    emit(job.output,outcome)


if __name__=='__main__':
    main()
