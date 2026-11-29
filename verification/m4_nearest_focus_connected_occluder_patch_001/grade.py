"""Independent actual-source scorer for the connected occluder patch comparison."""

import argparse
from copy import deepcopy
from fractions import Fraction as F
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import math
from pathlib import Path

import numpy as np


BATCH='M4-NEAREST-FOCUS-CONNECTED-OCCLUDER-PATCH-001'
PREVIOUS='M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'
PLAN='86718c41db7e56d2be9f1789e902ea30cf2c05a503c18cea42056707282b642d'
A_COMMIT='69adacd94721bb4bfcb58c6ae593bb329dc3da7b'
A_RUNTIME='e5d76460576cce51d4442e9926248b17b0151af89c4604ff60d8723c094762fc'
STOCK='395a8982905cd2220a754369b5e15e5d9cb4f4ff8d56b3ec7ef0449765ff1cc3'
PRIOR_GRADE='03caf707ea5f6e0fb3c283d8b18c9e5ea232445a7e090b21e41c102caa7c400d'
PRIOR_CONTOUR='d7902d0a239011f0b7350f534d24a84267d631c6c63801dad6673da547dea506'
ARCHIVES={
    'd01':'7553a00fc88006b7eaefcbd2f4c63ef46e71800249be6d44b7b3ad8c7c4ae059',
    'd02':'658055ff426eace65b0233862f3ab3b7b97dc6fa0d7cd284b74ef713b9533b2b',
    'd03':'21ddac5d0f68bcbdff07a32f08938ef09854c200e4faaf93aea61a609d740afa',
    'd04':'6937201d729993ef97bfb6f711af91003a60b27e6e3dcab9989a29430035a52c',
    'd05':'8246c0455b59e92f0d662c898192061b795ae3f49e561193c9fd0d346340deda',
    'd06':'065b71dfc6678976bb1a5715a4685a111aa4e178877c1d3dcefff13fb4c01bfa',
}
PAIRS=(('d01','d02'),('d03','d04'),('d05','d06'))
DEFAULT='d01'
PRIMARY=(*ARCHIVES,'SELF_OCCLUSION','VISIBLE')
ORDER=(DEFAULT,DEFAULT+'_WARM',DEFAULT+'_NO_IMAGE',*PRIMARY[1:])
OCCLUDED=('d05','d06','SELF_OCCLUSION')
RASTERS=15
CAL='connected_patch_calibration'
SOFTWARE='connected_patch_product_controls/owned_call_replay'


def load(path,name):
    spec=spec_from_file_location(name,path)
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def bind(root):
    global prior, old, pixel, original_case, original_contour, original_probes, original_samples, original_compare
    global patch, oracle, full, wire, pin, read, require, emit, original_lattice
    past=root.parent/PREVIOUS
    folder=past/'postflight/frozen_sources/verification/m4_nearest_focus_occluder_edge_view_001'
    if digest(folder/'grade.py')!=PRIOR_GRADE or digest(folder/'contour_oracle.py')!=PRIOR_CONTOUR:
        raise ValueError('actual_preceding_public_source_frame_audit_or_world_oracle_changed')
    prior=load(folder/'grade.py','frozen_occluder_edge_grade')
    prior.bind(past)
    patch=load(Path(__file__).with_name('patch_oracle.py'),'connected_patch_independent_oracle')
    oracle,full,wire,old,pixel=prior.oracle,prior.previous,prior.wire,prior.old,prior.pixel
    pin,read,require,emit=prior.pin,prior.read,patch.require,prior.emit
    original_case,original_contour,original_probes,original_samples=(prior.grade_case_entry,prior.verify_contour,
                    prior.basic_probe,prior.candidate_samples)
    original_compare=prior.compare
    for module in (prior,prior.prior,prior.prior.last,wire):
        module.DEFAULT,module.PRIMARY,module.ORDER,module.RASTERS=DEFAULT,PRIMARY,ORDER,RASTERS
    before=read(past/'preflight/INSTALL_CUSTODY.json')
    require(before['candidate_commit']==A_COMMIT and before['source_sha256']==A_RUNTIME,'fixed_old_installed_identity_changed')
    prior.A_COMMIT,prior.A_RUNTIME,prior.A_WHEEL=A_COMMIT,A_RUNTIME,before['wheel']['sha256']
    wire.A_COMMIT,wire.A_RUNTIME,wire.A_WHEEL=A_COMMIT,A_RUNTIME,before['wheel']['sha256']
    prior.OCCLUDED=OCCLUDED
    prior.PREVIOUS=PREVIOUS
    prior.STOCK_HOST=STOCK
    prior.inputs=inputs
    prior.CAL,prior.SOFTWARE=CAL,SOFTWARE
    prior.compare=compare
    prior.live_source=wire.live_source=live_source
    prior.grade_case_entry=wire.grade_case_entry=grade_case
    prior.verify_contour=verify_contour
    prior.basic_probe=basic_probe
    prior.public_nearest=public_nearest
    oracle.actual_edge_support=strict_edge_support
    original_lattice=full.front.intervals
    full.front.intervals=patch.strict_centres


