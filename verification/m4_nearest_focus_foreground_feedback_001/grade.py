"""Independent grader for same-camera foreground feedback and native observation custody."""

import argparse
from collections import Counter
from fractions import Fraction as F
import importlib.util
import itertools
import json
from pathlib import Path

import numpy as np

BATCH='M4-NEAREST-FOCUS-FOREGROUND-FEEDBACK-001'
PLAN='b3bb2820da6eb64222d17e8237665c14ae134b58843a4af763838c4e4d03dbb3'
PREVIOUS='M4-NEAREST-FOCUS-LOCALIZED-PROBES-001'
PREVIOUS_GRADE='0adc8e7cd54230f9d938f3727a5d9d0b0dd3ec3fd85193f37fdd5d86e2335f68'
PREVIOUS_ORACLE='d04cd5508f8e6e14ae4be4d1aa9485189ba2e8cb9d6312a38d167665049911bb'
A_COMMIT='fd94d4dc312badf09c7b22e8221f04365292df63'
A_RUNTIME='2f80ba2cf70ce99f8848b47da50e9ea270247e7e1d084bdc0f85f68d6157341a'
A_WHEEL='176cf0501fde3f8723a3b471507f98a5144a603f4662de514cfb39f843c9d222'
CHANNEL=('s82','s83','s84','s81')
POSITIVE=CHANNEL[:3]
NEGATIVE=('s81',)
PRIMARY=(*CHANNEL,'VISIBLE','SEALED')
ORDER=('s82','s82_WARM','s82_NO_IMAGE',*PRIMARY[1:])
SCREEN_GUIDE_COUNTS={'s81':15,'s82':16,'s83':20,'s84':18}
SOURCE={
    's81':'70c31d2abd5df69c06568facecaf3ad982d74a998c58c2fc97c4ccb1b4c8bcd6',
    's82':'30acdcf41a02340794da605b17aa96fc911d6d06c07132bdfa405b194f0a14c5',
    's83':'b945dc8e1cc892ea748cffebee6d0beb4010e8f6c9aa945a30f0bf883ef21d56',
    's84':'1f0009de8b458f8ff9ac31ec8028477fa1e79ad26573f87fd8374b43156c28de',
}
OLD_TRUTH='b669eb4349ff5dd7eb6da73268a00147541a7c69e6917f6aba2ac52ae3679502'
OLD_PROBES='1b659e7aa20955c404e462d45ccef5c4f0bfb08e38d80c71db50b7775b8723dd'
RASTERS=11
PRODUCER_FOLDER='foreground_feedback_product_controls/owned_call_replay'
TOL=2e-12


def module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def bind(root):
    global loc, base, old, thin, pixel, oracle, read, require, pin, original_frame
    previous=root.parent/PREVIOUS
    predecessor=previous/'postflight/frozen_sources/verification/m4_nearest_focus_localized_probes_001/grade.py'
    loc=module(predecessor,'sealed_localized_grade')
    loc.bind(previous)
    base,old,thin,pixel=loc.prior,loc.old,loc.thin,loc.pixel
    pin,read,require=loc.pin,loc.read,loc.require
    require(pin(predecessor)['sha256']==PREVIOUS_GRADE and pin(pixel.__file__)['sha256']==PREVIOUS_ORACLE,
            'previous_frozen_localized_grader_or_exact_projection_changed')
    oracle=module(Path(__file__).with_name('feedback_oracle.py'),'independent_exact_foreground')
    loc.CHANNEL,loc.PRIMARY,loc.NEGATIVE,loc.ORDER=CHANNEL,PRIMARY,NEGATIVE,ORDER
    loc.BATCH,loc.RUNTIME,loc.RASTERS,loc.PRODUCER_FOLDER=BATCH,A_RUNTIME,RASTERS,PRODUCER_FOLDER
    loc.AREA={label:F(49,1024) for label in CHANNEL}
    loc.RINGS=dict.fromkeys(CHANNEL,17)
    loc.load_inputs,loc.live_source,loc.grade_case_entry=load_inputs,live_source,grade_case_entry
    base.BATCH,base.A_COMMIT,base.A_RUNTIME,base.A_WHEEL=BATCH,A_COMMIT,A_RUNTIME,A_WHEEL
    base.ORDER,base.NEGATIVE,base.CORE=ORDER,NEGATIVE,()
    base.live_truth,base.describe_geometry=live_source,loc.describe_geometry
    base.grade_case_entry=grade_case_entry
    original_frame=old.audit_frame
    old.audit_frame=exact_anchor_frame


def exact_anchor_frame(scope,frame,capture,producer,selected,winner,anchor=None):
    checked=original_frame(scope,frame,capture,producer,selected,winner,None)
    if anchor is None:
        return checked
    y,x,rid=(anchor[k] for k in ('row','column','source_triangle_index'))
    w,h=frame['pose']['size_px']
    require(type(y) is type(x) is int and 0<=x<w and 0<=y<h and rid==winner,
            'public_anchor_coordinates_or_original_source_changed')
    original=pixel.triangles(capture,frame['pose'],thin.side_map(capture))
    nearest,tied=pixel.nearest(pixel.pixel_center(y,x),original)
    require(nearest is not None and {h[1:3] for h in tied}=={(selected,winner)},
            'no_exact_unique_winning_source_for_delivered_anchor')
    loc.match_pixels(checked,[{'row':y,'column':x,'owner_object_index':selected,
                               'owner_source_triangle_index':winner,'depth_m':float(nearest[0])}])
    return checked


