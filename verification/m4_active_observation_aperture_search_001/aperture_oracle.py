"""Check whole-source contour proof and exact remaining angular operand ownership."""

from collections import defaultdict
from fractions import Fraction as F


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def original_components(mesh):
    """Reconstruct edge connectivity on the complete evaluated current owner once."""
    p=[tuple(map(F,xyz)) for xyz in mesh['vertices']]
    edges=defaultdict(list)
    incident=[]
    for row,ids in enumerate(mesh['faces']):
        tri=[p[i] for i in ids]
        e=[tuple(sorted((u,v))) for u,v in zip(tri,(*tri[1:],tri[0]),strict=True) if u!=v]
        incident.append(e)
        for key in e:
            edges[key].append(row)
    needs=set(range(len(incident)))
    visited_edges=set()
    components={}
    distinct=0
    while needs:
        seed=needs.pop()
        walk=[seed]
        connected=[seed]
        while walk:
            for joint in incident[walk.pop()]:
                if joint in visited_edges:
                    continue
                visited_edges.add(joint)
                for row in edges[joint]:
                    if row in needs:
                        needs.remove(row)
                        walk.append(row)
                        connected.append(row)
        group=tuple(sorted(connected))
        for row in group:
            components[row]=group
        distinct+=1
    return distinct,components


def contour_patch(capture,check,scope,source,topo):
    oid=check['object_index']
    actual=capture['meshes'][oid]
    rows=check['source_triangle_indices']
    original={(oid,i) for i in rows}
    survivor={(oid,i) for i in check.get('retired_source_triangle_indices',rows)}
    require(rows==sorted(set(rows)) and 128<=len(rows)<=2048 and survivor==original&scope
            and (source['winning_current_object_index'],source['source_triangle_index']) not in original,
            'focus_target_surface_or_wrong_retained_original_rows_replaced_by_analytic_operand')
    certificate=topo.planar_sheet(actual,rows)
    plane=tuple(map(F,check['plane_world_exact']))
    offset=F(check['plane_offset_exact'])
    k=check['projection_drop_axis']
    require(k==certificate['drop_axis'] and plane[k]==1,
            'original_tessellation_claim_gives_an_unrelated_world_plane_or_projection')
    ratio=plane[k]/certificate['normal'][k]
    require(tuple(n*ratio for n in certificate['normal'])==plane
            and certificate['offset']*ratio==offset
            and F(check['covered_projected_area_exact'])*2==certificate['double_area'],
            'original_current_face_plane_and_physical_area_not_the_reported_aperture_boundary')
    topo.verify_loops(check['contour_loops'],certificate,4,24)
    return {'object_index':oid,'full_certified_original_rows':len(original),'retired_current_rows':len(survivor),
            'preserved_outside_chart_rows_only_used_as_boundary_proof':len(original-survivor),
            'physical_holes':len(certificate['holes']),'original_directed_boundary_edges':certificate['actual_boundary_count'],
            'private_operand_rows':check['analytic_triangle_count'],'exact_physical_projected_area':str(certificate['double_area']/2),
            'original':original,'retired':survivor}


