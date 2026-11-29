"""Shared exact scorer for every iterative feedback batch and closed native source."""

import argparse
from collections import defaultdict
from fractions import Fraction as F
import importlib.util
import itertools
import json
from pathlib import Path

import numpy as np

BATCH='M4-NEAREST-FOCUS-ITERATIVE-FEEDBACK-001'
PLAN='803a6fed0beba19b35c2655a3b2003e757839b276a61ae6faef772edd7aec357'
PREVIOUS='M4-NEAREST-FOCUS-FOREGROUND-FEEDBACK-001'
EARLIER='M4-NEAREST-FOCUS-LOCALIZED-PROBES-001'
PRIOR_GRADE='5b18571dcb671eb73e329336c4a733c05c5ffa8b75a0c463fe8fe83f06bbace3'
PRIOR_ORACLE='51182f92eeda6fc273fe38d6b4eea0c873db736c034f02a8e7562250fd6724de'
A_COMMIT='ef7f28e47f91190b2a53c3773b1c4f305629db1b'
A_RUNTIME='8f722bbc5bddf78ac27fc2e0b8512189ad4e4a68b24db1186c0feb31af8de025'
A_WHEEL='7fb36750cba5088110d5c2aa8acf297bc10d4e76fa11b7847f0d72ef6f8b2164'
CHANNEL=('a12','face_limit','owner_limit','THRESHOLD')
PRIMARY=(*CHANNEL,'VISIBLE','SEALED')
ORDER=('a12','a12_WARM','a12_NO_IMAGE',*PRIMARY[1:])
LAYERS=dict(zip(CHANNEL,(18,17,18,17),strict=True))
AREA=dict(zip(CHANNEL,map(F,('100489/1044480','49/1024','100489/1044480','49/1024')),strict=True))
OLD_GUIDE=dict(zip(CHANNEL,(32,20,16,15),strict=True))
SOURCE={
 'a12':(PREVIOUS,'holdout_inputs/a12.json','301ccc331f958c80ddebe8e64bbb89d2f7f14a4299d3b88f30c8825e70e963b9'),
 'face_limit':(PREVIOUS,'limits/holdout_inputs/face_limit.json','ef81c4b6b41db7b912f693e168c37036786c380152c9baffae120f34f36b4fd7'),
 'owner_limit':(PREVIOUS,'limits/holdout_inputs/owner_limit.json','ae581a727a7e08f02ae63f5ddf1717384e84d303c9cbfa50935ade974517386b'),
 'THRESHOLD':(EARLIER,'threshold/holdout_inputs/s81.json','70c31d2abd5df69c06568facecaf3ad982d74a998c58c2fc97c4ccb1b4c8bcd6'),
}
REVIEW_PINS={
 'INDEPENDENT_REVIEW.md':'b4952d44871b207ed5c63151344996aec3b4f3618ae466fa3db184c21b588da8',
 'HIT_FACE_STUDY_PROPOSED.json':'ac2b44fc3657d8ae611f23af0f4e9797f5fae29a7d7fa01de3b91ca37c024b24',
 'HIT_FACE_STUDY_CALIBRATED.json':'d2d0466ea5f8a023264c066c498314356eda273aaa1262093c9b037f028f2513',
}
RASTERS=11
TOL=2e-12
SOFTWARE_FOLDER='iterative_feedback_product_controls/owned_call_replay'


def load_module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def case_key(label):
    return label.removesuffix('_WARM').removesuffix('_NO_IMAGE')


def bind(root):
    global prev,base,loc,old,thin,pixel,front,oracle,pin,read,require
    p=root.parent/PREVIOUS
    previous=p/'postflight/frozen_sources/verification/m4_nearest_focus_foreground_feedback_001/grade.py'
    prev=load_module(previous,'sealed_prior_foreground_grading')
    prev.bind(p)
    base,loc,old,thin,pixel,front=prev.base,prev.loc,prev.old,prev.thin,prev.pixel,prev.oracle
    pin,read,require=prev.pin,prev.read,prev.require
    require(pin(previous)['sha256']==PRIOR_GRADE and pin(front.__file__)['sha256']==PRIOR_ORACLE,
            'previous_read_only_frozen_foreground_grader_changed')
    oracle=load_module(Path(__file__).with_name('iterative_oracle.py'),'current_exact_iterative_geometry')
    base.BATCH,base.A_COMMIT,base.A_RUNTIME,base.A_WHEEL=BATCH,A_COMMIT,A_RUNTIME,A_WHEEL
    base.ORDER,base.NEGATIVE,base.CORE=ORDER,('THRESHOLD',),()
    base.slit.case_prefix=case_key
    base.live_truth,base.describe_geometry,base.grade_case_entry=live_source,loc.describe_geometry,grade_case_entry
    loc.CHANNEL,loc.PRIMARY,loc.NEGATIVE,loc.ORDER=CHANNEL,PRIMARY,('THRESHOLD',),ORDER
    loc.AREA,loc.RINGS=AREA,LAYERS


def archive(root):
    earlier={}
    for label,(batch,relative,digest) in SOURCE.items():
        item=pin(root.parent/batch/'review/admin'/relative)
        require(item['sha256']==digest,'archived_original_scene_changed/'+label)
        earlier[label]={'pin':item,'original':read(item['path'])}
    return earlier


def inputs(root):
    d=root/'preflight/fixture'
    schema={'blend':'main.blend','truth':'TRUTH.json','requests':'REQUESTS.json','source':'CURRENT_SOURCE.json',
            'asset_binding':'ASSET_BINDING.json'}
    fixture={k:pin(d/n) for k,n in schema.items()}
    truth,corpus,native=(read(fixture[k]['path']) for k in ('truth','requests','source'))
    require(root.name==BATCH and pin(root/'preflight/ADMIN_PLAN.md')['sha256']==PLAN
            and fixture['blend']['sha256']==truth['asset_sha256']
            and tuple(x['label'] for x in corpus)==ORDER,'frozen_plan_fixture_or_order_changed')
    return fixture,truth,corpus,native,archive(root)


