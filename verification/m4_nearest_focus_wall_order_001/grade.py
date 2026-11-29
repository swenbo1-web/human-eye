"""Audit current source order, exact wall work and physical images in the comb-channel fixture."""
import argparse
from fractions import Fraction
import importlib.util
import itertools
import json
from pathlib import Path

import numpy as np

PREVIOUS = Path(__file__).resolve().parents[1] / 'm4_nearest_focus_side_channel_001' / 'grade.py'
PREVIOUS_SHA = '94fd0b13647877e7dcc2673d2c9d853f6db9e3f8c1d41f1252f5e382f801c38c'
spec = importlib.util.spec_from_file_location('fixed_side_grader', PREVIOUS)
side_grade = importlib.util.module_from_spec(spec)
spec.loader.exec_module(side_grade)
prior = side_grade.prior
old, thick, thin, slit = side_grade.old, side_grade.thick, side_grade.thin, side_grade.slit
pin, require, read, heading = old.pin, old.require, old.read, thin.heading
require(pin(PREVIOUS)['sha256'] == PREVIOUS_SHA, 'prior_side_grader_changed')
BATCH = 'M4-NEAREST-FOCUS-WALL-ORDER-001'
PLAN_SHA = '9a723894999146bae0e8fea8dcbd0062694716d903665b0053e0c76ca093a0ee'
A_COMMIT = 'e5bfd11e1671257a60fc40ce130b017dce5a4165'
A_RUNTIME = '3348190acecba952dbd2d069cfd89ef1e86dc44613927855702eeed967681a2e'
A_WHEEL = '37e77d9fae41c6c05679516ce012a0296507b491e35313118564d18efd0d116b'
ARCHIVED_INPUTS = {'s3': '03c56720b5de9a53059ebd934640519aa2f24c35824065167973528747d047c1',
                   's3_REVERSED': '1b78114fc286a55600ff6ba9a2fe26c017545852340c8602b949cd1ac87f29a9',
                   'k5': side_grade.ARCHIVED_INPUTS['k5']}
ARCHIVED_PINS = {
    'HOLDOUT_B.json':'c8bcbb8ea5012f60afc64de1505e7db93aa6669a45961abefc33b14b70ea2455',
    'ORDER_DIAGNOSTIC.json':'b5b52f88cb113e9234dbceea2832ecbcda6ece2921a881198c2702a8ac22b5ad',
    'ORDER_CLIPPING_COST.json':'d9cdc45fb466a064926c27557c1828078a48a69dac4e10e69e885bd2703f64a4',
}
CORE = ('s3','s3_REVERSED')
PRIMARY = (*CORE,'k5','VISIBLE','SEALED')
ORDER = ('s3','s3_WARM','s3_NO_IMAGE',*PRIMARY[1:])
THRESHOLD = 16
ATOL = 2e-12
normal_axis, exact_gap = prior.normal_axis, prior.exact_gap
audit_nearest = prior.audit_nearest
ray_unblocked, section_report = prior.ray_unblocked, prior.section_report
edges, convex, clip, subtract = side_grade.edges, side_grade.convex, side_grade.clip, side_grade.subtract
centroid, negative_all_target_rays = side_grade.centroid, side_grade.negative_all_target_rays


def cut_intersection(cell, boundary):
    for a,b in edges(boundary):
        cell=clip(cell,a,b,True)
        if not cell:
            break
    return cell


def bounds(polygon):
    return [(min(p[i] for p in polygon),max(p[i] for p in polygon)) for i in range(2)]


def disjoint(a,b):
    # A boundary touch may still go to exact clipping.
    return any(x1<y0 or y1<x0 for (x0,x1),(y0,y1) in zip(a,b,strict=True))


def trace_sweep(joint, ordered, cheap):
    cells=[joint]
    seen=skipped=peak=0
    for triangle in ordered:
        rectangle=bounds(triangle)
        remaining=[]
        for cell in cells:
            seen+=1
            if cheap and disjoint(bounds(cell),rectangle):
                skipped+=1
                remaining.append(cell)
            elif not cut_intersection(cell,triangle):
                remaining.append(cell)
            else:
                remaining.extend(subtract(cell,triangle))
        peak=max(peak,len(remaining))
        cells=remaining
    return cells, {'comparisons':seen,'strict_separations':skipped,'exact':seen-skipped,
                   'final_blocks':len(cells),'peak_blocks':peak,
                   'area_exact':str(sum((prior.signed_area(p)/2 for p in cells),Fraction()))}