def inputs(root):
    fixture_dir=root/'preflight/fixture'
    f={'blend':'main.blend','asset_binding':'ASSET_BINDING.json','truth':'TRUTH.json',
       'requests':'REQUESTS.json','source':'CURRENT_SOURCE.json'}
    fixture={k:pin(fixture_dir/n) for k,n in f.items()}
    truth,requests,native=(read(fixture[k]['path']) for k in ('truth','requests','source'))
    asset=read(fixture['asset_binding']['path'])
    index=pin(fixture_dir/'STOCK_CAPTURE_INDEX.json')
    stock=read(index['path'])
    require(root.name==BATCH and digest(root/'review/PLAN.md')==digest(root/'preflight/ADMIN_PLAN.md')==PLAN
            and previous_pin(asset['stock_capture_index'],index) and native['default_scenario']==DEFAULT
            and truth['asset_sha256']==fixture['blend']['sha256'] and tuple(x['label'] for x in requests)==ORDER
            and set(native['scenarios'])==set(stock['scenarios'])==set(PRIMARY),'fixed_source_rubric_or_reopened_stock_root_drifted')
    history=root.parent/PREVIOUS/'review/admin/connectivity_diagnostic'
    previous_truth=pin(history/'TRUTH.json')
    previous_calibration=pin(history/'CALIBRATED.json')
    require(previous_truth['sha256']=='5d4a83f6ae97c3e30b974cf9ec01a7c52bde0a849e0b17e051d11fc654a0cdc2'
            and previous_calibration['sha256']=='e6a21e89c5a7436d921914f7b44354ba75af5cec63dd02b7431ba54cd8ad53ed',
            'previous_independent_equal_shape_truth_or_reachable_guide_evidence_changed')
    previous_source=read(previous_truth['path'])
    known={}
    for label,h in ARCHIVES.items():
        old_source=pin(history/'holdout_inputs'/f'{label}.json')
        require(old_source['sha256']==h,'sealed_previous_actual_discovery_geometry_changed/'+label)
        known[label]={'source':old_source,'original':read(old_source['path'])['capture'],
                      'independent_original_truth':previous_source[label]}
    for label,v in stock['scenarios'].items():
        source=pin(fixture_dir/'stock_capture'/f'{label}.json')
        observed=read(source['path'])
        expected=native['scenarios'][label]
        require(previous_pin(v['raw'],source) and oracle.persistent_sha(observed)==v['capture_geometry_sha256']
                ==expected['stock_normalized_geometry_sha256'] and [[q['name'],q['object_id']] for q in observed['meshes']]
                ==v['stock_order']==expected['stock_order'],'actual_shipped_stock_authoring_reopen_order_or_whole_geometry_wrong/'+label)
    return fixture,truth,requests,native,{'archive':known,'historical_root':history,'stock_index':index,
                      'pair_geometry':pin(fixture_dir/'PAIR_GEOMETRY.json'),'prior_independent_calibration':previous_calibration}


def previous_pin(a,b):
    return full.same_pin(a,b)


def match_archive(capture,native,case,archive,label):
    ancestor=archive[label]['original']
    expected={r['name']:r for r in native['objects']}
    actual=capture['meshes']
    display=full.thin.side_map(capture)
    old_display=full.thin.side_map(ancestor)
    previous_truth=archive[label]['independent_original_truth']
    require(len(ancestor['meshes'])==len(actual)==len(expected) and
            all(case[k]==previous_truth[k] for k in ('rotation','origin','welded','closed')),
            'current_historical_ordered_body_inventory_or_rigid_placement_changed/'+label)
    rows=[]
    for i,(former,m,role) in enumerate(zip(ancestor['meshes'],actual,case['role_mapping'],strict=True)):
        storage,world,matrix,method=archival_positions(former,case,label)
        obj=expected[m['name']]
        require(role['current_name']==m['name'] and role['current_id']==m['object_id']
                and role['archived_name']==former['name'] and role['archived_id']==former['object_id']
                and role['original_ordinal']==i and role['coordinate_representation']==method
                and obj['matrix_world']==matrix and obj['evaluated']['vertices_local_m']==storage
                and m['vertices']==world and m['faces']==former['faces'] and
                display[m['object_id']]==old_display[former['object_id']],
                'actual_historical_triangle_points_source_rows_or_display_changed_beyond_binary32_storage/'+label+'/'+former['name'])
        max_delta=max(abs(x-y) for a,b in zip(world,former['vertices'],strict=True) for x,y in zip(a,b,strict=True))
        require(max_delta==role['max_binary32_delta_m'] and max_delta<(8e-8 if label in ('d03','d04') else 4.2e-8),
                'rotated_local_archive_source_recomposed_beyond_its_frozen_storage_bound')
        rows.append({'actual_object_index':i,'stock_object_name':m['name'],'prior_object_name':former['name'],
                     'world_triangle_rows':len(m['faces']),'maximum_binary32_rounding_m':max_delta,'representation':method})
    return rows


def archival_positions(former,case,label):
    coordinates=former['vertices']
    matrix=[[float(i==j) for j in range(4)] for i in range(4)]
    method='binary32_world_coordinates'
    if label in ('d03','d04'):
        rotation,origin=case['rotation'],case['origin']
        coords=[[round(sum(rotation[r][c]*(p[r]-origin[r]) for r in range(3)),12) for c in range(3)] for p in coordinates]
        exact=[r+[o] for r,o in zip(rotation,origin,strict=True)]+[matrix[3]]
        predicted=[[sum(row[k]*p[k] for k in range(3))+row[3] for row in exact[:3]] for p in coords]
        require(all(abs(x-y)<=9e-16 for a,b in zip(predicted,coordinates,strict=True) for x,y in zip(a,b,strict=True)),
                'published_rigid_storage_transform_does_not_recover_actual_archived_world_points')
        coordinates=coords
        matrix=[[full.thin.float32(x) for x in row] for row in exact]
        method='archived_rigid_local_binary32_stock_world_binary64'
    local=[[full.thin.float32(x) for x in p] for p in coordinates]
    rebuilt=[[sum(row[k]*p[k] for k in range(3))+row[3] for row in matrix[:3]] for p in local]
    return local,rebuilt,matrix,method


def live_source(capture,native,truth,inputs_data,label):
    require(capture['source']=='blender' and capture['unit']=='m' and capture['coordinate_frame']=='world'
            and capture['host_identity']['capture_scope']=='complete_scene_meshes' and native['scale_length']==1,
            'actual_scene_not_the_complete_independent_current_metres_capture')
    ordered=oracle.scene_binding(capture,native,full.thin.side_map(capture),label)
    require([[q['object_name'],q['object_id']] for q in ordered]==native['stock_order']
            and oracle.persistent_sha(capture)==native['stock_normalized_geometry_sha256'],
            'actual_own_stock_sorted_mesh_owner_insertion_differs_from_reopened_real_native_capture/'+label)
    case=truth['cases'][label]
    oid,target=old.named(capture,case['target'])
    rid,reference=old.named(capture,case['reference'])
    gap,pairs=oracle.exact_nearest(target,reference)
    winner,=case['expected_source_triangle_indices']
    require(any(a==winner for a,b in pairs),'actual_winner_is_not_the_independently_exact_nearest_source_row/'+label)
    archival=match_archive(capture,native,case,inputs_data['archive'],label) if label in ARCHIVES else None
    return {label:{'current_actual_source_order':ordered,'winning_current_object_index':oid,
                   'reference_current_object_index':rid,'source_triangle_index':winner,
                   'exact_gap_squared_m2':str(gap),'legal_nearest_source_pairs':sorted(pairs),
                   'triangles_bound_to_archived_binary32_world_rows':archival}}


