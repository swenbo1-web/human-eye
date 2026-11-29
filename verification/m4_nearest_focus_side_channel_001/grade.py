"""Independently verify local side-arm rays through real evaluated channel walls."""
import argparse
from fractions import Fraction
import importlib.util
import itertools
import json
from pathlib import Path

import numpy as np

PREVIOUS = Path(__file__).resolve().parents[1] / 'm4_nearest_focus_oblique_channel_001' / 'grade.py'
PREVIOUS_SHA = '6ee26cf5d95b16d70357984ed59739eed7e3aa8af00795b67adfd0fbc9f5bba1'
spec = importlib.util.spec_from_file_location('fixed_oblique_grader', PREVIOUS)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
old, thick, thin, slit = prior.old, prior.thick, prior.thin, prior.slit
pin, require, read, heading = old.pin, old.require, old.read, thin.heading
require(pin(PREVIOUS)['sha256'] == PREVIOUS_SHA, 'prior_oblique_grader_changed')
BATCH = 'M4-NEAREST-FOCUS-SIDE-CHANNEL-001'
PLAN_SHA = 'f1423c91837183b9cbcbefb31a8479fb899a14fb11f757ee71d1ed85b37ed905'
A_COMMIT = '64585236096cfc763cc448019b9d9fbc15b2e807'
A_RUNTIME = '41349db5c0d26e4534a17a5c190b6be85f14258ee610d8eea36b862efe7a2213'
A_WHEEL = 'da92bf988881964f6f6bd04715b1a18e0f07ca1c5ed689d5f2b405d66543a8cc'
ARCHIVED_INPUTS = {'k3': 'e8f062c54f5d438360f2a213f65a811aaec9e7312c7a9610130968dde925af01',
                   'k5': '771492a127e1ca9eac1e6a66db20db1ee338bb6ec5f795207439287691651365'}
ARCHIVED_PINS = {
    'HOLDOUT_B.json': 'd0ee8dc9d0eab6f302191cd0032614a3ae5c5f5c78da481f5cefbf91878af51c',
    'HOLDOUT_CAL.json': '013bff685766c31d426c0fa538c50e95fe90c599fd079206496f70bfddcafbd9',
    'K3_ADDITIONAL_CALIBRATION.json': '2ec88f76b059dc533dc55aa9131709212f9c17f87399ca1d833bcd520609f6f7',
    'WALL_PROJECTION_DIAGNOSTIC.json': 'be2bf14d480af80770edc67fa338f53eb38ab08717beefb0e6f206321476859a',
}
CORE = ('k3','SIDE_ARM')
PRIMARY = (*CORE,'k5','VISIBLE','SEALED')
ORDER = ('k3','k3_WARM','k3_NO_IMAGE',*PRIMARY[1:])
THRESHOLD = 16
ATOL = 2e-12
normal_axis, exact_gap = prior.normal_axis, prior.exact_gap
audit_nearest = prior.audit_nearest
ray_unblocked, section_report = prior.ray_unblocked, prior.section_report


def edges(polygon):
    return zip(polygon,polygon[1:]+polygon[:1],strict=True)


def convex(polygon):
    """Orient and verify a convex silhouette, keeping exact collinear boundary vertices."""
    area = prior.signed_area(polygon)
    require(area != 0, 'zero_area_projection')
    loop = polygon if area > 0 else list(reversed(polygon))
    require(all(thin.cross2(a,b,p) >= 0 for a,b in edges(loop) for p in loop),
            'true_endpoint_or_triangle_projection_not_convex')
    return loop


def clip(polygon, a, b, keep_left):
    result = []
    if not polygon:
        return result
    sign = 1 if keep_left else -1
    for p,q in edges(polygon):
        x,y = sign*thin.cross2(a,b,p), sign*thin.cross2(a,b,q)
        if x >= 0 and (not result or result[-1] != p):
            result.append(p)
        if (x < 0 < y) or (y < 0 < x):
            t = x/(x-y)
            pcut = tuple(p[i] + t*(q[i]-p[i]) for i in range(2))
            if not result or result[-1] != pcut:
                result.append(pcut)
    if len(result) > 1 and result[0] == result[-1]:
        result.pop()
    return result if len(result) >= 3 and prior.signed_area(result) > 0 else []