def verify(stage,capture,source,thin,topo):
    info=stage['tessellation']
    index=info['original_contour_scope']
    kept=topo.true_scope(stage,capture,thin)
    visible=thin.side_map(capture)
    candidate_owner={i for i,j in kept if len(capture['meshes'][i]['faces'])>=128}
    require(info['schema']=='exact-planar-contours-v1'
            and index['schema']=='original-contour-source-scope-v1'
            and index['state'] in ('indexed','contour_index_face_limit','no_component_within_reserve')
            and info['source_face_limit']==2048 and info['component_limit']==16
            and info['minimum_component_faces']==128 and info['loop_limit']==4 and info['corner_limit']==24
            and info['piece_limit']==32 and info['retained_faces_before']==info['angular_faces_before']==len(kept)>=512
            and 0<=index['faces_indexed']<=index['index_face_limit']==8192
            and index['edge_visits']==3*index['faces_indexed'] and candidate_owner
            and stage['started_ns']<=info['started_ns']<=index['started_ns']<=index['closed_ns']<=info['closed_ns']<=stage['closed_ns']
            and index['elapsed_ns']==index['closed_ns']-index['started_ns'],
            'new_original_index_replaces_old_budget_or_was_not_bounded_same_scene_before_angular_check')
    assembled={}
    for owner in index['objects']:
        bench=owner['object_index']
        require(bench in candidate_owner and bench not in assembled and visible[capture['meshes'][bench]['object_id']],
                'original_contour_index_counted_hidden_foreign_or_repeated_same_display_mesh')
        m=capture['meshes'][bench]
        number,components=original_components(m)
        require(owner['faces_indexed']==len(m['faces']) and number==owner['original_component_count'],
                'opaque_whole_owner_index_omitted_current_exact_original_connected_boundary_components')
        assembled[bench]=components
    require(index['faces_indexed']==sum(o['faces_indexed'] for o in index['objects'])
            and 0<=len(index['selected_components'])<=index['components_considered']
            <=sum(o['original_component_count'] for o in index['objects']),
            'index_cost_contains_a_repeated_or_unbound_original_source_mesh_scan')
    covered_selection={}
    all_selected=set()
    choices=[]
    for item in index['selected_components']:
        oid=item['object_index']
        rows=tuple(item['source_triangle_indices'])
        complete=assembled[oid][rows[0]]
        local=tuple(j for j in complete if (oid,j) in kept)
        require(rows in (complete,local) and rows==(complete if item['mode']=='original_component' else local)
                and item['mode'] in ('original_component','retained_partial')
                and item['original_component_faces']==len(complete) and item['retained_faces']==len(local)>=128
                and (oid,rows) not in covered_selection,
                'indexed_exact_original_component_and_its_current_bounded_slice_were_confused')
        s={(oid,j) for j in rows}
        require(s.isdisjoint(all_selected),'same_actual_original_source_rows_reserved_more_than_once_for_exact_contour')
        all_selected.update(s)
        covered_selection[oid,rows]=item['mode']
        choices.append({'object_index':oid,'available_original_rows':len(complete),'before_exact_angular_filter_remaining':len(local),
                        'exact_rows_reserved':len(rows),'mode':item['mode']})
    require(index['exact_rows_reserved']==len(all_selected)<=2048
            and len(all_selected)==info['source_faces_checked']<=info['source_face_limit']
            and 0<=info['components_checked']<=info['component_limit'],
            'new_cheap_original_index_visits_were_misreported_as_the_old_exact_source_budget')
    staged=[]
    all_source=set()
    all_retired=set()
    expected_analytic=set()
    for i,p in enumerate(info['patches']):
        owner=p['object_index']
        rows=tuple(p['source_triangle_indices'])
        require((owner,rows) in covered_selection,'accepted_analytical_contours_did_not_prove_funded_original_component')
        check=contour_patch(capture,p,kept,source,topo)
        original,retired=(check.pop(k) for k in ('original','retired'))
        require(original.isdisjoint(all_source) and retired.isdisjoint(all_retired)
                and 0<check['private_operand_rows']<len(retired) and check['private_operand_rows']<=info['piece_limit'],
                'same_actual_face_retired_more_than_once_or_analytic_expansion_unbounded')
        all_source.update(original)
        all_retired.update(retired)
        expected_analytic.update((owner,i,j) for j in range(check['private_operand_rows']))
        staged.append(check)
    actual_analytic=info['analytic_rows']
    analytic={(k,p,j) for k,p,j,_ in actual_analytic}
    detailed={(k,j) for k,j,_ in stage['source_rows']}
    classes={'behind_anchor','anchor_plane','outside_chart','angular_shadow'}
    require(info['covered_source_faces']==len(all_source) and info['retired_source_faces']==len(all_retired)
            and info['analytic_faces']==len(expected_analytic)
            and info['angular_faces_after']==len(kept)-len(all_retired)+len(expected_analytic)
            and len(analytic)==len(actual_analytic) and analytic<=expected_analytic
            and all(r[-1] in classes for r in actual_analytic) and detailed<=kept-all_retired
            and len(detailed)==len(stage['source_rows']) and stage['faces_scanned']==len(detailed)+len(analytic)<=stage['face_limit']==512
            and stage['cell_checks']<=stage['cell_check_limit']==4096,
            'candidate_selects_unbound_current_actual_source_or_charges_changed_old_exact_angle_work')
    if stage['candidates']:
        require(analytic==expected_analytic and detailed==kept-all_retired,
                'a_served_camera_omits_still_current_actual_original_occlusion_or_analytic_boundary_operands')
    return {'original_contour_proven':True,'index_state':index['state'],'cheap_original_faces_indexed':index['faces_indexed'],
            'actual_original_edge_visits':index['edge_visits'],'charged_separate_original_whole_faces':len(all_selected),
            'actual_selected_original_components':choices,'exact_planar_patches':staged,
            'retired_from_existing_chart_source_rows':len(all_retired),'actual_angular_original_rows':len(detailed),
            'actual_analytic_only_rows':len(analytic),'analytic_rows_never_real_source_ownership':True,
            'old_caps':{'exact_faces':2048,'angular_faces':512,'cell_checks':4096,'local_points':64}}