def archived(root):
    previous=root.parent/PREVIOUS/'review/admin/threshold'
    controls={label:pin(previous/'holdout_inputs'/f'{label}.json') for label in CHANNEL}
    require(all(controls[k]['sha256']==v for k,v in SOURCE.items())
            and pin(previous/'TRUTH.json')['sha256']==OLD_TRUTH
            and pin(previous/'B_PROBE_VERIFICATION.json')['sha256']==OLD_PROBES,
            'previous_independently_sealed_threshold_input_or_source_geometry_changed')
    return {label:{'pin':receipt,'original':read(receipt['path'])} for label,receipt in controls.items()}


def load_inputs(root):
    folder=root/'preflight/fixture'
    fixture={key:pin(folder/name) for key,name in (
             ('blend','main.blend'),('truth','TRUTH.json'),('requests','REQUESTS.json'),
             ('source','CURRENT_SOURCE.json'),('asset_binding','ASSET_BINDING.json'))}
    truth,corpus,native=(read(fixture[k]['path']) for k in ('truth','requests','source'))
    require(root.name==BATCH and pin(root/'preflight/ADMIN_PLAN.md')['sha256']==PLAN
            and fixture['blend']['sha256']==truth['asset_sha256']
            and tuple(c['label'] for c in corpus)==ORDER,'specific_frozen_admin_plan_requests_or_asset_changed')
    return fixture,truth,corpus,native,archived(root)


def live_source(capture,native,truth,retained):
    require(capture['unit']=='m' and capture['coordinate_frame']=='world' and capture['source']=='blender'
            and capture['host_identity']['capture_scope']=='complete_scene_meshes' and native['scale_length']==1,
            'not_current_full_native_evaluated_display')
    displayed=thin.side_map(capture)
    actual={r['name']:r for r in native['objects']}
    require(set(actual)=={m['name'] for m in capture['meshes']},'actual_fixture_objects_drift')
    for name,row in actual.items():
        _,mesh=old.named(capture,name)
        require(mesh['vertices']==row['evaluated']['vertices_world'] and mesh['faces']==row['evaluated']['triangles']
                and displayed[mesh['object_id']]==row['visible'],'closed_native_world_rows_or_display_changed/'+name)
    cases={}
    for label in PRIMARY:
        case=truth['cases'][label]
        _,target=old.named(capture,case['target'])
        _,reference=old.named(capture,case['reference'])
        winner,=case['expected_source_triangle_indices']
        axis,sign=base.normal_axis(old.source_triangle(target,winner))
        gap=base.exact_gap(target,reference,winner)
        require(winner==0 and gap==F(1,16)==F(case['distance_exact_m'])**2,
                'previous_exact_world_pair_or_source_changed/'+label)
        item={'normal_axis':axis,'normal_sign':sign,'gap_squared_m2':str(gap)}
        if label in CHANNEL:
            source=retained[label]['original']['capture']
            prior_display=thin.side_map(source)
            shift=old.rational_point(case['translation_m'])
            matrix=np.eye(4)
            matrix[:3,3]=shift
            names={'Piece':case['target'],'Reference':case['reference'],'Shell':case['housing'],
                   'Panel':case['screen']}
            storage={}
            for former,current in names.items():
                _,past=old.named(source,former)
                oid,mesh=old.named(capture,current)
                native_row=actual[current]
                local=[[thin.float32(x) for x in v] for v in past['vertices']]
                world=[[float(a+b) for a,b in zip(old.rational_point(v),shift,strict=True)] for v in local]
                require(mesh['faces']==past['faces'] and native_row['evaluated']['vertices_local_m']==local
                        and mesh['vertices']==world and native_row['matrix_world']==matrix.tolist()
                        and displayed[mesh['object_id']]==prior_display[past['object_id']],
                        'actual_original_evaluated_rows_reopen_precision_or_pose_changed/'+label+'/'+former)
                width=max(abs(F(a)-F(b)) for u,v in zip(local,past['vertices'],strict=True)
                          for a,b in zip(u,v,strict=True))
                require(width==0 or former=='Panel','non_panel_binary32_change')
                storage[former]=str(width)
                if former=='Panel':
                    require(displayed[mesh['object_id']],'original_threshold_foreground_not_visible')
                    item['screen_index']=oid
            item.update(loc.current_rectangles(capture,case,label),archived_source=retained[label]['pin'],
                        maximum_native_local_coordinate_rounding_m=storage)
        else:
            item['actual_control_panels']=sorted(old.prove_panel_bound(capture,n,p) and n for n,p in case['panels'].items())
        cases[label]=item
    return cases


def public_keys(x):
    if isinstance(x,dict):
        yield from x
        for v in x.values():
            yield from public_keys(v)
    elif isinstance(x,list):
        for v in x:
            yield from public_keys(v)


