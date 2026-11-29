"""Independent geometry checks for the private proposal scan and original rasters."""

from collections import Counter
from fractions import Fraction
from itertools import accumulate

import numpy as np


FACE_LIMIT = 4096
GUARD_BITS = 40


def require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def point(values):
    require(type(values) in (tuple, list) and len(values) == 3, 'invalid_world_point')
    result = []
    for item in values:
        require(type(item) in (int, float, str, Fraction), 'invalid_world_coordinate')
        result.append(Fraction(item))
    return tuple(result)


def dot(a, b):
    return sum(x*y for x, y in zip(a, b, strict=True))


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b, strict=True))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def ordered_mesh(capture, label):
    found = [(i, m) for i, m in enumerate(capture['meshes']) if m['name'] == label]
    require(len(found) == 1, f'nonunique_current_source_object/{label}')
    return found[0]


def ordered_triangle(mesh, row):
    return tuple(point(mesh['vertices'][i]) for i in mesh['faces'][row])


def exact_support(vertices, normal):
    """The extremizing corner of the actual complete current world bounds."""
    xyz = list(map(point, vertices))
    ranges = [(min(col), max(col)) for col in zip(*xyz, strict=True)]
    corner = tuple(bounds[normal[i] >= 0] for i, bounds in enumerate(ranges))
    max_coordinate = max(map(abs, (c for axis in ranges for c in axis)))
    return dot(corner, normal), max_coordinate


def admitted_rows(meshes, display, target, reference, triangle, normal, anchor):
    lower = min(dot(vertex, normal) for vertex in (*triangle, anchor))
    target_scale = max(Fraction(1), *(abs(x) for v in (*triangle, anchor) for x in v))
    scale_factor = sum(map(abs, normal))/2**GUARD_BITS
    expected = []
    full_count = kept_count = 0
    for i, mesh in enumerate(meshes):
        row = {'object_index': i, 'face_count': len(mesh['faces'])}
        visible = display[mesh['object_id']]
        full_count += row['face_count'] if visible else 0
        if not visible:
            row['state'] = 'hidden'
        elif i == target:
            row['state'] = 'task_target'
        elif i == reference:
            row['state'] = 'task_reference'
        elif not mesh['vertices'] or not mesh['faces']:
            row['state'] = 'uncertain'
        else:
            upper, coordinate_scale = exact_support(mesh['vertices'], normal)
            guard = max(target_scale, coordinate_scale)*scale_factor
            row.update(upper_projection_exact=str(upper), roundoff_guard_exact=str(guard),
                       state='strictly_behind' if upper+guard < lower else 'retained')
        if visible and row['state']!='strictly_behind':
            kept_count += row['face_count']
        expected.append(row)
    return lower, expected, full_count, kept_count


def valid_proposal_rows(stages, permitted, meshes):
    selection = stages.get('focus_view_direction_selection', {})
    groups = ('aperture', 'thick_aperture', 'channel_throat', 'side_channel', 'rectangular_channel')
    outcome = {}
    for name in groups:
        stage = selection.get(name, {})
        paths = stage.get('paths', [])
        candidates = list(stage.get('candidates', {}).values())
        objects = set()
        for row in (*paths, *candidates):
            if 'object_index' not in row:
                continue
            oid = row['object_index']
            require(type(oid) is int and oid in permitted, f'proposal_used_an_excluded_source_object/{name}')
            objects.add(oid)
            wall = row.get('wall_source_triangle_indices', [])
            require(all(type(i) is int and 0 <= i < len(meshes[oid]['faces']) for i in wall)
                    and len(wall) == len(set(wall)), f'proposal_source_rows_not_current_ordered_mesh/{name}')
            for key in ('near_vertex_indices', 'far_vertex_indices', 'boundary_vertex_indices'):
                if key in row:
                    require(all(type(i) is int and 0 <= i < len(meshes[oid]['vertices']) for i in row[key]),
                            f'proposal_boundary_not_current_source_geometry/{name}/{key}')
        if stage:
            outcome[name] = {'state': stage['state'], 'source_object_indices': sorted(objects),
                             'actual_paths': len(paths), 'actual_directions': len(candidates)}
            if 'scanned_faces' in stage:
                outcome[name]['scanned_faces'] = stage['scanned_faces']
    return outcome