def live_source(capture,native,truth,archived,label):
    require(capture['unit']=='m' and capture['coordinate_frame']=='world' and capture['source']=='blender'
            and capture['host_identity']['capture_scope']=='complete_scene_meshes' and native['scale_length']==1,
            'formal_source_not_actual_current_evaluated_finite_display_scope')
    current={o['name']:o for o in native['objects']}
    displayed=thin.side_map(capture)
    require(set(current)=={o['name'] for o in capture['meshes']},'closed_reopened_mesh_set_changed')
    for name,row in current.items():
        _,mesh=old.named(capture,name)
        geometry=row['evaluated']
        require(geometry['vertices_world']==mesh['vertices'] and geometry['triangles']==mesh['faces']
                and row['visible']==displayed[mesh['object_id']],'current_native_scene_or_visibility_change/'+name)
    cases={}
    for label in (label,):
        case=truth['cases'][label]
        target,reference=(old.named(capture,case[key])[1] for key in ('target','reference'))
        winner,=case['expected_source_triangle_indices']
        gap=base.exact_gap(target,reference,winner)
        axis,sign=base.normal_axis(old.source_triangle(target,winner))
        require(winner==0 and gap==F(1,16)==F(case['distance_exact_m'])**2,
                'original_current_nearest_source_distance_drift/'+label)
        item={'normal_axis':axis,'normal_sign':sign,'gap_squared_m2':str(gap)}
        if label in CHANNEL:
            previous=archived[label]['original']['capture']
            shift=old.rational_point(case['translation_m'])
            prior_display=thin.side_map(previous)
            matrix=np.eye(4)
            matrix[:3,3]=shift
            names={'Piece':case['target'],'Reference':case['reference'],'Shell':case['housing']}
            suffix=case['target'][len('Piece'):]
            screens=[]
            storage={}
            old_item_names={r['name'] for r in previous['meshes']}
            for name in sorted(old_item_names-names.keys()):
                names[name]=name+suffix
            for before,name in names.items():
                _,former=old.named(previous,before)
                oid,mesh=old.named(capture,name)
                local=[[thin.float32(v) for v in p] for p in former['vertices']]
                world=[[float(x+t) for x,t in zip(old.rational_point(p),shift,strict=True)] for p in local]
                native_row=current[name]
                require(local==native_row['evaluated']['vertices_local_m']
                        and world==mesh['vertices'] and matrix.tolist()==native_row['matrix_world']
                        and mesh['faces']==former['faces']
                        and displayed[mesh['object_id']]==prior_display[former['object_id']],
                        'prior_ordered_evaluated_source_translation_or_binary32_rounding_changed/'+label+'/'+name)
                error=max(abs(F(u)-F(v)) for a,b in zip(local,former['vertices'],strict=True)
                          for u,v in zip(a,b,strict=True))
                if before in ('Piece','Reference','Shell'):
                    require(error==0,'original_target_reference_or_shell_not_exactly_reopened')
                else:
                    require(displayed[mesh['object_id']],'current_true_foreground_panel_hidden')
                    screens.append(oid)
                storage[before]=str(error)
            if label=='face_limit':
                require(len(screens)==1 and len(capture['meshes'][screens[0]]['faces'])==146,'actual_face_limit_source_not_original')
            if label=='owner_limit':
                require(len(screens)==8 and len(set(screens))==8,'actual_owner_limit_source_not_original_eight_bands')
            item.update(loc.current_rectangles(capture,case,label),screen_objects=screens,
                        maximum_native_local_coordinate_rounding_m=storage,reference_source=archived[label]['pin'])
        else:
            item['actual_control_panels']=sorted(old.prove_panel_bound(capture,n,p) and n for n,p in case['panels'].items())
        cases[label]=item
    return cases


def grade_case_entry(arm,label,scope,tx,rx,producer,capture,rtt,truth,proof,previous,raster_events):
    require(label==ORDER[len(previous)] and type(rtt) is int and rtt>=0,'actual_same_case_scorer_order_or_monotonic_clock')
    key=case_key(label)
    evidence,_=old.public_payload(rx)
    require(not {'foreground_feedback','excluded_xy_px_exact','seed_samples','excluded_spans','localized_probe','uniform_poses'}
            .intersection(prev.public_keys(evidence)),'private_source_centres_layers_or_feedback_escaped_public_MCP/'+label)
    effective_arm='A' if evidence['status']=='unknown' and label in CHANNEL else arm
    case=base.audit_call(effective_arm,label,scope,tx,rx,producer,capture,rtt,truth['cases'][key],proof[key])
    require(case['actual_rasters']==raster_events<=2,'unexpected_actual_raster_monitor_count')
    if label.endswith('_WARM'):
        require(all(case[k]==previous[key][k] for k in ('delivered','nearest','constructed_frames')),
                'warm_not_reusing_same_original_current_frame_or_measurement')
    case['iterative_verification']=verify_trial(arm,label,producer,capture,proof[key],case)
    if label in CHANNEL:
        case['localized_verification']=case['iterative_verification']
    delivered=case['delivered']
    case['connected_source_regions']=oracle.pixel_regions(delivered,old.named(capture,truth['cases'][key]['target'])[0]) if delivered else []
    if delivered:
        require(sum(k['pixels'] for k in case['connected_source_regions'])==delivered['winning_source_pixels'],
                'connected_regions_do_not_cover_exact_original_source_pixels')
    return case


def verify_trial(arm,label,producer,capture,source,case):
    work=producer['work']
    selection=producer['stages'].get('focus_view_direction_selection',{})
    rectangle=selection.get('rectangular_channel',{})
    local=rectangle.get('localized_probe')
    if label not in CHANNEL:
        require(local is None and not any(v for k,v in work.items() if 'foreground_feedback' in k or 'iterative_feedback' in k),
                'new_foreground_feedback_paid_work_on_ineligible_request/'+label)
        return None
    require(local is not None,'actual_localized_probe_did_not_run/'+label)
    uniform,candidates=prev.private_samples(label,local,selection,rectangle,capture,source)
    hits=sum(r['hits'] for r in candidates.values())
    count=sum(r['samples_checked'] for r in candidates.values())
    require(count==local['samples_checked']==work['focus_localized_probe_samples']<=64
            and hits==work['focus_localized_probe_hits']
            and work['focus_total_probe_samples']==64*len(selection['votes'])+count
            and len(uniform)*64==rectangle['probe_samples'],'actual_candidate_pixel_budget_or_old_uniform_work_changed')
    feedback=local['foreground_feedback']
    binding=feedback['binding']
    frame=producer['constructed_frames'][0]
    origin=producer['binding']
    require(all(binding[k]==origin[k] for k in ('capture_state','scene_revision','display_identity'))
            and binding['binding_sha256']==frame['host_binding_sha256']
            and binding['ordered_geometry_sha256']==producer['facts']['focus']['region_ref']['ordered_geometry_sha256'],
            'feedback_current_original_capture_geometry_display_or_frame_binding_changed')
    choose=local['selected_candidate']
    by_hit=[name for name,v in candidates.items() if v['hits']>=16]
    out={'uniform_camera_votes':selection['votes'],'actual_old_rectangular_uniform_pixels':len(uniform)*64,
         'same_camera_independently_rechecked_samples':candidates,'unique_total_samples':count,
         'selected_candidate':choose}
    if arm=='A':
        require('batches' not in feedback and count==64 and choose is None and not by_hit
                and case['status']=='unknown' and case['first_valid_frame'] is None
                and selection['chosen_candidate']=='NORMAL','original_one_round_a12_or_limits_did_not_miss_as_frozen')
        out['previous_foreground']=prev.verify_feedback(label,feedback,local,capture,source,work)
        cap={'face_limit':'face_limit','owner_limit':'owner_limit'}.get(label)
        if cap:
            require(any(t['state']==cap for t in feedback['candidates'].values()),
                    'actual_baseline_did_not_reproduce_scoped_original_cap/'+label)
        return out
    out['iterative_batches']=verify_batches(label,feedback,local,capture,source,work)
    if choose is not None:
        require(label!='THRESHOLD' and choose in by_hit and choose==selection['chosen_candidate']
                and case['first_valid_frame']==2 and case['delivered']['view']=='FOCUS'
                and case['actual_channel_ray']['actual_sections_crossed']==LAYERS[label],
                'second_actual_public_source_proof_or_per_camera_hit_budget_not_supported/'+label)
        selected_pose=local['candidates'][choose]['pose']
        delivered_pose=producer['constructed_frames'][1]['pose']
        require({k:v for k,v in selected_pose.items() if k!='name'}=={k:v for k,v in delivered_pose.items() if k!='name'},
                'chosen_probe_and_original_actual_focus_frame_camera_differ')
        loc.match_pixels(case['delivered'],candidates[choose]['sample_rows'])
    else:
        require(not by_hit and selection['chosen_candidate']=='NORMAL'
                and case['status']=='unknown' and case['first_valid_frame'] is None,
                'uncertified_or_under_threshold_camera_claimed_public_witness')
    return out