def grade_case_entry(arm,label,scope,tx,rx,producer,capture,rtt,truth,proof,previous,raster_events):
    require(label==ORDER[len(previous)] and type(rtt) is int and rtt>=0,'actual_common_rubric_receipt_order')
    prefix=base.slit.case_prefix(label)
    source=proof[prefix]
    public,_=old.public_payload(rx)
    earlier_arm='A' if public['status']=='unknown' and prefix in CHANNEL else arm
    body=base.audit_call(earlier_arm,label,scope,tx,rx,producer,capture,rtt,truth['cases'][prefix],source)
    require(body['actual_rasters']==raster_events<=2,'actual_monitor_or_source_truth_new_raster_inventory')
    if label.endswith('_WARM'):
        first=previous[prefix]
        require(all(body[key]==first[key] for key in ('delivered','constructed_frames','nearest')),'warm_changed_original_observation')
    require(not {'foreground_feedback','seed_samples','excluded_spans','localized_probe','uniform_poses'}
            .intersection(public_keys(public)),'private_foreground_source_and_trace_escaped_public_MCP/'+label)
    body['foreground_verification']=verify_trace(arm,label,producer,capture,source,body)
    if label in CHANNEL:
        body['localized_verification']=body['foreground_verification']
    return body


def validate_adjacency(mesh,parent_row,row):
    a,b=(mesh['faces'][i] for i in (parent_row,row))
    shared=set(a)&set(b)
    require(len(shared)==2 and sum(shared<=set(f) for f in mesh['faces'])==2,
            'derived_foreground_row_not_from_actual_two_face_edge')
    x,y,z=old.source_triangle(mesh,parent_row)
    normal=old.vcross(old.vsub(y,x),old.vsub(z,x))
    require(any(normal) and all(old.vdot(normal,old.vsub(v,x))==0 for v in old.source_triangle(mesh,row)),
            'derived_foreground_row_crosses_real_geometry_plane')
    return sorted(shared)


def sample_interval(raw,limit):
    a,b=raw
    require(type(a) is int and type(b) is int and 0<=a<=b<=limit,'invalid_foreground_sample_range')
    return a,b


def private_samples(label,local,selection,rectangle,capture,source):
    candidates=local['candidates']
    uniform={name:v for name,v in selection['votes'].items() if name in rectangle['candidates']}
    require(len(uniform)==3 and not any(selection['votes'].values())
            and set(candidates)==set(local['uniform_poses'])==set(uniform)
            and local['uniform_votes']==uniform and local['sample_limit']==64 and local['minimum_hits']==16,
            'foreground_followup_did_not_begin_from_eligible_actual_zero_uniform_path/'+label)
    loc.audit_native_proposals(rectangle,source,capture,label)
    recorded={}
    unique=set()
    for name,row in candidates.items():
        pose=row['pose']
        require(pose==local['uniform_poses'][name]
                and np.allclose(pose['target_to_eye_unit'],selection['directions_world'][name],rtol=0,atol=TOL)
                and rectangle['candidates'][name]['object_index']==source['wall_index']
                and rectangle['candidates'][name]['proposal_scope']=='partial_source',
                'foreground_sample_wrong_current_pose_or_actual_selected_source')
        checked=loc.observed_probe_pose(label,name,row,capture,source,uniform[name])
        signature=old.fingerprint({k:pose[k] for k in ('view_matrix','projection_matrix','size_px')})
        for rc in oracle.addresses(row['samples']):
            cursor=signature,rc
            require(cursor not in unique,'same_real_camera_pixel_charged_more_than_once')
            unique.add(cursor)
        recorded[name]=checked
    require(sum(r['samples_checked'] for r in recorded.values())==local['samples_checked']==len(unique)<=64,
            'shared_unique_actual_camera_pixel_work_not_verified')
    return uniform,recorded


