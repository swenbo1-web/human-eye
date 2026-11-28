"""Grade physical thick-aperture evidence against original Blender arrays and public MCP."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import importlib.util
import itertools
import json
from pathlib import Path

import numpy as np

PREVIOUS = Path(__file__).resolve().parents[1] / 'm4_nearest_focus_aperture_move_001' / 'grade.py'
PREVIOUS_SHA = '46d2a30bd40cc98af4536e4a1b7680d1d7c29911da5d64ec44c68c7173a0b03c'
spec = importlib.util.spec_from_file_location('original_aperture_grade', PREVIOUS)
thin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(thin)
old, slit = thin.old, thin.slit
pin, require, read = old.pin, old.require, old.read
require(pin(PREVIOUS)['sha256']==PREVIOUS_SHA,'prior_aperture_grader_changed')

BATCH = 'M4-NEAREST-FOCUS-THICK-APERTURE-001'
PLAN_SHA = 'd4d009aff35bc7314cd24056624478178cadc68155da6165df7dc7524010c55f'
A_COMMIT = 'fad536aedc34f10d0cb174ddf03910917089d675'
A_RUNTIME = 'acee5c0318e4d308a36244e28be57372b367f71e63b11978e76647f11d103736'
A_WHEEL = 'a1c98955805b8b7a0d467a2a3f7bfff64f29834068d7e7d4d733a11126951ada'
W1_SHA = '2c7484f0a87f44245ab765b3455abadaa93ee662b6c749ea7547ba83323ff6c0'
W1_A_SHA = 'ecfb1b8a1726a5e5a3b9674bc5524ac7965a4dc7bc1bcccc468439927989f280'
W1_CAL_SHA = 'ce1c0ba59a5fd2fd25799bf9b7a6acedb30685862c2beac9f96bea1bd865a7f2'
CORE = ('w1','SHIFTED')
PRIMARY = (*CORE,'INCOMPATIBLE','VISIBLE','SEALED')
ORDER = ('w1','w1_WARM','w1_NO_IMAGE',*PRIMARY[1:])
THRESHOLD = 16
ATOL = 2e-12


def prior_run(root):
    return root.parent/'M4-NEAREST-FOCUS-APERTURE-MOVE-001'


def edge_set(rows):
    return {tuple(sorted((a,b))) for a,b in zip(rows,rows[1:]+rows[:1],strict=True)}


def polygon_contains(point,corners,strict=False):
    """Exact crossings on the actual coplanar ring, also for nearly collinear support vertices."""
    crossing=False
    x,y=point[:2]
    for a,b in zip(corners,corners[1:]+corners[:1],strict=True):
        collinear=thin.cross2(a,b,point)==0
        if collinear and min(a[0],b[0])<=x<=max(a[0],b[0]) and min(a[1],b[1])<=y<=max(a[1],b[1]):
            return not strict
        if (a[1]>y)!=(b[1]>y):
            x_at=a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1])
            if x_at>x:
                crossing=not crossing
    return crossing


def rings(boundary):
    adjacency=defaultdict(set)
    for a,b in boundary:
        adjacency[a].add(b)
        adjacency[b].add(a)
    require(adjacency and all(len(v)==2 for v in adjacency.values()),'coplanar_face_patch_does_not_close')
    unseen=set(adjacency)
    out=[]
    while unseen:
        start=min(unseen)
        ring=[start]
        previous,current=None,start
        while True:
            next_vertex=min(adjacency[current]-{previous})
            if next_vertex==start:
                break
            require(next_vertex not in ring,'boundary_does_not_return_to_origin_once')
            ring.append(next_vertex)
            previous,current=current,next_vertex
        require(len(ring)>=3,'nonpolygon_boundary')
        unseen.difference_update(ring)
        out.append(ring)
    return out


def recover_mouths(shell,target_plane):
    """Use the two actual coplanar roofs and bridged crease edges of the frozen horizontal shells."""
    vertices=[old.rational_point(v) for v in shell['vertices']]
    faces=shell['faces']
    incident=Counter(edge for f in faces for edge in edge_set(f))
    require(incident and all(count==2 for count in incident.values()),'actual_shell_not_closed_two_manifold')
    planes=defaultdict(list)
    for face in faces:
        zs={vertices[i][2] for i in face}
        if len(zs)==1 and next(iter(zs))>target_plane:
            planes[next(iter(zs))].append(face)
    require(len(planes)==2,'roof_requires_exactly_two_actual_coplanar_slabs')
    mouths={}
    for key,level in zip(('inner','outer'),sorted(planes),strict=True):
        edges=Counter(edge for f in planes[level] for edge in edge_set(f))
        require(all(k in (1,2) for k in edges.values()),'invalid_same_plane_face_incidence')
        loops=[(ring,[vertices[i] for i in ring]) for ring in rings(edge for edge,c in edges.items() if c==1)]
        require(len(loops)==2,'actual_roof_does_not_contain_one_interior_loop')
        (ring,hole),(_,perimeter)=sorted(loops,key=lambda row:abs(thin.area_twice(row[1])))
        require(abs(thin.area_twice(hole))>0 and all(polygon_contains(v,perimeter,strict=True) for v in hole),
                'inner_loop_not_inside_actual_roof_perimeter')
        mouths[key]={'vertex_indices':ring,'corners_world_m':hole,'plane_z_m':level}
    inner,outer=mouths['inner'],mouths['outer']
    a,b=(set(m['vertex_indices']) for m in mouths.values())
    sided=[(i,f) for i,f in enumerate(faces) if set(f)<=a|b and a.intersection(f) and b.intersection(f)]
    require(sided,'no_actual_sidewall_between_two_opening_rims')
    side_edges=Counter(edge for _,f in sided for edge in edge_set(f))
    require({edge for edge,count in side_edges.items() if count==1}==
            edge_set(inner['vertex_indices'])|edge_set(outer['vertex_indices'])
            and all(count in (1,2) for count in side_edges.values()),
            'sidewall_boundary_not_the_both_actual_mouths')
    seen={sided[0][0]}
    union=edge_set(sided[0][1])
    pending=dict(sided[1:])
    while pending:
        additions=[i for i,f in pending.items() if union.intersection(edge_set(f))]
        require(additions,'double_mouth_does_not_share_one_connected_sidewall')
        for i in additions:
            union.update(edge_set(pending.pop(i)))
            seen.add(i)
    return mouths,sorted(seen)


def ray_hits_triangle(point,direction,face):
    a,b,c=face
    n=old.vcross(old.vsub(b,a),old.vsub(c,a))
    if not any(n):
        return False
    origin=old.vdot(n,old.vsub(a,point))
    part=old.vdot(n,direction)
    if part:
        offset=origin/part
        if offset<=0:
            return False
        at=tuple(x+offset*d for x,d in zip(point,direction,strict=True))
        return old.on_triangle(at,face)
    if origin:
        return False
    # A coplanar ray must satisfy every triangle edge interval at one positive t.
    low,high=Fraction(0),None
    for x,y in zip(face,face[1:]+face[:1],strict=True):
        edge=old.vsub(y,x)
        slope=old.vdot(n,old.vcross(edge,direction))
        value=old.vdot(n,old.vcross(edge,old.vsub(point,x)))
        if slope>0:
            low=max(low,-value/slope)
        elif slope<0:
            bound=-value/slope
            high=bound if high is None else min(high,bound)
        elif value<0:
            return False
    return high is None or high>0 and low<=high


def two_mouth_ray(point,direction,mouths,capture,target_index,winner):
    hits={}
    for key,mouth in mouths.items():
        hit=thin.at_plane(point,direction,mouth['plane_z_m'])
        require(hit is not None and polygon_contains(hit,mouth['corners_world_m'],strict=True),
                'anchor_ray_misses_actual_'+key+'_mouth')
        hits[key]=list(map(float,hit))
    require(hits['inner'][2]<hits['outer'][2] and direction[2]>0,'actual_ray_intersection_order_invalid')
    display=thin.side_map(capture)
    tested=0
    for oid,mesh in enumerate(capture['meshes']):
        if not display[mesh['object_id']]:
            continue
        vertices=[old.rational_point(v) for v in mesh['vertices']]
        for row,indices in enumerate(mesh['faces']):
            if (oid,row)==(target_index,winner):
                continue
            tested+=1
            require(not ray_hits_triangle(point,direction,[vertices[i] for i in indices]),
                    'raw_sample_ray_intersects_actual_displayed_wall/'+mesh['name']+'/'+str(row))
    return {'entry_points_world_m':hits,'displayed_triangle_tests':tested}


def prove_incompatible(corners,mouths):
    """No ray can visit both mouths from anywhere on the source triangle, even using generous x bounds."""
    sx=[p[0] for p in corners]
    h=corners[0][2]
    slopes={}
    for key,m in mouths.items():
        xx=[p[0] for p in m['corners_world_m']]
        dz=m['plane_z_m']-h
        slopes[key]=((min(xx)-max(sx))/dz,(max(xx)-min(sx))/dz)
    i,o=(slopes[k] for k in ('inner','outer'))
    require(i[1]<o[0] or o[1]<i[0],'incompatible_angular_intervals_are_not_disjoint')
    return {name:list(map(str,values)) for name,values in slopes.items()}


def report_mouths(mouths):
    return {key:{'vertex_indices':m['vertex_indices'],'plane_z_m':str(m['plane_z_m']),
                 'corners_world_m':[list(map(str,c)) for c in m['corners_world_m']]} for key,m in mouths.items()}


def calibrated_old_w1(root,positive=True):
    archive=prior_run(root)/'review/admin/thick'
    source=pin(archive/'holdout_inputs/w1.json')
    failure_pin=pin(archive/'HOLDOUT_A.json')
    positive_pin=pin(archive/'HOLDOUT_CAL.json')
    require([x['sha256'] for x in (source,failure_pin,positive_pin)]==[W1_SHA,W1_A_SHA,W1_CAL_SHA],
            'original_administrator_thick_receipts_changed')
    frozen=read(source['path'])
    capture=frozen['capture']
    oid,target=old.named(capture,'Piece')
    _,shell=old.named(capture,'Block')
    z=old.source_triangle(target,0)[0][2]
    mouths,_=recover_mouths(shell,z)
    require(mouths['outer']['plane_z_m']-mouths['inner']['plane_z_m']==Fraction(1,16),
            'archived_calibration_roof_thickness_changed')
    receipt={'source':source,'failure':failure_pin,'positive_calibration':positive_pin}
    if positive:
        a=archive/'holdout_runs/A/w1'
        tx,rx,producer=(read(a/n) for n in ('REQUEST.json','RESPONSE.json','PRODUCER.json'))
        require(tx['params']['arguments']==frozen['arguments'],'archived_unchanged_request_lost')
        body,images=old.public_payload(rx)
        _,nearest=old.audit_nearest(capture,producer,body,'Piece','Reference',0)
        verified=[old.audit_frame(a,f,capture,producer,oid,0) for f in producer['constructed_frames']]
        sample=body['facts']['focus']['sample']
        original=read(failure_pin['path'])['w1']
        require(body['status']=='unknown' and 'sampled_pixel' not in sample and len(images)==1
                and old.hash_bytes(images[0])==producer['frames'][0]['image_sha256']
                and [f['winning_source_pixels'] for f in verified]==original['source_pixels']==[0,0],
                'actual_archived_zero_anchor_does_not_agree_with_buffer_or_wire')
        c=archive/'holdout_runs/CAL/w1'
        built=read(c/'CALIBRATION.json')
        anchor=built['sample']['sampled_pixel']
        frame=built['frame']
        success=old.audit_frame(c,frame,capture,producer,oid,0,anchor)
        require(success['winning_source_pixels']==read(positive_pin['path'])['w1']['frame']['selected_pixels']==47449
                and built['work']['raster_attempts']==1,'actual_archived_positive_pixels_changed')
        d,view,projection=old.verify_pose(frame)
        with np.load(success['NPZ']['path'],allow_pickle=False) as f:
            point=old.pixel_points(np.asarray([anchor['row']]),np.asarray([anchor['column']]),
                                   f['depth'],view,projection)[0]
        rays=two_mouth_ray(old.rational_point(point),old.rational_point(d),mouths,capture,oid,0)
        receipt.update(failure_wire=[pin(a/x) for x in ('REQUEST.json','RESPONSE.json','PRODUCER.json')],
                       failure_buffers=verified,original_nearest=nearest,
                       positive_frame=success,positive_anchor=anchor,positive_ray=rays,
                       mouths=report_mouths(mouths),positive_capture_wire=pin(c/'CALIBRATION.json'))
    return frozen,receipt


def live_truth(capture,native,truth,archived):
    require(capture['unit']=='m' and capture['coordinate_frame']=='world' and capture['source']=='blender'
            and native['scale_length']==1 and capture['host_identity']['capture_scope']=='complete_scene_meshes',
            'actual_native_capture_scope_or_units_changed')
    display=thin.side_map(capture)
    require(len(capture['meshes'])==len(native['objects']) and
            {m['name'] for m in capture['meshes']}=={o['name'] for o in native['objects']},
            'reopened_current_blender_fixture_scope_changed')
    for saved in native['objects']:
        _,mesh=old.named(capture,saved['name'])
        expected=saved['evaluated']
        require(mesh['vertices']==expected['vertices_world'] and mesh['faces']==expected['triangles']
                and display[mesh['object_id']]==saved['visible'],'actual_rows_or_visibility_changed/'+mesh['name'])
    proof={}
    for label in PRIMARY:
        case=truth['cases'][label]
        winner,=case['expected_source_triangle_indices']
        oid,target=old.named(capture,case['target'])
        _,reference=old.named(capture,case['reference'])
        corners=old.source_triangle(target,winner)
        gap=old.exact_gap(target,reference,winner)
        require(winner==0 and gap==Fraction(1,16),'current_winning_face_or_025m_gap_changed/'+label)
        entry={'gap_squared_m2':str(gap)}
        if label=='w1':
            source=archived['capture']
            archived_display=thin.side_map(source)
            translation=old.rational_point(case['translation_m'])
            mapping={'Piece':case['target'],'Reference':case['reference'],'Block':case['housing']}
            for name,current in mapping.items():
                _,a=old.named(source,name)
                _,b=old.named(capture,current)
                saved,=(o for o in native['objects'] if o['name']==current)
                local=[[thin.float32(x) for x in p] for p in a['vertices']]
                translated=[[float(x+d) for x,d in zip(old.rational_point(p),translation,strict=True)]
                            for p in local]
                matrix=np.eye(4)
                matrix[:3,3]=translation
                require(a['faces']==b['faces'] and saved['evaluated']['vertices_local_m']==local
                        and translated==b['vertices'] and saved['matrix_world']==matrix.tolist()
                        and archived_display[a['object_id']]==display[b['object_id']],
                        'sealed_w1_translated_local_source_drift/'+name)
        if label in (*CORE,'INCOMPATIBLE'):
            _,shell=old.named(capture,case['housing'])
            mouths,side=recover_mouths(shell,corners[0][2])
            thickness=mouths['outer']['plane_z_m']-mouths['inner']['plane_z_m']
            require(thickness==Fraction(case['roof_thickness_m']),'roof_current_thickness_drift/'+label)
            for key,m in mouths.items():
                declared=case['mouths'][key]
                require(set(declared['vertex_indices'])==set(m['vertex_indices'])
                        and Fraction(declared['plane_z_m'])==m['plane_z_m']
                        and set(map(old.rational_point,declared['corners_world_m']))==set(m['corners_world_m']),
                        'actual_mouth_not_frozen_geometry/'+label+'/'+key)
            entry.update(mouths=mouths,sidewall_source_rows=side,roof_thickness_m=float(thickness))
            if label=='INCOMPATIBLE':
                entry['disjoint_slope_x']=prove_incompatible(corners,mouths)
            else:
                direction=old.rational_point(case['independent_nominal_direction'])
                seed=tuple(sum(p[i] for p in corners)/3 for i in range(3))
                entry['independent_ray']=two_mouth_ray(seed,direction,mouths,capture,oid,winner)
                if label=='SHIFTED':
                    mean=lambda points: tuple(sum(p[i] for p in points)/len(points) for i in range(3))
                    shift=old.vsub(mean(mouths['outer']['corners_world_m']),mean(mouths['inner']['corners_world_m']))
                    require(any(shift[:2]) and all(abs(float(x)-y)<ATOL for x,y in
                                zip(shift,case['lower_to_upper_center_delta_m'],strict=True)),
                            'lateral_offset_not_present_between_actual_mouths')
        else:
            panels={name:old.prove_panel_bound(capture,name,panel) for name,panel in case['panels'].items()}
            entry['actual_legacy_control_panels']=sorted(panels)
        proof[label]=entry
    return proof


def thick_probe(arm,label,work,stages,second):
    stage_name='focus_view_direction_selection'
    keys=('focus_view_probe_views','focus_view_probe_samples','focus_aperture_probe_views',
          'focus_aperture_probe_samples','focus_tilt_probe_views','focus_tilt_probe_samples',
          'focus_thick_aperture_probe_views','focus_thick_aperture_probe_samples')
    if second is None:
        require(all(work.get(key,0)==0 for key in keys) and stage_name not in stages,
                'proposal_or_probe_outside_unresolved_cold_first_frame/'+label)
        return {'views':0,'samples':0,'selection_ns':0,'thin_aperture_views':0,'thick_aperture_views':0}
    stage=stages[stage_name]
    votes,poses=stage['votes'],stage['directions_world']
    choice=stage['chosen_candidate']
    count,samples,aperture_views,aperture_samples,oldtilt,oldtiltsamples=(work[key] for key in keys[:6])
    thick=stage.get('thick_aperture')
    oldnames=set(thin.OLD_DIRECTIONS)
    thinvotes={key:value for key,value in votes.items() if key.startswith('APERTURE_')}
    thickvotes={key:value for key,value in votes.items() if key.startswith('THICK_APERTURE_')}
    require(stage['grid_size']==8 and set(votes)==oldnames|thinvotes.keys()|thickvotes.keys()
            and set(votes)<=set(poses) and all(type(v) is int and 0<=v<=64 for v in votes.values())
            and type(count) is type(samples) is int and count==len(votes) and samples==64*count
            and oldtilt==16 and oldtiltsamples==1024 and aperture_views==len(thinvotes)
            and aperture_samples==64*len(thinvotes) and len(thinvotes)<=16
            and choice in votes and choice==max(votes,key=votes.__getitem__)
            and all(votes[key]==0 for key in oldnames) and not any(thinvotes.values())
            and np.allclose(poses[choice],second['target_to_eye_unit'],atol=ATOL,rtol=0),
            'physical_pose_or_earlier_sparse_budget_not_reproduced/'+label)
    meta={}
    if arm=='A':
        require(thick is None and not thickvotes and choice=='NORMAL','fixed_A_used_new_thick_path')
    else:
        proposed=thick['proposed_directions']
        limits={'scanned_faces':4096,'scanned_edges':12288,'crease_edges':1024,'rims':16,
                'mouth_pairs':8,'compatible_pairs':8,'proposed_directions':16}
        require(all(type(thick[key]) is int and 0<=thick[key]<=cap for key,cap in limits.items())
                and all(type(thick[key]) is int and thick[key]>=0 for key in ('proposal_ns','probe_ns'))
                and all(len(offer[k])<=32 for offer in thick['candidates'].values()
                        for k in ('near_vertex_indices','far_vertex_indices'))
                and len(thickvotes)<=proposed==len(thick['candidates'])
                and thick['probe_views']==work[keys[6]]==len(thickvotes)
                and thick['probe_samples']==work[keys[7]]==len(thickvotes)*64,
                'geometry_or_thick_candidate_budget_exceeded/'+label)
        if label in CORE:
            require(choice in thickvotes and votes[choice]>0 and thick['compatible_pairs']>0
                    and stage['reason']=='thick_aperture_probe_ahead',
                    'qualified_2nd_frame_without_probed_thick_evidence/'+label)
        else:
            require(not any(votes.values()) and choice=='NORMAL','negative_control_false_probe_support')
        selected=thick['candidates'].get(choice)
        meta={'state':thick['state'],'selected_proposal':selected,
              'proposal_ns':thick['proposal_ns'],'thick_probe_ns':thick['probe_ns'],
              **{key:thick[key] for key in limits}}
    return {'views':count,'samples':samples,'votes':votes,'directions_world':poses,'chosen_candidate':choice,
            'selection_ns':old.interval(stage,stage_name)[2],'thin_aperture_views':len(thinvotes),
            'thick_aperture_views':len(thickvotes),'thick_aperture_samples':len(thickvotes)*64,**meta}


def proposal_agrees(probe,independent,capture,case,corners,actual_direction):
    mouths=independent['mouths']
    shell_index,_=old.named(capture,case['housing'])
    proposal=probe['selected_proposal']
    require(proposal['object_index']==shell_index,'proposal_not_from_actual_shell')
    seed=np.asarray([sum(c[i] for c in corners)/3 for i in range(3)],dtype=np.float64)
    for key,prefix in (('inner','near'),('outer','far')):
        mouth=mouths[key]
        point=old.rational_point(proposal[prefix+'_point_world_m'])
        require(set(proposal[prefix+'_vertex_indices'])==set(mouth['vertex_indices'])
                and abs(float(point[2]-mouth['plane_z_m']))<ATOL
                and polygon_contains(point,mouth['corners_world_m'],strict=True),
                'proposed_point_not_bound_to_actual_mouth')
        aim=np.asarray(point,dtype=np.float64)-seed
        aim/=np.linalg.norm(aim)
        require(np.allclose(aim,actual_direction,rtol=0,atol=ATOL),'real_camera_not_along_both_proposed_points')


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
    oid,nearest=old.audit_nearest(capture,producer,body,target,reference,winner)
    a,b=(old.rational_point(row) for row in nearest['points_m'])
    delta=old.vsub(b,a)
    require(nearest['distance_m']==0.25 and delta==(0,0,Fraction(-1,4)),
            'actual_nearest_directed_distance_changed/'+label)
    nearest['a_to_b_direction_world']=[0,0,-1]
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
    probe=thick_probe(arm,label,work,stages,checked[1] if not warm and not no_image and len(checked)==2 else None)
    hit=None
    if not warm and not no_image:
        if prefix=='VISIBLE':
            require(status=='complete' and first==1 and len(checked)==1,'visible_case_did_not_stop_in_first_view')
        elif prefix in ('SEALED','INCOMPATIBLE'):
            require(status=='unknown' and first is None and len(checked)==2
                    and all(f['winning_source_pixels']==0 for f in checked),'negative_control_false_evidence/'+label)
        else:
            require(len(checked)==2 and checked[0]['winning_source_pixels']==0,'core_first_view_or_cap_changed/'+label)
            if arm=='A':
                require(status=='unknown' and first is None and checked[1]['winning_source_pixels']==0
                        and checked[1]['inclination_from_face_normal_deg']<1e-9,'baseline_had_qualified_thick_frame')
            else:
                require(status=='complete' and first==2,'candidate_did_not_find_usable_two_mouth_second_eye')
                actual,view,projection=old.verify_pose(frame)
                proposal_agrees(probe,independent,capture,case,(x,y,z),actual)
                anchor=sample['sampled_pixel']
                with np.load(picked['NPZ']['path'],allow_pickle=False) as npz:
                    world=old.pixel_points(np.asarray([anchor['row']]),np.asarray([anchor['column']]),
                                           npz['depth'],view,projection)[0]
                hit=two_mouth_ray(old.rational_point(world),old.rational_point(actual),independent['mouths'],
                                  capture,oid,winner)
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
            'actual_two_mouth_ray':hit}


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
        current=audit_call(arm,label,scope,tx,rx,producer,initial,rtt,case,proof[prefix])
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
        if label.endswith('_WARM'):
            earlier=cases[prefix]
            require(current['delivered']==earlier['delivered']
                    and current['constructed_frames']==earlier['constructed_frames']
                    and current['nearest']==earlier['nearest'],'warm_frame_reloaded_different_source')
        cases[label]=current
    for key in (*CORE,'INCOMPATIBLE'):
        proof[key]['mouths']=report_mouths(proof[key]['mouths'])
    return {'passed':True,'arm':arm,'runtime_source_sha256':custody['source_sha256'],
            'product_commit':custody['candidate_commit'],'truth':proof,'cases':cases,
            'wire':pin(inventory),'ready':pin(scope/'ready.json'),'closed':pin(scope/'closed.json'),
            'output':pin(scope/'RESULT.json'),'tool_directory_sha256':old.fingerprint(tools),
            'formal_Blender':1,'model_calls':0}


def compare(a,b):
    require(a['tool_directory_sha256']==b['tool_directory_sha256'],'public_tool_catalog_changed_between_arms')
    output={}
    for label in PRIMARY:
        lhs,rhs=(arm['cases'][label] for arm in (a,b))
        first_a,first_b=(case['constructed_frames'][0] for case in (lhs,rhs))
        require(lhs['nearest']==rhs['nearest'] and first_a['view']==first_b['view']=='SCENE'
                and first_a['target_to_eye_unit']==first_b['target_to_eye_unit']
                and first_a['PNG']['sha256']==first_b['PNG']['sha256'],
                'nearest_or_first_frame_camera_changed/'+label)
        with np.load(first_a['NPZ']['path'],allow_pickle=False) as x,np.load(first_b['NPZ']['path'],allow_pickle=False) as y:
            require(all(np.array_equal(x[key],y[key]) for key in ('color','depth','owners','triangle_ids','face_patch_offsets')),
                    'first_original_scene_arrays_changed/'+label)
        output[label]={'same_first_frame_color_depth_owners_source':True,'same_nearest':True,
                       'A_first_valid_frame':lhs['first_valid_frame'],'B_first_valid_frame':rhs['first_valid_frame']}
    return output


def verify_offline_controls(root,cfg,source_sha):
    deadline_pin=cfg['deadline_control']
    require(pin(deadline_pin['path'])==deadline_pin,'actual_deadline_receipt_changed')
    deadline=read(deadline_pin['path'])
    require(deadline['passed'] and deadline['zero_blender'] and deadline['zero_models']
            and deadline['identity']==source_sha
            and deadline['frames_by_id']=={'expires_after_scene':['SCENE'],'recovered':['FOCUS'],'same_request':[]}
            and deadline['expiry']['budget_stage']=='focus_before_thick_aperture_proposal',
            'actual_deadline_recovery_not_same_thick_candidate')
    path=root/'preflight/prior_controls/RESULT.json'
    receipt=pin(path)
    require(any(x['sha256']==receipt['sha256'] and Path(x['path']).resolve()==path.resolve()
                for x in cfg['inputs']),'prior_real_thin_controls_not_frozen_in_B')
    record=read(path)
    require(record['passed'] and record['formal_Blender']==record['models']==0
            and record['raster_count']==8 and record['runtime_source_sha256']==source_sha
            and record['closed_process_exit']==0,'thin_controls_not_true_closed_same_candidate')
    for name,pixels in (('u1',88544),('u2',55834),('v1',51730),('v2',32101)):
        row=record['controls'][name]
        require(row['PNG_and_owner_source_depth_arrays_equal']
                and row['true_pixels'] in (pixels,[0,pixels])
                and row['raster_count']==2 and row['probe_views']==33
                and row['thin_aperture_views']==8 and row['thick_aperture_views']==0,
                'legacy_thin_aperture_first_supported_route_regressed/'+name)
    return deadline,receipt


def run(root,phase):
    require(root.name==BATCH and pin(root/'preflight/ADMIN_PLAN.md')['sha256']==PLAN_SHA,'wrong_frozen_batch')
    folder=root/'preflight/fixture'
    fixture={key:pin(folder/name) for key,name in (('blend','main.blend'),('truth','TRUTH.json'),
             ('requests','REQUESTS.json'),('source','CURRENT_SOURCE.json'),('asset_binding','ASSET_BINDING.json'))}
    frozen=read(root/'preflight/FROZEN_BASELINE.json')
    require(frozen['batch']==BATCH and frozen['fixture']==fixture
            and frozen['limits']=={'actual_rasters_per_request':2,'minimum_target_pixels':16,
                                  'formal_Blender':2,'model_calls':0},'closed_fixture_or_budget_changed')
    truth,corpus,native=(read(fixture[key]['path']) for key in ('truth','requests','source'))
    require(truth['asset_sha256']==fixture['blend']['sha256'] and tuple(x['label'] for x in corpus)==ORDER,
            'frozen_fixture_truth_not_bound_to_original_corpus')
    archived,source_receipt=calibrated_old_w1(root,positive=False)
    a=arm_audit(root,'A',fixture,truth,corpus,native,archived)
    if phase=='A':
        result=a
        result['baseline_blockers_observed']={key:[v['winning_source_pixels'] for v in a['cases'][key]['constructed_frames']]
                                              for key in CORE}
    else:
        cfg=read(root/'preflight/FROZEN_CANDIDATE.json')
        a_pin=cfg['baseline_audit']
        require(pin(a_pin['path'])==a_pin and read(a_pin['path'])['passed'],'prior_A_certification_changed')
        b=arm_audit(root,'B',fixture,truth,corpus,native,archived)
        pair=compare(a,b)
        deadline,legacy=verify_offline_controls(root,cfg,b['runtime_source_sha256'])
        result={'passed':True,'arms':{'A':a,'B':b},'cross_arm':pair,
                'candidate_open_sides':sum(b['cases'][label]['first_valid_frame']==2 for label in CORE),
                'declared_open_sides':len(CORE),'formal_Blender':2,'model_calls':0,
                'offline_thin_legacy':legacy,'deadline':deadline}
    result.update(fixture=fixture,archived_source=source_receipt,audit_script=pin(__file__),
                  previous_exact_frame_verifiers=[pin(PREVIOUS),pin(slit.__file__),pin(old.__file__)])
    return result


def calibrate(root):
    archived,receipt=calibrated_old_w1(root)
    native=read(root/'preflight/fixture/CURRENT_SOURCE.json')
    fixture_truth=read(root/'preflight/fixture/TRUTH.json')
    mock={'unit':'m','coordinate_frame':'world','source':'blender','host_identity':{'capture_scope':'complete_scene_meshes'}}
    mock['meshes']=[{'name':obj['name'],'object_id':obj['name'],'vertices':obj['evaluated']['vertices_world'],
                   'faces':obj['evaluated']['triangles']} for obj in native['objects']]
    mock['display_snapshot']={'objects':[{'host_id':obj['name'],'visible_get':obj['visible']} for obj in native['objects']]}
    proof=live_truth(mock,native,fixture_truth,archived)
    for label in (*CORE,'INCOMPATIBLE'):
        proof[label]['mouths']=report_mouths(proof[label]['mouths'])
    return {'passed':True,'calibration_only':True,'formal_Blender':0,'models':0,'new_rasters':0,
            'archived_original_zero_then_positive_w1':receipt,'current_reopened_fixture_replay':proof,
            'audit_script':pin(__file__),'previous_exact_frame_verifiers':[pin(PREVIOUS),pin(slit.__file__),pin(old.__file__)]}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('phase',choices=('A','AB','calibrate'))
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    try:
        result=calibrate(args.root) if args.phase=='calibrate' else run(args.root,args.phase)
    except (KeyError,IndexError,TypeError,ValueError,OSError,StopIteration) as error:
        result={'passed':False,'phase':args.phase,'error':f'{type(error).__name__}: {error}'}
    with args.output.open('x',encoding='utf8',newline='\n') as f:
        json.dump(result,f,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=2)
        f.write('\n')
    if not result['passed']:
        print(result['error'])
        raise SystemExit(1)
    print(json.dumps(pin(args.output)))

