"""Read-only whole-shape evidence using Blender's current evaluated surface."""

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from time import perf_counter_ns
import uuid

import numpy as np


_MAX_VERTICES = 150_000
_MAX_TRIANGLES = 250_000
_MAX_VISIBLE = 128
_MAX_RAY_GRID_PIXELS = 8 * 304 * 500
# These limits independently bound the retained original-grid arrays (~45 MB)
# and the triangle-row comparisons before issuing any coarse ray.
_MAX_LOGICAL_GRID_CELLS = 8 * 304 * 768
_MAX_WIDE_TRIANGLE_ROW_TESTS = 160_000_000
_FLOAT32_EPSILON = float(np.finfo(np.float32).eps)
_PROVEN = 'verified_visible_native_surface'


def _checkpoint(deadline_ns):
    if perf_counter_ns() >= deadline_ns:
        raise TimeoutError('whole_shape_observation_deadline')


def _canonical_digest(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'),
                         allow_nan=False).encode('utf8')
    return sha256(encoded).hexdigest()


def _direct_source(obj, graph):
    """Prove Blender's evaluated triangles map directly to editable source rows."""
    native = obj.data
    if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.modifiers or native.shape_keys
            or obj.library or native.library or native.users != 1):
        raise ValueError('whole_shape_direct_source_unavailable')
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.data
    if len(native.vertices) != len(mesh.vertices) or len(native.polygons) != len(mesh.polygons):
        raise ValueError('whole_shape_evaluated_topology_unbound')
    if not 3 <= len(mesh.vertices) <= _MAX_VERTICES or not 1 <= len(mesh.polygons) <= _MAX_TRIANGLES:
        raise ValueError('whole_shape_primary_geometry_budget')
    native.calc_loop_triangles()
    mesh.calc_loop_triangles()
    triangles = len(mesh.loop_triangles)
    if not 1 <= triangles <= _MAX_TRIANGLES:
        raise ValueError('whole_shape_primary_geometry_budget')
    if len(native.loop_triangles) != triangles:
        raise ValueError('whole_shape_evaluated_topology_unbound')
    positions = np.empty((len(mesh.vertices), 3), dtype=np.float32)
    faces = np.empty((triangles, 3), dtype=np.int32)
    polygons = np.empty(triangles, dtype=np.int32)
    for attr, prop, dest in (('vertices', 'co', positions), ('loop_triangles', 'vertices', faces),
                            ('loop_triangles', 'polygon_index', polygons)):
        getattr(mesh, attr).foreach_get(prop, dest.reshape(-1))
        if mesh != native:
            other = np.empty_like(dest)
            getattr(native, attr).foreach_get(prop, other.reshape(-1))
            if not np.array_equal(dest.view(np.uint32), other.view(np.uint32)):
                raise ValueError('whole_shape_native_source_rows_do_not_match')
    matrix = np.asarray(evaluated.matrix_world, dtype=np.float64)
    world = positions.astype(np.float64) @ matrix[:3, :3].T + matrix[:3, 3]
    if not np.isfinite(world).all():
        raise ValueError('whole_shape_nonfinite_world_points')
    digest = sha256()
    for source in (positions, faces, polygons, matrix):
        digest.update(source.tobytes())
    return world, faces, polygons, digest.hexdigest()


def _principal_mesh(visible, graph):
    heights = []
    for obj in visible:
        evaluated = obj.evaluated_get(graph)
        matrix = np.asarray(evaluated.matrix_world, dtype=np.float64)
        corners = np.asarray(evaluated.bound_box, dtype=np.float64)
        extent = np.ptp(corners @ matrix[:3, :3].T + matrix[:3, 3], axis=0)
        if extent[2] > 0 and extent[2] > .20 * max(extent[:2]):
            heights.append((float(extent[2]), obj))
    heights.sort(key=lambda item: -item[0])
    if heights and (len(heights) == 1 or heights[1][0] < .83 * heights[0][0]):
        return heights[0][1]
    return None