def reconstructed(capture,case):
    oid,target=old.named(capture,case['target'])
    sid,shell=old.named(capture,case['housing'])
    corners=old.source_triangle(target,0)
    sections,walls=prior.recover_channel(shell,corners)
    require(len(sections)==3 and [row['concave'] for row in sections]==[False,True,False]
            and len(walls)==(48 if len(shell['faces'])==168 else 32),
            'wall_mesh_does_not_have_two_actual_mouths_middle_cut_and_connected_strip')
    axis,sign=normal_axis(corners)
    start=centroid(corners)
    def project(p):
        d=old.vsub(p,start)
        h=sign*d[axis]
        require(h>0,'actual_wall_projection_behind_winning_source')
        return tuple(x/h for i,x in enumerate(d) if i!=axis)
    near,far=[convex([project(p) for p in row['corners_world_m']]) for row in (sections[0],sections[-1])]
    joint=cut_intersection(near,far)
    require(joint,'terminal_mouths_have_no_positive_angular_intersection')
    projected=[]
    for row in walls:
        triangle=[project(p) for p in old.source_triangle(shell,row)]
        if prior.signed_area(triangle):
            projected.append((row,convex(triangle)))
    _,baseline=trace_sweep(joint,[p for _,p in projected],False)
    cells,skip=trace_sweep(joint,[p for _,p in projected],True)
    require(baseline['area_exact']==skip['area_exact'] and baseline['comparisons']==skip['comparisons']
            and baseline['final_blocks']==skip['final_blocks'],'strict_box_separation_changed_open_region')
    canonical=sorted(projected,key=lambda row:tuple(sorted(row[1])))
    stable,ordered=trace_sweep(joint,[p for _,p in canonical],True)
    require(skip['area_exact']==ordered['area_exact'],'geometry_order_changed_exact_open_area')
    return {'sections':sections,'wall_source_rows':walls,
            'normal_axis':axis,'normal_sign':sign,'actual_target_index':oid,'actual_wall_index':sid,
            'cells':cells,'sorted_cells':stable,'original_row_order':skip,'same_areas_geometric_order':ordered}


def verify_aligned_png_and_arrays(left,right,left_frame,right_frame,face_map,require_same_png):
    """Map the reversed source IDs to the original row space before comparing closed arrays."""
    if require_same_png:
        require(left_frame['PNG']['sha256']==right_frame['PNG']['sha256'],'same_pose_rgb_png_drift')
    with np.load(left_frame['NPZ']['path'],allow_pickle=False) as a,np.load(right_frame['NPZ']['path'],allow_pickle=False) as b:
        def lineage(capture, raw, aliases):
            remapped=np.full(raw['triangle_ids'].shape,-1,dtype=np.int32)
            owners=np.full(raw['owners'].shape,-1,dtype=np.int32)
            ordered=sorted(m['name'].removesuffix(' Reversed') for m in capture['meshes'])
            offset=raw['face_patch_offsets']
            for i,m in enumerate(capture['meshes']):
                name=m['name'].removesuffix(' Reversed')
                mask=raw['owners']==i
                data=raw['triangle_ids'][mask]-offset[i]
                require(np.all((data>=0)&(data<len(m['faces']))),'invalid_source_array_before_remap')
                remapped[mask]=np.asarray(aliases.get(name,range(len(m['faces']))),dtype=np.int32)[data]
                owners[mask]=ordered.index(name)
            return owners,remapped
        l,r=lineage(left,a,{}),lineage(right,b,face_map)
        require(a['color'].tobytes()==b['color'].tobytes() and a['depth'].tobytes()==b['depth'].tobytes()
                and l[0].tobytes()==r[0].tobytes(),'same_pose_actual_color_depth_or_owner_drift')
        mismatched=int(np.count_nonzero(l[1]!=r[1]))
        if mismatched:
            y,x=np.nonzero(l[1]!=r[1])
            names=sorted(m['name'].removesuffix(' Reversed') for m in left['meshes'])
            require(all(names[i].startswith('Shell') for i in np.unique(l[0][y,x]) if i>=0),
                    'non_wall_target_or_reference_source_changed_at_equal_depth')
        return {'color_depth_and_owners_bitwise':True,'mapped_source_tie_pixels':mismatched}