def public_nearest(capture,producer,body,source):
    focus=body['facts']['focus']
    near=focus['nearest_surface']
    witness=near['witness']
    r=focus['region_ref']
    a_id,b_id=(source[k] for k in ('winning_current_object_index','reference_current_object_index'))
    a,b=(capture['meshes'][j] for j in (a_id,b_id))
    instances=capture['host_identity']['object_instances']
    originals=[{'host_id':m['object_id'],'instance_id':instances[m['object_id']],
                'vertices':m['vertices'],'faces':m['faces']} for m in capture['meshes']]
    generation={k:capture['capture_state'][k] for k in ('epoch','instance_id','revision')}
    winner=source['source_triangle_index']
    require(focus==producer['facts']['focus'] and near['status']=='measured'
            and body['binding']['capture_state']==capture['capture_state']
            and body['binding']['scene_revision']==capture['revision']
            and r['document_epoch']==capture['host_identity']['document_epoch'] and r['capture_generation']==generation
            and r['region_id']=='source-region:'+old.fingerprint({k:v for k,v in r.items() if k!='region_id'})
            and r['ordered_geometry_sha256']==witness['ordered_geometry_sha256']==old.fingerprint(originals)
            and r['host_id']==a['object_id'] and r['instance_id']==instances[a['object_id']]
            and focus['reference']['host_id']==b['object_id'] and focus['reference']['instance_id']==instances[b['object_id']]
            and focus['task_source_triangle_indices']==r['source_triangle_indices']==[winner]
            and focus['primary_source_triangle_index']==winner==witness['a']['source_triangle_index'],
            'nearest_surface_not_bound_to_same_actual_complete_host_source_current_instance_or_region')
    points=[]
    rows=[]
    round_bounds=[]
    endpoint_residuals=[]
    for endpoint,mesh in zip(('a','b'),(a,b),strict=True):
        u=witness[endpoint]
        j=u['source_triangle_index']
        require(type(j) is int and 0<=j<len(mesh['faces']) and u['host_id']==mesh['object_id']
                and u['instance_id']==instances[mesh['object_id']],'nearest_witness_has_unrelated_current_source_row/'+endpoint)
        p=oracle.point(u['point_m'])
        tri=oracle.triangle(mesh,j)
        residual=oracle.point_triangle_sq(p,tri)
        bounds=F(8*max(math.ulp(float(c)) for xyz in (*tri,p) for c in xyz))
        require(residual<=bounds**2,'published_display_endpoint_more_than_binary64_rounding_from_current_triangle/'+endpoint)
        round_bounds.append(bounds)
        endpoint_residuals.append(str(residual))
        rows.append(j)
        points.append(p)
    d=F(source['exact_gap_squared_m2'])
    e2=oracle.norm_sq(oracle.sub(*points))
    require(tuple(rows) in source['legal_nearest_source_pairs']
            and math.isclose(near['distance_m'],math.sqrt(float(d)),rel_tol=2e-15,abs_tol=1e-16)
            and abs(math.sqrt(float(e2))-math.sqrt(float(d)))<=float(sum(round_bounds))+1e-16,
            'current_actual_rounded_witness_does_not_represent_independently_exact_global_nearest')
    tri=oracle.triangle(a,winner)
    normal=np.asarray(oracle.cross(oracle.sub(tri[1],tri[0]),oracle.sub(tri[2],tri[0])),dtype=np.float64)
    normal/=np.linalg.norm(normal)
    require(np.allclose(focus['front_normal_world'],normal,rtol=0,atol=2e-13),'current_directed_source_normal_drift')
    return {'points_world_m_exact':[list(map(str,p)) for p in points],'source_rows':rows,
            'distance_sq_m2':str(d),'distance_m':near['distance_m'],'front_normal_world':normal.tolist(),
            'binary64_endpoint_to_real_face_distance_sq':endpoint_residuals,'published_point_pair_gap_sq':str(e2)}


def grade_case(arm,label,scope,tx,rx,producer,capture,rtt,truth,proof,done,raster_events):
    result=original_case(arm,label,scope,tx,rx,producer,capture,rtt,truth,proof,done,raster_events)
    key=prior.case_key(label)
    body,_=old.public_payload(rx)
    private=wire.prev.public_keys(body)
    require(not {'patch_fallback','classification_guard_exact','edge_incident_patch_source_indices',
                 'strict_forward_seed_patch_v1','edge_incident_component_source_indices'}.intersection(private),
            'private_captured_patch_proposal_coordinates_or_topology_leaked_to_public_mcp')
    if label.endswith('_WARM'):
        result['actual_first_frame_owner_proof']={**done[key]['actual_first_frame_owner_proof'],'original_cached':True}
    elif raster_events:
        cap=proof[key]
        oid,rid=cap['winning_current_object_index'],cap['source_triangle_index']
        frame=producer['constructed_frames'][0]
        pose=frame['pose']
        display=full.thin.side_map(capture)
        exact_scene=None

        def reconcile(rc,actual,known,depth,estimated):
            nonlocal exact_scene
            if exact_scene is None:
                exact_scene=pixel.triangles(capture,pose,display)
            return reconcile_scene(capture,display,pose,exact_scene,rc,actual,known,depth)

        result['actual_first_frame_owner_proof']=patch.first_image_ownership(result['constructed_frames'][0],pose,capture,oid,rid,display,
                                                                            reconcile)
    if label in ARCHIVES:
        result['world_source_equivalence_origin']=proof[key]['triangles_bound_to_archived_binary32_world_rows']
    return result


def reconcile_scene(capture,display,pose,scene,rc,actual,known,depth):
    closest,ties=pixel.nearest(pixel.pixel_center(*rc),scene)
    if actual in {t[1:3] for t in ties}:
        require(abs(float(closest[0])-depth)<=1e-9,'exact_per_pixel_overlap_depth_disagrees_with_actual_first_frame')
        return {'row':rc[0],'column':rc[1],'actual':list(actual),'independent':list(known),'exact_ordered_tie':len(ties)>1}
    if actual==(-1,-1):
        require(closest is None,'actual_background_hides_a_fully_qualified_original_foreground_pixel')
        return {'row':rc[0],'column':rc[1],'actual':list(actual),'independent':list(known),'exact_background':True}
    result=prior.prior.last.prove_near_edge(capture,pose,display,rc,actual,depth)
    return result