def archive_guides(root):
    former=root.parent/PREVIOUS/'review/admin'
    return {'a12':former/'holdout_runs/CAL/a12/FRAME.json',
            'face_limit':former/'limits/holdout_runs/CAL/face_limit/FRAME.json',
            'owner_limit':former/'limits/holdout_runs/CAL/owner_limit/FRAME.json',
            'THRESHOLD':root.parent/EARLIER/'review/admin/threshold/holdout_runs/CAL/s81/FRAME.json'}


def calibrate(root):
    from PIL import Image
    fixture,truth,_,native,retained=inputs(root)
    earlier=root.parent/PREVIOUS/'review/admin'
    history={key:pin(earlier/key) for key in REVIEW_PINS}
    require(all(history[key]['sha256']==sha for key,sha in REVIEW_PINS.items()),'prior_independent_target_diagnostic_changed')
    guide=root/'preflight/iterative_calibration'
    capture_pin=pin(guide/'CAPTURE.json')
    scoped=read(capture_pin['path'])
    require(scoped['default_scenario']==native['default_scenario']=='a12'
            and set(scoped['scenarios'])==set(native['scenarios'])==set(PRIMARY),'ambient_capture_scope_montage_changed')
    proof={}
    for label in PRIMARY:
        proof.update(live_source(scoped['scenarios'][label],native['scenarios'][label],truth,retained,label))
    guide_receipt=read(guide/'RESULT.json')
    require(guide_receipt['passed'] and guide_receipt['Blender']==guide_receipt['models']==0
            and guide_receipt['runtime_sources']==A_RUNTIME and guide_receipt['actual_calibration_rasters']==4
            and guide_receipt['capture']==capture_pin,'unbound_or_incomplete_four_control_software_guides')
    result={}
    for label,path in archive_guides(root).items():
        capture=scoped['scenarios'][label]
        d=thin.side_map(capture)
        offsets=list(itertools.accumulate((len(m['faces']) for m in capture['meshes']),initial=0))
        current=pin(guide/label/'FRAME.json')
        a=read(current['path'])
        e=proof[label]
        old_guide=pin(path)
        original=read(old_guide['path'])
        original=original.get('frame',original)
        frame=a['frame']
        direction,view,proj=old.verify_pose(frame)
        png,npz=(pin(frame[k]) for k in ('image_path','arrays_path'))
        require(current==guide_receipt['cases'][label]['frame_record']
                and png['sha256']==frame['image_sha256'] and npz['sha256']==frame['arrays_sha256']
                and a['work']['raster_attempts']==a['work']['raster_completed']==1,
                'actual_current_evaluated_software_guide_raster_changed/'+label)
        oid=e['oid']
        patch=pixel.support(e['source_corners'],e['sections'],frame['pose'])
        exact_faces=pixel.triangles(capture,frame['pose'],d)
        coords=front.intervals(patch,pixel,frame['pose']['size_px'])
        exact=[]; screen_count=0
        for y,x in coords:
            first,_=pixel.nearest(pixel.pixel_center(y,x),exact_faces)
            if first and first[1:3]==(oid,0):
                exact.append((y,x))
            if first and first[1] in e['screen_objects']:
                screen_count+=1
        sample=a['sample']['sampled_pixel']
        with np.load(npz['path'],allow_pickle=False) as arrays, Image.open(png['path']) as image:
            mask=((arrays['owners']==oid)&(arrays['triangle_ids']==offsets[oid])
                  & np.isfinite(arrays['depth'])&(arrays['depth']>0))
            rs,cs=np.nonzero(mask)
            count=len(rs)
            require(arrays['face_patch_offsets'].tolist()==offsets and np.array_equal(arrays['color'],np.asarray(image))
                    and count==a['confirmed_source_pixels'] and set(exact)==set(zip(rs,cs,strict=True))
                    and screen_count>0 and (count<16 if label=='THRESHOLD' else count>=16),
                    'actual_reopened_capture_threshold_raster_not_independently_proven/'+label)
            real=old.pixel_points(rs,cs,arrays['depth'],view,proj)
            old.check_point_cloud(real,e['source_corners'])
            index=next(i for i,k in enumerate(zip(rs,cs,strict=True)) if k==(sample['row'],sample['column']))
            require(sample['source_triangle_index']==0,'calibrated_public_pixel_original_source_changed')
        ray=base.ray_unblocked(old.rational_point(real[index]),old.rational_point(direction),e['sections'],capture,oid,0)
        out={'NPZ':npz,'winning_source_pixels':count}
        result[label]={'archived_guide':old_guide,'current_guide':current,'actual_guide_pixels':count,
                       'previous_same_visual_number':OLD_GUIDE[label],'native_pixel_delta':count-OLD_GUIDE[label],
                       'current_PNG':png,'current_NPZ':npz,'matched_previous_PNG_digest':png['sha256']==original['image_sha256'],
                       'visible_exact_centres':sorted(exact),'real_source_connected_regions':oracle.pixel_regions(out,oid),
                       'same_frame_image_evidence_tiers':base.pixel_tiers(frame,out,capture,oid),
                       'exact_positive_pixel_ray_in_current_layers':ray,'current_displayed_panel_hits':screen_count}
    return {'passed':True,'formal_Blender':0,'models':0,'actual_guide_rasters':4,'fixture':fixture,
            'prior_independent_geometry_and_experiment':history,'current_captured_guide':capture_pin,'cases':result,
            'actual_geometry_source_proof':loc.describe_geometry(proof),'audit_script':pin(__file__),'oracle':pin(oracle.__file__),
            'prior_grade':pin(prev.__file__),'prior_exact_foreground_oracle':pin(front.__file__)}


def batch_cursor(row,key,length,previous):
    a,b=row[key]
    require(type(a) is int and type(b) is int and a==previous and a<=b<=length,
            'wrong_current_ordered_per_camera_'+key)
    return b


