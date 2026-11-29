"""Audit true fan partitions and actual native image observations of the two-throat fixture."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import importlib.util
import itertools
import json
import math
from pathlib import Path

import numpy as np

PREVIOUS=Path(__file__).resolve().parents[1]/'m4_nearest_focus_coplanar_section_001'/'grade.py'
PREVIOUS_SHA='e5031e67a55466e3871c57771cfe66f104baed9077c0826604b892a977c77b08'
spec=importlib.util.spec_from_file_location('fixed_coplanar_grader',PREVIOUS)
cp=importlib.util.module_from_spec(spec)
spec.loader.exec_module(cp)
wall_grade,side_grade,prior=cp.wall_grade,cp.side_grade,cp.prior
old,thick,thin,slit=cp.old,cp.thick,cp.thin,cp.slit
pin,require,read,heading=old.pin,old.require,old.read,thin.heading
require(pin(PREVIOUS)['sha256']==PREVIOUS_SHA,'prior_coplanar_grader_changed')
BATCH='M4-NEAREST-FOCUS-PLANAR-FAN-001'
PLAN_SHA='fac26ee4b1d8879789a86e7d31d40761e12f8fac75203425f7277f61b862bee9'
A_COMMIT='8cde571998d413ca847749ee61a73ff3b487f0fa'
A_RUNTIME='8a66cb1bc4f37d574513ffeddb6e523a99c29ec2b9b46aace92aadae8626a121'
ARCHIVED_INPUTS={'c21':'76121e7d016d876fe16332555d43d4477a334b040c39c4c8cef669381c809531',
                 'd27':'6a0139596e2be1d0f83efb8993d1abbfcd780210b112c69d53e9d16ca8903429'}
ARCHIVED_PINS={'HOLDOUT_B.json':'70064397a51f855a0f475a794886f338860690b8407a72f4589ac621fbc19469',
               'five_fan_diagnostic/HOLDOUT_B.json':'de8df3afefc9c5ed96864a1d4eff8124d0a5fe3d0414a051074aec4ef5bdc0ea',
               'HOLDOUT_CAL.json':'37a0b357cf62b88c8420652a30f3e1cc1019432e64f27576e27107611a27ccba',
               'five_fan_diagnostic/HOLDOUT_CAL.json':'dc73d2335aa2adf27e7ef21e0fe034305abe818d73fb94344e91ba3da0217153'}
CORE=('d27','c21')
PRIMARY=(*CORE,'VISIBLE','SEALED')
ORDER=('d27','d27_WARM','d27_NO_IMAGE',*PRIMARY[1:])
THRESHOLD=16
ATOL=2e-12
normal_axis,exact_gap=cp.normal_axis,cp.exact_gap
audit_nearest,ray_unblocked=cp.audit_nearest,cp.ray_unblocked
centroid,vector_triangle=cp.centroid,cp.vector_triangle
read_actual_ray,verify_actual_native_wire=cp.read_actual_ray,cp.verify_actual_native_wire


def dominant(normal):
    return max(range(3),key=lambda i:abs(normal[i]))


def oriented_projection(points,axis):
    projected=[prior.planar(p,axis) for p in points]
    return projected if prior.signed_area(projected)>0 else list(reversed(projected))


def shares_positive_area(a,b):
    return bool(wall_grade.cut_intersection(a,b))


def verify_partition(parent, children):
    """Euclidean source-face cover by exact inclusion, pairwise disjoint interiors and area."""
    n=vector_triangle(parent)
    require(any(n),'original_coarse_face_degenerate')
    axis=dominant(n)
    outer=oriented_projection(parent,axis)
    inner=[]
    for face in children:
        require(old.vdot(vector_triangle(face),n)>0 and all(old.on_triangle(p,parent) for p in face),
                'fine_face_outside_actual_coarse_face_or_bad_winding')
        inner.append(oriented_projection(face,axis))
    require(sum(prior.signed_area(tri) for tri in inner)==prior.signed_area(outer)
            and not any(shares_positive_area(a,b) for a,b in itertools.combinations(inner,2)),
            'actual_subdivision_has_overlap_or_missing_area')


def equivalent_geometry(fine,coarse,shift):
    """Independently map each native fine row into the unique exact oriented parent."""
    shift=old.rational_point(shift)
    moved=[old.vsub(old.rational_point(p),shift) for p in coarse['vertices']]
    parents=[[moved[j] for j in f] for f in coarse['faces']]
    require(len(parents)==64 and len(fine['faces'])==160,'actual_native_face_counts_changed')
    parent_map=[]
    children=defaultdict(list)
    for child,row in enumerate(fine['faces']):
        triangle=[old.rational_point(fine['vertices'][i]) for i in row]
        axis_normal=vector_triangle(triangle)
        matches=[i for i,parent in enumerate(parents) if old.vdot(vector_triangle(parent),axis_normal)>0
                 and all(old.on_triangle(p,parent) for p in triangle)]
        require(len(matches)==1,'fine_face_does_not_bind_unique_oriented_physical_parent/'+str(child))
        idx,=matches
        parent_map.append(idx)
        children[idx].append(triangle)
    require(len(children)==64 and Counter(map(len,children.values()))=={1:40,5:24},
            'exact_coarse_face_partition_count_drift')
    for i,parent in enumerate(parents):
        verify_partition(parent,children[i])
    return {'same_exact_oriented_closed_surface':True,'native_fine_to_coarse_source_rows':parent_map,
            'fine_faces':160,'coarse_faces':64,'subdivided_coarse_faces':24,'intact_coarse_source_faces':40}


def segments_touch(a,b,c,d):
    if any(max(a[i],b[i])<min(c[i],d[i]) or max(c[i],d[i])<min(a[i],b[i]) for i in range(2)):
        return False
    x,y=thin.cross2(a,b,c),thin.cross2(a,b,d)
    z,t=thin.cross2(c,d,a),thin.cross2(c,d,b)
    return x*y<=0 and z*t<=0


def prove_planar_disk(mesh,vertex,claimed_rows=None,claimed_ring=None):
    """Verify a genuine one-cover disk using oriented edges, a simple rim and area overlap."""
    incident=[i for i,f in enumerate(mesh['faces']) if vertex in f]
    if claimed_rows is not None:
        require(incident==claimed_rows,'claimed_fan_omits_original_evaluated_source_rows')
    require(5<=len(incident)<=16,'high_valence_star_outside_proved_local_scope')
    ring={}
    child=[]
    xyz=[old.rational_point(p) for p in mesh['vertices']]
    centre=xyz[vertex]
    for row in incident:
        tri=mesh['faces'][row]
        require(len(tri)==3 and len(set(tri))==3,'duplicate_or_degenerate_triangle_on_native_fan')
        i=tri.index(vertex)
        u,v=tri[(i+1)%3],tri[(i+2)%3]
        require(u not in ring,'overlapping_or_inconsistent_chain_fan')
        ring[u]=v
        child.append([centre,xyz[u],xyz[v]])
    root=min(ring)
    cycle=[root]
    follower=ring[root]
    while follower!=root:
        require(follower not in cycle and follower in ring,'open_or_multiple_native_fan_cycles')
        cycle.append(follower)
        follower=ring[follower]
    require(len(cycle)==len(ring),'component_wrap_is_not_one_native_boundary_cycle')
    if claimed_ring is not None:
        require(claimed_ring==cycle,'published_ring_not_the_actual_oriented_original_boundary')
    n=vector_triangle(child[0])
    require(any(n) and len({xyz[i] for i in cycle})==len(cycle)
            and all(old.vdot(old.vsub(xyz[i],centre),n)==0 for i in cycle)
            and all(old.vdot(vector_triangle(t),n)>0 for t in child),
            'original_raw_fan_is_nonplanar_degenerate_or_folded')
    axis=dominant(n)
    polygon=[xyz[i] for i in cycle]
    rim=[prior.planar(p,axis) for p in polygon]
    sides=list(side_grade.edges(rim))
    require(prior.inside(centre,polygon,axis,strict=True)
            and not any(segments_touch(*side,*other)
                        for i,side in enumerate(sides)
                        for j,other in enumerate(sides) if i+1<j and (i,j)!=(0,len(sides)-1)),
            'native_fan_boundary_has_touch_crossing_or_center_outside')
    triangles=[oriented_projection(t,axis) for t in child]
    require(not any(shares_positive_area(a,b) for a,b in itertools.combinations(triangles,2))
            and sum(prior.signed_area(t) for t in triangles)==abs(prior.signed_area(rim)),
            'native_fan_double_covers_or_leaves_part_of_its_boundary')
    return {'actual_native_vertex':vertex,'actual_native_rows':incident,'oriented_boundary':cycle,
            'independent_method':'exact orientation, simple ring, pairwise disjoint interiors and area equality'}


def prove_straight_crease(mesh,vertex,rows,ring):
    real=[i for i,f in enumerate(mesh['faces']) if vertex in f]
    require(real==rows and len(rows)==len(ring)==4 and all(len(set(mesh['faces'][i]))==3 for i in rows),
            'straight_crease_proof_not_all_original_four_face_rows')
    v=[old.rational_point(p) for p in mesh['vertices']]
    centre=v[vertex]
    a,b,c,d=map(v.__getitem__,ring)
    side1,side2=(a,b,c),(c,d,a)
    require(old.on_triangle(centre,side1) and old.on_triangle(centre,side2)
            and all(not x for x in old.vcross(old.vsub(a,centre),old.vsub(c,centre)))
            and old.vdot(old.vsub(a,centre),old.vsub(c,centre))<0,
            'discarded_straight_crease_vertex_actually_bends_or_leaves_both_original_sides')
    first=[]; second=[]
    for row in rows:
        tri=[v[i] for i in mesh['faces'][row]]
        if all(old.on_triangle(p,side1) for p in tri):
            first.append(tri)
        else:
            second.append(tri)
    require(len(first)==len(second)==2,'straight_crease_does_not_partition_two_oriented_parent_faces')
    verify_partition(side1,first)
    verify_partition(side2,second)
    return {'actual_native_vertex':vertex,'actual_native_rows':real,'same_two_oriented_supports':True}


def real_sections(capture,case):
    oid,target=old.named(capture,case['target'])
    sid,shell=old.named(capture,case['housing'])
    corners=old.source_triangle(target,0)
    sections,wall=prior.recover_channel(shell,corners)
    require(normal_axis(corners)==(1,1) and len(wall)==(120 if len(shell['faces'])==160 else 24),
            'actual_channel_not_matching_current_two_throat_mesh')
    return oid,sid,corners,sections,wall


def int_heights(sections):
    return [r['depth'] for r in sections[1:-1]]


def read_star_statistics(shell,wall):
    count=Counter()
    for row in wall:
        count.update(shell['faces'][row])
    return count


A_WHEEL='f91b34f184d5fa558402ad0b307db19d3018f3057f0c0c42970fd1ea97ba433f'

def archived_known(root,buffers=True):
    base=root.parent/'M4-NEAREST-FOCUS-COPLANAR-SECTION-001'/'review/admin'
    folders={'c21':base,'d27':base/'five_fan_diagnostic'}
    sources={k:pin(folders[k]/'holdout_inputs'/f'{k}.json') for k in CORE}
    require(all(sources[k]['sha256']==sha for k,sha in ARCHIVED_INPUTS.items()),'prior_tessellation_inputs_changed')
    material={k:read(sources[k]['path']) for k in CORE}
    sh=[]
    for k in CORE:
        src=material[k]['capture']
        _,mesh=old.named(src,'Shell')
        sh.append(mesh)
    require(material['c21']['capture']['meshes'][:2]==material['d27']['capture']['meshes'][:2],
            'prior_target_or_reference_changed')
    origin=equivalent_geometry(*sh,(0,0,0))
    report={'sources':sources,'independently_proved_same_surface':origin}
    if not buffers:
        return material,report
    refs={k:pin(base/k) for k in ARCHIVED_PINS}
    require(all(refs[k]['sha256']==sha for k,sha in ARCHIVED_PINS.items()),
            'prior_spatial_or_calibration_receipt_changed')
    saved={}
    for label in CORE:
        source=material[label]['capture']
        case={'target':'Piece','housing':'Shell'}
        oid,_,_,sections,_=real_sections(source,case)
        directory=folders[label]/'holdout_runs/B'/label
        files={name:pin(directory/name) for name in ('REQUEST.json','RESPONSE.json','PRODUCER.json')}
        tx,rx,producer=(read(v['path']) for v in files.values())
        public,images=old.public_payload(rx)
        _,nearest=audit_nearest(source,producer,public,'Piece','Reference',0)
        sample=public['facts']['focus']['sample']
        frames=[]
        for frame in producer['constructed_frames']:
            anchor=sample.get('sampled_pixel') if sample['frame_identity']==frame['frame_identity'] else None
            frames.append(old.audit_frame(directory,frame,source,producer,oid,0,anchor))
        expected=[0,34545] if label=='c21' else [0,0]
        readout=next(row for row in frames if row['frame_identity']==sample['frame_identity'])
        require(tx['params']['arguments']==material[label]['arguments']
                and [x['winning_source_pixels'] for x in frames]==expected
                and read(folders[label]/'HOLDOUT_B.json')[label]['source_pixels']==expected
                and len(images)==1 and images[0]==Path(readout['PNG']['path']).read_bytes()
                and public['status']==('complete' if label=='c21' else 'unknown')
                and bool(sample.get('sampled_pixel'))==(label=='c21'),
                'old_actual_capture_does_not_reproduce_tessellation_limit/'+label)
        path,=producer['stages']['focus_view_direction_selection']['channel_throat']['paths']
        require(path['state']==('compatible' if label=='c21' else 'section_limit'),'prior_rejection_reason_changed')
        if label=='d27':
            red=path['section_reduction']
            require(red['state']=='section_limit'
                    and red['raw_station_count']==29 and red['retained_station_count']==26,
                    'prior_outcome_not_real_high_valence_issue')
        c=folders[label]/'holdout_runs/CAL'/label
        forced=pin(c/'CALIBRATION.json')
        raw=read(forced['path'])
        checked,ray=side_grade.frame_ray(c,raw,source,producer,oid,sections)
        require(checked['winning_source_pixels']==34243 and raw['work']['raster_attempts']==1
                and checked['PNG']['sha256']==read(folders[label]/'HOLDOUT_CAL.json')[label]['frame']['png_sha256'],
                'prior_calibration_does_not_use_current_bound_target_pixels')
        saved[label]=(source,oid,checked)
        report[label]={'wire':files,'observed_frames':frames,'nearest':nearest,'actual_channel_state':path['state'],
                       'all_raw_sections':prior.section_report(sections),'forced_view':checked,
                       'forced_view_receipt':forced,'forced_view_ray':ray}
    (l,oid,a),(r,pid,b)=(saved[k] for k in CORE)
    with np.load(a['NPZ']['path'],allow_pickle=False) as x,np.load(b['NPZ']['path'],allow_pickle=False) as y:
        lx=(x['owners']==oid)&(x['triangle_ids']==x['face_patch_offsets'][oid])
        ry=(y['owners']==pid)&(y['triangle_ids']==y['face_patch_offsets'][pid])
        require(a['PNG']['sha256']==b['PNG']['sha256'] and np.array_equal(lx,ry)
                and x['depth'][lx].tobytes()==y['depth'][ry].tobytes(),
                'same_archived_forced_view_target_mask_or_depth_not_identical')
    report.update(archived_receipts=refs,same_forced_target_mask_and_depth=True)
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
        if label in CORE:
            registered=case['sealed_source_local_copy']
            file=pin(registered['path'])
            require(file['sha256']==registered['sha256']==ARCHIVED_INPUTS[label]
                    and file['bytes']==registered['bytes'],'prior_capture_pin_drift/'+label)
            local=read(file['path'])
            require(local==archived[label],'reopened_registered_holdout_not_same_sealed_source')
            source=local['capture']
            declared=old.rational_point(case['translation_m'])
            require(declared==((0,0,0) if label=='d27' else (24,0,0)),'fixture_stored_translation_changed')
            old_display=thin.side_map(source)
            for key,current in {'Piece':case['target'],'Reference':case['reference'],'Shell':case['housing']}.items():
                _,a=old.named(source,key)
                _,b=old.named(capture,current)
                saved=by_name[current]
                f32=[[thin.float32(x) for x in p] for p in a['vertices']]
                world=[[float(x+d) for x,d in zip(old.rational_point(p),declared,strict=True)] for p in f32]
                matrix=np.eye(4)
                matrix[:3,3]=declared
                require(a['faces']==b['faces'] and saved['evaluated']['vertices_local_m']==f32
                        and world==b['vertices'] and saved['matrix_world']==matrix.tolist()
                        and old_display[a['object_id']]==display[b['object_id']],
                        'actual_source_float32_matrix_world_or_display_changed/'+current)
            _,sid,_,sections,wall=real_sections(capture,case)
            require(len(int_heights(sections))==(29 if label=='d27' else 2),'reopened_raw_height_count_changed')
            shell=capture['meshes'][sid]
            count=read_star_statistics(shell,wall)
            high_valence=[]
            if label=='d27':
                high_valence=[prove_planar_disk(shell,i) for i,c in sorted(count.items()) if c==5]
                require(len(high_valence)==24,'missing_actual_24_high_valence_native_stars')
            direction=old.rational_point(case['independent_nominal_direction'])
            entry.update(sections=sections,wall_source_rows=wall,wall_index=sid,source_pin=file,
                         design_cycles=prior.verify_design_sections(shell,case),high_valence_proofs=high_valence,
                         independent_nominal_ray=ray_unblocked(centroid(corners),direction,sections,capture,oid,winner))
        else:
            panels={name:old.prove_panel_bound(capture,name,panel) for name,panel in case['panels'].items()}
            entry['actual_control_panels']=sorted(panels)
        proof[label]=entry
    boxes=[capture['meshes'][proof[k]['wall_index']] for k in CORE]
    proof['pair_equivalence']=equivalent_geometry(*boxes,(24,0,0))
    proof['true_physical_heights']=int_heights(proof['c21']['sections'])
    require(len(proof['true_physical_heights'])==2
            and set(proof['true_physical_heights'])<=set(int_heights(proof['d27']['sections'])),
            'complete_mesh_proof_must_keep_two_distinct_real_throats')
    return proof


def describe_geometry(proof):
    for key in CORE:
        item=proof[key]
        item['sections']=prior.section_report(item['sections'])
    proof['true_physical_heights']=list(map(str,proof['true_physical_heights']))
    return proof



def verify_reduction(capture,independent,throat,path,corners,all_cases,arm):
    report=path['section_reduction']
    shell=capture['meshes'][independent['wall_index']]
    sections=independent['sections']
    expected=2 if arm=='B' else 26
    require(report['state']==('reduced' if arm=='B' else 'section_limit')
            and report['raw_station_count']==report['raw_distinct_height_count']==29
            and report['retained_station_count']==expected
            and len(report['removed_groups'])==29-expected
            and report['faces_scanned']==len(shell['faces'])==160 and report['vertices_tested']<=256
            and report['faces_scanned']<=throat['section_reduction_faces_scanned']<=4096
            and report['vertices_tested']<=throat['section_reduction_vertices_tested']<=256,
            'actual_reduction_work_or_physical_cut_count_drift')
    seed=centroid(corners)
    axis=1
    raw=[z-seed[axis] for z in int_heights(sections)]
    keep=[z-seed[axis] for z in all_cases['true_physical_heights']]
    require(np.allclose(report['raw_heights_m'],np.asarray(raw,dtype=float),rtol=0,atol=ATOL),
            'quotas_or_raw_height_list_not_from_actual_source_rows')
    actual_rings={v['depth']:set(v['vertex_indices']) for v in sections}
    expected_fans={p['actual_native_vertex']:p for p in independent['high_valence_proofs']}
    verified_fans=set()
    dropped=[]
    for group in report['removed_groups']:
        relative=Fraction(group['height_m'])
        level=min(actual_rings,key=lambda z:abs(z-seed[axis]-relative))
        require(abs(float(level-seed[axis]-relative))<=ATOL and level not in dropped,'unbound_or_duplicate_height_proof')
        drops={v['vertex_index'] for v in group['proofs']}
        expected_vertices={i for i,v in enumerate(shell['vertices']) if Fraction(v[axis])==level
                           and any(i in shell['faces'][row] for row in independent['wall_source_rows'])}
        require(drops==expected_vertices and len(drops)==len(group['proofs'])
                and level not in all_cases['true_physical_heights'],
                'proof_skipped_real_physical_cut_or_omitted_some_actual_wall_vertices')
        for witness in group['proofs']:
            i=witness['vertex_index']
            rows=witness['face_source_triangle_indices']
            ring=witness['ring_vertex_indices']
            if witness['kind']=='planar_fan':
                require(witness['angular_wraps']==1 and i in expected_fans,'wrong_current_high_valence_provenance')
                disk=prove_planar_disk(shell,i,rows,ring)
                require(disk==expected_fans[i],'reduction_did_not_bind_the_independent_actual_fan_disk')
                verified_fans.add(i)
            elif witness['kind']=='triangle_interior':
                require(cp.verify_star(shell,i,rows)==ring,'reported_triangle_fan_not_actual_oriented_source')
            else:
                require(witness['kind']=='straight_edge','new_unproved_source_proof_kind')
                prove_straight_crease(shell,i,rows,ring)
        dropped.append(level)
    retained=[z-seed[axis] for z in int_heights(sections) if z not in dropped]
    require(np.allclose(report['retained_heights_m'],np.asarray(retained,dtype=float),rtol=0,atol=ATOL),
            'actual_kept_ordered_heights_do_not_match_proofs')
    if arm=='B':
        counters=report['planar_fan']
        total=throat['planar_fan']
        require(retained==keep and verified_fans==set(expected_fans)
                and counters['certified_fans']==len(verified_fans)==24
                and 24<=counters['candidate_fans']<=report['vertices_tested']
                and 120<=counters['spokes_checked']<=2048
                and all(counters[k]==total[k] for k in counters)
                and counters['valence_limit_rejections']==counters['spoke_limit_rejections']==0,
                'new_planar_fan_overflow_or_actual_24_wall_disks_not_preserved')
    else:
        require(not verified_fans and 'planar_fan' not in report,'old_baseline_used_new_planar_fan_case')
    return {'removed_levels_world_m':list(map(str,dropped)),
            'kept_levels_world_m':[str(z+seed[axis]) for z in retained],
            'actual_proved_fans':sorted(verified_fans),'reduction':report}


def proposal_evidence(probe,independent,capture,corners,direction,geometry,reduced):
    throat=probe['throat_stage']
    offer=throat['candidates'][probe['chosen_candidate']]
    path=throat['paths'][offer['path_index']]
    actual=independent['sections']
    require(offer['object_index']==path['object_index']==independent['wall_index']
            and set(path['near_vertex_indices'])==set(actual[0]['vertex_indices'])
            and set(path['far_vertex_indices'])==set(actual[-1]['vertex_indices']),
            'actual_channel_candidate_not_bound_to_true_mouths')
    if reduced:
        evidence=verify_reduction(capture,independent,throat,path,corners,geometry,'B')
        remaining=[row for row in actual[1:-1] if row['depth'] in geometry['true_physical_heights']]
    else:
        require('section_reduction' not in path,'old_channel_unnecessarily_paid_for_new_proof')
        remaining=actual[1:-1]
        evidence=None
    require(len(path['sections'])==len(offer['section_points_world_m'])==len(remaining)==2,
            'actual_candidate_does_not_keep_both_true_throat_cuts')
    for recorded,original in zip(path['sections'],remaining,strict=True):
        require(abs(recorded['plane_point_world_m'][1]-float(original['depth']))<=ATOL
                and {tuple(e) for e in recorded['boundary_source_edges']}==set(original['boundary_source_edges']),
                'candidate_cut_not_bound_to_actual_original_wall_source')
    crossing=prior.ray_section_hits(centroid(corners),old.rational_point(direction),[actual[0],*remaining,actual[-1]])
    reported=[offer['near_point_world_m'],*offer['section_points_world_m'],offer['far_point_world_m']]
    require(np.allclose(np.asarray(crossing,dtype=float),reported,rtol=0,atol=ATOL),'published_direction_false_cut_points')
    return {'candidate_points':reported,'disk_and_height_proof':evidence}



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
        require(not any(older.values()) and side['method']=='exact_projected_wall_subtraction'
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
    if label=='c21' or (arm=='B' and label=='d27'):
        require(choice in families[2] and votes[choice]>0 and p['reason']=='channel_throat_probe_ahead'
                and not side and not families[-1],'actual_qualified_second_eye_not_old_channel_path/'+label)
    if label=='SEALED' or arm=='A' and label=='d27':
        require(choice=='NORMAL' and not any(votes.values()),
                'negative_or_known_old_failure_got_unexpected_sparse_evidence/'+label)
    return {'views':len(votes),'samples':len(votes)*64,'votes':votes,'directions_world':poses,
            'chosen_candidate':choice,'selection_ns':old.interval(p,stage_name)[2],
            'thin_aperture_views':actual[1],'thick_aperture_views':actual[2],
            'channel_throat_views':actual[3],'channel_throat_samples':actual[3]*64,
            'throat_state':channel.get('state'),'throat_stage':channel,'throat_paths':channel.get('paths',[]),
            'side_channel_views':actual[4],'side_channel_samples':actual[4]*64,
            'side_paths':[] if not side else side['paths'],'side_stage':side,'selected_proposal':selected}



def audit_call(arm,label,scope,tx,reply,producer,capture,rtt,case,independent,geometry):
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
        elif prefix=='SEALED':
            require(status=='unknown' and first is None and len(checked)==2
                    and all(f['winning_source_pixels']==0 for f in checked),'negative_case_qualified_false_frame/'+label)
        else:
            require(len(checked)==2 and checked[0]['winning_source_pixels']==0,'core_first_frame_or_raster_limit_moved/'+label)
            if arm=='A' and prefix=='d27':
                path,=[p for p in probe['throat_paths'] if p['object_index']==independent['wall_index']]
                require(first is None and status=='unknown' and checked[1]['winning_source_pixels']==0
                        and checked[1]['inclination_from_face_normal_deg']<1e-9
                        and path['state']=='section_limit','baseline_d27_did_not_preserve_true_section_limit_failure')
                proposal=verify_reduction(capture,independent,probe['throat_stage'],path,(x,y,z),geometry,'A')
            else:
                require(status=='complete' and first==2,'expected_qualified_second_image_not_found')
                actual,_,_=old.verify_pose(frame)
                proposal=proposal_evidence(probe,independent,capture,(x,y,z),actual,geometry,prefix=='d27')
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
        current=audit_call(arm,label,scope,tx,rx,producer,initial,rtt,case,proof[prefix],proof['pair_equivalence'])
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
            'formal_Blender':1,'model_calls':0,'native_worker_wire':native_wire}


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
        if label=='c21':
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
                  previous_exact_frame_verifiers=[pin(PREVIOUS),pin(cp.PREVIOUS),pin(wall_grade.PREVIOUS),pin(side_grade.PREVIOUS),pin(prior.PREVIOUS),pin(thick.__file__),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)])
    return result


def calibrate(root):
    archived,old_report=archived_known(root)
    native=read(root/'preflight/fixture/CURRENT_SOURCE.json')
    truth=read(root/'preflight/fixture/TRUTH.json')
    home=root/'preflight/fan_calibration'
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
    for label,count in ((k,34243) for k in CORE):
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
    alignment=wall_grade.aligned_current_targets(*native_frames,tuple(evidence[k] for k in CORE),indexes)
    require(alignment['target_masks_equal'] and alignment['target_color_equal_on_intersection']
            and not alignment['whole_depth_bitwise_equal']
            and alignment['max_target_depth_residual_after_eye_shift_m']<ATOL,
            'independent_calibration_not_rebased_original_ray')
    describe_geometry(fixture)
    return {'passed':True,'calibration_only':True,'formal_Blender':0,'models':0,'new_rasters':0,
            'archived_same_surface_d27_c21':old_report,'current_actual_fixture':fixture,
            'current_calibration_source':pin(home/'CAPTURE.json'),'current_calibration_receipt':receipt,
            'current_calibration_frames':evidence,'current_translation_and_raster_alignment':alignment,'audit_script':pin(__file__),
            'previous_exact_frame_verifiers':[pin(PREVIOUS),pin(cp.PREVIOUS),pin(wall_grade.PREVIOUS),pin(side_grade.PREVIOUS),pin(prior.PREVIOUS),pin(thick.__file__),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)]}






def check_fan_adversaries(root,cfg):
    directory=root/'preflight/planar_fan_product_controls'
    items=('RAW_STAR_CONTROLS.json','DERIVED_CONTROL_CAPTURES.json','B_full.stdout','B_full.process.json','fan_controls.py')
    files={v:pin(directory/v) for v in items}
    require(all(q in cfg['inputs'] for q in files.values()),'raw_fan_controls_not_pinned')
    raw,geometry,report,process=(read(files[x]['path']) for x in items[:4])
    require(report['proof']==raw['proof_results'] and process['return_code']==0,
            'test_results_not_actually_from_closed_candidate_process')
    mesh=raw['raw_inputs']
    result=raw['proof_results']
    for name in ('five_once','sixteen_once'):
        expected=result[name]['proof']
        require(expected['angular_wraps']==1,'actual_simple_disk_missed')
        prove_planar_disk(mesh[name],0,expected['face_source_triangle_indices'],expected['ring_vertex_indices'])
    reverse=[0,3,1,5,2,4]
    reorder={old_idx:new for new,old_idx in enumerate(reverse)}
    original=mesh['five_once']
    inferred={'vertices':[original['vertices'][i] for i in reverse],
              'faces':[[reorder[i] for i in row] for row in original['faces'][::2]+original['faces'][1::2]]}
    p=result['reordered_geometry']['proof']
    prove_planar_disk(inferred,0,p['face_source_triangle_indices'],p['ring_vertex_indices'])
    for label in ('five_twice','backturn','duplicate','same_spoke','microfold_star','open_cycle','seventeen_once'):
        try:
            prove_planar_disk(mesh[label],0)
        except ValueError:
            require(result[label]['proof'] is None,'actual_runtime_accepted_independently_invalid_fan/'+label)
        else:
            require(False,'independent_raw_control_did_not_produce_expected_invalid_disk/'+label)
    star=mesh['five_twice']
    children=[[old.rational_point(star['vertices'][i]) for i in row] for row in star['faces']]
    normals=[vector_triangle(face) for face in children]
    require(all(n[2]>0 for n in normals)
            and any(shares_positive_area(oriented_projection(a,2),oriented_projection(b,2))
                    for a,b in itertools.combinations(children,2)),
            'twice_wound_positive_turns_do_not_really_overlap')
    require(result['outside_component']['proof'] is None
            and result['seventeen_once']['counters']['valence_limit_rejections']==1
            and result['spoke_cap']['counters']['spoke_limit_rejections']==1,
            'bounded_original_source_membership_or_measured_fan_quota_not_tested')

    originals,_=archived_known(root,False)
    old_capture=originals['d27']['capture']
    _,old_shell=old.named(old_capture,'Shell')
    require(geometry['archived_d27_sha256']==ARCHIVED_INPUTS['d27'],'derived_ulp_input_not_archived_same_geometry')
    witnesses={}
    for name,number in (('ulp_all_fans',24),('ulp_one_fan',1)):
        control=geometry['controls'][name]
        _,current=old.named(control['capture'],'Shell')
        require(current['faces']==old_shell['faces'] and control['arguments']==originals['d27']['arguments'],
                'same_saved_face_geometry_control_contaminated')
        modified={i for i,(a,b) in enumerate(zip(old_shell['vertices'],current['vertices'],strict=True)) if a!=b}
        require(len(modified)==number,'raw_one_step_control_changed_wrong_vertex_count')
        inspected={}
        for row in control['exact_signed_offsets']:
            vertex=row['vertex_index']
            disk=prove_planar_disk(old_shell,vertex)
            before=old_shell['vertices'][vertex]
            after=current['vertices'][vertex]
            axis,=[i for i,(a,b) in enumerate(zip(before,after,strict=True)) if a!=b]
            tri=[old.rational_point(old_shell['vertices'][j]) for j in old_shell['faces'][disk['actual_native_rows'][0]]]
            residual=old.vdot(old.vsub(old.rational_point(after),tri[0]),vector_triangle(tri))
            require(axis==row['coordinate_axis'] and math.nextafter(before[axis],after[axis])==after[axis]
                    and before[axis]==row['binary64_before'] and after[axis]==row['binary64_after']
                    and residual!=0 and Fraction(row['exact_signed_offset'])!=0
                    and row['adjacent_faces']==disk['actual_native_rows'],
                    'claimed_true_ULP_fold_not_in_actual_independent_same_original_faces')
            inspected[vertex]=str(residual)
        require(modified==set(inspected),'missing_original_ULP_source_vertex')
        item=report['cases'][name]
        path,=item['stage']['channel_throat']['paths']
        reduction=path['section_reduction']
        removed={p['vertex_index'] for q in reduction['removed_groups'] for p in q['proofs']}
        require(not (removed&modified) and reduction['retained_station_count']==number+2
                and reduction['raw_station_count']==29 and item['rasters']==['SCENE','FOCUS'],
                'actual_candidate_incorrectly_removed_a_sub_ulp_real_fold')
        require((item['status']=='unknown' and [f['pixels'] for f in item['images']]==[0,0])
                if number==24 else (item['status']=='complete' and item['images'][-1]['pixels']>=THRESHOLD),
                'physical_fold_limit_or_single_ulp_did_not_match_qualified_actual_rasters')
        witnesses[name]={'retained_stations':number+2,'true_fold_signed_numerators':inspected}
    return {'raw_pins':files,'exact_ulp_control_witnesses':witnesses,'double_wrap_nonzero_overlap':True}


def verify_offline_controls(root,cfg,source_sha):
    def registered(label):
        receipt=pin(root/'preflight'/label/'RESULT.json')
        require(receipt in cfg['inputs'],'actual_offline_receipt_unfrozen/'+label)
        return receipt,read(receipt['path'])

    deadline_pin=cfg['deadline_control']
    require(pin(deadline_pin['path'])==deadline_pin,'deadline_receipt_changed')
    deadline=read(deadline_pin['path'])
    require(deadline['passed'] and deadline['zero_blender'] and deadline['zero_models']
            and deadline['identity']==source_sha and deadline['real_process_exit']==0
            and deadline['frames_by_id']=={'expires_after_scene':['SCENE'],'recovered':['FOCUS'],'same_request':[]}
            and deadline['expiry']['budget_stage']=='focus_before_channel_planar_fan',
            'wrong_actual_deadline_or_cold_recovery_scope')
    legacy,retained=registered('prior_controls')
    counts={'k3':26688,'SIDE_ARM':49718,'j3':70192,'h3':29654,'SHIFTED_NARROW':27547,
            'w1':50926,'SHIFTED':59088,'u1':88544,'u2':55834,'v1':51730,'v2':32101,
            's3':43046,'s3_REVERSED':43046,'j7':42217,'j4':42217}
    require(retained['passed'] and retained['formal_Blender']==retained['models']==0
            and retained['closed_process_exit']==0 and retained['raster_count']==30
            and retained['runtime_source_sha256']==source_sha and set(retained['controls'])==set(counts),
            'actual_prior_15_case_install_scope_not_same_candidate')
    for label,count in counts.items():
        row=retained['controls'][label]
        require(row['candidate_source']==source_sha and row['raster_count']==2 and row['true_pixels'] in (count,[0,count])
                and row['PNG_and_owner_source_depth_arrays_equal'],
                'actual_candidate_changed_legacy_qualified_frame/'+label)
    work_pin,work=registered('work_limit_control')
    require(work['passed'] and work['identity']==source_sha and work['zero_blender'] and work['zero_models']
            and work['real_process_exits']==[0,0,0] and work['temporary_injected_limit']==1
            and work['frames_by_id']=={k:{'test':['SCENE','FOCUS'],'warm':[]} for k in ('valence','spokes','recovered')}
            and work['recovered']['status']=='complete' and work['recovered']['sample_pixels']>=THRESHOLD
            and work['recovered']['reduction_details']['retained_station_count']==2
            and work['recovered']['fan_details']['certified_fans']==24,
            'genuine_fan_work_limits_or_recovery_not_preserved')
    for label,counter in (('valence','valence_limit_rejections'),('spokes','spoke_limit_rejections')):
        row=work['capped'][label]
        require(row['reduction_state']=='section_limit' and row['identity']==source_sha and row['status']=='unknown'
                and row['selection']=='NORMAL' and row['sample_pixels']==0 and row['fan_details'][counter]>0
                and row['fan_details']['spokes_checked']==row['fan_details']['certified_fans']==0
                and row['reduction_details']['raw_station_count']==29
                and row['reduction_details']['retained_station_count']>12,
                'failed_to_audit_actual_named_fan_budget/'+label)
    edge_pin,edge=registered('edge_controls')
    require(edge['passed'] and edge['runtime_source_sha256']==source_sha
            and edge['raster_count']==4 and edge['formal_Blender']==edge['models']==0
            and set(edge['cases'])=={'d25','d26'},
            'installed_straight_edge_proofs_not_from_same_closed_candidate')
    for name,row in edge['cases'].items():
        require(row['pixels']==34545 and row['same_original_png_and_arrays'] and row['retained_stations']==2
                and row['actual_rasters']==2 and row['exit']==0,
                'existing_4_face_straight_edge_witness_drift/'+name)
    return deadline,legacy,{'work_limit':work,'work_limit_receipt':work_pin,'edge_controls':edge_pin,
                             'raw_fan_adversaries':check_fan_adversaries(root,cfg)}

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

