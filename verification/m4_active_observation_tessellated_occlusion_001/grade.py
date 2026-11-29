"""Grade current tessellation controls using original full-scene wire and raster custody."""

import argparse
from copy import deepcopy
from fractions import Fraction as F
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

import numpy as np


BATCH='M4-ACTIVE-OBSERVATION-TESSELLATED-OCCLUSION-001'
PAST='M4-ACTIVE-OBSERVATION-DENSE-SCOPE-001'
PLAN='23a2867a26275a5f2b5b19399c0ebab407068cf45566a6189474730fd742c6a6'
A=('8efa185c7931ee0b97212c519acc1ae790c2ab24','d5fb66de85cce9d4169f6e1dab61cbbaf0e720188695d33add1a0270b6645ba4')
PAST_GRADE='2fca5e14a568a5da8b0483d4df0c2f3e5bd920e2cabd559c61166384f2c9b41a'
PAST_ORACLE='0e43984fe445a41aa384b3fd831a4f679dc841276872f707107158c875b0d3ac'
DISCLOSED={
    'coarse':'e7a77f864bd5feb206f7b94263768a90cbeadd61f62285f75b228c948dedb73e',
    'within':'0a651fb34eaa721b40b50b8da34ff65cb9c4d649bf8d204f4d36cae03fa10d4a',
    'over':'c053bd73013033adbd8ddd7eab99a1ab3ff9669e34aa4ea5b8281ec0541a88ec',
    'v04':'94c1f3dd1f61c3a1656ad6d1aafbfbc1dc5a58b246818c6c651677435ee1399e',
}
PANEL_COUNTS=(2,375,376,800)
PAST_RESULT='f7c8f595333951848191ff57c7d4a422b15ad229a68f10ebe1b835acbe4e724e'
PAST_TRUTH='9c44998658786e99ad4dff515cdddbdc8f413984c881f67f8c8d37107e69a93c'
TASKS=(*DISCLOSED,'hole_open','hole_filled','hidden_panel','closed_self')
SCOPES=('RAIL','EASY',*TASKS)
NEGATIVES=('hole_filled','closed_self')
CAL='tessellated_calibration'


def load(path,name):
    spec=spec_from_file_location(name,path)
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def require(value, reason):
    if not value:
        raise ValueError(reason)


def bind(root):
    global past, topo, pin, read, emit, original_contour, old_chart, original_scope, actual_chart
    where=root.parent/PAST/'postflight/frozen_sources/verification/m4_active_observation_dense_scope_001'
    require((digest(where/'grade.py'),digest(where/'dense_scope_oracle.py'))==(PAST_GRADE,PAST_ORACLE),
            'immutable_original_full_scene_and_density_proof_dependencies_changed')
    past=load(where/'grade.py','frozen_dense_full_stock_grade')
    past.bind(root.parent/PAST)
    topo=load(Path(__file__).with_name('tessellation_oracle.py'),'current_exact_coplanar_coverage')
    pin,read,emit=past.pin,past.read,past.emit
    original_contour,old_chart,original_scope=past.observe_cross_plane,past.dense_chart,past.dense.audit_scope
    actual_chart=past.old_chart
    past.TASKS,past.SCOPES,past.NEGATIVES=TASKS,SCOPES,NEGATIVES
    past.prev.TASKS=TASKS
    past.visual.OCCLUDED=NEGATIVES
    past.visual.verify_contour=inspect_compression
    past.dispositions=dispositions
    past.installed=installation
    past.prev.cross.chart_proof=chart
    past.dense.audit_scope=scope


def installation(root,arm):
    path=(root.parent/PAST if arm=='A' else root)/'preflight/INSTALL_CUSTODY.json'
    active=read(path)
    require(active['passed'] and (arm!='A' or (active['candidate_commit'],active['source_sha256'])==A),
            'current_closed_a_b_phase_not_using_actual_registered_installed_identity')
    return pin(path),active


