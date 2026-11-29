"""Audit partial-source visibility from exact evaluated rings, true source pixels and closed pipes."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import importlib.util
import itertools
import json
import math
from pathlib import Path

import numpy as np

PREVIOUS_SHA='a8d3d8fd39cac3f1f21f95d3a8f051b1577c11b26665e8da5a6ab172470437de'


def bind_prior(root):
    global PREVIOUS,rect,sc,fan,cp,wall_grade,side_grade,prior,old,thick,thin,slit
    global pin,require,read,heading,normal_axis,exact_gap,audit_nearest,ray_unblocked
    global centroid,vector_triangle,read_actual_ray,verify_actual_native_wire,section_report
    PREVIOUS=root.parent/'M4-NEAREST-FOCUS-RECTANGULAR-CHANNEL-001'/'postflight/frozen_sources/verification/m4_nearest_focus_rectangular_channel_001/grade.py'
    spec=importlib.util.spec_from_file_location('sealed_rectangular_grader',PREVIOUS)
    rect=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rect)
    rect.bind_prior(root.parent/'M4-NEAREST-FOCUS-RECTANGULAR-CHANNEL-001')
    sc,fan,cp,wall_grade,side_grade,prior=rect.sc,rect.fan,rect.cp,rect.wall_grade,rect.side_grade,rect.prior
    old,thick,thin,slit=rect.old,rect.thick,rect.thin,rect.slit
    pin,require,read,heading=old.pin,old.require,old.read,thin.heading
    require(pin(PREVIOUS)['sha256']==PREVIOUS_SHA,'prior_frozen_rectangular_grader_changed')
    normal_axis,exact_gap=sc.normal_axis,sc.exact_gap
    audit_nearest,ray_unblocked=sc.audit_nearest,sc.ray_unblocked
    centroid,vector_triangle=sc.centroid,sc.vector_triangle
    read_actual_ray,verify_actual_native_wire=sc.read_actual_ray,sc.verify_actual_native_wire
    section_report=prior.section_report


BATCH='M4-NEAREST-FOCUS-PARTIAL-SOURCE-001'
PLAN_SHA='740677d9045fef908b0822da11be918fd859fda4bb3a87cba4112ef6e5897e40'
A_COMMIT='68fb79159bc99925c457d645fbf2413c078147cf'
A_RUNTIME='dfc857b0a43914484fb82b90de177311af03babef04ea933297a378fce09caf5'
A_WHEEL='06aff9c872165b86d7774e2aecdf3fb27748a2d248048489b118413cf1b367eb'
ARCHIVED_INPUTS={'r17':'a24a1bb5e8969573deec3f30831716f6a77e80ef97a1deed1be558ba281aff2b',
                 'r20':'43c6eaeab567f14b0e9e2400e75921057603720beb7b067eb745a09aab144d8a',
                 'r18':'7751836ca75e69e0cdfff01d40be6700c55ca9723a93a19a5cdc3469ef35e30d',
                 'r19':'97f99437e605dcf63ade54c5400828dbb5d57a7c679a9d99ec46522bfdd5ffd7'}
ARCHIVED_PINS={'HOLDOUT_B.json':'89a1eea3c771fabb813d90d5b026ce0497d5330b2156c3b369ba65fb63a5286c',
               'HOLDOUT_CAL.json':'9c75a2182b104cd613b999af88461f16fc01f3ebdb668e23b88ea4cc29d53e1a',
               'EXACT_RAY_WINDOWS.json':'e89895087287cd9a99616f886d2ecdf016ecd404a78022194f21cc4e91727f06'}
POSITIVE=('r17','r20')
NEGATIVE=('r18','r19')
CORE=(*POSITIVE,*NEGATIVE)
PRIMARY=(*CORE,'VISIBLE','SEALED')
ORDER=('r17','r17_WARM','r17_NO_IMAGE',*PRIMARY[1:])
EXPECTED_AREA={'r17':Fraction(1,8),'r20':Fraction(2209,24576),'r18':Fraction(),'r19':Fraction()}
THRESHOLD=16
ATOL=2e-12


def boundary_clip(polygon,axis,value,lower):
    out=[]
    if not polygon:
        return out
    for a,b in side_grade.edges(polygon):
        da=(a[axis]-value)*(1 if lower else -1)
        db=(b[axis]-value)*(1 if lower else -1)
        if da>=0 and (not out or out[-1]!=a):
            out.append(a)
        if da*db<0:
            cut=tuple(p+da*(q-p)/(da-db) for p,q in zip(a,b,strict=True))
            out.append(cut)
    return out


def source_window(corners,axes,rings,normal_index,normal_sign):
    """Eliminate the slope first; both coordinates must then meet on the same actual source plane."""
    polygon=[tuple(old.vdot(p,axis) for axis in axes) for p in corners]
    origin=normal_sign*corners[0][normal_index]
    stations=[r['depth']-origin for r in rings]
    require(all(d>0 for d in stations),'actual_openings_behind_current_witness_source')
    intervals=[]
    individual=[]
    full_slopes=[]
    for axis in range(2):
        limits=[q['bounds'][axis] for q in rings]
        extent=sorted(p[axis] for p in polygon)
        lower=extent[0]
        upper=extent[-1]
        for i,j in itertools.combinations(range(len(stations)),2):
            a,b=stations[i],stations[j]
            lo_i,hi_i=limits[i]; lo_j,hi_j=limits[j]
            lower=max(lower,(b*lo_i-a*hi_j)/(b-a))
            upper=min(upper,(b*hi_i-a*lo_j)/(b-a))
        intervals.append((lower,upper))
        individual.append(lower<upper)
        full_slopes.append((max((lo-extent[0])/d for (lo,hi),d in zip(limits,stations,strict=True)),
                            min((hi-extent[-1])/d for (lo,hi),d in zip(limits,stations,strict=True))))
    support=polygon
    for i,(lo,hi) in enumerate(intervals):
        support=boundary_clip(boundary_clip(support,i,lo,True),i,hi,False)
    area=abs(prior.signed_area(support)/prior.signed_area(polygon)) if len(support)>=3 else Fraction()
    return {'joint_source_polygon':support,'axis_source_intervals':intervals,'individual_positive_width':individual,
            'feasible_source_area_fraction':area,'full_target_slopes':full_slopes,'source_triangle_projected':polygon}


def report_window(w):
    return {'joint_source_polygon':[[str(x) for x in p] for p in w['joint_source_polygon']],
            'axis_source_intervals':[[str(x) for x in p] for p in w['axis_source_intervals']],
            'individual_positive_width':w['individual_positive_width'],
            'feasible_source_area_fraction':str(w['feasible_source_area_fraction']),
            'full_target_slopes':[[str(x) for x in p] for p in w['full_target_slopes']]}



def shell_rectangles(capture,case):
    oid,target=old.named(capture,case['target'])
    sid,shell=old.named(capture,case['housing'])
    corners=old.source_triangle(target,0)
    sections,wall=prior.recover_channel(shell,corners)
    require(normal_axis(corners)[1]==1 and len(sections) in (15,17) and len(wall)==8*(len(sections)-1),
            'expected_full_parallel_15_station_wall_not_in_actual_eval_mesh')
    p,q,r,_=sections[0]['corners_world_m']
    u=old.vsub(q,p)
    v=old.vsub(r,q)
    require(old.vdot(u,u)>0 and old.vdot(v,v)>0 and old.vdot(u,v)==0,
            'first_evaluated_actual_mouth_not_exact_rectangle')
    rings=[]
    for station in sections:
        indices={old.rational_point(shell['vertices'][i]):i for i in station['vertex_indices']}
        ring=rect.local_rectangle(u,v,station['corners_world_m'],[indices[x] for x in station['corners_world_m']])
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
    require(set(faces_by_slab)==set(itertools.product(range(len(rings)-1),range(4)))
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



def checked_partial_truth(capture,case,label):
    oid,sid,corners,sections,wall,axes,rings,face_rows=shell_rectangles(capture,case)
    axis,sign=normal_axis(corners)
    window=source_window(corners,axes,rings,axis,sign)
    require(len(sections)==(17 if label=='r20' else 15) and window['feasible_source_area_fraction']==EXPECTED_AREA[label]
            and window['individual_positive_width']==([True,True] if label!='r19' else
                    [coordinate[0]<coordinate[1] for coordinate in window['axis_source_intervals']])
            and any(lo>=hi for lo,hi in window['full_target_slopes']),
            'exact_partial_source_area_or_whole_target_limit_changed/'+label)
    if label=='r19':
        require(sum(window['individual_positive_width'])==1,'legacy_axis_disjoint_negative_not_actual')
    if label=='r18':
        require(all(window['individual_positive_width']) and not window['joint_source_polygon'],
                'separate_axis_feasibility_must_be_empty_in_actual_target_triangle')
    return {'oid':oid,'wall_index':sid,'source_corners':corners,'sections':sections,'wall_source_rows':wall,
            'axes':axes,'rings':rings,'paired_wall_rows':face_rows,'source_window':window}


def geometry_report(source):
    return {'sections':section_report(source['sections']),
            'axes_world':[[str(x) for x in v] for v in source['axes']],
            'wall_source_rows':source['wall_source_rows'],
            'wall_face_rows_by_slab_and_side':{'/'.join(map(str,ij)):rows for ij,rows in source['paired_wall_rows'].items()},
            'independent_source_window':report_window(source['source_window'])}


def pixel_tiers(frame,checked,capture,oid,winner=0):
    """Measure which actual RGB transitions coincide with source outline or nearer occlusion."""
    _,view,projection=old.verify_pose(frame)
    p=np.asarray(old.source_triangle(capture['meshes'][oid],winner),dtype=np.float64)
    h=np.column_stack((p,np.ones(3)))
    q=h @ (projection@view).T
    width,height=frame['pose']['size_px']
    xy=((q[:,:2]/q[:,3,None]+1)*[0.5,-0.5]+[0,1])*[width-1,height-1]
    signed=float(sum(x*v-y*u for (x,y),(u,v) in zip(xy,np.roll(xy,-1,axis=0),strict=True)))
    require(abs(signed)>1e-9,'original_selected_source_does_not_have_projected_area')
    rows,cols=np.ogrid[:height,:width]
    sx,sy=cols+0.5,rows+0.5
    inside=np.ones((height,width),dtype=bool)
    for (x,y),(u,v) in zip(xy,np.roll(xy,-1,axis=0),strict=True):
        inside &= np.sign(signed)*((u-x)*(sy-y)-(v-y)*(sx-x))>=-1e-8
    vertex_depth=-(h@view.T)[:,2]
    a,b,c=np.linalg.solve(np.column_stack((xy,np.ones(3))),vertex_depth)
    expected_at_center=a*sx+b*sy+c
    classify={k:{'pairs':0,'rgb_different':0,'rgb_ge24':0,'max_rgb_delta':0}
              for k in ('source_outline','foreground_occluder','unresolved_inside')}
    with np.load(checked['NPZ']['path'],allow_pickle=False) as raw:
        depth=raw['depth']
        rgb=raw['color'].astype(np.int16,copy=False)
        mask=(raw['owners']==oid)&(raw['triangle_ids']==raw['face_patch_offsets'][oid]+winner)
        require(not np.any(mask&~inside)
                and int(mask.sum())==checked['winning_source_pixels'],'raster_target_not_within_projected_original_face')
        depth_epsilon=max(1e-8,float(np.max(np.abs(vertex_depth)))*1e-12)
        nearer=np.isfinite(depth)&(depth<expected_at_center-depth_epsilon)
        for dim in range(2):
            upper=[slice(None),slice(None)]
            lower=upper.copy()
            upper[dim]=slice(1,None)
            lower[dim]=slice(None,-1)
            for current,neighbor in ((tuple(upper),tuple(lower)),(tuple(lower),tuple(upper))):
                adj=mask[current]&~mask[neighbor]
                delta=np.abs(rgb[current]-rgb[neighbor]).max(axis=2)
                classes={'source_outline':~inside[neighbor],
                         'foreground_occluder':inside[neighbor]&nearer[neighbor],
                         'unresolved_inside':inside[neighbor]&~nearer[neighbor]}
                for key,where in classes.items():
                    marks=adj&where
                    out=classify[key]
                    out['pairs']+=int(marks.sum())
                    out['rgb_different']+=int((marks&(delta>0)).sum())
                    out['rgb_ge24']+=int((marks&(delta>=24)).sum())
                    if marks.any():
                        out['max_rgb_delta']=max(out['max_rgb_delta'],int(delta[marks].max()))
    positive=checked['winning_source_pixels']
    projected=int(inside.sum())
    supports=[]
    if positive:
        supports.append('same_frame_current_source_pixels')
    if classify['source_outline']['rgb_different']:
        supports.append('projected_source_outline_rgb_differences')
    if classify['foreground_occluder']['rgb_different']:
        supports.append('closer_foreground_boundary_rgb_differences')
    return {'source_pixel_count':positive,'source_projected_pixels':projected,
            'sampled_visible_fraction':positive/projected if projected else None,
            'pixel_boundary_counts':classify,'supported_image_evidence':supports,
            'whole_face_complete_is_not_inferred_from_partial_samples':True}



def archived_known(root,buffers=True):
    previous=root.parent/'M4-NEAREST-FOCUS-RECTANGULAR-CHANNEL-001'/'review/admin'
    group=dict.fromkeys(CORE,previous)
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
        geometry=checked_partial_truth(capture,{'target':'Piece','housing':'Shell'},label)
        folder=group[label]/'holdout_runs/B'/label
        files_here={n:pin(folder/n) for n in ('REQUEST.json','RESPONSE.json','PRODUCER.json')}
        tx,rx,producer=(read(row['path']) for row in files_here.values())
        body,images=old.public_payload(rx)
        oid,nearest=audit_nearest(capture,producer,body,'Piece','Reference',0)
        sample=body['facts']['focus']['sample']
        frames=[old.audit_frame(folder,f,capture,producer,oid,0,
                               sample.get('sampled_pixel') if sample['frame_identity']==f['frame_identity'] else None)
                for f in producer['constructed_frames']]
        given=0
        report=read(group[label]/'HOLDOUT_B.json')[label]
        delivered=next(f for f in frames if f['frame_identity']==sample['frame_identity'])
        require(tx['params']['arguments']==data['arguments'] and len(images)==1
                and images[0]==Path(delivered['PNG']['path']).read_bytes()
                and [f['winning_source_pixels'] for f in frames]==report['source_pixels']==[0,given]
                and body['status']==('complete' if given else 'unknown')
                and bool(sample.get('sampled_pixel'))==bool(given),
                'prior_raw_packets_not_the_actual_documented_observation')
        entry={'wire':files_here,'nearest':nearest,'geometry':geometry_report(geometry),'observed_frames':frames}
        stage=producer['stages']['focus_view_direction_selection']['rectangular_channel']
        path,=[p for p in stage['paths'] if p['object_index']==geometry['wall_index']]
        require(path['state']=='no_common_slope' and path['layers_checked']==len(geometry['sections'])
                and stage['probe_views']==0 and 'partial_source' not in path,
                'previous_whole_target_only_rejection_did_not_exercise_real_wall')
        if label in POSITIVE:
            f=group[label]/'holdout_runs/CAL'/label
            raw=read(f/'CALIBRATION.json')
            view,ray=side_grade.frame_ray(f,raw,capture,producer,oid,geometry['sections'])
            expected=1174 if label=='r17' else 1066
            require(view['winning_source_pixels']==expected and raw['work']['raster_attempts']==1
                    and view['PNG']['sha256']==read(group[label]/'HOLDOUT_CAL.json')[label]['frame']['png_sha256'],
                    'old_actual_nominal_calibration_not_same_saved_bound_pixel_evidence')
            entry.update(positive_frame=view,positive_ray=ray,positive_receipt=pin(f/'CALIBRATION.json'),
                         same_frame_image_tiers=pixel_tiers(raw['frame'],view,capture,oid))
        record[label]=entry
    record['archive_receipts']=refs
    return material,record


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
            current=checked_partial_truth(capture,case,label)
            _,shell=old.named(capture,case['housing'])
            item.update(current,source_pin=source_pin,design_cycles=prior.verify_design_sections(shell,case))
            if label in POSITIVE:
                direction=old.rational_point(case['independent_nominal_direction'])
                item['independent_nominal_direction_world']=list(map(float,direction))
        else:
            item['actual_control_panels']=sorted(old.prove_panel_bound(capture,n,p) and n for n,p in case['panels'].items())
        cases[label]=item
    return cases


def describe_geometry(cases):
    for label in CORE:
        q=cases[label]
        reported=geometry_report(q)
        for k in ('source_corners','axes','rings','paired_wall_rows','source_window','sections','wall_source_rows'):
            del q[k]
        q['actual_geometry']=reported
    return cases




def actual_partial_geometry(probe,independent,capture,actual_direction,expect_sample):
    stage=probe['rectangular_stage']
    require(stage is not None,'missing_actual_rectangular_producer_stage')
    paths=[p for p in stage['paths'] if p['object_index']==independent['wall_index']]
    path,=paths
    throat=probe['throat_paths'][path['channel_path_index']]
    cut=independent['sections']
    axis=cut[0]['axis']
    wall=capture['meshes'][independent['wall_index']]
    require(throat['object_index']==independent['wall_index'] and throat['state']=='section_limit'
            and throat['section_reduction']['retained_station_count']==len(cut)-2
            and path['wall_source_triangle_indices']==independent['wall_source_rows']
            and path['layers_checked']==len(path['stations'])==len(cut)
            and path['wall_faces_checked']==len(independent['wall_source_rows'])
            and path['target_layer_pairs_checked']==3*len(cut) and path['true_internal_stations']==len(cut)-2,
            'partial_scope_not_bound_to_every_reconstructed_current_rectangle')
    origin=old.rational_point(path['origin_world_m'])
    basis=[old.rational_point(x) for x in path['basis_world_exact']]
    require(len(basis)==3 and all(any(d) for d in basis)
            and all(old.vdot(a,b)==0 for a,b in itertools.combinations(basis,2))
            and basis[2][axis]>0 and sum(1 for k in basis[2] if k)==1
            and origin in cut[0]['corners_world_m'],'real_nonunit_orthogonal_basis_failed_current_wall_binding')
    dual=[tuple(v/old.vdot(d,d) for v in d) for d in basis]
    checked=[]
    for station,section in zip(path['stations'],cut,strict=True):
        ids=station['source_vertex_indices']
        require(len(ids)==4 and set(ids)==set(section['vertex_indices']),'wrong_current_corner_row')
        xyz=[old.rational_point(wall['vertices'][v]) for v in ids]
        coordinates=[tuple(old.vdot(old.vsub(p,origin),b) for b in dual) for p in xyz]
        u0,u1=sorted({q[0] for q in coordinates})
        v0,v1=sorted({q[1] for q in coordinates})
        dep,={q[2] for q in coordinates}
        require(tuple(map(Fraction,station['uv_bounds_exact']))==(u0,u1,v0,v1)
                and Fraction(station['depth_exact'])==dep
                and [q[:2] for q in coordinates]==[(u0,v0),(u1,v0),(u1,v1),(u0,v1)],
                'reported_exact_projection_not_actual_source_plane')
        checked.append({'depth':section['depth'],
                        'bounds':tuple(tuple(sorted(old.vdot(p,d) for p in xyz)[::3]) for d in dual[:2])})
    points=independent['source_corners']
    oracle=source_window(points,dual[:2],checked,axis,1)
    window=independent['source_window']
    if 'partial_source' not in path:
        require(path['state']=='no_common_slope' and any(a>=b for a,b in oracle['full_target_slopes']),
                'baseline_did_not_reach_actual_old_whole_triangle_failure')
        return {'actual_whole_only_rejection':True,'raw_rectangular_path':path}
    part=path['partial_source']
    require(0<part['constraints_checked']<=2048 and 0<=part['polygon_vertex_visits']<=8192
            and 3<=part['polygon_vertices_peak']<=64 and oracle['feasible_source_area_fraction']==window['feasible_source_area_fraction']
            and any(lo>=hi for lo,hi in oracle['full_target_slopes'])
            and tuple(tuple(Fraction(v)/basis[2][axis] for v in p) for p in path['whole_target_slope_bounds_exact'])
                ==tuple(oracle['full_target_slopes']),
            'reported_source_patch_budget_or_independent_world_window_drifts')
    if not expect_sample:
        require(path['state']=='no_common_slope' and part['state'] in ('no_positive_source_support','zero_area_contact','no_strict_slope')
                and not oracle['feasible_source_area_fraction']
                and not any(row['object_index']==independent['wall_index'] for row in stage['candidates'].values()),
                'axis_coupling_closed_source_emitted_false_camera')
        return {'independent_zero_joint_support':True,'raw_rectangular_path':path}
    selected=stage['candidates'][probe['chosen_candidate']]
    require(path['state']=='partial_slope_window' and part['state']=='positive_area_support'
            and selected['object_index']==independent['wall_index'] and stage['paths'][selected['path_index']]==path
            and selected['proposal_scope']=='partial_source'
            and Fraction(part['feasible_source_area_fraction_exact'])==oracle['feasible_source_area_fraction']>0,
            'qualified_second_eye_not_borne_out_by_one_exact_native_source_patch')

    def from_weights(w):
        q=tuple(map(Fraction,w))
        require(len(q)==3 and sum(q)==1 and min(q)>=0,'published_barycentric_parameter_outside_current_winning_triangle')
        return tuple(sum(a*b for a,b in zip(q,components,strict=True)) for components in zip(*points,strict=True))

    supplied=[from_weights(q) for q in part['source_support_barycentric_exact']]
    supplied_flat=[tuple(old.vdot(p,d) for d in dual[:2]) for p in supplied]
    computed=abs(prior.signed_area(supplied_flat)/prior.signed_area(oracle['source_triangle_projected']))
    require(len(set(supplied))==len(supplied)>=3 and computed==oracle['feasible_source_area_fraction']
            and all(lo<=p[i]<=hi for p in supplied_flat for i,(lo,hi) in enumerate(oracle['axis_source_intervals'])),
            'published_patch_not_same_independently_solved_joint_point_source_area')
    origin_on_source=from_weights(part['anchor_barycentric_exact'])
    require(selected['anchor_barycentric_exact']==part['anchor_barycentric_exact']
            and old.rational_point(part['anchor_world_m_exact'])==origin_on_source,
            'single_actual_probe_anchor_not_bound_to_real_original_winning_source_triangle')
    ray=old.rational_point(actual_direction)
    along=[old.vdot(ray,d) for d in dual]
    require(along[2]>0 and np.allclose([float(v/along[2]) for v in along[:2]],list(map(float,map(Fraction,selected['checked_camera_slopes_exact']))),
                                     rtol=0,atol=ATOL),'pose_does_not_have_its_claimed_actual_slopes')
    hits=prior.ray_section_hits(origin_on_source,ray,cut)
    claimed=[selected['near_point_world_m'],*selected['section_points_world_m'],selected['far_point_world_m']]
    require(len(claimed)==len(hits)==len(cut)
            and np.allclose(claimed,np.asarray(hits,dtype=float),rtol=0,atol=ATOL),
            'reported_one_ray_from_partial_patch_not_reaching_actual_current_rectangular_layers')
    return {'exact_part_of_native_source':str(computed),'all_actual_anchor_section_crossings':len(hits),
            'raw_rectangular_path':path}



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
    evidence=(pixel_tiers(frame,picked,capture,oid) if not no_image else None)
    if not warm and not no_image:
        if prefix=='VISIBLE':
            require(status=='complete' and first==1 and len(checked)==1,'visible_old_entry_did_not_stop_first')
        elif prefix in (*NEGATIVE,'SEALED') or arm=='A':
            require(status=='unknown' and first is None and len(checked)==2
                    and all(f['winning_source_pixels']==0 for f in checked),
                    'closed_or_whole_target_only_path_has_false_raster_evidence/'+label)
            if prefix in CORE:
                proposal=actual_partial_geometry(probe,independent,capture,None,False)
                if arm=='A':
                    require(proposal['actual_whole_only_rejection'],'old_whole_target_only_guard_not_preserved')
        else:
            require(len(checked)==2 and checked[0]['winning_source_pixels']==0 and status=='complete' and first==2,
                    'qualified_partial_second_actual_png_missing/'+prefix)
            actual,_,_=old.verify_pose(frame)
            proposal=actual_partial_geometry(probe,independent,capture,actual,True)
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
            'actual_channel_ray':hit,'actual_channel_proposal':proposal,'image_evidence':evidence}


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
        if label in (*NEGATIVE,'SEALED'):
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
            and offline['offline_actual_rasters']==11 and offline['formal_Blender']==offline['models']==0,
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
                'candidate_open_sides':sum(b['cases'][key]['first_valid_frame']==2 for key in POSITIVE),
                'declared_open_sides':len(POSITIVE),'formal_Blender':2,'model_calls':0,
                'offline_thick_and_thin_legacy':legacy,'deadline':deadline,'work_limit':work}
    result.update(fixture=fixture,archived_source=source_receipt,audit_script=pin(__file__),
                  previous_exact_frame_verifiers=[pin(PREVIOUS),pin(rect.PREVIOUS),pin(sc.PREVIOUS),pin(fan.PREVIOUS),pin(cp.PREVIOUS),pin(wall_grade.PREVIOUS),pin(side_grade.PREVIOUS),pin(prior.PREVIOUS),pin(thick.__file__),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)])
    return result


def calibrate(root):
    archived,old_report=archived_known(root)
    native=read(root/'preflight/fixture/CURRENT_SOURCE.json')
    truth=read(root/'preflight/fixture/TRUTH.json')
    home=root/'preflight/partial_calibration'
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
    for label,count in (('r17',1174),('r20',1066)):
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
                         'direct_original_rgb_tiers':pixel_tiers(frame,{'NPZ':npz,'winning_source_pixels':len(ny)},capture,oid),
                         'anchor':anchor,'actual_channel_crossings':hit}
    describe_geometry(fixture)
    return {'passed':True,'calibration_only':True,'formal_Blender':0,'models':0,'new_rasters':0,
            'archived_partial_source_cases':old_report,'current_actual_fixture':fixture,
            'current_calibration_source':pin(home/'CAPTURE.json'),'current_calibration_receipt':receipt,
            'current_calibration_frames':evidence,'audit_script':pin(__file__),
            'previous_exact_frame_verifiers':[pin(PREVIOUS),pin(rect.PREVIOUS),pin(sc.PREVIOUS),pin(fan.PREVIOUS),pin(cp.PREVIOUS),pin(wall_grade.PREVIOUS),pin(side_grade.PREVIOUS),pin(prior.PREVIOUS),pin(thick.__file__),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)]}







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
    basedir=root/'preflight/partial_source_product_controls/owned_call_replay'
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
                and close['passed'] and close['source_host_closed'] and receipt['source_host_closed']
                and close['host_reads']==receipt['host_reads']==8
                and tuple(q['label'] for q in close['events'])==ORDER
                and all(all(receipt['cases'][q['label']][k]==v for k,v in q.items()) for q in close['events'])
                and receipt['public_envelopes']==10 and receipt['capture_sha256']==pin(scope/'CAPTURE.json')['sha256']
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
        require(sum(x['actual_rasters'] for x in source.values())==11,'offline_shared_entry_did_not_grade_all_physical_frames')
        report[arm]={'closed_software_receipt':pin(scope/'RESULT.json'),'reopened_capture':pin(scope/'CAPTURE.json'),
                     'raw_case_evidence':pins,'formal_case_results':source,
                     'actual_public_header':headers,'tool_directory_sha256':old.fingerprint(tools),
                     'actual_software_runtime':identity}
    if len(arm_names)==2:
        compare({**report['A'],'cases':report['A']['formal_case_results']},
                {**report['B'],'cases':report['B']['formal_case_results']})
    return {'passed':True,'scope':'software qualification with actual public case packets; no owned Blender launches',
            'arms':report,'offline_actual_rasters':11*len(arm_names),
            'formal_Blender':0,'models':0,'audit_script':pin(__file__)}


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
        require(not any(v for k,v in votes.items() if k not in rect_family)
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
    if arm=='B' and label in POSITIVE:
        require(choice in rect_family and votes[choice]>0 and p['reason']=='rectangular_channel_probe_ahead',
                'new_main_fixture_missed_the_required_bounded_rectangular_view')
    if rectangle is not None and (arm=='B' and label in CORE):
        partial=rectangle['partial_source']
        own=[p['partial_source'] for p in rectangle['paths'] if 'partial_source' in p]
        require(all(sum(x[k] for x in own)==partial[k] for k in ('constraints_checked','polygon_vertex_visits'))
                and partial['constraints_checked']<=2048 and partial['polygon_vertex_visits']<=8192,
                'aggregate_partial_source_work_outside_actual_budget_or_ownership')
    if label in (*NEGATIVE,'SEALED') or arm=='A' and label in POSITIVE:
        require(choice=='NORMAL' and not any(votes.values()),
                'known_closed_or_baseline_sighted_a_false_target')
    return {'views':len(votes),'samples':len(votes)*64,'votes':votes,'directions_world':poses,
            'chosen_candidate':choice,'selection_ns':old.interval(p,stage_name)[2],
            'thin_aperture_views':actual[1],'thick_aperture_views':actual[2],
            'channel_throat_views':actual[3],'channel_throat_samples':actual[3]*64,
            'throat_state':channel.get('state'),'throat_stage':channel,'thick_stage':p.get('thick_aperture',{}),'throat_paths':channel.get('paths',[]),
            'side_channel_views':actual[4],'side_channel_samples':actual[4]*64,
            'side_paths':[] if not side else side['paths'],'side_stage':side,'selected_proposal':selected,
            'rectangular_stage':rectangle,'rectangular_channel_views':actual[5],
            'rectangular_channel_samples':actual[5]*64}




def verify_offline_controls(root,cfg,runtime):
    def frozen_record(relative):
        item=pin(root/'preflight'/relative)
        require(item in cfg['inputs'],'missing_frozen_candidate_control/'+relative)
        return read(item['path'])

    for key in ('software_qualification','regression','deadline_control'):
        item=cfg[key]
        require(pin(item['path'])==item,'candidate_control_changed/'+key)
    admitted=cfg['software_qualification']
    expected=root/'preflight/OFFLINE_FULL_CASE_QUALIFICATION_AB.json'
    require(admitted==pin(expected) and admitted in cfg['inputs'],'missing_closed_current_AB_software_qualification')
    software=read(admitted['path'])
    require(software['passed'] and software['audit_script']==pin(__file__)
            and set(software['arms'])=={'A','B'} and software['offline_actual_rasters']==22
            and software['formal_Blender']==software['models']==0,
            'candidate_full_actual_shared_case_qualification_failed')
    deadline=read(cfg['deadline_control']['path'])
    require(deadline['passed'] and deadline['identity']==runtime
            and deadline['zero_blender'] and deadline['zero_models'] and deadline['real_process_exit']==0
            and deadline['expiry']['budget_stage']=='focus_before_partial_source_proposal'
            and deadline['capture_generation_increased']
            and deadline['frames_by_id']=={'expires_after_scene':['SCENE'],'recovered':['FOCUS'],
                 'same_request':[],'next_generation':['SCENE','FOCUS'],'next_generation_warm':[]},
            'candidate_actual_endpoint_deadline_and_epoch_failed')
    regression=read(cfg['regression']['path'])
    legacy={'h13':(33775,2),'v71':(25399,2),'VISIBLE':(25279,1)}
    require(regression['passed'] and regression['runtime_source_sha256']==runtime
            and regression['zero_Blender'] and regression['zero_models'] and regression['raster_count']==5
            and set(regression['cases'])==set(legacy),'candidate_legacy_installed_regression_failed')
    for label,(pixels,rasters) in legacy.items():
        row=regression['cases'][label]
        require(row['pixels']==pixels and row['actual_rasters']==rasters and row['worker_exit']==0
                and row['same_pose_images_arrays_and_nearest'],'candidate_replaced_legacy_pose_image_or_source/'+label)

    controls='partial_source_product_controls/'
    directed=frozen_record(controls+'PARTIAL_DIRECTED_CONTROLS.json')
    raw=frozen_record(controls+'B_full.stdout')
    process=frozen_record(controls+'B_full.process.json')
    epoch=frozen_record(controls+'epoch_control/RESULT.json')
    obstacle=frozen_record(controls+'EXTERNAL_OCCLUDER_CAPTURE.json')
    exact=frozen_record(controls+'EXACT_CURRENT_SOURCE_PROOF.json')
    require(raw['arm']=='B' and raw['proof']==directed['observed'] and process['return_code']==0
            and set(obstacle)=={'arguments','capture'},'invalid_frozen_partial_source_software_control_custody')
    states={'positive_joint_support':'positive_area_support','zero_area_contact':'zero_area_contact',
            'two_separately_feasible_but_no_common_point':'no_positive_source_support',
            'x_only_for_joint_negative':'positive_area_support','y_only_for_joint_negative':'positive_area_support',
            'strict_slope_touch_only':'no_strict_slope','current_target_vertex_permutation':'positive_area_support',
            'nonparallel_target':'positive_area_support','constraint_limit':'constraint_limit',
            'polygon_limit':'polygon_limit','polygon_visit_limit':'polygon_visit_limit'}
    require({key:v['trace']['state'] for key,v in raw['proof'].items() if 'trace' in v}==states,
            'directed_source_geometry_control_state_drift')
    for label,value in {'positive_joint_support':'1/16','current_target_vertex_permutation':'1/16',
                        'x_only_for_joint_negative':'4/25','y_only_for_joint_negative':'4/25',
                        'nonparallel_target':'136/2015'}.items():
        require(Fraction(raw['proof'][label]['trace']['feasible_source_area_fraction_exact'])==Fraction(value),
                'directed_exact_source_control_area_drift/'+label)
    for stage in ('focus_before_partial_source_proposal','focus_partial_source_constraints','focus_after_partial_source_proposal'):
        require(raw['proof'][stage]['checks'][-1]==stage,'partial_source_proof_deadline_control_not_reached/'+stage)
    work={}
    cases={'external_frontal_baffle':('positive_area_support',[0,0],3),
           'constraint_cap':('constraint_limit',[0,0],0),'polygon_cap':('polygon_limit',[0,0],0),
           'polygon_visit_cap':('polygon_visit_limit',[0,0],0),'cap_recovery':('positive_area_support',[0,1174],3)}
    for label,(state,pixels,views) in cases.items():
        actual=raw['cases'][label]
        stage=actual['stage']['rectangular_channel']
        require(actual['status']==('complete' if pixels[1] else 'unknown')
                and actual['rasters']==['SCENE','FOCUS'] and [x['pixels'] for x in actual['images']]==pixels
                and stage['probe_views']==views and stage['paths'][0]['partial_source']['state']==state,
                'partial_source_real_renderer_control_failed/'+label)
        work[label]={'state':state,'pixels':pixels,'actual_rasters':actual['rasters'],'probe_views':views}
    require(epoch['passed'] and epoch['formal_Blender']==epoch['model_calls']==0 and epoch['raster_attempt_count']==4,
            'explicit_software_epoch_boundary_failed')
    require([(epoch['reports'][k]['capture_revision'],epoch['reports'][k]['pixels'],
              epoch['reports'][k]['actual_raster_attempts'])
             for k in ('open_first','closed_new_revision','closed_warm')]
            ==[(1,[0,1174],['SCENE','FOCUS']),(2,[0,0],['SCENE','FOCUS']),(2,[0,0],[])],
            'obsolete_partial_source_ray_survived_capture_change')
    for label,pixels,depths in (('r17',1174,15),('r20',1066,17)):
        row=exact[label]
        require(row['actual_pixels']==pixels and row['real_stations']==depths
                and row['full_original_triangle_source_id']==0
                and Fraction(row['exact_feasible_source_fraction'])==EXPECTED_AREA[label]
                and Fraction(row['exact_anchor_strict_margin'])>0,'supplemental_frozen_source_proof_wrong/'+label)
    return deadline,regression,{'directed_outcomes':states,'physical_software_control_cases':work,'separate_epoch_control':epoch}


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