def verify_trace(arm,label,producer,capture,source,body):
    work=producer['work']
    selection=producer['stages'].get('focus_view_direction_selection',{})
    rectangle=selection.get('rectangular_channel',{})
    local=rectangle.get('localized_probe')
    if label not in CHANNEL:
        require(local is None and not any(v for k,v in work.items() if 'foreground_feedback' in k),
                'foreground_followup_on_inapplicable_request/'+label)
        return None
    require(local is not None,'receipt_lacks_actual_original_localized_probe')
    uniform,recorded=private_samples(label,local,selection,rectangle,capture,source)
    total=sum(r['samples_checked'] for r in recorded.values())
    hits=sum(r['hits'] for r in recorded.values())
    all_uniform=len(selection['votes'])*64
    require(work['focus_total_probe_samples']==all_uniform+total
            and work['focus_localized_probe_samples']==total and work['focus_localized_probe_hits']==hits,
            'private_rounds_not_counted_against_total_actual_endpoint_budget')
    admissible=[name for name,r in recorded.items() if r['hits']>=16]
    selected=local['selected_candidate']
    feedback=local.get('foreground_feedback')
    summary={'uniform_camera_votes':selection['votes'],'actual_visited_rectangular_uniform_poses':len(uniform),
             'all_uniform_samples':all_uniform,'localized_samples':total,
             'actual_camera_source_samples':recorded,'selected_candidate':selected}
    if arm=='A':
        require(feedback is None and not admissible and selected is None and total==64
                and selection['chosen_candidate']=='NORMAL'
                and body['status']=='unknown' and body['first_valid_frame'] is None,
                'baseline_real_64_local_samples_do_not_reproduce_original_miss/'+label)
        return summary
    require(feedback is not None,'candidate_missing_private_same_camera_feedback_trace/'+label)
    binding=feedback['binding']
    first_frame=producer['constructed_frames'][0]
    parent=producer['binding']
    require(all(binding[k]==parent[k] for k in ('capture_state','scene_revision','display_identity'))
            and binding['binding_sha256']==first_frame['host_binding_sha256']
            and binding['ordered_geometry_sha256']==producer['facts']['focus']['region_ref']['ordered_geometry_sha256'],
            'foreground_moved_to_other_current_display_capture_or_ordered_geometry_binding')
    summary['feedback']=verify_feedback(label,feedback,local,capture,source,work)
    if selected is not None:
        require(label in POSITIVE and selected in admissible and selection['chosen_candidate']==selected
                and summary['feedback']['selected_from_feedback']
                and body['first_valid_frame']==2 and body['delivered']['view']=='FOCUS'
                and body['actual_channel_ray']['actual_sections_crossed']==17,
                'candidate_failed_true_final_source_boundary_or_16_distinct_same_camera_evidence/'+label)
        delivered=producer['constructed_frames'][1]['pose']
        pose=local['candidates'][selected]['pose']
        require({k:v for k,v in pose.items() if k!='name'}=={k:v for k,v in delivered.items() if k!='name'},
                'feedback_camera_different_from_actual_second_capture')
        loc.match_pixels(body['delivered'],recorded[selected]['sample_rows'])
    else:
        require(not admissible and selection['chosen_candidate']=='NORMAL' and body['status']=='unknown'
                and body['first_valid_frame'] is None and all(f['winning_source_pixels']==0 for f in body['constructed_frames']),
                'zero_any_certified_direction_or_no_actual_second_evidence_contract/'+label)
    return summary


def same_polygon(reported,actual):
    q=[tuple(map(F,item)) for item in reported]
    a,b=abs(pixel.area(q)),abs(pixel.area(actual))
    union_loss=max(a,b)-abs(pixel.area(pixel.intersection(q,pixel.boundary(actual))))
    return a>0 and b>0 and float(union_loss)<=max(1e-7,float(b)*2e-9)