def check_proof(row,state,pose,capture,source,display):
    identity=(row['object_index'],row['source_triangle_index'])
    owner,rid=identity
    seed=(owner,row['seed_source_triangle_index'])
    via=row['via_source_triangle_index']
    target=(source['oid'],0)
    mesh=capture['meshes'][owner]
    require(seed in state['observed'] and identity!=target and display[mesh['object_id']]
            and 0<=rid<len(mesh['faces']) and identity not in state['proposed'],
            'new_face_not_owned_by_actual_observed_current_seed_or_duplicate')
    if via is None:
        require(identity==seed,'direct_foreground_row_lacks_actual_first_depth')
    else:
        require(state['proposed'].get((owner,via))==seed and via!=rid,
                'iterative_derived_source_does_not_reach_a_previous_coplanar_proposal')
        prev.validate_adjacency(mesh,via,rid)
    state['proposed'][identity]=seed
    removed=oracle.parse_spans(row.get('excluded_spans',[]),pose)
    require(removed<=state['available'],'exclusion_outside_current_same_camera_unused_support')
    result={'object_index':owner,'source_triangle_index':rid,'observed_seed':seed[1],
            'directly_observed':via is None,'coplanar_parent':via,'state':row['state'],'excluded_centres':len(removed)}
    if 'overlap_xy_px_exact' in row:
        margin,guard=(F(row[k]) for k in ('depth_guard_m_exact','clip_guard_ndc_exact'))
        require(guard==F(1,1<<32),'inward_ndc_clipping_conservative_guard_changed')
        proof=oracle.strict_region(capture,pose,identity,target,state['shape'],margin,guard,pixel,front)
        lo,hi=(F(row[k]) for k in ('min_depth_gap_m_exact','max_depth_gap_m_exact'))
        require(proof['guard']==margin and oracle.same_shape(row['overlap_xy_px_exact'],proof['overlap'],pixel)
                and abs(float(lo-min(proof['before'])))<=5e-10 and abs(float(hi-max(proof['before'])))<=5e-10,
                'original_current_projected_overlap_or_affine_depth_guard_mismatch')
        result.update(original_min_gap_m=str(min(proof['before'])),original_max_gap_m=str(max(proof['before'])),
                      explicit_nearer_guard_m=str(margin),crossing_target_depth=min(proof['before'])<0<max(proof['before']))
        if 'excluded_xy_px_exact' in row:
            projected=[tuple(map(F,p)) for p in row['excluded_xy_px_exact']]
            gap=[proof['gap'](p) for p in projected]
            ndc=[proof['clip_z'](p)[1] for p in projected]
            depths=[proof['depths'](p)[1] for p in projected]
            require(oracle.same_shape(row['excluded_xy_px_exact'],proof['permitted'],pixel)
                    and min(gap)>=margin and min(depths)>=margin and -1+guard<=min(ndc)<=max(ndc)<=1-guard
                    and F(row['excluded_min_depth_gap_m_exact'])==min(gap)
                    and F(row['excluded_min_source_depth_m_exact'])==min(depths)
                    and tuple(map(F,row['excluded_clip_z_bounds_exact']))==(min(ndc),max(ndc)),
                    'reported_front_subpolygon_not_current_true_inward_view_and_depth_halfspaces')
            result['clipped_polygon_min_gap_m']=str(min(gap))
            result['clipped_polygon_ndc_bounds']=[str(min(ndc)),str(max(ndc))]
        if row['state']=='strictly_foreground':
            require(oracle.certified_pixels(removed,proof,margin,pixel) and 'excluded_xy_px_exact' in row,
                    'actual_discarded_centres_not_wholly_proven_strictly_in_front_of_selected_surface')
        else:
            require(not removed,'unknown_or_unproven_foreground_excluded_candidate_centres')
            if row['state']=='depth_or_clip_uncertain':
                require(not proof['permitted'],'positive_inward_region_not_supported_by_reported_uncertainty')
    else:
        require(not removed and row['state']!='strictly_foreground','no_geometric_proof_for_reported_foreground_suppression')
    return result,removed


def check_adjacency_budget(feedback,capture):
    searches=[]
    for name,t in feedback['candidates'].items():
        for oid,entry in t['adjacency'].items():
            oid=int(oid)
            related=[s for s in t['seed_samples'] if s['object_index']==oid]
            require(related and entry['mesh_face_count']==len(capture['meshes'][oid]['faces']),
                    'adjacency_search_lacks_actual_observed_object_and_ordered_mesh_size')
            first=related[0]
            searches.append((first['batch_index'],first['sample_index'],name,oid,entry))
    searched=defaultdict(set)
    faces=0
    for _,_,camera,oid,item in sorted(searches):
        n=item['mesh_face_count']
        state=item['state']
        if state=='searched':
            require(len(searched[camera])<feedback['owner_limit'] and faces+n<=feedback['face_limit'],
                    'adjacency_search_exceeds_true_owner_or_face_capacity')
            searched[camera].add(oid)
            faces+=n
        elif state=='owner_limit':
            require(len(searched[camera])==feedback['owner_limit'],'false_owner_cap_fallback')
        else:
            require(state=='face_limit' and len(searched[camera])<feedback['owner_limit']
                    and faces+n>feedback['face_limit'],'false_face_cap_fallback')
    require(faces==feedback['faces_checked'],'aggregate_actual_adjacency_face_scanning_mismatched')
    return [{'camera':name,'original_object_index':oid,**item} for _,_,name,oid,item in sorted(searches)]