def subtract(polygon, triangle):
    """Partition the current convex cell into disjoint-interior portions outside a triangle."""
    remaining = polygon
    parts = []
    for a,b in edges(triangle):
        outside = clip(remaining,a,b,False)
        if outside:
            parts.append(outside)
        remaining = clip(remaining,a,b,True)
        if not remaining:
            break
    return parts


def centroid(corners):
    return tuple(sum(p[i] for p in corners)/3 for i in range(3))


def exact_shadow_cells(corners, shell, sections, source_rows):
    """Recompute angular cells on an independent, unscaled rational slope plane."""
    axis,sign = normal_axis(corners)
    seed = centroid(corners)

    def project(p):
        offset = old.vsub(p,seed)
        dz = sign*offset[axis]
        require(dz > 0,'actual_occluding_wall_not_ahead_of_source')
        return tuple(x/dz for x in prior.planar(offset,axis))

    near,far = [convex([project(p) for p in row['corners_world_m']]) for row in (sections[0],sections[-1])]
    joint = near
    for a,b in edges(far):
        joint = clip(joint,a,b,True)
    require(joint, 'two_real_mouths_do_not_overlap_even_without_wall')
    cells = [joint]
    visits = perpendicular = 0
    for row in source_rows:
        shadow = [project(p) for p in old.source_triangle(shell,row)]
        if prior.signed_area(shadow) == 0:
            perpendicular += 1
            continue
        triangle = convex(shadow)
        visits += len(cells)
        cells = [part for polygon in cells for part in subtract(polygon,triangle)]
        require(len(cells) <= 1024, 'independent_exact_projection_fixture_too_large')
    return {'cells':cells,'wall_source_rows':source_rows,'initial_area':prior.signed_area(joint)/2,
            'remaining_area':sum((prior.signed_area(p)/2 for p in cells),Fraction()),
            'cell_triangle_checks':visits,'edge_on_triangles':perpendicular}


def negative_all_target_rays(sections):
    """Bound all line segments joining the two full mouth polygons, independent of ray origin."""
    near,middle,far = sections
    axis = near['axis']
    t = (middle['depth']-near['depth'])/(far['depth']-near['depth'])
    flat = [prior.planar(p,axis) for p in middle['corners_world_m']]
    endpoints = [[prior.planar(p,axis) for p in s['corners_world_m']] for s in (near,far)]
    lo,hi = [tuple((1-t)*f(p[i] for p in endpoints[0])+t*f(p[i] for p in endpoints[1])
                   for i in range(2)) for f in (min,max)]
    rectangle = [(lo[0],lo[1]),(hi[0],lo[1]),(hi[0],hi[1]),(lo[0],hi[1])]
    def lifted(p):
        coords = list(p)
        coords.insert(axis,middle['sign']*middle['depth'])
        return tuple(coords)

    def separate(a,b,c,d):
        ca,cb = thin.cross2(a,b,c),thin.cross2(a,b,d)
        cc,cd = thin.cross2(c,d,a),thin.cross2(c,d,b)
        return ca*cb > 0 or cc*cd > 0 or any(
            max(a[i],b[i]) < min(c[i],d[i]) or max(c[i],d[i]) < min(a[i],b[i]) for i in range(2))

    require(lo[0] < hi[0] and lo[1] < hi[1]
            and all(not prior.inside(lifted(p),middle['corners_world_m'],axis,strict=False) for p in rectangle)
            and all(not all(lo[i] <= p[i] <= hi[i] for i in range(2)) for p in flat)
            and all(separate(a,b,c,d) for a,b in edges(rectangle) for c,d in edges(flat)),
            'negative_terminal_interpolation_not_strictly_outside_real_u_cut')
    return {'interpolation_fraction':str(t),'projected_world_axes':[i for i in range(3) if i != axis],
            'outer_interpolation_box':[list(map(str,x)) for x in (lo,hi)],
            'middle_cut_disjoint_from_all_mouth_interpolants':True}


