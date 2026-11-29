"""Independent topology, orientation and coverage checks for current planar source rows."""

from collections import defaultdict
from fractions import Fraction as F


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def delta(a,b):
    return tuple(x-y for x,y in zip(a,b,strict=True))


def dot(a,b):
    return sum(x*y for x,y in zip(a,b,strict=True))


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def turn(a,b,c):
    e,d=delta(b,a),delta(c,a)
    return e[0]*d[1]-e[1]*d[0]


def signed_area(poly):
    return sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(poly,(*poly[1:],poly[0]),strict=True)) if poly else F(0)


def front(poly):
    a=signed_area(poly)
    return list(poly) if a>0 else list(reversed(poly))


def cycle_key(points):
    vertices=tuple(points)
    at=min(range(len(vertices)),key=vertices.__getitem__)
    return vertices[at:]+vertices[:at]


def flatten_axis(point,axis):
    return tuple(value for k,value in enumerate(point) if axis!=k)


def strictly_separate(a,b):
    return any(all(turn(u,v,p)<0 for p in other)
               for polygon,other in ((a,b),(b,a))
               for u,v in zip(polygon,(*polygon[1:],polygon[0]),strict=True))


def planar_sheet(mesh, source_rows):
    """Cancel directed half-edges; all returned rings use current, real source vertices."""
    vertices=[tuple(map(F,p)) for p in mesh['vertices']]
    require(source_rows and sorted(set(source_rows))==list(source_rows)
            and all(type(i) is int and 0<=i<len(mesh['faces']) for i in source_rows),
            'original_group_source_indices_nonunique_not_current_or_unordered')
    triangles=[tuple(vertices[v] for v in mesh['faces'][i]) for i in source_rows]
    a,b,c=triangles[0]
    n=cross(delta(b,a),delta(c,a))
    require(any(n),'chosen_original_source_sheet_starts_degenerate')
    axis=max(range(3),key=lambda k:abs(n[k]))
    use=lambda p:flatten_axis(p,axis)
    flat=[tuple(map(use,tri)) for tri in triangles]
    forward=1 if signed_area(flat[0])>0 else -1
    edge=defaultdict(list)
    for i,(tri,uv) in enumerate(zip(triangles,flat,strict=True)):
        require(all(dot(n,delta(p,a))==0 for p in tri) and forward*signed_area(uv)>0,
                'mixed_near_coplanar_fold_reversed_or_degenerate_sources_were_combined')
        for u,v in zip(tri,(*tri[1:],tri[0]),strict=True):
            edge[tuple(sorted((u,v)))].append((i,u,v))
    neighbors=defaultdict(set)
    exits={}
    for variants in edge.values():
        if len(variants)==2:
            (i,a0,b0),(j,a1,b1)=variants
            require(i!=j and (a0,b0)==(b1,a1),'claimed_tessellation_overlaps_or_has_uncancelled_interior_direction')
            neighbors[i].add(j)
            neighbors[j].add(i)
        else:
            require(len(variants)==1,'original_source_boundary_is_nonmanifold')
            _,u,v=variants[0]
            require(u not in exits,'repeated_actual_boundary_vertex_splits_manifold')
            exits[u]=v
    checked={0}
    pending=[0]
    while pending:
        for j in neighbors[pending.pop()]-checked:
            checked.add(j)
            pending.append(j)
    require(len(checked)==len(triangles),'unconnected_equal_plane_islands_were_claimed_as_one_occluder_component')
    require(set(exits)==set(exits.values()),'actual_original_contour_is_open_or_touches_itself')
    unseen=set(exits)
    loops=[]
    edge_counts=[]
    while unseen:
        first=min(unseen)
        points=[]
        current=first
        while current in unseen:
            unseen.remove(current)
            points.append(current)
            current=exits[current]
        require(current==first and len(points)>=3,'non_closed_actual_original_planar_polygon')
        simplified=[p for i,p in enumerate(points) if turn(use(points[i-1]),use(p),use(points[(i+1)%len(points)]))]
        require(len(simplified)>=3,'original_boundary_only_contains_collinear_vertices')
        loops.append(simplified)
        edge_counts.append(len(points))
    outer=[i for i,p in enumerate(loops) if forward*signed_area(list(map(use,p)))>0]
    require(len(outer)==1,'original_ordered_patch_does_not_have_one_outer_boundary')
    primary=loops[outer[0]]
    holes=[loop for i,loop in enumerate(loops) if i!=outer[0]]
    rings=[front(list(map(use,ring))) for ring in (primary,*holes)]
    for ring in rings:
        require(all(turn(ring[i-1],ring[i],ring[(i+1)%len(ring)])>0 for i in range(len(ring))),
                'nominal_original_projective_boundary_is_not_strictly_convex')
    for k,hole in enumerate(rings[1:],1):
        require(all(turn(u,v,point)>0 for u,v in zip(rings[0],(*rings[0][1:],rings[0][0]),strict=True) for point in hole)
                and all(strictly_separate(hole,other) for other in rings[1:k]),
                'claimed_inner_rings_leak_across_outer_source_boundary_or_overlap')
    area=signed_area(rings[0])-sum(signed_area(h) for h in rings[1:])
    require(area>0 and sum(forward*signed_area(q) for q in flat)==area,
            'ordered_original_tessellation_does_not_cover_the_exact_outer_minus_holes_region')
    return {'normal':n,'offset':dot(n,a),'drop_axis':axis,'forward':forward,'outer':primary,'holes':holes,
            'double_area':area,'triangles':len(triangles),'actual_boundary_count':len(exits),
            'per_loop_original_edges':{invariant_cycle(p):n for p,n in zip(loops,edge_counts,strict=True)}}


