"""One conservative mirrored-skin depth candidate from supplied public arrays.

No files, saved answers, anatomical IDs, asset paths, or Blender are used here.
Malformed input raises ValueError. A well-formed input without sufficient local
surface support returns a failed receipt and an exactly zero displacement field.
"""

from __future__ import annotations

from collections import deque
import hashlib
import json
import math
import time

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.linalg import spsolve


SMOOTHING_WEIGHT = 0.5
BARYCENTRIC_TOLERANCE = 1e-10
MINIMUM_NORMAL_FRONT_DOT = math.cos(math.radians(80.0))
MAXIMUM_DEPTH_SPREAD_OVER_CAP = 0.25
MINIMUM_SUPPORTED_QUERIES = 3
MINIMUM_POSITIVE_FREE_QUERIES = 3
TAPER_DISTANCE_HOPS = 3


def public_spec() -> dict:
    return dict(
        model="018_single_mirrored_skin_depth_v1",
        coordinate_contract="world-space vertices; triangle face entries are row indices; arbitrary unique integer source IDs",
        correspondence="reflect only supplied healthy skin triangles across supplied plane; projected barycentric ray/triangle contact along the supplied outward front vector; no nearest vertex pairing",
        reference_orientation="absolute unit triangle normal dot front must be >=cos(80deg); winding does not choose a different sheet",
        front_contact="choose frontmost depth; within roundoff tie choose smallest supplied face row; reject query if all contact depths span more than .25*motion cap",
        depth="raw_i=clip(mirrored_reference_depth-current_depth,0,max_displacement); outward motion only",
        graph="uniform undirected edges of all-skin triangles wholly on target halfspace; unknowns and solved values only inside target I",
        fixed="explicit fixed IDs, I adjacent to outside I, skin open edges, isolated I points, mirror-plane points, missing/ambiguous contacts, nonpositive contact depth",
        smoothing="one solve (Identity + .5*uniform_graph_Laplacian) on positive unfixed I; all fixed values zero",
        smoothing_weight=SMOOTHING_WEIGHT,
        contact_bound="after solve constrain each depth to [0,raw_i], then apply taper",
        taper="tau=10t^3-15t^4+6t^5, t=min(graph_hops_to_fixed/3,1); zero at fixed boundary, identical tau for equal hop distance",
        taper_hops=TAPER_DISTANCE_HOPS,
        taper_values_by_hops=[0.0, 17.0/81.0, 64.0/81.0, 1.0],
        minimum_supported_queries=MINIMUM_SUPPORTED_QUERIES,
        minimum_positive_free_queries=MINIMUM_POSITIVE_FREE_QUERIES,
        minimum_normal_front_dot=MINIMUM_NORMAL_FRONT_DOT,
        maximum_depth_spread_over_cap=MAXIMUM_DEPTH_SPREAD_OVER_CAP,
        barycentric_tolerance=BARYCENTRIC_TOLERANCE,
        projected_area_tolerance="64*float64_epsilon*local_projected_scale^2",
        numerical_depth_tolerance="64*float64_epsilon*max(local target/reference extent,motion cap)",
        failure="insufficient support, no fixed boundary, solve failure or zero final field returns zero payload; no retuning or alternate candidate",
        solves=1,
    )


def _ids(values, label):
    result = np.asarray(values)
    if result.ndim != 1 or not np.issubdtype(result.dtype, np.integer):
        raise ValueError(label + "_requires_1D_integer_ids")
    result = result.astype(np.int64, copy=False)
    if len(np.unique(result)) != len(result):
        raise ValueError(label + "_contains_duplicate_ids")
    return result


def _rows(ids, lookup, label):
    try:
        return np.asarray([lookup[int(value)] for value in ids], dtype=np.int64)
    except KeyError as exc:
        raise ValueError(label + "_source_id_not_in_current_mesh") from exc


def _unit(values, label):
    result = np.asarray(values, dtype=np.float64)
    if result.shape != (3,) or not np.isfinite(result).all() or np.linalg.norm(result) <= 0:
        raise ValueError(label + "_requires_finite_nonzero_3vector")
    return result / np.linalg.norm(result)


def _point(values, label):
    result = np.asarray(values, dtype=np.float64)
    if result.shape != (3,) or not np.isfinite(result).all():
        raise ValueError(label + "_requires_finite_world_3vector")
    return result