def shadow_report(record):
    return {**record,'cells':[[list(map(str,p)) for p in poly] for poly in record['cells']],
            'initial_area':str(record['initial_area']),'remaining_area':str(record['remaining_area'])}


def analytic_case(capture,case):
    oid,target = old.named(capture,case['target'])
    _,shell = old.named(capture,case['housing'])
    corners = old.source_triangle(target,0)
    sections,wall = prior.recover_channel(shell,corners)
    require(len(sections) == 3 and len(wall) == 32
            and [c['concave'] for c in sections] == [False,True,False],
            'actual_fixture_not_two_convex_mouths_and_one_u_cut_with_32_walls')
    angular = exact_shadow_cells(corners,shell,sections,wall)
    return oid,corners,sections,wall,angular


def frame_ray(scope,raw,capture,producer,oid,sections):
    frame,anchor = raw['frame'],raw['sample']['sampled_pixel']
    result = old.audit_frame(scope,frame,capture,producer,oid,0,anchor)
    direction,view,projection = old.verify_pose(frame)
    with np.load(result['NPZ']['path'],allow_pickle=False) as data:
        p = old.pixel_points(np.array([anchor['row']]),np.array([anchor['column']]),data['depth'],view,projection)[0]
    proof = ray_unblocked(old.rational_point(p),old.rational_point(direction),sections,capture,oid,0)
    return result,proof


def archived_known(root,buffers=True):
    base = root.parent/'M4-NEAREST-FOCUS-OBLIQUE-CHANNEL-001'/'review/admin'
    sources = {key:pin(base/'holdout_inputs'/f'{key}.json') for key in ARCHIVED_INPUTS}
    require(all(sources[key]['sha256']==sha for key,sha in ARCHIVED_INPUTS.items()),
            'independent_sealed_historical_geometry_changed')
    material = {k:read(v['path']) for k,v in sources.items()}
    report = {'sources':sources}
    if not buffers:
        return material,report
    receipts = {name:pin(base/name) for name in ARCHIVED_PINS}
    require(all(receipts[k]['sha256']==sha for k,sha in ARCHIVED_PINS.items()),
            'archived_diagnostic_or_calibration_receipts_changed')
    for label,frozen in material.items():
        source = frozen['capture']
        oid,corners,sections,wall,angular = analytic_case(source,{'target':'Piece','housing':'Shell'})
        directory = base/'holdout_runs'/'B'/label
        files = {k:pin(directory/k) for k in ('REQUEST.json','RESPONSE.json','PRODUCER.json')}
        tx,rx,producer = (read(row['path']) for row in files.values())
        body,images = old.public_payload(rx)
        _,nearest = audit_nearest(source,producer,body,'Piece','Reference',0)
        failed = [old.audit_frame(directory,f,source,producer,oid,0) for f in producer['constructed_frames']]
        expected = read(receipts['HOLDOUT_B.json']['path'])[label]
        counted = [f['winning_source_pixels'] for f in failed]
        require(tx['params']['arguments'] == frozen['arguments'] and body['status'] == 'unknown'
                and body['facts']['focus']['sample'].get('sampled_pixel') is None
                and counted == expected['source_pixels'] == [0,0]
                and len(images)==1 and old.hash_bytes(images[0])==producer['frames'][0]['image_sha256'],
                'old_archived_raw_failure_did_not_replay/'+label)
        diagnostic = read(receipts['WALL_PROJECTION_DIAGNOSTIC.json']['path'])[label]
        require(diagnostic['tested_wall_triangles'] == len(wall) == 32
                and diagnostic['final_convex_cells'] == (4 if label=='k3' else 0)
                and abs(float(angular['remaining_area'])-diagnostic['remaining_positive_area']) < 1e-14
                and float(angular['initial_area']) == diagnostic['two_mouth_angular_area'],
                'current_exact_rational_projection_disagrees_with_archived_cell_diagnostic')
        row = {'raw_public_packets':files, 'zero_frames':failed, 'nearest':nearest,
               'sections':section_report(sections), 'exact_wall_projection':shadow_report(angular)}
        if label == 'k3':
            old_dir = base/'holdout_runs'/'CAL'/label
            new_dir = base/'holdout_runs'/'CAL_FROM_WALL'/label
            original,corrected = (pin(d/'CALIBRATION.json') for d in (old_dir,new_dir))
            initial,adjusted = (read(f['path']) for f in (original,corrected))
            first = old.audit_frame(old_dir,initial['frame'],source,producer,oid,0)
            second,ray = frame_ray(new_dir,adjusted,source,producer,oid,sections)
            correction = read(receipts['K3_ADDITIONAL_CALIBRATION.json']['path'])
            require(initial['sample'].get('sampled_pixel') is None and first['winning_source_pixels'] == 0
                    and first['PNG']['sha256'] == read(receipts['HOLDOUT_CAL.json']['path'])[label]['frame']['png_sha256']
                    and correction['original_calibration_sha256'] == original['sha256']
                    and correction['original_input_sha'] == sources['k3']['sha256']
                    and second['winning_source_pixels'] == correction['frame']['selected_pixels'] == 26847
                    and second['PNG']['sha256'] == correction['frame']['png_sha256'],
                    'archive_wrong_view_and_corrected_same_source_must_both_be_retained')
            row.update(initial_calibration=original,wrong_calibration_frame=first,
                       corrected_calibration=corrected,positive_frame=second,exact_positive_pixel_ray=ray)
        else:
            row['all_two_mouth_rays_blocked'] = negative_all_target_rays(sections)
        report[label] = row
    report['archived_receipts'] = receipts
    return material,report


