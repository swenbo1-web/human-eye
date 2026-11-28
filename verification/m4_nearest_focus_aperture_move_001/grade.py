"""Audit continuous-aperture focus against frozen source, raw wire and physical frames."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import importlib.util
import itertools
import json
import math
from pathlib import Path
import struct

import numpy as np
from PIL import Image

PREVIOUS = Path(__file__).resolve().parents[1] / 'm4_nearest_focus_slit_tilt_001' / 'grade.py'
PREVIOUS_SHA = 'a1b8b30817780e9797c620996f59d64b9d15ca2212cdf2bcdcccc5337d387c3d'
spec = importlib.util.spec_from_file_location('original_slit_grade', PREVIOUS)
slit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(slit)
old = slit.old

pin, require, read = old.pin, old.require, old.read
require(pin(PREVIOUS)['sha256']==PREVIOUS_SHA,'previous_slit_grader_changed')
BATCH = 'M4-NEAREST-FOCUS-APERTURE-MOVE-001'
PLAN_SHA = 'aeef8577cbaf37064c9928d3e609ed48b703788cf25367a23bc64d43ef5a3100'
A_COMMIT = 'c18b0ab36d7268124986650e42282ff7f2c5b11a'
A_RUNTIME = '55781a4828d6f7b186667cf550380b94b74d08ce040cfc7d2233f4868a34b278'
A_WHEEL = '5a95a2a3fa8c840ae92b7b3aad2d2a77432cd6434951c20d66eda584611b32ee'
HOLDOUT_INDEX_SHA = 'c794ef147a3e33d7b49bd543978b7373771da9d22db0d311116761f00511a03a'
HOLDOUT_FAILURE_SHA = '530ffeaca4c98dc110590b6a3b6c48ea1e967360bf2b829cf035f228c0de1258'
HOLDOUT_POSITIVE_SHA = '901eaeaf569f14b46c7fede4e0e4ee7a81821e8b4d88aa9d4f4c69f9b092f274'
CORE = ('u1','u2','v1','v2')
PRIMARY = (*CORE,'VISIBLE','SEALED')
ORDER = (CORE[0],CORE[0]+'_WARM',CORE[0]+'_NO_IMAGE',*PRIMARY[1:])
THRESHOLD = 16
ATOL = 2e-12
OLD_DIRECTIONS = (*slit.LEGACY_DIRECTIONS,*slit.TILT_DIRECTIONS)


def heading(direction):
    x,y,_=direction
    return math.degrees(math.atan2(y,x)) if math.hypot(x,y)>ATOL else None


def float32(value):
    return struct.unpack('f',struct.pack('f',float(value)))[0]


def cross2(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def area_twice(points):
    return sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(points,points[1:]+points[:1],strict=True))


def exact_aperture(housing, plane):
    vertices=[old.rational_point(p) for p in housing['vertices']]
    edges=Counter()
    for face in housing['faces']:
        if all(vertices[i][2]==plane for i in face):
            require(len(face)==3 and len(set(face))==3,'roof_is_not_current_triangles')
            edges.update(tuple(sorted((a,b))) for a,b in zip(face,face[1:]+face[:1],strict=True))
    require(edges and all(v in (1,2) for v in edges.values()),'roof_has_nonmanifold_boundary')
    adjacency=defaultdict(set)
    for (a,b),count in edges.items():
        if count==1:
            adjacency[a].add(b)
            adjacency[b].add(a)
    require(all(len(v)==2 for v in adjacency.values()),'roof_has_open_boundary_run')
    pending=set(adjacency)
    loops=[]
    while pending:
        start=min(pending)
        ring=[start]
        previous=None
        current=start
        while True:
            following=min(adjacency[current]-{previous})
            if following==start:
                break
            require(following not in ring,'roof_boundary_does_not_close_once')
            ring.append(following)
            previous,current=current,following
        pending.difference_update(ring)
        loops.append(([vertices[i] for i in ring],ring))
    require(len(loops)==2,'known_holdout_roof_does_not_have_perimeter_and_opening')
    (corners,indices), (outer,_) = sorted(loops,key=lambda row:abs(area_twice(row[0])))
    require(len(corners)==4 and abs(area_twice(corners))<abs(area_twice(outer)),
            'inner_boundary_not_single_four_corner_opening')
    require(all(cross2(a,b,c)!=0 for a,b,c in zip(corners,corners[1:]+corners[:1],
                                                corners[2:]+corners[:2],strict=True)),
            'opening_polygon_degenerate')
    return {'plane_z_m':plane,'vertex_indices':indices,'corners_world_m':corners}


def inside(point, polygon):
    crosses=[cross2(a,b,point) for a,b in zip(polygon,polygon[1:]+polygon[:1],strict=True)]
    return min(crosses)>=0 or max(crosses)<=0


def intersects_convex(left,right):
    """Exact SAT for the projected triangle and the independently recovered slit."""
    for polygon in (left,right):
        for a,b in zip(polygon,polygon[1:]+polygon[:1],strict=True):
            orth=(b[1]-a[1],a[0]-b[0])
            values=([p[0]*orth[0]+p[1]*orth[1] for p in shape] for shape in (left,right))
            x,y=values
            if max(x)<min(y) or max(y)<min(x):
                return False
    return True


def at_plane(point,direction,plane):
    if not direction[2]:
        return None
    t=(plane-point[2])/direction[2]
    if t<=0:
        return None
    return tuple(x+t*d for x,d in zip(point,direction,strict=True))


def historical_source(root):
    prior=root.parent/'M4-NEAREST-FOCUS-SLIT-TILT-001/review/admin'
    return prior


def side_map(capture):
    return {row['host_id']:row['visible_get'] for row in capture['display_snapshot']['objects']}


def assert_old_paths_miss(corners, aperture, directions, label):
    for name,d in directions.items():
        ray=old.rational_point(d)
        hits=[at_plane(corner,ray,aperture['plane_z_m']) for corner in corners]
        require(all(hit is not None for hit in hits) and not intersects_convex(hits,aperture['corners_world_m']),
                'old_ray_could_cross_sealed_known_opening/'+label+'/'+name)


def frozen_holdouts(prior, check_pixels=False):
    index_pin, positives_pin, failures_pin=(pin(prior/name) for name in
        ('holdout_inputs/INDEX.json','POSITIVE_VIEWS.json','HOLDOUT_B.json'))
    require([r['sha256'] for r in (index_pin,positives_pin,failures_pin)]==
            [HOLDOUT_INDEX_SHA,HOLDOUT_POSITIVE_SHA,HOLDOUT_FAILURE_SHA],
            'administrator_holdout_inputs_changed')
    index,positive,failure=(read(row['path']) for row in (index_pin,positives_pin,failures_pin))
    out={}
    for label in CORE:
        source=pin(prior/'holdout_inputs'/f'{label}.json')
        require(source['sha256']==index[label]['file_sha256'],'known_regression_source_sha_changed/'+label)
        planned=read(source['path'])
        capture=planned['capture']
        require(planned['case']==label and capture['host_identity']['document_epoch']==index[label]['geometry_sha256'],
                'known_regression_geometry_identity_changed/'+label)
        record=failure[label]
        probes=record['sparse']['focus_view_direction_selection']
        require(record['status']=='unknown' and record['frame_pixels']==[0,0] and record['actual_rasters']==2
                and set(probes['votes'])==set(OLD_DIRECTIONS) and not any(probes['votes'].values())
                and probes['chosen_candidate']=='NORMAL','known_regression_failure_receipt_changed/'+label)
        scene=record['source_frames'][0]['target_to_eye']
        directions={'SCENE':scene,**probes['directions_world']}
        info=positive[label]
        if check_pixels:
            offline=prior/'positive_views'/label
            png,=tuple(offline.glob('*.png'))
            npz,=tuple(offline.glob('*.npz'))
            verified=info['source_frame']
            require(pin(png)['sha256']==verified['png_sha256'] and pin(npz)['sha256']==verified['npz_sha256'],
                    'sealed_reference_aperture_image_changed/'+label)
            oid,target=old.named(capture,'Part')
            corners=old.source_triangle(target,0)
            _,housing=old.named(capture,'Housing')
            aperture=exact_aperture(housing,Fraction(max(v[2] for v in housing['vertices'])))
            assert_old_paths_miss(corners,aperture,directions,label)
            with np.load(npz,allow_pickle=False) as frame, Image.open(png) as image:
                depths,owners=frame['depth'],frame['owners']
                winners=(owners==oid)&(frame['triangle_ids']==frame['face_patch_offsets'][oid])&np.isfinite(depths)&(depths>0)
                y,x=verified['public_pixel']
                pixels=int(np.count_nonzero(winners))
                require(pixels==verified['selected_pixels']>=THRESHOLD and winners[y,x]
                        and np.array_equal(frame['color'],np.asarray(image)),
                        'offline_positive_reference_pixel_without_current_source/'+label)
            seed=tuple(sum(p[i] for p in corners)/3 for i in range(3))
            aim=old.rational_point(verified['target_to_eye'])
            crossing=at_plane(seed,aim,aperture['plane_z_m'])
            require(crossing and inside(crossing,aperture['corners_world_m']),
                    'sealed_positive_camera_does_not_enter_original_aperture/'+label)
            info={'PNG':pin(png),'NPZ':pin(npz),'verified_source_pixels':pixels,
                  'direction_world':verified['target_to_eye'],'yaw_deg':heading(verified['target_to_eye']),
                  'inclination_deg':slit.inclination(verified['target_to_eye'],[0,0,1])}
        out[label]={'source':source,'geometry':planned,'old_directions_world':directions,'positive':info}
    return (index_pin,positives_pin,failures_pin),out


def live_truth(capture,native,truth,retained):
    require(capture['unit']=='m' and capture['coordinate_frame']=='world' and capture['source']=='blender'
            and native['scale_length']==1 and capture['host_identity']['capture_scope']=='complete_scene_meshes',
            'native_live_capture_scope_or_units')
    display=side_map(capture)
    visible=[display[mesh['object_id']] for mesh in capture['meshes']]
    require(len(capture['meshes'])==len(native['objects']) and
            {m['name'] for m in capture['meshes']}=={m['name'] for m in native['objects']},
            'live_fixture_object_scope_changed')
    for saved in native['objects']:
        _,mesh=old.named(capture,saved['name'])
        surface=saved['evaluated']
        require(mesh['vertices']==surface['vertices_world'] and mesh['faces']==surface['triangles']
                and display[mesh['object_id']]==saved['visible'],'live_saved_source_or_display_drift/'+mesh['name'])
    output={}
    for label in PRIMARY:
        case=truth['cases'][label]
        winner,=case['expected_source_triangle_indices']
        oid,target=old.named(capture,case['target'])
        _,reference=old.named(capture,case['reference'])
        corners=old.source_triangle(target,winner)
        gap=old.exact_gap(target,reference,winner)
        require(winner==0 and gap==Fraction(1,16),'frozen_025m_nearest_face_changed/'+label)
        entry={'exact_distance_sq_m2':str(gap)}
        if label in CORE:
            archive=retained[label]
            source=archive['geometry']['capture']
            require(case['sealed_source']['sha256']==archive['source']['sha256'],'fixture_not_frozen_known_regression/'+label)
            translation=old.rational_point(case['translation_m'])
            mapping={'Part':case['target'],'Gauge':case['reference'],'Housing':case['housing']}
            original_display=side_map(source)
            frozen_copy=case['sealed_source_local_copy']
            copy=pin(frozen_copy['path'])
            require((copy['bytes'],copy['sha256'])==(frozen_copy['bytes'],archive['source']['sha256'])
                    and copy['sha256']==frozen_copy['sha256'],'archived_input_copy_drift/'+label)
            for src,name in mapping.items():
                _,a=old.named(source,src)
                _,b=old.named(capture,name)
                saved,=(o for o in native['objects'] if o['name']==name)
                local=[[float32(x) for x in p] for p in a['vertices']]
                translated=[[float(x+d) for x,d in zip(old.rational_point(p),translation,strict=True)] for p in local]
                matrix=np.eye(4)
                matrix[:3,3]=translation
                require(a['faces']==b['faces'] and saved['evaluated']['vertices_local_m']==local
                        and translated==b['vertices'] and saved['matrix_world']==matrix.tolist()
                        and original_display[a['object_id']]==display[b['object_id']],
                        'blender_current_faces_or_float32_local_translation_changed/'+name)
            _,housing=old.named(capture,case['housing'])
            frozen=case['aperture']
            aperture=exact_aperture(housing,Fraction(frozen['plane_z_m']))
            require(set(aperture['vertex_indices'])==set(frozen['vertex_indices'])
                    and set(aperture['corners_world_m'])==set(map(old.rational_point,frozen['corners_world_m'])),
                    'actual_roof_boundary_does_not_match_frozen_slit/'+label)
            assert_old_paths_miss(corners,aperture,archive['old_directions_world'],label)
            mean=lambda points: tuple(sum(p[i] for p in points)/len(points) for i in range(3))
            midpoint,centre=mean(corners),mean(aperture['corners_world_m'])
            ray=old.vsub(centre,midpoint)
            numeric_aim=np.asarray(ray,dtype=np.float64)
            require(inside(centre,aperture['corners_world_m']) and
                    old.independently_unblocked(np.asarray(midpoint,dtype=np.float64),numeric_aim,capture,visible,oid,winner),
                    'independent_continuous_ray_blocked/'+label)
            numeric_aim/=np.linalg.norm(numeric_aim)
            entry.update(aperture=aperture,independent_heading_deg=heading(numeric_aim),
                independent_inclination_deg=slit.inclination(numeric_aim,[0,0,1]),
                old_ray_misses=len(archive['old_directions_world']),sealed_source=archive['source'],
                translation_m=case['translation_m'])
        output[label]=entry
    return output


def aperture_probe(arm,label,work,stages,second):
    stage_name='focus_view_direction_selection'
    counters=('focus_view_probe_views','focus_view_probe_samples','focus_aperture_probe_views',
              'focus_aperture_probe_samples','focus_tilt_probe_views','focus_tilt_probe_samples')
    if second is None:
        require(all(work.get(k,0)==0 for k in counters) and stage_name not in stages,
                'probe_outside_unresolved_cold_first_frame/'+label)
        return {'views':0,'samples':0,'selection_ns':0,'aperture_views':0,'aperture_samples':0}
    phase=stages[stage_name]
    votes,poses=phase['votes'],phase['directions_world']
    choice=phase['chosen_candidate']
    count,samples=(work[k] for k in counters[:2])
    require(phase['grid_size']==8 and set(OLD_DIRECTIONS)<=set(votes)<=set(poses)
            and all(votes[name]==0 for name in OLD_DIRECTIONS)
            and all(type(vote) is int and 0<=vote<=64 for vote in votes.values())
            and type(count) is type(samples) is int and count==len(votes) and samples==count*64
            and 25<=count<=41 and samples<=2624
            and work['focus_tilt_probe_views']==16 and work['focus_tilt_probe_samples']==1024
            and choice in votes and choice==max(votes,key=votes.__getitem__)
            and np.allclose(poses[choice],second['target_to_eye_unit'],rtol=0,atol=ATOL),
            'actual_camera_or_original_sparse_budget_invalid/'+label)
    new={k:v for k,v in votes.items() if k not in OLD_DIRECTIONS}
    cap={}
    if arm=='A':
        require(not new and 'aperture' not in phase and count==25 and choice=='NORMAL',
                'frozen_baseline_already_used_continuous_focus/'+label)
    else:
        aperture=phase['aperture']
        proposed=aperture['proposed_directions']
        if isinstance(proposed,(list,dict)):
            proposed=len(proposed)
        capped=(aperture['scanned_faces'],aperture['boundary_edges'],aperture['loops'],proposed)
        measured=(aperture['proposal_ns'],aperture['probe_ns'])
        require(all(type(i) is int and i>=0 for i in (*capped,*measured))
                and aperture['scanned_faces']<=4096 and aperture['boundary_edges']<=512
                and len(new)<=proposed<=16 and count==25+len(new)
                and all(k.startswith('APERTURE_') for k in new)
                and aperture['probe_views']==work['focus_aperture_probe_views']==len(new)
                and aperture['probe_samples']==work['focus_aperture_probe_samples']==len(new)*64,
                'new_aperture_proposal_or_probe_exceeded_frozen_caps/'+label)
        if label in CORE:
            require(choice in new and votes[choice]>0 and proposed>0,
                    'candidate_direction_without_verified_aperture_support/'+label)
        else:
            require(not any(new.values()) and choice=='NORMAL','sealed_scene_false_aperture_evidence')
        cap={'state':aperture['state'],'scanned_faces':aperture['scanned_faces'],
             'boundary_edges':aperture['boundary_edges'],'loops':aperture['loops'],'proposed':proposed,
             'proposal_ns':aperture['proposal_ns'],'aperture_probe_ns':aperture['probe_ns']}
    return {'views':count,'samples':samples,'selection_ns':old.interval(phase,stage_name)[2],
            'original_views':25,'aperture_views':len(new),'aperture_samples':len(new)*64,
            'votes':votes,'directions_world':poses,'chosen_candidate':choice,**cap}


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
    probe=aperture_probe(arm,label,work,stages,checked[1] if not warm and not no_image and len(checked)==2 else None)
    hit=None
    if not warm and not no_image:
        if prefix=='VISIBLE':
            require(status=='complete' and first==1 and len(checked)==1,'visible_case_did_not_stop_in_first_view')
        elif prefix=='SEALED':
            require(status=='unknown' and first is None and len(checked)==2
                    and all(f['winning_source_pixels']==0 for f in checked),'sealed_case_false_evidence')
        else:
            require(len(checked)==2 and checked[0]['winning_source_pixels']==0,'core_first_view_or_cap_changed/'+label)
            if arm=='A':
                require(status=='unknown' and first is None and checked[1]['winning_source_pixels']==0
                        and checked[1]['inclination_from_face_normal_deg']<1e-9,'baseline_had_qualified_aperture_frame')
            else:
                require(status=='complete' and first==2,'candidate_did_not_get_qualified_second_aperture_frame')
                d,view,projection=old.verify_pose(frame)
                anchor=sample['sampled_pixel']
                with np.load(picked['NPZ']['path'],allow_pickle=False) as npz:
                    world=old.pixel_points(np.asarray([anchor['row']]),np.asarray([anchor['column']]),
                                           npz['depth'],view,projection)[0]
                gap=independent['aperture']
                stage=stages['focus_view_direction_selection']
                selected=stage['aperture']['candidates'][probe['chosen_candidate']]
                housing_index,_=old.named(capture,case['housing'])
                aimed=old.rational_point(selected['point_world_m'])
                centroid=tuple(sum(p[i] for p in (x,y,z))/3 for i in range(3))
                aim=np.asarray(old.vsub(aimed,centroid),dtype=np.float64)
                aim/=np.linalg.norm(aim)
                require(selected['object_index']==housing_index
                        and set(selected['boundary_vertex_indices'])==set(gap['vertex_indices'])
                        and abs(aimed[2]-gap['plane_z_m'])<ATOL
                        and inside(aimed,gap['corners_world_m'])
                        and np.allclose(aim,d,rtol=0,atol=ATOL)
                        and stage['reason']=='aperture_probe_ahead',
                        'selected_aperture_not_derived_from_current_winning_geometry')
                cross=at_plane(old.rational_point(world.tolist()),old.rational_point(d.tolist()),gap['plane_z_m'])
                require(cross is not None and inside(cross,gap['corners_world_m']),
                        'public_pixel_does_not_reproject_through_as_built_aperture')
                hit=list(map(float,cross))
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
            'aperture_intersection_world_m':hit}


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
    for key in CORE:
        gap=proof[key]['aperture']
        gap['plane_z_m']=str(gap['plane_z_m'])
        gap['corners_world_m']=[list(map(str,p)) for p in gap['corners_world_m']]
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
    yaw_tilt={k:b['cases'][k]['constructed_frames'][1] for k in CORE}
    require(all(yaw_tilt[k]['inclination_from_face_normal_deg']<45 for k in ('u1','v1'))
            and all(yaw_tilt[k]['inclination_from_face_normal_deg']>45 for k in ('u2','v2'))
            and all(abs(yaw_tilt[a]['yaw_world_deg']-yaw_tilt[b]['yaw_world_deg'])>10
                    for a,b in (('v1','u1'),('v2','u2'))),
            'candidate_did_not_follow_observed_distinct_yaw_and_inclination')
    return output


def verify_offline_controls(root,cfg,source_sha):
    deadline_pin=cfg['deadline_control']
    require(pin(deadline_pin['path'])==deadline_pin,'deadline_wire_control_changed')
    deadline=read(deadline_pin['path'])
    require(deadline['passed'] and deadline['zero_blender'] and deadline['zero_models']
            and deadline['identity']==source_sha and set(deadline['frames_by_id'])=={
                'expires_after_scene','recovered','same_request'}
            and deadline['frames_by_id']=={'expires_after_scene':['SCENE'],'recovered':['FOCUS'],'same_request':[]}
            and deadline['expiry']['budget_stage']=='focus_before_aperture_proposal',
            'deadline_recovery_not_bound_to_current_install_or_original_two_frame_budget')
    path=root/'preflight/prior_controls/RESULT.json'
    receipt=pin(path)
    require(any(x['sha256']==receipt['sha256'] and Path(x['path']).resolve()==path.resolve()
                for x in cfg['inputs']),'candidate_old_success_control_was_not_frozen')
    retained=read(path)
    require(retained['passed'] and retained['formal_Blender']==retained['models']==0
            and retained['raster_count']==6 and retained['runtime_source_sha256']==source_sha
            and retained['closed_process_exit']==0,'old_success_control_is_not_a_closed_same_candidate')
    for label,views,pixels in (('SLIT_NEAR_NORMAL',25,99783),('SLIT_NEAR_TANGENT',25,41333),('LEGACY_45',9,76373)):
        row=retained['controls'][label]
        counts=row['true_pixels']
        require(row['PNG_and_owner_source_depth_arrays_equal'] and row['raster_count']==2
                and row['probe_views']==views and row['aperture_views']==0
                and counts in (pixels,[0,pixels]),'previous_certified_old_angle_path_regressed/'+label)
    return deadline,receipt


def run(root,phase):
    require(root.name==BATCH and pin(root/'preflight/ADMIN_PLAN.md')['sha256']==PLAN_SHA,
            'wrong_fixed_admin_batch')
    folder=root/'preflight/fixture'
    fixture={key:pin(folder/name) for key,name in (('blend','main.blend'),('truth','TRUTH.json'),
             ('requests','REQUESTS.json'),('source','CURRENT_SOURCE.json'),('asset_binding','ASSET_BINDING.json'))}
    frozen=read(root/'preflight/FROZEN_BASELINE.json')
    require(frozen['batch']==BATCH and frozen['fixture']==fixture
            and frozen['limits']=={'actual_rasters_per_request':2,'minimum_target_pixels':16,
                                  'formal_Blender':2,'model_calls':0},'fixture_or_frozen_budget_changed')
    truth,corpus,native=(read(fixture[key]['path']) for key in ('truth','requests','source'))
    require(truth['asset_sha256']==fixture['blend']['sha256'] and tuple(x['label'] for x in corpus)==ORDER,
            'truth_or_case_order_unbound_from_frozen_scene')
    _,retained=frozen_holdouts(historical_source(root))
    a=arm_audit(root,'A',fixture,truth,corpus,native,retained)
    if phase=='A':
        result=a
        result['baseline_blockers_observed']={key:[f['winning_source_pixels'] for f in a['cases'][key]['constructed_frames']]
                                              for key in CORE}
    else:
        cfg=read(root/'preflight/FROZEN_CANDIDATE.json')
        a_pin=cfg['baseline_audit']
        require(pin(a_pin['path'])==a_pin and read(a_pin['path'])['passed'],'frozen_A_baseline_audit_changed')
        b=arm_audit(root,'B',fixture,truth,corpus,native,retained)
        pair=compare(a,b)
        deadline,legacy=verify_offline_controls(root,cfg,b['runtime_source_sha256'])
        result={'passed':True,'arms':{'A':a,'B':b},'cross_arm':pair,
                'candidate_open_sides':sum(b['cases'][label]['first_valid_frame']==2 for label in CORE),
                'declared_open_sides':len(CORE),'formal_Blender':2,'model_calls':0,
                'offline_legacy_angles':legacy,'deadline':deadline}
    result['fixture']=fixture
    result['audit_script']=pin(__file__)
    result['previous_exact_frame_verifiers']=[pin(PREVIOUS),pin(old.__file__)]
    return result


def calibrate(root):
    prior=historical_source(root)
    pins,known=frozen_holdouts(prior,check_pixels=True)
    prior_batch=prior.parents[1]
    old_audit=pin(prior_batch/'FORMAL_AUDIT.json')
    require(old_audit['sha256']=='4d322603172d1feb76728d54df95efc58b34adc00d1b474cced7228735936aae',
            'prior_formal_B_frame_custody_changed')
    directory=prior_batch/'slots/B'
    truth=read(prior_batch/'preflight/fixture/TRUTH.json')
    capture=read(directory/'initial_capture.json')
    raw={r['label']:r for r in map(json.loads,(directory/'wire/INDEX.jsonl').read_bytes().splitlines())}
    controls={}
    for label in ('SLIT_NEAR_NORMAL','SLIT_NEAR_TANGENT','LEGACY_45','VISIBLE','SEALED',
                  'SLIT_NEAR_NORMAL_WARM','SLIT_NEAR_NORMAL_NO_IMAGE'):
        case=truth['cases'][slit.case_prefix(label)]
        row=raw[label]
        for field in ('tx','rx'):
            require(pin(row[field]['path'])==row[field],'calibration_original_wire_changed')
        tx,rx=(read(row[f]['path']) for f in ('tx','rx'))
        produced=directory/'cases'/label/'PRODUCER.json'
        saved=read(produced)
        proof=slit.audit_call('B',label,directory,tx,rx,saved,capture,row['received_ns']-row['sent_ns'],case,
                              {'slit':{'plane_x_m':Fraction(case['slit']['plane_x_m']),
                                       'required_inclination_bound_deg':case['slit']['possible_tilt_deg'],
                                       'y_interval_m':old.rational_point(case['slit']['y_interval_m']),
                                       'z_interval_m':old.rational_point(case['slit']['z_interval_m'])}}
                              if 'slit' in case else {})
        if label=='SEALED':
            body,_=old.public_payload(rx)
            require('sampled_pixel' not in body['facts']['focus']['sample'] and proof['returned_anchor'] is None
                    and all(f['winning_source_pixels']==0 for f in proof['constructed_frames']),
                    'true_missing_anchor_contract_not_reproduced')
        controls[label]={'tx':row['tx'],'rx':row['rx'],'producer':pin(produced),
                         'source_pixels':[f['winning_source_pixels'] for f in proof['constructed_frames']],
                         'actual_prior_raster_attempts':proof['actual_rasters']}
    # Confirm current saved and reopened mesh rather than generating geometry a second time.
    native=read(root/'preflight/fixture/CURRENT_SOURCE.json')
    truth=read(root/'preflight/fixture/TRUTH.json')
    replay={'unit':'m','coordinate_frame':'world','source':'blender','host_identity':{'capture_scope':'complete_scene_meshes'}}
    replay['meshes']=[{'name':row['name'],'object_id':row['name'],'vertices':row['evaluated']['vertices_world'],
                        'faces':row['evaluated']['triangles']} for row in native['objects']]
    replay['display_snapshot']={'objects':[{'host_id':row['name'],'visible_get':row['visible']} for row in native['objects']]}
    geometry=live_truth(replay,native,truth,known)
    for label in CORE:
        gap=geometry[label]['aperture']
        gap['plane_z_m']=str(gap['plane_z_m'])
        gap['corners_world_m']=[list(map(str,p)) for p in gap['corners_world_m']]
    return {'passed':True,'calibration_only':True,'formal_Blender':0,'models':0,'new_rasters':0,
            'archived_index_positive_and_failure_pins':pins,'archived_previous_formal_audit':old_audit,
            'historical_wires':controls,'historical_regressions':{label:{'source':row['source'],
                 'old_paths_missed':len(row['old_directions_world']),'positive_control':row['positive']}
                 for label,row in known.items()},
            'saved_evaluated_fixture_replay':geometry,'audit_script':pin(__file__),
            'previous_exact_frame_verifiers':[pin(PREVIOUS),pin(old.__file__)]}


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    cli.add_argument('phase',choices=('A','AB','calibrate'))
    cli.add_argument('output',type=Path)
    args=cli.parse_args()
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