def verify_batches(label,feedback,local,capture,source,work):
    caps={'batch_limit':8,'owner_limit':4,'face_limit':128,'scanline_limit':8192,'span_check_limit':8192,'proof_limit':192}
    require(all(feedback[k]==v for k,v in caps.items()),'iterative_primitive_work_bound_changed')
    states={}
    display=thin.side_map(capture)
    for name,trace in feedback['candidates'].items():
        row=local['candidates'][name]
        pose=row['pose']
        shape=pixel.support(source['source_corners'],source['sections'],pose)
        legal=front.intervals(shape,pixel,pose['size_px'])-set(pixel.uniform_positions(pose))
        require(len(legal)==row['eligible_pixel_centres'],'partial_source_to_actual_camera_lattice_changed')
        states[name]={'available':legal,'shape':shape,'hits':0,'samples':0,'sources':0,'seeds':0,
                      'excluded':0,'observed':set(),'proposed':{}}
    total=0
    met=defaultdict(int)
    reports=[]
    for ordinal,event in enumerate(feedback['batches']):
        name,phase=(event[k] for k in ('candidate','phase'))
        state=states[name]
        owner=feedback['candidates'][name]
        row=local['candidates'][name]
        count=batch_cursor(event,'sample_range',len(row['samples']),state['samples'])
        source_end=batch_cursor(event,'source_range',len(owner['sources']),state['sources'])
        seed_end=batch_cursor(event,'seed_range',len(owner['seed_samples']),state['seeds'])
        sampled=row['samples'][state['samples']:count]
        addresses=front.addresses(sampled)
        require(event['batch_index']==ordinal and phase in ('scout','feedback','ordinary_remainder')
                and 1<=len(sampled)==len(set(addresses))<=8 and set(addresses)<=state['available']
                and event['available_before']==len(state['available'])
                and (phase=='feedback')==bool(state['excluded'])
                and event['reserved_samples'] in (0,16)
                and all(type(event[k]) is int and event[k]>=0 for k in ('prepare_ns','probe_ns')),
                'batch_did_not_query_at_most_eight_unique_legal_current_camera_centres')
        state['available'].difference_update(addresses)
        require(event['available_after_samples']==len(state['available']),'tested_current_centres_not_removed_from_next_batch')
        found=sum(x['target_hit'] for x in sampled)
        state['hits']+=found
        total+=len(sampled)
        require(event['hits_in_batch']==found and event['candidate_hits']==state['hits']
                and event['total_samples']==total and total+event['reserved_samples']<=64,
                'batch_mixed_camera_hit_count_or_shared_64_budget')
        require(not (state['hits']>=16 and ordinal+1!=len(feedback['batches'])),
                'probed_after_same_camera_proven_threshold')
        met[phase]+=len(sampled)
        for seed in owner['seed_samples'][state['seeds']:seed_end]:
            i=seed['sample_index']
            require(seed['batch_index']==ordinal and type(i) is int and 0<=i<count,
                    'foreground_update_proven_by_a_future_sample')
            actual=row['samples'][i]
            pair=(seed['object_index'],seed['source_triangle_index'])
            require(pair not in state['observed'] and display[capture['meshes'][pair[0]]['object_id']]
                    and not actual['target_hit'] and pair==(actual['owner_object_index'],actual['owner_source_triangle_index'])
                    and all(seed[k]==actual[k] for k in ('row','column','depth_m')),
                    'new_foreground_seed_does_not_match_earlier_actual_first_source_and_depth')
            state['observed'].add(pair)
        removed=set()
        proved=[]
        for entry in owner['sources'][state['sources']:source_end]:
            require(entry['batch_index']==ordinal,'excluded_geometry_from_wrong_feedback_batch')
            proof,cut=check_proof(entry,state,row['pose'],capture,source,display)
            require(not removed & cut,'same_unused_cell_excluded_more_than_once')
            state['available'].difference_update(cut)
            removed.update(cut)
            proved.append(proof)
        state['excluded']+=len(removed)
        require(event['available_after_update']==len(state['available']) and event['excluded_centres']==len(removed),
                'actual_recovered_region_and_exclusion_ledger_disagree')
        state.update(samples=count,seeds=seed_end,sources=source_end)
        reports.append({'batch':event,'proofs':proved})
    for name,trace in feedback['candidates'].items():
        state=states[name]
        row=local['candidates'][name]
        require(state['samples']==len(row['samples']) and state['hits']==row['hits']
                and state['sources']==len(trace['sources']) and state['seeds']==len(trace['seed_samples'])
                and state['excluded']==trace['excluded_centres']
                and (trace['surviving_centres']==len(state['available']) if state['samples'] else trace['surviving_centres'] is None),
                'per_camera_final_mask_samples_and_source_intervals_drift')
    evidence=[q for r in reports for q in r['proofs']]
    require(sum(state['samples'] for state in states.values())==total==local['samples_checked']<=64
            and all(feedback[k+'_samples']==met[k] for k in ('scout','feedback','ordinary_remainder'))
            and feedback['proofs_checked']==len(evidence)<=caps['proof_limit']
            and feedback['certified_faces']==sum(q['state']=='strictly_foreground' for q in evidence)
            and 0<=feedback['scanlines_checked']<=caps['scanline_limit']
            and 0<=feedback['span_checks']==work['focus_foreground_feedback_span_checks']<=caps['span_check_limit']
            and feedback['faces_checked']==work['focus_foreground_feedback_faces']
            and feedback['feedback_samples']==work['focus_foreground_feedback_samples']
            and all(feedback[n]==sum(r['batch'][n] for r in reports) for n in ('prepare_ns','probe_ns'))
            and feedback['prepare_ns']+feedback['probe_ns']<=feedback['elapsed_ns'],
            'new_multi_camera_foreground_work_not_totally_accounted')
    searches=check_adjacency_budget(feedback,capture)
    cap={'face_limit':'face_limit','owner_limit':'owner_limit'}.get(label)
    return {'state':feedback['state'],'batches':reports,'by_phase_samples':dict(met),'actual_total_samples':total,
            'actual_faces_checked':feedback['faces_checked'],'actual_proofs_checked':feedback['proofs_checked'],
            'actual_certified_faces':feedback['certified_faces'],'proved_source_adjacency':searches,
            'observed_intended_limit':None if not cap else any(x['state']==cap for x in searches)}


def public_wire(scope,corpus,source_sha):
    index=scope/'wire/INDEX.jsonl'
    ledger=[json.loads(line) for line in index.read_bytes().splitlines()]
    require(tuple(row['label'] for row in ledger)==('INITIALIZE','DIRECTORY',*ORDER),'actual_closed_public_wire_count_or_order')
    pairs=[]
    cursor=0
    for i,row in enumerate(ledger,1):
        d=scope/'wire'/f'{i:03d}'
        tx,rx=(pin(d/n) for n in ('TX.bin','RX.bin'))
        require(tx==row['tx'] and rx==row['rx'] and row['success']
                and cursor<=row['sent_ns']<=row['received_ns'] and row['id']==i,'actual_public_transport_range_changed')
        t,r=(read(k['path']) for k in (tx,rx))
        require(t['id']==r['id']==i and t['jsonrpc']==r['jsonrpc']=='2.0','actual_public_mcp_correspondence_changed')
        cursor=row['received_ns']
        pairs.append((t,r,cursor-row['sent_ns']))
    require(pairs[0][0]['method']=='initialize' and pairs[1][0]['method']=='tools/list','expected_actual_public_init_and_directory')
    meta=pairs[0][1]['result']['_meta']['human_eye']
    tools=pairs[1][1]['result']['tools']
    require(meta['source_kind']=='installed_distribution' and meta['source_sha256']==source_sha
            and sum(row['name']=='human_eye_scene_observe' for row in tools)==1,
            'loaded_public_install_or_catalog_does_not_match_registration')
    require(all(row['arguments']==t['params']['arguments'] for row,(t,r,ns) in zip(corpus,pairs[2:],strict=True)),
            'actual_public_formal_request_received_geometry_or_view_hint')
    return pin(index),old.fingerprint(tools),pairs[2:]


def native_packets(scope):
    path=scope/'worker_wire'
    index=read(path/'INDEX.json')
    packet={}
    for side in ('TX','RX'):
        raw=(path/(side+'.bin')).read_bytes()
        cursor=0
        for span in (r for r in index['raw_event_spans'] if r['direction']==side):
            require(span['offset']==cursor and span['started_ns']<=span['ended_ns'],'raw_actual_native_span_gap')
            cursor+=span['bytes']
        require(cursor==len(raw),'raw_native_capture_bytes_not_all_in_actual_spans')
        rows=[]
        offset=0
        for row in index['lines'][side]:
            blob=raw[offset:offset+row['bytes']]
            require(row['offset']==offset and row['terminated'] and len(blob)==row['bytes']
                    and blob.endswith(b'\n') and old.hash_bytes(blob)==row['sha256'],
                    'exact_actual_native_line_missing_or_different')
            offset+=len(blob)
            if row['kind']=='non_rpc':
                require(side=='RX' and not blob.startswith(b'HUMAN_EYE_RPC:'),'unclassified_native_rpc')
                continue
            if side=='RX':
                require(blob.startswith(b'HUMAN_EYE_RPC:'),'unexpected_original_native_rpc_prefix')
                blob=blob.removeprefix(b'HUMAN_EYE_RPC:')
            message=json.loads(blob)
            require(message['id']==row['id']==len(rows)+1,'out_of_order_actual_scope_or_capture_native_command')
            rows.append(message)
        require(offset==len(raw),'actual_native_ledger_missing_line')
        packet[side]=rows
    return packet,{n:pin(path/n) for n in ('INDEX.json','TX.bin','RX.bin')}


