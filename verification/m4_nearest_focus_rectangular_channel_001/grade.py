"""Grade exact multilayer rectangular channels and actual closed Blender observation packets."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import importlib.util
import itertools
import json
import math
from pathlib import Path

import numpy as np

PREVIOUS_SHA='d7b53894ea476c239d3e5e959df573e79e121755ec9d894cab71a568d027881d'


def bind_prior(root):
    global PREVIOUS, sc, fan, cp, wall_grade, side_grade, prior, old, thick, thin, slit
    global pin, require, read, heading, normal_axis, exact_gap, audit_nearest, ray_unblocked
    global centroid, vector_triangle, read_actual_ray, verify_actual_native_wire, section_report
    PREVIOUS=root.parent/'M4-NEAREST-FOCUS-STRAIGHT-CREASE-001'/'postflight/frozen_sources/verification/m4_nearest_focus_straight_crease_001/grade.py'
    spec=importlib.util.spec_from_file_location('sealed_straight_crease_grader',PREVIOUS)
    sc=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sc)
    fan,cp,wall_grade,side_grade,prior=sc.fan,sc.cp,sc.wall_grade,sc.side_grade,sc.prior
    old,thick,thin,slit=sc.old,sc.thick,sc.thin,sc.slit
    pin,require,read,heading=old.pin,old.require,old.read,thin.heading
    require(pin(PREVIOUS)['sha256']==PREVIOUS_SHA,'prior_frozen_shared_grader_changed')
    normal_axis,exact_gap=sc.normal_axis,sc.exact_gap
    audit_nearest,ray_unblocked=sc.audit_nearest,sc.ray_unblocked
    centroid,vector_triangle=sc.centroid,sc.vector_triangle
    read_actual_ray,verify_actual_native_wire=sc.read_actual_ray,sc.verify_actual_native_wire
    section_report=prior.section_report


BATCH='M4-NEAREST-FOCUS-RECTANGULAR-CHANNEL-001'
PLAN_SHA='a3f13c5659bdb40b46b455b6fabd1a6a4a292dcfaac874a31ee0c69476fb89e5'
A_COMMIT='a5419f246062bab8f0bc5b4babc3e8e65423c225'
A_RUNTIME='d1ecc37942cb538ba0ce09599be06bc07939642daab593e3a2d0681be78cc445'
A_WHEEL='fedb3caa283169779e504755d315014710e2f0cf1eddc87a00f5ed55c5befcd2'
ARCHIVED_INPUTS={'h13':'74c287b24acb91093c49d118739e712af2b6396807c354abec4e1f78e374528f',
                 'v71':'4ac3eb10d5df33f9b7e7525ae0123ab478e5186ae8a588b114d1bb795d48b68b',
                 'v72':'127444ca80e088076d24a6a4e487937ac72344addf562da54be984609448c190'}
ARCHIVED_PINS={'HOLDOUT_B.json':'9c63c36e3aa50af05957304ddca2b8bac21ce26ecd072487d0a60a3df71dd5ee',
               'critical_section/HOLDOUT_B.json':'db02eb2ed5f7a5e34712f217327901c7cac444725c9fef0183b32aac5df3fd41',
               'HOLDOUT_CAL.json':'b83d21f0395244267d869e30958b87946bc623962d4ca637dfd1148711eca11b',
               'critical_section/HOLDOUT_CAL.json':'e5e2bc2fe4dfd5c6b27b31674e549c871ecec0073aec2c70eb4bfdd11ea22a5c'}
CORE=('h13','v71','v72')
PRIMARY=(*CORE,'VISIBLE','SEALED')
ORDER=('h13','h13_WARM','h13_NO_IMAGE',*PRIMARY[1:])
THRESHOLD=16
ATOL=2e-12

def local_rectangle(axis_u,axis_v,points,indices):
    uv=[(old.vdot(p,axis_u),old.vdot(p,axis_v)) for p in points]
    x=sorted(set(p[0] for p in uv))
    y=sorted(set(p[1] for p in uv))
    require(len(uv)==4 and len(x)==len(y)==2 and set(uv)==set(itertools.product(x,y)),
            'actual_ring_does_not_form_shared_rectangle')
    ring=[(x[0],y[0]),(x[1],y[0]),(x[1],y[1]),(x[0],y[1])]
    expected=[uv.index(p) for p in ring]
    require(all((a-b)%4==1 for a,b in zip(expected,expected[1:]+expected[:1]))
            or all((b-a)%4==1 for a,b in zip(expected,expected[1:]+expected[:1])),
            'actual_section_rectangle_boundary_is_not_one_ordered_perimeter')
    return {'bounds':(tuple(x),tuple(y)),'native_corners':[indices[i] for i in expected]}


def shell_rectangles(capture,case):
    oid,target=old.named(capture,case['target'])
    sid,shell=old.named(capture,case['housing'])
    corners=old.source_triangle(target,0)
    sections,wall=prior.recover_channel(shell,corners)
    require(normal_axis(corners)==(1,1) and len(sections)==15 and len(wall)==112,
            'expected_full_parallel_15_station_wall_not_in_actual_eval_mesh')
    p,q,r,_=sections[0]['corners_world_m']
    u=old.vsub(q,p)
    v=old.vsub(r,q)
    require(old.vdot(u,u)>0 and old.vdot(v,v)>0 and old.vdot(u,v)==0,
            'first_evaluated_actual_mouth_not_exact_rectangle')
    rings=[]
    for station in sections:
        indices={old.rational_point(shell['vertices'][i]):i for i in station['vertex_indices']}
        ring=local_rectangle(u,v,station['corners_world_m'],[indices[x] for x in station['corners_world_m']])
        rings.append({'depth':station['depth'],**ring})
    faces_by_slab=defaultdict(list)
    for row in wall:
        f=shell['faces'][row]
        cut=[i for i,q in enumerate(rings) if set(f)&set(q['native_corners'])]
        require(len(cut)==2 and cut[1]==cut[0]+1,'current_wall_face_not_between_two_consecutive_native_rows')
        index=cut[0]
        matching=[]
        for side in range(4):
            next_side=(side+1)%4
            group={ring['native_corners'][i] for ring in rings[index:index+2] for i in (side,next_side)}
            if set(f)<=group:
                matching.append((index,side))
        require(len(matching)==1,'twisted_wall_triangles_or_missing_same_side_ownership')
        faces_by_slab[matching[0]].append(row)
    require(set(faces_by_slab)==set(itertools.product(range(14),range(4)))
            and all(len(v)==2 for v in faces_by_slab.values()),
            'missing_duplicate_or_unsupported_original_wall_pair_to_cover_actual_channel')
    for (i,j),rows in sorted(faces_by_slab.items()):
        quad=[rings[i]['native_corners'][j],rings[i]['native_corners'][(j+1)%4],
              rings[i+1]['native_corners'][(j+1)%4],rings[i+1]['native_corners'][j]]
        corners_side=[old.rational_point(shell['vertices'][v]) for v in quad]
        a,b=(old.source_triangle(shell,row) for row in rows)
        direction=vector_triangle(a)
        require(any(direction) and old.vdot(direction,vector_triangle(b))>0
                and set(a)|set(b)==set(corners_side)
                and all(old.vdot(old.vsub(x,a[0]),direction)==0 for x in corners_side),
                'boundary_pair_not_same_exact_oriented_planar_wall')
        axis=fan.dominant(direction)
        aa,bb=(fan.oriented_projection(t,axis) for t in (a,b))
        poly=fan.oriented_projection(corners_side,axis)
        require(sum(prior.signed_area(x) for x in (aa,bb))==prior.signed_area(poly)
                and not fan.shares_positive_area(aa,bb),'actual_wall_pair_do_not_cover_one_complete_side')
    return oid,sid,corners,sections,wall,(u,v),rings,faces_by_slab


def line_bounds(corners,basis,rings):
    """Exact projection of the complete linear line family and of the full-target subfamily."""
    y=corners[0][1]
    result=[]
    for index,axis in enumerate(basis):
        projected=[old.vdot(axis,p) for p in corners]
        target=(min(projected),max(projected))
        height_range=[(y,target),*((r['depth'],r['bounds'][index]) for r in rings)]
        all_corner_lower=[((low-target[0])/(depth-y),i) for i,(depth,(low,_)) in enumerate(height_range[1:])]
        all_corner_upper=[((high-target[1])/(depth-y),i) for i,(depth,(_,high)) in enumerate(height_range[1:])]
        inequalities=[]
        for a,b in itertools.combinations(range(len(height_range)),2):
            left,(lmin,lmax)=height_range[a]
            right,(rmin,rmax)=height_range[b]
            dy=right-left
            require(dy>0,'negative_or_tied_actual_matrix_stations')
            inequalities.append(((rmin-lmax)/dy,(rmax-lmin)/dy,(a-1,b-1)))
        lower=max((lo,ij) for lo,_,ij in inequalities)
        upper=min((hi,ij) for _,hi,ij in inequalities)
        result.append({'full_target':(max(all_corner_lower),min(all_corner_upper)),
                       'possibly_one_ray':(lower,upper),'target_axis_bounds':target})
    return result


def report_bounds(bounds):
    return [{'full_target':[[str(x),i] for x,i in b['full_target']],
             'possibly_one_ray':[[str(x),list(ij)] for x,ij in b['possibly_one_ray']],
             'target_axis_bounds':list(map(str,b['target_axis_bounds']))} for b in bounds]


def checked_rect_truth(capture,case,label):
    oid,sid,corners,sections,wall,axes,rings,face_rows=shell_rectangles(capture,case)
    conditions=line_bounds(corners,axes,rings)
    if label=='v72':
        require(any(b['possibly_one_ray'][0][0]>b['possibly_one_ray'][1][0] for b in conditions),
                'negative_not_proved_against_every_actual_target_point')
    else:
        require(all(b['full_target'][0][0]<b['full_target'][1][0] for b in conditions),
                'positive_has_no_independent_whole_triangle_direction')
    return {'oid':oid,'wall_index':sid,'source_corners':corners,'sections':sections,'wall_source_rows':wall,
            'axes':axes,'rings':rings,'paired_wall_rows':face_rows,'bounds':conditions}


def archived_known(root,buffers=True):
    previous=root.parent/'M4-NEAREST-FOCUS-STRAIGHT-CREASE-001'/'review/admin'
    group={k:(previous if k=='h13' else previous/'critical_section') for k in CORE}
    files={k:pin(group[k]/'holdout_inputs'/f'{k}.json') for k in CORE}
    require(all(files[k]['sha256']==sha for k,sha in ARCHIVED_INPUTS.items()),'prior_rectangular_source_changed')
    material={k:read(v['path']) for k,v in files.items()}
    record={'source':files}
    if not buffers:
        return material,record
    refs={k:pin(previous/k) for k in ARCHIVED_PINS}
    require(all(refs[k]['sha256']==sha for k,sha in ARCHIVED_PINS.items()),'prior_rectangular_run_receipts_changed')
    for label,data in material.items():
        capture=data['capture']
        geometry=checked_rect_truth(capture,{'target':'Piece','housing':'Shell'},label)
        folder=group[label]/'holdout_runs/B'/label
        files_here={n:pin(folder/n) for n in ('REQUEST.json','RESPONSE.json','PRODUCER.json')}
        tx,rx,producer=(read(row['path']) for row in files_here.values())
        body,images=old.public_payload(rx)
        oid,nearest=audit_nearest(capture,producer,body,'Piece','Reference',0)
        sample=body['facts']['focus']['sample']
        frames=[old.audit_frame(folder,f,capture,producer,oid,0,
                               sample.get('sampled_pixel') if sample['frame_identity']==f['frame_identity'] else None)
                for f in producer['constructed_frames']]
        given=25399 if label=='v71' else 0
        report=read(group[label]/'HOLDOUT_B.json')[label]
        delivered=next(f for f in frames if f['frame_identity']==sample['frame_identity'])
        require(tx['params']['arguments']==data['arguments'] and len(images)==1
                and images[0]==Path(delivered['PNG']['path']).read_bytes()
                and [f['winning_source_pixels'] for f in frames]==report['source_pixels']==[0,given]
                and body['status']==('complete' if given else 'unknown')
                and bool(sample.get('sampled_pixel'))==bool(given),
                'prior_raw_packets_not_the_actual_documented_observation')
        entry={'wire':files_here,'nearest':nearest,'geometry':geometry_report(geometry),'observed_frames':frames}
        if given:
            entry['active_ray']=read_actual_ray(producer['constructed_frames'][1],frames[1],capture,oid,
                                                geometry['sections'],sample['sampled_pixel'])
        else:
            stage=producer['stages']['focus_view_direction_selection']['channel_throat']
            path,=stage['paths']
            require(path['state']=='section_limit' and path['section_reduction']['raw_station_count']==13
                    and path['section_reduction']['retained_station_count']==13,
                    'original_no_sight_was_not_actual_full_section_limit')
        if label!='v72':
            f=group[label]/'holdout_runs/CAL'/label
            raw=read(f/'CALIBRATION.json')
            view,ray=side_grade.frame_ray(f,raw,capture,producer,oid,geometry['sections'])
            expected=34368 if label=='h13' else 33250
            require(view['winning_source_pixels']==expected and raw['work']['raster_attempts']==1
                    and view['PNG']['sha256']==read(group[label]/'HOLDOUT_CAL.json')[label]['frame']['png_sha256'],
                    'old_actual_nominal_calibration_not_same_saved_bound_pixel_evidence')
            entry.update(positive_frame=view,positive_ray=ray,positive_receipt=pin(f/'CALIBRATION.json'))
        record[label]=entry
    record['archive_receipts']=refs
    return material,record


def geometry_report(source):
    return {'sections':section_report(source['sections']),
            'axes_world':[[str(x) for x in v] for v in source['axes']],
            'wall_source_rows':source['wall_source_rows'],
            'wall_face_rows_by_slab_and_side':{'/'.join(map(str,ij)):rows for ij,rows in source['paired_wall_rows'].items()},
            'independent_line_proofs':report_bounds(source['bounds'])}


def live_truth(capture,native,truth,archived):
    require(capture['unit']=='m' and capture['coordinate_frame']=='world'
            and capture['source']=='blender' and native['scale_length']==1
            and capture['host_identity']['capture_scope']=='complete_scene_meshes',
            'actual_capture_scope_changed')
    display=thin.side_map(capture)
    require(len(capture['meshes'])==len(native['objects'])
            and {m['name'] for m in capture['meshes']}=={o['name'] for o in native['objects']},'reopened_actual_source_changed')
    by_name={m['name']:m for m in native['objects']}
    for row in native['objects']:
        _,mesh=old.named(capture,row['name'])
        geometry=row['evaluated']
        require(mesh['vertices']==geometry['vertices_world'] and mesh['faces']==geometry['triangles']
                and display[mesh['object_id']]==row['visible'],'actual_world_mesh_or_visibility_changed/'+mesh['name'])
    cases={}
    for label in PRIMARY:
        case=truth['cases'][label]
        winner,=case['expected_source_triangle_indices']
        _,target=old.named(capture,case['target'])
        _,reference=old.named(capture,case['reference'])
        corners=old.source_triangle(target,winner)
        axis,sign=normal_axis(corners)
        gap=exact_gap(target,reference,winner)
        require(winner==0 and gap==Fraction(case['distance_exact_m'])**2==Fraction(1,16),
                'nearest_actual_original_solution_changed')
        item={'gap_squared_m2':str(gap),'normal_axis':axis,'normal_sign':sign}
        if label in CORE:
            requested=case['sealed_source_local_copy']
            source_pin=pin(requested['path'])
            require(source_pin['sha256']==requested['sha256']==ARCHIVED_INPUTS[label]
                    and source_pin['bytes']==requested['bytes']
                    and read(source_pin['path'])==archived[label],'actual_saved_archived_case_not_matching_exact_reference')
            source=archived[label]['capture']
            shift=old.rational_point(case['translation_m'])
            old_display=thin.side_map(source)
            for name,current in {'Piece':case['target'],'Reference':case['reference'],'Shell':case['housing']}.items():
                _,a=old.named(source,name)
                _,b=old.named(capture,current)
                reopened=by_name[current]
                local=[[thin.float32(x) for x in p] for p in a['vertices']]
                world=[[float(x+d) for x,d in zip(old.rational_point(p),shift,strict=True)] for p in local]
                matrix=np.eye(4)
                matrix[:3,3]=shift
                require(a['faces']==b['faces'] and reopened['evaluated']['vertices_local_m']==local
                        and world==b['vertices'] and reopened['matrix_world']==matrix.tolist()
                        and old_display[a['object_id']]==display[b['object_id']],
                        'same_original_corridor_or_instance_motion_changed/'+current)
            current=checked_rect_truth(capture,case,label)
            _,shell=old.named(capture,case['housing'])
            item.update(current,source_pin=source_pin,design_cycles=prior.verify_design_sections(shell,case))
            if label!='v72':
                direction=old.rational_point(case['independent_nominal_direction'])
                item['independent_nominal_ray']=ray_unblocked(centroid(corners),direction,current['sections'],capture,current['oid'],winner)
        else:
            item['actual_control_panels']=sorted(old.prove_panel_bound(capture,n,p) and n for n,p in case['panels'].items())
        cases[label]=item
    return cases


def describe_geometry(cases):
    for label in CORE:
        q=cases[label]
        reported=geometry_report(q)
        for k in ('source_corners','axes','rings','paired_wall_rows','bounds','sections','wall_source_rows'):
            del q[k]
        q['actual_geometry']=reported
    return cases



def audit_call(arm,label,scope,tx,reply,producer,capture,rtt,case,independent):
    target,reference=case['target'],case['reference']
    winner,=case['expected_source_triangle_indices']
    args=tx['params']['arguments']
    require(tx['id']==reply['id'] and tx['method']=='tools/call'
            and tx['params']['name']=='human_eye_scene_observe' and args['query']=={
                'mode':'active_observation','objects':[{'name':target}],
                'focus':{'task_region':{'reference':{'name':reference},'relation':'nearest_surface'}}},
            'formal_wire_does_not_only_give_target_and_reference/'+label)
    body,images=old.public_payload(reply)
    oid,nearest=audit_nearest(capture,producer,body,target,reference,winner)
    a,b=(old.rational_point(row) for row in nearest['points_m'])
    delta=old.vsub(b,a)
    axis,sign=independent['normal_axis'],independent['normal_sign']
    expected=tuple(Fraction(-sign,4) if i==axis else Fraction() for i in range(3))
    require(nearest['distance_m']==0.25 and delta==expected,
            'actual_nearest_directed_distance_changed/'+label)
    nearest['a_to_b_direction_world']=[int(4*x) for x in expected]
    focus=body['facts']['focus']
    x,y,z=old.source_triangle(capture['meshes'][oid],winner)
    normal=np.asarray(old.vcross(old.vsub(y,x),old.vsub(z,x)),dtype=np.float64)
    normal/=np.linalg.norm(normal)
    require(np.allclose(focus['front_normal_world'],normal,rtol=0,atol=ATOL),
            'observed_face_normal_not_from_current_winding')
    work,stages=producer['work'],producer['stages']
    sample=focus['sample']
    frames=producer['constructed_frames']
    delivered=producer['frames']
    status=body['status']
    warm,no_image=label.endswith('_WARM'),label.endswith('_NO_IMAGE')
    prefix=slit.case_prefix(label)
    require(args['include_image'] is (not no_image) and status==producer['status']
            and focus['minimum_sample_pixels']==THRESHOLD and len(frames)<=2,
            'current_image_mode_status_or_limit_disagree/'+label)
    checked=[]
    for frame in frames:
        is_sample=isinstance(sample,dict) and frame['frame_identity']==sample['frame_identity']
        anchor=sample.get('sampled_pixel') if is_sample else None
        row=old.audit_frame(scope,frame,capture,producer,oid,winner,anchor)
        row['inclination_from_face_normal_deg']=slit.assert_orientation(row['target_to_eye_unit'],normal)
        row['yaw_world_deg']=heading(row['target_to_eye_unit'])
        if is_sample:
            count=row['winning_source_pixels']
            require(sample['primary_surface_pixels']==sample['selected_surface_pixels']==count and
                    (anchor is None if count==0 else type(anchor) is dict),'invalid_actual_sample_anchor/'+label)
        checked.append(row)
    require(no_image or [(v['view_name'],v['verified_pixels'],v['primary_verified_pixels']) for v in focus['views']]
            ==[(f['view'],f['winning_source_pixels'],f['winning_source_pixels']) for f in checked],
            'public_selected_source_pixels_differ_from_closed_arrays/'+label)
    first=next((i for i,f in enumerate(checked,1) if f['winning_source_pixels']>=THRESHOLD),None)
    if not no_image:
        require(len(delivered)==len(images)==len(body['frames'])==1 and isinstance(sample,dict),
                'bound_public_image_inventory_changed/'+label)
        frame,=delivered
        public,=body['frames']
        picked=next(f for f in checked if f['frame_identity']==frame['frame_identity'])
        require(all(frame[k]==public[k]==sample[k] for k in ('view_name','frame_identity','image_ref'))
                and frame['image_sha256']==public['image_sha256']==old.hash_bytes(images[0])==picked['PNG']['sha256']
                and Path(public['image_path']).resolve(strict=True)==Path(picked['PNG']['path'])
                and images[0]==Path(picked['PNG']['path']).read_bytes()
                and sample['selected_surface_pixels']==sample['primary_surface_pixels']==picked['winning_source_pixels']
                and (sample.get('sampled_pixel') is None if not picked['winning_source_pixels']
                     else type(sample.get('sampled_pixel')) is dict)
                and np.allclose(sample['target_to_eye_unit'],picked['target_to_eye_unit'],rtol=0,atol=ATOL),
                'actual_public_image_not_bound_to_closed_current_png/'+label)
        if first is not None:
            require(picked==checked[first-1],'delivered_not_first_qualified_actual_render/'+label)
    else:
        picked=None
        require(not delivered and not images and not body['frames'] and sample is None and not checked,
                'unexpected_no_image_delivery/'+label)
    if warm or no_image:
        require(work['raster_attempts']==work['raster_completed']==0,'unexpected_warm_or_no_image_render')
        if warm:
            require(work['result_cache_hit'] and work['frame_reuses']==1,'warm_read_did_not_reuse_origin')
        else:
            require(status=='predicted' and focus['stop_reason']=='image_not_requested','no_image_status_changed')
    else:
        require(checked and checked[0]['view']=='SCENE'
                and work['raster_attempts']==work['raster_completed']==len(checked),'actual_cold_raster_inventory')
    probe=channel_probe(arm,label,work,stages,checked[1] if not warm and not no_image and len(checked)==2 else None)
    hit=None
    proposal=None
    if not warm and not no_image:
        if prefix=='VISIBLE':
            require(status=='complete' and first==1 and len(checked)==1,'visible_old_entry_did_not_stop_first')
        elif prefix in ('SEALED','v72'):
            require(status=='unknown' and first is None and len(checked)==2
                    and all(f['winning_source_pixels']==0 for f in checked),'closed_ray_has_false_qualified_frame/'+label)
            if prefix=='v72' and arm=='B':
                proposal=rectangular_evidence(probe,independent,capture,None,False)
        else:
            require(len(checked)==2 and checked[0]['winning_source_pixels']==0,'original_unresolved_first_raster_changed')
            if arm=='A' and prefix=='h13':
                native_path,=[p for p in probe['throat_paths'] if p['object_index']==independent['wall_index']]
                red=native_path['section_reduction']
                require(first is None and status=='unknown' and checked[1]['winning_source_pixels']==0
                        and checked[1]['inclination_from_face_normal_deg']<1e-9 and native_path['state']=='section_limit'
                        and red['raw_station_count']==red['retained_station_count']==13,
                        'true_baseline_rectangular_case_did_not_reproduce_limit')
            else:
                require(status=='complete' and first==2,'qualified_second_actual_png_missing/'+prefix)
                actual,_,_=old.verify_pose(frame)
                if probe['chosen_candidate'].startswith('RECTANGULAR_CHANNEL_'):
                    proposal=rectangular_evidence(probe,independent,capture,actual,True)
                elif probe['chosen_candidate'].startswith('THICK_APERTURE_'):
                    proposal=companion_thick_evidence(probe,independent,(x,y,z),actual)
                elif probe['chosen_candidate'].startswith('CHANNEL_THROAT_'):
                    raise ValueError('a_15_section_straight_tube_used_ordinary_path_without_bound')
                anchor=sample['sampled_pixel']
                hit=read_actual_ray(frame,picked,capture,oid,independent['sections'],anchor)
    start,_,elapsed=old.interval(stages['service_total'],'service_total')
    first_ns=None
    if first is not None and not warm:
        key='frame_validation_and_selected_pixels_'+checked[first-1]['view']
        first_ns=old.interval(stages[key],key)[1]-start
        require(0<=first_ns<=elapsed,'first_qualified_frame_time_outside_this_service')
    return {'status':status,'stop_reason':focus['stop_reason'],'nearest':nearest,'constructed_frames':checked,
            'actual_rasters':work['raster_attempts'],'delivered':picked,'first_valid_frame':first,
            'first_valid_service_ns':first_ns,'service_ns':elapsed,'observed_rtt_ns':rtt,'probe':probe,
            'returned_anchor':sample.get('sampled_pixel') if sample else None,
            'actual_channel_ray':hit,'actual_channel_proposal':proposal}


def arm_audit(root,arm,fixture,truth,corpus,native,retained):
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
        require(custody['candidate_commit']==A_COMMIT and custody['source_sha256']==A_RUNTIME and custody['wheel']['sha256']==A_WHEEL,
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
    native_wire=verify_actual_native_wire(scope,len(corpus),ready,initial,post)
    proof=live_truth(initial,native,truth,retained)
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
        prefix=slit.case_prefix(label)
        folder=scope/'cases'/label
        case=truth['cases'][prefix]
        require(tx['params']['arguments']==row['arguments'],'actual_parameters_differ_from_frozen/'+label)
        producer,work,frames=(read(folder/name) for name in ('PRODUCER.json','WORK.json','FRAMES.json'))
        current=grade_case_entry(arm,label,scope,tx,rx,producer,initial,rtt,truth,proof,cases,
                                 len(work['raster_calls']))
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
        cases[label]=current
    describe_geometry(proof)
    return {'passed':True,'arm':arm,'runtime_source_sha256':custody['source_sha256'],
            'product_commit':custody['candidate_commit'],'truth':proof,'cases':cases,
            'wire':pin(inventory),'ready':pin(scope/'ready.json'),'closed':pin(scope/'closed.json'),
            'output':pin(scope/'RESULT.json'),'tool_directory_sha256':old.fingerprint(tools),
            'formal_Blender':1,'model_calls':0,'native_worker_wire':native_wire}


def compare(a,b,*,verify_catalog=True):
    require(not verify_catalog or a['tool_directory_sha256']==b['tool_directory_sha256'],'public_tool_catalog_changed_between_arms')
    output={}
    for label in PRIMARY:
        lhs,rhs=(arm['cases'][label] for arm in (a,b))
        first_a,first_b=(case['constructed_frames'][0] for case in (lhs,rhs))
        require(lhs['nearest']==rhs['nearest'] and first_a['view']==first_b['view']=='SCENE'
                and first_a['target_to_eye_unit']==first_b['target_to_eye_unit']
                and first_a['PNG']['sha256']==first_b['PNG']['sha256'],
                'nearest_or_first_frame_camera_changed/'+label)
        with np.load(first_a['NPZ']['path'],allow_pickle=False) as x,np.load(first_b['NPZ']['path'],allow_pickle=False) as y:
            require(all(x[key].tobytes()==y[key].tobytes() for key in ('color','depth','owners','triangle_ids','face_patch_offsets')),
                    'first_original_scene_arrays_changed/'+label)
        if label=='v71':
            af2,bf2=(c['constructed_frames'][1] for c in (lhs,rhs))
            require(af2['target_to_eye_unit']==bf2['target_to_eye_unit'] and af2['PNG']['sha256']==bf2['PNG']['sha256'],
                    'previous_effective_second_eye_not_preserved/'+label)
            with np.load(af2['NPZ']['path'],allow_pickle=False) as x,np.load(bf2['NPZ']['path'],allow_pickle=False) as y:
                require(all(x[key].tobytes()==y[key].tobytes() for key in ('color','depth','owners','triangle_ids','face_patch_offsets')),
                        'previous_effective_second_eye_arrays_changed/'+label)
        output[label]={'same_first_frame_color_depth_owners_source':True,'same_nearest':True,
                       'A_first_valid_frame':lhs['first_valid_frame'],'B_first_valid_frame':rhs['first_valid_frame']}
    return output


def run(root,phase):
    require(root.name==BATCH and pin(root/'preflight/ADMIN_PLAN.md')['sha256']==PLAN_SHA,'wrong_fixed_batch')
    folder=root/'preflight/fixture'
    fixture={key:pin(folder/name) for key,name in (('blend','main.blend'),('truth','TRUTH.json'),
             ('requests','REQUESTS.json'),('source','CURRENT_SOURCE.json'),('asset_binding','ASSET_BINDING.json'))}
    frozen=read(root/'preflight/FROZEN_BASELINE.json')
    admitted=pin(root/'preflight/OFFLINE_FULL_CASE_QUALIFICATION_A.json')
    offline=read(admitted['path'])
    require(admitted in frozen['inputs'] and offline['passed'] and offline['audit_script']==pin(__file__)
            and offline['offline_actual_rasters']==9 and offline['formal_Blender']==offline['models']==0,
            'formal_entry_preflight_does_not_bind_actual_current_full_A_B_case_packets')
    require(frozen['batch']==BATCH and frozen['fixture']==fixture
            and frozen['limits']=={'actual_rasters_per_request':2,'minimum_target_pixels':16,
                                  'formal_Blender':2,'model_calls':0},'fixture_or_raster_contract_changed')
    truth,corpus,native=(read(fixture[key]['path']) for key in ('truth','requests','source'))
    require(truth['asset_sha256']==fixture['blend']['sha256'] and tuple(x['label'] for x in corpus)==ORDER,
            'frozen_truth_wrong_asset_or_actual_order')
    archived,source_receipt=archived_known(root,buffers=False)
    if phase=='A':
        a=arm_audit(root,'A',fixture,truth,corpus,native,archived)
        result=a
        result['baseline_blockers_observed']={key:[f['winning_source_pixels'] for f in a['cases'][key]['constructed_frames']]
                                              for key in CORE}
    else:
        cfg=read(root/'preflight/FROZEN_CANDIDATE.json')
        a_pin=cfg['baseline_audit']
        a=read(a_pin['path'])
        require(pin(a_pin['path'])==a_pin and a['passed'] and a['arm']=='A'
                and a['audit_script']==pin(__file__) and a['fixture']==fixture
                and a['wire']==pin(a['wire']['path']) and a['closed']==pin(a['closed']['path'])
                and a['output']==pin(a['output']['path']),'old_A_independent_audit_not_frozen')
        b=arm_audit(root,'B',fixture,truth,corpus,native,archived)
        contrast=compare(a,b)
        deadline,legacy,work=verify_offline_controls(root,cfg,b['runtime_source_sha256'])
        result={'passed':True,'arms':{'A':a,'B':b},'cross_arm':contrast,
                'candidate_open_sides':sum(b['cases'][key]['first_valid_frame']==2 for key in CORE),
                'declared_open_sides':len(CORE),'formal_Blender':2,'model_calls':0,
                'offline_thick_and_thin_legacy':legacy,'deadline':deadline,'work_limit':work}
    result.update(fixture=fixture,archived_source=source_receipt,audit_script=pin(__file__),
                  previous_exact_frame_verifiers=[pin(PREVIOUS),pin(sc.PREVIOUS),pin(fan.PREVIOUS),pin(cp.PREVIOUS),pin(wall_grade.PREVIOUS),pin(side_grade.PREVIOUS),pin(prior.PREVIOUS),pin(thick.__file__),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)])
    return result


def calibrate(root):
    archived,old_report=archived_known(root)
    native=read(root/'preflight/fixture/CURRENT_SOURCE.json')
    truth=read(root/'preflight/fixture/TRUTH.json')
    home=root/'preflight/rectangular_calibration'
    capture=read(home/'CAPTURE.json')
    fixture=live_truth(capture,native,truth,archived)
    receipt=pin(home/'RESULT.json')
    recorded=read(receipt['path'])
    require(recorded['passed'] and recorded['actual_calibration_rasters']==2 and recorded['Blender']==recorded['models']==0,
            'expected_real_installed_two_offline_calibration_rasters')
    evidence={}
    native_frames=[]
    indexes=[]
    offsets=list(itertools.accumulate((len(mesh['faces']) for mesh in capture['meshes']),initial=0))
    for label,count in (('h13',34368),('v71',33250)):
        raw_pin=pin(home/label/'FRAME.json')
        raw=read(raw_pin['path'])
        frame,anchor=raw['frame'],raw['sample']['sampled_pixel']
        d,view,projection=old.verify_pose(frame)
        oid,target=old.named(capture,truth['cases'][label]['target'])
        png,npz=(pin(frame[k]) for k in ('image_path','arrays_path'))
        require(png['sha256']==frame['image_sha256'] and npz['sha256']==frame['arrays_sha256']
                and raw['work']['raster_attempts']==raw['work']['raster_completed']==1,
                'actual_current_calibration_buffers_or_work_changed')
        from PIL import Image
        with np.load(npz['path'],allow_pickle=False) as f, Image.open(png['path']) as im:
            depths,owners=f['depth'],f['owners']
            mask=(owners==oid)&(f['triangle_ids']==offsets[oid])&np.isfinite(depths)&(depths>0)
            ny,nx=np.nonzero(mask)
            y,x=(anchor[k] for k in ('row','column'))
            require(f['face_patch_offsets'].tolist()==offsets and np.array_equal(f['color'],np.asarray(im))
                    and mask[y,x] and len(ny)==raw['confirmed_source_pixels']==count>=THRESHOLD
                    and anchor['source_triangle_index']==0,'current_offline_pixel_or_source_offset_invalid')
            old.check_point_cloud(old.pixel_points(ny,nx,depths,view,projection),old.source_triangle(target,0))
            p=old.pixel_points(np.asarray([y]),np.asarray([x]),depths,view,projection)[0]
        native_frames.append(frame)
        indexes.append(oid)
        hit=ray_unblocked(old.rational_point(p),old.rational_point(d),fixture[label]['sections'],capture,oid,0)
        evidence[label]={'bound_new_fixture_frame':raw_pin,'PNG':png,'NPZ':npz,'selected_pixels':len(ny),
                         'anchor':anchor,'actual_channel_crossings':hit}
    describe_geometry(fixture)
    return {'passed':True,'calibration_only':True,'formal_Blender':0,'models':0,'new_rasters':0,
            'archived_multilayer_channels':old_report,'current_actual_fixture':fixture,
            'current_calibration_source':pin(home/'CAPTURE.json'),'current_calibration_receipt':receipt,
            'current_calibration_frames':evidence,'audit_script':pin(__file__),
            'previous_exact_frame_verifiers':[pin(PREVIOUS),pin(sc.PREVIOUS),pin(fan.PREVIOUS),pin(cp.PREVIOUS),pin(wall_grade.PREVIOUS),pin(side_grade.PREVIOUS),pin(prior.PREVIOUS),pin(thick.__file__),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)]}







def grade_case_entry(arm,label,scope,tx,rx,producer,capture,rtt,truth,proof,previous,raster_events):
    """Shared formal/offline grader. The physical heights come from the full independently proved scene."""
    require(label==ORDER[len(previous)] and type(rtt) is int and rtt>=0,
            'actual_common_case_order_or_elapsed_duration_invalid')
    prefix=slit.case_prefix(label)
    result=audit_call(arm,label,scope,tx,rx,producer,capture,rtt,truth['cases'][prefix],proof[prefix])
    require(result['actual_rasters']==raster_events<=2,'common_case_physical_raster_inventory_drift')
    if label.endswith('_WARM'):
        earlier=previous[prefix]
        require(result['delivered']==earlier['delivered']
                and result['constructed_frames']==earlier['constructed_frames']
                and result['nearest']==earlier['nearest'],'warm_read_different_original_frame_or_source')
    return result


def offline_cases(root,arm_names):
    basedir=root/'preflight/rectangular_channel_product_controls/owned_call_replay'
    fixture=root/'preflight/fixture'
    truth,corpus,native=(read(fixture/name) for name in ('TRUTH.json','REQUESTS.json','CURRENT_SOURCE.json'))
    archived,_=archived_known(root,False)
    report={}
    for arm in arm_names:
        scope=basedir/arm
        cap=read(scope/'CAPTURE.json')
        proof=live_truth(cap,native,truth,archived)
        receipt=read(scope/'RESULT.json')
        close=read(scope/'CHILD_CLOSE.json')
        require(receipt['closed_process_exit']==receipt['formal_Blender']==receipt['model_calls']==0
                and close['passed'] and close['cases']==receipt['cases']
                and receipt['public_envelopes']==9 and receipt['capture_sha256']==pin(scope/'CAPTURE.json')['sha256']
                and set(receipt['cases'])==set(ORDER),'offline_scope_must_be_actual_closed_software_only')
        start=scope/'STARTUP'
        headers={x:pin(start/x) for x in ('initialize_TX.bin','initialize_RX.bin','tools_list_TX.bin','tools_list_RX.bin')}
        initial,advertise=read(start/'initialize_RX.bin'),read(start/'tools_list_RX.bin')
        require(read(start/'initialize_TX.bin')['method']=='initialize'
                and read(start/'tools_list_TX.bin')['method']=='tools/list','correct_public_real_software_header_sequence')
        require(initial['id']==read(start/'initialize_TX.bin')['id']
                and advertise['id']==read(start/'tools_list_TX.bin')['id'],'actual_software_public_request_ids_changed')
        identity=initial['result']['_meta']['human_eye']
        require(arm=='B' or identity['source_kind']=='installed_distribution' and identity['source_sha256']==A_RUNTIME,
                'actual_software_A_is_not_frozen_installed_baseline')
        tools=advertise['result']['tools']
        require([tool['name'] for tool in tools].count('human_eye_scene_observe')==1,'no_actual_software_public_tool')
        source={}
        pins={}
        for row in corpus:
            label=row['label']
            d=scope/label
            p=receipt['cases'][label]
            raw_tx,raw_rx,producer=(read(d/name) for name in ('TX.bin','RX.bin','PRODUCER.json'))
            require(raw_tx['params']['arguments']==row['arguments'],'actual_offline_real_public_parameters_changed')
            source[label]=grade_case_entry(arm,label,scope,raw_tx,raw_rx,producer,cap,p['elapsed_ns'],truth,proof,source,p['actual_rasters'])
            pins[label]={name:pin(d/name) for name in ('TX.bin','RX.bin','PRODUCER.json')}
            views=[x['view'] for x in source[label]['constructed_frames']] if p['actual_rasters'] else []
            require([x['view'] for x in p['raster_events']]==views
                    and pins[label]['TX.bin']['bytes']==p['request_bytes'] and pins[label]['RX.bin']['bytes']==p['response_bytes'],
                    'full_case_software_evidence_raster_event_count_or_raw_bytes_drift')
        require(sum(x['actual_rasters'] for x in source.values())==9,'offline_shared_entry_did_not_grade_all_physical_frames')
        report[arm]={'closed_software_receipt':pin(scope/'RESULT.json'),'reopened_capture':pin(scope/'CAPTURE.json'),
                     'raw_case_evidence':pins,'formal_case_results':source,
                     'actual_public_header':headers,'tool_directory_sha256':old.fingerprint(tools),
                     'actual_software_runtime':identity}
    if len(arm_names)==2:
        compare({**report['A'],'cases':report['A']['formal_case_results']},
                {**report['B'],'cases':report['B']['formal_case_results']})
    return {'passed':True,'scope':'software qualification with actual public case packets; no owned Blender launches',
            'arms':report,'offline_actual_rasters':9*len(arm_names),
            'before_freeze_check':'type conversion at the derived camera-point comparison was fixed during offline proof. No original raster, fixture or formal execution was rerun.',
            'formal_Blender':0,'models':0,'audit_script':pin(__file__)}


def companion_thick_evidence(probe,independent,corners,direction):
    selected=probe['thick_stage']['candidates'][probe['chosen_candidate']]
    sections=independent['sections']
    require(selected['object_index']==independent['wall_index']
            and set(selected['near_vertex_indices'])==set(sections[0]['vertex_indices'])
            and set(selected['far_vertex_indices'])==set(sections[-1]['vertex_indices']),
            'old_thick_companion_not_bound_to_both_true_current_native_mouths')
    actual=prior.ray_section_hits(centroid(corners),old.rational_point(direction),[sections[0],sections[-1]])
    offered=[selected['near_point_world_m'],selected['far_point_world_m']]
    require(np.allclose(np.asarray(actual,dtype=float),offered,rtol=0,atol=ATOL),
            'old_thick_companion_camera_not_its_actual_two_world_apertures')
    return {'prior_thick_native_proposal':offered}



def rectangular_evidence(probe,independent,capture,direction,has_witness):
    stage=probe.get('rectangular_stage')
    require(type(stage) is dict,'actual_rectangular_path_missing')
    selected=stage['candidates'].get(probe['chosen_candidate'])
    if has_witness:
        require(selected and selected['object_index']==independent['wall_index'],'unbound_real_rectangular_camera_proposal')
        path=stage['paths'][selected['path_index']]
    else:
        path,=[row for row in stage['paths'] if row['object_index']==independent['wall_index']]
    parent=probe['throat_paths'][path['channel_path_index']]
    cut=independent['sections']
    shell=capture['meshes'][independent['wall_index']]
    require(path['object_index']==parent['object_index']==independent['wall_index']
            and parent['state']=='section_limit' and parent['section_reduction']['retained_station_count']==13
            and path['wall_source_triangle_indices']==independent['wall_source_rows']
            and path['layers_checked']==len(path['stations'])==15
            and path['wall_faces_checked']==112 and path['target_layer_pairs_checked']==45,
            'rectangular_boundaries_or_work_not_same_current_independent_wall_source')
    origin=old.rational_point(path['origin_world_m'])
    basis=[old.rational_point(x) for x in path['basis_world_exact']]
    require(len(basis)==3 and all(any(row) for row in basis)
            and all(old.vdot(a,b)==0 for a,b in itertools.combinations(basis,2))
            and basis[2][1]>0 and not basis[2][0] and not basis[2][2]
            and origin in cut[0]['corners_world_m'],'reported_exact_basis_not_actual_forward_channel')
    dual=[tuple(v/old.vdot(d,d) for v in d) for d in basis]
    checked=[]
    for i,(station,actual) in enumerate(zip(path['stations'],cut,strict=True)):
        ids=station['source_vertex_indices']
        require(len(ids)==4 and set(ids)==set(actual['vertex_indices']),'wrong_current_rectangle_vertex_order_set')
        xyz=[old.rational_point(shell['vertices'][v]) for v in ids]
        points=[tuple(old.vdot(d,old.vsub(q,origin)) for d in dual) for q in xyz]
        lower_u,upper_u=sorted({p[0] for p in points})
        lower_v,upper_v=sorted({p[1] for p in points})
        limits=(lower_u,upper_u,lower_v,upper_v)
        z,={p[2] for p in points}
        require(z==Fraction(station['depth_exact']) and tuple(map(Fraction,station['uv_bounds_exact']))==limits
                and [p[:2] for p in points]==[(lower_u,lower_v),(upper_u,lower_v),(upper_u,upper_v),(lower_u,upper_v)],
                'canonical_rectangle_projection_not_tight_in_original_geometry/'+str(i))
        scale=basis[2][1]
        checked.append({'depth':actual['depth'],
                        'bounds':tuple(tuple(sorted(old.vdot(p,axis)*scale for p in xyz)[::3]) for axis in dual[:2])})
    slopes=line_bounds(independent['source_corners'],[tuple(v*basis[2][1] for v in d) for d in dual[:2]],checked)
    expected=tuple(tuple(v for v,_ in row['full_target']) for row in slopes)
    returned=tuple(tuple(map(Fraction,row)) for row in path['whole_target_slope_bounds_exact'])
    require(expected==returned,'reported_full_target_angular_intervals_not_independently_exact')
    # Check geometrically changing cut count from actual oriented slab boundaries, not layer cardinality alone.
    slopes_of_sides=[tuple((r-l)/(b['depth']-a['depth']) for pair,other in zip(a['bounds'],b['bounds'],strict=True)
                                                       for l,r in zip(pair,other,strict=True))
                     for a,b in itertools.pairwise(checked)]
    require(sum(a!=b for a,b in itertools.pairwise(slopes_of_sides))==path['true_internal_stations']==13,
            'rectangular_path_did_not_keep_all_13_real_changing_interiors')
    if not has_witness:
        require(path['state']=='no_common_slope' and any(lo>=hi for lo,hi in expected)
                and not any(c['object_index']==independent['wall_index'] for c in stage['candidates'].values())
                and any(b['possibly_one_ray'][0][0]>b['possibly_one_ray'][1][0] for b in independent['bounds']),
                'rectangular_constriction_must_not_emit_false_candidate')
        return {'real_path_has_no_possible_line':True,'raw_stage':stage}
    actual=old.rational_point(direction)
    components=[old.vdot(actual,q) for q in dual]
    selected_slopes=[p/components[2] for p in components[:2]]
    declared=list(map(Fraction,selected['checked_camera_slopes_exact']))
    require(path['state']=='slope_window' and components[2]>0
            and all(lo<t<hi and lo<d<hi and abs(float(t-d))<=ATOL
                    for (lo,hi),t,d in zip(expected,selected_slopes,declared,strict=True)),
            'final_actual_camera_outside_exact_current_whole_triangle_window')
    original_source=independent['source_corners']
    actual_crossings=prior.ray_section_hits(centroid(original_source),actual,cut)
    for triangle_corner in original_source:
        prior.ray_section_hits(triangle_corner,actual,cut)
    claimed=[selected['near_point_world_m'],*selected['section_points_world_m'],selected['far_point_world_m']]
    require(len(claimed)==15 and np.allclose(claimed,np.asarray(actual_crossings,dtype=float),rtol=0,atol=ATOL),
            'rectangle_candidate_did_not_cross_all_actual_retained_planes')
    return {'actual_all_target_corners_pass_real_wall_domain':True,
            'corrected_path_all_sections':len(cut),'raw_stage':stage}



def channel_probe(arm,label,work,stages,second):
    stage_name='focus_view_direction_selection'
    counts=('focus_view_probe_views','focus_aperture_probe_views','focus_thick_aperture_probe_views',
            'focus_channel_throat_probe_views','focus_side_channel_probe_views','focus_rectangular_channel_probe_views')
    samples=tuple(key.replace('views','samples') for key in counts)
    if second is None:
        require(all(work.get(k,0)==0 for k in (*counts,*samples)) and stage_name not in stages,
                'new_selection_outside_cold_unresolved_first_frame/'+label)
        return {'views':0,'samples':0,'selection_ns':0,'thin_aperture_views':0,'thick_aperture_views':0,
                'channel_throat_views':0,'side_channel_views':0,'rectangular_channel_views':0}
    p=stages[stage_name]
    votes,poses,choice=p['votes'],p['directions_world'],p['chosen_candidate']
    fixed=set(thin.OLD_DIRECTIONS)
    families=tuple({key:v for key,v in votes.items() if key.startswith(prefix)}
                   for prefix in ('APERTURE_','THICK_APERTURE_','CHANNEL_THROAT_','SIDE_CHANNEL_','RECTANGULAR_CHANNEL_'))
    actual=(len(votes),*map(len,families))
    require(p['grid_size']==8 and set(votes)==fixed.union(*(v.keys() for v in families))
            and set(votes)<=set(poses) and all(type(v) is int and 0<=v<=64 for v in votes.values())
            and all(work.get(key,0)==n and work.get(s,0)==64*n
                    for key,s,n in zip(counts,samples,actual,strict=True))
            and all(n<=16 for n in actual[1:]) and actual[0]<=73 and sum(actual[-3:])<=16
            and work['focus_tilt_probe_views']==16 and work['focus_tilt_probe_samples']==1024
            and choice in votes and choice==max(votes,key=votes.__getitem__)
            and np.allclose(poses[choice],second['target_to_eye_unit'],rtol=0,atol=ATOL),
            'physical_second_pose_or_old_or_new_quota_disagree/'+label)
    channel = p.get('channel_throat',{})
    if channel:
        caps={'scanned_faces':32768,'channels':8,'compatible_channels':8,'proposed_directions':16}
        require(all(type(channel[k]) is int and 0<=channel[k]<=cap for k,cap in caps.items())
                and all(type(channel[k]) is int and channel[k]>=0 for k in ('proposal_ns','probe_ns'))
                and channel['probe_views']==len(families[2])
                and channel['probe_samples']==len(families[2])*64
                and all(len(row['sections'])<=12 and all(len(s['boundary_source_edges'])<=32
                        for s in row['sections']) for row in channel['paths']),
                'existing_channel_triangle_plane_or_probe_quota_exceeded/'+label)
    else:
        require(not families[2],'prior_channel_probes_without_actual_stage')
    side=p.get('side_channel')
    older={k:v for k,v in votes.items() if k not in families[3] and k not in families[4]}
    if side is None:
        require(not families[3],'side_probes_without_actual_stage')
    else:
        require(not any(older.values()) and side['method']=='exact_projected_wall_subtraction'
                and side['minimum_angular_clearance']==2**-30
                and side['probe_views']==len(families[3])
                and side['probe_samples']==len(families[3])*64
                and side['probe_views']<=side['proposed_directions']==len(side['candidates'])
                and set(families[3])<=set(side['candidates'])
                and side['proposed_directions']+len(families[2])<=16
                and all(type(side[k]) is int and side[k]>=0 for k in ('proposal_ns','probe_ns'))
                and 0<=side['projected_wall_triangles']<=128 and 0<=side['cell_triangle_checks']<=512
                and side['projected_wall_triangles']==sum(x['projected_wall_triangles'] for x in side['paths'])
                and side['cell_triangle_checks']==sum(x['cell_triangle_checks'] for x in side['paths'])
                and all(0<=x['final_blocks']<=x['peak_blocks']<=64
                        and 0<=x['edge_on_triangles']<=x['projected_wall_triangles']
                        for x in side['paths'])
                and all(sum(y['path_index']==i for y in side['candidates'].values())<=4
                        for i in range(len(side['paths']))),
                'side_wall_fragments_cell_checks_or_sparse_quota_violation/'+label)
    selected=None if not side else side['candidates'].get(choice)
    if arm=='B' and label=='k24':
        require(choice in families[2] and votes[choice]>0 and p['reason']=='channel_throat_probe_ahead'
                and not side and not families[3],'actual_qualified_second_eye_not_old_channel_path/'+label)
    rectangle=p.get('rectangular_channel')
    rect_family=families[4]
    if rectangle is None:
        require(not rect_family,'new_actual_views_without_rectangular_stage')
    else:
        require(arm=='B' and not any(v for k,v in votes.items() if k not in rect_family)
                and rectangle['probe_views']==len(rect_family)
                and rectangle['probe_samples']==64*len(rect_family)
                and rectangle['probe_views']<=len(rectangle['candidates'])<=rectangle['proposed_directions']
                and set(rect_family)<=set(rectangle['candidates'])
                and rectangle['numeric_direction_rejections']<=rectangle['proposed_directions']
                and rectangle['proposed_directions']<=16
                and 0<=rectangle['wall_faces_checked']<=rectangle['wall_faces_admitted']<=512
                and all(0<=q['layers_checked']<=24 and 0<=q['target_layer_pairs_checked']<=3*q['layers_checked']
                        for q in rectangle['paths'])
                and all(rectangle[k]==sum(q[k] for q in rectangle['paths'])
                        for k in ('wall_faces_checked','layers_checked','target_layer_pairs_checked'))
                and all(sum(c['path_index']==i for c in rectangle['candidates'].values())<=3
                        for i in range(len(rectangle['paths'])))
                and all(type(rectangle[k]) is int and rectangle[k]>=0 for k in ('proposal_ns','probe_ns')),
                'actual_rectangle_layers_slope_camera_quota_or_old_priority_drift/'+label)
    if arm=='B' and label=='h13':
        require(choice in rect_family and votes[choice]>0 and p['reason']=='rectangular_channel_probe_ahead',
                'new_main_fixture_missed_the_required_bounded_rectangular_view')
    if label=='v71':
        require(choice in (set(families[1])|set(rect_family)) and votes[choice]>0
                and p['reason'] in ('thick_aperture_probe_ahead','rectangular_channel_probe_ahead'),
                'valid_companion_second_eye_did_not_keep_qualified_current_candidate')
    if label in ('v72','SEALED') or arm=='A' and label=='h13':
        require(choice=='NORMAL' and not any(votes.values()),
                'negative_or_fixed_A_path_has_unexpected_success_vote/'+label)
    return {'views':len(votes),'samples':len(votes)*64,'votes':votes,'directions_world':poses,
            'chosen_candidate':choice,'selection_ns':old.interval(p,stage_name)[2],
            'thin_aperture_views':actual[1],'thick_aperture_views':actual[2],
            'channel_throat_views':actual[3],'channel_throat_samples':actual[3]*64,
            'throat_state':channel.get('state'),'throat_stage':channel,'thick_stage':p.get('thick_aperture',{}),'throat_paths':channel.get('paths',[]),
            'side_channel_views':actual[4],'side_channel_samples':actual[4]*64,
            'side_paths':[] if not side else side['paths'],'side_stage':side,'selected_proposal':selected,
            'rectangular_stage':rectangle,'rectangular_channel_views':actual[5],
            'rectangular_channel_samples':actual[5]*64}




def verify_raw_controls(root,cfg):
    here=root/'preflight/rectangular_channel_product_controls'
    files={name:pin(here/name) for name in
           ('DIRECTED_GEOMETRY_CONTROLS.json','FACE_ORDER_INPUT.json','B_full.stdout','B_full.process.json')}
    require(all(row in cfg['inputs'] for row in files.values()),'directed_geometry_controls_not_frozen')
    control,permutation,replayed,process=(read(row['path']) for row in files.values())
    require(process['return_code']==0 and replayed['proof']==control['observed'],'control_did_not_close_or_records_differ')
    observed=control['observed']
    raw=control['raw']
    for label in ('cross_layer_face_order_and_cycle','non_axis_orthogonal','reverse_entire_wall_winding'):
        check=observed[label]
        require(check['path']['state']=='slope_window' and check['example']
                and check['stats']['layers_checked']==15 and check['stats']['wall_faces_checked']==112,
                'valid_current_orthogonal_case_not_certified/'+label)
    for label,state in (
            ('all_coplanar_splits','unsupported_rectangle'),('rotated_middle_rectangle','unsupported_rectangle'),
            ('malformed_duplicate_triangle','unsupported_wall_strip'),('inconsistent_winding','unsupported_wall_strip'),
            ('twisted_wall_indices','unsupported_wall_strip'),('degenerate_target','unsupported_target'),
            ('true_middle_closure','no_common_slope'),('layer_bound_too_many','layer_limit')):
        check=observed[label]
        require(check['path']['state']==state and check['example'] is None,'unsupported_boundary_could_publish_camera/'+label)
    degenerate=tuple(old.rational_point(p) for p in raw['degenerate_target']['target'])
    require(not any(vector_triangle(degenerate)),'degenerate_target_control_was_nonzero_area')
    dup=[tuple(sorted(f)) for f in raw['malformed_duplicate_triangle']['faces']]
    require(len(dup)!=len(set(dup)),'malformed_duplicate_control_has_no_duplicate_wall_row')
    require(len(raw['layer_bound_equal']['vertices'])==96 and len(raw['layer_bound_too_many']['vertices'])==100
            and observed['layer_bound_equal']['path']['state']=='slope_window'
            and observed['layer_bound_equal']['stats']['layers_checked']==24,
            'native_24_25_layer_boundary_not_qualified_exactly')
    for label in ('exact_layer_work_cap','exact_wall_face_cap'):
        check=observed[label]
        require(check['cap_passed'] and check['cap_rejected'],'actual_exact_cap_boundary_not_exercised/'+label)
    for label in ('focus_before_rectangular_channel_proposal','focus_rectangular_channel_wall_faces',
                  'focus_rectangular_channel_layers','focus_rectangular_channel_constraints'):
        require(type(observed[label]['callbacks']) is int and observed[label]['callbacks']>0,'actual_inner_matching_deadline_not_reached/'+label)
    for label,state in (('layer_cap','layer_limit'),('wall_face_cap','wall_face_limit')):
        item=replayed['cases'][label]
        require(item['status']=='unknown' and item['rasters']==['SCENE','FOCUS']
                and [f['pixels'] for f in item['images']]==[0,0]
                and item['stage']['rectangular_channel']['state']==state,
                'real_public_guard_returned_false_frame_or_changed_limits/'+label)
    require(replayed['cases']['cap_recovery']['status']=='complete'
            and replayed['cases']['cap_recovery']['images'][1]['pixels']>=THRESHOLD,
            'same_closed_capture_not_recovered_after_injected_bounds')
    prior_raw,_=archived_known(root,buffers=False)
    original=prior_raw['h13']
    _,before=old.named(original['capture'],'Shell')
    _,after=old.named(permutation['capture'],'Shell')
    require(permutation['arguments']==original['arguments'] and before['vertices']==after['vertices']
            and before['faces']!=after['faces']
            and Counter(min(tuple(f[i:]+f[:i]) for i in range(3)) for f in before['faces'])
            ==Counter(min(tuple(f[i:]+f[:i]) for i in range(3)) for f in after['faces'])
            and replayed['cases']['source_face_permutation']['images']==replayed['cases']['h13']['images'],
            'actual_source_face_permutation_not_same_rendered_reference')
    return {'files':files,'actual_supported_and_refused':len(observed),'native_face_permutation_same_raster':True}


def verify_offline_controls(root,cfg,source_sha):
    def verified_pin(row):
        require(pin(row['path'])==row,'actual_candidate_receipt_not_same_frozen_file')
        return read(row['path'])

    offline=pin(root/'preflight/OFFLINE_FULL_CASE_QUALIFICATION_AB.json')
    require(offline in cfg['inputs'],'updated_stage_not_qualified_in_full_same_case_scorer')
    tested=verified_pin(offline)
    require(tested['passed'] and tested['audit_script']==pin(__file__)
            and tested['offline_actual_rasters']==18 and tested['formal_Blender']==tested['models']==0
            and set(tested['arms'])=={'A','B'},'actual_outcomes_have_not_prevalidated_same_formal_case_entry')
    for arm,data in tested['arms'].items():
        require(set(data['formal_case_results'])==set(ORDER)
                and sum(x['actual_rasters'] for x in data['formal_case_results'].values())==9,
                'offline_full_case_raster_inventory_changed/'+arm)
    deadline=verified_pin(cfg['deadline_control'])
    require(deadline['passed'] and deadline['identity']==source_sha and deadline['zero_blender'] and deadline['zero_models']
            and deadline['real_process_exit']==0 and deadline['capture_generation_increased']
            and deadline['frames_by_id']=={'expires_after_scene':['SCENE'],'recovered':['FOCUS'],'same_request':[],
                                          'next_generation':['SCENE','FOCUS'],'next_generation_warm':[]}
            and deadline['expiry']['budget_stage']=='focus_before_rectangular_channel_proposal',
            'actual_new_path_deadline_generation_and_warm_recovery_not_preserved')
    regression=verified_pin(cfg['regression'])
    counts={'k24':34162,'d27':34545,'h12':34163}
    require(regression['passed'] and regression['runtime_source_sha256']==source_sha and regression['raster_count']==6
            and regression['zero_Blender'] and regression['zero_models'] and set(regression['cases'])==set(counts),
            'prior_old_scope_actual_installed_qualification_identity_changed')
    for label,count in counts.items():
        row=regression['cases'][label]
        require(row['same_pose_images_arrays_and_nearest'] and row['actual_rasters']==2 and row['worker_exit']==0
                and row['pixels']==count,'qualified_original_case_not_maintained/'+label)
    return deadline,cfg['regression'],{'same_formal_case_preflight':offline,'raw_geometry_controls':verify_raw_controls(root,cfg)}


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda x:Path(x).resolve(strict=True))
    cli.add_argument('phase',choices=('A','AB','calibrate','offline-A','offline-AB'))
    cli.add_argument('output',type=Path)
    args=cli.parse_args()
    bind_prior(args.root)
    try:
        if args.phase=='calibrate':
            result=calibrate(args.root)
        elif args.phase.startswith('offline-'):
            result=offline_cases(args.root,args.phase.removeprefix('offline-'))
        else:
            result=run(args.root,args.phase)
    except (KeyError,IndexError,TypeError,ValueError,OSError,StopIteration,NameError) as exc:
        result={'passed':False,'phase':args.phase,'error':f'{type(exc).__name__}: {exc}'}
    with args.output.open('x',encoding='utf8',newline='\n') as f:
        json.dump(result,f,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)
        f.write('\n')
    print(json.dumps(pin(args.output)))
    if not result['passed']:
        print(result['error'])
        raise SystemExit(1)


if __name__=='__main__':
    main()