def _current_source(host, expected_source=None):
    graph = host._depsgraph()
    scale = host._scale()
    meshes = host._objects(graph)
    display = host._display_snapshot(meshes)
    identity = host._identity_metadata(meshes, capture_scope='whole_shape_visible_meshes')
    if (not identity or not display or display['status'] != 'captured'
            or any(row.get('unavailable_fields') for row in display['objects'])
            or not host._sync_residency(graph, scale, _display_snapshot=display)):
        raise ValueError('whole_shape_current_display_source_unavailable')
    handlers = host.bpy.app.handlers
    active = {id(target) for target, cb in host._residency.callbacks if cb in target}
    if any(id(getattr(handlers, name, None)) not in active
           for name in ('depsgraph_update_post', 'undo_post', 'redo_post', 'load_post')):
        raise ValueError('whole_shape_current_invalidation_unavailable')
    visible_ids = {row['host_id'] for row in display['objects']
                   if row['visible_get'] and not row['hide_get'] and not row['hide_render']}
    visible = [mesh for mesh in meshes if host.object_id(mesh) in visible_ids]
    if len(visible) > _MAX_VISIBLE:
        raise ValueError('whole_shape_visible_mesh_budget')
    binding = {'document_epoch': identity['document_epoch'], 'display_sha256': display['sha256'],
               'capture_state': host._residency.token(sha256(b'whole_shape_observe').hexdigest()),
               'scope': 'whole_shape_visible_meshes'}
    if expected_source is not None:
        current = {'document_epoch': identity['document_epoch'], 'display_sha256': display['sha256'],
                   'object_instances_sha256': _canonical_digest(identity['object_instances']),
                   'capture_state': host._residency.token(_canonical_digest(['scene']))}
        if (current != expected_source or
                any(type(expected_source['capture_state'][field]) is not int for field in ('epoch', 'revision'))):
            raise ValueError('whole_shape_first_look_scene_changed')
    return graph, scale, visible, binding


def _projected_row_spans(world, faces, view, world_magnitude, checkpoint):
    """Bound every possible subject hit in the original registered pixel grid."""
    start = perf_counter_ns()
    center = view.center
    # Blender casts with binary32 vertices, origins, and direction. Bound their
    # roundoff (including travel to the far side of the subject) before rounding
    # outward to cells. A full additional pitch guards the projected footprint.
    magnitude = max(world_magnitude, float(np.abs(center).max()),
                    view.near + view.step * (view.width + view.height))
    numeric_guard = 64.0 * _FLOAT32_EPSILON * magnitude / view.step
    if not 0.0 <= numeric_guard <= 0.5:
        raise ValueError('whole_shape_grid_precision_unavailable')
    guard = 1.0 + numeric_guard

    relative = world - center
    col_values = relative @ view.right / view.step + .5 * view.width - .5
    row_values = .5 * view.height - relative[:, 2] / view.step - .5
    projection_peak = relative.nbytes + col_values.nbytes + row_values.nbytes
    del relative
    if not np.isfinite(row_values).all() or not np.isfinite(col_values).all():
        raise ValueError('whole_shape_grid_precision_unavailable')

    rows = row_values[faces]
    row_min = rows.min(axis=1)
    row_max = rows.max(axis=1)
    projection_peak = max(projection_peak, rows.nbytes + row_values.nbytes +
                          col_values.nbytes + row_min.nbytes + row_max.nbytes)
    del rows, row_values
    columns = col_values[faces]
    col_min = columns.min(axis=1)
    col_max = columns.max(axis=1)
    projection_peak = max(projection_peak, columns.nbytes + col_values.nbytes +
                          row_min.nbytes + row_max.nbytes + col_min.nbytes + col_max.nbytes)
    del columns, col_values

    intersects = np.empty(row_min.shape, dtype=np.bool_)
    far_edge = np.empty_like(intersects)
    spans = []
    for row in range(view.height):
        checkpoint()
        np.less_equal(row_min, row + guard, out=intersects)
        np.greater_equal(row_max, row - guard, out=far_edge)
        np.logical_and(intersects, far_edge, out=intersects)
        left = float(np.min(col_min, where=intersects, initial=np.inf))
        if not np.isfinite(left):
            spans.append((0, 0))
            continue
        right = float(np.max(col_max, where=intersects, initial=-np.inf))
        first = max(0, min(view.width, int(np.floor(left - guard))))
        stop = max(first, min(view.width, int(np.ceil(right + guard)) + 1))
        spans.append((first, stop))

    return {'row_spans': tuple(spans), 'actual_rays': sum(stop - first for first, stop in spans),
            'logical_cells': view.width * view.height,
            'projection_row_tests': len(faces) * view.height,
            'projection_arrays_peak_bytes': projection_peak,
            'projection_ns': perf_counter_ns() - start, 'numeric_guard_px': numeric_guard}