def decoded_capture(delta,stored,expected):
    require(delta['schema']=='human-eye-scene-delta-v1','wrong_live_native_capture_encoding')
    out=delta['capture']
    require({k:v for k,v in out.items() if k!='meshes'}=={k:v for k,v in expected.items() if k!='meshes'},
            'raw_native_scope_display_epoch_or_camera_differs_from_current_retained_capture')
    for mesh in delta['resources']:
        stored[(mesh['id'],mesh['revision'])]=mesh
    require(len(out['meshes'])==len(expected['meshes']),'raw_native_scope_object_count_changed')
    for metadata,target in zip(out['meshes'],expected['meshes'],strict=True):
        ref=metadata['_scene_resource']
        item=stored[(ref['id'],ref['revision'])]
        require(ref['id'] in delta['live_resources'] and ref['scale']==1
                and {k:v for k,v in metadata.items() if k!='_scene_resource'}==
                {k:v for k,v in target.items() if k not in ('vertices','faces','edges')},
                'native_resource_host_instance_or_source_row_metadata_mismatch')
        m=[tuple(map(F,r)) for r in ref['matrix'][:3]]
        vertices=[[float(sum(x*y for x,y in zip(r,[*old.rational_point(p),1],strict=True)))
                   for r in m] for p in item['vertices_local']]
        require(vertices==target['vertices'] and item['faces']==target['faces']
                and item['edges']==target.get('edges',item['edges']),
                'native_wire_cannot_reconstruct_current_scoped_ordered_real_vertices_and_faces')
    return {'resources':len(delta['resources']),'scene_revision':out['revision'],
            'scoped_mesh_count':len(out['meshes'])}


def source_contents(capture):
    """Ignore per-process scene revision, but retain ordered objects and real display/camera geometry."""
    return {k:v for k,v in capture.items() if k not in ('capture_state','revision')}


def verify_scoped_native(root,scope,ready,initial,post,corpus):
    packet,raw=native_packets(scope)
    tx,rx=(packet[k] for k in ('TX','RX'))
    require(len(tx)==len(rx) and all('error' not in row for row in rx)
            and tx[0]['command']=='capabilities' and tx[-1]['command']=='shutdown'
            and rx[0]['result']['connection']=='owned_headless_process' and rx[0]['result']['process_id']==ready['pid']
            and rx[-1]['result']['closed'] is True,'did_not_observe_actual_owned_native_capabilities_or_eof')
    layer_file=pin(root/'preflight/fixture/SCENE_LAYERS.json')
    layers=read(layer_file['path'])
    proof_file=pin(scope/'SCOPES.json')
    proof=read(proof_file['path'])
    require(set(layers)==set(PRIMARY) and [r['scenario'] for r in proof['scenarios']]==list(PRIMARY)
            and proof['actual_switch_count']==len(PRIMARY)
            and proof['same_scope_comparison_ignores']==['capture_state','revision']
            and proof['restore_same_geometry_identities_display'],
            'native_scope_sequence_or_before_and_after_comparison_policy_changed')
    stored={}
    verified=[]
    switches=[]
    next_id=2
    previous_end=0
    captures={}

    def stock_capture(expected,role):
        nonlocal next_id
        index=next_id-1
        require(tx[index]['command']=='capture','wrong_native_role_in_actual_closed_stock_capture_sequence/'+role)
        verified.append({'command_id':next_id,'role':role,
                         **decoded_capture(rx[index]['result'],stored,expected)})
        next_id+=1

    def read_capture(meta,path,scenario,role):
        nonlocal previous_end
        expected=read(path)
        require(meta['path']==pin(path) and meta['command_id']==next_id
                and previous_end<=meta['started_ns']<=meta['closed_ns']
                and meta['capture_state']==expected['capture_state'] and meta['revision']==expected['revision']
                and meta['display']==expected['display_snapshot']['view_layer']
                and meta['display']['name']==layers[scenario][1],
                'scope_capture_receipt_not_actual_current_before_after_or_native_display/'+scenario+'/'+role)
        previous_end=meta['closed_ns']
        stock_capture(expected,scenario+'/'+role)
        return expected

    def switch(file,previous,current):
        nonlocal next_id,previous_end
        item=read(file)
        raw_request=tx[next_id-1]
        reply=rx[next_id-1]['result']
        require(item['command_id']==next_id and raw_request['command']=='harness_select_fixture_scope'
                and raw_request['params']=={'scenario':current}
                and item['held_native_receipt']==reply and reply['scenario']==current
                and reply['before']==layers[previous] and reply['after']==layers[current]
                and reply['native_pid']==ready['pid']
                and previous_end<=item['sent_ns']<=reply['started_ns']<=reply['closed_ns']<=item['received_ns'],
                'harness_scope_switch_changed_task_or_not_same_actual_blender_process')
        previous_end=item['received_ns']
        switches.append({'command_id':next_id,'before':previous,'after':current,
                         'actual_roundtrip_ns':item['received_ns']-item['sent_ns'],
                         'actual_blender_switch_ns':reply['closed_ns']-reply['started_ns'],'receipt':pin(file)})
        next_id+=1

    active='a12'
    for label,scope_proof in zip(PRIMARY,proof['scenarios'],strict=True):
        d=scope/'scenarios'/label
        require(read(d/'BRACKET.json')==scope_proof and scope_proof['same_geometry_identities_display'],
                'native_before_after_bracket_not_retained_or_changed')
        if label!=active:
            switch(d/'SWITCH.json',active,label)
        active=label
        before=read_capture(scope_proof['before'],d/'before.json',label,'before')
        captures[label]=before
        if label=='a12':
            require(before==initial,'actual_default_initial_not_same_native_observation_scope')
        for request in [row['label'] for row in corpus if case_key(row['label'])==label]:
            clock=read(scope/'cases'/request/'WORK.json')
            require(previous_end<=clock['service_started_ns']<=clock['service_returned_ns']
                    and clock['completion_error'] is None,
                    'native_scope_work_was_dispatched_before_its_actual_capture_bracket')
            stock_capture(before,request+'/public_service_host_read')
            previous_end=clock['service_returned_ns']
        after=read_capture(scope_proof['after'],d/'after.json',label,'after')
        require(source_contents(before)==source_contents(after),'actual_current_native_scenario_edited_inside_scope/'+label)
    switch(scope/'RESTORE.json',active,'a12')
    restored=read_capture(proof['restore'],scope/'scenarios/a12/restore.json','a12','restore')
    require(restored==post and source_contents(initial)==source_contents(post)
            and next_id==len(tx) and len(switches)==6 and len(verified)==21,
            'native_actual_stock_reads_switch_count_default_restore_or_shutdown_at_wrong_boundary')
    return captures,{'transport':'owned Blender subprocess stdin/stdout','native_request_response_pairs':len(tx),
                     'scoped_actual_stock_capture_pairs':verified,'typed_private_native_switches':switches,
                     'raw':raw,'scopes':proof_file,'fixture_scope_names':layer_file,'normal_shutdown_ack':True}