def _identity(values):
    array = np.ascontiguousarray(values)
    return dict(shape=list(array.shape), dtype=str(array.dtype), bytes=array.nbytes,
                sha256=hashlib.sha256(array.tobytes()).hexdigest())


def _exact(first, second):
    return first.shape==second.shape and first.dtype==second.dtype and first.tobytes()==second.tobytes()


def _frame(front, plane_origin, local_frame):
    if local_frame is None:
        axis = np.eye(3)[int(np.argmin(np.abs(front)))]
        u = _unit(np.cross(axis, front), "default_axis_u")
        v = np.cross(front, u)
        origin = plane_origin.copy()
    else:
        origin = _point(local_frame.get("origin", plane_origin), "frame_origin")
        u = _unit(local_frame["axis_u"], "frame_axis_u")
        v = _unit(local_frame["axis_v"], "frame_axis_v")
        if (abs(float(u @ front)) > 1e-10 or abs(float(v @ front)) > 1e-10
                or abs(float(u @ v)) > 1e-10 or float(np.cross(u, v) @ front) < 1-1e-10):
            raise ValueError("local_frame_must_be_orthogonal_right_handed_with_front")
    return origin, u, v


def _taper(hops):
    t = np.minimum(np.asarray(hops, dtype=np.float64) / TAPER_DISTANCE_HOPS, 1.0)
    return 10*t**3 - 15*t**4 + 6*t**5