def _sample(tree, view, Vector, checkpoint, *, row_spans=None):
    depth = np.full((view.height, view.width), np.inf, dtype=np.float64)
    alignment = np.zeros(depth.shape, dtype=np.float32)
    normals = np.zeros((*depth.shape, 3), dtype=np.float32)
    ray = Vector(-view.back)
    center = view.center
    horizontal = (np.arange(view.width, dtype=np.float64) + .5 - view.width / 2) * view.step
    origins = [Vector(center + delta * view.right) for delta in horizontal]
    up = Vector((0.0, 0.0, 1.0))
    for row in range(view.height):
        checkpoint()
        z = (.5 * view.height - row - .5) * view.step * up
        first, stop = (0, view.width) if row_spans is None else row_spans[row]
        for column in range(first, stop):
            _, normal, tri, distance = tree.ray_cast(origins[column] + z, ray)
            if tri is not None:
                depth[row, column] = distance
                alignment[row, column] = abs(float(normal.dot(ray)))
                normals[row, column] = tuple(normal)
    return depth, alignment, normals


def _barycentric(point, triangle):
    # Least-squares rank also rejects degenerate triangle rows.
    a, b = triangle[1:] - triangle[0]
    coefficients, _, rank, _ = np.linalg.lstsq(np.column_stack((a, b)), point - triangle[0], rcond=None)
    if rank != 2:
        return None
    u, v = coefficients
    return np.array((1 - u - v, u, v))


def _verify(host, graph, obj, visible_uids, tree, world, faces, polygons, view, row, column, accuracy, Vector):
    start, direction = map(Vector, view.ray(row, column))
    point, _, triangle, distance = tree.ray_cast(start, direction)
    if triangle is None:
        return {'status': 'missing_subject_surface'}
    hit, first, _, polygon, owner, _ = host.scene.ray_cast(graph, start, direction)
    if not hit or owner is None:
        return {'status': 'same_surface_not_bound'}
    owner = owner.original
    if owner.session_uid not in visible_uids:
        return {'status': 'first_surface_display_unavailable'}
    if owner != obj:
        before = (point - first).dot(direction)
        if before > accuracy:
            return {'status': 'blocked_by_other_scene_geometry', 'nearer_owner': str(owner.name_full),
                    'nearer_object_id': host.object_id(owner), 'nearer_xyz_world': list(first),
                    'distance_before_subject_world': float(before)}
        return {'status': 'first_surface_order_ambiguous'}
    if int(polygons[triangle]) != polygon or (point - first).length > accuracy:
        return {'status': 'nearest_hit_not_bound_to_source_triangle'}
    vertices = faces[triangle]
    positions = world[vertices]
    actual = np.asarray(first, dtype=np.float64)
    barycentric = _barycentric(actual, positions)
    if (barycentric is None or min(barycentric) < -.001
            or np.linalg.norm(barycentric @ positions - actual) > accuracy):
        return {'status': 'triangle_reconstruction_ambiguous'}
    return {'status': _PROVEN, 'yaw': view.yaw, 'pixel_rc': [row, column], 'triangle': int(triangle),
            'polygon': int(polygon), 'vertices': vertices.tolist(), 'barycentric': barycentric.tolist(),
            'xyz_world': actual.tolist(), 'camera_ray_distance_world': float(distance),
            'source_object_id': host.object_id(obj), 'source_uid': str(obj.session_uid)}