def strict_edge_support(mesh,indices,component,edge_axis,normal):
    points=[oracle.point(p) for p in mesh['vertices']]
    a,b=(points[i] for i in indices)
    n,t=oracle.point(normal),oracle.point(edge_axis)
    used={v for i in component for v in mesh['faces'][i]}
    extent=[oracle.dot(oracle.sub(a,points[i]),t) for i in used]
    rows=[i for i in component if set(indices)<=set(mesh['faces'][i])]
    require(len(indices)==2 and indices[0]!=indices[1] and oracle.norm_sq(t)>0 and oracle.dot(n,t)==0
            and oracle.dot(oracle.sub(b,a),t)==0 and min(extent)==0<max(extent) and 0<len(rows)<=2,
            'actual_indexed_support_not_a_strict_local_exterior_or_full_component_edge')
    if len(rows)==2:
        normals=[]
        for i in rows:
            p,q,r=oracle.triangle(mesh,i)
            normals.append(oracle.cross(oracle.sub(q,p),oracle.sub(r,p)))
        require(oracle.norm_sq(oracle.cross(*normals))>0,'coplanar_internal_diagonal_cannot_claim_real_occluding_edge')
    axial=[oracle.dot(points[i],n) for i in used]
    return {'current_incident_source_rows':rows,'actual_component_vertex_count':len(used),
            'exact_support_projection':str(oracle.dot(a,t)), 'exact_component_front_range':list(map(str,(min(axial),max(axial)))),
            'exact_maximum_inward_support':str(max(extent)),'maximum_inward_support':float(max(extent))}


def basic_probe(arm,label,producer,checks):
    stage=producer['stages'].get('focus_view_direction_selection')
    choice=stage['chosen_candidate'] if stage is not None else None
    if not choice or not choice.startswith('OCCLUDER_PATCH_'):
        return original_probes('B',label,producer,checks)
    require(arm=='B' and len(checks)==2 and not any(stage['votes'].values()),
            'prospective_narrow_patch_supersedes_a_real_original_candidate_success')
    # Apply the old uniform accounting to its own highest genuine vote. The
    # actual patch pose gets checked separately against the original second image.
    basics=max(stage['votes'],key=stage['votes'].__getitem__)
    projected={**producer,'stages':{**producer['stages'],
        'focus_view_direction_selection':{**stage,'chosen_candidate':basics}}}
    old_frames=[checks[0],{**checks[1],'target_to_eye_unit':stage['directions_world'][basics]}]
    observed=original_probes('B',label,projected,old_frames)
    return {**observed,'old_choice':choice,'last_original_uniform_choice':basics}


def verify_retained_patch(stats,original,capture,source,front_normal):
    n=oracle.point(front_normal)
    oi=source['winning_current_object_index']
    targets=oracle.triangle(capture['meshes'][oi],source['source_triangle_index'])
    plane=max(oracle.dot(n,p) for p in targets)
    shared=original['frame_points']
    whole=original['components']
    results={}
    assignments={}
    eligible={i for i,path in enumerate(whole) if path['state']=='no_strict_axial_clearance'}
    visited=set()
    used_rows=0
    considered=set()
    for i,path in enumerate(stats['components']):
        j=path['parent_component_index']
        parent=whole[j]
        require(j in eligible and path['object_index']==parent['object_index'],
                'patch_abandons_existing_bounded_whole_component_scope_or_changes_object_owner')
        owner=path['object_index']
        mesh=capture['meshes'][owner]
        actual_parent=parent['source_triangle_indices']
        if path['state']=='row_limit':
            require(j not in considered and len(actual_parent)+used_rows>stats['row_check_limit'],
                    'patch_row_limit_claim_not_due_to_actual_complete_component')
            considered.add(j)
            continue
        if j not in considered:
            used_rows+=len(actual_parent)
            considered.add(j)
        seed=path['seed_source_triangle_index']
        addr=path['frame_point_index']
        require(0<=addr<len(shared) and shared[addr]['state']=='verified_foreground'
                and (shared[addr]['owner_object_index'],shared[addr]['owner_source_triangle_index'])==(owner,seed),
                'reported_patch_seed_is_not_a_real_first_frame_foreground_source_row')
        guard=F(parent['axial_guard_exact'])
        require(F(path['target_plane_support_exact'])==plane and F(path['classification_guard_exact'])==guard,
                'patch_classification_uses_invented_plane_or_smaller_unsupported_guard')
        local,points,ids,gap=patch.verified_patch(mesh,seed,actual_parent,targets,n,guard,oracle)
        require((j,seed) not in visited,'same_seeds_repeated_from_previously_qualified_local_occluder_patch')
        visited.update((j,row) for row in local)
        if 'source_triangle_indices' not in path:
            require(path['state'] in ('degenerate_component_edge','nonmanifold_component','component_face_limit'),
                    'unreported_local_patch_source_rows_without_actual_guard')
            continue
        require(local==sorted(path['source_triangle_indices']) and len(local)<=original['component_face_limit'],
                'proposed_forward_patch_adds_nonwholly_front_faces_drops_seed_connections_or_relabels_entire_body')
        local_points=[points[v] for v in ids]
        scale=max(F(1),*(abs(x) for p in (*local_points,*targets) for x in p))
        local_guard=scale*sum(map(abs,n))/(1<<40)
        require(F(path['axial_clearance_exact'])==gap[0]>guard and F(path['axial_guard_exact'])==local_guard,
                'forward_patch_front_depth_did_not_use_every_actual_local_triangle_vertex')
        assignments[i]=(mesh,local,local_points,points,gap[0],scale)
        results[i]={'original_object_index':owner,'complete_component_rows':sorted(actual_parent),'actual_forward_local_rows':local,
                    'actual_seed_source_row':seed,'actual_first_frame_seed_index':addr,'local_front_depth_range_m':list(map(str,gap)),
                    'unchanged_full_component_excluded_rows':sorted(set(actual_parent)-set(local))}
    # All eligible parents can pay the classification scan even when no first-
    # frame seed is eligible to start a patch. Account for that actual work too.
    counted=0
    for i,record in enumerate(whole):
        if i in eligible and counted+len(record['source_triangle_indices'])<=stats['row_check_limit']:
            counted+=len(record['source_triangle_indices'])
    require(counted==stats['rows_checked'] and counted>=used_rows,'patch_classification_actual_source_row_work_not_fully_accounted')
    props={}
    for name,c in stats['candidates'].items():
        mesh,local,local_points,points,height,scale=assignments[c['component_index']]
        indices=c['edge_vertex_indices']
        edge=tuple(indices)
        parent=c['edge_source_triangle_index']
        t=oracle.point(c['outward_world_exact'])
        a,b=(points[k] for k in edge)
        ext=oracle.cross(oracle.sub(b,a),n)
        geometric_guard=scale*sum(map(abs,n))/(1<<40)
        require(parent in local and set(indices)<=set(mesh['faces'][parent]) and
                t in (ext,tuple(-u for u in ext)) and max(map(abs,t))>geometric_guard,
                'nearly_zero_or_unbound_local_edge_nominated_a_patch_camera')
        checked=oracle.actual_edge_support(mesh,indices,local,t,n)
        reported_full=patch.indexed_edges(mesh['faces'],range(len(mesh['faces']))).get(edge,[])
        reported_patch=[i for i in reported_full if i in local]
        require(reported_patch==c['edge_incident_patch_source_indices'] and reported_full==c['edge_incident_component_source_indices']
                and min(oracle.dot(oracle.sub(p,a),t) for p in local_points)<0==
                max(oracle.dot(oracle.sub(p,a),t) for p in local_points),
                'unsupported_internal_seam_or_changed_actual_live_patch_or_whole_mesh_edge_incidence')
        levels=[oracle.dot(p,t) for p in targets]
        delta=oracle.dot(a,t)-min(levels)
        width=max(levels)-min(levels)
        pad=scale*sum(map(abs,t))/(1<<40)
        ray=oracle.point(c['proposed_ray_world_exact'])
        aimed=oracle.point(c['pose']['target_to_eye_unit'])
        require(delta==F(c['required_lateral_exact']) and width==F(c['target_lateral_width_exact'])
                and pad==F(c['lateral_guard_exact']) and
                ray==oracle.shift(n,t,(delta+width+pad)*oracle.norm_sq(n)/(height*oracle.norm_sq(t)))
                and oracle.dot(n,aimed)>0 and height*oracle.dot(aimed,t)>(delta+pad)*oracle.dot(n,aimed),
                'actual_second_direction_does_not_geometrically_clear_the_verified_local_outside_support')
        props[name]={**checked,'actual_indexed_edge':indices,'current_patch_incident_rows':reported_patch,
                     'full_current_body_incident_rows':reported_full,'patch_incidence_is_not_whole_body_truth':True}
    return {'actual_local_patch_components':results,'local_only_exterior_support':props}