def solve_preview(vertices_world, faces, source_ids, *, skin_source_ids,
                  target_source_ids, reference_face_ids, mirror_plane_origin,
                  mirror_plane_normal, front_direction, max_displacement,
                  fixed_source_ids=(), local_frame=None, target_side_sign=None) -> dict:
    """Return one supported depth field in target-ID order, plus full diagnostics.

    ``front_direction`` points out of the face. A supplied local_frame is a dict
    with origin, axis_u and axis_v. The controller owns version/scene bindings.
    Protected IDs may be supplied anywhere in the mesh; only their intersection
    with target I participates, and every other point already remains untouched.
    """
    started, cpu = time.perf_counter(), time.process_time()
    V = np.asarray(vertices_world, dtype=np.float64)
    F = np.asarray(faces)
    ids = _ids(source_ids, "source_ids")
    if V.shape != (len(ids), 3) or not np.isfinite(V).all():
        raise ValueError("finite_N_by_3_current_world_vertices_required")
    if F.ndim != 2 or F.shape[1] != 3 or not np.issubdtype(F.dtype, np.integer) or not len(F):
        raise ValueError("integer_triangle_vertex_row_indices_required")
    F = F.astype(np.int64, copy=False)
    if (F < 0).any() or (F >= len(ids)).any():
        raise ValueError("triangle_row_index_out_of_range")
    if np.any(np.diff(np.sort(F, axis=1), axis=1) == 0):
        raise ValueError("triangle_has_repeated_vertex")
    lookup = {int(value): row for row, value in enumerate(ids)}
    skin = _ids(skin_source_ids, "skin")
    target = _ids(target_source_ids, "target")
    fixed = _ids(fixed_source_ids, "fixed") if len(fixed_source_ids) else np.empty(0, dtype=np.int64)
    refs = _ids(reference_face_ids, "reference_face_rows")
    skin_rows = _rows(skin, lookup, "skin")
    target_rows = _rows(target, lookup, "target")
    fixed_rows = _rows(fixed, lookup, "fixed")
    if not len(target) or not len(refs) or (refs < 0).any() or (refs >= len(F)).any():
        raise ValueError("nonempty_target_and_in_range_reference_faces_required")
    if not np.isin(target_rows, skin_rows).all() or not np.isin(F[refs], skin_rows).all():
        raise ValueError("target_and_reference_faces_must_be_supplied_skin")
    if np.isin(F[refs], target_rows).any():
        raise ValueError("healthy_reference_faces_must_not_overlap_target_I")
    origin = _point(mirror_plane_origin, "mirror_plane_origin")
    normal = _unit(mirror_plane_normal, "mirror_plane_normal")
    front = _unit(front_direction, "outward_front_direction")
    cap = float(max_displacement)
    if not np.isfinite(cap) or cap <= 0:
        raise ValueError("positive_finite_motion_cap_required")
    frame_origin, u, v = _frame(front, origin, local_frame)
    local_points = np.r_[V[target_rows], V[np.unique(F[refs])]]
    local_scale = max(float(np.linalg.norm(np.ptp(local_points, axis=0))), cap, np.finfo(float).tiny)
    depth_tolerance = 64*np.finfo(float).eps*local_scale
    signed_side = (V-origin)@normal
    if target_side_sign is None:
        median = float(np.median(signed_side[target_rows]))
        if abs(median) <= depth_tolerance:
            raise ValueError("target_side_of_mirror_plane_is_undefined")
        side = 1 if median > 0 else -1
    else:
        if target_side_sign not in (-1, 1):
            raise ValueError("target_side_sign_must_be_minus_or_plus_one")
        side = int(target_side_sign)
    if np.any(side*signed_side[target_rows] < -depth_tolerance):
        raise ValueError("target_I_crosses_to_opposite_mirror_halfspace")
    if np.any(side*signed_side[F[refs]] > depth_tolerance):
        raise ValueError("reference_faces_are_not_in_healthy_opposite_halfspace")
    binding = dict(vertices=_identity(V), faces=_identity(F), source_ids=_identity(ids),
        skin_ids=_identity(skin), target_ids=_identity(target), reference_faces=_identity(refs),
        fixed_ids=_identity(fixed), mirror_plane_origin=origin.tolist(), mirror_plane_normal=normal.tolist(),
        front_direction=front.tolist(), frame_origin=frame_origin.tolist(),
        axis_u=u.tolist(), axis_v=v.tolist(), target_side_sign=side, motion_cap=cap)
    binding["sha256"] = hashlib.sha256(json.dumps(binding, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    count = len(target)
    displacement = np.zeros((count, 3), dtype=np.float64)
    output = dict(status="failed", failure_reasons=[], source_ids=target.tolist(),
        displacements_world=displacement.tolist(), mode="displacements_world", candidate_vertices_world=V.tolist(),
        input_binding=binding, specification=public_spec(), support=[], diagnostics={})

    def finish():
        output["wall_s"] = time.perf_counter()-started
        output["CPU_s"] = time.process_time()-cpu
        return output

    # Reference surface contact is computed only from the explicitly supplied
    # opposite-side skin triangles, then reflected into the target halfspace.
    triangles = V[F[refs]].copy()
    triangles -= 2*np.einsum("fvc,c->fv", triangles-origin, normal)[:, :, None]*normal
    relative = triangles-frame_origin
    xy = np.stack((relative@u, relative@v), axis=2)
    depths = relative@front
    cross = np.cross(triangles[:, 1]-triangles[:, 0], triangles[:, 2]-triangles[:, 0])
    cross_norm = np.linalg.norm(cross, axis=1)
    front_dot = np.divide(np.abs(cross@front), cross_norm, out=np.zeros(len(refs)), where=cross_norm>0)
    denominator = ((xy[:, 1, 1]-xy[:, 2, 1])*(xy[:, 0, 0]-xy[:, 2, 0])
                   +(xy[:, 2, 0]-xy[:, 1, 0])*(xy[:, 0, 1]-xy[:, 2, 1]))
    projected_scale = max(float(np.max(np.ptp(xy.reshape(-1, 2), axis=0))), cap, np.finfo(float).tiny)
    area_tolerance = 64*np.finfo(float).eps*projected_scale**2
    valid_face = (np.abs(denominator)>area_tolerance) & (front_dot>=MINIMUM_NORMAL_FRONT_DOT)
    query_relative = V[target_rows]-frame_origin
    query_xy = np.column_stack((query_relative@u, query_relative@v))
    current_depth = query_relative@front
    supported = np.zeros(count, dtype=bool)
    ambiguous = np.zeros(count, dtype=bool)
    raw_signed = np.zeros(count)
    reference_depth = np.full(count, np.nan)
    support_face = np.full(count, -1, dtype=np.int64)
    support_bary = np.full((count, 3), np.nan)
    contacts = np.zeros(count, dtype=np.int64)
    for row, point in enumerate(query_xy):
        first = np.divide((xy[:, 1, 1]-xy[:, 2, 1])*(point[0]-xy[:, 2, 0])
                          +(xy[:, 2, 0]-xy[:, 1, 0])*(point[1]-xy[:, 2, 1]),
                          denominator, out=np.zeros(len(refs)), where=valid_face)
        second = np.divide((xy[:, 2, 1]-xy[:, 0, 1])*(point[0]-xy[:, 2, 0])
                           +(xy[:, 0, 0]-xy[:, 2, 0])*(point[1]-xy[:, 2, 1]),
                           denominator, out=np.zeros(len(refs)), where=valid_face)
        bary = np.column_stack((first, second, 1-first-second))
        hit = np.flatnonzero(valid_face & (bary>=-BARYCENTRIC_TOLERANCE).all(axis=1)
                             & (bary<=1+BARYCENTRIC_TOLERANCE).all(axis=1))
        contacts[row] = len(hit)
        if not len(hit):
            continue
        weights = np.clip(bary[hit], 0, 1)
        weights /= weights.sum(axis=1)[:, None]
        z = np.sum(weights*depths[hit], axis=1)
        if float(np.ptp(z)) > MAXIMUM_DEPTH_SPREAD_OVER_CAP*cap+depth_tolerance:
            ambiguous[row] = True
            continue
        frontmost = hit[z>=float(z.max())-depth_tolerance]
        selected_face = int(frontmost[np.argmin(refs[frontmost])])
        selected_position = int(np.flatnonzero(hit==selected_face)[0])
        supported[row] = True
        support_face[row] = refs[selected_face]
        support_bary[row] = weights[selected_position]
        reference_depth[row] = z[selected_position]
        raw_signed[row] = reference_depth[row]-current_depth[row]
    raw = np.clip(raw_signed, 0, cap)
    positive = supported & (raw>depth_tolerance)

    # Only target-side skin topology determines local adjacency and boundaries.
    same_side_faces = np.isin(F, skin_rows).all(axis=1) & (side*signed_side[F]>=-depth_tolerance).all(axis=1)
    skin_triangles = F[same_side_faces]
    all_edges = np.concatenate([skin_triangles[:, [a, b]] for a,b in ((0,1),(1,2),(2,0))], axis=0)
    all_edges = np.sort(all_edges, axis=1)
    edges, edge_counts = np.unique(all_edges, axis=0, return_counts=True)
    target_lookup = {int(mesh_row): row for row, mesh_row in enumerate(target_rows)}
    neighbors = [set() for _ in range(count)]
    boundary = np.zeros(count, dtype=bool)
    open_boundary = np.zeros(count, dtype=bool)
    outside_neighbor = np.zeros(count, dtype=bool)
    for (a,b), incidence in zip(edges, edge_counts, strict=True):
        i,j = target_lookup.get(int(a)), target_lookup.get(int(b))
        if i is not None and j is not None:
            neighbors[i].add(j); neighbors[j].add(i)
        if i is not None and (j is None or incidence==1):
            boundary[i] = True
            outside_neighbor[i] |= j is None
            open_boundary[i] |= incidence==1
        if j is not None and (i is None or incidence==1):
            boundary[j] = True
            outside_neighbor[j] |= i is None
            open_boundary[j] |= incidence==1
    isolated = np.asarray([not row for row in neighbors])
    explicit = np.isin(target_rows, fixed_rows)
    plane_fixed = np.abs(signed_side[target_rows])<=depth_tolerance
    pinned = boundary | isolated | explicit | plane_fixed | ~positive
    hops = np.full(count, -1, dtype=np.int64)
    todo = deque(np.flatnonzero(pinned).tolist())
    hops[pinned] = 0
    while todo:
        row = todo.popleft()
        for other in sorted(neighbors[row]):
            if hops[other]<0:
                hops[other] = hops[row]+1
                todo.append(other)
    free = np.flatnonzero(~pinned)
    if np.count_nonzero(supported)<MINIMUM_SUPPORTED_QUERIES:
        output["failure_reasons"].append("fewer_than_three_unambiguous_mirrored_surface_contacts")
    if len(free)<MINIMUM_POSITIVE_FREE_QUERIES:
        output["failure_reasons"].append("fewer_than_three_positive_supported_unfixed_interior_queries")
    if np.any(hops[free]<0):
        output["failure_reasons"].append("positive_component_has_no_fixed_local_boundary")
    solved = np.zeros(count)
    taper = np.zeros(count)
    reachable = hops>=0
    taper[reachable] = _taper(hops[reachable])
    smoothing = dict(executed=False, free_rows=len(free), weight=SMOOTHING_WEIGHT)
    if not output["failure_reasons"]:
        free_lookup = {int(row): index for index,row in enumerate(free)}
        ai,aj,av = [],[],[]
        for row in free:
            i = free_lookup[int(row)]
            ai.append(i); aj.append(i); av.append(1+SMOOTHING_WEIGHT*len(neighbors[row]))
            for other in sorted(neighbors[row]):
                if other in free_lookup:
                    ai.append(i); aj.append(free_lookup[other]); av.append(-SMOOTHING_WEIGHT)
        matrix = csr_matrix((av,(ai,aj)),shape=(len(free),len(free)))
        try:
            values = spsolve(matrix,raw[free])
            if not np.isfinite(values).all() or values.min()<-depth_tolerance or values.max()>cap+depth_tolerance:
                raise ValueError("screened_depth_solution_violated_maximum_principle")
            solved[free] = np.minimum(np.maximum(values,0),raw[free])
            smoothing.update(executed=True, matrix_nnz=int(matrix.nnz),
                linear_residual_L2=float(np.linalg.norm(matrix@values-raw[free])))
        except (ValueError, RuntimeError, np.linalg.LinAlgError) as exc:
            output["failure_reasons"].append("screened_depth_solve_failed:"+str(exc))
    final_depth = solved*taper
    candidate = V.copy()
    if not output["failure_reasons"]:
        displacement = final_depth[:,None]*front
        active_rows=np.any(displacement!=0,axis=1)
        candidate[target_rows[active_rows]] += displacement[active_rows]
        changed = np.linalg.norm(displacement,axis=1)>depth_tolerance
        if not changed.any():
            output["failure_reasons"].append("supported_candidate_is_zero_after_fixed_boundary_taper")
        if np.any(side*((candidate[target_rows]-origin)@normal)<-depth_tolerance):
            output["failure_reasons"].append("candidate_crossed_mirror_plane")
    if output["failure_reasons"]:
        displacement = np.zeros((count,3))
        final_depth[:] = 0
        candidate = V.copy()
    moved = np.any(displacement!=0,axis=1)
    outside = np.ones(len(V),dtype=bool); outside[target_rows]=False
    checks = dict(finite_coordinates=bool(np.isfinite(candidate).all()),
        outside_I_exact=_exact(candidate[outside],V[outside]),
        fixed_source_coordinates_exact=_exact(candidate[fixed_rows],V[fixed_rows]),
        healthy_reference_coordinates_exact=_exact(candidate[np.unique(F[refs])],V[np.unique(F[refs])]),
        boundary_zero=not np.any(displacement[pinned]),
        within_global_motion_cap=bool(np.linalg.norm(displacement,axis=1).max()<=cap+depth_tolerance),
        no_point_passes_its_mirrored_contact=bool(np.all(final_depth<=raw+depth_tolerance)),
        nonnegative_outward_depth=bool(np.all(final_depth>=0)))
    if not all(checks.values()):
        raise ValueError("internal_conservative_preview_invariant_failed")
    local_edges = [(i,j) for i,row in enumerate(neighbors) for j in sorted(row) if i<j]
    edge_lengths = np.asarray([np.linalg.norm(V[target_rows[i]]-V[target_rows[j]]) for i,j in local_edges])
    gradients = np.asarray([abs(final_depth[i]-final_depth[j]) for i,j in local_edges])
    usable = edge_lengths>depth_tolerance
    gradients = gradients[usable]/edge_lengths[usable]
    rows = []
    for i,source_id in enumerate(target):
        reasons = []
        if explicit[i]: reasons.append("explicit_fixed")
        if outside_neighbor[i]: reasons.append("I_adjacent_to_outside")
        if open_boundary[i]: reasons.append("skin_open_edge")
        if isolated[i]: reasons.append("isolated_skin_vertex")
        if plane_fixed[i]: reasons.append("on_mirror_plane")
        if ambiguous[i]: reasons.append("ambiguous_multiple_surface_depths")
        elif not supported[i]: reasons.append("no_projected_reference_triangle_contact")
        elif not positive[i]: reasons.append("no_positive_outward_depth_needed")
        rows.append(dict(source_id=int(source_id),supported=bool(supported[i]),contact_count=int(contacts[i]),
            reference_face_id=int(support_face[i]) if supported[i] else None,
            barycentric_weights=support_bary[i].tolist() if supported[i] else None,
            current_depth=float(current_depth[i]),reference_depth=float(reference_depth[i]) if supported[i] else None,
            raw_signed_depth=float(raw_signed[i]) if supported[i] else None,
            capped_positive_depth=float(raw[i]),fixed=bool(pinned[i]),fixed_reasons=reasons,
            boundary_hops=int(hops[i]) if hops[i]>=0 else None,taper=float(taper[i]),
            smoothed_depth=float(solved[i]),final_depth=float(final_depth[i])))
    component_sizes=[]; unseen=set(range(count))
    while unseen:
        seed=min(unseen); unseen.remove(seed); queue=[seed]; size=0
        while queue:
            i=queue.pop(); size+=1
            for other in sorted(neighbors[i]):
                if other in unseen:
                    unseen.remove(other); queue.append(other)
        component_sizes.append(size)
    changed_rows = target_rows[moved]
    bbox = None if not len(changed_rows) else dict(
        before_minimum=V[changed_rows].min(axis=0).tolist(),before_maximum=V[changed_rows].max(axis=0).tolist(),
        after_minimum=candidate[changed_rows].min(axis=0).tolist(),after_maximum=candidate[changed_rows].max(axis=0).tolist())
    output.update(status="candidate" if not output["failure_reasons"] else "failed",
        displacements_world=displacement.tolist(),candidate_vertices_world=candidate.tolist(),support=rows,
        checks=checks,diagnostics=dict(source_points=len(V),source_triangles=len(F),target_points=count,
            skin_points=len(skin),reference_faces=len(refs),usable_reference_faces=int(valid_face.sum()),
            reference_faces_rejected_by_projection_or_angle=int((~valid_face).sum()),
            supported_queries=int(supported.sum()),ambiguous_queries=int(ambiguous.sum()),
            no_contact_queries=int((~supported&~ambiguous).sum()),positive_depth_queries=int(positive.sum()),
            positive_free_queries=len(free),fixed_queries=int(pinned.sum()),
            fixed_source_ids=target[pinned].tolist(),boundary_source_ids=target[boundary].tolist(),
            capped_queries=int(np.count_nonzero(raw_signed>cap)),changed_source_ids=target[moved].tolist(),
            changed_source_id_count=int(moved.sum()),maximum_displacement=float(np.linalg.norm(displacement,axis=1).max()),
            maximum_allowed_displacement=cap,maximum_positive_contact_depth=float(raw.max()),
            local_connected_component_sizes=component_sizes,local_edge_count=len(local_edges),
            zero_or_tiny_local_edges=int((~usable).sum()),
            maximum_depth_edge_gradient=float(gradients.max()) if len(gradients) else None,
            RMS_depth_edge_gradient=float(np.sqrt(np.mean(gradients**2))) if len(gradients) else None,
            boundary_taper_values_by_hops={str(h):float(_taper([h])[0]) for h in range(4)},
            numeric_depth_tolerance=depth_tolerance,projected_area_tolerance=area_tolerance,
            smoothing=smoothing,changed_world_bounds=bbox))
    return finish()


def synthetic_preflight() -> dict:
    """Mirrored synthetic sheets only, including an ambiguous-sheet failure."""
    axis=np.linspace(-.6,.6,9); x,y=np.meshgrid(1+axis,axis)
    healthy_z=.2+.02*y**2
    dent=.08*np.exp(-((x-1)**2+y**2)/.16)
    healthy=np.column_stack((-x.ravel(),y.ravel(),healthy_z.ravel()))
    target=np.column_stack((x.ravel(),y.ravel(),(healthy_z-dent).ravel()))
    vertices=np.r_[healthy,target]; count=len(healthy)
    one=[]
    for row in range(8):
        for col in range(8):
            i=row*9+col; one.extend(((i,i+1,i+10),(i,i+10,i+9)))
    one=np.asarray(one,dtype=np.int64); faces=np.r_[one,one+count]
    ids=np.arange(len(vertices),dtype=np.int64)
    arguments=dict(vertices_world=vertices,faces=faces,source_ids=ids,skin_source_ids=ids,
        target_source_ids=np.arange(count,2*count),reference_face_ids=np.arange(len(one)),
        mirror_plane_origin=[0,0,0],mirror_plane_normal=[1,0,0],front_direction=[0,0,1],max_displacement=.05)
    solved=solve_preview(**arguments)
    fixed=solve_preview(**arguments,fixed_source_ids=[count+40])
    duplicated=np.r_[vertices,healthy+[0,0,.1]]
    duplicate_faces=np.r_[faces,one+2*count]
    duplicate_arguments=dict(arguments,vertices_world=duplicated,faces=duplicate_faces,
        source_ids=np.arange(len(duplicated)),skin_source_ids=np.arange(len(duplicated)),
        reference_face_ids=np.r_[np.arange(len(one)),np.arange(len(faces),len(duplicate_faces))])
    ambiguous=solve_preview(**duplicate_arguments)
    planar=solve_preview(**arguments,local_frame=dict(origin=[0,0,0],axis_u=[1,0,0],axis_v=[0,1,0]))
    relabeled=solve_preview(**dict(arguments,source_ids=ids*7+1000,skin_source_ids=ids*7+1000,
        target_source_ids=np.arange(count,2*count)*7+1000))
    angle=.37
    rotation=np.asarray([[math.cos(angle),0,math.sin(angle)],[0,1,0],[-math.sin(angle),0,math.cos(angle)]])
    translation=np.asarray([2.,-3.,5.])
    rotated=solve_preview(**dict(arguments,vertices_world=vertices@rotation.T+translation,
        mirror_plane_origin=translation,mirror_plane_normal=rotation@np.asarray([1.,0,0]),
        front_direction=rotation@np.asarray([0.,0,1.])))
    equal_hop_uniform=all(len({r["taper"] for r in solved["support"] if r["boundary_hops"]==h})<=1 for h in range(4))
    checks=dict(candidate_nonzero=solved["status"]=="candidate" and solved["diagnostics"]["changed_source_id_count"]>0,
        outside_and_healthy_exact=solved["checks"]["outside_I_exact"] and solved["checks"]["healthy_reference_coordinates_exact"],
        boundary_zero=solved["checks"]["boundary_zero"],
        global_cap_and_contact_bounds=solved["checks"]["within_global_motion_cap"] and solved["checks"]["no_point_passes_its_mirrored_contact"],
        uniform_taper_at_equal_graph_hops=equal_hop_uniform,
        explicit_center_fixed=fixed["status"]=="candidate" and not np.any(np.asarray(fixed["displacements_world"])[40]),
        ambiguous_surface_rejected=ambiguous["status"]=="failed" and ambiguous["diagnostics"]["ambiguous_queries"]>0
            and not np.any(ambiguous["displacements_world"]),
        no_nonlocal_field=solved["checks"]["fixed_source_coordinates_exact"],
        explicit_frame_same_field=bool(np.allclose(planar["displacements_world"],solved["displacements_world"],atol=1e-13,rtol=0)),
        arbitrary_source_ID_mapping=relabeled["source_ids"]==(np.arange(count,2*count)*7+1000).tolist()
            and bool(np.array_equal(relabeled["displacements_world"],solved["displacements_world"])),
        rigid_coordinate_transform=bool(np.allclose(rotated["displacements_world"],
            np.asarray(solved["displacements_world"])@rotation.T,atol=1e-13,rtol=0)),
    )
    return dict(status="pass" if all(checks.values()) else "fail",checks=checks,
        fixture="two synthetic triangulated skin sheets and a third conflicting sheet; no actual source input",
        supported=solved["diagnostics"]["supported_queries"],changed=solved["diagnostics"]["changed_source_id_count"],
        maximum_displacement=solved["diagnostics"]["maximum_displacement"],
        taper_by_hops=solved["diagnostics"]["boundary_taper_values_by_hops"],
        ambiguous_failure_reasons=ambiguous["failure_reasons"])
