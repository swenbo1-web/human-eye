"""Grade every channel cross-section using actual Blender geometry and bound original frames."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import importlib.util
import itertools
import json
from pathlib import Path

import numpy as np

PREVIOUS = Path(__file__).resolve().parents[1] / 'm4_nearest_focus_thick_aperture_001' / 'grade.py'
PREVIOUS_SHA = 'efd9924e24e5f40d36cadd27cd1bebbf0db57e19be65415e15bd95b869fc5d92'
spec = importlib.util.spec_from_file_location('original_thick_grade', PREVIOUS)
thick = importlib.util.module_from_spec(spec)
spec.loader.exec_module(thick)
thin, slit, old = thick.thin, thick.slit, thick.old
pin, require, read, heading = old.pin, old.require, old.read, thin.heading
require(pin(PREVIOUS)['sha256']==PREVIOUS_SHA,'prior_thick_grader_changed')
BATCH = 'M4-NEAREST-FOCUS-CHANNEL-THROAT-001'
PLAN_SHA = 'f46fbc8ac73563f02a590b4b6938e5622e573d6a31f3b991564e29575c435f65'
A_COMMIT = '6bf2f5032d17a1f75b69991558db6310a7eb15ae'
A_RUNTIME = '0a25aaed060deafe8170a2b071246a277c83ae927fee00a29b6a2667a383e170'
A_WHEEL = '1864741e328e4c81fe349758d1e829c484efb6f79510cab0ef8106090f8c5b13'
ARCHIVED_INPUTS={'h3':'0f1c24f48ce83d9077c884c03c9aa386d4dd31b5c6832a156c0e66e9446983f6',
                 'h6':'5e535cbf0096814aa84772fb25ecfeaf150fc272c18e27884aad22758dea1981'}
ARCHIVED_B_SHA='d7d920ccf74000ad5ee8202e64bea12015aead143145e6d4367f9b3a0807fb03'
ARCHIVED_CAL_SHA='30c5b5e787155dd6a768b1f2c7b4a9d98f00cc3f94b83a92b9dfa69a605da0f9'
CORE=('h3','SHIFTED_NARROW')
PRIMARY=(*CORE,'h6','VISIBLE','SEALED')
ORDER=('h3','h3_WARM','h3_NO_IMAGE',*PRIMARY[1:])
THRESHOLD=16
ATOL=2e-12


def prior_run(root):
    return root.parent/'M4-NEAREST-FOCUS-THICK-APERTURE-001'


def recover_channel(shell,target_plane):
    """Recover real annular rims, connected tube and every actual wall ring from incidence."""
    points=[old.rational_point(p) for p in shell['vertices']]
    faces=shell['faces']
    incidence=defaultdict(list)
    caps=defaultdict(list)
    for i,face in enumerate(faces):
        edges=thick.edge_set(face)
        require(len(face)==len(edges)==3,'nontriangular_channel_shell')
        for e in edges:
            incidence[e].append(i)
        levels={points[j][2] for j in face}
        if len(levels)==1 and next(iter(levels))>target_plane:
            caps[next(iter(levels))].append(i)
    require(len(caps)==2 and all(len(rows)==2 for rows in incidence.values()),
            'reopened_fixture_not_closed_with_two_cap_levels')
    cap_ids=set().union(*caps.values())
    mouths={}
    for level,ids in sorted(caps.items()):
        edge_counts=Counter(e for i in ids for e in thick.edge_set(faces[i]))
        require(all(k in (1,2) for k in edge_counts.values()),'malformed_coplanar_shell_cap')
        loops=thick.rings(e for e,count in edge_counts.items() if count==1)
        require(len(loops)==2,'shell_cap_has_no_single_interior_opening')
        inner,outer=sorted(loops,key=lambda ring:abs(thin.area_twice([points[j] for j in ring])))
        interior,perimeter=([points[j] for j in ring] for ring in (inner,outer))
        require(abs(thin.area_twice(interior))>0 and all(thick.polygon_contains(v,perimeter,strict=True)
                for v in interior),'independent_cap_interior_not_in_perimeter')
        mouths[level]=inner
    mouth_levels=sorted(mouths)
    near,far=[thick.edge_set(mouths[z]) for z in mouth_levels]
    start={f for e in near for f in incidence[e] if f not in cap_ids}
    require(start,'no_inner_wall_adjacent_to_actual_near_mouth')
    first=min(start)
    tube={first}
    pending=[first]
    while pending:
        for e in thick.edge_set(faces[pending.pop()]):
            for neighbor in incidence[e]:
                if neighbor not in cap_ids and neighbor not in tube:
                    tube.add(neighbor)
                    pending.append(neighbor)
    edges=Counter(e for f in tube for e in thick.edge_set(faces[f]))
    require(start<=tube and {e for e,n in edges.items() if n==1}==near|far
            and all(n in (1,2) for n in edges.values()),'connected_tube_boundaries_do_not_match_both_mouths')
    levels=sorted({points[i][2] for f in tube for i in faces[f]})
    require(levels[0]==mouth_levels[0] and levels[-1]==mouth_levels[-1] and 3<=len(levels)<=14,
            'missing_actual_current_interior_restriction')
    order={z:i for i,z in enumerate(levels)}
    require(all(max(order[points[i][2]] for i in faces[f])-min(order[points[i][2]] for i in faces[f])==1
                for f in tube),'interior_ring_skipped_by_channel_wall_triangle')
    sections=[]
    for z in levels:
        ring,=thick.rings(e for e in edges if all(points[i][2]==z for i in e))
        section=[points[i] for i in ring]
        require(len(ring)<=32 and abs(thin.area_twice(section))>0,'invalid_actual_interior_section')
        sections.append({'plane_z_m':z,'vertex_indices':ring,'corners_world_m':section})
    require(set(sections[0]['vertex_indices'])==set(mouths[levels[0]])
            and set(sections[-1]['vertex_indices'])==set(mouths[levels[-1]]),
            'actual_first_last_sections_not_annular_cap_mouths')
    return sections,sorted(tube)


def section_report(sections):
    return [{'plane_z_m':str(s['plane_z_m']),'vertex_indices':s['vertex_indices'],
             'corners_world_m':[list(map(str,p)) for p in s['corners_world_m']]} for s in sections]


def ray_section_hits(point,direction,sections):
    hits=[]
    for i,section in enumerate(sections):
        hit=thin.at_plane(point,direction,section['plane_z_m'])
        require(hit is not None and thick.polygon_contains(hit,section['corners_world_m'],strict=True),
                'raw_pixel_ray_misses_actual_section_'+str(i))
        hits.append(hit)
    require(direction[2]>0 and all(a[2]<b[2] for a,b in itertools.pairwise(hits)),
            'raw_actual_section_crossing_order_wrong')
    return hits


def ray_unblocked(point,direction,sections,capture,target_index,winner):
    hits=ray_section_hits(point,direction,sections)
    display=thin.side_map(capture)
    tested=0
    for oid,mesh in enumerate(capture['meshes']):
        if not display[mesh['object_id']]:
            continue
        points=[old.rational_point(v) for v in mesh['vertices']]
        for row,tri in enumerate(mesh['faces']):
            if (oid,row)==(target_index,winner):
                continue
            tested+=1
            require(not thick.ray_hits_triangle(point,direction,[points[i] for i in tri]),
                    'actual_ray_hits_displayed_shell_or_obstruction/'+mesh['name']+'/'+str(row))
    return {'entry_points_world_m':[list(map(float,p)) for p in hits],
            'actual_sections_crossed':len(hits),'displayed_triangle_tests':tested}


def prove_blocked(corners,sections):
    sx=[v[0] for v in corners]
    h=corners[0][2]
    slope=[]
    for section in sections:
        xx=[p[0] for p in section['corners_world_m']]
        dz=section['plane_z_m']-h
        require(dz>0,'section_not_forward_of_actual_target')
        slope.append(((min(xx)-max(sx))/dz,(max(xx)-min(sx))/dz))
    lo,hi=max(a for a,b in slope),min(b for a,b in slope)
    require(lo>hi and max(slope[0][0],slope[-1][0])<=min(slope[0][1],slope[-1][1]),
            'negative_must_have_incompatible_interior_not_merely_incompatible_mouths')
    return {'necessary_slope_x_intervals':[list(map(str,p)) for p in slope],
            'max_lower_bound':str(lo),'min_upper_bound':str(hi),'ends_alone_overlap':True}


def archived_known(root,buffers=True):
    base=prior_run(root)/'review/admin'
    failure,positive=(pin(base/name) for name in ('HOLDOUT_B.json','HOLDOUT_CAL.json'))
    require(failure['sha256']==ARCHIVED_B_SHA and positive['sha256']==ARCHIVED_CAL_SHA,
            'historical_approved_holdout_results_changed')
    files={key:pin(base/'holdout_inputs'/f'{key}.json') for key in ARCHIVED_INPUTS}
    require(all(files[key]['sha256']==expected for key,expected in ARCHIVED_INPUTS.items()),
            'approved_h3_or_h6_source_drift')
    sources={key:read(row['path']) for key,row in files.items()}
    report={'sources':files,'reported_old_failures':failure,'reported_positive_calibration':positive}
    if not buffers:
        return sources,report
    for label,frozen in sources.items():
        source=frozen['capture']
        oid,target=old.named(source,'Piece')
        _,shell=old.named(source,'Shell')
        corners=old.source_triangle(target,0)
        sections,rows=recover_channel(shell,corners[0][2])
        a=base/'holdout_runs/B'/label
        tx,rx,producer=(read(a/name) for name in ('REQUEST.json','RESPONSE.json','PRODUCER.json'))
        body,images=old.public_payload(rx)
        _,nearest=old.audit_nearest(source,producer,body,'Piece','Reference',0)
        expected=read(failure['path'])[label]
        observed=[old.audit_frame(a,f,source,producer,oid,0) for f in producer['constructed_frames']]
        require(tx['params']['arguments']==frozen['arguments'] and body['status']=='unknown'
                and 'sampled_pixel' not in body['facts']['focus']['sample'] and len(images)==1
                and old.hash_bytes(images[0])==producer['frames'][0]['image_sha256']
                and [f['winning_source_pixels'] for f in observed]==expected['source_pixels']==[0,0],
                'archived_known_missing_image_anchor_not_proved/'+label)
        stage=producer['stages']['focus_view_direction_selection']
        require(producer['work']['focus_thick_aperture_probe_views']==3
                and not any(stage['votes'].values()),'archived_aperture_proposal_disagrees_with_sealed_picture/'+label)
        common={'raw_public_packets':[pin(a/name) for name in ('REQUEST.json','RESPONSE.json','PRODUCER.json')],
                'zero_frames':observed,'sections':section_report(sections),'wall_source_rows':rows,
                'nearest':nearest}
        if label=='h6':
            common['no_common_direction']=prove_blocked(corners,sections)
        else:
            c=base/'holdout_runs/CAL'/label
            actual=read(c/'CALIBRATION.json')
            anchor=actual['sample']['sampled_pixel']
            frame=actual['frame']
            success=old.audit_frame(c,frame,source,producer,oid,0,anchor)
            require(success['winning_source_pixels']==read(positive['path'])[label]['frame']['selected_pixels']==29845
                    and actual['work']['raster_attempts']==1,'archived_h3_positive_not_real_actual_pixels')
            d,view,projection=old.verify_pose(frame)
            with np.load(success['NPZ']['path'],allow_pickle=False) as data:
                p=old.pixel_points(np.asarray([anchor['row']]),np.asarray([anchor['column']]),
                                   data['depth'],view,projection)[0]
            common.update(positive_frame=success,positive_anchor=anchor,
                          positive_actual_ray=ray_unblocked(old.rational_point(p),old.rational_point(d),
                                                              sections,source,oid,0),
                          positive_frame_receipt=pin(c/'CALIBRATION.json'))
        report[label]=common
    return sources,report


def live_truth(capture,native,truth,archived):
    require(capture['unit']=='m' and capture['coordinate_frame']=='world' and capture['source']=='blender'
            and native['scale_length']==1 and capture['host_identity']['capture_scope']=='complete_scene_meshes',
            'actual_native_scope_or_units_changed')
    display=thin.side_map(capture)
    require(len(capture['meshes'])==len(native['objects']) and
            {m['name'] for m in capture['meshes']}=={o['name'] for o in native['objects']},
            'reopened_current_blender_scope_changed')
    native_by_name={row['name']:row for row in native['objects']}
    for current in native['objects']:
        _,mesh=old.named(capture,current['name'])
        desired=current['evaluated']
        require(mesh['vertices']==desired['vertices_world'] and mesh['faces']==desired['triangles']
                and display[mesh['object_id']]==current['visible'],'actual_rows_or_visibility_drift/'+mesh['name'])
    proof={}
    for label in PRIMARY:
        case=truth['cases'][label]
        winner,=case['expected_source_triangle_indices']
        oid,target=old.named(capture,case['target'])
        _,reference=old.named(capture,case['reference'])
        corners=old.source_triangle(target,winner)
        gap=old.exact_gap(target,reference,winner)
        require(winner==0 and gap==Fraction(case['distance_exact_m'])**2==Fraction(1,16),
                'current_source_face_or_exact_025m_gap_changed/'+label)
        entry={'gap_squared_m2':str(gap)}
        if label in (*CORE,'h6'):
            archive=case.get('sealed_source_local_copy',case.get('authored_source_local'))
            source_pin=pin(archive['path'])
            require(source_pin['sha256']==archive['sha256'] and source_pin['bytes']==archive['bytes']
                    and (label not in ARCHIVED_INPUTS or source_pin['sha256']==ARCHIVED_INPUTS[label]),
                    'approved_known_or_authored_geometry_pin_changed/'+label)
            local=read(archive['path'])
            if label in archived:
                require(local==archived[label],'reopened_asset_local_source_not_same_sealed_holdout')
            source=local['capture']
            translation=old.rational_point(case['translation_m'])
            roles={'Piece':case['target'],'Reference':case['reference'],'Shell':case['housing']}
            old_display=thin.side_map(source)
            for name,current in roles.items():
                _,a=old.named(source,name)
                _,b=old.named(capture,current)
                saved=native_by_name[current]
                local=[[thin.float32(x) for x in p] for p in a['vertices']]
                translated=[[float(x+d) for x,d in zip(old.rational_point(p),translation,strict=True)] for p in local]
                mat=np.eye(4)
                mat[:3,3]=translation
                require(a['faces']==b['faces'] and saved['evaluated']['vertices_local_m']==local
                        and translated==b['vertices'] and saved['matrix_world']==mat.tolist()
                        and old_display[a['object_id']]==display[b['object_id']],
                        'actual_float32_local_exact_translation_or_display_changed/'+current)
            _,shell=old.named(capture,case['housing'])
            actual,wall=recover_channel(shell,corners[0][2])
            require(len(actual)==len(case['sections'])==(4 if label=='SHIFTED_NARROW' else 3),
                    'actual_channel_limit_plane_count_did_not_match_frozen_fixture')
            for observed,defined in zip(actual,case['sections'],strict=True):
                require(observed['plane_z_m']==Fraction(defined['plane_z_m'])
                        and set(observed['vertex_indices'])==set(defined['vertex_indices'])
                        and set(observed['corners_world_m'])==set(map(old.rational_point,defined['corners_world_m'])),
                        'actual_cut_differs_from_frozen_geometry')
            entry.update(sections=actual,wall_source_rows=wall,source_pin=source_pin)
            if label=='h6':
                entry['no_common_direction']=prove_blocked(corners,actual)
            else:
                direction=old.rational_point(case['independent_nominal_direction'])
                seed=tuple(sum(p[i] for p in corners)/3 for i in range(3))
                entry['independent_nominal_ray']=ray_unblocked(seed,direction,actual,capture,oid,winner)
        else:
            panels={name:old.prove_panel_bound(capture,name,panel) for name,panel in case['panels'].items()}
            entry['actual_control_panels']=sorted(panels)
        proof[label]=entry
    return proof


def channel_probe(arm,label,work,stages,second):
    stage_name='focus_view_direction_selection'
    counts=('focus_view_probe_views','focus_aperture_probe_views','focus_thick_aperture_probe_views',
            'focus_channel_throat_probe_views')
    samples=tuple(key.replace('views','samples') for key in counts)
    if second is None:
        require(all(work.get(key,0)==0 for key in (*counts,*samples)) and stage_name not in stages,
                'search_outside_cold_unresolved_first_frame/'+label)
        return {'views':0,'samples':0,'selection_ns':0,'thin_aperture_views':0,'thick_aperture_views':0,
                'channel_throat_views':0}
    p=stages[stage_name]
    votes,poses,choice=p['votes'],p['directions_world'],p['chosen_candidate']
    fixed=set(thin.OLD_DIRECTIONS)
    families=tuple({key:v for key,v in votes.items() if key.startswith(prefix)}
                   for prefix in ('APERTURE_','THICK_APERTURE_','CHANNEL_THROAT_'))
    actual=(len(votes),*map(len,families))
    require(p['grid_size']==8 and set(votes)==fixed.union(*(v.keys() for v in families))
            and set(votes)<=set(poses) and all(type(v) is int and 0<=v<=64 for v in votes.values())
            and all(work.get(key,0)==n and work.get(s,0)==64*n
                    for key,s,n in zip(counts,samples,actual,strict=True))
            and all(n<=16 for n in actual[1:])
            and work['focus_tilt_probe_views']==16 and work['focus_tilt_probe_samples']==1024
            and choice in votes and choice==max(votes,key=votes.__getitem__)
            and np.allclose(poses[choice],second['target_to_eye_unit'],rtol=0,atol=ATOL),
            'physical_second_pose_or_candidate_families_disagree_with_ordinary_quota/'+label)
    prior={k:v for k,v in votes.items() if k not in families[-1]}
    stats={}
    if arm=='A':
        require('channel_throat' not in p and not families[-1],'fixed_A_has_new_channel_selector')
    else:
        channel=p['channel_throat']
        caps={'scanned_faces':32768,'channels':8,'compatible_channels':8,'proposed_directions':16}
        require(all(type(channel[k]) is int and 0<=channel[k]<=cap for k,cap in caps.items())
                and all(type(channel[k]) is int and channel[k]>=0 for k in ('proposal_ns','probe_ns'))
                and len(families[-1])<=channel['proposed_directions']==len(channel['candidates'])
                and channel['probe_views']==len(families[-1])
                and channel['probe_samples']==len(families[-1])*64
                and (not families[-1] or not any(prior.values()))
                and all(len(row['sections'])<=12 and all(len(s['boundary_source_edges'])<=32
                        for s in row['sections']) for row in channel['paths']),
                'channel_triangle_plane_or_probe_quota_exceeded/'+label)
        proposal=channel['candidates'].get(choice)
        if label in CORE and not any(prior.values()):
            require(choice in families[-1] and votes[choice]>0 and isinstance(proposal,dict)
                    and channel['compatible_channels']>0 and p['reason']=='channel_throat_probe_ahead',
                    'second_frame_without_current_verified_channel_proposal/'+label)
        stats={'state':channel['state'],'proposal_ns':channel['proposal_ns'],
               'channel_probe_ns':channel['probe_ns'],'selected_proposal':proposal,
               'paths':channel['paths'],'section_planes':channel['section_planes'],
               **{k:channel[k] for k in caps}}
    if label in ('h6','SEALED') or arm=='A' and label=='h3':
        require(choice=='NORMAL' and not any(votes.values()),
                'negative_or_known_old_failure_got_unexpected_sparse_evidence/'+label)
    return {'views':len(votes),'samples':len(votes)*64,'votes':votes,'directions_world':poses,
            'chosen_candidate':choice,'selection_ns':old.interval(p,stage_name)[2],
            'thin_aperture_views':actual[1],'thick_aperture_views':actual[2],
            'channel_throat_views':actual[3],'channel_throat_samples':actual[3]*64,**stats}


def point_on_boundary(point,polygon):
    return any(thin.cross2(a,b,point)==0 and
               all(min(a[i],b[i])<=point[i]<=max(a[i],b[i]) for i in range(2))
               for a,b in zip(polygon,polygon[1:]+polygon[:1],strict=True))


def proposal_evidence(probe,reconstructed,capture,case,corners,direction):
    shell_idx,shell=old.named(capture,case['housing'])
    vertices=[old.rational_point(p) for p in shell['vertices']]
    proposal=probe['selected_proposal']
    path=probe['paths'][proposal['path_index']]
    entries=reconstructed['sections']
    require(proposal['object_index']==path['object_index']==shell_idx
            and set(path['near_vertex_indices'])==set(entries[0]['vertex_indices'])
            and set(path['far_vertex_indices'])==set(entries[-1]['vertex_indices'])
            and len(path['sections'])==len(entries)-2
            and len(proposal['section_points_world_m'])==len(entries)-2,
            'reported_channel_path_does_not_bind_all_actual_sections')
    edges=set(e for row in reconstructed['wall_source_rows'] for e in thick.edge_set(shell['faces'][row]))
    anchor=tuple(sum(p[i] for p in corners)/3 for i in range(3))
    actual_direction=old.rational_point(direction)
    hits=ray_section_hits(anchor,actual_direction,entries)
    offers=[proposal['near_point_world_m'],*proposal['section_points_world_m'],proposal['far_point_world_m']]
    require(np.allclose(np.asarray([list(map(float,p)) for p in hits]),offers,rtol=0,atol=ATOL),
            'true_camera_not_along_all_reported_channel_proposal_points')
    for recorded,section in zip(path['sections'],entries[1:-1],strict=True):
        plane=section['plane_z_m']
        require(abs(float(plane)-recorded['plane_point_world_m'][2])<ATOL,
                'reported_profile_missing_actual_restriction_depth')
        for a,b in recorded['boundary_source_edges']:
            require(all(type(i) is int and 0<=i<len(vertices) for i in (a,b))
                    and (a==b or tuple(sorted((a,b))) in edges),
                    'profile_edge_not_from_current_connected_wall')
            x,y=vertices[a],vertices[b]
            if x[2]==y[2]:
                require(x[2]==y[2]==plane and all(point_on_boundary(p,section['corners_world_m']) for p in (x,y)),
                        'reported_section_vertices_not_on_limiting_boundary')
            else:
                t=(plane-x[2])/(y[2]-x[2])
                cut=tuple(p+t*(q-p) for p,q in zip(x,y,strict=True))
                require(0<=t<=1 and point_on_boundary(cut,section['corners_world_m']),
                        'reported_section_edge_does_not_intersect_actual_boundary')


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
    probe=channel_probe(arm,label,work,stages,checked[1] if not warm and not no_image and len(checked)==2 else None)
    hit=None
    if not warm and not no_image:
        if prefix=='VISIBLE':
            require(status=='complete' and first==1 and len(checked)==1,'visible_case_did_not_stop_in_first_view')
        elif prefix in ('SEALED','h6'):
            require(status=='unknown' and first is None and len(checked)==2
                    and all(f['winning_source_pixels']==0 for f in checked),'negative_case_qualified_false_frame/'+label)
        else:
            require(len(checked)==2 and checked[0]['winning_source_pixels']==0,'core_first_frame_or_raster_limit_moved/'+label)
            if arm=='A' and first is None:
                require(status=='unknown' and checked[1]['winning_source_pixels']==0
                        and checked[1]['inclination_from_face_normal_deg']<1e-9,'baseline_zero_did_not_fallback_normal')
            else:
                require(not (arm=='A' and prefix=='h3') and status=='complete' and first==2,
                        'expected_qualified_second_image_not_found_or_old_h3_unexpectedly_clear')
                actual,view,projection=old.verify_pose(frame)
                if probe['chosen_candidate'].startswith('CHANNEL_THROAT_'):
                    proposal_evidence(probe,independent,capture,case,(x,y,z),actual)
                anchor=sample['sampled_pixel']
                with np.load(picked['NPZ']['path'],allow_pickle=False) as npz:
                    world=old.pixel_points(np.asarray([anchor['row']]),np.asarray([anchor['column']]),
                                           npz['depth'],view,projection)[0]
                hit=ray_unblocked(old.rational_point(world),old.rational_point(actual),independent['sections'],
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
            'actual_channel_ray':hit}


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
    for key in (*CORE,'h6'):
        proof[key]['sections']=section_report(proof[key]['sections'])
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
        if label in CORE and lhs['first_valid_frame']==2:
            af2,bf2=(c['constructed_frames'][1] for c in (lhs,rhs))
            require(af2['target_to_eye_unit']==bf2['target_to_eye_unit'] and af2['PNG']['sha256']==bf2['PNG']['sha256'],
                    'previous_effective_second_eye_not_preserved/'+label)
        output[label]={'same_first_frame_color_depth_owners_source':True,'same_nearest':True,
                       'A_first_valid_frame':lhs['first_valid_frame'],'B_first_valid_frame':rhs['first_valid_frame']}
    return output


def verify_offline_controls(root,cfg,source_sha):
    deadline_pin=cfg['deadline_control']
    require(pin(deadline_pin['path'])==deadline_pin,'deadline_custody_changed')
    deadline=read(deadline_pin['path'])
    require(deadline['passed'] and deadline['zero_blender'] and deadline['zero_models'] and deadline['identity']==source_sha
            and deadline['frames_by_id']=={'expires_after_scene':['SCENE'],'recovered':['FOCUS'],'same_request':[]}
            and deadline['expiry']['budget_stage']=='focus_before_channel_throat_proposal',
            'actual_deadline_recovery_not_same_channel_candidate')
    path=root/'preflight/prior_controls/RESULT.json'
    receipt=pin(path)
    require(any(x['sha256']==receipt['sha256'] and Path(x['path']).resolve()==path.resolve()
                for x in cfg['inputs']),'prior_thick_and_thin_controls_not_frozen')
    record=read(path)
    require(record['passed'] and record['formal_Blender']==record['models']==0 and record['raster_count']==12
            and record['runtime_source_sha256']==source_sha and record['closed_process_exit']==0,
            'old_controls_not_closed_same_candidate')
    expected=(('w1',50926),('SHIFTED',59088),('u1',88544),('u2',55834),('v1',51730),('v2',32101))
    for label,count in expected:
        row=record['controls'][label]
        was_thick=label in ('w1','SHIFTED')
        require(row['PNG_and_owner_source_depth_arrays_equal'] and row['true_pixels'] in (count,[0,count])
                and row['raster_count']==2 and row['probe_views']==(28 if was_thick else 33)
                and row['thick_aperture_views']==(3 if was_thick else 0)
                and row['thin_aperture_views']==(0 if was_thick else 8)
                and row['channel_throat_views']==0 and row['candidate_source']==source_sha,
                'previous_positive_path_did_not_preserve_scope_pixels_or_priority/'+label)
    return deadline,receipt


def run(root,phase):
    require(root.name==BATCH and pin(root/'preflight/ADMIN_PLAN.md')['sha256']==PLAN_SHA,'wrong_fixed_batch')
    folder=root/'preflight/fixture'
    fixture={key:pin(folder/name) for key,name in (('blend','main.blend'),('truth','TRUTH.json'),
             ('requests','REQUESTS.json'),('source','CURRENT_SOURCE.json'),('asset_binding','ASSET_BINDING.json'))}
    frozen=read(root/'preflight/FROZEN_BASELINE.json')
    require(frozen['batch']==BATCH and frozen['fixture']==fixture
            and frozen['limits']=={'actual_rasters_per_request':2,'minimum_target_pixels':16,
                                  'formal_Blender':2,'model_calls':0},'fixture_or_raster_contract_changed')
    truth,corpus,native=(read(fixture[key]['path']) for key in ('truth','requests','source'))
    require(truth['asset_sha256']==fixture['blend']['sha256'] and tuple(x['label'] for x in corpus)==ORDER,
            'frozen_truth_wrong_asset_or_actual_order')
    archived,source_receipt=archived_known(root,buffers=False)
    a=arm_audit(root,'A',fixture,truth,corpus,native,archived)
    if phase=='A':
        result=a
        result['baseline_blockers_observed']={key:[f['winning_source_pixels'] for f in a['cases'][key]['constructed_frames']]
                                              for key in CORE}
    else:
        cfg=read(root/'preflight/FROZEN_CANDIDATE.json')
        a_pin=cfg['baseline_audit']
        require(pin(a_pin['path'])==a_pin and read(a_pin['path'])['passed'],'old_A_independent_audit_not_frozen')
        b=arm_audit(root,'B',fixture,truth,corpus,native,archived)
        contrast=compare(a,b)
        deadline,legacy=verify_offline_controls(root,cfg,b['runtime_source_sha256'])
        result={'passed':True,'arms':{'A':a,'B':b},'cross_arm':contrast,
                'candidate_open_sides':sum(b['cases'][key]['first_valid_frame']==2 for key in CORE),
                'declared_open_sides':len(CORE),'formal_Blender':2,'model_calls':0,
                'offline_thick_and_thin_legacy':legacy,'deadline':deadline}
    result.update(fixture=fixture,archived_source=source_receipt,audit_script=pin(__file__),
                  previous_exact_frame_verifiers=[pin(PREVIOUS),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)])
    return result


def calibrate(root):
    archived,old_report=archived_known(root)
    native=read(root/'preflight/fixture/CURRENT_SOURCE.json')
    truth=read(root/'preflight/fixture/TRUTH.json')
    home=root/'preflight/channel_calibration'
    capture=read(home/'CAPTURE.json')
    fixture=live_truth(capture,native,truth,archived)
    receipt=pin(home/'RESULT.json')
    recorded=read(receipt['path'])
    require(recorded['passed'] and recorded['actual_calibration_rasters']==2 and recorded['Blender']==recorded['models']==0,
            'expected_real_installed_two_offline_calibration_rasters')
    evidence={}
    offsets=list(itertools.accumulate((len(mesh['faces']) for mesh in capture['meshes']),initial=0))
    for label,count in (('h3',29845),('SHIFTED_NARROW',26838)):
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
                    and mask[y,x] and len(ny)==raw['confirmed_source_pixels']==count
                    and anchor['source_triangle_index']==0,'current_offline_pixel_or_source_offset_invalid')
            old.check_point_cloud(old.pixel_points(ny,nx,depths,view,projection),old.source_triangle(target,0))
            p=old.pixel_points(np.asarray([y]),np.asarray([x]),depths,view,projection)[0]
        hit=ray_unblocked(old.rational_point(p),old.rational_point(d),fixture[label]['sections'],capture,oid,0)
        evidence[label]={'bound_new_fixture_frame':raw_pin,'PNG':png,'NPZ':npz,'selected_pixels':count,
                         'anchor':anchor,'actual_channel_crossings':hit}
    for label in (*CORE,'h6'):
        fixture[label]['sections']=section_report(fixture[label]['sections'])
    return {'passed':True,'calibration_only':True,'formal_Blender':0,'models':0,'new_rasters':0,
            'archived_h3_h6':old_report,'current_actual_fixture':fixture,
            'current_calibration_source':pin(home/'CAPTURE.json'),'current_calibration_receipt':receipt,
            'current_calibration_frames':evidence,'audit_script':pin(__file__),
            'previous_exact_frame_verifiers':[pin(PREVIOUS),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)]}


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    cli.add_argument('phase',choices=('A','AB','calibrate'))
    cli.add_argument('output',type=Path)
    args=cli.parse_args()
    try:
        value=calibrate(args.root) if args.phase=='calibrate' else run(args.root,args.phase)
    except (KeyError,IndexError,TypeError,ValueError,OSError,StopIteration,NameError) as exc:
        value={'passed':False,'phase':args.phase,'error':f'{type(exc).__name__}: {exc}'}
    with args.output.open('x',encoding='utf8',newline='\n') as f:
        json.dump(value,f,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)
        f.write('\n')
    print(json.dumps(pin(args.output)))
    if not value['passed']:
        print(value['error'])
        raise SystemExit(1)