def verify_contour(arm,label,producer,capture,source,body,checks,probes,done):
    stats=producer.get('focus_occluder_edge')
    work=producer['work']
    if label.endswith('_WARM') and stats is not None:
        cached=done[prior.case_key(label)]['contour']
        require(stats==cached['trace'] and work.get('focus_occluder_patch_probe_samples',0)==0,
                'warm_patch_trace_was_replaced_or_charged_fresh_local_work')
        return original_contour('B',label,producer,capture,source,body,checks,probes,done)
    part=stats.get('patch_fallback') if stats else None
    if part is None:
        require(not work.get('focus_occluder_patch_probe_samples',0), 'patch_cost_dispatched_without_source_evidence')
        return original_contour('B',label,producer,capture,source,body,checks,probes,done)
    prior_local=probes['real_old_local_samples']
    combined=stats['edge_local_samples']
    extra=part['edge_local_samples']
    whole_samples=combined-extra
    meter=producer['stages']['focus_view_direction_selection']
    require(arm=='B' and len(checks)==2 and combined+prior_local<=64 and whole_samples>=0
            and part['previous_local_samples']==prior_local+whole_samples
            and 64-part['previous_local_samples']>=16 and stats['previous_local_samples']==prior_local
            and work['focus_occluder_patch_probe_samples']==extra and work['focus_occluder_edge_probe_samples']==combined
            and work['focus_total_probe_samples']==probes['old_uniform_samples']+prior_local+combined
            and part['schema']=='strict-forward-seed-patch-v1' and part['row_check_limit']==1024
            and 0<=part['rows_checked']<=part['row_check_limit'] and 0<part['view_limit']==4-stats['nominated_directions']
            and 0<=len(part['candidates'])<=part['nominated_directions']<=part['view_limit']
            and len(stats['candidates'])<=stats['nominated_directions']
            and stats['scanlines_checked']==part['scanlines_checked'] and stats['support_checks']==part['support_checks']
            and 0<=stats['support_checks']==work['focus_occluder_support_checks']<=24576
            and 0<=len(stats['frame_points'])==work['focus_occluder_frame_points']<=16
            and 0<=stats['mesh_faces_scanned']<=4096
            and meter['started_ns']<=stats['started_ns']<=part['started_ns']<=part['closed_ns']<=stats['closed_ns']<=meter['closed_ns']
            and part['elapsed_ns']==part['closed_ns']-part['started_ns'] and 0<=part['proposal_ns']<=part['elapsed_ns'],
            'new_patch_escaped_original_total_64_sample_and_four_view_limit_or_forged_before_after_counts')
    initial=producer['constructed_frames'][0]
    blockers=prior.contour_first_frame(stats,capture,source,initial,checks[0],body)
    n=body['facts']['focus']['front_normal_world']
    components,edges=prior.contours(stats,capture,source,n)
    patches=verify_retained_patch(part,stats,capture,source,n)
    prior_scope={**stats,'edge_local_samples':whole_samples,'selected_candidate':None}
    legacy=original_samples(capture,source,prior_scope,prior_local)
    shifted=original_samples(capture,source,part,part['previous_local_samples'])
    choice=part.get('selected_candidate')
    require(choice==stats.get('selected_candidate') and (choice is None or choice.startswith('OCCLUDER_PATCH_')),
            'current_public_camera_choice_and_certified_patch_local_share_drift')
    if choice:
        candidate=part['candidates'][choice]
        final=producer['constructed_frames'][1]
        require(choice==meter['chosen_candidate'] and meter['reason']=='occluder_edge_view_ahead'
                and stats['state']==part['state']=='matched' and shifted['only_selected_camera_owned_pixels']>=16
                and {k:v for k,v in candidate['pose'].items() if k!='name'}=={k:v for k,v in final['pose'].items() if k!='name'},
                'rendered_second_png_did_not_use_same_verified_full_scene_local_patch_camera')
        with np.load(checks[1]['NPZ']['path'],allow_pickle=False) as a:
            for p in candidate['samples']:
                rc=p['row'],p['column']
                oi=int(a['owners'][rc])
                local=int(a['triangle_ids'][rc]-a['face_patch_offsets'][oi]) if oi>=0 else None
                require((None if oi<0 else oi)==p['owner_object_index'] and local==p['owner_source_triangle_index']
                        and (abs(float(a['depth'][rc])-p['depth_m'])<=5e-10 if oi>=0 else p['depth_m'] is None),
                        'full_original_physical_render_at_admitted_patch_addresses_lost_nearer_original_owner_or_depth')
    else:
        require(meter['chosen_candidate'] in meter['votes'] and stats['state']!='matched',
                'failed_patch_promoted_unverified_camera')
    proofs={'trace':stats,'actual_first_frame_foreground':blockers,'actual_connected_current_blockers':components,
            'true_indexed_exterior_edges':edges,'actual_scheduled_extra_sparse_probes':legacy,
            'actual_patch_sparse_probes':shifted,'all_edge_and_patch_samples_total':combined}
    return {**proofs,**patches}