def compare_archive_inputs(original,reverse):
    a,b=original['capture'],reverse['capture']
    require(a['meshes'][:-1]==b['meshes'][:-1] and
            {k:v for k,v in a.items() if k not in ('meshes','host_identity','revision','capture_state')}
            =={k:v for k,v in b.items() if k not in ('meshes','host_identity','revision','capture_state')}
            and all(a['host_identity'][k]==b['host_identity'][k] for k in ('object_instances','capture_scope','schema_version'))
            and a['host_identity']['document_epoch']!=b['host_identity']['document_epoch'],
            'old_reverse_reordered_more_than_approved_shell_rows')
    shell_a,shell_b=a['meshes'][-1],b['meshes'][-1]
    require(shell_a['name']==shell_b['name']=='Shell'
            and {k:v for k,v in shell_a.items() if k!='faces'}=={k:v for k,v in shell_b.items() if k!='faces'}
            and len(shell_a['faces'])==168 and shell_b['faces']==shell_a['faces'][::-1],
            'old_reverse_not_same_orientation_per_triangle')
    return list(reversed(range(168)))


def closed_archive(directory,source,arguments,expected_pixels,expected_count):
    files={f:pin(directory/f) for f in ('REQUEST.json','RESPONSE.json','PRODUCER.json')}
    tx,rx,producer=(read(row['path']) for row in files.values())
    body,images=old.public_payload(rx)
    oid,_=audit_nearest(source,producer,body,'Piece','Reference',0)
    stats=producer['stages']['focus_view_direction_selection']['side_channel']
    sample=body['facts']['focus']['sample']
    frames=[old.audit_frame(directory,f,source,producer,oid,0,
                           sample.get('sampled_pixel') if f['frame_identity']==sample['frame_identity'] else None)
            for f in producer['constructed_frames']]
    raw_frame=next(f for f in frames if f['frame_identity']==sample['frame_identity'])
    require(tx['params']['arguments']==arguments and len(images)==1 and images[0]==Path(raw_frame['PNG']['path']).read_bytes()
            and old.hash_bytes(images[0])==raw_frame['PNG']['sha256']
            and [f['winning_source_pixels'] for f in frames]==expected_pixels
            and stats['cell_triangle_checks']==expected_count
            and body['status']==('complete' if expected_pixels[-1] else 'unknown')
            and bool(sample.get('sampled_pixel'))==bool(expected_pixels[-1]),
            'prior_real_wire_does_not_reproduce_row_order_effect')
    ray=None
    if expected_pixels[-1]:
        frame=producer['constructed_frames'][1]
        direction,view,projection=old.verify_pose(frame)
        anchor=sample['sampled_pixel']
        with np.load(raw_frame['NPZ']['path'],allow_pickle=False) as data:
            point=old.pixel_points(np.array([anchor['row']]),np.array([anchor['column']]),data['depth'],view,projection)[0]
        geometry=reconstructed(source,{'target':'Piece','housing':'Shell'})
        ray=ray_unblocked(old.rational_point(point),old.rational_point(direction),geometry['sections'],source,oid,0)
    return {'files':files,'frames':frames,'stats':stats,'pixel_ray':ray},producer