def docs(root):
    where=root/'preflight/fixture'
    files={k:pin(where/n) for k,n in {
        'blend':'main.blend','asset_binding':'ASSET_BINDING.json','truth':'TRUTH.json',
        'requests':'REQUESTS.json','source':'CURRENT_SOURCE.json','stock':'STOCK_CAPTURE_INDEX.json',
    }.items()}
    a,t,r,n=(read(files[k]['path']) for k in ('asset_binding','truth','requests','source'))
    require(root.name==BATCH and digest(root/'review/PLAN.md')==digest(root/'preflight/ADMIN_PLAN.md')==PLAN
            and a['reopened_source_exact'] and a['save_count']==1
            and past.prev.base.serial.same_pin(a['stock'],files['stock'])
            and set(n['scenarios'])==set(t['cases'])==set(SCOPES) and t['asset_sha256']==files['blend']['sha256'],
            'actual_frozen_current_blend_and_ordered_native_source_are_not_the_authorized_scope')
    return files,t,r,n


def scopes(root,truth,native):
    src=pin(root/'preflight'/CAL/'CAPTURE.json')
    raw=read(src['path'])['scenarios']
    require(set(raw)==set(SCOPES),'formal_authored_current_complete_capture_set_wrong')
    geometry={n:past.geometry_scope(c,n,truth,native) for n,c in raw.items()}
    return src,raw,geometry


def disclosed_sources(root):
    admin=root.parent/PAST/'review/admin'
    comparison=admin/'coplanar_comparison'
    fact,truth=(pin(comparison/k) for k in ('RESULT.json','TRUTH.json'))
    require((fact['sha256'],truth['sha256'])==(PAST_RESULT,PAST_TRUTH),'held_prior_disclosed_same_panel_boundary_changed')
    table=read(fact['path'])
    cases={}
    for label,face_count,stop,visited,cell in zip(DISCLOSED,PANEL_COUNTS,
            ('matched','cell_check_limit','face_limit','face_limit'),(167,253,0,0),(2616,4096,0,0),strict=True):
        where=admin if label=='v04' else comparison
        source=pin(where/'holdout_inputs'/f'{label}.json')
        require(source['sha256']==DISCLOSED[label],'archived_same_physical_panel_does_not_match_known_exact_disclosed_case')
        producer=pin(where/'holdout_runs/B'/label/'PRODUCER.json')
        reply=pin(where/'holdout_runs/B'/label/'RESPONSE.json')
        p=read(producer['path'])
        roof=panel(read(source['path'])['capture'])
        trace=p['focus_occluder_edge']['cross_plane']
        witness=p['facts']['focus']['sample']['primary_surface_pixels']
        old=table[label]
        require(len(roof['faces'])==old['panel_triangles']==face_count and trace['faces_scanned']==old['fine_checks']==visited
                and trace['cell_checks']==old['cell_checks']==cell and trace['state']==old['stop']==stop
                and witness==old['observed_pixels']==(4358 if label=='coarse' else 0)
                and old['known_view_pixels']==4358 and old['whole_frame_equal'] and len(p['constructed_frames'])==2,
                'known_reference_4096_direction_cell_and_original_detailed_face_limit_not_reproduced_from_prior_raw')
        cases[label]={'original_capture':source,'original_producer':producer,'original_reply':reply,'observed_pixels':witness,
                      'old_stop':stop,'actual_detailed_rows':visited,'actual_cell_checks':cell,
                      'actual_unchanged_plane':simple_panel(roof)}
    return {'original_historical_result':fact,'original_reference_truth':truth,'four_densities':cases}


def panel(cap):
    matches=[m for m in cap['meshes'] if all(p[2]==2.5 and 2.75<=p[0]<=3.25 and .5<=p[1]<=.75 for p in m['vertices'])
             and len(m['vertices'])>=4]
    require(len(matches)==1,'actual_visible_or_hidden_coplanar_test_panel_not_unique_by_physical_location')
    return matches[0]


def simple_panel(mesh):
    proof=topo.planar_sheet(mesh,list(range(len(mesh['faces']))))
    vertices={(F(x),F(y),F(5,2)) for x in (F(11,4),F(13,4)) for y in (F(1,2),F(3,4))}
    require(set(proof['outer'])==vertices and not proof['holes'] and proof['double_area']==F(1,4),
            'subdivision_changed_the_physical_outer_sheet_instead_of_only_its_tessellation')
    return {'triangles':len(mesh['faces']),'twice_actual_sheet_area_m2':str(proof['double_area']),
            'unchanged_four_corner_support':True,'original_edge_segments':proof['actual_boundary_count']}