def frame_scene_arrays(frame, capture, display):
    meshes = capture['meshes']
    offsets = np.asarray(list(accumulate((len(m['faces']) for m in meshes), initial=0)))
    expected_vis = np.asarray([display[m['object_id']] for m in meshes])
    archive = frame['NPZ']['path']
    with np.load(archive, allow_pickle=False) as a:
        owners = a['owners']
        sources = a['triangle_ids']
        depth = a['depth']
        present = owners >= 0
        require(owners.shape == sources.shape == depth.shape and depth.dtype == np.float64
                and np.array_equal(a['face_patch_offsets'], offsets)
                and owners.min() >= -1 and np.array_equal(present, sources >= 0)
                and (present.any() or owners.size > 0), 'full_scene_source_arrays_or_face_offsets_changed')
        # The original producer publishes complete-scope arrays even when none of
        # the offscreen objects occupy a pixel in the two task cameras.
        i, j = owners[present], sources[present]
        require((i < len(meshes)).all() and expected_vis[i].all()
                and (offsets[i] <= j).all() and (j < offsets[i+1]).all()
                and np.isfinite(depth[present]).all() and (depth[present] > 0).all(),
                'first_depth_owner_or_actual_ordered_source_outside_complete_display')
        counts = Counter(map(int, i))
    return {'full_meshes': len(meshes), 'full_ordered_faces': int(offsets[-1]),
            'displayed_faces': sum(len(m['faces']) for m,v in zip(meshes, expected_vis, strict=True) if v),
            'visible_pixel_counts': {str(i): counts[i] for i in sorted(counts)}}


def require_panel(mesh, extents, start_vertex, start_face):
    z,x0,x1,y0,y1=extents
    expected = [[x0,y0,z],[x1,y0,z],[x1,y1,z],[x0,y1,z]]
    require(mesh['vertices'][start_vertex:]==expected
            and mesh['faces'][start_face:]==[[start_vertex+i for i in s] for s in ((0,1,2),(0,2,3))],
            'authored_panel_not_actual_reopened_exact_ordered_world_source/'+mesh['name'])


def verify_refinement(original, current, steps, binary32):
    require(len(original['faces'])==48 and len(current['faces'])==48*steps**2,
            'dense_variant_not_actual_original_parent_triangle_partition')
    vertices = list(map(point, current['vertices']))
    for parent in range(len(original['faces'])):
        a,b,c=ordered_triangle(original,parent)
        cloud={tuple(Fraction(binary32(float((a[k]*(steps-i-j)+b[k]*i+c[k]*j)/steps))) for k in range(3))
               for i in range(steps+1) for j in range(steps+1-i)}
        indexed=current['faces'][parent*steps**2:(parent+1)*steps**2]
        used={vertices[j] for row in indexed for j in row}
        require(used==cloud and len({tuple(sorted(row)) for row in indexed})==steps**2,
                'dense_variant_contains_out_of_parent_or_missing_source_vertices')
        direction=cross(sub(b,a),sub(c,a))
        double_area=Fraction()
        axis=max(range(3),key=lambda i:abs(direction[i]))
        require(direction[axis], 'dense_source_original_face_was_degenerate')
        for row in indexed:
            x,y,z=(vertices[j] for j in row)
            unit=cross(sub(y,x),sub(z,x))
            require(dot(unit,direction)>0 and
                    abs(unit[axis]/direction[axis]-Fraction(1,steps**2))<=Fraction(1,100000),
                    'actual_dense_child_reversed_or_changed_original_parent_geometry')
            double_area+=unit[axis]
        require(abs(double_area/direction[axis]-1)<=Fraction(1,10000),
                'actual_dense_parent_projected_area_not_retained')