def _coverage(host, graph, obj, visible_uids, depths, cameras, accuracy, Vector, checkpoint):
    coverage = {}
    for yaw, view in cameras.items():
        rows, cols = np.nonzero(np.isfinite(depths[yaw]))
        seen, blocked, identities = set(), [], set()
        visible = 0
        for row, col in zip(rows, cols, strict=True):
            group = (int(row) // 16, int(col) // 16)
            if group in seen:
                continue
            seen.add(group)
            checkpoint()
            start, direction = map(Vector, view.ray(row, col))
            hit, point, _, _, owner, _ = host.scene.ray_cast(graph, start, direction)
            if hit and owner is not None and owner.original.session_uid in visible_uids:
                if owner.original == obj:
                    visible += 1
                elif depths[yaw][row, col] - (point - start).dot(direction) > accuracy:
                    identities.add((host.object_id(owner.original), str(owner.original.name_full)))
                    blocked.append([int(row), int(col)])
        coverage[str(yaw)] = {'subject_grid_hits': len(rows), 'probed_source_cells': len(seen),
                              'visible_cells': visible, 'blocked_cells': len(blocked),
                              'unknown_cells': len(seen) - visible - len(blocked),
                              'facing_blockers': [{'object_id': key, 'name': name}
                                                  for key, name in sorted(identities)],
                              'blocked_pixel_samples': blocked[:8]}
    return coverage


def _reread(host, obj, visible_uids, graph, binding, evidence_ref, checkpoint, Vector, BVHTree):
    lease = getattr(host, '_whole_shape_lease', None)
    if lease is None or binding != lease['binding'] or evidence_ref not in lease['regions'] or obj is None:
        raise ValueError('whole_shape_evidence_not_current')
    if host.object_id(obj) != lease['source_object_id'] or str(obj.session_uid) != lease['source_uid']:
        raise ValueError('whole_shape_evidence_not_current')
    world, faces, polygons, source_sha = _direct_source(obj, graph)
    if source_sha != lease['source_sha256']:
        raise ValueError('whole_shape_evidence_not_current')
    checkpoint()
    tree = BVHTree.FromPolygons([Vector(point) for point in world], faces.tolist(), all_triangles=True)
    region = lease['regions'][evidence_ref]
    checked = 0
    for segment in ('witnesses', 'same_surface_other_views', 'unavailable_samples'):
        for original in region[segment]:
            checkpoint()
            row, column = original['pixel_rc']
            yaw = original['yaw']
            view = lease['cameras'][yaw]
            actual = _verify(host, graph, obj, visible_uids, tree, world, faces, polygons, view, row, column,
                             lease['accuracy'], Vector)
            if {'yaw': yaw, 'pixel_rc': [row, column], **actual} != original:
                raise ValueError('whole_shape_evidence_surface_changed')
            checked += 1
    return {**lease['public_source'], 'status': 'observed_current_evidence', 'region': deepcopy(region),
            'registered_views': lease['registered_views'], 'work': {
                'source_vertices': len(world), 'source_triangles': len(faces), 'reread_scene_rays': checked,
                'new_render_count': 0, 'new_grid_rays': 0}}


def _continue(host, deadline_ns, continue_from):
    started = perf_counter_ns()
    _checkpoint(deadline_ns)
    lease = getattr(host, '_whole_shape_lease', None)
    if lease is None or continue_from not in lease.get('initial_refs', ()):
        raise ValueError('whole_shape_continuation_reference_not_current')
    _, _, visible, binding = _current_source(host, lease['first_look_source'])
    if binding != lease['binding'] or not any(
            host.object_id(obj) == lease['source_object_id'] and str(obj.session_uid) == lease['source_uid']
            for obj in visible):
        raise ValueError('whole_shape_continuation_reference_not_current')
    source_checked = perf_counter_ns()

    candidate = lease.get('continuation_candidate')
    pending = lease.get('pending_continuation')
    if candidate is None and pending is not None:
        witness = pending['witnesses'][0]
        reference = 'whole-shape:' + uuid.uuid4().hex + uuid.uuid4().hex
        candidate = {'kind': pending['kind'], 'status': pending['status'], 'evidence_ref': reference,
                     'first_surface': {'yaw': witness['yaw'], 'pixel_rc': witness['pixel_rc'],
                         'source_triangle_index': witness['triangle'],
                         'point_world_m': [p * lease['scene_units_to_m'] for p in witness['xyz_world']]}}
        _checkpoint(deadline_ns)
        lease['regions'][reference] = {**pending, 'evidence_ref': reference}
        lease['continuation_candidate'] = candidate
        del lease['pending_continuation']
    _checkpoint(deadline_ns)
    return {'status': 'observed_additional_region' if candidate else 'no_remaining_supported_region',
            'candidates': [deepcopy(candidate)] if candidate else [],
            'continued_from': continue_from, 'artistic_defect_confirmed': False,
            'work': {'source_check_ns': source_checked - started,
                     'evidence_issuance_ns': perf_counter_ns() - source_checked, 'new_grid_rays': 0,
                     'reread_scene_rays': 0, 'new_render_count': 0}}


def _sign_regions(candidates, source_sha):
    publication = uuid.uuid4().hex
    return [{**region, 'evidence_ref': 'whole-shape:' + sha256(
        f'{publication}:{source_sha}:{index}'.encode()).hexdigest()} for index, region in enumerate(candidates)]


def observe(host, rank, deadline_ns, evidence_ref, *, expected_source=None):
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    if type(deadline_ns) is not int:
        raise ValueError('invalid_whole_shape_deadline')
    started = perf_counter_ns()

    def checkpoint():
        _checkpoint(deadline_ns)

    graph, scale, visible, binding = _current_source(host, expected_source)
    checkpoint()
    subject = _principal_mesh(visible, graph)
    visible_uids = {obj.session_uid for obj in visible}
    if evidence_ref is not None:
        return _reread(host, subject, visible_uids, graph, binding, evidence_ref, checkpoint, Vector, BVHTree)
    host._whole_shape_lease = None
    if subject is None:
        result = {'status': 'unknown', 'reason': 'principal_whole_subject_ambiguous', 'binding': binding,
                  'candidates': [], 'work': {'new_render_count': 0, 'new_grid_rays': 0}}
        if expected_source is not None:
            _current_source(host, expected_source)
            checkpoint()
            result['_first_look_source'] = expected_source
            result['_first_look_regions_sha256'] = _canonical_digest([])
        return result
    world, faces, polygons, source_sha = _direct_source(subject, graph)
    height, cameras = rank.views(world, allow_wide=True)
    logical_cells = sum(view.height * view.width for view in cameras.values())
    if logical_cells > _MAX_LOGICAL_GRID_CELLS:
        raise ValueError('whole_shape_grid_budget')
    checkpoint()
    source_done = perf_counter_ns()

    wide_work = {}
    spans_by_yaw = {}
    rays = logical_cells
    if logical_cells > _MAX_RAY_GRID_PIXELS:
        row_tests = len(faces) * sum(view.height for view in cameras.values())
        if row_tests > _MAX_WIDE_TRIANGLE_ROW_TESTS:
            raise ValueError('whole_shape_grid_budget')
        world_magnitude = max(float(world.max()), -float(world.min()))
        spans_by_yaw = {yaw: _projected_row_spans(world, faces, view, world_magnitude, checkpoint)
                        for yaw, view in cameras.items()}
        rays = sum(counts['actual_rays'] for counts in spans_by_yaw.values())
        if rays > _MAX_RAY_GRID_PIXELS:
            raise ValueError('whole_shape_grid_budget')
        wide_work = {
            'logical_grid_cells': logical_cells,
            'excluded_grid_cells': logical_cells - rays,
            'wide_projection_row_tests': row_tests,
            'wide_projection_ns': perf_counter_ns() - source_done,
            'wide_projection_arrays_peak_bytes': max(
                counts['projection_arrays_peak_bytes'] for counts in spans_by_yaw.values()),
        }
    checkpoint()
    projection_done = perf_counter_ns()

    tree = BVHTree.FromPolygons([Vector(point) for point in world], faces.tolist(), all_triangles=True)
    tree_done = perf_counter_ns()
    audit = getattr(host, '_wide_grid_audit', None)
    samples = {}
    audit_ns = 0
    for yaw, view in cameras.items():
        counts = spans_by_yaw.get(yaw)
        sample_started = perf_counter_ns()
        samples[yaw] = _sample(tree, view, Vector, checkpoint,
                               row_spans=counts['row_spans'] if counts is not None else None)
        if audit is not None:
            audit_started = perf_counter_ns()
            per_view_cells = view.width * view.height
            audit(view, *samples[yaw], {
                **(counts if counts is not None else {
                    'row_spans': None, 'logical_cells': per_view_cells, 'actual_rays': per_view_cells,
                    'projection_row_tests': 0, 'projection_ns': 0,
                }),
                'sample_ns': audit_started - sample_started,
            })
            audit_ns += perf_counter_ns() - audit_started
    raster_done = perf_counter_ns()
    depth = {yaw: sample[0] for yaw, sample in samples.items()}
    alignment = {yaw: sample[1] for yaw, sample in samples.items()}
    nomination = {}
    candidates = rank.scan(depth, alignment, cameras, height, diagnostics=nomination, checkpoint=checkpoint)
    scoring_done = perf_counter_ns()
    accuracy = max(height * 2e-5, 1e-7)

    def verify(yaw, row, column):
        return _verify(host, graph, subject, visible_uids, tree, world, faces, polygons, cameras[yaw],
                       row, column, accuracy, Vector)

    source_identity = (host.object_id(subject), str(subject.session_uid))
    selection = rank.select(candidates, cameras, height, verify, checkpoint, world=world, triangles=faces,
                            source_identity=source_identity,
                            continuation_polygons=polygons if expected_source is not None else None,
                            continuation_depths=depth if expected_source is not None else None)
    coverage = _coverage(host, graph, subject, visible_uids, depth, cameras, accuracy, Vector, checkpoint)
    retained = dict(Counter(row['kind'] for row in selection['details']))
    regions = _sign_regions(selection['candidates'], source_sha)
    camera_rows = {str(yaw): view.public() for yaw, view in cameras.items()}
    source = {'source_object': str(subject.name_full), 'source_object_id': source_identity[0],
              'source_uid': source_identity[1], 'source_sha256': source_sha,
              'scene_units_to_m': scale, 'whole_object_height_scene_units': height, 'binding': binding,
              'reference_comparison_used': False, 'artistic_defect_confirmed': False}
    first_look = {}
    if expected_source is not None:
        # No additional mesh capture. The registered invalidation handlers make
        # the checked generation sensitive to geometry, pose, and display edits.
        first_look = {'_first_look_source': expected_source,
                      '_first_look_regions_sha256': _canonical_digest(regions)}
        _current_source(host, expected_source)
        checkpoint()
    host._whole_shape_lease = {**source, 'public_source': source, 'cameras': cameras, 'accuracy': accuracy,
                             'registered_views': camera_rows,
                             'regions': {region['evidence_ref']: region for region in regions}}
    if expected_source is not None:
        pending = selection['_pending_continuation']
        retained_bytes = len(json.dumps(pending, ensure_ascii=False, allow_nan=False,
                                        separators=(',', ':')).encode('utf8')) if pending is not None else 0
        host._whole_shape_lease.update(first_look_source=expected_source,
            initial_refs=tuple(host._whole_shape_lease['regions']), pending_continuation=pending)
        first_look['_continuation_work'] = {**selection['_continuation_work'],
                                           'retained_region_json_bytes': retained_bytes}
    return {**source, **first_look,
            'status': 'observed_whole_subject', 'registered_views': camera_rows,
            'coverage': coverage, 'candidates': regions,
            'visibility_unknown_regions': selection['unresolved'][:10],
            '_priority_order': selection['_priority_order'],
            '_surface_support_work': selection['_surface_support_work'],
            '_local_peak_work': {**nomination, **selection['_local_peak_work']},
            '_local_peak_order': selection['_local_peak_order'],
            'interpretation': 'Visible current-surface review suggestions; design intent is unestablished.',
            'work': {'source_vertices': len(world), 'source_triangles': len(faces),
                     'visible_meshes_considered': len(visible), 'source_and_camera_ns': source_done - started,
                     'tree_build_ns': tree_done - projection_done,
                     'sampling_ns': raster_done - tree_done - audit_ns,
                     'nomination_ns': scoring_done - raster_done, 'verification_and_coverage_ns': perf_counter_ns() - scoring_done,
                     'sparse_scene_coverage_rays': sum(view['probed_source_cells'] for view in coverage.values()),
                     'new_grid_rays': rays, 'new_render_count': 0,
                     'details_retained_by_kind': retained,
                     'depth_normal_grid_private_bytes': sum(x.nbytes for row in samples.values() for x in row),
                     **wide_work, **selection['work']}}