def archived_known(root,buffers=True):
    side_root=root.parent/'M4-NEAREST-FOCUS-SIDE-CHANNEL-001'
    base=side_root/'review/admin'
    sources={'s3':pin(base/'holdout_inputs/s3.json'),
             's3_REVERSED':pin(base/'order_diagnostic/INPUT.json'),
             'k5':pin(side_root/'preflight/fixture/sealed_holdout/k5.json')}
    require(all(sources[k]['sha256']==sha for k,sha in ARCHIVED_INPUTS.items()),
            'prior_approved_capture_changed')
    material={k:read(v['path']) for k,v in sources.items()}
    aliases=compare_archive_inputs(material['s3'],material['s3_REVERSED'])
    report={'sources':sources,'prior_reverse_world_row_map':aliases}
    if not buffers:
        return material,report
    receipts={name:pin(base/name) for name in ARCHIVED_PINS}
    require(all(receipts[k]['sha256']==sha for k,sha in ARCHIVED_PINS.items()),'prior_measured_cost_evidence_changed')
    order_report=read(receipts['ORDER_DIAGNOSTIC.json']['path'])
    cost_report=read(receipts['ORDER_CLIPPING_COST.json']['path'])
    left,right=(material[k]['capture'] for k in CORE)
    history,lp=closed_archive(base/'holdout_runs/B/s3',left,material['s3']['arguments'],[0,43910],511)
    reverse,rp=closed_archive(base/'order_diagnostic/natural',right,material['s3_REVERSED']['arguments'],[0,0],512)
    require(history['stats']['state']=='sampled' and reverse['stats']['state']=='cell_check_limit'
            and order_report['original_and_reversed_checks']==[511,512]
            and order_report['original_current_source_pixels']==[0,43910]
            and order_report['reversed_current_source_pixels']==[0,0],
            'prior_cap_report_disagrees_with_genuine_511_512_wire')
    geometry=[reconstructed(s,{'target':'Piece','housing':'Shell'}) for s in (left,right)]
    for name,g in zip(('original','reversed'),geometry,strict=True):
        r=g['original_row_order']; want=cost_report['orders'][name]['with_disjoint_bounds']
        require((r['comparisons'],r['strict_separations'],r['exact'],r['area_exact'])==
                (want['total_cell_wall_pairs'],want['strictly_disjoint_boxes'],want['exact_polygon_subtractions'],
                 want['open_angular_area_exact']),
                'independent_exact_pair_counts_disagree_with_archived_unlimited_sweep/'+name)
        g['sections']=section_report(g['sections'])
    require(geometry[0]['same_areas_geometric_order']==geometry[1]['same_areas_geometric_order'],
            'geometry_sort_failed_to_canonicalize_exact_rational_reconstruction')
    guided_dir=base/'order_diagnostic/guided'
    guided_pin=pin(guided_dir/'FRAME.json')
    guided=read(guided_pin['path'])
    _,target=old.named(right,'Piece')
    coords=reconstructed(right,{'target':'Piece','housing':'Shell'})
    oid=coords['actual_target_index']
    reused,ray=side_grade.frame_ray(guided_dir,guided,right,rp,oid,coords['sections'])
    require(reused['winning_source_pixels']==43910 and reused['target_to_eye_unit']==history['frames'][1]['target_to_eye_unit'],
            'prior_reverse_same_eye_did_not_restore_43910')
    frame_check=verify_aligned_png_and_arrays(left,right,history['frames'][1],reused,{'Shell':aliases},True)
    for g in geometry:
        g.pop('cells')
        g.pop('sorted_cells')
    report.update(archived_receipts=receipts, old_original=history, old_reverse=reverse,
                  reverse_same_view=dict(frame=reused,ray=ray,receipt=guided_pin,arrays=frame_check),
                  independent_exact_order_costs=geometry)
    return material,report


def proposal_evidence(probe,independent,capture,case,corners,direction):
    replay={**independent,'exact_wall_projection':{'cells':independent['cells']}}
    result=side_grade.proposal_evidence(probe,replay,capture,case,corners,direction)
    path=probe['side_paths'][probe['selected_proposal']['path_index']]
    order=path.get('wall_processing_source_triangle_indices')
    if order is not None:
        require(len(order)==len(set(order)) and set(order)==set(independent['wall_source_rows']),
                'geometric_order_missing_or_repeating_actual_wall')
        result['actual_processing_source_wall_rows']=order
    return result


def compare_current_layout(capture,truth):
    a,b=(truth['cases'][k] for k in CORE)
    translated=old.rational_point(b['translation_m'])
    require(translated==(24,0,0),'fixture_permutation_translation_drift')
    mapping=list(reversed(range(168)))
    base_display=thin.side_map(capture)
    for role in ('target','reference','housing'):
        _,left=old.named(capture,a[role])
        _,right=old.named(capture,b[role])
        require(base_display[left['object_id']]==base_display[right['object_id']]
                and [list(map(float,tuple(p+q for p,q in zip(old.rational_point(v),translated,strict=True))))
                     for v in left['vertices']]==right['vertices']
                and (left['faces'][::-1] if role=='housing' else left['faces'])==right['faces'],
                'reopened_pair_world_geometry_or_winding_not_the_prescribed_permutation/'+role)
    return mapping