def verify_feedback_candidate(label,candidate,trace,row,capture,source):
    pose=row['pose']
    samples=row['samples']
    # The original routine's first stage takes one threshold-sized batch
    # per valid pose. Feedback certifies only that prefix; subsequent legacy
    # fallback samples cannot become evidence for a preceding exclusion.
    initial=min(16,len(samples))
    interval=trace['feedback_sample_range']
    start,end=sample_interval(interval,len(samples)) if interval is not None else (initial,initial)
    require(start==initial,'first_pass_and_feedback_ranges_cross_already_observed_source')
    first=samples[:start]
    rest=samples[start:end]
    original={c['object_id'] for c in capture['meshes']}
    displayed=thin.side_map(capture)
    require(set(displayed)==original,'feedback_occlusion_not_from_actual_complete_display')
    target=(source['oid'],0)
    shape=pixel.support(source['source_corners'],source['sections'],pose)
    eligible=oracle.intervals(shape,pixel,pose['size_px'])-set(pixel.uniform_positions(pose))
    require(len(eligible)==row['eligible_pixel_centres'],'actual_feedback_starts_from_other_camera_lattice')
    direct=set()
    visited=set()
    excluded=set()
    relationships=[]
    for seed in trace['seed_samples']:
        i=seed['sample_index']
        require(type(i) is int and 0<=i<start,'feedback_source_seed_did_not_exist_before_this_round')
        actual=first[i]
        pair=(seed['object_index'],seed['source_triangle_index'])
        require(not actual['target_hit'] and pair!=target
                and pair==(actual['owner_object_index'],actual['owner_source_triangle_index'])
                and seed['row']==actual['row'] and seed['column']==actual['column'] and seed['depth_m']==actual['depth_m']
                and displayed[capture['meshes'][pair[0]]['object_id']],
                'seed_does_not_bind_actual_prior_first_depth_visible_source_row')
        direct.add(pair)
    require(len({oid for oid,rid in direct})<=4,'foreground_active_object_limit_not_respected')
    for entry in trace['sources']:
        oid,rid=identity=(entry['object_index'],entry['source_triangle_index'])
        shell=capture['meshes'][oid]
        origin=(oid,entry['seed_source_triangle_index'])
        via=entry['via_source_triangle_index']
        require(origin in direct and identity!=target and displayed[shell['object_id']]
                and 0<=rid<len(shell['faces']),'candidate_proposed_foreground_without_actual_visible_seed')
        edge=None
        if via is None:
            require(identity==origin,'direct_foreground_source_never_seen_at_first_depth')
        else:
            require((oid,via,origin) in visited and via!=rid,'derived_foreground_unproven_current_geometric_path')
            edge=validate_adjacency(shell,via,rid)
        actual=oracle.certificate(pose,capture,target,identity,shape,pixel)
        excluded_report=entry.get('excluded_spans',[])
        if entry['state']=='strictly_foreground':
            guard=F(entry['depth_guard_m_exact'])
            lo,hi=(F(entry[k]) for k in ('min_depth_gap_m_exact','max_depth_gap_m_exact'))
            require(actual['state']=='strictly_front' and guard>=0 and hi>=lo>guard
                    and actual['minimum_patch_gap_m']>0 and same_polygon(entry['overlap_xy_px_exact'],actual['patch'])
                    and abs(float(lo-actual['minimum_patch_gap_m']))<=5e-10
                    and abs(float(hi-actual['maximum_patch_gap_m']))<=5e-10,
                    'excluded_foreground_surface_not_strictly_in_front_on_entire_actual_projected_overlap')
            report=set()
            for y,l,r in excluded_report:
                require(all(type(c) is int for c in (y,l,r)) and 0<=l<=r<pose['size_px'][0]
                        and 0<=y<pose['size_px'][1],'malformed_foreground_removed_interval')
                cells={(y,x) for x in range(l,r+1)}
                require(not cells & report,'one_foreground_source_removed_same_pixel_twice')
                report.update(cells)
            require(report<=eligible and not report & excluded and not report & set(oracle.addresses(first))
                    and report<=oracle.independently_blocked(report,actual,pixel),
                    'a_real_excluded_pixel_had_no_strict_front_current_source_triangle_certificate')
            excluded.update(report)
        else:
            require(not excluded_report,'equal_crossing_clipped_or_unproven_row_removed_candidate_pixels')
            report=set()
            if entry['state']=='no_positive_overlap':
                require(actual['state']=='no_overlap','discarded_source_row_has_unexplained_positive_overlap')
        visited.add((oid,rid,origin))
        relationships.append({'object_index':oid,'source_triangle_index':rid,'seed_source_triangle_index':origin[1],
                              'directly_seen':via is None,'prior_adjacent_face':via,'shared_source_edge':edge,
                              'cell_count':len(report),'actual_depth_proof':oracle.exact_report(actual),
                              'producer_state':entry['state']})
    survivors=eligible-excluded-set(oracle.addresses(first))
    require(trace['excluded_centres']==len(excluded)
            and (trace['surviving_centres']==len(survivors) if trace['surviving_centres'] is not None else not rest)
            and set(oracle.addresses(rest))<=survivors,
            'remaining_sample_lattice_after_only_certified_exclusion_does_not_match_actual')
    if trace['state']=='too_few_surviving_centres':
        require(len(survivors)+sum(s['target_hit'] for s in first)<16 and not rest,
                'false_upper_bound_for_distinct_remaining_possible_target_pixels')
    return {'initial_samples':len(first),'feedback_samples':len(rest),'direct_seed_source_rows':len(direct),
            'removed_centres':len(excluded),'surviving_centres':len(survivors),'current_source_relationships':relationships,
            'feedback_hits':sum(s['target_hit'] for s in rest),'ordinary_remainder_samples':len(samples)-end}


def verify_feedback(label,feedback,local,capture,source,work):
    reports={}
    for name,trace in feedback['candidates'].items():
        require(name in local['candidates'],'feedback_telemetry_from_unvisited_camera')
        reports[name]=verify_feedback_candidate(label,name,trace,local['candidates'][name],capture,source)
    unsummarized=[len(row['samples']) for name,row in local['candidates'].items() if name not in reports]
    first=sum(r['initial_samples'] for r in reports.values())+sum(min(16,n) for n in unsummarized)
    follow=sum(r['feedback_samples'] for r in reports.values())
    ordinary=sum(r['ordinary_remainder_samples'] for r in reports.values())+sum(max(0,n-16) for n in unsummarized)
    require(first==feedback['initial_samples'] and follow==feedback['feedback_samples']==work['focus_foreground_feedback_samples']
            and ordinary==feedback['ordinary_remainder_samples'] and first+follow+ordinary==local['samples_checked']<=64,
            'foreground_first_and_later_samples_not_counted_by_same_public_scope_budget')
    caps={'owner_limit':4,'face_limit':128,'scanline_limit':8192,'span_check_limit':8192}
    require(all(feedback[k]==v for k,v in caps.items())
            and sum(len(r['current_source_relationships']) for r in reports.values())==feedback['faces_checked']
            ==work['focus_foreground_feedback_faces']<=caps['face_limit']
            and sum(x['producer_state']=='strictly_foreground' for q in reports.values()
                    for x in q['current_source_relationships'])==feedback['certified_faces']<=feedback['faces_checked']
            and 0<=feedback['span_checks']==work['focus_foreground_feedback_span_checks']<=caps['span_check_limit']
            and 0<=feedback['scanlines_checked']<=caps['scanline_limit']
            and 0<=feedback['prepare_ns']+feedback['probe_ns']<=feedback['elapsed_ns'],
            'foreground_source_proof_budget_or_stage_clock_not_actual')
    selected=local['selected_candidate']
    return {'state':feedback['state'],'initial_samples':first,'feedback_samples':follow,
            'ordinary_remainder_samples':ordinary,'actual_faces_checked':feedback['faces_checked'],
            'actual_certified_faces':feedback['certified_faces'],'actual_span_checks':feedback['span_checks'],
            'selected_from_feedback':selected in reports and reports[selected]['feedback_hits']>0,
            'candidates':reports}


