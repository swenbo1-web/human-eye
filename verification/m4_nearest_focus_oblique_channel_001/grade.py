"""Independently verify the actual projected passages and raw bound images for the oblique holdout."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import importlib.util
import itertools
import json
import math
from pathlib import Path

import numpy as np

PREVIOUS = Path(__file__).resolve().parents[1] / 'm4_nearest_focus_channel_throat_001' / 'grade.py'
PREVIOUS_SHA = '3837cd8fbb875bd539bf1722955bd96b845aa074d46b6c4e6f134b2448734071'
spec = importlib.util.spec_from_file_location('fixed_channel_grader', PREVIOUS)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
old, thick, thin, slit = prior.old, prior.thick, prior.thin, prior.slit
pin, require, read, heading = old.pin, old.require, old.read, thin.heading
require(pin(PREVIOUS)['sha256'] == PREVIOUS_SHA, 'prior_channel_grader_changed')
BATCH = 'M4-NEAREST-FOCUS-OBLIQUE-CHANNEL-001'
PLAN_SHA = '4d09008d6d10712f026b8712dcfc8881476c64c24130cc544e4c7d229fb1c2b3'
A_COMMIT = '6e95b3224156a43598fbf30a17501a4421d35601'
A_RUNTIME = '653b261864daa768339b8b21a6cf802081395bc76994362bac51c9ea83b15c67'
A_WHEEL = 'ee511cef7506d814eb6ad7148a4fb8bd42fd48ea84dde8a9656c37a5a3a99f0b'
ARCHIVED_INPUTS = {'j3': '9e3f9f0a9eeec54d48598ab44706913eecfdcca4708254665238fbc0422dfdcb',
                   'h6': '5e535cbf0096814aa84772fb25ecfeaf150fc272c18e27884aad22758dea1981'}
ARCHIVED_B_SHA = 'a6058dfb74e229579077e709d1c6470b31901e8f725784c3922106234e8bce46'
ARCHIVED_CAL_SHA = '1e2f388686295a832d501c00fc8b10959ccca0ba29e06784b25046945313eb82'
CORE = ('j3', 'OBLIQUE_NOTCH')
PRIMARY = (*CORE, 'h6', 'VISIBLE', 'SEALED')
ORDER = ('j3', 'j3_WARM', 'j3_NO_IMAGE', *PRIMARY[1:])
THRESHOLD = 16
ATOL = 2e-12


def normal_axis(corners):
    n = old.vcross(old.vsub(corners[1], corners[0]), old.vsub(corners[2], corners[0]))
    axis, = [i for i, value in enumerate(n) if value]
    return axis, 1 if n[axis] > 0 else -1


def exact_gap(target, reference, winner):
    """Lower bound by normal depth, attained by projecting the reference into the winner."""
    corners = old.source_triangle(target, winner)
    axis, sign = normal_axis(corners)
    base = sign * corners[0][axis]
    depth = lambda p: sign * p[axis]
    separation = None
    for row in range(len(reference['faces'])):
        triangle = old.source_triangle(reference, row)
        level = depth(triangle[0])
        require(all(depth(p) == level for p in triangle)
                and all(old.on_triangle(tuple(corners[0][i] if i == axis else val
                                              for i, val in enumerate(p)), corners) for p in triangle),
                'reference_not_projectable_into_winning_triangle')
        require(separation in (None, base - level), 'reference_does_not_have_fixed_normal_distance')
        separation = base - level
    require(separation is not None and separation > 0, 'no_exact_positive_reference_gap')
    for row in range(len(target['faces'])):
        if row != winner:
            ds = [depth(p) for p in old.source_triangle(target, row)]
            require(min(ds) > base or max(ds) < base - 2 * separation,
                    'nonwinner_normal_lower_bound_failed')
    return separation * separation


def planar(point, axis):
    return tuple(v for i, v in enumerate(point) if i != axis)


def signed_area(polygon):
    return sum(x * v - y * u for (x, y), (u, v) in zip(polygon, polygon[1:] + polygon[:1], strict=True))


def inside(point, polygon, axis, strict=True):
    """Exact even/odd test. Keeping all cyclic edges preserves concave notches."""
    (x, y) = planar(point, axis)
    vertices = [planar(p, axis) for p in polygon]
    parity = False
    for a, b in zip(vertices, vertices[1:] + vertices[:1], strict=True):
        ax, ay = a
        bx, by = b
        if thin.cross2(a, b, (x, y)) == 0 and min(ax, bx) <= x <= max(ax, bx) and min(ay, by) <= y <= max(ay, by):
            return not strict
        if (ay > y) != (by > y) and x < ax + (bx - ax) * (y - ay) / (by - ay):
            parity = not parity
    return parity


def concave(polygon, axis):
    points = [planar(p, axis) for p in polygon]
    signs = {cross > 0 for a, b, c in zip(points, points[1:] + points[:1],
                                         points[2:] + points[:2], strict=True)
             if (cross := thin.cross2(a, b, c))}
    return len(signs) == 2


def recover_channel(shell, corners):
    """Recover a connected tube via original mesh edges, then cut its actual triangulated walls."""
    axis, sign = normal_axis(corners)
    depth = lambda p: sign * p[axis]
    target_depth = depth(corners[0])
    vertices = [old.rational_point(p) for p in shell['vertices']]
    faces = shell['faces']
    incidence, caps = defaultdict(list), defaultdict(list)
    for row, face in enumerate(faces):
        edges = thick.edge_set(face)
        require(len(face) == len(edges) == 3, 'channel_contains_invalid_source_triangle')
        for edge in edges:
            incidence[edge].append(row)
        levels = {depth(vertices[i]) for i in face}
        if len(levels) == 1:
            level, = levels
            if level > target_depth:
                caps[level].append(row)
    require(all(len(rows) == 2 for rows in incidence.values()), 'channel_is_not_closed_manifold')
    mouths = {}
    cap_faces = set()
    for level, rows in sorted(caps.items()):
        counts = Counter(edge for row in rows for edge in thick.edge_set(faces[row]))
        if any(count not in (1, 2) for count in counts.values()):
            continue
        boundary = [edge for edge, count in counts.items() if count == 1]
        loops = thick.rings(boundary)
        if len(loops) != 2:
            continue
        inner, outer = sorted(loops, key=lambda ring: abs(signed_area([planar(vertices[i], axis) for i in ring])))
        require(signed_area([planar(vertices[i], axis) for i in inner]) != 0
                and all(inside(vertices[i], [vertices[j] for j in outer], axis) for i in inner),
                'independent_mouth_is_not_inside_cap')
        mouths[level] = inner
        cap_faces.update(rows)
    require(len(mouths) == 2, 'actual_openings_do_not_identify_two_caps')
    near_level, far_level = sorted(mouths)
    near, far = [thick.edge_set(mouths[level]) for level in (near_level, far_level)]
    seeds = {row for edge in near for row in incidence[edge] if row not in cap_faces}
    require(seeds, 'no_wall_adjacent_to_mouth')
    wall = {min(seeds)}
    queue = list(wall)
    while queue:
        for edge in thick.edge_set(faces[queue.pop()]):
            for row in incidence[edge]:
                if row not in cap_faces and row not in wall:
                    wall.add(row)
                    queue.append(row)
    edges = Counter(edge for row in wall for edge in thick.edge_set(faces[row]))
    require(seeds <= wall and {e for e,count in edges.items() if count == 1} == near | far,
            'actual_connected_wall_does_not_bind_both_mouths')
    levels = sorted({depth(vertices[i]) for row in wall for i in faces[row]})
    require(len(levels) >= 3 and levels[0] == near_level and levels[-1] == far_level,
            'actual_wall_has_no_bounded_interior_cut')
    sections = []
    for level in levels:
        original_edges = defaultdict(set)
        boundary = set()
        for row in sorted(wall):
            cuts = set()
            for a, b in thick.edge_set(faces[row]):
                p, q = vertices[a], vertices[b]
                d, e = depth(p), depth(q)
                for i, pos, z in ((a, p, d), (b, q, e)):
                    if z == level:
                        cuts.add(pos)
                        original_edges[pos].add((i, i))
                if min(d, e) < level < max(d, e):
                    t = (level - d) / (e - d)
                    pos = tuple(x + t * (y - x) for x,y in zip(p,q,strict=True))
                    cuts.add(pos)
                    original_edges[pos].add((a, b))
            require(len(cuts) <= 2, 'unsupported_coplanar_wall_face_at_cut')
            if len(cuts) == 2:
                boundary.add(tuple(sorted(cuts)))
        polygon, = thick.rings(boundary)
        require(signed_area([planar(p, axis) for p in polygon]) != 0, 'zero_area_independent_channel_cut')
        sections.append({'axis': axis, 'sign': sign, 'depth': level, 'corners_world_m': polygon,
                         'vertex_indices': sorted(i for p in polygon for i,j in original_edges[p] if i == j),
                         'boundary_source_edges': sorted({edge for p in polygon for edge in original_edges[p]}),
                         'concave': concave(polygon, axis)})
    return sections, sorted(wall)


def section_report(sections):
    return [{**row, 'depth': str(row['depth']),
             'corners_world_m': [list(map(str,p)) for p in row['corners_world_m']]} for row in sections]


def ray_section_hits(point, direction, sections):
    hits = []
    axis, sign = sections[0]['axis'], sections[0]['sign']
    require(sign * direction[axis] > 0, 'actual_camera_wrong_side_of_channel')
    previous = 0
    for i, section in enumerate(sections):
        t = (section['depth'] - sign * point[axis]) / (sign * direction[axis])
        hit = tuple(x + t * d for x,d in zip(point,direction,strict=True))
        require(t > previous and inside(hit,section['corners_world_m'],axis),
                'actual_pixel_ray_outside_exact_concave_cut/' + str(i))
        previous = t
        hits.append(hit)
    return hits


def ray_unblocked(point, direction, sections, capture, target_index, winner):
    hits = ray_section_hits(point,direction,sections)
    display = thin.side_map(capture)
    tested = 0
    for oid, mesh in enumerate(capture['meshes']):
        if not display[mesh['object_id']]:
            continue
        points = [old.rational_point(v) for v in mesh['vertices']]
        for row, face in enumerate(mesh['faces']):
            if (oid,row) != (target_index,winner):
                tested += 1
                require(not thick.ray_hits_triangle(point,direction,[points[i] for i in face]),
                        'actual_ray_hits_current_displayed_triangle/'+mesh['name']+'/'+str(row))
    return {'entry_points_world_m': [list(map(float,p)) for p in hits],
            'actual_sections_crossed': len(hits), 'displayed_triangle_tests': tested}


def verify_design_sections(shell, case):
    """Prove the authored limiting cycles are actual source boundaries as well as checking axial cuts."""
    points = [old.rational_point(p) for p in shell['vertices']]
    incidence = Counter(edge for face in shell['faces'] for edge in thick.edge_set(face))
    result = []
    for section in case['sections']:
        ring = section['vertex_indices']
        polygon = [points[i] for i in ring]
        require(len(set(ring)) == len(ring)
                and polygon == list(map(old.rational_point,section['corners_world_m']))
                and all(incidence[e] == 2 for e in thick.edge_set(ring)),
                'frozen_section_is_not_actual_blender_wall_cycle')
        result.append({'rows':ring, 'source_edge_count':len(ring)})
    return result


def proposal_evidence(probe, independent, capture, case, corners, direction):
    oid,_ = old.named(capture,case['housing'])
    proposal = probe['selected_proposal']
    path = probe['paths'][proposal['path_index']]
    sections = independent['sections']
    require(proposal['object_index'] == path['object_index'] == oid
            and set(path['near_vertex_indices']) == set(sections[0]['vertex_indices'])
            and set(path['far_vertex_indices']) == set(sections[-1]['vertex_indices'])
            and len(path['sections']) == len(proposal['section_points_world_m']) == len(sections)-2,
            'actual_proposal_does_not_bind_the_reconstructed_tube')
    axis, sign = normal_axis(corners)
    seed = tuple(sum(p[i] for p in corners)/3 for i in range(3))
    hits = ray_section_hits(seed,old.rational_point(direction),sections)
    offers = [proposal['near_point_world_m'],*proposal['section_points_world_m'],proposal['far_point_world_m']]
    require(np.allclose(np.asarray([list(map(float,p)) for p in hits]),offers,rtol=0,atol=ATOL),
            'proposal_not_on_actual_camera_ray')
    actual_concave = [i for i, row in enumerate(sections[1:-1]) if row['concave']]
    require(actual_concave
            and path.get('projection_rule') == 'ordered_boundary_kernel'
            and path.get('concave_sections') == actual_concave,
            'new_case_did_not_use_real_concave_contours')
    for recorded,section in zip(path['sections'],sections[1:-1],strict=True):
        require(abs(float(section['depth'])-sign*recorded['plane_point_world_m'][axis]) <= ATOL
                and {tuple(e) for e in recorded['boundary_source_edges']} == set(section['boundary_source_edges']),
                'reported_path_not_exact_actual_section_source_edges')
    return {'actual_concave_axial_sections': actual_concave, 'candidate_boundary_points_world_m':offers}


def archived_known(root, buffers=True):
    prior_root = root.parent / 'M4-NEAREST-FOCUS-CHANNEL-THROAT-001'
    base = prior_root / 'review/admin'
    sealed = {'j3': pin(base / 'holdout_inputs/j3.json'),
              'h6': pin(prior_root / 'preflight/fixture/sealed_holdout/h6.json')}
    require(all(sealed[key]['sha256'] == value for key,value in ARCHIVED_INPUTS.items()),
            'independent_sealed_source_sha_changed')
    material = {k: read(v['path']) for k,v in sealed.items()}
    report = {'sources': sealed}
    if not buffers:
        return material,report
    a, c = (base / 'holdout_runs' / arm / 'j3' for arm in ('B','CAL'))
    failure, calibration = (pin(base / file) for file in ('HOLDOUT_B.json','HOLDOUT_CAL.json'))
    require(failure['sha256'] == ARCHIVED_B_SHA and calibration['sha256'] == ARCHIVED_CAL_SHA,
            'prior_archived_j3_receipt_changed')
    tx, rx, producer = (read(a/name) for name in ('REQUEST.json','RESPONSE.json','PRODUCER.json'))
    body,images = old.public_payload(rx)
    source = material['j3']['capture']
    oid,nearest = audit_nearest(source,producer,body,'Piece','Reference',0)
    failed = [old.audit_frame(a,f,source,producer,oid,0) for f in producer['constructed_frames']]
    require(tx['params']['arguments'] == material['j3']['arguments']
            and body['status'] == 'unknown' and body['facts']['focus']['sample'].get('sampled_pixel') is None
            and [f['winning_source_pixels'] for f in failed] == read(failure['path'])['j3']['source_pixels'] == [0,0]
            and len(images) == 1 and old.hash_bytes(images[0]) == producer['frames'][0]['image_sha256'],
            'prior_j3_observation_not_same_current_archived_zero_pixels')
    _,shell = old.named(source,'Shell')
    corners = old.source_triangle(source['meshes'][oid],0)
    sections,rows = recover_channel(shell,corners)
    require(sum(c['concave'] for c in sections[1:-1]) == 5,
            'prior_j3_actual_five_concave_axis_sections_missing')
    actual = read(c/'CALIBRATION.json')
    anchor,frame = actual['sample']['sampled_pixel'],actual['frame']
    success = old.audit_frame(c,frame,source,producer,oid,0,anchor)
    require(success['winning_source_pixels'] == read(calibration['path'])['j3']['frame']['selected_pixels'] == 66236
            and actual['work']['raster_attempts'] == 1,'prior_j3_clear_view_not_actual_pixels')
    d,view,projection = old.verify_pose(frame)
    with np.load(success['NPZ']['path'],allow_pickle=False) as data:
        p = old.pixel_points(np.array([anchor['row']]),np.array([anchor['column']]),data['depth'],view,projection)[0]
    report['j3'] = {'raw_public_packets':[pin(a/name) for name in ('REQUEST.json','RESPONSE.json','PRODUCER.json')],
                    'failed_receipt':failure, 'positive_summary':calibration,'zero_frames':failed,
                    'nearest':nearest,'sections':section_report(sections),'wall_source_rows':rows,
                    'positive_frame':success,'positive_frame_receipt':pin(c/'CALIBRATION.json'),
                    'positive_actual_ray':ray_unblocked(old.rational_point(p),old.rational_point(d),
                                                        sections,source,oid,0)}
    return material,report


def live_truth(capture,native,truth,archived):
    require(capture['unit'] == 'm' and capture['coordinate_frame'] == 'world'
            and capture['source'] == 'blender' and native['scale_length'] == 1
            and capture['host_identity']['capture_scope'] == 'complete_scene_meshes',
            'actual_native_scope_or_units_changed')
    display = thin.side_map(capture)
    require(len(capture['meshes']) == len(native['objects'])
            and {m['name'] for m in capture['meshes']} == {o['name'] for o in native['objects']},
            'reopened_current_blender_scope_changed')
    by_name = {row['name']:row for row in native['objects']}
    for current in native['objects']:
        _,mesh = old.named(capture,current['name'])
        expected = current['evaluated']
        require(mesh['vertices'] == expected['vertices_world'] and mesh['faces'] == expected['triangles']
                and display[mesh['object_id']] == current['visible'],'actual_rows_or_visibility_drift/'+mesh['name'])
    proof = {}
    for label in PRIMARY:
        case = truth['cases'][label]
        winner, = case['expected_source_triangle_indices']
        oid,target = old.named(capture,case['target'])
        _,reference = old.named(capture,case['reference'])
        corners = old.source_triangle(target,winner)
        axis,sign = normal_axis(corners)
        gap = exact_gap(target,reference,winner)
        require(winner == 0 and gap == Fraction(case['distance_exact_m'])**2 == Fraction(1,16),
                'current_source_face_or_exact_025m_gap_changed/'+label)
        entry = {'gap_squared_m2':str(gap),'normal_axis':axis,'normal_sign':sign}
        if label in (*CORE,'h6'):
            archive = case.get('sealed_source_local_copy',case.get('authored_source_local'))
            source_pin = pin(archive['path'])
            require(source_pin['sha256'] == archive['sha256'] and source_pin['bytes'] == archive['bytes']
                    and (label not in ARCHIVED_INPUTS or source_pin['sha256'] == ARCHIVED_INPUTS[label]),
                    'approved_known_or_authored_geometry_pin_changed/'+label)
            local = read(archive['path'])
            if label in archived:
                require(local == archived[label],'reopened_asset_local_source_not_same_sealed_holdout')
            source = local['capture']
            translation = old.rational_point(case['translation_m'])
            old_display = thin.side_map(source)
            for name,current in {'Piece':case['target'],'Reference':case['reference'],'Shell':case['housing']}.items():
                _,a = old.named(source,name)
                _,b = old.named(capture,current)
                saved = by_name[current]
                f32 = [[thin.float32(x) for x in p] for p in a['vertices']]
                world = [[float(x+d) for x,d in zip(old.rational_point(p),translation,strict=True)] for p in f32]
                matrix = np.eye(4)
                matrix[:3,3] = translation
                require(a['faces'] == b['faces'] and saved['evaluated']['vertices_local_m'] == f32
                        and world == b['vertices'] and saved['matrix_world'] == matrix.tolist()
                        and old_display[a['object_id']] == display[b['object_id']],
                        'current_f32_local_matrix_world_or_display_changed/'+current)
            _,shell = old.named(capture,case['housing'])
            actual,wall = recover_channel(shell,corners)
            entry.update(sections=actual,wall_source_rows=wall,source_pin=source_pin,
                         declared_sections_are_actual_mesh_edges=verify_design_sections(shell,case))
            if label == 'h6':
                horizontal = [{'plane_z_m':s['depth'], 'corners_world_m':s['corners_world_m']} for s in actual]
                require((axis,sign) == (2,1),'negative_changed_normal_axis')
                entry['no_common_direction'] = prior.prove_blocked(corners,horizontal)
            else:
                inner = [i for i,s in enumerate(actual[1:-1]) if s['concave']]
                require(inner and (label != 'j3' or len(inner) == 5),
                        'known_or_new_concave_sections_lost_after_Blender_f32_rounding/'+label)
                direction = old.rational_point(case['independent_nominal_direction'])
                seed = tuple(sum(p[i] for p in corners)/3 for i in range(3))
                entry['independent_nominal_ray'] = ray_unblocked(seed,direction,actual,capture,oid,winner)
                entry['concave_interior_axial_cuts'] = inner
        else:
            panels = {name:old.prove_panel_bound(capture,name,panel) for name,panel in case['panels'].items()}
            entry['actual_control_panels'] = sorted(panels)
        proof[label] = entry
    return proof



def audit_nearest(capture, producer, body, target_name, reference_name, winner):
    named, fingerprint = old.named, old.fingerprint
    rational_point, source_triangle, on_triangle = old.rational_point, old.source_triangle, old.on_triangle
    vsub, vdot = old.vsub, old.vdot
    focus = body['facts']['focus']
    require(focus==producer['facts']['focus'], 'public_focus_not_same_producer')
    selected_index,target = named(capture,target_name)
    _,reference = named(capture,reference_name)
    expected_sq = exact_gap(target,reference,winner)
    near = focus['nearest_surface']
    w = near['witness']
    instances = capture['host_identity']['object_instances']
    ordered = [{'host_id':mesh['object_id'],'instance_id':instances[mesh['object_id']],
                'vertices':mesh['vertices'],'faces':mesh['faces']} for mesh in capture['meshes']]
    generation = {key:capture['capture_state'][key] for key in ('instance_id','epoch','revision')}
    ref = focus['region_ref']
    require(near['status']=='measured' and w['ordered_geometry_sha256']==fingerprint(ordered)
            and ref['ordered_geometry_sha256']==w['ordered_geometry_sha256']
            and body['binding']['capture_state']==capture['capture_state']
            and body['binding']['scene_revision']==capture['revision']
            and ref['document_epoch']==capture['host_identity']['document_epoch']
            and ref['capture_generation']==generation
            and ref['region_id']=='source-region:'+fingerprint({k:v for k,v in ref.items() if k!='region_id'}),
            'nearest_not_bound_to_original_ordered_capture')
    require(focus['primary_source_triangle_index']==w['a']['source_triangle_index']==winner
            and focus['task_source_triangle_indices']==ref['source_triangle_indices']==[winner]
            and ref['host_id']==target['object_id'] and ref['instance_id']==instances[target['object_id']]
            and focus['reference']['host_id']==reference['object_id']
            and focus['reference']['instance_id']==instances[reference['object_id']],
            'incorrect_bound_primary_or_target_reference')
    points,indices = [],[]
    for label,mesh in (('a',target),('b',reference)):
        endpoint = w[label]
        point = rational_point(endpoint['point_m'])
        row = endpoint['source_triangle_index']
        require(endpoint['host_id']==mesh['object_id']
                and endpoint['instance_id']==instances[mesh['object_id']]
                and on_triangle(point,source_triangle(mesh,row)), 'invalid_endpoint_source_row/'+label)
        points.append(point)
        indices.append(row)
    delta = vsub(*points)
    expected = math.sqrt(float(expected_sq))
    require(vdot(delta,delta)==expected_sq and math.isclose(near['distance_m'],expected,rel_tol=2e-15),
            'independent_exact_distance_mismatch')
    return selected_index, {'distance_m':near['distance_m'],'distance_sq_m2':str(expected_sq),
                             'points_m':[list(map(str,p)) for p in points],'source_rows':indices}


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
            and all(n<=16 for n in actual[1:]) and actual[0] <= 73
            and work['focus_tilt_probe_views']==16 and work['focus_tilt_probe_samples']==1024
            and choice in votes and choice==max(votes,key=votes.__getitem__)
            and np.allclose(poses[choice],second['target_to_eye_unit'],rtol=0,atol=ATOL),
            'physical_second_pose_or_candidate_families_disagree_with_ordinary_quota/'+label)
    prior={k:v for k,v in votes.items() if k not in families[-1]}
    stats={}
    if 'channel_throat' not in p:
        require(not families[-1], 'channel_probes_without_actual_stage')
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
        if arm == 'B' and label in CORE and not any(prior.values()):
            require(choice in families[-1] and votes[choice]>0 and isinstance(proposal,dict)
                    and channel['compatible_channels']>0 and p['reason']=='channel_throat_probe_ahead',
                    'second_frame_without_current_verified_channel_proposal/'+label)
        stats={'state':channel['state'],'proposal_ns':channel['proposal_ns'],
               'channel_probe_ns':channel['probe_ns'],'selected_proposal':proposal,
               'paths':channel['paths'],'section_planes':channel['section_planes'],
               **{k:channel[k] for k in caps}}
    if label in ('h6','SEALED') or arm=='A' and label=='j3':
        require(choice=='NORMAL' and not any(votes.values()),
                'negative_or_known_old_failure_got_unexpected_sparse_evidence/'+label)
    return {'views':len(votes),'samples':len(votes)*64,'votes':votes,'directions_world':poses,
            'chosen_candidate':choice,'selection_ns':old.interval(p,stage_name)[2],
            'thin_aperture_views':actual[1],'thick_aperture_views':actual[2],
            'channel_throat_views':actual[3],'channel_throat_samples':actual[3]*64,**stats}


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
        elif prefix in ('SEALED','h6'):
            require(status=='unknown' and first is None and len(checked)==2
                    and all(f['winning_source_pixels']==0 for f in checked),'negative_case_qualified_false_frame/'+label)
        else:
            require(len(checked)==2 and checked[0]['winning_source_pixels']==0,'core_first_frame_or_raster_limit_moved/'+label)
            if arm=='A' and first is None:
                require(status=='unknown' and checked[1]['winning_source_pixels']==0
                        and checked[1]['inclination_from_face_normal_deg']<1e-9,'baseline_zero_did_not_fallback_normal')
            else:
                require(not (arm=='A' and prefix=='j3') and status=='complete' and first==2,
                        'expected_qualified_second_image_not_found_or_old_h3_unexpectedly_clear')
                actual,view,projection=old.verify_pose(frame)
                if arm=='B' and probe['chosen_candidate'].startswith('CHANNEL_THROAT_'):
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
    require(record['passed'] and record['formal_Blender']==record['models']==0 and record['raster_count']==16
            and record['runtime_source_sha256']==source_sha and record['closed_process_exit']==0,
            'old_controls_not_closed_same_candidate')
    expected=(('w1',50926),('SHIFTED',59088),('u1',88544),('u2',55834),('v1',51730),('v2',32101),('h3',29654),('SHIFTED_NARROW',27547))
    for label,count in expected:
        row=record['controls'][label]
        was_thick=label in ('w1','SHIFTED')
        was_channel=label in ('h3','SHIFTED_NARROW')
        require(row['PNG_and_owner_source_depth_arrays_equal'] and row['true_pixels'] in (count,[0,count])
                and row['raster_count']==2 and row['probe_views']==(31 if was_channel else 28 if was_thick else 33)
                and row['thick_aperture_views']==(3 if was_thick or was_channel else 0)
                and row['thin_aperture_views']==(0 if was_thick or was_channel else 8)
                and row['channel_throat_views']==(3 if was_channel else 0) and row['candidate_source']==source_sha,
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
        deadline,legacy=verify_offline_controls(root,cfg,b['runtime_source_sha256'])
        result={'passed':True,'arms':{'A':a,'B':b},'cross_arm':contrast,
                'candidate_open_sides':sum(b['cases'][key]['first_valid_frame']==2 for key in CORE),
                'declared_open_sides':len(CORE),'formal_Blender':2,'model_calls':0,
                'offline_thick_and_thin_legacy':legacy,'deadline':deadline}
    result.update(fixture=fixture,archived_source=source_receipt,audit_script=pin(__file__),
                  previous_exact_frame_verifiers=[pin(PREVIOUS),pin(thick.__file__),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)])
    return result


def calibrate(root):
    archived,old_report=archived_known(root)
    native=read(root/'preflight/fixture/CURRENT_SOURCE.json')
    truth=read(root/'preflight/fixture/TRUTH.json')
    home=root/'preflight/oblique_calibration'
    capture=read(home/'CAPTURE.json')
    fixture=live_truth(capture,native,truth,archived)
    receipt=pin(home/'RESULT.json')
    recorded=read(receipt['path'])
    require(recorded['passed'] and recorded['actual_calibration_rasters']==2 and recorded['Blender']==recorded['models']==0,
            'expected_real_installed_two_offline_calibration_rasters')
    evidence={}
    offsets=list(itertools.accumulate((len(mesh['faces']) for mesh in capture['meshes']),initial=0))
    for label in CORE:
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
                    and mask[y,x] and len(ny)==raw['confirmed_source_pixels']>=THRESHOLD
                    and anchor['source_triangle_index']==0,'current_offline_pixel_or_source_offset_invalid')
            old.check_point_cloud(old.pixel_points(ny,nx,depths,view,projection),old.source_triangle(target,0))
            p=old.pixel_points(np.asarray([y]),np.asarray([x]),depths,view,projection)[0]
        hit=ray_unblocked(old.rational_point(p),old.rational_point(d),fixture[label]['sections'],capture,oid,0)
        evidence[label]={'bound_new_fixture_frame':raw_pin,'PNG':png,'NPZ':npz,'selected_pixels':len(ny),
                         'anchor':anchor,'actual_channel_crossings':hit}
    for label in (*CORE,'h6'):
        fixture[label]['sections']=section_report(fixture[label]['sections'])
    return {'passed':True,'calibration_only':True,'formal_Blender':0,'models':0,'new_rasters':0,
            'archived_j3_h6':old_report,'current_actual_fixture':fixture,
            'current_calibration_source':pin(home/'CAPTURE.json'),'current_calibration_receipt':receipt,
            'current_calibration_frames':evidence,'audit_script':pin(__file__),
            'previous_exact_frame_verifiers':[pin(PREVIOUS),pin(thick.__file__),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)]}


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