def validate_side_accounting(arm,label,probe,independent):
    stats=probe.get('side_stage')
    if not stats:
        require(label not in (*CORE,'k5') or not probe['views'],'expected_real_side_stage_missing/'+label)
        return
    if label in CORE or arm=='B' and label=='k5':
        path,=[row for row in stats['paths'] if row['object_index']==independent['actual_wall_index']]
        require(path['wall_source_triangle_indices']==independent['wall_source_rows']
                and path['projected_wall_triangles']==len(independent['wall_source_rows']),
                'current_side_wall_not_same_connected_strip/'+label)
    if arm=='A':
        require('wall_order_rule' not in stats,'old_baseline_has_new_clipping_accounting')
        if label in CORE:
            reverse=label=='s3_REVERSED'
            require(stats['cell_triangle_checks']==(512 if reverse else 511)
                    and stats['state']==('cell_check_limit' if reverse else 'sampled'),
                    'actual_A_did_not_reproduce_expected_original_or_reverse_budget/'+label)
        return
    require(stats['wall_order_rule']=='canonical_exact_angular_triangle'
            and stats['wall_rows_admitted']<=128
            and 0<=stats['box_checks']<=4096
            and 0<=stats['box_vertices_scanned']<=32768
            and 0<=stats['box_axis_checks']<=2*stats['box_checks']
            and stats['box_checks']==stats['box_skips']+stats['cell_triangle_checks']
            and all(stats[key]==sum(p[key] for p in stats['paths'])
                    for key in ('box_checks','box_axis_checks','box_skips','box_vertices_scanned','wall_sort_rows')),
            'actual_independent_exact_and_cheap_work_not_properly_separated_or_bounded/'+label)
    for row in stats['paths']:
        order=row['wall_processing_source_triangle_indices']
        require(row['wall_sort_rows']==len(order)==row['projected_wall_triangles']
                and (not order or set(order)==set(row['wall_source_triangle_indices']))
                and row['box_checks']==row['box_skips']+row['cell_triangle_checks'],
                'processing_order_not_current_authoritative_wall_set/'+label)
    if label in CORE:
        require(stats['state']=='sampled' and stats['box_skips']>0 and stats['cell_triangle_checks']<512
                and path['state']=='open_blocks' and path['final_blocks']>0,
                'bounded_cost_not_corroborated_by_actual_angular_witness/'+label)


def aligned_current_targets(original,reverse,frames,indices):
    """Report translation-sensitive evidence in its own camera, with target depth offsets explicit."""
    u,v=frames
    first,second=indices
    du,_,_=old.verify_pose(original)
    dv,_,_=old.verify_pose(reverse)
    require(np.allclose(du,dv,rtol=0,atol=ATOL),'same_geometry_selected_different_unit_eye_direction')
    translation=np.array([24.,0.,0.])
    a,b=(row['pose'] for row in (original,reverse))
    require(np.allclose(np.array(b['target_world_m'])-translation,a['target_world_m'],rtol=0,atol=ATOL),
            'permuted_scene_nontrivial_camera_target_motion')
    relative=np.array(b['camera_eye_world_m'])-translation-np.array(a['camera_eye_world_m'])
    along=float(relative@du)
    with np.load(u['NPZ']['path'],allow_pickle=False) as x,np.load(v['NPZ']['path'],allow_pickle=False) as y:
        mask_u=(x['owners']==first)&(x['triangle_ids']==x['face_patch_offsets'][first])
        mask_v=(y['owners']==second)&(y['triangle_ids']==y['face_patch_offsets'][second])
        common=mask_u&mask_v
        require(np.count_nonzero(mask_u)==u.get('winning_source_pixels',u.get('selected_pixels'))
                and np.count_nonzero(mask_v)==v.get('winning_source_pixels',v.get('selected_pixels')),
                'local_actual_source_pixel_counts_changed')
        require(common.any(),'three_arm_a_b_same_direction_but_no_aligned_target_pixels')
        depth=y['depth'][common]-x['depth'][common]
        return {'target_masks_equal':bool(np.array_equal(mask_u,mask_v)),
                'target_color_equal_on_intersection':x['color'][common].tobytes()==y['color'][common].tobytes(),
                'scene_color_equal':x['color'].tobytes()==y['color'].tobytes(),
                'whole_depth_bitwise_equal':x['depth'].tobytes()==y['depth'].tobytes(),
                'rebase_translation_world_m':translation.tolist(),'eye_delta_after_rebase_world_m':relative.tolist(),
                'eye_depth_shift_after_rebase_m':along,'shared_target_pixel_count':int(common.sum()),
                'target_depth_delta_median_m':float(np.median(depth)),
                'max_target_depth_residual_after_eye_shift_m':float(np.max(np.abs(depth-along)))}