def calibrate(root):
    from PIL import Image
    fixture,truth,_,native,retained=load_inputs(root)
    d=root/'preflight/foreground_calibration'
    actual_capture=pin(d/'CAPTURE.json')
    capture=read(actual_capture['path'])
    source=live_source(capture,native,truth,retained)
    receipt=read(d/'RESULT.json')
    require(receipt['passed'] and receipt['Blender']==receipt['models']==0
            and receipt['actual_calibration_rasters']==4 and receipt['capture']==actual_capture
            and receipt['runtime_sources']==A_RUNTIME,'current_four_software_guides_not_installed_or_bound')
    display=thin.side_map(capture)
    offset=list(itertools.accumulate((len(m['faces']) for m in capture['meshes']),initial=0))
    earlier=root.parent/PREVIOUS/'review/admin/threshold'
    previous=read(earlier/'TRUTH.json')
    records={}
    for label in CHANNEL:
        item=pin(d/label/'FRAME.json')
        raw=read(item['path'])
        former=pin(earlier/'holdout_runs/CAL'/label/'FRAME.json')
        archive_frame=read(former['path'])
        frame=raw['frame']
        direction,view,projection=old.verify_pose(frame)
        poses=[frame['pose'][k] for k in ('view_matrix','projection_matrix','size_px')]
        png,npz=(pin(frame[k]) for k in ('image_path','arrays_path'))
        require(item==receipt['cases'][label]['frame_record'] and png['sha256']==frame['image_sha256']==archive_frame['image_sha256']
                and npz['sha256']==frame['arrays_sha256'] and raw['work']['raster_attempts']==raw['work']['raster_completed']==1,
                'real_latest_calibration_or_old_exact_original_png_changed/'+label)
        oid=source[label]['oid']
        projected=pixel.triangles(capture,frame['pose'],display)
        patch=pixel.support(source[label]['source_corners'],source[label]['sections'],frame['pose'])
        centres=oracle.intervals(patch,pixel,frame['pose']['size_px'])
        mask_independent=set()
        panel_hits=0
        for y,x in centres:
            hit,_=pixel.nearest(pixel.pixel_center(y,x),projected)
            if hit and hit[1:3]==(oid,0):
                mask_independent.add((y,x))
            if hit and hit[1]==source[label]['screen_index']:
                panel_hits+=1
        expected=SCREEN_GUIDE_COUNTS[label]
        old_rectangles={(y,x) for a,b,c,e in previous[label]['rectangles_xy']
                        for y in range(b,e) for x in range(a,c)}
        with np.load(npz['path'],allow_pickle=False) as arrays,Image.open(png['path']) as image:
            depths=arrays['depth']
            mask=(arrays['owners']==oid)&(arrays['triangle_ids']==offset[oid])&np.isfinite(depths)&(depths>0)
            ys,xs=np.nonzero(mask)
            require(np.array_equal(arrays['color'],np.asarray(image)) and arrays['face_patch_offsets'].tolist()==offset
                    and set(zip(ys,xs,strict=True))==mask_independent==old_rectangles
                    and len(ys)==raw['confirmed_source_pixels']==expected and panel_hits>0
                    and not set(pixel.uniform_positions(frame['pose']))&mask_independent,
                    'current_visible_threshold_original_owner_or_panel_coverage_differs/'+label)
            points=old.pixel_points(ys,xs,depths,view,projection)
            old.check_point_cloud(points,source[label]['source_corners'])
        sample=raw['sample']['sampled_pixel']
        pos=(sample['row'],sample['column'])
        require(pos in mask_independent and sample['source_triangle_index']==0,'calibrated_anchor_wrong_original_face')
        chosen=next(i for i,pair in enumerate(zip(ys,xs,strict=True)) if pair==pos)
        ray=base.ray_unblocked(old.rational_point(points[chosen]),old.rational_point(direction),
                               source[label]['sections'],capture,oid,0)
        records[label]={'guide_frames':{'current':item,'archived_original':former,'PNG':png,'NPZ':npz},
                        'pixel_camera_identity':old.fingerprint(poses),'capture_true_pixels':expected,
                        'exact_current_panel_first_depth_cells':panel_hits,'exact_eligible_cells':len(centres),
                        'actual_threshold_rectangle_cells':sorted(mask_independent),'one_full_actual_pixel_ray':ray,
                        'original_float_half_plane_anchor_diagnostic_only':old.independently_unblocked(
                            points[chosen],direction,capture,[display[m['object_id']] for m in capture['meshes']],oid,0)}
    return {'passed':True,'guide_actual_software_rasters':4,'formal_Blender':0,'models':0,
            'fixture':fixture,'actual_capture':actual_capture,'cases':records,'geometry':loc.describe_geometry(source),
            'audit_script':pin(__file__),'oracle':pin(oracle.__file__),'preceding_grader':pin(loc.__file__),
            'preceding_exact_pixel_oracle':pin(pixel.__file__)}


