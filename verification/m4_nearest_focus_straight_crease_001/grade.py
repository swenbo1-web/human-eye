"""Independently grade two real crease half-fans and fully bound original observations."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import importlib.util
import itertools
import json
import math
from pathlib import Path

import numpy as np

PREVIOUS=Path(__file__).resolve().parents[1]/'m4_nearest_focus_planar_fan_001'/'grade.py'
PREVIOUS_SHA='5811060289abb36e48aa38f8bbf3bede36c008a48a60540c09936dcda76fc6df'
spec=importlib.util.spec_from_file_location('fixed_planar_grader',PREVIOUS)
fan=importlib.util.module_from_spec(spec)
spec.loader.exec_module(fan)
cp,wall_grade,side_grade,prior=fan.cp,fan.wall_grade,fan.side_grade,fan.prior
old,thick,thin,slit=fan.old,fan.thick,fan.thin,fan.slit
pin,require,read,heading=old.pin,old.require,old.read,thin.heading
require(pin(PREVIOUS)['sha256']==PREVIOUS_SHA,'prior_planar_grader_changed')
BATCH='M4-NEAREST-FOCUS-STRAIGHT-CREASE-001'
PLAN_SHA='12a2cae75fe5d7764c7776b39a32c7c827f5206a8c3bdf03776a06fa0ca84790'
A_COMMIT='7a5cec6a5118d08dcd464a2a1667b588f7fdb7b8'
A_RUNTIME='5a711d6679280464e1324142b28940aea53743a8f0f026812b70713645bc06b3'
A_WHEEL='b4aa04ba284ebbc1342e40442444871d828690d1470932a908a989834f3534b3'
ARCHIVED_INPUTS={'k24':'07a89a30327418e7498c81fd235c0a011b8a8fa40cea630c376baaf58e692426',
                 'u61':'a829a69d65c0d6fcbfa2a7705bf3f172d88e226611e5bd5df5bc60bef0e4b26a',
                 'k21':'cd04b495984b8e171d9d88b6f30e70bdc8a565a8a5d8753e1c54ac4c07cd4eac'}
ARCHIVED_PINS={'HOLDOUT_B.json':'610996e9ded5fe962309fb5d2cb382369653be26ae5fa0abc3f8f00c6cc06e96',
               'crease_companion/HOLDOUT_B.json':'051f4bb6e10ea6eca78f93eaaa372ff948efbf023437c189cc7f3c5c763b42a3',
               'HOLDOUT_CAL.json':'f060fa813a9a19392e4486967844655d2e607ff34012783ed2aedcc90581e009',
               'crease_companion/HOLDOUT_CAL.json':'1817f245bace85df35e5f6d796092c774302ab95c796be1c47534e09ce9e129b'}
CORE=('k24','u61')
PRIMARY=(*CORE,'VISIBLE','SEALED')
ORDER=('k24','k24_WARM','k24_NO_IMAGE',*PRIMARY[1:])
THRESHOLD=16
ATOL=2e-12
normal_axis,exact_gap=cp.normal_axis,cp.exact_gap
audit_nearest,ray_unblocked=cp.audit_nearest,cp.ray_unblocked
centroid,vector_triangle=cp.centroid,cp.vector_triangle
read_actual_ray,verify_actual_native_wire=cp.read_actual_ray,cp.verify_actual_native_wire
int_heights=fan.int_heights


def parent_cover(fine,coarse,fine_shift=(0,0,0),coarse_shift=(0,0,0)):
    """Independent Euclidean proof of the same oriented surface via exact source-face coverage."""
    shift_a,shift_b=map(old.rational_point,(fine_shift,coarse_shift))
    a=[old.vsub(old.rational_point(p),shift_a) for p in fine['vertices']]
    b=[old.vsub(old.rational_point(p),shift_b) for p in coarse['vertices']]
    parents=[[b[i] for i in row] for row in coarse['faces']]
    normals=[vector_triangle(face) for face in parents]
    grouped=defaultdict(list)
    mapping=[]
    for row in fine['faces']:
        tri=[a[i] for i in row]
        n=vector_triangle(tri)
        possible=[i for i,(p,m) in enumerate(zip(parents,normals,strict=True))
                  if old.vdot(n,m)>0 and all(old.on_triangle(v,p) for v in tri)]
        require(len(possible)==1,'child_face_not_contained_in_unique_oriented_original_parent')
        i,=possible
        grouped[i].append(tri)
        mapping.append(i)
    require(len(grouped)==len(parents),'actual_parent_source_surface_has_missing_region')
    for i,p in enumerate(parents):
        fan.verify_partition(p,grouped[i])
    return {'fine_to_coarse_source_rows':mapping,'oriented_surface_equivalent':True,
            'fine_source_triangles':len(mapping),'coarse_source_triangles':len(parents),
            'parent_partition_histogram':{str(k):v for k,v in Counter(map(len,grouped.values())).items()}}


def vertex_cycle(mesh,vertex):
    fan_rows=[i for i,r in enumerate(mesh['faces']) if vertex in r]
    direct={}
    for i in fan_rows:
        triangle=mesh['faces'][i]
        require(len(triangle)==len(set(triangle))==3,'degenerate_source_row_in_native_star')
        j=triangle.index(vertex)
        a,b=triangle[(j+1)%3],triangle[(j+2)%3]
        require(a not in direct,'native_star_has_open_or_non_manifold_boundary')
        direct[a]=(b,i)
    require(direct,'no_faces_in_native_star')
    cycle=[min(direct)]
    next_vertex=direct[cycle[0]][0]
    while next_vertex!=cycle[0]:
        require(next_vertex in direct and next_vertex not in cycle,'source_star_multiple_or_open_boundary_loops')
        cycle.append(next_vertex)
        next_vertex=direct[next_vertex][0]
    require(len(cycle)==len(fan_rows),'native_source_fan_not_single_oriented_cycle')
    return fan_rows,cycle,[direct[i][1] for i in cycle]


def prove_crease(mesh,vertex,claimed=None):
    """Certify two exact oriented half-disks by actual source incidence, plane and area topology."""
    rows,cycle,ordered=vertex_cycle(mesh,vertex)
    require(5<=len(cycle)<=16,'native_high_valence_crease_out_of_independent_scope')
    points=[old.rational_point(p) for p in mesh['vertices']]
    centre=points[vertex]
    triangles=[old.source_triangle(mesh,i) for i in ordered]
    normals=[vector_triangle(triangle) for triangle in triangles]
    require(all(any(n) for n in normals),'zero_area_native_crease_child')
    supports=[]
    face_support=[]
    for n in normals:
        found=[i for i,s in enumerate(supports) if not any(old.vcross(n,s))]
        if found:
            idx,=found
            require(old.vdot(n,supports[idx])>0,'opposite_facing_normals_on_one_native_sheet')
        else:
            idx=len(supports)
            supports.append(n)
        face_support.append(idx)
    require(len(supports)==2,'crease_does_not_have_two_exact_distinct_support_planes')
    transitions=[i for i,s in enumerate(face_support) if s!=face_support[i-1]]
    require(len(transitions)==2,'two_wings_interleave_more_than_once')
    first,second=transitions
    left,right=cycle[first],cycle[second]
    v,w=(old.vsub(points[i],centre) for i in (left,right))
    require(not any(old.vcross(v,w)) and old.vdot(v,w)<0,
            'two_plane_transition_spokes_not_a_straight_crease_through_centre')
    wing_rows=[ordered[first:second],ordered[second:]+ordered[:first]]
    rim_rows=[cycle[first:second+1],cycle[second:]+cycle[:first+1]]
    for half,rim in zip(wing_rows,rim_rows,strict=True):
        actual=[old.source_triangle(mesh,i) for i in half]
        n=vector_triangle(actual[0])
        axis=fan.dominant(n)
        flat=[prior.planar(points[i],axis) for i in rim]
        base=prior.planar(centre,axis)
        sign=thin.cross2(flat[0],flat[-1],flat[1])
        require(len(rim)>=3 and sign!=0 and all(thin.cross2(flat[0],flat[-1],q)*sign>0 for q in flat[1:-1])
                and thin.cross2(flat[0],flat[-1],base)==0,'actual_half_fan_leaves_its_own_support_half_plane')
        sides=list(side_grade.edges(flat))
        require(not any(fan.segments_touch(*a,*b) for i,a in enumerate(sides)
                        for j,b in enumerate(sides) if i+1<j and (i,j)!=(0,len(sides)-1)),
                'half_wing_boundary_self_intersects')
        projected=[fan.oriented_projection(t,axis) for t in actual]
        require(sum(prior.signed_area(t) for t in projected)==abs(prior.signed_area(flat))
                and not any(fan.shares_positive_area(a,b) for a,b in itertools.combinations(projected,2)),
                'native_half_wing_does_not_cover_region_once')
    if claimed is not None:
        require(claimed['face_source_triangle_indices']==rows and claimed['ring_vertex_indices']==cycle
                and set(claimed['crease_vertex_indices'])=={left,right}
                and sorted(tuple(sorted(v)) for v in claimed['half_fan_face_source_triangle_indices'])
                ==sorted(tuple(sorted(v)) for v in wing_rows),
                'public_reduction_proof_not_the_original_complete_wings')
    return {'vertex':vertex,'original_source_rows':rows,'original_ring':cycle,
            'straight_transition_vertices':[left,right],'same_two_independent_wings':wing_rows}


def real_sections(capture,case):
    oid,target=old.named(capture,case['target'])
    sid,shell=old.named(capture,case['housing'])
    corners=old.source_triangle(target,0)
    cuts,wall=prior.recover_channel(shell,corners)
    require(normal_axis(corners)==(1,1) and len(shell['faces']) in (64,112,146),'actual_two_throat_geometry_changed')
    return oid,sid,corners,cuts,wall



def archived_known(root,buffers=True):
    base=root.parent/'M4-NEAREST-FOCUS-PLANAR-FAN-001'/'review/admin'
    folders={'k24':base,'u61':base/'crease_companion','k21':base}
    sources={k:pin(folders[k]/'holdout_inputs'/f'{k}.json') for k in ARCHIVED_INPUTS}
    require(all(sources[k]['sha256']==sha for k,sha in ARCHIVED_INPUTS.items()),'prior_tessellation_inputs_changed')
    material={k:read(sources[k]['path']) for k in ARCHIVED_INPUTS}
    sh=[]
    for k in CORE:
        src=material[k]['capture']
        _,mesh=old.named(src,'Shell')
        sh.append(mesh)
    require(material['u61']['capture']['meshes'][:2]==material['k24']['capture']['meshes'][:2],
            'prior_target_or_reference_changed')
    _,coarse=old.named(material['k21']['capture'],'Shell')
    origin={'k24_to_u61':parent_cover(*sh),
            'k24_to_k21':parent_cover(sh[0],coarse),'u61_to_k21':parent_cover(sh[1],coarse)}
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
        expected=[0,34162] if label=='u61' else [0,0]
        readout=next(row for row in frames if row['frame_identity']==sample['frame_identity'])
        require(tx['params']['arguments']==material[label]['arguments']
                and [x['winning_source_pixels'] for x in frames]==expected
                and read(folders[label]/'HOLDOUT_B.json')[label]['source_pixels']==expected
                and len(images)==1 and images[0]==Path(readout['PNG']['path']).read_bytes()
                and public['status']==('complete' if label=='u61' else 'unknown')
                and bool(sample.get('sampled_pixel'))==(label=='u61'),
                'old_actual_capture_does_not_reproduce_tessellation_limit/'+label)
        path,=producer['stages']['focus_view_direction_selection']['channel_throat']['paths']
        require(path['state']==('compatible' if label=='u61' else 'section_limit'),'prior_rejection_reason_changed')
        if label=='k24':
            red=path['section_reduction']
            require(red['state']=='section_limit'
                    and red['raw_station_count']==42 and red['retained_station_count']==26,
                    'prior_outcome_not_real_high_valence_issue')
        c=folders[label]/'holdout_runs/CAL'/label
        forced=pin(c/'CALIBRATION.json')
        raw=read(forced['path'])
        checked,ray=side_grade.frame_ray(c,raw,source,producer,oid,sections)
        require(checked['winning_source_pixels']==34368 and raw['work']['raster_attempts']==1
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
            require(declared==((0,0,0) if label=='k24' else (24,0,0)),'fixture_stored_translation_changed')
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
            require(len(int_heights(sections))==(42 if label=='k24' else 26),'reopened_raw_height_count_changed')
            shell=capture['meshes'][sid]
            count=fan.read_star_statistics(shell,wall)
            high_valence=[]
            for i,n in sorted(count.items()):
                if 5<=n<=16:
                    try:
                        high_valence.append(prove_crease(shell,i))
                    except ValueError:
                        pass
            require(len(high_valence)==(24 if label=='k24' else 0),'actual_crease_star_matrix_drift')
            direction=old.rational_point(case['independent_nominal_direction'])
            entry.update(sections=sections,wall_source_rows=wall,wall_index=sid,source_pin=file,
                         design_cycles=prior.verify_design_sections(shell,case),high_valence_proofs=high_valence,
                         independent_nominal_ray=ray_unblocked(centroid(corners),direction,sections,capture,oid,winner))
        else:
            panels={name:old.prove_panel_bound(capture,name,panel) for name,panel in case['panels'].items()}
            entry['actual_control_panels']=sorted(panels)
        proof[label]=entry
    boxes=[capture['meshes'][proof[k]['wall_index']] for k in CORE]
    raw_coarse=archived['k21']['capture']
    _,coarse=old.named(raw_coarse,'Shell')
    proof['pair_equivalence']={'k24_to_u61':parent_cover(*boxes,(0,0,0),(24,0,0)),
                               'k24_to_k21':parent_cover(boxes[0],coarse),
                               'u61_to_k21':parent_cover(boxes[1],coarse,(24,0,0))}
    _,_,_,original_cuts,_=real_sections(raw_coarse,{'target':'Piece','housing':'Shell'})
    proof['true_physical_heights']=int_heights(original_cuts)
    require(len(proof['true_physical_heights'])==2
            and all(set(proof['true_physical_heights'])<=set(int_heights(proof[k]['sections'])) for k in CORE),
            'independent_coarse_pair_must_preserve_two_real_physical_throats')
    return proof


def describe_geometry(proof):
    for key in CORE:
        item=proof[key]
        item['sections']=prior.section_report(item['sections'])
    proof['true_physical_heights']=list(map(str,proof['true_physical_heights']))
    return proof




def verify_reduction(capture,independent,throat,path,corners,physical_heights,arm,prefix):
    report=path['section_reduction']
    shell=capture['meshes'][independent['wall_index']]
    sections=independent['sections']
    raw=len(sections)-2
    expected=26 if arm=='A' and prefix=='k24' else 2
    status='section_limit' if expected>12 else 'reduced'
    require(report['state']==status and report['raw_station_count']==report['raw_distinct_height_count']==raw
            and report['retained_station_count']==expected and len(report['removed_groups'])==raw-expected
            and report['faces_scanned']==len(shell['faces']) and report['vertices_tested']<=256
            and report['faces_scanned']<=throat['section_reduction_faces_scanned']<=4096
            and report['vertices_tested']<=throat['section_reduction_vertices_tested']<=256,
            'actual_raw_to_retained_cut_or_new_proof_work_drift')
    origin=centroid(corners)[1]
    all_heights=int_heights(sections)
    require(np.allclose(report['raw_heights_m'],np.asarray([z-origin for z in all_heights],dtype=float),rtol=0,atol=ATOL),
            'reported_initial_height_list_does_not_bind_current_eval_geometry')
    used=set(itertools.chain.from_iterable(shell['faces'][row] for row in independent['wall_source_rows']))
    known={p['vertex']:p for p in independent['high_valence_proofs']}
    accepted=set()
    omitted=[]
    for group in report['removed_groups']:
        height=Fraction(group['height_m'])+origin
        level=min(all_heights,key=lambda h:abs(h-height))
        require(abs(float(height-level))<=ATOL and level not in omitted and level not in physical_heights,
                'removed_height_is_real_throat_or_no_actual_original_station')
        ids={row['vertex_index'] for row in group['proofs']}
        require(ids=={i for i in used if Fraction(shell['vertices'][i][1])==level}
                and len(ids)==len(group['proofs']),'not_all_actual_wall_source_verts_in_removed_station_were_proven')
        for witness in group['proofs']:
            i=witness['vertex_index']
            rows=witness['face_source_triangle_indices']
            ring=witness['ring_vertex_indices']
            kind=witness['kind']
            if kind=='straight_crease_fan':
                require(i in known and prove_crease(shell,i,witness)==known[i],
                        'new_crease_not_bound_to_independently_reproven_genuine_native_star')
                accepted.add(i)
            elif kind=='triangle_interior':
                require(cp.verify_star(shell,i,rows)==ring,'old_triangle_interior_provenance_wrong')
            elif kind=='planar_fan':
                fan.prove_planar_disk(shell,i,rows,ring)
            else:
                require(kind=='straight_edge','unexpected_proof_kind_for_native_station')
                fan.prove_straight_crease(shell,i,rows,ring)
        omitted.append(level)
    keep=[z for z in all_heights if z not in omitted]
    require(np.allclose(report['retained_heights_m'],np.asarray([z-origin for z in keep],dtype=float),rtol=0,atol=ATOL)
            and (expected>12 or tuple(keep)==physical_heights),'reported_kept_station_does_not_match_true_exact_throats')
    if prefix=='k24' and arm=='B':
        counts=report['straight_crease']; all_counts=throat['straight_crease']
        require(accepted==set(known) and counts['certified_fans']==len(accepted)==24
                and 24<=counts['candidate_fans']<=report['vertices_tested']
                and 0<counts['spokes_checked']<=2048 and 0<counts['half_plane_checks']<=1024
                and counts['work_limit_rejections']==0 and all_counts==counts,
                'current_crease_only_local_rays_or_caps_not_authentic')
    else:
        require(not accepted and 'straight_crease' not in report,'previous_successful_reduction_paid_new_crease_path')
    return {'kept_levels_world_m':list(map(str,keep)),'proved_current_crease_stars':sorted(accepted),
            'raw_original_reduction_stage':report}


def proposal_evidence(probe,independent,capture,corners,direction,physical_heights,arm,prefix):
    throat=probe['throat_stage']
    offer=throat['candidates'][probe['chosen_candidate']]
    path=throat['paths'][offer['path_index']]
    actual=independent['sections']
    require(offer['object_index']==path['object_index']==independent['wall_index']
            and set(path['near_vertex_indices'])==set(actual[0]['vertex_indices'])
            and set(path['far_vertex_indices'])==set(actual[-1]['vertex_indices']),
            'actual_camera_not_bound_to_true_native_mouths')
    report=verify_reduction(capture,independent,throat,path,corners,physical_heights,arm,prefix)
    retained=[row for row in actual[1:-1] if row['depth'] in physical_heights]
    require(len(path['sections'])==len(offer['section_points_world_m'])==len(retained)==2,
            'actual_candidate_not_using_both_true_native_interior_mouths')
    for w,p in zip(path['sections'],retained,strict=True):
        require(abs(w['plane_point_world_m'][1]-float(p['depth']))<=ATOL
                and {tuple(x) for x in w['boundary_source_edges']}==set(p['boundary_source_edges']),
                'reported_plane_edges_mismatch_original_current_face_geometry')
    real=prior.ray_section_hits(centroid(corners),old.rational_point(direction),[actual[0],*retained,actual[-1]])
    proposed=[offer['near_point_world_m'],*offer['section_points_world_m'],offer['far_point_world_m']]
    require(np.allclose(np.asarray(real,dtype=float),proposed,rtol=0,atol=ATOL),
            'retained_throat_and_mouth_crossings_not_actual_camera_direction')
    return {'proposal_actual_points':proposed,'reduction':report}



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
    if arm=='B' and label=='k24':
        require(choice in families[2] and votes[choice]>0 and p['reason']=='channel_throat_probe_ahead'
                and not side and not families[-1],'actual_qualified_second_eye_not_old_channel_path/'+label)
    if label=='u61':
        require(choice in (set(families[1])|set(families[2])) and votes[choice]>0
                and p['reason'] in ('thick_aperture_probe_ahead','channel_throat_probe_ahead')
                and not side,'preserved_companion_route_not_true_prior_candidate')
    if label=='SEALED' or arm=='A' and label=='k24':
        require(choice=='NORMAL' and not any(votes.values()),
                'negative_or_known_old_failure_got_unexpected_sparse_evidence/'+label)
    return {'views':len(votes),'samples':len(votes)*64,'votes':votes,'directions_world':poses,
            'chosen_candidate':choice,'selection_ns':old.interval(p,stage_name)[2],
            'thin_aperture_views':actual[1],'thick_aperture_views':actual[2],
            'channel_throat_views':actual[3],'channel_throat_samples':actual[3]*64,
            'throat_state':channel.get('state'),'throat_stage':channel,'thick_stage':p.get('thick_aperture',{}),'throat_paths':channel.get('paths',[]),
            'side_channel_views':actual[4],'side_channel_samples':actual[4]*64,
            'side_paths':[] if not side else side['paths'],'side_stage':side,'selected_proposal':selected}



def audit_call(arm,label,scope,tx,reply,producer,capture,rtt,case,independent,physical_heights):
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
            if arm=='A' and prefix=='k24':
                path,=[p for p in probe['throat_paths'] if p['object_index']==independent['wall_index']]
                require(first is None and status=='unknown' and checked[1]['winning_source_pixels']==0
                        and checked[1]['inclination_from_face_normal_deg']<1e-9
                        and path['state']=='section_limit','baseline_k24_did_not_preserve_true_section_limit_failure')
                proposal=verify_reduction(capture,independent,probe['throat_stage'],path,(x,y,z),physical_heights,arm,prefix)
            else:
                require(status=='complete' and first==2,'expected_qualified_second_image_not_found')
                actual,_,_=old.verify_pose(frame)
                proposal=(companion_thick_evidence(probe,independent,(x,y,z),actual)
                          if prefix=='u61' and probe['chosen_candidate'].startswith('THICK_APERTURE_')
                          else proposal_evidence(probe,independent,capture,(x,y,z),actual,physical_heights,arm,prefix))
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
        if label=='u61':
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
    admitted=pin(root/'preflight/OFFLINE_FULL_CASE_QUALIFICATION.json')
    offline=read(admitted['path'])
    require(admitted in frozen['inputs'] and offline['passed'] and offline['audit_script']==pin(__file__)
            and offline['offline_actual_rasters']==14 and offline['formal_Blender']==offline['models']==0,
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
                  previous_exact_frame_verifiers=[pin(PREVIOUS),pin(fan.PREVIOUS),pin(cp.PREVIOUS),pin(wall_grade.PREVIOUS),pin(side_grade.PREVIOUS),pin(prior.PREVIOUS),pin(thick.__file__),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)])
    return result


def calibrate(root):
    archived,old_report=archived_known(root)
    native=read(root/'preflight/fixture/CURRENT_SOURCE.json')
    truth=read(root/'preflight/fixture/TRUTH.json')
    home=root/'preflight/crease_calibration'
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
    for label,count in ((k,34368) for k in CORE):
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
            'archived_same_surface_k24_u61':old_report,'current_actual_fixture':fixture,
            'current_calibration_source':pin(home/'CAPTURE.json'),'current_calibration_receipt':receipt,
            'current_calibration_frames':evidence,'current_translation_and_raster_alignment':alignment,'audit_script':pin(__file__),
            'previous_exact_frame_verifiers':[pin(PREVIOUS),pin(fan.PREVIOUS),pin(cp.PREVIOUS),pin(wall_grade.PREVIOUS),pin(side_grade.PREVIOUS),pin(prior.PREVIOUS),pin(thick.__file__),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)]}







def grade_case_entry(arm,label,scope,tx,rx,producer,capture,rtt,truth,proof,previous,raster_events):
    """Shared formal/offline grader. The physical heights come from the full independently proved scene."""
    require(label==ORDER[len(previous)] and type(rtt) is int and rtt>=0,
            'actual_common_case_order_or_elapsed_duration_invalid')
    prefix=slit.case_prefix(label)
    physical_heights=tuple(proof['true_physical_heights'])
    require(len(physical_heights)==2 and all(isinstance(p,Fraction) for p in physical_heights)
            and physical_heights[0]<physical_heights[1],'independent_current_full_scene_cut_context_disconnected')
    result=audit_call(arm,label,scope,tx,rx,producer,capture,rtt,truth['cases'][prefix],proof[prefix],physical_heights)
    require(result['actual_rasters']==raster_events<=2,'common_case_physical_raster_inventory_drift')
    if label.endswith('_WARM'):
        earlier=previous[prefix]
        require(result['delivered']==earlier['delivered']
                and result['constructed_frames']==earlier['constructed_frames']
                and result['nearest']==earlier['nearest'],'warm_read_different_original_frame_or_source')
    return result


def offline_cases(root):
    basedir=root/'preflight/straight_crease_product_controls/owned_call_replay'
    fixture=root/'preflight/fixture'
    truth,corpus,native=(read(fixture/name) for name in ('TRUTH.json','REQUESTS.json','CURRENT_SOURCE.json'))
    archived,_=archived_known(root,False)
    report={}
    for arm in 'AB':
        scope=basedir/arm
        cap=read(scope/'CAPTURE.json')
        proof=live_truth(cap,native,truth,archived)
        receipt=read(scope/'RESULT.json')
        require(receipt['closed_process_exit']==receipt['formal_Blender']==receipt['model_calls']==0
                and set(receipt['cases'])==set(ORDER),'offline_scope_must_be_actual_closed_software_only')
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
        require(sum(x['actual_rasters'] for x in source.values())==7,'offline_shared_entry_did_not_grade_all_physical_frames')
        report[arm]={'closed_software_receipt':pin(scope/'RESULT.json'),'reopened_capture':pin(scope/'CAPTURE.json'),
                     'raw_case_evidence':pins,'formal_case_results':source}
    compare({'cases':report['A']['formal_case_results']},
            {'cases':report['B']['formal_case_results']},verify_catalog=False)
    return {'passed':True,'scope':'software qualification with actual public case packets; no owned Blender launches',
            'arms':report,'offline_actual_rasters':14,
            'pre_freeze_path_correction':'u61 selects old THICK_APERTURE_2 on the dual-copy fixture, unlike the standalone archived CHANNEL_THROAT_0; actual closed view and entire ray are validated in both arms.','formal_Blender':0,'models':0,'audit_script':pin(__file__)}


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


def verify_raw_controls(root,cfg):
    control=root/'preflight/straight_crease_product_controls'
    keys=('RAW_STAR_CONTROLS.json','DERIVED_CONTROL_CAPTURES.json','B_full.stdout','B_full.process.json','crease_controls.py')
    files={v:pin(control/v) for v in keys}
    require(all(v in cfg['inputs'] for v in files.values()),'current_raw_crease_controls_not_frozen')
    raw,captures,result,process=(read(files[k]['path']) for k in keys[:4])
    require(raw['observed']==result['proof'] and process['return_code']==0,'local_adversaries_not_from_same_captured_replay')
    passed=('two_planes_convex','two_planes_concave','almost_flat','almost_foldback')
    for k in passed:
        q=raw['observed'][k]['proof']
        require(q['kind']=='straight_crease_fan','actual_two_plane_crease_classification_lost')
        prove_crease(raw['source'][k],0,q)
    control_mesh=raw['source']['two_planes_convex']
    permutation=(0,4,6,3,2,1,5)
    inverse={old:new for new,old in enumerate(permutation)}
    reordered={'vertices':[control_mesh['vertices'][i] for i in permutation],
               'faces':[[inverse[i] for i in f] for f in control_mesh['faces'][::2]+control_mesh['faces'][1::2]]}
    prove_crease(reordered,0,raw['observed']['reordered_source_ids_and_rows']['proof'])
    bad=('exact_foldback','non_collinear','third_plane','wrapped_half','degenerate_wedge',
         'bad_angular_order','single_binary64_fold','open_cycle')
    for k in bad:
        try:
            prove_crease(raw['source'][k],0)
        except ValueError:
            require(raw['observed'][k]['proof'] is None,'actual_candidate_accepted_invalid_native_crease/'+k)
        else:
            require(False,'asserted_geometric_negative_has_valid_independent_crease/'+k)
    outside=prove_crease(raw['source']['extra_wall_branch'],0)
    require(2 in outside['original_source_rows'] and raw['observed']['extra_wall_branch']['proof'] is None,
            'native_component_omission_control_did_not_reject_original_row')
    require(raw['observed']['crease_cap']['proof'] is None
            and raw['observed']['crease_cap']['straight_crease']['work_limit_rejections']==1,
            'missing_fail_closed_injected_true_crease_quota')
    records,_=archived_known(root,False)
    old_capture=records['k24']['capture']
    _,old_shell=old.named(old_capture,'Shell')
    require(captures['archived_source_sha256']==ARCHIVED_INPUTS['k24'],'derived_one_ulp_wrong_native_base')
    facts={}
    for label,amount in (('ulp_all_crease',24),('ulp_mixed_height',1)):
        data=captures['controls'][label]
        _,shell=old.named(data['capture'],'Shell')
        require(shell['faces']==old_shell['faces'] and data['arguments']==records['k24']['arguments'],
                'derived_fold_rewired_original_or_changed_actual_public_input')
        changed={i for i,(o,p) in enumerate(zip(old_shell['vertices'],shell['vertices'],strict=True)) if o!=p}
        seen=set()
        for row in data['signed_off_line_proof']:
            vertex=row['vertex_index']
            witness=prove_crease(old_shell,vertex)
            a,b=tuple(row['crest_endpoints'])
            before=old_shell['vertices'][vertex]
            after=shell['vertices'][vertex]
            axis,=[i for i,(x,y) in enumerate(zip(before,after,strict=True)) if x!=y]
            p,q,c=(old.rational_point(shell['vertices'][i]) for i in (a,b,vertex))
            v,w=old.vsub(p,c),old.vsub(q,c)
            require(set(witness['straight_transition_vertices'])=={a,b}
                    and before==row['old'] and after==row['new']
                    and math.nextafter(before[axis],after[axis])==after[axis]
                    and any(old.vcross(v,w)) and any(Fraction(q) for q in row['exact_noncollinear_cross']),
                    'exact_one_step_off_shared_crease_not_proved')
            seen.add(vertex)
        require(len(changed)==amount and seen==changed,'wrong_number_of_actual_off_axis_native_centres')
        item=result['cases'][label]
        path,=item['stage']['channel_throat']['paths']
        red=path['section_reduction']
        removed={s['vertex_index'] for h in red['removed_groups'] for s in h['proofs']}
        require(not (removed&changed) and item['rasters']==['SCENE','FOCUS'],
                'candidate_spuriously_omitted_a_real_creased_station')
        if amount==24:
            require(red['retained_station_count']>12 and item['status']=='unknown'
                    and [f['pixels'] for f in item['images']]==[0,0],
                    'high_true_fold_count_did_not_fail_closed')
        else:
            vertex,=changed
            neighbors=data['signed_off_line_proof'][0]['same_height_vertices']
            require(vertex in neighbors and len(neighbors)>1 and not (removed&set(neighbors))
                    and all(shell['vertices'][i][1]==shell['vertices'][vertex][1] for i in neighbors)
                    and item['status']=='complete' and item['images'][1]['pixels']>=THRESHOLD,
                    'one_bad_same_height_veto_not_preserved_or_actual_later_evidence_lost')
        facts[label]={'true_off_line_source_vertices':sorted(changed),'retained_stations':red['retained_station_count']}
    baffle=captures['controls']['frontal_baffle']['capture']
    original_ids={m['object_id'] for m in old_capture['meshes']}
    sheet,=[m for m in baffle['meshes'] if m['object_id'] not in original_ids]
    require(thin.side_map(baffle)[sheet['object_id']] and len(sheet['faces'])==2
            and result['cases']['frontal_baffle']['status']=='unknown'
            and [f['pixels'] for f in result['cases']['frontal_baffle']['images']]==[0,0],
            'separate_real_displayed_baffle_or_true_pixels_incorrect')
    return {'files':files,'exact_test_results':facts,'valid_crease_cases':passed,'invalid_crease_cases':bad}


def verify_offline_controls(root,cfg,source_sha):
    def registered(label):
        receipt=pin(root/'preflight'/label/'RESULT.json')
        require(receipt in cfg['inputs'],'actual_offline_receipt_unfrozen/'+label)
        return receipt,read(receipt['path'])
    deadline_pin=cfg['deadline_control']
    require(pin(deadline_pin['path'])==deadline_pin,'deadline_receipt_changed')
    deadline=read(deadline_pin['path'])
    require(deadline['passed'] and deadline['identity']==source_sha
            and deadline['zero_blender'] and deadline['zero_models'] and deadline['real_process_exit']==0
            and deadline['frames_by_id']=={'expires_after_scene':['SCENE'],'recovered':['FOCUS'],'same_request':[]}
            and deadline['expiry']['budget_stage']=='focus_before_channel_straight_crease',
            'no_actual_deadline_after_first_frame_at_crease_step')
    legacy,prior_result=registered('prior_controls')
    counts={'k3':26688,'SIDE_ARM':49718,'j3':70192,'h3':29654,'SHIFTED_NARROW':27547,'w1':50926,
            'SHIFTED':59088,'u1':88544,'u2':55834,'v1':51730,'v2':32101,'s3':43046,
            's3_REVERSED':43046,'j7':42217,'j4':42217,'d27':34545,'c21':34545}
    require(prior_result['passed'] and prior_result['formal_Blender']==prior_result['models']==0
            and prior_result['closed_process_exit']==0 and prior_result['raster_count']==34
            and prior_result['runtime_source_sha256']==source_sha and set(prior_result['controls'])==set(counts),
            'actual_prior_control_installation_or_inventory_changed')
    for label,count in counts.items():
        row=prior_result['controls'][label]
        require(row['candidate_source']==source_sha and row['raster_count']==2
                and row['true_pixels'] in (count,[0,count]) and row['PNG_and_owner_source_depth_arrays_equal'],
                'candidate_changes_original_qualified_frames/'+label)
    regression_pin,reg=registered('fan_regression')
    require(reg['passed'] and reg['runtime_source_sha256']==source_sha and reg['raster_count']==4
            and reg['formal_Blender']==reg['models']==0 and set(reg['cases'])=={'k22','k23'}
            and all(f['pixels']==34162 and f['same_original_png_and_arrays'] and f['retained_stations']==2
                    and f['actual_rasters']==2 and f['exit']==0 for f in reg['cases'].values()),
            'known_5_and_9_ring_proof_or_images_drifted')
    work_pin,work=registered('work_limit_control')
    failed=work['capped']['crease']
    recovered=work['recovered']
    require(work['passed'] and work['identity']==source_sha and work['zero_blender'] and work['zero_models']
            and work['real_process_exits']==[0,0] and work['temporary_injected_limit']==1
            and work['frames_by_id']=={k:{'test':['SCENE','FOCUS'],'warm':[]} for k in ('crease','recovered')}
            and failed['status']=='unknown' and failed['sample_pixels']==0 and failed['selection']=='NORMAL'
            and failed['reduction_state']=='section_limit' and failed['crease_details']['work_limit_rejections']>0
            and failed['crease_details']['certified_fans']==0
            and failed['crease_details']['spokes_checked']+failed['crease_details']['half_plane_checks']<=1
            and recovered['status']=='complete' and recovered['sample_pixels']>=THRESHOLD
            and recovered['reduction_details']['retained_station_count']==2
            and recovered['crease_details']['certified_fans']==24,
            'actual_named_crease_quota_or_recovery_drift')
    return deadline,legacy,{'work_limit':work_pin,'fan_regression':regression_pin,'raw_adversaries':verify_raw_controls(root,cfg)}


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda x:Path(x).resolve(strict=True))
    cli.add_argument('phase',choices=('A','AB','calibrate','offline'))
    cli.add_argument('output',type=Path)
    a=cli.parse_args()
    try:
        if a.phase=='calibrate':
            value=calibrate(a.root)
        elif a.phase=='offline':
            value=offline_cases(a.root)
        else:
            value=run(a.root,a.phase)
    except (KeyError,IndexError,TypeError,ValueError,OSError,StopIteration,NameError) as exc:
        value={'passed':False,'phase':a.phase,'error':f'{type(exc).__name__}: {exc}'}
    with a.output.open('x',encoding='utf8',newline='\n') as f:
        json.dump(value,f,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)
        f.write('\n')
    print(json.dumps(pin(a.output)))
    if not value['passed']:
        print(value['error'])
        raise SystemExit(1)