def live_truth(capture,native,truth,archived):
    require(capture['unit']=='m' and capture['coordinate_frame']=='world'
            and capture['source']=='blender' and native['scale_length']==1
            and capture['host_identity']['capture_scope']=='complete_scene_meshes',
            'actual_native_scope_or_units_changed')
    display=thin.side_map(capture)
    require(len(capture['meshes'])==len(native['objects'])
            and {m['name'] for m in capture['meshes']}=={o['name'] for o in native['objects']},
            'reopened_current_blender_scope_changed')
    by_name={row['name']:row for row in native['objects']}
    for current in native['objects']:
        _,mesh=old.named(capture,current['name'])
        expected=current['evaluated']
        require(mesh['vertices']==expected['vertices_world'] and mesh['faces']==expected['triangles']
                and display[mesh['object_id']]==current['visible'],'actual_rows_or_visibility_drift/'+mesh['name'])
    proof={}
    for label in PRIMARY:
        case=truth['cases'][label]
        winner,=case['expected_source_triangle_indices']
        oid,target=old.named(capture,case['target'])
        _,reference=old.named(capture,case['reference'])
        corners=old.source_triangle(target,winner)
        axis,sign=normal_axis(corners)
        gap=exact_gap(target,reference,winner)
        require(winner==0 and gap==Fraction(case['distance_exact_m'])**2==Fraction(1,16),
                'current_source_face_or_exact_025m_gap_changed/'+label)
        entry={'gap_squared_m2':str(gap),'normal_axis':axis,'normal_sign':sign}
        if label in (*CORE,'k5'):
            registered=case.get('sealed_source_local_copy',case.get('authored_source_local'))
            source_pin=pin(registered['path'])
            require(source_pin['sha256']==registered['sha256'] and source_pin['bytes']==registered['bytes']
                    and (label not in ARCHIVED_INPUTS or source_pin['sha256']==ARCHIVED_INPUTS[label]),
                    'source_pin_drift/'+label)
            local=read(source_pin['path'])
            if label in archived:
                require(local==archived[label],'reopened_asset_not_same_sealed_holdout')
            source=local['capture']
            translation=old.rational_point(case['translation_m'])
            old_display=thin.side_map(source)
            for name,current in {'Piece':case['target'],'Reference':case['reference'],'Shell':case['housing']}.items():
                _,a=old.named(source,name)
                _,b=old.named(capture,current)
                saved=by_name[current]
                f32=[[thin.float32(x) for x in p] for p in a['vertices']]
                world=[[float(x+d) for x,d in zip(old.rational_point(p),translation,strict=True)] for p in f32]
                matrix=np.eye(4)
                matrix[:3,3]=translation
                require(a['faces']==b['faces'] and saved['evaluated']['vertices_local_m']==f32
                        and world==b['vertices'] and saved['matrix_world']==matrix.tolist()
                        and old_display[a['object_id']]==display[b['object_id']],
                        'actual_source_float32_matrix_world_or_display_changed/'+current)
            _,shell=old.named(capture,case['housing'])
            _,corners,sections,wall,angular=analytic_case(capture,case)
            entry.update(sections=sections,wall_source_rows=wall,source_pin=source_pin,
                         exact_wall_projection=angular,
                         declared_sections_are_actual_mesh_edges=prior.verify_design_sections(shell,case))
            if label=='k5':
                require(not angular['cells'] and angular['remaining_area']==0,
                        'negative_has_real_open_angular_region')
                entry['all_two_mouth_rays_blocked']=negative_all_target_rays(sections)
            else:
                direction=old.rational_point(case['independent_nominal_direction'])
                require(angular['cells'] and angular['remaining_area']>0,'positive_has_no_exact_open_angular_region')
                entry['independent_nominal_ray']=ray_unblocked(centroid(corners),direction,sections,capture,oid,winner)
        else:
            panels={name:old.prove_panel_bound(capture,name,panel) for name,panel in case['panels'].items()}
            entry['actual_control_panels']=sorted(panels)
        proof[label]=entry
    return proof