def compare(a,b):
    evidence=original_compare(a,b)
    for label in PRIMARY:
        x,y=(side['cases'][label] for side in (a,b))
        u,v=x['actual_first_frame_owner_proof'],y['actual_first_frame_owner_proof']
        require(u['all_physical_raster_owner_source_counts']==v['all_physical_raster_owner_source_counts']
                and u['actual_foreground_local_source_triangles']==v['actual_foreground_local_source_triangles'],
                'first_frame_proposal_filtered_original_owner_or_source_index_space/'+label)
        evidence[label]['complete_scene_first_owner_and_source_confirmed']=True
    return evidence


def equal_world_pair(a,b,la,lb):
    a_display,b_display=(full.thin.side_map(x) for x in (a,b))
    require(len(a['meshes'])==len(b['meshes']),'equal_shape_pair_has_different_physical_body_count')
    changes=[]
    compared=[]
    for i,(x,y) in enumerate(zip(a['meshes'],b['meshes'],strict=True)):
        triangles=patch.world_source(x)
        require(triangles==patch.world_source(y) and x['color_rgb']==y['color_rgb']
                and a_display[x['object_id']]==b_display[y['object_id']],
                'claimed_equal_shape_pair_has_different_actual_original_triangle_world_row_or_display/'+la+'/'+lb)
        if x['faces']!=y['faces'] or x['vertices']!=y['vertices']:
            changes.append(i)
        compared.append({'current_ordered_object_index':i,'a_stock_name':x['name'],'b_stock_name':y['name'],
                         'world_source_rows':len(triangles),'ordered_world_triangles_sha256':old.fingerprint(triangles)})
    require(changes==[2],'original_equal_shape_welded_pair_changed_geometry_or_an_unrelated_mesh')
    x,y=(row['meshes'][2] for row in (a,b))
    m0,e0=oracle.component_of(x,0)
    m1,e1=oracle.component_of(y,0)
    require(len(m0)<len(m1) and len(m1)==len(y['faces']),'welded_equal_shape_case_does_not_join_original_cover_and_support')
    return {'complete_actual_world_triangles_equal_in_object_face_order':True,'objects':compared,'retopologized_object_ordinals':changes,
            'actual_indexed_first_component_rows':[len(m0),len(m1)],'complete_original_body_faces':len(y['faces'])}


def historical_discovery(data):
    root=data['historical_root']
    older_expected=dict(zip(ARCHIVES,(14648,0,6662,0,0,0),strict=True))
    evidence={}
    for label,n in older_expected.items():
        folder=root/'holdout_runs/B'/label
        rr,pp=(pin(folder/f'{k}.json') for k in ('RESPONSE','PRODUCER'))
        body,images=old.public_payload(read(rr['path']))
        prod=read(pp['path'])
        cap=data['archive'][label]['original']
        oi,_=old.named(cap,'Component A')
        sample=body['facts']['focus']['sample']
        checked=[]
        for f in prod['constructed_frames']:
            anchor=sample.get('sampled_pixel') if f['frame_identity']==sample['frame_identity'] else None
            checked.append(old.audit_frame(folder,f,cap,prod,oi,0,anchor))
        require(sample['selected_surface_pixels']==n and len(images)==1 and len(checked)==2
                and prod['work']['raster_completed']==2 and checked[0]['winning_source_pixels']==0
                and checked[1]['winning_source_pixels']==n and (body['status']=='complete')==(n>=16)
                and old.hash_bytes(images[0])==next(f['PNG']['sha256'] for f in checked if f['frame_identity']==sample['frame_identity']),
                'previous_actual_discovered_seam_or_welded_result_not_bound_to_original_world_source_and_frames/'+label)
        evidence[label]={'raw_original_public':rr,'raw_original_producer':pp,'actual_older_frames':checked,
                         'previous_accepted_calibration_ticket':data['archive'][label]['source'],'baseline_original_pixels':n}
    return evidence


def calibration(root):
    fixture,truth,_,authored,data=inputs(root)
    before=root/'preflight'/CAL
    source=pin(before/'CAPTURE.json')
    captured=read(source['path'])['scenarios']
    held={}
    for label in PRIMARY:
        held.update(live_source(captured[label],authored['scenarios'][label],truth,data,label))
    pair={x+'_'+y:equal_world_pair(captured[x],captured[y],x,y) for x,y in PAIRS}
    prior_records=historical_discovery(data)
    prior_guides=read(data['prior_independent_calibration']['path'])
    require(all(guide['identical_depth'] and guide['identical_owner_and_source']
                and guide['shape_only_vertex_indices_change']==18 for guide in prior_guides.values())
            and [prior_guides[x+'_'+y]['independent_masks']['clear'] for x,y in PAIRS]==[8138,3540,0],
            'previous_actual_independent_guide_or_zero_remained_unverified')
    current=verify_fixed_guides(before,source,captured,held)
    return {'passed':True,'fixture':fixture,'actual_full_stock_calibration_source':source,'confirmed_actual_stock_order':held,
            'equal_shape_world_triangles_by_pair':pair,'historical_actual_discovery_arms':prior_records,
            'prior_independently_calibrated_seam_and_welded_poses':data['prior_independent_calibration'],
            'actual_current_fixed_guides':current,'offlined_actual_external_guide_rasters':18,
            'pair_geometry':data['pair_geometry'],'stock_index':data['stock_index'],'audit_script':pin(__file__),
            'oracle':pin(patch.__file__),'formal_Blender':0,'models':0,'new_rasters':0}