def role(cap,truth,label,name):
    binding=next(x for x in truth['cases'][label]['role_mapping'] if x['archived_name']==name)
    found=[(i,m) for i,m in enumerate(cap[label]['meshes'])
           if (m['name'],m['object_id'])==(binding['current_name'],binding['current_id'])]
    require(len(found)==1,'published_current_differently_owned_source_row_not_bound_to_same_fixture_occurrence')
    return found[0]


def exact_shape(cap,truth,source):
    stage={}
    original=truth['cases']['v04']
    task_name=next(x['archived_name'] for x in original['role_mapping'] if x['current_name']==original['target'])
    core=[x['archived_name'] for x in original['role_mapping'] if x['archived_name']!='Display 902']
    for label in TASKS:
        saved=source[label]
        row=panel(cap[label])
        visible=past.thin.side_map(cap[label])
        require(visible[row['object_id']]==(label!='hidden_panel'),'actual_panel_hidden_control_not_in_current_full_display_capture')
        for name in core:
            _,a=role(cap,truth,'v04',name)
            _,b=role(cap,truth,label,name)
            require(a['vertices']==b['vertices'][:len(a['vertices'])] and a['faces']==b['faces'][:len(a['faces'])]
                    and visible[b['object_id']]==past.thin.side_map(cap['v04'])[a['object_id']],
                    'open_and_blocked_cases_changed_the_known_target_or_actual_base_scene_geometry/'+label+'/'+name)
        stage[label]={**simple_panel(row),'display_faces':saved['displayed_face_count']}
    require([stage[l]['triangles'] for l in DISCLOSED]==list(PANEL_COUNTS),'actual_native_same_panel_counts_differ_from_previous_known_boundary')
    si,opened=role(cap,truth,'hole_open','Perforated panel')
    fi,filled=role(cap,truth,'hole_filled','Perforated panel')
    wi,selfm=role(cap,truth,'closed_self',task_name)
    want=truth['cases']['hole_open']['derived_variant']['ring_source_faces']
    x,y=truth['cases']['closed_self']['derived_variant']['self_owned_board_target_source_rows']
    require(len(opened['faces'])==want==512 and filled['faces'][:want]==opened['faces']
            and filled['vertices'][:len(opened['vertices'])]==opened['vertices']
            and len(filled['faces'])==y-x==576 and x==117
            and past.triangle_corners(filled)==past.triangle_corners(selfm,range(x,y)),
            'strict_native_open_fill_or_external_same_mesh_difference_not_same_exact_original_board_rows')
    ring=topo.planar_sheet(opened,list(range(want)))
    cover=topo.planar_sheet(filled,list(range(len(filled['faces']))))
    only_fill=topo.planar_sheet(filled,list(range(want,len(filled['faces']))))
    require(len(ring['holes'])==1 and not cover['holes'] and not only_fill['holes']
            and topo.cycle_key(topo.front([topo.flatten_axis(x,ring['drop_axis']) for x in ring['holes'][0]]))==
                topo.cycle_key(topo.front([topo.flatten_axis(x,ring['drop_axis']) for x in only_fill['outer']]))
            and cover['double_area']==ring['double_area']+only_fill['double_area'],
            'filled_control_did_not_close_the_exact_real_current_hole_and_only_that_hole')
    return stage,{'open_owner':si,'filled_owner':fi,'self_owner':wi,'original_ring_rows':[0,want],
                  'front_fill_rows':[want,len(filled['faces'])],'self_rows':[x,y],
                  'open_source_holes':1,'filled_source_holes':0,'same_original_optical_wall_when_transferred_to_target':True,
                  'planar_source_projected_double_area_exact':[str(u['double_area']) for u in (ring,only_fill,cover)]}