def invariant_cycle(points):
    return min(cycle_key(tuple(points)),cycle_key(tuple(reversed(points))))


def verify_loops(claims,original,loop_limit,corner_limit):
    require(1<=len(claims)<=loop_limit and sum(len(c['corners_world_exact']) for c in claims)<=corner_limit
            and sum(c['original_edges'] for c in claims)==original['actual_boundary_count'],
            'compressed_contour_not_bounded_or_lacks_actual_directed_original_boundary_rows')
    reported=defaultdict(set)
    for c in claims:
        points=[tuple(map(F,x)) for x in c['corners_world_exact']]
        require(points and c['role'] in ('outer','hole')
                and original['per_loop_original_edges'].get(invariant_cycle(points))==c['original_edges'],
                'virtual_cut_proposed_as_real_contour_or_missing_unknown_boundary_kind')
        reported[c['role']].add(invariant_cycle(points))
    require(reported['outer']=={invariant_cycle(original['outer'])}
            and reported['hole']=={invariant_cycle(c) for c in original['holes']}
            and len(claims)==1+len(original['holes']),
            'compressed_private_contours_close_a_true_hole_or_move_original_boundary_source_vertices')


def current_flat_component(mesh,rows,start):
    exact=[tuple(map(F,p)) for p in mesh['vertices']]
    first=[exact[i] for i in mesh['faces'][start]]
    a,b,c=first
    n=cross(delta(b,a),delta(c,a))
    adjacent=defaultdict(set)
    row_to_keys={}
    for row in rows:
        f=tuple(exact[i] for i in mesh['faces'][row])
        oriented=cross(delta(f[1],f[0]),delta(f[2],f[0]))
        if dot(oriented,n)>0 and all(dot(n,delta(v,a))==0 for v in f):
            keys=[tuple(sorted((u,v))) for u,v in zip(f,(*f[1:],f[0]),strict=True)]
            row_to_keys[row]=keys
            for k in keys:
                adjacent[k].add(row)
    require(start in row_to_keys,'tessellation_refusal_points_to_no_current_plane_source_component')
    observed={start}
    pending=[start]
    while pending:
        for edge in row_to_keys[pending.pop()]:
            for row in adjacent[edge]-observed:
                observed.add(row)
                pending.append(row)
    return sorted(observed)


def true_scope(stage,capture,thin):
    display=thin.side_map(capture)
    initial={(i,j) for i,m in enumerate(capture['meshes']) if display[m['object_id']] for j in range(len(m['faces']))}
    original=stage.get('geometry_scope')
    if not original:
        return initial
    for item in original['objects']:
        uid=item['object_index']
        if item['aabb_plane_index'] is not None:
            initial.difference_update((uid,j) for j in range(item['input_faces']))
        else:
            initial.difference_update((uid,j) for start,stop,_ in item['rejected_runs'] for j in range(start,stop))
    require(len(initial)==original['retained_faces'],'analytic_compression_uses_different_original_filtered_scope')
    return initial