def offline(root,arms):
    fixture,truth,corpus,native,retained=load_inputs(root)
    parent=root/'preflight/foreground_feedback_product_controls'
    guide=pin(root/'preflight/foreground_calibration/CAPTURE.json')
    answers={}
    for arm in arms:
        d=parent/('owned_call_replay' if arm=='A' else 'owned_call_replay_final')/arm
        capture=read(d/'CAPTURE.json')
        binding=pin(d/'CAPTURE.json')
        require(binding['sha256']==guide['sha256'],'software_closed_public_case_uses_other_native_capture')
        proof=live_source(capture,native,truth,retained)
        receipt,close=(read(d/n) for n in ('RESULT.json','CHILD_CLOSE.json'))
        require(receipt['closed_process_exit']==receipt['formal_Blender']==receipt['model_calls']==0
                and close['passed'] and close['source_host_closed'] and receipt['source_host_closed']
                and close['host_reads']==receipt['host_reads']==len(ORDER)
                and tuple(q['label'] for q in close['events'])==ORDER
                and all(all(receipt['cases'][q['label']][k]==v for k,v in q.items()) for q in close['events'])
                and receipt['public_envelopes']==len(ORDER)+2 and receipt['capture_sha256']==binding['sha256']
                and set(receipt['cases'])==set(ORDER),'detached_or_incomplete_current_frozen_software_exit')
        start=d/'STARTUP'
        headers={n:pin(start/n) for n in ('initialize_TX.bin','initialize_RX.bin','tools_list_TX.bin','tools_list_RX.bin')}
        init=read(start/'initialize_RX.bin')
        catalog=read(start/'tools_list_RX.bin')
        for method,n,reply in [('initialize','initialize',init),('tools/list','tools_list',catalog)]:
            tx=read(start/(n+'_TX.bin'))
            require(tx['method']==method and tx['id']==reply['id'],'wrong_real_software_public_MCP_header_order')
        identity=init['result']['_meta']['human_eye']
        require(arm=='B' or identity['source_kind']=='installed_distribution' and identity['source_sha256']==A_RUNTIME,
                'A_software_identity_not_same_as_actual_installed_control')
        tools=catalog['result']['tools']
        require([tool['name'] for tool in tools].count('human_eye_scene_observe')==1,'no_actual_software_tools_list_catalog')
        cases={}
        originals={}
        for row in corpus:
            label=row['label']
            q=d/label
            p=receipt['cases'][label]
            tx,rx,producer=(read(q/n) for n in ('TX.bin','RX.bin','PRODUCER.json'))
            require(tx['params']['arguments']==row['arguments'],'real_closed_software_request_changed')
            cases[label]=grade_case_entry(arm,label,d,tx,rx,producer,capture,p['elapsed_ns'],truth,proof,cases,p['actual_rasters'])
            originals[label]={n:pin(q/n) for n in ('TX.bin','RX.bin','PRODUCER.json')}
            views=[x['view'] for x in cases[label]['constructed_frames']] if p['actual_rasters'] else []
            require([x['view'] for x in p['raster_events']]==views
                    and originals[label]['TX.bin']['bytes']==p['request_bytes'] and originals[label]['RX.bin']['bytes']==p['response_bytes'],
                    'software_actual_raster_and_closed_public_bytes_disagree')
        require(sum(case['actual_rasters'] for case in cases.values())==RASTERS,'closed_software_current_raster_denominator_changed')
        answers[arm]={'closed_software_receipt':pin(d/'RESULT.json'),'reopened_capture':binding,
                      'raw_case_evidence':originals,'formal_case_results':cases,'actual_public_header':headers,
                      'tool_directory_sha256':old.fingerprint(tools),'actual_software_runtime':identity}
    if arms=='AB':
        loc.compare({**answers['A'],'cases':answers['A']['formal_case_results']},
                    {**answers['B'],'cases':answers['B']['formal_case_results']})
    return {'passed':True,'scope':'actual public stdio and bound software-raster output, zero native Blender launch',
            'arms':answers,'offline_actual_rasters':RASTERS*len(arms),'formal_Blender':0,'models':0,
            'audit_script':pin(__file__),'oracle':pin(oracle.__file__),'fixture':fixture,
            'preceding_grader':pin(loc.__file__),'preceding_exact_pixel_oracle':pin(pixel.__file__)}


def checked_qualification(root,freeze,arms):
    reference=pin(root/'preflight'/('OFFLINE_FULL_CASE_QUALIFICATION_'+arms+'.json'))
    report=read(reference['path'])
    require(reference==freeze['software_qualification'] and reference in freeze['inputs']
            and report['passed'] and report['audit_script']==pin(__file__) and report['oracle']==pin(oracle.__file__)
            and report['offline_actual_rasters']==RASTERS*len(arms)
            and set(report['arms'])==set(arms) and report['formal_Blender']==report['models']==0,
            'provided_native_registration_lacks_closed_current_software_case_rubric')
    return report