def compare_candidate_pair(b,capture,truth):
    original,reverse=(b['cases'][key] for key in CORE)
    src_a,src_b=(truth['cases'][key] for key in CORE)
    rows=src_b['wall_row_map_current_to_s3']
    first,second=(x['probe']['side_stage'] for x in (original,reverse))
    wall_indices=[old.named(capture,x['housing'])[0] for x in (src_a,src_b)]
    a,bb=(next(p for p in x['paths'] if p['object_index']==oid)
          for x,oid in zip((first,second),wall_indices,strict=True))
    order1,order2=(x['wall_processing_source_triangle_indices'] for x in (a,bb))
    require(src_a['wall_row_map_current_to_s3']==list(range(168)) and rows==list(reversed(range(168)))
            and order1==[rows[i] for i in order2]
            and a['wall_source_triangle_indices']==sorted(rows[i] for i in bb['wall_source_triangle_indices']),
            'actual_canonical_wall_order_not_invariant_under_frozen_source_row_mapping')
    meters=('box_checks','box_axis_checks','box_skips','box_vertices_scanned','cell_triangle_checks','wall_sort_rows')
    require(all(a[k]==bb[k] for k in meters)
            and first['proposed_directions']==second['proposed_directions']
            and original['probe']['votes']==reverse['probe']['votes']
            and original['probe']['chosen_candidate']==reverse['probe']['chosen_candidate'],
            'same_real_geometry_changed_orientation_selection_or_exact_work_with_pure_permutation')
    native=[]
    for key in CORE:
        root=Path(b['output']['path']).parent
        producer=read(root/'cases'/key/'PRODUCER.json')
        native.append(producer['frames'][0])
    indices=[old.named(capture,x['target'])[0] for x in (src_a,src_b)]
    alignment=aligned_current_targets(*native,(original['delivered'],reverse['delivered']),indices)
    return {'same_processing_rows_after_current_to_original_map':True,
            'same_side_meter_values':{k:a[k] for k in meters},
            'translation_and_raster_alignment':alignment}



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
            reconstructed_case=reconstructed(capture,case)
            sections,wall=(reconstructed_case[k] for k in ('sections','wall_source_rows'))
            require(wall==sorted(itertools.chain.from_iterable(case['connected_wall_rows'])),'frozen_wall_subset_does_not_match_current_strip')
            entry.update(**reconstructed_case,source_pin=source_pin,
                         declared_sections_are_actual_mesh_edges=prior.verify_design_sections(shell,case))
            if label=='k5':
                require(not reconstructed_case['cells'],
                        'negative_has_real_open_angular_region')
                entry['all_two_mouth_rays_blocked']=negative_all_target_rays(sections)
            else:
                direction=old.rational_point(case['independent_nominal_direction'])
                require(reconstructed_case['cells'],'positive_has_no_exact_open_angular_region')
                entry['independent_nominal_ray']=ray_unblocked(centroid(corners),direction,sections,capture,oid,winner)
        else:
            panels={name:old.prove_panel_bound(capture,name,panel) for name,panel in case['panels'].items()}
            entry['actual_control_panels']=sorted(panels)
        proof[label]=entry
    aliases=compare_current_layout(capture,truth)
    raw_a,raw_b=(proof[k] for k in CORE)
    require(raw_a['wall_source_rows']==sorted(aliases[i] for i in raw_b['wall_source_rows'])
            and raw_a['same_areas_geometric_order']==raw_b['same_areas_geometric_order']
            and [raw_a['original_row_order']['comparisons'],raw_b['original_row_order']['comparisons']]==[511,653]
            and [raw_a['original_row_order']['strict_separations'],raw_b['original_row_order']['strict_separations']]==[360,462],
            'reopened_fixture_order_pair_no_longer_the_independent_geometry')
    return proof