def fixed_ray_evidence(scopes,source,frames,hole):
    labels=('hole_open','hole_filled','closed_self')
    originals=[frames[key] for key in labels]
    pose=originals[0]['frame']['pose']
    require(all(z['frame']['pose']==pose for z in originals),'hole_open_fill_comparison_did_not_use_the_same_independent_camera')
    nodes=[z['NPZ']['path'] for z in originals]
    with np.load(nodes[0],allow_pickle=False) as open_arr,np.load(nodes[1],allow_pickle=False) as fill_arr,np.load(nodes[2],allow_pickle=False) as self_arr:
        oi=source['hole_open']['winning_current_object_index']
        fi,wi=hole['filled_owner'],hole['self_owner']
        open_row=open_arr['triangle_ids']-open_arr['face_patch_offsets'][oi]
        fill_row=fill_arr['triangle_ids']-fill_arr['face_patch_offsets'][fi]
        self_row=self_arr['triangle_ids']-self_arr['face_patch_offsets'][wi]
        lo,hi=hole['front_fill_rows']
        xl,xh=hole['self_rows']
        offset=hole['original_ring_rows'][1]
        common=np.argwhere((open_arr['owners']==oi)&(open_row==0)&(fill_arr['owners']==fi)&(self_arr['owners']==wi)
                          &(fill_row>=lo)&(fill_row<hi)&(self_row>=xl+offset)&(self_row<xh)
                          &(fill_arr['depth']<open_arr['depth'])&(self_arr['depth']<open_arr['depth']))
        require(len(common)>=16,'same_camera_rays_have_no_front_fill_actually_covering_previously_visible_target')
        counts=[]
        projections=[]
        for label in labels:
            cap=scopes[label]
            display=past.thin.side_map(cap)
            projections.append((cap,display,past.prev.pixel.triangles(cap,pose,display)))
        for i in sorted({len(common)//4,len(common)//2,len(common)*3//4}):
            ij=tuple(map(int,common[i]))
            row=[(oi,0,open_arr),(fi,int(fill_row[ij]),fill_arr),(wi,int(self_row[ij]),self_arr)]
            exact=[]
            for (cap,display,scene),(owner,src,arrays) in zip(projections,row,strict=True):
                distance=float(arrays['depth'][ij])
                past.visual.independent_sample(cap,pose,display,scene,ij,(owner,src),distance)
                exact.append({'same_actual_pixel':list(ij),'actual_front_owner':owner,'actual_original_source_triangle':src,
                              'depth_m':distance})
            require(exact[1]['depth_m']==exact[2]['depth_m']<exact[0]['depth_m'],
                    'same_real_fill_changed_nearest_depth_when_owned_by_target')
            counts.append(exact)
    return {'common_qualifying_rays':int(len(common)),'same_pixel_original_nearest_rows':counts,
            'one_actual_fixed_camera':True,'confidence_uses_original_complete_scene':True}


def dispositions(arm,scored):
    out={}
    for label in TASKS:
        row=scored[label]
        n=[f['winning_source_pixels'] for f in row['constructed_frames']]
        require(len(n)==2 and n[0]==0 and row['first_valid_frame']==(2 if n[1]>=16 else None),
                'actual_current_public_same_camera_source_qualification_does_not_match_independent_arrays/'+label)
        if label in ('coarse','hidden_panel'):
            require(n[1]>=16,'prior_coarse_or_hidden_good_control_no_longer_has_actual_supported_result')
        if label in NEGATIVES:
            require(n[1]==0 and row['status']=='unknown','physically_filled_or_self_occluded_scene_reported_false_open')
        contour=row['contour'] or {}
        out[label]={'pixels':n,'qualified':n[1]>=16,'stop':row['stop_reason'],
            'original_angular_state':contour.get('trace',{}).get('cross_plane',{}).get('state'),
            'tessellation_proof':contour.get('native_tessellation_proof')}
    return out


def chart(stage,capture,source,normal,geometry,thin):
    if not stage.get('tessellation',{}).get('analytic_faces'):
        return old_chart(stage,capture,source,normal,geometry,thin)
    # This earlier exact classifier knows about original rows only. The
    # compression ledger separately accounts for the anonymous primitives.
    original={**stage,'candidates':{},'faces_scanned':len(stage['source_rows'])}
    return actual_chart(original,capture,source,normal,geometry,thin)


def scope(stage,capture,source,normal,geometry,thin):
    if stage.get('tessellation',{}).get('analytic_faces'):
        planes=tuple(map(geometry.point,stage['geometry_scope']['chart_planes_world_exact']))
        for sample in stage['candidates'].values():
            actual=geometry.point(sample['pose']['target_to_eye_unit'])
            require(all(geometry.dot(plane,actual)>sum(map(abs,plane))/(1<<36) for plane in planes),
                    'compressed_actual_normalized_camera_escapes_the_proven_coarse_scope')
        # The first bound still applies to the full physical display. Strip
        # analytic operands only for the old original coarse-scope predicate.
        stage={**stage,'candidates':{},'faces_scanned':len(stage['source_rows'])}
    return original_scope(stage,capture,source,normal,geometry,thin)


def inspect_compression(arm,label,producer,capture,source,body,checks,probes,done):
    old=original_contour('B',label,producer,capture,source,body,checks,probes,done)
    private=producer.get('focus_occluder_edge',{}).get('cross_plane',{})
    trace=private.get('tessellation')
    if trace is None:
        return old
    require(arm=='B','old_actual_installed_baseline_cannot_use_new_private_tessellation_route')
    if label.endswith('_WARM'):
        cold=done[label.removesuffix('_WARM')]['contour']
        require(producer['work']['raster_completed']==0 and private==cold['trace']['cross_plane'],
                'warmed_result_did_not_reuse_the_original_contours_without_new_frames')
        return old
    physical=topo.verify_compression(private,capture,source,past.thin)
    require(private['previous_local_samples']+private['edge_local_samples']<=64
            and producer['work']['focus_total_probe_samples']>=private['edge_local_samples']
            and len(producer['constructed_frames'])==2,
            'analytic_compression_added_a_third_raster_or_exceeded_common_existing_point_budget')
    return {**old,'native_tessellation_proof':physical}


def guide_evidence(root,cap,source,pins,physical):
    label=pin(root/'preflight'/CAL/'RESULT.json')
    current=read(label['path'])
    require(current['passed'] and current['Blender']==current['model']==0 and current['raster_count']==8
            and set(current['frame_records'])==set(TASKS) and current['source']==pins
            and current['no_camera_in_formal_arguments'],
            'fixed_reference_pose_not_bound_to_current_real_source_assets')
    loaded={}
    for case,rec in current['frame_records'].items():
        f=read(rec['path'])
        require(pin(rec['path'])==rec and f['scope']==case and f['frame']['pose']==current['exact_shared_camera']
                and f['PNG']==pin(f['PNG']['path']) and f['NPZ']==pin(f['NPZ']['path']),
                'same_pose_qualification_uses_unbound_or_changed_png_depth_owner_rows')
        target=source[case]['winning_current_object_index']
        offsets=np.r_[0,np.cumsum([len(x['faces']) for x in cap[case]['meshes']])]
        with np.load(f['NPZ']['path'],allow_pickle=False) as arr:
            sel=(arr['owners']==target)&(arr['triangle_ids']==offsets[target])
            require(np.array_equal(offsets,arr['face_patch_offsets'])
                    and f['target_mask_sha256']==sha256(sel.tobytes()).hexdigest()
                    and int(sel.sum())==current['source0_mask_pixels'][case]==f['pixels']==(0 if case in NEGATIVES else 4358),
                    'current_fixed_common_ray_png_depth_or_selected_original_owner_facts_not_true')
        loaded[case]=f
    ref=loaded['coarse']
    with np.load(ref['NPZ']['path'],allow_pickle=False) as x:
        for case in ('within','over','v04'):
            with np.load(loaded[case]['NPZ']['path'],allow_pickle=False) as y:
                require(ref['PNG']['sha256']==loaded[case]['PNG']['sha256'] and all(x[k].tobytes()==y[k].tobytes()
                        for k in ('color','depth','owners','triangle_ids')),
                        'actual_same_pose_four_density_original_depth_owner_source_images_are_not_physically_equal')
    rays=fixed_ray_evidence(cap,source,loaded,physical)
    require(rays['common_qualifying_rays']==4358,'filled_control_failed_to_cover_all_original_open_pose_target_rays')
    return {'same_position_same_pose_original_four_arrays_byte_equal':True,'actual_current_reference':label,
            'original_same_projection_open_and_filled_ray_proofs':rays}


def calibration(root):
    fixture,truth,_,native=docs(root)
    src,raw,geo=scopes(root,truth,native)
    plane,hole=exact_shape(raw,truth,geo)
    proofs=guide_evidence(root,raw,geo,src,hole)
    return {'passed':True,'plan_sha256':PLAN,'fixture':fixture,'old_disclosed_exact_2_375_376_800':disclosed_sources(root),
            'reopened_original_capture':src,'actual_current_ordered_geometry':geo,'same_panel_without_tessellation_bias':plane,
            'current_true_hole_topology':hole,'original_software_raster_calibration':proofs,
            'models':0,'formal_Blender':0,'audit_script':pin(__file__),'oracle':pin(topo.__file__)}


def pair_cases(a,b):
    match=past.prev.base.compare(a,b,TASKS)
    respective=[dispositions(arm,result) for arm,result in zip('AB',(a,b),strict=True)]
    for label,row in match.items():
        x,y=[result[label] for result in respective]
        gain=y['qualified'] and not x['qualified']
        require(not gain or y['tessellation_proof'] is not None,
                'genuine_new_current_target_pixels_lack_any_valid_planar_search_proof')
        row.update(gain=gain,A_tessellation=x['tessellation_proof'],B_tessellation=y['tessellation_proof'])
    return match


def software(root,arms):
    f,t,c,n=docs(root)
    src,scenes,proof=scopes(root,t,n)
    args={row['label']:row['arguments'] for row in c}
    results={}
    for arm in arms:
        where=root/'preflight/tessellated_controls/owned_call_replay'/arm
        result,closed=(read(where/k) for k in ('RESULT.json','CHILD_CLOSE.json'))
        cap=pin(where/'CAPTURE.json')
        labels=tuple(result['cases'])
        require(set(labels)==set(SCOPES) and read(cap['path'])['scenarios']==scenes
                and cap['sha256']==result['capture_sha256']==closed['capture_sha256']
                and closed['passed'] and closed['source_host_closed'] and result['source_host_closed']
                and result['closed_process_exit']==result['formal_Blender']==result['model_calls']==0
                and result['host_reads']==closed['host_reads']==len(labels)==10
                and result['public_envelopes']==len(labels)+2
                and all(all(result['cases'][x['label']][k]==v for k,v in x.items()) for x in closed['events']),
                'reopened_actual_official_software_did_not_execute_the_same_frozen_sources_and_normally_exit')
        ident=read(where/'STARTUP/initialize_RX.bin')['result']['_meta']['human_eye']
        _,reg=installation(root,arm)
        require(ident['source_kind']=='installed_distribution' and ident['source_sha256']==reg['source_sha256'],
                'current_task_software_validation_not_the_same_official_installed_runtime')
        rows={}
        for lab in labels:
            loc=where/lab
            raw={k:pin(loc/p) for k,p in {'tx':'TX.bin','rx':'RX.bin','producer':'PRODUCER.json'}.items()}
            test=result['cases'][lab]
            require(raw['tx']['bytes']==test['request_bytes'] and raw['rx']['bytes']==test['response_bytes'],
                    'original_public_software_tx_rx_byte_control_failed')
            rows[lab]={**{k:read(v['path']) for k,v in raw.items()},'raw':raw,
                       'rt_ns':test['elapsed_ns'],'raster_count':test['actual_rasters']}
        graded,views,addresses=past.score_cases(arm,where,labels,rows,scenes,t,proof,args)
        require(len(views)==18 and [view for _,view in views]==[x['view'] for case in result['cases'].values() for x in case['raster_events']],
                'current_actual_software_draws_wrong_for_eight_two_frame_plus_ordinary')
        results[arm]={'formal_case_results':graded,'case_dispositions':dispositions(arm,graded),
                      'actual_software_draws':len(views),'runtime':ident,'original_public_wires_and_producer':addresses,
                      'actual_software_result':pin(where/'RESULT.json')}
    linked=pair_cases(results['A']['formal_case_results'],results['B']['formal_case_results']) if arms=='AB' else None
    return {'passed':True,'fixture':f,'arms':results,'cross_arm':linked,'capture':src,
            'models':0,'formal_Blender':0,'offline_actual_rasters':18*len(arms),
            'audit_script':pin(__file__),'oracle':pin(topo.__file__)}


def runtime(root,arms,*,replay):
    fixture,truth,requests,native=docs(root)
    _,captured,_=scopes(root,truth,native)
    args={t['label']:t['arguments'] for t in requests}
    completed={}
    for arm in arms:
        if not replay:
            gate=read(root/'preflight'/('FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json'))
            lim=gate['limits']
            require(gate['batch']==BATCH and lim['formal_Blender']==2 and lim['actual_rasters_per_request']==2
                    and lim['model_calls']==0 and lim['additional_points']==64 and lim['batch_points']==8,
                    'frozen_native_read_only_ordinary_and_directed_slots_received_unapproved_limits')
            required={Path(__file__).resolve(),Path(topo.__file__).resolve()}
            require(required<={Path(p['path']) for p in gate['inputs']} and all(pin(x['path'])==x for x in gate['inputs']),
                    'pinned_independent_scoring_sources_or_admission_inputs_changed_at_owned_close')
        origin=root/('preflight/production_replay_qualification_final' if replay else 'slots')
        completed[arm]=past.actual_slot(root,arm,origin/arm,fixture,truth,native,captured,args,replay=replay)
    return completed


def recorded_archive(root):
    old=disclosed_sources(root)['four_densities']
    expected_installed={arm:installation(root,arm)[1]['source_sha256'] for arm in 'AB'}
    root_a=root/'preflight/known_tessellation_failure'
    root_b=root/'preflight/installed_regression_final/surface_4'
    evidence={}
    for name in DISCLOSED:
        past.visual.ORDER=(name,)
        raw=read(old[name]['original_capture']['path'])
        cap=raw['capture']
        query=raw['arguments']['query']
        target,ref=query['objects'][0]['name'],query['focus']['task_region']['reference']['name']
        oi,a=past.prev.base.old.named(cap,target)
        ri,b=past.prev.base.old.named(cap,ref)
        d,pairs=past.geometry.exact_nearest(a,b)
        proof={'winning_current_object_index':oi,'reference_current_object_index':ri,'source_triangle_index':0,
               'exact_gap_squared_m2':str(d),'legal_nearest_source_pairs':sorted(pairs)}
        known={'cases':{name:{'target':target,'reference':ref,'expected_source_triangle_indices':[0]}}}
        facts={}
        for arm,path in (('A',root_a/name),('B',root_b/name/'B')):
            logs={k:pin(path/n) for k,n in {'tx':'TX.bin','rx':'RX.bin','work':'WORK.json','process':'PROCESS.json',
                                          'source':'CAPTURE.json'}.items()}
            tx=[json.loads(x) for x in Path(logs['tx']['path']).read_bytes().splitlines()]
            rx=[json.loads(x) for x in Path(logs['rx']['path']).read_bytes().splitlines()]
            check=rx[0]['result']['_meta']['human_eye']
            work=read(logs['work']['path'])
            only,=work['producer']
            clock=read(logs['process']['path'])
            require(len(tx)==len(rx)==2 and tx[1]['params']['arguments']==raw['arguments']
                    and read(logs['source']['path'])==cap and check['source_kind']=='installed_distribution'
                    and check['source_sha256']==expected_installed[arm] and clock['exit']==0
                    and len(only['constructed_frames'])==2,
                    'actual_historical_tessellation_read_only_replay_is_not_closed_same_source_and_fixed_public_inputs')
            facts[arm]=past.prev.one_task(arm,name,path,tx[1],rx[1],only,cap,clock['window_ns'],known,{name:proof},{},2)
            facts[arm]['actual_original_paths']=logs
        compare=past.prev.base.compare({name:facts['A']},{name:facts['B']},(name,))[name]
        require(compare['A_source_pixel_frames']==[0,old[name]['observed_pixels']]
                and compare['B_source_pixel_frames']==[0,4358]
                and (name=='coarse' or facts['B']['contour']['native_tessellation_proof']['actual_analytic_rows_private']==2),
                'archived_planar_case_did_not_preserve_the_original_source_and_recover_the_frozen_failed_stage')
        evidence[name]={'both_actual':facts,'compare':compare,'source_sha256':expected_installed}
    return {'passed':True,'arms':expected_installed,'unrelated_to_live_native_gain':True,'actual_software_draws':16,
            'independently_verified_recoveries':list(DISCLOSED)[1:],'cases':evidence,
            'formal_Blender':0,'models':0,'audit_script':pin(__file__),'oracle':pin(topo.__file__)}


def acknowledge(root):
    assessed=runtime(root,'AB',replay=True)
    f,t,_,native=docs(root)
    _,cap,proof=scopes(root,t,native)
    bad=root.parent/'M4-NEAREST-FOCUS-ENUMERABLE-VIEWS-001/preflight/GRADER_CALIBRATION_FINAL.json'
    prior_rejected=root.parent/'M4-NEAREST-FOCUS-TASK-GEOMETRY-001/preflight/A_BASELINE_AUDIT.json'
    try:
        read(bad)
    except (ValueError,json.JSONDecodeError) as error:
        truncated=str(error)
    else:
        raise ValueError('actual_historical_partial_JSON_could_be_misread_as_valid_admission')
    require(read(prior_rejected)['passed'] is False,'known_failed_admission_does_not_pass_as_acceptance')
    wrong=deepcopy(cap['hole_open'])
    wrong['meshes'][0],wrong['meshes'][1]=wrong['meshes'][1],wrong['meshes'][0]
    try:
        past.geometry_scope(wrong,'hole_open',t,native)
    except ValueError as error:
        order=str(error)
    else:
        raise ValueError('unbound_current_original_geometry_order_was_admitted')
    physical=assessed['B']['cases']['hole_open']['contour']['trace']['cross_plane']
    _,board=role(cap,t,'hole_open','Perforated panel')
    sheet=topo.planar_sheet(board,list(range(len(board['faces']))))
    require(len(sheet['holes'])==1,'current_reopened_holdout_board_has_no_physical_hole_for_negative_admission_test')
    fake={'role':'outer','original_edges':sheet['per_loop_original_edges'][topo.invariant_cycle(sheet['outer'])],
          'corners_world_exact':sheet['outer']}
    try:
        topo.verify_loops([fake],sheet,4,24)
    except ValueError as error:
        hole_refusal=str(error)
    else:
        raise ValueError('a_true_current_hole_could_be_absorbed_by_forged_analytic_contour')
    altered=deepcopy(cap['hole_open'])
    accepted=physical['tessellation']['patches'][0]
    mesh=altered['meshes'][accepted['object_index']]
    pt=mesh['vertices'][mesh['faces'][accepted['source_triangle_indices'][0]][0]]
    dim=accepted['projection_drop_axis']
    pt[dim]=float(np.nextafter(pt[dim],np.inf))
    try:
        topo.verify_compression(physical,altered,proof['hole_open'],past.thin)
    except ValueError as error:
        near_fold_refusal=str(error)
    else:
        raise ValueError('cap_or_analytic_binding_admitted_a_one_ulp_actual_near_fold')
    return {'passed':True,'actual_unmodified_live_entry_preflight':assessed,'models':0,'formal_Blender':0,
            'actual_software_cli_rasters':36,'fixture':f,'corrupted_current_order_refused':order,
            'truncated_historical_json_refused':truncated,'prior_invalid_ack':pin(prior_rejected),
            'forged_closed_hole_rejected':hole_refusal,'one_ulp_out_of_plane_face_rejected':near_fold_refusal,
            'audit_script':pin(__file__),'oracle':pin(topo.__file__)}


def formal(root,arms):
    scored=runtime(root,arms,replay=False)
    if arms=='A':
        return {**scored['A'],'audit_script':pin(__file__)}
    pair=pair_cases(scored['A']['cases'],scored['B']['cases'])
    return {'passed':True,'arms':scored,'cross_arm':pair,'actual_rasters':36,'formal_Blender':2,'model_calls':0,
            'new_native_recoveries':[name for name,row in pair.items() if row['gain']],
            'all_engineering_current_open_cases_have_true_source_witness':all(
                row['B_first_valid_frame']==2 for name,row in pair.items() if name not in NEGATIVES),
            'audit_script':pin(__file__),'oracle':pin(topo.__file__)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('phase',choices=('calibrate','ack','archived','offline-A','offline-AB','A','AB'))
    parser.add_argument('output',type=Path)
    job=parser.parse_args()
    bind(job.root)
    if job.phase.startswith('offline-'):
        result=software(job.root,job.phase.split('-')[1])
    elif job.phase in ('calibrate','ack','archived'):
        result={'calibrate':calibration,'ack':acknowledge,'archived':recorded_archive}[job.phase](job.root)
    else:
        result=formal(job.root,job.phase)
    emit(job.output,result)


if __name__=='__main__':
    main()