def arm_audit(root,arm,fixture,truth,corpus,native,archived):
    scope=root/'slots'/arm
    freeze_path=root/'preflight'/('FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json')
    gate=read(freeze_path)
    task=read(scope/'REGISTERED.json')
    require(task['arm']==arm and task['freeze']==pin(freeze_path),'unregistered_formal_sole_native_slot')
    receipt=gate['baseline_installation' if arm=='A' else 'candidate_installation']
    installation=read(receipt['path'])
    require(pin(receipt['path'])==receipt,'frozen_actual_install_custody_changed')
    runtime=installation['source_sha256']
    if arm=='A':
        require(runtime==A_RUNTIME and installation['candidate_commit']==A_COMMIT and installation['wheel']['sha256']==A_WHEEL,
                'wrong_original_runtime_or_candidate')
    else:
        require(read(installation['build']['path'])['parent_commit']==A_COMMIT,'changed_actual_direct_candidate_lineage')
    ready,closed,result=(read(scope/n) for n in ('ready.json','closed.json','RESULT.json'))
    ip,pp=(pin(scope/n) for n in ('initial_capture.json','post_capture.json'))
    initial,post=(read(k['path']) for k in (ip,pp))
    require(result['arm']==arm and result['passed'] and result['worker_exit']==0 and result['closed']==closed
            and result['model_consumers']==0 and result['confirmed_wire_exchanges']==len(corpus)+2
            and ready['pid']==closed['pid'] and closed['native_spawned'] and closed['blender_exit']==0
            and closed['same_before_after_capture'] and closed['fixture_sha256_before']==closed['fixture_sha256_after']
            ==ready['fixture']['sha256']==fixture['blend']['sha256'] and pin(ready['fixture']['path'])==ready['fixture']
            and closed['post_capture']==pp and ready['initial_capture']==ip and not closed['failure']
            and ready['source']['source_sha256']==runtime
            and ready['source']['source_files']==installation['source_manifest']
            and closed['scopes']==pin(scope/'SCOPES.json'),
            'native_solo_runtime_not_actually_closed_or_original_asset_and_installation_shifted')
    captures,native_wire=verify_scoped_native(root,scope,ready,initial,post,corpus)
    wire,catalog,trace=public_wire(scope,corpus,runtime)
    proof={}
    for label in PRIMARY:
        proof.update(live_source(captures[label],native['scenarios'][label],truth,archived,label))
    cases={}
    for row,(tx,rx,rtt) in zip(corpus,trace,strict=True):
        label=row['label']
        key=case_key(label)
        directory=scope/'cases'/label
        capture=captures[key]
        producer,work,frames=(read(directory/name) for name in ('PRODUCER.json','WORK.json','FRAMES.json'))
        monitor=work['raster_calls']
        result_case=grade_case_entry(arm,label,scope,tx,rx,producer,capture,rtt,truth,proof,cases,len(monitor))
        oid,_=old.named(capture,truth['cases'][key]['target'])
        winner,=truth['cases'][key]['expected_source_triangle_indices']
        offsets=list(itertools.accumulate((len(mesh['faces']) for mesh in capture['meshes']),initial=0))
        require(work['label']==label and len(frames)==len(monitor)==result_case['actual_rasters']<=2,
                'physical_construction_not_bound_to_same_observation_and_source/'+label)
        for i,(event,frame) in enumerate(zip(monitor,frames,strict=True)):
            compared=result_case['constructed_frames'][i]
            require(event['completed'] and work['service_started_ns']<=frame['started_ns']<=event['started_ns']
                    <=event['closed_ns']<=frame['completed_ns']<=work['service_returned_ns']
                    and frame['frame']==producer['constructed_frames'][i] and frame['object_index']==oid
                    and frame['source_triangle_indices']==[winner] and frame['face_patch_offsets']==offsets
                    and frame['sample']['selected_surface_pixels']==frame['sample']['primary_surface_pixels']==compared['winning_source_pixels']
                    and frame['png']==compared['PNG'] and frame['npz']==compared['NPZ'],
                    'actual_current_scoped_raster_not_same_original_png_or_native_owner_source/'+label)
        cases[label]=result_case
    require(sum(row['actual_rasters'] for row in cases.values())==RASTERS,'actual_scoped_formal_raster_denominator_changed')
    return {'passed':True,'arm':arm,'cases':cases,'truth':loc.describe_geometry(proof),'runtime_source_sha256':runtime,
            'product_commit':installation['candidate_commit'],'wire':wire,'tool_directory_sha256':catalog,
            'ready':pin(scope/'ready.json'),'closed':pin(scope/'closed.json'),'output':pin(scope/'RESULT.json'),
            'native_worker_wire':native_wire,'formal_Blender':1,'model_calls':0}


def offline(root,arms):
    fixture,truth,corpus,native,archived=inputs(root)
    guide=pin(root/'preflight/iterative_calibration/CAPTURE.json')
    directory=root/'preflight'/SOFTWARE_FOLDER
    report={}
    for arm in arms:
        d=directory/arm
        all_captures=read(d/'CAPTURE.json')
        bound=pin(d/'CAPTURE.json')
        require(bound['sha256']==guide['sha256'] and set(all_captures['scenarios'])==set(PRIMARY)
                and all_captures['default_scenario']=='a12','closed_software_current_source_suite_not_bound')
        receipt,closed=(read(d/n) for n in ('RESULT.json','CHILD_CLOSE.json'))
        scopes=[case_key(label) for label in ORDER]
        require(receipt['closed_process_exit']==receipt['formal_Blender']==receipt['model_calls']==0
                and closed['passed'] and closed['source_host_closed'] and receipt['source_host_closed']
                and closed['host_reads']==receipt['host_reads']==len(ORDER)
                and closed['expected_scenarios']==closed['actual_read_scenarios']==scopes
                and receipt['expected_scenarios']==receipt['actual_read_scenarios']==scopes
                and tuple(q['label'] for q in closed['events'])==ORDER
                and all(all(receipt['cases'][q['label']][k]==v for k,v in q.items()) for q in closed['events'])
                and receipt['public_envelopes']==len(ORDER)+2 and receipt['capture_sha256']==bound['sha256'],
                'software_actual_close_read_scope_sequence_or_wire_inventory_mismatch')
        startup=d/'STARTUP'
        initial,advertise=(read(startup/k) for k in ('initialize_RX.bin','tools_list_RX.bin'))
        for key,method,res in (('initialize','initialize',initial),('tools_list','tools/list',advertise)):
            tx=read(startup/(key+'_TX.bin'))
            require(tx['method']==method and tx['id']==res['id'],'actual_closed_public_software_header_disagree')
        ident=initial['result']['_meta']['human_eye']
        require(arm=='B' or ident['source_kind']=='installed_distribution' and ident['source_sha256']==A_RUNTIME,
                'wrong_actual_closed_software_A_installation')
        cases,originals,proof={},{},{}
        for label in PRIMARY:
            proof.update(live_source(all_captures['scenarios'][label],native['scenarios'][label],truth,archived,label))
        for row in corpus:
            label=row['label']
            q=d/label
            meta=receipt['cases'][label]
            name=case_key(label)
            original=all_captures['scenarios'][name]
            packet=read(q/'CAPTURE.json')
            t,r,p=(read(q/f) for f in ('TX.bin','RX.bin','PRODUCER.json'))
            require(packet==original and meta['source_scenario']==name and meta['source_reads']==[name]
                    and meta['source_sha256']==pin(q/'CAPTURE.json')['sha256']
                    and t['params']['arguments']==row['arguments'],'public_software_feed_not_same_frozen_case_capture')
            cases[label]=grade_case_entry(arm,label,d,t,r,p,packet,meta['elapsed_ns'],truth,proof,cases,meta['actual_rasters'])
            if meta['actual_rasters']:
                require([x['view'] for x in meta['raster_events']]==[f['view'] for f in cases[label]['constructed_frames']],
                        'actual_closed_software_raster_not_bound_to_producer')
            originals[label]={n:pin(q/n) for n in ('TX.bin','RX.bin','PRODUCER.json','CAPTURE.json')}
            require(originals[label]['TX.bin']['bytes']==meta['request_bytes']
                    and originals[label]['RX.bin']['bytes']==meta['response_bytes'],'software_raw_public_byte_inventory')
        count=sum(x['actual_rasters'] for x in cases.values())
        require(count==RASTERS,'current_closed_software_raster_count_changed')
        report[arm]={'closed_software_receipt':pin(d/'RESULT.json'),'current_captured_scope_set':bound,
                     'raw_case_evidence':originals,'formal_case_results':cases,'actual_software_runtime':ident,
                     'tool_directory_sha256':old.fingerprint(advertise['result']['tools'])}
    if arms=='AB':
        loc.compare({**report['A'],'cases':report['A']['formal_case_results']},
                    {**report['B'],'cases':report['B']['formal_case_results']})
    return {'passed':True,'scope':'closed actual public stdio with exact per-case captures, not live Blender',
            'fixture':fixture,'arms':report,'offline_actual_rasters':RASTERS*len(arms),'formal_Blender':0,'models':0,
            'audit_script':pin(__file__),'oracle':pin(oracle.__file__),'prior_grade':pin(prev.__file__)}