def describe_geometry(proof):
    for key in (*CORE,'k5'):
        proof[key]['sections']=section_report(proof[key]['sections'])
        proof[key]['exact_wall_projection']=shadow_report(proof[key]['exact_wall_projection'])
    return proof


def proposal_evidence(probe,independent,capture,case,corners,direction):
    mesh_index,_ = old.named(capture,case['housing'])
    proposal = probe['selected_proposal']
    path = probe['side_paths'][proposal['path_index']]
    tube = probe['throat_paths'][path['channel_path_index']]
    sections = independent['sections']
    require(proposal['object_index']==path['object_index']==tube['object_index']==mesh_index
            and path['wall_source_triangle_indices']==independent['wall_source_rows']
            and set(tube['near_vertex_indices'])==set(sections[0]['vertex_indices'])
            and set(tube['far_vertex_indices'])==set(sections[-1]['vertex_indices'])
            and len(tube['sections'])==len(proposal['section_points_world_m'])==1
            and {tuple(e) for e in tube['sections'][0]['boundary_source_edges']}
                ==set(sections[1]['boundary_source_edges'])
            and path['state']=='open_blocks' and path['kernel_state']=='empty_proved'
            and path['projected_wall_triangles']==len(independent['wall_source_rows']),
            'side_path_not_bound_to_current_two_rims_interior_cut_and_all_wall_rows')
    axis,sign=normal_axis(corners)
    require(abs(float(sections[1]['depth'])-sign*tube['sections'][0]['plane_point_world_m'][axis])<=ATOL,
            'reported_side_path_wrong_cut_plane')
    seed=centroid(corners)
    direction=old.rational_point(direction)
    crossings=prior.ray_section_hits(seed,direction,sections)
    proposals=[proposal['near_point_world_m'],*proposal['section_points_world_m'],proposal['far_point_world_m']]
    require(np.allclose(np.asarray([list(map(float,p)) for p in crossings]),proposals,rtol=0,atol=ATOL),
            'actual_direction_does_not_cross_all_proposed_world_points')
    angular = tuple(x/(sign*direction[axis]) for x in prior.planar(direction,axis))
    remaining=independent['exact_wall_projection']
    contain=sum(all(thin.cross2(a,b,angular)>=0 for a,b in edges(cell)) for cell in remaining['cells'])
    require(contain>=1 and type(proposal['block_index']) is int
            and 0<=proposal['block_index']<path['final_blocks']
            and proposal['angular_block_area']>0 and proposal['angular_clearance']>0,
            'proposal_outside_independent_remaining_cells_or_false_block')
    ray=ray_unblocked(seed,direction,sections,capture,old.named(capture,case['target'])[0],0)
    return {'selected_source_wall_rows':path['wall_source_triangle_indices'],
            'angular_cell_area_product':proposal['angular_block_area'],
            'angular_clearance_product':proposal['angular_clearance'],
            'actual_angular_slope':[str(x) for x in angular],
            'independent_exact_surviving_cells_at_ray':contain,'proposal_centroid_ray':ray}


