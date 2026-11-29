"""Audit unchanged actual wall surfaces, coplanar cross-section collapse and closed Blender evidence."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import importlib.util
import itertools
import json
import math
from pathlib import Path

import numpy as np

PREVIOUS=Path(__file__).resolve().parents[1]/'m4_nearest_focus_wall_order_001'/'grade.py'
PREVIOUS_SHA='6c55c4c1e8f5cb56e1668e8913426b8d72e61a3d917702d7c232943b0e32bf94'
spec=importlib.util.spec_from_file_location('fixed_wall_grader',PREVIOUS)
wall_grade=importlib.util.module_from_spec(spec)
spec.loader.exec_module(wall_grade)
side_grade,prior=wall_grade.side_grade,wall_grade.prior
old,thick,thin,slit=wall_grade.old,wall_grade.thick,wall_grade.thin,wall_grade.slit
pin,require,read,heading=old.pin,old.require,old.read,thin.heading
require(pin(PREVIOUS)['sha256']==PREVIOUS_SHA,'prior_wall_grader_changed')
BATCH='M4-NEAREST-FOCUS-COPLANAR-SECTION-001'
PLAN_SHA='4f111b78e4f1f76404af748d6e6d9543d0a4cb29c58d17fb5bde75b726e77b3c'
A_COMMIT='d7eed0eb9b07851f90adae62fdb8a2240dd22f20'
ARCHIVED_INPUTS={'j7':'68f5e47fee3a77e08e5d9f6ddd191df984a1e5f8c63ee5b145eb20b55a786c6b',
                 'j4':'e38be3587eb03b5e52eed19c1419eec4ac4b3ff729e3832dcfa6332f8f62bfc4'}
ARCHIVED_PINS={'HOLDOUT_B.json':'a6058dfb74e229579077e709d1c6470b31901e8f725784c3922106234e8bce46',
               'diagnostic/HOLDOUT_B.json':'bb61b190e96b3723bc9be11dc74fb6b321a8b8e04864d9e9c51f3f98ba1a902b',
               'HOLDOUT_CAL.json':'1e2f388686295a832d501c00fc8b10959ccca0ba29e06784b25046945313eb82',
               'diagnostic/HOLDOUT_CAL.json':'2d0b27bcd7a2a5a16050a45059d15f72c78adfdbaf4e73613c9be540bc0ea130',
               'TESSELLATION_EQUIVALENCE.json':'5f643c1c3222d649fabc2353f316cdb8acddfb8ae884c69690a87a7bf7d8777f',
               'diagnostic/REFERENCE_MASKS.json':'883c8841590054dff8e834d4ab932bad6388e630856d9988177d2e49e948020f'}
CORE=('j7','j4')
PRIMARY=(*CORE,'VISIBLE','SEALED')
ORDER=('j7','j7_WARM','j7_NO_IMAGE',*PRIMARY[1:])
THRESHOLD=16
ATOL=2e-12
normal_axis,exact_gap=prior.normal_axis,prior.exact_gap
audit_nearest,ray_unblocked=prior.audit_nearest,prior.ray_unblocked
centroid=side_grade.centroid
F32_ATOL=0


def vector_triangle(points):
    p,q,r=points
    return old.vcross(old.vsub(q,p),old.vsub(r,p))


def verify_star(shell, vertex, incident):
    """An independently remapped fan must exactly cover one oriented parent triangle."""
    v=shell['vertices']
    f=shell['faces']
    require(len(incident)==3 and all(f[i].count(vertex)==1 for i in incident),'non_manifold_subdivision_vertex')
    loop={}
    for i in incident:
        triangle=f[i]
        j=triangle.index(vertex)
        a,b=triangle[(j+1)%3],triangle[(j+2)%3]
        require(a not in loop and a!=b,'duplicate_or_degenerate_fan_boundary')
        loop[a]=b
    a=min(loop)
    b=loop[a]
    c=loop[b]
    require(len({a,b,c})==3 and loop[c]==a,'subdivision_fan_does_not_close_with_oriented_winding')
    p,q,r,t=(old.rational_point(v[x]) for x in (a,b,c,vertex))
    parent=(p,q,r)
    normal=vector_triangle(parent)
    require(any(normal) and old.vdot(old.vsub(t,p),normal)==0,
            'reopened_evaluated_subdivision_point_not_exactly_on_parent_plane')
    require(old.on_triangle(t,parent) and all(old.vdot(vector_triangle(child),normal)>0
            for child in ((p,q,t),(q,r,t),(r,p,t))),
            'subdivision_stars_do_not_strictly_partition_parent')
    return [a,b,c]


def equivalent_geometry(j7,j4,translation):
    a,b=j7['faces'],j4['faces']
    require(a==b and len(a)==88 and len(j7['vertices'])==len(j4['vertices'])==46,
            'paired_capture_does_not_preserve_original_topological_rows')
    shift=old.rational_point(translation)
    points_a=[old.rational_point(v) for v in j7['vertices']]
    points_b=[old.vsub(old.rational_point(v),shift) for v in j4['vertices']]
    moved={i for i,(p,q) in enumerate(zip(points_a,points_b,strict=True)) if p!=q}
    require(len(moved)==16,'actual_paired_shell_does_not_have_16_moved_subdivision_points')
    adjacency=defaultdict(list)
    for i,tri in enumerate(a):
        interior=set(tri)&moved
        require(len(interior)<=1,'changed_subdivision_fans_share_a_triangle')
        for vertex in interior:
            adjacency[vertex].append(i)
    j4_local={**j4,'vertices':points_b}
    parents=[]
    removed=set()
    for vertex in sorted(moved):
        rows=adjacency[vertex]
        p=verify_star(j7,vertex,rows)
        q=verify_star(j4_local,vertex,rows)
        require(p==q and not removed.intersection(rows),'moved_vertices_do_not_bind_same_parent_or_cover_disjoint_rows')
        removed.update(rows)
        parents.append({'vertex':vertex,'actual_source_rows':rows,'oriented_parent_vertices':p})
    unchanged=[row for i,row in enumerate(a) if i not in removed]
    require(len(unchanged)==40 and len(removed)==48,'actual_parent_surface_partition_not_complete')
    simplified={'vertices':j7['vertices'],'faces':unchanged+[p['oriented_parent_vertices'] for p in parents]}
    return {'same_exact_oriented_wall_surface':True,'moved_points':parents,
            'unchanged_rows':len(unchanged),'child_face_rows':len(removed),'physical_parent_face_rows':len(simplified['faces'])},simplified


def real_sections(capture,case):
    oid,target=old.named(capture,case['target'])
    sid,shell=old.named(capture,case['housing'])
    corners=old.source_triangle(target,0)
    sections,wall=prior.recover_channel(shell,corners)
    require(normal_axis(corners)==(2,1) and len(wall)==48 and all(not s['concave'] for s in sections),
            'unexpected_actual_convex_tessellated_passage_shape')
    return oid,sid,corners,sections,wall


def int_heights(sections):
    return [r['depth'] for r in sections[1:-1]]


def actual_plane_folds(shell,sections,wall):
    incidence=defaultdict(list)
    faces=shell['faces']
    vertices=[old.rational_point(p) for p in shell['vertices']]
    for row in wall:
        for edge in thick.edge_set(faces[row]):
            incidence[edge].append(row)
    folded=[]
    truly_flat=[]
    for edge,rows in sorted(incidence.items()):
        if len(rows)!=2:
            continue
        tri1,tri2=([vertices[i] for i in faces[row]] for row in rows)
        n=vector_triangle(tri1)
        coplanar=all(old.vdot(old.vsub(p,tri1[0]),n)==0 for p in tri2)
        (truly_flat if coplanar else folded).append({'edge':list(edge),'source_rows':rows})
    keep=sorted({vertices[i][2] for item in folded for i in item['edge']
                 if sections[0]['depth']<vertices[i][2]<sections[-1]['depth']})
    drop=sorted(set(int_heights(sections))-set(keep))
    return {'folds':folded,'exact_flat_edges':truly_flat,'retained_fold_heights':keep,'flat_only_heights':drop}



A_RUNTIME='bafe6dcead2e3bbda42b1a960f254899a909bb6cbcd481e7885ea07d56176398'
A_WHEEL='b756741e3e76b09033eac7777f6f9392c895c16412dcabd705456e9810ae72d0'


def read_actual_ray(frame,checked,capture,oid,sections,anchor):
    direction,view,projection=old.verify_pose(frame)
    with np.load(checked['NPZ']['path'],allow_pickle=False) as data:
        point=old.pixel_points(np.asarray([anchor['row']]),np.asarray([anchor['column']]),data['depth'],view,projection)[0]
    return ray_unblocked(old.rational_point(point),old.rational_point(direction),sections,capture,oid,0)


def archived_known(root,buffers=True):
    base=root.parent/'M4-NEAREST-FOCUS-CHANNEL-THROAT-001'/'review/admin'
    folders={'j4':base,'j7':base/'diagnostic'}
    sources={k:pin(folders[k]/'holdout_inputs'/f'{k}.json') for k in CORE}
    require(all(sources[k]['sha256']==sha for k,sha in ARCHIVED_INPUTS.items()),'prior_tessellation_inputs_changed')
    material={k:read(sources[k]['path']) for k in CORE}
    sh=[]
    for k in CORE:
        src=material[k]['capture']
        _,mesh=old.named(src,'Shell')
        sh.append(mesh)
    require(material['j4']['capture']['meshes'][:2]==material['j7']['capture']['meshes'][:2],
            'prior_target_or_reference_changed')
    origin,_=equivalent_geometry(*sh,(0,0,0))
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
        expected=[0,42217] if label=='j4' else [0,0]
        readout=next(row for row in frames if row['frame_identity']==sample['frame_identity'])
        require(tx['params']['arguments']==material[label]['arguments']
                and [x['winning_source_pixels'] for x in frames]==expected
                and read(folders[label]/'HOLDOUT_B.json')[label]['source_pixels']==expected
                and len(images)==1 and images[0]==Path(readout['PNG']['path']).read_bytes()
                and public['status']==('complete' if label=='j4' else 'unknown')
                and bool(sample.get('sampled_pixel'))==(label=='j4'),
                'old_actual_capture_does_not_reproduce_tessellation_limit/'+label)
        path,=producer['stages']['focus_view_direction_selection']['channel_throat']['paths']
        require(path['state']==('compatible' if label=='j4' else 'section_limit'),'prior_rejection_reason_changed')
        c=folders[label]/'holdout_runs/CAL'/label
        forced=pin(c/'CALIBRATION.json')
        raw=read(forced['path'])
        checked,ray=side_grade.frame_ray(c,raw,source,producer,oid,sections)
        require(checked['winning_source_pixels']==40958 and raw['work']['raster_attempts']==1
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
            require(declared==((0,0,0) if label=='j7' else (24,0,0)),'fixture_stored_translation_changed')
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
            require(len(int_heights(sections))==(17 if label=='j7' else 5),'reopened_raw_height_count_changed')
            shell=capture['meshes'][sid]
            folds=actual_plane_folds(shell,sections,wall)
            require(len(folds['folds'])==12 and folds['retained_fold_heights']==[Fraction(23,16)],
                    'actual_primary_real_fold_elided_or_unexpected_wall_shape')
            direction=old.rational_point(case['independent_nominal_direction'])
            entry.update(sections=sections,wall_source_rows=wall,wall_index=sid,source_pin=file,
                         design_cycles=prior.verify_design_sections(shell,case),
                         independent_nominal_ray=ray_unblocked(centroid(corners),direction,sections,capture,oid,winner),
                         folds=folds)
        else:
            panels={name:old.prove_panel_bound(capture,name,panel) for name,panel in case['panels'].items()}
            entry['actual_control_panels']=sorted(panels)
        proof[label]=entry
    boxes=[capture['meshes'][proof[k]['wall_index']] for k in CORE]
    equivalence,coarse=equivalent_geometry(*boxes,(24,0,0))
    require(len(coarse['faces'])==56,'reconstruction_not_same_raw_physical_boundary')
    _,winner=old.named(capture,truth['cases']['j7']['target'])
    coarse_sections,_=prior.recover_channel(coarse,old.source_triangle(winner,0))
    require(int_heights(coarse_sections)==[Fraction(23,16)],'proved_equivalent_wall_keeps_wrong_true_fold_height')
    proof['pair_equivalence']=equivalence
    return proof


def describe_geometry(proof):
    for key in CORE:
        item=proof[key]
        item['sections']=prior.section_report(item['sections'])
        for label in ('retained_fold_heights','flat_only_heights'):
            item['folds'][label]=list(map(str,item['folds'][label]))
    return proof


def verify_actual_native_wire(scope,count,ready,initial,post):
    directory=scope/'worker_wire'
    index=read(directory/'INDEX.json')
    packet={}
    for side in ('TX','RX'):
        raw=(directory/(side+'.bin')).read_bytes()
        first=0
        for span in [s for s in index['raw_event_spans'] if s['direction']==side]:
            require(span['offset']==first and span['started_ns']<=span['ended_ns'],
                    'native_raw_span_changed_or_missing/'+side)
            first+=span['bytes']
        require(first==len(raw),'native_raw_span_size_mismatch/'+side)
        marks=[]
        offset=0
        for row in index['lines'][side]:
            require(row['offset']==offset and row['terminated'],'native_raw_index_gap_or_unflushed_line')
            frag=raw[offset:offset+row['bytes']]
            require(len(frag)==row['bytes'] and frag.endswith(b'\n') and old.hash_bytes(frag)==row['sha256'],
                    'native_raw_rpc_line_hash_or_boundary_mismatch')
            offset+=len(frag)
            if row['kind']=='non_rpc':
                require(side=='RX' and not frag.startswith(b'HUMAN_EYE_RPC:'),'unreported_native_rpc')
                continue
            if side=='RX':
                require(frag.startswith(b'HUMAN_EYE_RPC:'),'wrong_native_rpc_line_prefix')
                frag=frag.removeprefix(b'HUMAN_EYE_RPC:')
            body=json.loads(frag)
            require(body['id']==row['id'] and body['id']==len(marks)+1,'out_of_order_native_rpc_message')
            marks.append(body)
        require(offset==len(raw),'native_raw_line_inventory_incomplete')
        packet[side]=marks
    require([q['command'] for q in packet['TX']]==['capabilities',*(['capture']*(count+2)),'shutdown']
            and len(packet['RX'])==len(packet['TX'])
            and packet['RX'][0]['result']['connection']=='owned_headless_process'
            and packet['RX'][0]['result']['process_id']==ready['pid']
            and packet['RX'][-1]['result']['closed'] is True,
            'native_raw_process_or_shutdown_contract_changed')
    stored={}
    seen=[]
    for msg in packet['RX'][1:-1]:
        delta=msg['result']
        require(delta['schema']=='human-eye-scene-delta-v1','unexpected_native_scene_encoding')
        captured=delta['capture']
        expected=initial if msg['id']==2 else post
        require({k:v for k,v in captured.items() if k!='meshes'}=={k:v for k,v in expected.items() if k!='meshes'},
                'native_capture_binding_does_not_match_persisted_capture')
        for resource in delta['resources']:
            stored[(resource['id'],resource['revision'])]=resource
        require(len(captured['meshes'])==len(expected['meshes']),'native_scope_changed_midrun')
        for meta,saved in zip(captured['meshes'],expected['meshes'],strict=True):
            ref=meta['_scene_resource']
            resource=stored[(ref['id'],ref['revision'])]
            require(ref['id'] in delta['live_resources'] and ref['scale']==1
                    and {k:v for k,v in meta.items() if k!='_scene_resource'}
                    =={k:v for k,v in saved.items() if k not in ('vertices','faces','edges')},
                    'native_resource_row_missing_or_wrong_capture_metadata')
            mat=[list(map(Fraction,row)) for row in ref['matrix'][:3]]
            verts=[[float(sum(x*y for x,y in zip(row,[*old.rational_point(p),1],strict=True)))
                    for row in mat] for p in resource['vertices_local']]
            require(verts==saved['vertices'] and resource['faces']==saved['faces']
                    and resource['edges']==saved.get('edges',resource['edges']),
                    'native_wire_resource_transform_not_actual_ordered_current_source')
        seen.append({'native_reply':msg['id'],'resources':len(delta['resources']),
                     'scene_revision':captured['revision'],'source_render_meshes':len(captured['meshes'])})
    return {'transport':'owned Blender subprocess stdin/stdout','native_request_response_pairs':len(packet['TX']),
            'captures_validated':seen,'raw':{f:pin(directory/f) for f in ('INDEX.json','TX.bin','RX.bin')},
            'normal_shutdown_ack':True}


def verify_reduction(capture, independent, throat, path, corners, all_cases):
    cap_faces,cap_vertices=4096,256
    report=path['section_reduction']
    shell=capture['meshes'][independent['wall_index']]
    sections=independent['sections']
    require(report['state']=='reduced' and report['raw_station_count']==report['raw_distinct_height_count']==17
            and report['retained_station_count']==1 and len(report['removed_groups'])==16
            and report['faces_scanned']==len(shell['faces'])==88
            and report['vertices_tested']<=cap_vertices
            and report['faces_scanned']<=throat['section_reduction_faces_scanned']<=cap_faces
            and report['vertices_tested']<=throat['section_reduction_vertices_tested']<=cap_vertices,
            'bounded_reduction_did_not_prove_expected_keep_17_to_1')
    seed=centroid(corners)
    world=[float(z-seed[2]) for z in int_heights(sections)]
    keep=[float(z-seed[2]) for z in independent['folds']['retained_fold_heights']]
    require(np.allclose(report['raw_heights_m'],world,rtol=0,atol=ATOL)
            and np.allclose(report['retained_heights_m'],keep,rtol=0,atol=ATOL),
            'reported_heights_not_same_actual_original_and_real_fold')
    seen=set()
    by_row={row['vertex']:row for row in all_cases['moved_points']}
    phase=[]
    for group in report['removed_groups']:
        witness,=group['proofs']
        vertex=witness['vertex_index']
        true=by_row[vertex]
        rows=[i for i,face in enumerate(shell['faces']) if vertex in face]
        require(vertex not in seen and witness['kind']=='triangle_interior'
                and witness['face_source_triangle_indices']==rows==true['actual_source_rows']
                and witness['ring_vertex_indices']==verify_star(shell,vertex,rows)==true['oriented_parent_vertices']
                and abs(group['height_m']-float(Fraction(shell['vertices'][vertex][2])-seed[2]))<=ATOL,
                'removed_height_not_authentically_coplanar_disjoint_vertex_star')
        seen.add(vertex)
        phase.append({'vertex':vertex,'real_original_source_rows':rows,'height_m':group['height_m']})
    require(seen==set(by_row),'uncertified_omission_or_actual_flat_star_missing')
    return {'actual_removed_vertex_stars':phase,'real_fold_seam_retained':True,
            'faces_scanned':report['faces_scanned'],'vertices_tested':report['vertices_tested'],
            'raw_stations':17,'retained_stations':1}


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
        evidence=verify_reduction(capture,independent,throat,path,corners,geometry)
        remaining=[row for row in actual[1:-1] if row['depth'] in independent['folds']['retained_fold_heights']]
    else:
        require('section_reduction' not in path,'normal_channel_entry_was_unnecessarily_reduced')
        remaining=actual[1:-1]
        evidence=None
    require(len(path['sections'])==len(offer['section_points_world_m'])==len(remaining)<=12,
            'candidate_omitted_real_retained_path_section')
    for reported,proven in zip(path['sections'],remaining,strict=True):
        require(abs(reported['plane_point_world_m'][2]-float(proven['depth']))<=ATOL
                and {tuple(x) for x in reported['boundary_source_edges']}==set(proven['boundary_source_edges']),
                'candidate_cut_not_the_independent_original_wall_rows')
    true_direction=old.rational_point(direction)
    projected=prior.ray_section_hits(centroid(corners),true_direction,[actual[0],*remaining,actual[-1]])
    claimed=[offer['near_point_world_m'],*offer['section_points_world_m'],offer['far_point_world_m']]
    require(np.allclose(np.asarray(projected,dtype=float),claimed,rtol=0,atol=ATOL),
            'claimed_candidate_world_points_do_not_reconstruct_actual_camera_ray')
    return {'actual_candidate_points':claimed,'reduction':evidence}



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
    if label=='j4' or (arm=='B' and label=='j7'):
        require(choice in families[2] and votes[choice]>0 and p['reason']=='channel_throat_probe_ahead'
                and not side and not families[-1],'actual_qualified_second_eye_not_old_channel_path/'+label)
    if label=='SEALED' or arm=='A' and label=='j7':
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
            if arm=='A' and prefix=='j7':
                path,=[p for p in probe['throat_paths'] if p['object_index']==independent['wall_index']]
                require(first is None and status=='unknown' and checked[1]['winning_source_pixels']==0
                        and checked[1]['inclination_from_face_normal_deg']<1e-9
                        and path['state']=='section_limit' and 'section_reduction' not in path,
                        'baseline_j7_did_not_preserve_true_section_limit_failure')
            else:
                require(status=='complete' and first==2,'expected_qualified_second_image_not_found')
                actual,_,_=old.verify_pose(frame)
                proposal=proposal_evidence(probe,independent,capture,(x,y,z),actual,geometry,prefix=='j7')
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
        if label=='j4':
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
                  previous_exact_frame_verifiers=[pin(PREVIOUS),pin(wall_grade.PREVIOUS),pin(side_grade.PREVIOUS),pin(prior.PREVIOUS),pin(thick.__file__),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)])
    return result


def calibrate(root):
    archived,old_report=archived_known(root)
    native=read(root/'preflight/fixture/CURRENT_SOURCE.json')
    truth=read(root/'preflight/fixture/TRUTH.json')
    home=root/'preflight/coplanar_calibration'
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
    for label,count in ((k,40958) for k in CORE):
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
            'archived_same_surface_j7_j4':old_report,'current_actual_fixture':fixture,
            'current_calibration_source':pin(home/'CAPTURE.json'),'current_calibration_receipt':receipt,
            'current_calibration_frames':evidence,'current_translation_and_raster_alignment':alignment,'audit_script':pin(__file__),
            'previous_exact_frame_verifiers':[pin(PREVIOUS),pin(wall_grade.PREVIOUS),pin(side_grade.PREVIOUS),pin(prior.PREVIOUS),pin(thick.__file__),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)]}





def check_fold_controls(root,cfg):
    directory=root/'preflight/coplanar_product_controls'
    names=('DERIVED_CONTROL_CAPTURES.json','EXACT_SOURCE_STAR_PROOF.json','B_full.stdout','B_full.process.json')
    files={k:pin(directory/k) for k in names}
    require(all(row in cfg['inputs'] for row in files.values()),'raw_geometric_controls_not_pinned')
    raw,claimed,actual,process=(read(row['path']) for row in files.values())
    require(process['return_code']==0 and claimed['raw_derived_capture']['sha256']==files[names[0]]['sha256'],
            'actual_derived_geometry_not_same_closed_executable')
    sources,_=archived_known(root,False)
    a,b=(sources[k]['capture']['meshes'][2] for k in CORE)
    stars,_=equivalent_geometry(a,b,(0,0,0))
    controls={}
    for label,expected in (('true_folds',16),('micro_folds',16),('one_micro_fold',1)):
        source=raw['requests'][label]['capture']
        _,shell=old.named(source,'Shell')
        require(shell['faces']==a['faces'],'fold_control_layout_not_same_actual_source_order')
        actual_changes=[]
        for row in stars['moved_points']:
            i=row['vertex']
            if shell['vertices'][i]==a['vertices'][i]:
                continue
            parents=[old.rational_point(shell['vertices'][j]) for j in row['oriented_parent_vertices']]
            former=old.rational_point(a['vertices'][i])
            later=old.rational_point(shell['vertices'][i])
            axis,=[j for j,(x,y) in enumerate(zip(former,later,strict=True)) if x!=y]
            n=vector_triangle(parents)
            off=old.vdot(old.vsub(later,parents[0]),n)
            require(off!=0 and old.vdot(old.vsub(former,parents[0]),n)==0,'supposed_fold_not_off_actual_parent_plane')
            if label!='true_folds':
                require(math.nextafter(float(former[axis]),float(later[axis]))==float(later[axis]),
                        'microfold_not_one_actual_representable_step')
            actual_changes.append((i,axis,str(off)))
        require(len(actual_changes)==expected and sum(p!=q for p,q in zip(a['vertices'],shell['vertices'],strict=True))==expected,
                'derived_fold_control_moved_more_than_actual_verified_vertices')
        case=actual['cases'][label]
        path,=[p for p in case['stage']['channel_throat']['paths'] if 'section_reduction' in p]
        red=path['section_reduction']
        removed={p['vertex_index'] for group in red['removed_groups'] for p in group['proofs']}
        require(red['raw_station_count']==17 and red['retained_station_count']==expected+1
                and not (removed&{row[0] for row in actual_changes})
                and case['rasters']==['SCENE','FOCUS'],
                'actual_product_removed_true_folds_in_bounded_control/'+label)
        if expected==16:
            require(path['state']=='section_limit' and case['status']=='unknown'
                    and [p['pixels'] for p in case['images']]==[0,0],
                    'more_than_12_real_restrictions_no_longer_fail_closed')
        else:
            require(case['status']=='complete' and case['images'][1]['pixels']>=THRESHOLD,
                    'single_retained_microfold_control_lost_actual_eye')
        controls[label]={'changed':actual_changes,'retained_stations':red['retained_station_count'],
                         'required_fallback_or_real_target_pixels':case['images'][1]['pixels']}
    for label in ('thin_blocker','nonmanifold'):
        case=actual['cases'][label]
        require(case['status']=='unknown' and [p['pixels'] for p in case['images']]==[0,0],
                'raw_display_or_malformed_control_falsely_qualified/'+label)
        mesh=raw['requests'][label]['capture']
        if label=='thin_blocker':
            _,baffle=old.named(mesh,'Displayed Baffle')
            require(thin.side_map(mesh)[baffle['object_id']] and len(baffle['faces'])==2,'thin_baffle_control_missing')
        else:
            _,shell=old.named(mesh,'Shell')
            edges=Counter(e for row in shell['faces'] for e in thick.edge_set(row))
            require(max(edges.values())>2 and not case['stage']['channel_throat']['paths'],
                    'actual_non_manifold_boundary_not_excluded_from_reduction')
    return {'proofs':controls,'pinned':files}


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
            and deadline['expiry']['budget_stage']=='focus_before_channel_section_reduction',
            'wrong_new_reduction_deadline_stage_or_actual_recovery')
    legacy,retained=registered('prior_controls')
    counts={'k3':26688,'SIDE_ARM':49718,'j3':70192,'h3':29654,'SHIFTED_NARROW':27547,
            'w1':50926,'SHIFTED':59088,'u1':88544,'u2':55834,'v1':51730,'v2':32101,
            's3':43046,'s3_REVERSED':43046}
    require(retained['passed'] and retained['formal_Blender']==retained['models']==0
            and retained['closed_process_exit']==0 and retained['raster_count']==26
            and retained['runtime_source_sha256']==source_sha and set(retained['controls'])==set(counts),
            'prior_13_actual_regressions_or_install_identity_changed')
    for label,count in counts.items():
        row=retained['controls'][label]
        require(row['candidate_source']==source_sha and row['raster_count']==2 and row['true_pixels'] in (count,[0,count])
                and row['PNG_and_owner_source_depth_arrays_equal'],
                'actual_candidate_changed_old_qualified_original_frame/'+label)
    work_pin,work=registered('work_limit_control')
    require(work['passed'] and work['identity']==source_sha and work['zero_blender'] and work['zero_models']
            and work['real_process_exits']==[0,0,0] and work['temporary_injected_limit']==1
            and work['frames_by_id']=={k:{'test':['SCENE','FOCUS'],'warm':[]} for k in ('faces','vertices','recovered')}
            and work['recovered']['status']=='complete' and work['recovered']['sample_pixels']>=THRESHOLD
            and work['recovered']['reduction_details']['retained_station_count']==1,
            'genuine_proof_work_limits_or_recovery_not_preserved')
    for label,state,counter in (('faces','face_limit','faces_scanned'),('vertices','vertex_limit','vertices_tested')):
        row=work['capped'][label]
        require(row['reduction_state']==state and row['identity']==source_sha and row['status']=='unknown'
                and row['selection']=='NORMAL' and row['sample_pixels']==0 and row['reduction_details'][counter]==0
                and row['reduction_details']['raw_station_count']==row['reduction_details']['retained_station_count']==17,
                'failed_to_audit_named_production_limit_entry/'+label)
    tcp_pin,tcp=registered('tcp_preflight')
    require(tcp['passed'] and tcp['formal_Blender']==tcp['models']==0 and tcp['raster_count']==8
            and tcp['source_capture_sha256']==pin(root/'slots/A/initial_capture.json')['sha256'],
            'loopback_test_not_actual_A_capture_and_installed_entry')
    for arm,runtime in (('A',A_RUNTIME),('B',source_sha)):
        row=tcp['arms'][arm]
        require(row['real_process_exit']==0 and row['runtime_source_sha256']==runtime and set(row['tcp_requests'])==set(CORE),
                'actual_TCP_preflight_close_or_earlier_runtime_changed')
        for label,request in row['tcp_requests'].items():
            fail=arm=='A' and label=='j7'
            require(request['actual_rasters']==2 and request['status']==('unknown' if fail else 'complete')
                    and (request['target_pixels']==0 if fail else request['target_pixels']>=THRESHOLD),
                    'actual_loopback_pose_behavior_not_matching_runtime')
    return deadline,legacy,{'work_limit':work,'work_limit_receipt':work_pin,'tcp_preflight':tcp_pin,
                             'raw_geometric_controls':check_fold_controls(root,cfg)}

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