def verify_scope(proof, producer, capture, display, source, body, *, expected):
    meshes=capture['meshes']
    visible={i for i,m in enumerate(meshes) if display[m['object_id']]}
    full=sum(len(meshes[i]['faces']) for i in visible)
    work=producer['work']
    stages=producer['stages']
    sparse=stages.get('focus_view_direction_selection',{})
    require(not sparse or sparse['displayed_face_count']==full,
            'proposal_stage_replaced_full_displayed_scene_face_denominator')
    require((proof is not None)==expected,
            'proposal_scope_missing_or_created_outside_original_dense_view_trigger')
    if proof is None:
        require(not any(work.get(k,0) for k in ('focus_proposal_scope_input_faces','focus_proposal_scope_eligible_faces')),
                'absent_proposal_acknowledgment_has_positive_processing_work')
        return {'displayed_faces':full,'retained_faces':full,'geometry_scan_changed':False,
                'actual_proposal_groups':valid_proposal_rows(stages,visible,meshes)}
    oid,rid=source['oid'],source['reference_oid']
    focus=body['facts']['focus']
    source_row=focus['region_ref']['source_triangle_indices']
    bound=producer['binding']
    binding={k:bound[k] for k in ('document_epoch','capture_state','scene_revision','display_identity')}
    binding.update(ordered_geometry_sha256=focus['region_ref']['ordered_geometry_sha256'],
                   region_id=focus['region_ref']['region_id'])
    require(proof['schema']=='directed-focus-forward-proposal-geometry-v1'
            and proof['binding']==binding and proof['target_object_index']==oid and proof['reference_object_index']==rid
            and source_row==proof['source_triangle_indices']==[0]
            and proof['face_limit']==FACE_LIMIT and proof['roundoff_guard_bits']==GUARD_BITS
            and sparse['started_ns']<=proof['started_ns']<=proof['closed_ns']<=sparse['closed_ns']
            and proof['closed_ns']-proof['started_ns']==proof['elapsed_ns'],
            'proposal_scope_has_wrong_capture_display_roi_ordered_digest_target_or_source_rows')
    normal=point(focus['front_normal_world'])
    triangle=ordered_triangle(meshes[oid],0)
    winding=cross(sub(triangle[1],triangle[0]),sub(triangle[2],triangle[0]))
    n=np.asarray(normal,dtype=np.float64)
    require(abs(np.dot(n,n)-1)<2e-15 and dot(winding,normal)>0
            and np.allclose(np.asarray(cross(normal,winding),dtype=np.float64),0,atol=2e-15,rtol=0),
            'proposal_scope_normal_not_current_selected_winding')
    nominal=(np.asarray(triangle,dtype=np.float64)/len(triangle)).sum(axis=0)
    anchor=point(nominal.tolist())
    lower,rows,full_expected,kept=admitted_rows(meshes,display,oid,rid,triangle,normal,anchor)
    removed=[r['object_index'] for r in rows if r['state']=='strictly_behind']
    retained=visible-set(removed)
    require(point(proof['normal_world_exact'])==normal and point(proof['nominal_anchor_world_m_exact'])==anchor
            and Fraction(proof['target_lower_projection_exact'])==lower
            and proof['objects']==rows
            and full==full_expected==proof['displayed_face_count']==work['focus_proposal_scope_input_faces']
            and full>FACE_LIMIT and kept==proof['proposal_face_count']==work['focus_proposal_scope_eligible_faces']
            and proof['state']==('filtered' if removed else 'no_strictly_behind_objects'),
            'actual_proposal_scope_did_not_equal_complete_current_strictly_behind_proof')
    groups=valid_proposal_rows(stages,retained,meshes)
    for tag in ('aperture','thick_aperture'):
        if tag in groups:
            require(0<=groups[tag].get('scanned_faces',0)<=min(kept,FACE_LIMIT),
                    'expensive_proposal_scan_exceeded_original_guard_or_eligible_domain')
            if kept>FACE_LIMIT:
                rejected='geometry_limit' if tag=='aperture' else 'not_attempted'
                require(groups[tag]['state']==rejected and groups[tag]['scanned_faces']==0
                        and groups[tag]['actual_directions']==0,
                        'actual_over_limit_scope_dispatched_unbounded_candidate_scan')
    return {'displayed_faces':full,'retained_faces':kept,'geometry_scan_changed':bool(removed),
            'actual_proposal_groups':groups,'removed_source_objects':removed,'retained_source_objects':sorted(retained),
            'exact_proof_binding':binding,'exact_target_minimum_support':str(lower),'actual_verified_proof':proof}