def verify_offline_controls(root,cfg,runtime):
    require(all(pin(cfg[k]['path'])==cfg[k] for k in ('software_qualification','deadline_control','regression')),
            'same_frozen_candidate_historical_or_boundary_control_pin_changed')
    qualified=checked_qualification(root,cfg,'AB')
    deadline=read(cfg['deadline_control']['path'])
    require(deadline['passed'] and deadline['identity']==runtime
            and deadline['zero_blender'] and deadline['zero_models'] and deadline['real_process_exit']==0
            and deadline['expiry']['budget_stage']=='focus_before_foreground_feedback'
            and deadline['capture_generation_increased']
            and deadline['frames_by_id']=={'expires_after_scene':['SCENE'],'recovered':['FOCUS'],
                 'same_request':[],'next_generation':['SCENE','FOCUS'],'next_generation_warm':[]},
            'new_foreground_deadline_or_epoch_in_actual_installed_gate_did_not_recover_to_same_contract')
    regression=read(cfg['regression']['path'])
    expected={'q61':(102,2),'q62':(455,2),'q63':(44,2),'q66':(1166,2),
              'q67':(425,2),'q69':(455,2),'q71':(425,2),'q72':(455,2),
              'CENTER_STRIP':(761,2),'VISIBLE':(25279,1)}
    require(regression['passed'] and regression['runtime_source_sha256']==runtime
            and regression['zero_Blender'] and regression['zero_models'] and regression['raster_count']==19
            and set(regression['cases'])==set(expected),'frozen_installed_legacy_group_count_or_identity_changed')
    for label,(pixels,rasters) in expected.items():
        row=regression['cases'][label]
        require(row['pixels']==pixels and row['actual_rasters']==rasters and row['worker_exit']==0
                and row['same_pose_images_arrays_and_nearest'],'existing_successful_local_view_or_png_regression/'+label)
    return {'current_closed_case_rubric':cfg['software_qualification'],'actual_candidate_software_rasters':qualified['offline_actual_rasters'],
            'deadline_control':cfg['deadline_control'],'installed_legacy_19_rasters':cfg['regression']}


def run(root,phase):
    fixture,truth,corpus,native,retained=load_inputs(root)
    baseline_pin=pin(root/'preflight/FROZEN_BASELINE.json')
    freeze=read(baseline_pin['path'])
    require(freeze['fixture']==fixture and freeze['limits']=={'actual_rasters_per_request':2,
            'minimum_target_pixels':16,'formal_Blender':2,'model_calls':0}
            and freeze['batch']==BATCH and all(pin(p) in freeze['inputs'] for p in (__file__,oracle.__file__)),
            'frozen_actual_native_case_or_rubric_changed')
    calibration=pin(root/'preflight/GRADER_CALIBRATION_FINAL.json')
    require(calibration in freeze['inputs'] and read(calibration['path'])['passed'],'no_frozen_reopened_actual_calibration_input')
    checked_qualification(root,freeze,'A')
    if phase=='A':
        out=base.arm_audit(root,'A',fixture,truth,corpus,native,retained)
        out['baseline_no_qualified_pose']={label:[f['winning_source_pixels'] for f in out['cases'][label]['constructed_frames']]
                                          for label in CHANNEL}
    else:
        cfg=read(root/'preflight/FROZEN_CANDIDATE.json')
        require(cfg['baseline_freeze']==baseline_pin and cfg['fixture']==fixture and cfg['limits']==freeze['limits'],
                'candidate_is_not_a_continuation_of_the_frozen_trial')
        a_pin=cfg['baseline_audit']
        a=read(a_pin['path'])
        require(pin(a_pin['path'])==a_pin and a['passed'] and a['arm']=='A'
                and a['audit_script']==pin(__file__) and a['oracle']==pin(oracle.__file__)
                and a['fixture']==fixture and all(pin(a[k]['path'])==a[k] for k in ('wire','closed','output')),
                'old_independent_baseline_closed_proof_has_changed')
        b=base.arm_audit(root,'B',fixture,truth,corpus,native,retained)
        out={'passed':True,'arms':{'A':a,'B':b},'cross_arm':loc.compare(a,b),
             'formal_Blender':2,'model_calls':0,'offline_controls':verify_offline_controls(root,cfg,b['runtime_source_sha256']),
             'observable_eligible_primary_cases':len(POSITIVE),
             'actual_candidate_recoveries':sum(b['cases'][label]['first_valid_frame']==2 for label in POSITIVE)}
    out.update(fixture=fixture,audit_script=pin(__file__),oracle=pin(oracle.__file__),
               preceding_grader=pin(loc.__file__),preceding_exact_pixel_oracle=pin(pixel.__file__),
               frozen_guide=calibration,expected_rasters_per_arm=RASTERS)
    return out


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda v:Path(v).resolve(strict=True))
    parser.add_argument('phase',choices=('A','AB','calibrate','offline-A','offline-AB'))
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    bind(args.root)
    try:
        result=(calibrate(args.root) if args.phase=='calibrate' else
                offline(args.root,args.phase.removeprefix('offline-')) if args.phase.startswith('offline-') else
                run(args.root,args.phase))
    except (KeyError,TypeError,ValueError,OSError,StopIteration,IndexError,NameError) as exc:
        result={'passed':False,'phase':args.phase,'error':f'{type(exc).__name__}: {exc}'}
    with args.output.open('x',encoding='utf-8',newline='\n') as out:
        json.dump(result,out,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)
        out.write('\n')
    print(json.dumps(pin(args.output)))
    if not result['passed']:
        print(result['error'])
        raise SystemExit(1)


if __name__=='__main__':
    main()