def channel_probe(arm,label,work,stages,second):
    stage_name='focus_view_direction_selection'
    counts=('focus_view_probe_views','focus_aperture_probe_views','focus_thick_aperture_probe_views',
            'focus_channel_throat_probe_views','focus_side_channel_probe_views')
    samples=tuple(key.replace('views','samples') for key in counts)
    if second is None:
        require(all(work.get(k,0)==0 for k in (*counts,*samples)) and stage_name not in stages,
                'new_selection_outside_cold_unresolved_first_frame/'+label)
        return {'views':0,'samples':0,'selection_ns':0,'thin_aperture_views':0,'thick_aperture_views':0,
                'channel_throat_views':0,'side_channel_views':0}
    p=stages[stage_name]
    votes,poses,choice=p['votes'],p['directions_world'],p['chosen_candidate']
    fixed=set(thin.OLD_DIRECTIONS)
    families=tuple({key:v for key,v in votes.items() if key.startswith(prefix)}
                   for prefix in ('APERTURE_','THICK_APERTURE_','CHANNEL_THROAT_','SIDE_CHANNEL_'))
    actual=(len(votes),*map(len,families))
    require(p['grid_size']==8 and set(votes)==fixed.union(*(v.keys() for v in families))
            and set(votes)<=set(poses) and all(type(v) is int and 0<=v<=64 for v in votes.values())
            and all(work.get(key,0)==n and work.get(s,0)==64*n
                    for key,s,n in zip(counts,samples,actual,strict=True))
            and all(n<=16 for n in actual[1:]) and actual[0]<=73 and sum(actual[-2:])<=16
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
    older={k:v for k,v in votes.items() if k not in families[-1]}
    if side is None:
        require(not families[-1],'side_probes_without_actual_stage')
    else:
        require(arm=='B' and not any(older.values()) and side['method']=='exact_projected_wall_subtraction'
                and side['minimum_angular_clearance']==2**-30
                and side['probe_views']==len(families[-1])
                and side['probe_samples']==len(families[-1])*64
                and side['probe_views']<=side['proposed_directions']==len(side['candidates'])
                and set(families[-1])<=set(side['candidates'])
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
    if arm=='B' and label in CORE and not any(older.values()):
        require(choice in families[-1] and votes[choice]>0 and isinstance(selected,dict)
                and p['reason']=='side_channel_probe_ahead',
                'required_second_eye_not_selected_by_bounded_side_channel/'+label)
    if label in ('k5','SEALED') or arm=='A' and label=='k3':
        require(choice=='NORMAL' and not any(votes.values()),
                'negative_or_known_old_failure_got_unexpected_sparse_evidence/'+label)
    if arm=='B' and label=='k5':
        require(side and side['state']=='no_open_block' and side['projected_wall_triangles']==32
                and any(x['kernel_state']=='empty_proved' and x['state']=='no_open_block'
                        and x['final_blocks']==0 for x in side['paths']),
                'exact_negative_not_rejected_by_current_wall_subtraction')
    return {'views':len(votes),'samples':len(votes)*64,'votes':votes,'directions_world':poses,
            'chosen_candidate':choice,'selection_ns':old.interval(p,stage_name)[2],
            'thin_aperture_views':actual[1],'thick_aperture_views':actual[2],
            'channel_throat_views':actual[3],'channel_throat_samples':actual[3]*64,
            'throat_state':channel.get('state'),'throat_paths':channel.get('paths',[]),
            'side_channel_views':actual[4],'side_channel_samples':actual[4]*64,
            'side_paths':[] if not side else side['paths'],'side_stage':side,'selected_proposal':selected}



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
            require(status=='complete' and first==1 and len(checked)==1,'visible_case_did_not_stop_in_first_view')
        elif prefix in ('SEALED','k5'):
            require(status=='unknown' and first is None and len(checked)==2
                    and all(f['winning_source_pixels']==0 for f in checked),'negative_case_qualified_false_frame/'+label)
            if arm=='B' and prefix=='k5':
                shell_idx,_=old.named(capture,case['housing'])
                matching=[p for p in probe['side_paths'] if p['object_index']==shell_idx
                          and p['state']=='no_open_block' and p['projected_wall_triangles']==32]
                require(len(matching)==1 and matching[0]['wall_source_triangle_indices']==independent['wall_source_rows']
                        and independent['all_two_mouth_rays_blocked']['middle_cut_disjoint_from_all_mouth_interpolants'],
                        'rejected_negative_did_not_use_its_actual_connected_walls')
        else:
            require(len(checked)==2 and checked[0]['winning_source_pixels']==0,'core_first_frame_or_raster_limit_moved/'+label)
            if arm=='A' and first is None:
                require(status=='unknown' and checked[1]['winning_source_pixels']==0
                        and checked[1]['inclination_from_face_normal_deg']<1e-9,'baseline_zero_did_not_fallback_normal')
            else:
                require(not (arm=='A' and prefix=='k3') and status=='complete' and first==2,
                        'expected_qualified_second_image_not_found_or_old_h3_unexpectedly_clear')
                actual,view,projection=old.verify_pose(frame)
                if arm=='B' and probe['chosen_candidate'].startswith('SIDE_CHANNEL_'):
                    proposal=proposal_evidence(probe,independent,capture,case,(x,y,z),actual)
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
    describe_geometry(proof)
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
            require(all(x[key].tobytes()==y[key].tobytes() for key in ('color','depth','owners','triangle_ids','face_patch_offsets')),
                    'first_original_scene_arrays_changed/'+label)
        if label in CORE and lhs['first_valid_frame']==2:
            af2,bf2=(c['constructed_frames'][1] for c in (lhs,rhs))
            require(af2['target_to_eye_unit']==bf2['target_to_eye_unit'] and af2['PNG']['sha256']==bf2['PNG']['sha256'],
                    'previous_effective_second_eye_not_preserved/'+label)
            with np.load(af2['NPZ']['path'],allow_pickle=False) as x,np.load(bf2['NPZ']['path'],allow_pickle=False) as y:
                require(all(x[key].tobytes()==y[key].tobytes() for key in ('color','depth','owners','triangle_ids','face_patch_offsets')),
                        'previous_effective_second_eye_arrays_changed/'+label)
        output[label]={'same_first_frame_color_depth_owners_source':True,'same_nearest':True,
                       'A_first_valid_frame':lhs['first_valid_frame'],'B_first_valid_frame':rhs['first_valid_frame']}
    return output


def verify_offline_controls(root,cfg,source_sha):
    deadline_pin=cfg['deadline_control']
    require(pin(deadline_pin['path'])==deadline_pin,'deadline_custody_changed')
    deadline=read(deadline_pin['path'])
    require(deadline['passed'] and deadline['zero_blender'] and deadline['zero_models'] and deadline['identity']==source_sha
            and deadline['frames_by_id']=={'expires_after_scene':['SCENE'],'recovered':['FOCUS'],'same_request':[]}
            and deadline['expiry']['budget_stage']=='focus_before_side_channel_proposal',
            'actual_deadline_recovery_not_same_channel_candidate')
    path=root/'preflight/prior_controls/RESULT.json'
    receipt=pin(path)
    require(any(x['sha256']==receipt['sha256'] and Path(x['path']).resolve()==path.resolve()
                for x in cfg['inputs']),'prior_thick_and_thin_controls_not_frozen')
    record=read(path)
    require(record['passed'] and record['formal_Blender']==record['models']==0 and record['raster_count']==18
            and record['runtime_source_sha256']==source_sha and record['closed_process_exit']==0,
            'old_controls_not_closed_same_candidate')
    expected=(('w1',50926),('SHIFTED',59088),('u1',88544),('u2',55834),('v1',51730),('v2',32101),('h3',29654),('SHIFTED_NARROW',27547),('j3',70192))
    for label,count in expected:
        row=record['controls'][label]
        was_thick=label in ('w1','SHIFTED')
        was_channel=label in ('h3','SHIFTED_NARROW','j3')
        require(row['PNG_and_owner_source_depth_arrays_equal'] and row['true_pixels'] in (count,[0,count])
                and row['raster_count']==2 and row['probe_views']==(31 if was_channel else 28 if was_thick else 33)
                and row['thick_aperture_views']==(3 if was_thick or was_channel else 0)
                and row['thin_aperture_views']==(0 if was_thick or was_channel else 8)
                and row['channel_throat_views']==(3 if was_channel else 0) and row['candidate_source']==source_sha,
                'previous_positive_path_did_not_preserve_scope_pixels_or_priority/'+label)
    work_path=root/'preflight/work_limit_control/RESULT.json'
    work_pin=pin(work_path)
    require(any(x==work_pin for x in cfg['inputs']), 'work_cap_receipt_not_frozen')
    work=read(work_path)
    require(work['passed'] and work['identity']==source_sha and work['zero_blender'] and work['zero_models']
            and work['real_process_exits']==[0,0]
            and work['frames_by_id']=={'capped':['SCENE','FOCUS'],'capped_warm':[],
                                      'recovered':['SCENE','FOCUS'],'recovered_warm':[]}
            and work['capped']['side_state']=='cell_check_limit' and work['capped']['status']=='unknown'
            and work['capped']['sample_pixels']==0 and work['recovered']['status']=='complete'
            and work['recovered']['sample_pixels']>=THRESHOLD,
            'cap_control_or_restored_identical_request_not_real')
    return deadline,receipt,work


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
                  previous_exact_frame_verifiers=[pin(PREVIOUS),pin(prior.PREVIOUS),pin(thick.__file__),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)])
    return result