def checked_software(root,gate,arms):
    receipt=pin(root/'preflight'/('OFFLINE_FULL_CASE_QUALIFICATION_'+arms+'.json'))
    result=read(receipt['path'])
    require(receipt==gate['software_qualification'] and receipt in gate['inputs'] and result['passed']
            and result['audit_script']==pin(__file__) and result['oracle']==pin(oracle.__file__)
            and set(result['arms'])==set(arms) and result['offline_actual_rasters']==RASTERS*len(arms)
            and result['formal_Blender']==result['models']==0,
            'not_frozen_real_independently_qualified_scope_scorer_for_native_slot')
    return receipt


def checked_candidate_controls(root,gate,source):
    for name in ('deadline_control','regression','software_qualification'):
        require(pin(gate[name]['path'])==gate[name],'frozen_actual_control_changed/'+name)
    q=checked_software(root,gate,'AB')
    d=read(gate['deadline_control']['path'])
    require(d['passed'] and d['identity']==source and d['zero_blender'] and d['zero_models']
            and d['real_process_exit']==0 and d['expiry']['budget_stage']=='focus_before_iterative_feedback_batch'
            and d['capture_generation_increased']
            and d['frames_by_id']=={'expires_after_scene':['SCENE'],'recovered':['FOCUS'],'same_request':[],
                   'next_generation':['SCENE','FOCUS'],'next_generation_warm':[]},
            'actual_qualified_expiry_and_recovery_no_longer_match_candidate')
    c=read(gate['regression']['path'])
    require(c['passed'] and c['runtime_source_sha256']==source and c['zero_Blender'] and c['zero_models']
            and len(c['cases'])==30 and c['raster_count']==60,
            'wrong_installed_public_regression_actual_case_denominator')
    require(all(row['worker_exit']==0 and row['actual_rasters']==2 and row['qualified']==(row['pixels']>=16)
                and (row['visible_truth'] or not row['qualified']) for row in c['cases'].values())
            and c['previous_success_retained']==sum(r['prior_pixels']>=16 and r['qualified'] for r in c['cases'].values())
            and c['previous_success_total']==sum(r['prior_pixels']>=16 for r in c['cases'].values()),
            'actual_previous_visibility_bound_failures_or_baseline_denominator_omitted')
    return {'closed_case_software_reference':q,'locked_deadline_and_epoch_control':gate['deadline_control'],
            'actual_regression_30_cases_and_60_frames':gate['regression'],
            'regression_missing_previous_success':sorted(k for k,r in c['cases'].items() if r['prior_pixels']>=16 and not r['qualified'])}


def run(root,phase):
    fixture,truth,corpus,native,archive=inputs(root)
    initial=pin(root/'preflight/FROZEN_BASELINE.json')
    baseline=read(initial['path'])
    limits={'actual_rasters_per_request':2,'minimum_target_pixels':16,'formal_Blender':2,'model_calls':0}
    calibration=pin(root/'preflight/GRADER_CALIBRATION_FINAL.json')
    require(baseline['fixture']==fixture and baseline['limits']==limits and baseline['batch']==BATCH
            and all(p in baseline['inputs'] for p in (pin(__file__),pin(oracle.__file__),calibration))
            and read(calibration['path'])['passed'],'actual_native_fixture_scope_rubric_or_guide_not_frozen')
    checked_software(root,baseline,'A')
    if phase=='A':
        result=arm_audit(root,'A',fixture,truth,corpus,native,archive)
        result['baseline_no_qualified_pose']={k:[f['winning_source_pixels'] for f in result['cases'][k]['constructed_frames']]
                                             for k in CHANNEL}
    else:
        gate=read(root/'preflight/FROZEN_CANDIDATE.json')
        require(gate['baseline_freeze']==initial and gate['fixture']==fixture and gate['limits']==limits,
                'candidate_scope_did_not_continue_original_frozen_same_tasks')
        a_pin=gate['baseline_audit']
        a=read(a_pin['path'])
        require(pin(a_pin['path'])==a_pin and a['passed'] and a['arm']=='A' and a['audit_script']==pin(__file__)
                and a['oracle']==pin(oracle.__file__) and a['fixture']==fixture
                and all(pin(a[k]['path'])==a[k] for k in ('wire','closed','output')),
                'earlier_actual_native_baseline_scope_or_packet_changed')
        b=arm_audit(root,'B',fixture,truth,corpus,native,archive)
        result={'passed':True,'arms':{'A':a,'B':b},'cross_arm':loc.compare(a,b),
                'formal_Blender':2,'model_calls':0,'offline_controls':checked_candidate_controls(root,gate,b['runtime_source_sha256']),
                'principal_crossing_case_recovered':b['cases']['a12']['first_valid_frame']==2,
                'complexity_limits_actual_recoveries':sum(b['cases'][k]['first_valid_frame']==2 for k in ('face_limit','owner_limit'))}
    result.update(fixture=fixture,audit_script=pin(__file__),oracle=pin(oracle.__file__),frozen_calibration=calibration,
                  prior_grader=pin(prev.__file__),prior_foreground_oracle=pin(front.__file__),expected_rasters_per_arm=RASTERS)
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
    except (KeyError,TypeError,ValueError,OSError,StopIteration,IndexError,NameError) as error:
        result={'passed':False,'phase':args.phase,'error':f'{type(error).__name__}: {error}'}
    with args.output.open('x',encoding='utf-8',newline='\n') as out:
        json.dump(result,out,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)
        out.write('\n')
    print(json.dumps(pin(args.output)))
    if not result['passed']:
        print(result['error'])
        raise SystemExit(1)


if __name__=='__main__':
    main()