def describe_geometry(proof):
    for key in (*CORE,'k5'):
        proof[key]['sections']=section_report(proof[key]['sections'])
        proof[key].pop('cells')
        proof[key].pop('sorted_cells')
    return proof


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
    if arm=='B' and label in CORE and not any(older.values()):
        require(choice in families[-1] and votes[choice]>0 and isinstance(selected,dict)
                and p['reason']=='side_channel_probe_ahead',
                'required_second_eye_not_selected_by_bounded_side_channel/'+label)
    if label in ('k5','SEALED') or arm=='A' and label=='s3_REVERSED':
        require(choice=='NORMAL' and not any(votes.values()),
                'negative_or_known_old_failure_got_unexpected_sparse_evidence/'+label)
    if arm=='B' and label=='k5':
        require(side and any(x['kernel_state']=='empty_proved' and x['state']=='no_open_block'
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
    if not warm and not no_image:
        validate_side_accounting(arm,prefix,probe,independent)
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
            if arm=='A' and prefix=='s3':
                require(first==2 and checked[1]['winning_source_pixels']==43910,'A_original_not_actual_43910')
            if arm=='A' and first is None:
                require(status=='unknown' and checked[1]['winning_source_pixels']==0
                        and checked[1]['inclination_from_face_normal_deg']<1e-9,'baseline_zero_did_not_fallback_normal')
            else:
                require(not (arm=='A' and prefix=='s3_REVERSED') and status=='complete' and first==2,
                        'expected_qualified_second_image_not_found_or_old_h3_unexpectedly_clear')
                actual,view,projection=old.verify_pose(frame)
                if probe['chosen_candidate'].startswith('SIDE_CHANNEL_'):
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
        if label not in CORE and lhs['first_valid_frame']==2:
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
        ordered_comparison=compare_candidate_pair(b,read(root/'slots/B/initial_capture.json'),truth)
        deadline,legacy,work=verify_offline_controls(root,cfg,b['runtime_source_sha256'])
        result={'passed':True,'arms':{'A':a,'B':b},'cross_arm':contrast,'permutation_comparison':ordered_comparison,
                'candidate_open_sides':sum(b['cases'][key]['first_valid_frame']==2 for key in CORE),
                'declared_open_sides':len(CORE),'formal_Blender':2,'model_calls':0,
                'offline_thick_and_thin_legacy':legacy,'deadline':deadline,'work_limit':work}
    result.update(fixture=fixture,archived_source=source_receipt,audit_script=pin(__file__),
                  previous_exact_frame_verifiers=[pin(PREVIOUS),pin(side_grade.PREVIOUS),pin(prior.PREVIOUS),pin(thick.__file__),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)])
    return result


def calibrate(root):
    archived,old_report=archived_known(root)
    native=read(root/'preflight/fixture/CURRENT_SOURCE.json')
    truth=read(root/'preflight/fixture/TRUTH.json')
    home=root/'preflight/wall_calibration'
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
    for label,count in ((k,43910) for k in CORE):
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
    alignment=aligned_current_targets(*native_frames,tuple(evidence[k] for k in CORE),indexes)
    require(alignment['target_masks_equal'] and alignment['target_color_equal_on_intersection']
            and not alignment['whole_depth_bitwise_equal']
            and alignment['max_target_depth_residual_after_eye_shift_m']<ATOL,
            'independent_calibration_not_rebased_original_ray')
    describe_geometry(fixture)
    return {'passed':True,'calibration_only':True,'formal_Blender':0,'models':0,'new_rasters':0,
            'archived_s3_original_and_reverse':old_report,'current_actual_fixture':fixture,
            'current_calibration_source':pin(home/'CAPTURE.json'),'current_calibration_receipt':receipt,
            'current_calibration_frames':evidence,'current_translation_and_raster_alignment':alignment,'audit_script':pin(__file__),
            'previous_exact_frame_verifiers':[pin(PREVIOUS),pin(side_grade.PREVIOUS),pin(prior.PREVIOUS),pin(thick.__file__),pin(thin.__file__),pin(slit.__file__),pin(old.__file__)]}




def verify_offline_controls(root, cfg, source_sha):
    def registered(rel):
        receipt=pin(root/'preflight'/rel/'RESULT.json')
        require(any(x==receipt for x in cfg['inputs']),'required_actual_offline_receipt_not_frozen/'+rel)
        return receipt,read(receipt['path'])

    deadline_pin=cfg['deadline_control']
    require(pin(deadline_pin['path'])==deadline_pin,'deadline_receipt_changed')
    deadline=read(deadline_pin['path'])
    require(deadline['passed'] and deadline['zero_blender'] and deadline['zero_models']
            and deadline['identity']==source_sha and deadline['real_process_exit']==0
            and deadline['frames_by_id']=={'expires_after_scene':['SCENE'],'recovered':['FOCUS'],'same_request':[]}
            and deadline['expiry']['budget_stage']=='focus_side_channel_box_checks',
            'old_deadline_or_wrong_new_stage_not_actual')
    legacy,retained=registered('prior_controls')
    require(retained['passed'] and retained['formal_Blender']==retained['models']==0
            and retained['closed_process_exit']==0 and retained['raster_count']==22
            and retained['runtime_source_sha256']==source_sha,
            'legacy_11_cases_not_from_same_closed_installed_runtime')
    counts={'k3':26688,'SIDE_ARM':49718,'j3':70192,'h3':29654,'SHIFTED_NARROW':27547,
            'w1':50926,'SHIFTED':59088,'u1':88544,'u2':55834,'v1':51730,'v2':32101}
    require(set(retained['controls'])==set(counts),'legacy_fixture_set_changed')
    for name,expected in counts.items():
        row=retained['controls'][name]
        require(row['candidate_source']==source_sha and row['raster_count']==2
                and row['true_pixels'] in (expected,[0,expected]),
                'legacy_case_wrong_or_wrong_amount_of_actual_work/'+name)
        if name in ('k3','SIDE_ARM'):
            ray=row['complete_current_side_ray']
            require(row['same_first_frame_pixels_and_arrays']
                    and ray['actual_sections_crossed']==3 and ray['displayed_triangle_tests']>0,
                    'old_side_new_pose_not_proved_against_current_source/'+name)
        else:
            require(row['PNG_and_owner_source_depth_arrays_equal'],'old_prior_frame_arrays_changed/'+name)
    cap_pin,caps=registered('work_limit_control')
    require(caps['passed'] and caps['identity']==source_sha and caps['zero_blender'] and caps['zero_models']
            and caps['real_process_exits']==[0,0,0,0] and caps['temporary_injected_limit']==1
            and caps['frames_by_id']=={k:{'test':['SCENE','FOCUS'],'warm':[]}
                                     for k in ('exact','boxes','vertices','recovered')}
            and caps['recovered']['status']=='complete' and caps['recovered']['sample_pixels']>=THRESHOLD,
            'three_actual_caps_or_identical_recovery_not_properly_preserved')
    for name,error,counter in (('exact','cell_check_limit','cell_triangle_checks'),
                               ('boxes','box_check_limit','box_checks'),
                               ('vertices','box_vertex_limit','box_vertices_scanned')):
        row=caps['capped'][name]
        require(row['side_state']==error and row['identity']==source_sha and row['status']=='unknown'
                and row['selection']=='NORMAL' and row['sample_pixels']==0
                and row['side_details']['probe_views']==row['side_details']['proposed_directions']==0
                and row['side_details'][counter]<=1,
                'failed_to_enforce_named_actual_boundary/'+name)
    perm_pin,permuted=registered('permutation_preflight')
    require(permuted['passed'] and permuted['runtime_source_sha256']==source_sha
            and permuted['formal_Blender']==permuted['models']==0 and permuted['raster_count']==6
            and set(permuted['cases'])=={'original','reversed','independent'},
            'independent_permutation_same_install_missing_or_wrong_scope')
    for name,row in permuted['cases'].items():
        require(row['checks']==[554,262,292] and row['pixels']==43046
                and row['ray_sections']>=3 and row['actual_rasters']==2 and row['worker_exit']==0,
                'true_installed_third_permutation_scalar_or_ray_disagrees/'+name)
    return deadline,legacy,{'caps':cap_pin,'work_limit':caps,'same_installed_extra_permutation':perm_pin}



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