def verify_fixed_guides(before,source,captured,held):
    rec=pin(before/'RESULT.json')
    external=read(rec['path'])
    require(external['passed'] and external['actual_external_calibration_rasters']==18
            and external['formal_blender']==external['model']==0 and previous_pin(external['source'],source),
            'independent_current_fixed_camera_artifacts_not_actual_source_bound_external_calibration')
    result={}
    for (a,b),clear in zip(PAIRS,(8138,3540,0),strict=True):
        k=a+'_'+b
        pair=external['pairs'][k]
        require(pair['connected_manifold_edges']==42 and pair['closed_end_control']==(a=='d05'),
                'declared_external_closed_end_or_equal_shape_current_corners_mismatch')
        result[k]={}
        for view,needed in (('clear',clear),('closed_side',0),('top',0)):
            s=pair['views'][view]
            arms=[]
            for label,side in ((a,'seam'),(b,'weld')):
                file=pin(before/label/view/'FRAME.json')
                require(previous_pin(file,s[side]),'guide_frame_file_not_bound_to_same_actual_current_pose')
                guide=read(file['path'])
                frame=guide['frame']
                png,npz=(pin(frame[prop]) for prop in ('image_path','arrays_path'))
                cap=captured[label]
                pos=held[label]['winning_current_object_index']
                require(guide['source0_pixels']==needed==s['source0_pixels'] and guide['target_current_object_index']==pos
                        and guide['target_source_triangle_index']==0 and previous_pin(guide['PNG'],png) and previous_pin(guide['NPZ'],npz)
                        and png['sha256']==frame['image_sha256'] and npz['sha256']==frame['arrays_sha256'],
                        'specific_external_pose_pixel_count_or_original_source_file_wrong')
                picture={'NPZ':npz,'PNG':png,'winning_source_pixels':needed}
                pose=frame['pose']
                display=full.thin.side_map(cap)
                independent=oracle.validate_frame_pixels(picture,pose,cap,pos,0,display,
                             lambda rc,depth:prior.prior.last.prove_near_edge(cap,pose,display,rc,(pos,0),depth))
                arms.append({'guide':file,'ordered_source':picture,'complete_scene_depth':independent})
            ap,bp=(d['ordered_source'] for d in arms)
            with np.load(ap['NPZ']['path'],allow_pickle=False) as x,np.load(bp['NPZ']['path'],allow_pickle=False) as y:
                require(ap['PNG']['sha256']==bp['PNG']['sha256'] and all(x[n].tobytes()==y[n].tobytes()
                            for n in ('color','depth','owners','triangle_ids','face_patch_offsets')),
                        'same_world_comparison_exact_directed_guide_rgb_or_source_depth_is_different')
            result[k][view]={'verified_current_pixels':needed,'current_both_exact':arms}
    return {'actual_external_calibration':rec,'results':result}


def qualify(root,arms):
    outcome=prior.qualify(root,arms)
    source=read(root/'preflight'/CAL/'CAPTURE.json')['scenarios']
    outcome['same_shape_pairs']={x+'_'+y:equal_world_pair(source[x],source[y],x,y) for x,y in PAIRS}
    outcome.update(audit_script=pin(__file__),oracle=pin(patch.__file__))
    return outcome


def ack(root):
    from tempfile import TemporaryDirectory
    _,truth,_,authored,data=inputs(root)
    former=root.parent/'M4-NEAREST-FOCUS-TASK-GEOMETRY-001/preflight/A_BASELINE_AUDIT.json'
    truncated=root.parent/'M4-NEAREST-FOCUS-ENUMERABLE-VIEWS-001/preflight/GRADER_CALIBRATION_FINAL.json'
    require(digest(former)=='0e9f1610a8460227c3c5f6a8a14e93d65226578c7fd344678fcf3fddb2aaf5a7'
            and digest(truncated)=='3bfaf956b2fc98aab0457cc1269c0a31a3f3e05b3e6c24dfad0432061e6e8d17',
            'previous_real_bad_ack_pin_changed')
    controls={}
    reject=full.must_reject
    controls['original_false_ack']=reject(lambda:require(read(former)['passed'],'older_rejected_ack'),'older_rejected_ack')
    controls['original_truncated']=reject(lambda:read(truncated),'char 3781')
    controls['duplicate_json']=reject(lambda:full.strict_decode(b'{"passed":true,"passed":false}'),'duplicate_JSON_key')
    with TemporaryDirectory(prefix='connected-patch-ack-',dir=root/'preflight') as tmp:
        p=Path(tmp)/'good.json'
        same=emit(p,{'passed':True,'current_source_row':np.int64(0),'good_first_depth':np.float64(.625)})
        require(read(p)['current_source_row']==0 and full.encode(read(p))==p.read_bytes(),'valid_complete_ack_roundtrip_failed')
        good={k:v for k,v in same.items() if k!='path'}
    d=root/'preflight'/SOFTWARE/'B'/'d02'
    c,p,r=(read(d/name) for name in ('CAPTURE.json','PRODUCER.json','RX.bin'))
    source=live_source(c,authored['scenarios']['d02'],truth,data,'d02')['d02']
    body,_=old.public_payload(r)
    staged=p['focus_occluder_edge']
    child=staged['patch_fallback']
    normal=body['facts']['focus']['front_normal_world']
    verify_retained_patch(child,staged,c,source,normal)
    chosen=child['candidates'][child['selected_candidate']]['pose']
    corners=oracle.triangle(c['meshes'][source['winning_current_object_index']],source['source_triangle_index'])
    shape=pixel.support(corners,[],chosen)
    reference_lattice=original_lattice(shape,pixel,chosen['size_px'])
    require(reference_lattice==patch.strict_centres(shape,pixel,chosen['size_px']),
            'efficient_exact_scanline_does_not_match_independent_per_position_signed_definition')
    v=deepcopy(child)
    v['components'][0]['source_triangle_indices']=staged['components'][0]['source_triangle_indices']
    controls['local_patch_substitute_parent']=reject(lambda:verify_retained_patch(v,staged,c,source,normal),
                                                      'proposed_forward_patch_adds_nonwholly_front')
    v=deepcopy(child)
    v['components'][0]['frame_point_index']=len(staged['frame_points'])
    controls['fake_first_frame_seed']=reject(lambda:verify_retained_patch(v,staged,c,source,normal),
                                             'not_a_real_first_frame_foreground')
    v=deepcopy(child)
    v['candidates'][v['selected_candidate']]['edge_incident_component_source_indices']=[]
    controls['false_complete_edge_incidence']=reject(lambda:verify_retained_patch(v,staged,c,source,normal),
                                                     'changed_actual_live_patch_or_whole_mesh')
    d2=deepcopy(c)
    d2['meshes'][0],d2['meshes'][1]=d2['meshes'][1],d2['meshes'][0]
    controls['wrong_live_source_order']=reject(lambda:live_source(d2,authored['scenarios']['d02'],truth,data,'d02'),
                                               'not_original_stock_stable_local_ordinal')
    altered=deepcopy(p)
    altered['focus_occluder_edge']['edge_local_samples']=65
    controls['patch_plus_old_ui_limit']=reject(lambda:verify_contour('B','d02',altered,c,source,body,[{},{}],
                 {'real_old_local_samples':0,'old_uniform_samples':p['work']['focus_view_probe_samples']},{}),
                 'escaped_original_total_64_sample_and_four_view_limit')
    altered=deepcopy(child)
    events=altered['foreground_feedback']['batches']
    events.append(events[-1])
    controls['continue_after_verified_16']=reject(lambda:original_samples(c,source,altered,altered['previous_local_samples']),
                                                    'continued_after_same_camera_true_16')
    return {'passed':True,'valid_canonical_roundtrip':good,'actual_prior_rejection':pin(former),'actual_prior_truncation':pin(truncated),
            'refusal_controls':controls,'actual_original_patch_producer':pin(d/'PRODUCER.json'),
            'original_patch_capture':pin(d/'CAPTURE.json'),'audit_script':pin(__file__),'oracle':pin(patch.__file__),
            'exact_independent_lattice_equals_preceding_per_centre_definition':len(reference_lattice),
            'formal_Blender':0,'models':0,'new_rasters':0}