def calibrate(root):
    archived,old_report=archived_known(root)
    native=read(root/'preflight/fixture/CURRENT_SOURCE.json')
    truth=read(root/'preflight/fixture/TRUTH.json')
    home=root/'preflight/side_calibration'
    capture=read(home/'CAPTURE.json')
    fixture=live_truth(capture,native,truth,archived)
    receipt=pin(home/'RESULT.json')
    recorded=read(receipt['path'])
    require(recorded['passed'] and recorded['actual_calibration_rasters']==2 and recorded['Blender']==recorded['models']==0,
            'expected_real_installed_two_offline_calibration_rasters')
    evidence={}
    offsets=list(itertools.accumulate((len(mesh['faces']) for mesh in capture['meshes']),initial=0))
    for label,count in (('k3',26847),('SIDE_ARM',38249)):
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
        hit=ray_unblocked(old.rational_point(p),old.rational_point(d),fixture[label]['sections'],capture,oid,0)
        evidence[label]={'bound_new_fixture_frame':raw_pin,'PNG':png,'NPZ':npz,'selected_pixels':len(ny),
                         'anchor':anchor,'actual_channel_crossings':hit}
    describe_geometry(fixture)
    return {'passed':True,'calibration_only':True,'formal_Blender':0,'models':0,'new_rasters':0,
            'archived_k3_k5':old_report,'current_actual_fixture':fixture,
            'current_calibration_source':pin(home/'CAPTURE.json'),'current_calibration_receipt':receipt,
            'current_calibration_frames':evidence,'audit_script':pin(__file__),
            'previous_exact_frame_verifiers':[pin(PREVIOUS),pin(prior.PREVIOUS),pin(thick.__file__),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)]}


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