def verify_compression(stage,capture,source,thin):
    part=stage['tessellation']
    allowed=true_scope(stage,capture,thin)
    n=len(allowed)
    require(part['schema']=='exact-planar-contours-v1' and part['state'] in ('equivalent_contours','no_equivalent_contour',
            'tessellation_face_limit','tessellation_component_limit','coordinate_limit')
            and part['retained_faces_before']==part['angular_faces_before']==n and n>=512
            and 0<=part['source_faces_checked']<=part['source_face_limit']==2048
            and 0<=part['components_checked']<=part['component_limit']==16
            and part['minimum_component_faces']==128 and part['loop_limit']==4
            and part['corner_limit']==24 and part['piece_limit']==32,
            'new_compression_retained_source_geometry_proof_scope_or_work_caps_not_original')
    seen=set()
    patches=[]
    expected_analytic=set()
    for index,row in enumerate(part['patches']):
        oid=row['object_index']
        require(type(oid) is int and 0<=oid<len(capture['meshes']), 'tessellated_patch_belongs_to_nonexistent_original_object')
        source_ids=row['source_triangle_indices']
        ids={(oid,j) for j in source_ids}
        require(len(ids)==len(source_ids)>=128 and ids<=allowed and ids.isdisjoint(seen),
                'tessellation_proof_imported_hidden_or_coarse_pruned_overlapping_original_source_geometry')
        require((source['winning_current_object_index'],source['source_triangle_index']) not in ids,
                'actual_target_measurement_triangle_substituted_by_private_analytic_contour')
        seen.update(ids)
        canonical=planar_sheet(capture['meshes'][oid],source_ids)
        pivot=row['projection_drop_axis']
        w=tuple(map(F,row['plane_world_exact']))
        offset=F(row['plane_offset_exact'])
        scale=w[pivot]/canonical['normal'][pivot]
        require(pivot==canonical['drop_axis'] and w[pivot]==1 and
                w==tuple(scale*x for x in canonical['normal']) and offset==scale*canonical['offset'],
                'analytic_plane_claim_does_not_equal_actual_current_source_support_exactly')
        verify_loops(row['contour_loops'],canonical,part['loop_limit'],part['corner_limit'])
        require(F(row['covered_projected_area_exact'])*2==canonical['double_area'],
                'compressed_private_contour_area_does_not_equal_the_actual_original_plane_region')
        count=row['analytic_triangle_count']
        require(type(count) is int and 0<count<=32 and count<len(ids),
                'analytical_primitive_rows_do_not_form_bounded_strict_compression')
        expected_analytic.update((oid,index,i) for i in range(count))
        patches.append({'original_owner':oid,'source_rows':len(ids),'holes_kept':len(canonical['holes']),
                        'certified_original_boundary_edges':canonical['actual_boundary_count'],'analytic_faces':count,
                        'exact_projected_area':str(canonical['double_area']/2)})
    analytic=part['analytic_rows']
    counted={(i,j,k) for i,j,k,_ in analytic}
    direct={(i,j) for i,j,_ in stage['source_rows']}
    states={'behind_anchor','anchor_plane','outside_chart','angular_shadow'}
    require(len(counted)==len(analytic) and counted<=expected_analytic and all(r[-1] in states for r in analytic)
            and direct<=allowed-seen and len(direct)==len(stage['source_rows'])
            and part['covered_source_faces']==len(seen) and part['analytic_faces']==len(expected_analytic)
            and part['angular_faces_after']==n-len(seen)+len(expected_analytic)
            and stage['faces_scanned']==len(direct)+len(counted)<=stage['face_limit']==512
            and stage['cell_checks']<=stage['cell_check_limit']==4096,
            'ordinary_source_and_synthetic_angular_operands_confused_with_actual_detailed_bounded_cost')
    if stage['candidates']:
        require(direct==allowed-seen and counted==expected_analytic,
                'real_candidate_used_ambiguous_analytic_operand_or_unsurveyed_original_blocking_geometry')
    refused=[]
    for attempt in part['refusals']:
        oid,row=attempt['object_index'],attempt['first_source_row']
        require((oid,row) in allowed and (oid,row) not in seen,'claimed_rubric_refusal_not_an_original_remaining_face')
        observed={**attempt}
        if attempt['state']=='nonconvex_contour':
            mesh=capture['meshes'][oid]
            component=current_flat_component(mesh,[r for i,r in allowed if i==oid],row)
            try:
                planar_sheet(mesh,component)
            except ValueError as error:
                require(str(error)=='nominal_original_projective_boundary_is_not_strictly_convex',
                        'reported_contour_refusal_was_not_a_real_nonconvex_remaining_topology')
            else:
                raise ValueError('claimed_nonconvex_refusal_on_a_current_strict_convex_supported_component')
            observed.update(independently_proven_nonconvex=True,component_source_rows=len(component))
        refused.append(observed)
    return {'phase':part['state'],'original_complete_retained':n,'actual_detailed_original_rows':len(direct),
            'actual_analytic_rows_private':len(counted),'potential_angular_rows':part['angular_faces_after'],
            'source_rows_checked':part['source_faces_checked'],'exact_planar_patches':patches,
            'original_refusal_proofs':refused,
            'all_actual_source_holes_unchanged':True,'analytic_rows_never_real_source_ownership':True}