def verify_software_gate(pre,gate,arms,key):
    q=pin(pre/f'OFFLINE_FULL_CASE_QUALIFICATION_{arms}.json')
    value=read(q['path'])
    require(gate[key]==q and q in gate['inputs'] and value['passed'] and value['audit_script']==pin(__file__)
            and value['oracle']==pin(patch.__file__) and set(value['arms'])==set(arms)
            and value['offline_actual_rasters']==RASTERS*len(arms) and value['models']==value['formal_Blender']==0,
            'formal_native_dispatch_did_not_use_the_current_exact_same_case_rubric_on_actual_closed_stdio')


def formal(root,phase):
    fixture,truth,corpus,native,data=inputs(root)
    pre=root/'preflight'
    a_key=pin(pre/'FROZEN_BASELINE.json')
    a=read(a_key['path'])
    limits={'actual_rasters_per_request':2,'minimum_target_pixels':16,'formal_Blender':2,'model_calls':0,
            'additional_points':64,'batch_points':8}
    cal,trained=(pin(pre/n) for n in ('GRADER_CALIBRATION_FINAL.json','GRADER_ACK_CONTROLS.json'))
    require(a['batch']==BATCH and a['fixture']==fixture and a['limits']==limits
            and all(r in a['inputs'] for r in (cal,trained,pin(__file__),pin(patch.__file__),data['stock_index'],
                                              pin(pre/'fixture/SCENE_LAYERS.json')))
            and all(read(r['path'])['passed'] for r in (cal,trained)),
            'formal_sealed_current_fixture_current_grading_and_stock_preflight_identity_missing')
    verify_software_gate(pre,a,'A','software_qualification')
    verify_software_gate(pre,a,'AB','candidate_qualification')
    historical=a['regression']
    cases=read(historical['path'])
    hosts=prior.check_installed_hosts(root)
    require(historical==pin(historical['path']) and cases['passed'] and len(cases['cases'])==98
            and cases['processes']==196 and cases['Blender']==cases['models']==0
            and cases['arms']=={k:q['runtime_sources'] for k,q in hosts.items()},
            'formal_frozen_history_did_not_match_actual_98_case_source_matched_installed_comparison')
    if phase=='A':
        output=wire.arm_audit(root,'A',fixture,truth,corpus,native,data)
    else:
        b=read(pre/'FROZEN_CANDIDATE.json')
        require(b['baseline_freeze']==a_key and b['fixture']==fixture and b['limits']==limits and b['regression']==historical,
                'same_native_candidate_contract_or_observed_history_changed')
        verify_software_gate(pre,b,'AB','software_qualification')
        a_result=b['baseline_audit']
        left=read(a_result['path'])
        require(a_result==pin(a_result['path']) and left['arm']=='A' and left['passed'] and left['fixture']==fixture
                and left['audit_script']==pin(__file__) and left['oracle']==pin(patch.__file__)
                and all(pin(left[k]['path'])==left[k] for k in ('wire','closed','output')),
                'A_actual_sealed_original_full_weld_comparison_changed')
        right=wire.arm_audit(root,'B',fixture,truth,corpus,native,data)
        require(right['runtime_source_sha256']==hosts['B']['runtime_sources'],'B_actual_runtime_not_frozen_installed')
        checks=compare(left,right)
        output={'passed':True,'arms':{'A':left,'B':right},'cross_arm':checks,'formal_Blender':2,'model_calls':0,
                'recovered_welded':[k for k in ('d02','d04') if checks[k]['A_first_valid_frame'] is None
                                                                      and checks[k]['B_first_valid_frame'] is not None],
                'seams_retained':[k for k in ('d01','d03') if checks[k]['A_first_valid_frame'] is not None
                                                                   and checks[k]['B_first_valid_frame'] is not None]}
    output.update(fixture=fixture,audit_script=pin(__file__),oracle=pin(patch.__file__),frozen_history=historical,
                  actual_stock_order=data['stock_index'],actual_same_shape_world_pairs=data['pair_geometry'],
                  frozen_calibration=cal,frozen_ack=trained,expected_rasters_per_arm=RASTERS)
    return output


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    p.add_argument('phase',choices=('calibrate','ack','offline-A','offline-AB','A','AB'))
    p.add_argument('output',type=Path)
    a=p.parse_args()
    bind(a.root)
    try:
        if a.phase=='calibrate': out=calibration(a.root)
        elif a.phase=='ack': out=ack(a.root)
        elif a.phase.startswith('offline-'): out=qualify(a.root,a.phase.removeprefix('offline-'))
        else: out=formal(a.root,a.phase)
    except (ValueError,TypeError,OSError,StopIteration,KeyError,IndexError,NameError) as error:
        out={'passed':False,'phase':a.phase,'error':f'{type(error).__name__}: {error}'}
    print(json.dumps(emit(a.output,out)))
    if not out['passed']:
        print(out['error'])
        raise SystemExit(1)


if __name__=='__main__':
    main()
