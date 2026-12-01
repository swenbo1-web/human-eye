"""Current captured triangle selections, full-scene images and M3 distances."""
from __future__ import annotations

import copy
from dataclasses import dataclass
import hashlib
import json
import math
import time

import numpy as np

from .active_observation import (
    Triangle, bounds, bounds_overlap, camera_planes, canonical_triangle, clip_convex,
    cross, dot, fingerprint, geometry, inside_frustum, partition_regions, plane_distances,
    project, screen_basis, signed_area, subtract, triangle_shadow, vector,
)
from .active_observation_host import scene_from_capture, source_binding
from .active_observation_images import SceneObservationImages, _meshes_from_objects
from .attention_raster import select_sparse_attention_view
from .attention_rendering import _contrasting_boundaries
from .blender_host import _digest as _host_digest, _observation_target_cameras
from .query_policy import MAX_SOURCE_REGION_TRIANGLES, _source_region_world_box, validate_source_region_query
from .scene_cache import _validate_scene
from .surface_proximity import measure_surface_proximity
from .task_query import _surface_proximity_fact


REGION_REF_SCHEMA = 'human-eye-source-region-ref-v1'
SOURCE_INDEX_DOMAIN = 'zero_based_object_local_current_evaluated_capture_triangle_rows'
_MIN_SURFACE_PIXELS = 16
_MIN_BOUNDARY_PIXELS = 4
_MIN_RGB_CONTRAST = 24


def display_state(capture, binding=None):
    """Validate current host visibility without inferring it from hide flags."""
    binding = source_binding(capture) if binding is None else binding
    snapshot = capture.get('display_snapshot')
    reason = None
    actual_sha = None
    rows = {}
    view_layer = snapshot.get('view_layer') if type(snapshot) is dict else None
    if type(snapshot) is not dict:
        reason = 'current_display_snapshot_missing'
    else:
        try:
            unsigned = {key: value for key, value in snapshot.items() if key != 'sha256'}
            actual_sha = hashlib.sha256(json.dumps(unsigned, sort_keys=True, separators=(',', ':'),
                ensure_ascii=False, allow_nan=False).encode('utf8')).hexdigest()
        except (TypeError, ValueError, OverflowError):
            actual_sha = None
        if (snapshot.get('schema') != 'blender-viewport-display-v1'
                or snapshot.get('scope') != 'active_view_layer'
                or actual_sha is None or snapshot.get('sha256') != actual_sha):
            reason = 'current_display_snapshot_invalid'
        elif (type(view_layer) is not dict or type(view_layer.get('name')) is not str
                or type(view_layer.get('instance_id')) is not str or not view_layer['instance_id']):
            reason = 'current_display_view_layer_unknown'
        elif type(snapshot.get('objects')) is not list:
            reason = 'current_display_object_mapping_invalid'
        else:
            source_rows = snapshot['objects']
            if (any(type(row) is not dict or type(row.get('host_id')) is not str for row in source_rows)
                    or len({row['host_id'] for row in source_rows}) != len(source_rows)):
                reason = 'current_display_object_mapping_invalid'
            else:
                rows = {row['host_id']: row for row in source_rows}
                if (set(rows) != {row['host_id'] for row in binding['objects']}
                        or any(rows[row['host_id']].get('instance_id') != row['instance_id']
                               for row in binding['objects'])):
                    reason = 'current_display_object_mapping_invalid'
                elif any(type(row.get('visible_get')) is not bool for row in source_rows):
                    reason = 'current_display_visibility_unknown'
                elif any(row.get(key) is not None and type(row[key]) is not bool
                         for row in source_rows for key in ('hide_get', 'hide_viewport', 'hide_render')):
                    reason = 'current_display_flags_invalid'
                elif snapshot.get('status') != 'captured':
                    reason = 'current_display_visibility_unknown'
    captured = reason is None
    identity = snapshot['sha256'] if captured else fingerprint({
        'schema': 'source-region-unknown-display-v1', 'reason': reason,
        'snapshot_sha256': actual_sha,
        'objects': [(row['host_id'], row['instance_id']) for row in binding['objects']]})
    objects = []
    for row in binding['objects']:
        current = rows.get(row['host_id'], {})
        participates = current['visible_get'] if captured else None
        objects.append({**copy.deepcopy(row), 'participates': participates,
            'reason': ('host_visible_get_true' if participates else 'host_visible_get_false') if captured else reason,
            **{key: current.get(key) if type(current.get(key)) is bool else None
               for key in ('visible_get', 'hide_get', 'hide_viewport', 'hide_render')}})
    result = {'schema': 'human-eye-source-region-display-v1',
        'status': 'captured' if captured else 'unknown', 'identity': identity,
        'scope': 'active_view_layer_effective_viewport',
        'view_layer': ({key: view_layer.get(key) if type(view_layer.get(key)) is str else None
                        for key in ('name', 'instance_id')} if type(view_layer) is dict else None),
        'participation_source': 'blender.visible_get(view_layer=captured_active_view_layer)',
        'hide_flag_scope': {'hide_get': 'captured_view_layer', 'hide_viewport': 'object_viewport',
                            'hide_render': 'object_render'},
        'participation_mask': [row['participates'] for row in objects], 'objects': objects,
        'participating_object_indices': [row['object_index'] for row in objects if row['participates'] is True],
        'excluded_object_indices': [row['object_index'] for row in objects if row['participates'] is False],
        'snapshot_sha256': snapshot['sha256'] if captured else None}
    if reason is not None:
        result['reason'] = reason
        if type(snapshot) is dict:
            result['host_status'] = snapshot.get('status') if type(snapshot.get('status')) is str else None
            result['host_reason'] = snapshot.get('reason') if type(snapshot.get('reason')) is str else None
    return result


def _checkpoint(stage):
    pass


def _interval(started):
    closed = time.perf_counter_ns()
    return {'started_ns': started, 'closed_ns': closed, 'elapsed_ns': closed - started}


def _ordered_geometry(capture, binding):
    return fingerprint([
        {'host_id': row['host_id'], 'instance_id': row['instance_id'],
         'vertices': mesh['vertices'], 'faces': mesh['faces']}
        for row, mesh in zip(binding['objects'], capture['meshes'])])


def ordered_geometry_identity(capture, binding):
    """Hash complete ordered source arrays once per fresh service capture."""
    return _ordered_geometry(capture, binding)


def _generation(binding):
    state = binding['capture_state']
    return None if state is None else {key: state[key] for key in ('instance_id', 'epoch', 'revision')}


def _source_ref(capture, binding, object_index, faces, ordered_sha):
    row = binding['objects'][object_index]
    value = {'schema': REGION_REF_SCHEMA, 'document_epoch': binding['document_epoch'],
             'host_id': row['host_id'], 'instance_id': row['instance_id'],
             'capture_generation': _generation(binding),
             'ordered_geometry_sha256': ordered_sha, 'source_triangle_indices': list(faces)}
    return {**value, 'region_id': 'source-region:' + fingerprint(value)}


def _indices(values, face_count):
    if (type(values) is not list or not values
            or any(type(index) is not int or not 0 <= index < face_count for index in values)
            or len(set(values)) != len(values)):
        raise ValueError('source_region_unique_current_triangle_indices_required')
    return tuple(sorted(values))


def _object_index(binding, selector):
    if (type(selector) is not dict or len(selector) != 1
            or not set(selector) <= {'id', 'name'}
            or any(type(value) is not str or not value for value in selector.values())):
        raise ValueError('source_region_explicit_object_selector_required')
    key = 'host_id' if 'id' in selector else 'object_name'
    value = next(iter(selector.values()))
    matches = [index for index, row in enumerate(binding['objects']) if row[key] == value]
    if len(matches) != 1:
        raise ValueError('object_not_found' if not matches else 'object_name_ambiguous')
    return matches[0]


def _world_box_source_indices(vertices, triangles, box):
    inside = ((vertices >= box['min']) & (vertices <= box['max'])).all(axis=1)
    return np.flatnonzero(inside[triangles].all(axis=1))


def resolve_region_selection(capture, region, binding, ordered_sha, check_budget, *, normalized_from=None):
    """Resolve an explicit selection to a reference on the current ordered capture."""
    object_index = _object_index(binding, region['object'])
    mesh = capture['meshes'][object_index]
    if 'world_box_m' not in region:
        faces = _indices(region['source_triangle_indices'], len(mesh['faces']))
        return _source_ref(capture, binding, object_index, faces, ordered_sha), None, None

    check_budget('before_source_region_world_box_validation')
    started = time.perf_counter_ns()
    _validate_scene(capture)
    validation = _interval(started)
    check_budget('before_source_region_world_box_selection')
    started = time.perf_counter_ns()
    if normalized_from is None:
        vertices = np.asarray(mesh['vertices'], dtype=np.float64)
        triangles = np.asarray(mesh['faces'])
    else:
        normalized = normalized_from.meshes[object_index]
        vertices, triangles = normalized.vertices, normalized.faces
    selected = _world_box_source_indices(vertices, triangles, region['world_box_m'])
    check_budget('after_source_region_world_box_selection')
    if not selected.size:
        raise ValueError('source_region_world_box_empty')
    if selected.size > MAX_SOURCE_REGION_TRIANGLES:
        raise ValueError('source_region_world_box_triangle_limit')
    reference = _source_ref(capture, binding, object_index, selected.tolist(), ordered_sha)
    return reference, _interval(started), validation


def validate_region_ref(capture, region_ref, check_budget=_checkpoint, *, _binding=None,
                        _ordered_geometry_sha256=None):
    """Validate a self-contained reference against the complete fresh capture."""
    check_budget('source_region_validate_reference')
    keys = {'schema', 'region_id', 'document_epoch', 'host_id', 'instance_id',
            'capture_generation', 'ordered_geometry_sha256', 'source_triangle_indices'}
    if type(region_ref) is not dict or set(region_ref) != keys or region_ref.get('schema') != REGION_REF_SCHEMA:
        raise ValueError('source_region_ref_schema_invalid')
    unsigned = {key: value for key, value in region_ref.items() if key != 'region_id'}
    if region_ref['region_id'] != 'source-region:' + fingerprint(unsigned):
        raise ValueError('source_region_ref_identity_mismatch')
    binding = source_binding(capture) if _binding is None else _binding
    if region_ref['document_epoch'] != binding['document_epoch']:
        raise ValueError('source_region_ref_document_epoch_changed')
    matches = [index for index, row in enumerate(binding['objects']) if row['host_id'] == region_ref['host_id']]
    if not matches:
        raise ValueError('source_region_ref_object_missing')
    object_index = matches[0]
    if binding['objects'][object_index]['instance_id'] != region_ref['instance_id']:
        raise ValueError('source_region_ref_object_instance_changed')
    if region_ref['capture_generation'] != _generation(binding):
        raise ValueError('source_region_ref_capture_generation_changed')
    ordered_sha = (_ordered_geometry(capture, binding) if _ordered_geometry_sha256 is None
                   else _ordered_geometry_sha256)
    if region_ref['ordered_geometry_sha256'] != ordered_sha:
        raise ValueError('source_region_ref_ordered_geometry_changed')
    faces = _indices(region_ref['source_triangle_indices'], len(capture['meshes'][object_index]['faces']))
    if list(faces) != region_ref['source_triangle_indices']:
        raise ValueError('source_region_ref_canonical_triangle_order_required')
    check_budget('source_region_reference_validated')
    return ordered_sha


@dataclass
class PreparedSourceRegion:
    binding: dict
    region_ref: dict
    objects: tuple
    meshes: tuple
    object_index: int
    source_triangle_indices: tuple
    source_vertex_indices: tuple
    region_mesh: object
    region_facts: dict
    source_mapping: dict
    cameras: dict
    preparation_stages: dict
    images: object = None
    observation: dict | None = None


def prepare_region(capture, query, check_budget=_checkpoint, *, _binding=None,
                   _validated_region_ref=False, _ordered_geometry_sha256=None, _normalized_from=None,
                   _scene_validation_stage=None, _camera_directions=None):
    """Prepare the selected submesh. A borrowed source must be from the same locked read selection."""
    started = time.perf_counter_ns()
    check_budget('source_region_prepare_source')
    binding = source_binding(capture) if _binding is None else _binding
    if binding['capture_scope'] != 'complete_scene_meshes':
        raise ValueError('source_region_complete_scene_required')
    if 'region_ref' in query:
        ordered_sha = (query['region_ref']['ordered_geometry_sha256'] if _validated_region_ref
                       else validate_region_ref(capture, query['region_ref'], check_budget, _binding=binding,
                                                _ordered_geometry_sha256=_ordered_geometry_sha256))
        object_index = _object_index(binding, {'id': query['region_ref']['host_id']})
        faces = tuple(query['region_ref']['source_triangle_indices'])
    else:
        ordered_sha = (_ordered_geometry(capture, binding) if _ordered_geometry_sha256 is None
                       else _ordered_geometry_sha256)
        region = query['region']
        object_index = _object_index(binding, region['object'])
        faces = _indices(region['source_triangle_indices'], len(capture['meshes'][object_index]['faces']))
    region_ref = _source_ref(capture, binding, object_index, faces, ordered_sha)
    source_stage = _interval(started)
    started = time.perf_counter_ns()
    if _scene_validation_stage is None:
        _validate_scene(capture)
        scene_validation_stage = _interval(started)
    else:
        scene_validation_stage = _scene_validation_stage
    if _normalized_from is None:
        parsed, _, scene_identity = geometry(scene_from_capture(capture), include_triangles=False)
        # Host instances disambiguate geometrically identical scene objects.
        objects = tuple((item[0], item[1], (item[2], row['host_id'], row['instance_id']), item[3])
                        for item, row in zip(parsed, binding['objects']))
        meshes = _meshes_from_objects(objects)
    else:
        objects = _normalized_from.objects
        meshes = _normalized_from.meshes
        scene_identity = _normalized_from.binding['geometry_identity']
    normalization_stage = _interval(started)
    started = time.perf_counter_ns()
    mesh = meshes[object_index]
    source_faces = mesh.faces[list(faces)]
    vertex_indices = tuple(int(index) for index in np.unique(source_faces))
    reverse_vertices = np.full(len(mesh.vertices), -1, dtype=np.int32)
    reverse_vertices[list(vertex_indices)] = np.arange(len(vertex_indices), dtype=np.int32)
    compact_faces = reverse_vertices[source_faces]
    compact_vertices = mesh.vertices[list(vertex_indices)]
    selected_object = (tuple(map(tuple, compact_vertices)), tuple(map(tuple, compact_faces)),
                       region_ref['region_id'], mesh.name)
    region_mesh = _meshes_from_objects((selected_object,))[0]
    mapping = {'index_domain': SOURCE_INDEX_DOMAIN,
               'submesh_to_source_triangle_indices': list(faces),
               'submesh_to_source_vertex_indices': list(vertex_indices),
               'triangles_source_vertices': source_faces.tolist(),
               'triangles_submesh_vertices': compact_faces.tolist()}
    region_facts = {'host_id': region_ref['host_id'], 'instance_id': region_ref['instance_id'],
                    'object_name': mesh.name, 'index_domain': SOURCE_INDEX_DOMAIN,
                    'source_triangle_indices': list(faces), 'source_vertex_indices': list(vertex_indices),
                    'triangles_source_vertices': source_faces.tolist(),
                    'vertices_world_m': compact_vertices.tolist(),
                    'bbox_min_world_m': compact_vertices.min(axis=0).tolist(),
                    'bbox_max_world_m': compact_vertices.max(axis=0).tolist()}
    mapping_stage = _interval(started)
    started = time.perf_counter_ns()
    world_bounds = [[item.vertices.min(axis=0).tolist(), item.vertices.max(axis=0).tolist()]
                    for item in meshes]
    camera_options = {} if _camera_directions is None else {'directions': _camera_directions}
    cameras = _observation_target_cameras(compact_vertices.tolist(), world_bounds, **camera_options)
    cameras.update(schema='active-coverage-source-region-cameras-v1',
                   scope='source_region_fitted_XY_whole_scene_conservative_depth')
    cameras['margin']['square_fit'] = 'selected source triangle world vertices about one common center'
    binding = copy.deepcopy(binding)
    current_display = display_state(capture, binding)
    binding.update(display_identity=current_display['identity'], image_scope=current_display)
    binding['camera_policy'].update(scope='region_fitted_viewport_full_scene_depth',
                                    region_id=region_ref['region_id'],
                                    display_scope=current_display['scope'])
    if _camera_directions is not None:
        binding['camera_policy'].update(order=list(cameras['directions']),
            directions={name: list(direction) for name, direction in _camera_directions})
    binding.pop('source_binding_sha256')
    binding['source_binding_sha256'] = fingerprint(binding)
    binding.update(ordered_geometry_sha256=ordered_sha, geometry_identity=scene_identity,
                   camera_specification=cameras, camera_identity=fingerprint(cameras))
    binding['binding_sha256'] = fingerprint(binding)
    camera_stage = _interval(started)
    check_budget('source_region_prepared')
    return PreparedSourceRegion(binding, region_ref, objects, meshes, object_index, faces,
        vertex_indices, region_mesh, region_facts, mapping, cameras,
        {'source_validation': source_stage, 'scene_validation': scene_validation_stage,
         'geometry_normalization': normalization_stage,
         'region_array_preparation': mapping_stage, 'camera_preparation': camera_stage})


def _selected_rectangle(prepared):
    """Require exactly one supported maximal directed rectangle in the source object."""
    # A rectangle's selected vertices must all lie on the same exact plane.
    vertices, faces, _, _ = prepared.objects[prepared.object_index]
    for face_index in prepared.source_triangle_indices:
        a, b, c = (vertices[index] for index in faces[face_index])
        normal = cross(subtract(b, a), subtract(c, a))
        if normal == (0, 0, 0):
            continue
        offset = dot(normal, a)
        if any(dot(normal, vertices[index]) != offset for index in prepared.source_vertex_indices):
            return None
        break

    try:
        regions, _ = partition_regions(prepared.objects, target_object_index=prepared.object_index)
    except ValueError as error:
        if str(error) != 'coincident_independent_region_identity':
            raise
        return None
    return next((region for region in regions
                 if region.triangle_indices == prepared.source_triangle_indices), None)


def _displayed_front_triangles(prepared, region, check_budget):
    """Retain only displayed, unselected triangles that can block the region plane."""
    selected = set(region.triangle_indices)
    plane = (*region.normal, -dot(region.normal, region.vertices[0]))
    mask = prepared.binding['image_scope']['participation_mask']
    triangles = []
    for object_index, (vertices, faces, _, _) in enumerate(prepared.objects):
        if not mask[object_index]:
            continue
        for triangle_index, row in enumerate(faces):
            check_budget('source_region_occluder_preparation')
            if object_index == region.object_index and triangle_index in selected:
                continue
            points = tuple(vertices[index] for index in row)
            distances = plane_distances(points, plane)
            maximum = max(distances)
            equal_depth = maximum == 0 and min(distances) == 0
            if maximum > 0 or equal_depth:
                triangle = Triangle(object_index, triangle_index, points, canonical_triangle(points))
                triangles.append((triangle, equal_depth))
    return triangles


def _classify_view(region, triangles, pose, check_budget):
    """Use the exact M4 screen/frustum/strict-nearer tests for this one selection."""
    direction = vector(pose['direction_rational'])
    facing = dot(region.normal, direction)
    if facing <= 0:
        return {'status': 'back_facing' if facing < 0 else 'edge_on'}
    planes = camera_planes(pose)
    if not inside_frustum(region.vertices, planes):
        return {'status': 'outside_frustum'}
    basis = screen_basis(direction)
    polygon = project(region.vertices, basis)
    if signed_area(polygon) < 0:
        polygon = tuple(reversed(polygon))
    region_bounds = bounds(polygon)
    tied = None
    for triangle, equal_depth in triangles:
        check_budget('source_region_view_occlusion')
        screen = project(triangle.vertices, basis)
        if not bounds_overlap(region_bounds, bounds(screen)):
            continue
        # Equal-depth overlap lies on the in-frustum region plane. A real
        # raster winner at the tie does not prove that the patch owns it.
        shadow = screen if equal_depth else triangle_shadow(triangle, region, basis, planes, screen)
        if len(shadow) < 3 or not signed_area(shadow):
            continue
        overlap = clip_convex(shadow, polygon)
        if not overlap:
            continue
        area = abs(signed_area(overlap))
        if not area:
            continue
        source = {'object_index': triangle.object_index,
                  'source_triangle_index': triangle.triangle_index,
                  'overlap_area_screen_exact': str(area)}
        if not equal_depth:
            return {'status': 'positive_area_occlusion', 'first_blocker': source}
        if tied is None:
            tied = source
    if tied is not None:
        return {'status': 'equal_depth_ownership_unknown', 'first_tie': tied}
    return {'status': 'complete'}


def _capture_region_frame(prepared, view, geometry_status, image_scope, work, stages,
                          construction_callback, check_budget, *, sampled_pixel=False,
                          primary_source_triangle_index=None, _verified_frame_callback=None):
    if primary_source_triangle_index is not None and (
            not sampled_pixel or primary_source_triangle_index not in prepared.source_triangle_indices):
        raise ValueError('source_region_primary_source_not_in_selection')
    check_budget('source_region_before_frame')
    started = time.perf_counter_ns()
    if construction_callback is not None:
        construction_callback(view)
    work['raster_attempts'] += 1
    frame = prepared.images.render_view(view)
    work['raster_completed'] += 1
    frame['host_binding_sha256'] = prepared.binding['binding_sha256']
    frame['source_revision'] = prepared.binding['scene_revision']
    frame['image_ref'] = 'source-region-image:' + fingerprint((
        prepared.region_ref['region_id'], frame['frame_identity'], frame['image_sha256']))
    stages['render_and_publish_' + view] = _interval(started)
    check_budget('source_region_after_frame')

    started = time.perf_counter_ns()
    buffers = prepared.images.validate_frame(frame, _diagnostics=work)
    if 'triangle_ids' not in buffers:
        raise ValueError('source_region_actual_triangle_owner_required')
    offset = int(prepared.images._patch_mapping['arrays']['face_patch_offsets'][prepared.object_index])
    selected = np.asarray(prepared.source_triangle_indices, dtype=np.int32) + offset
    mask = np.isin(buffers['triangle_ids'], selected)
    if sampled_pixel:
        mask &= buffers['owners'] == prepared.object_index
    if primary_source_triangle_index is not None:
        mask &= np.isfinite(buffers['depth'])
    visible = sorted(int(index) - offset for index in np.unique(buffers['triangle_ids'][mask]))
    y, x = np.nonzero(mask)
    samples = len(x)
    visibility = {'status': 'observed_samples', 'view_name': view,
        'visible_source_triangle_indices': visible,
        'unseen_source_triangle_indices': sorted(set(prepared.source_triangle_indices) - set(visible)),
        'selected_surface_pixels': samples,
        'visible_pixel_bounds': [int(x.min()), int(y.min()), int(x.max()), int(y.max())] if samples else None,
        'complete_witness': None, 'visibility_scope': 'actual_frame_source_triangle_samples',
        'unknown': ['complete_surface_visibility'], 'image_ref': frame['image_ref'],
        'frame_identity': frame['frame_identity'], 'image_scope': copy.deepcopy(image_scope),
        'selected_source_triangle_count': len(prepared.source_triangle_indices),
        'selected_object_participates': image_scope['participation_mask'][prepared.object_index]}
    if primary_source_triangle_index is not None:
        visibility['primary_surface_pixels'] = int(np.count_nonzero(
            mask & (buffers['triangle_ids'] == offset + primary_source_triangle_index)))
    if sampled_pixel and samples:
        row, column = int(y[0]), int(x[0])
        visibility['sampled_pixel'] = {'row': row, 'column': column,
            'source_triangle_index': int(buffers['triangle_ids'][row, column]) - offset}
    if not samples:
        visibility.update(status='unknown', reason=(
            'selected_region_not_displayed' if not visibility['selected_object_participates']
            else 'selected_region_displayed_without_pixels'))
    if geometry_status is not None:
        visibility['geometry_status'] = geometry_status
    if geometry_status == 'complete':
        # Disjoint selected-region ownership treats neighboring triangles on
        # the same object as outside the selected region, using the original RGB.
        contrast = int(np.count_nonzero(mask & _contrasting_boundaries(buffers['color'], mask)))
        visibility['contrasting_boundary_pixels'] = contrast
        if samples >= _MIN_SURFACE_PIXELS and contrast >= _MIN_BOUNDARY_PIXELS:
            visibility['unknown'] = []
            visibility['complete_witness'] = {
                'view_name': view, 'image_ref': frame['image_ref'], 'frame_identity': frame['frame_identity'],
                'geometry_status': geometry_status, 'selected_surface_pixels': samples,
                'contrasting_boundary_pixels': contrast, 'minimum_surface_pixels': _MIN_SURFACE_PIXELS,
                'minimum_boundary_pixels': _MIN_BOUNDARY_PIXELS,
                'minimum_rgb_boundary_contrast': _MIN_RGB_CONTRAST,
            }
        elif samples:
            visibility['reason'] = 'selected_region_boundary_or_surface_pixels_insufficient'
    stages['frame_validation_and_selected_pixels_' + view] = _interval(started)
    if _verified_frame_callback is not None:
        _verified_frame_callback(frame, buffers)
    for destination, key in (('PNG_bytes', 'PNG_bytes'), ('NPZ_bytes', 'compressed_array_file_bytes'),
                             ('array_payload_bytes', 'array_payload_bytes')):
        work[destination] += frame[key]
    work['local_verified_images'] += 1
    work['temporary_encoded_archive_bytes'] += frame.get('temporary_encoded_archive_bytes', 0)
    return {key: value for key, value in frame.items() if key != 'buffers'}, visibility


def _region_image_store(prepared, directory, image_scope):
    return SceneObservationImages(prepared.objects, prepared.cameras, directory,
        scene_identity=prepared.binding['geometry_identity'],
        candidate_identity=prepared.binding['camera_identity'],
        display_identity=prepared.binding['display_identity'],
        object_mask=tuple(image_scope['participation_mask']), image_scope=image_scope,
        _prepared_meshes=prepared.meshes, _measure_stages=True, _reuse_published_payload=True)


def _observe_displayed_region(prepared, directory, image_scope, work, stages,
                               construction_callback, check_budget):
    check_budget('source_region_before_frame')
    mask = tuple(image_scope['participation_mask'])
    prepared.images = _region_image_store(prepared, directory, image_scope)
    started = time.perf_counter_ns()
    region = _selected_rectangle(prepared) if mask[prepared.object_index] else None
    stages['source_region_rectangle_selection'] = _interval(started)
    if region is None:
        view = 'SCENE'
        participates = mask[prepared.object_index]
        if participates:
            started = time.perf_counter_ns()
            view, votes = select_sparse_attention_view(prepared.meshes, prepared.cameras['views'],
                object_mask=mask, object_index=prepared.object_index,
                source_triangle_indices=prepared.source_triangle_indices, check_budget=check_budget)
            work['sparse_view_probe_views'] = len(votes)
            stages['source_region_sparse_view_selection'] = {**_interval(started), 'votes': votes,
                                                               'chosen_view': view}
        frame, visibility = _capture_region_frame(prepared, view, None, image_scope, work, stages,
                                                   construction_callback, check_budget,
                                                   sampled_pixel=participates)
        stages['frame_validation_and_selected_pixels'] = stages.pop('frame_validation_and_selected_pixels_' + view)
        return frame, visibility, [], []

    started = time.perf_counter_ns()
    triangles = _displayed_front_triangles(prepared, region, check_budget)
    stages['source_region_occluder_preparation'] = _interval(started)
    attempts, constructed = [], []
    chosen = None
    for pose in prepared.cameras['views']:
        check_budget('source_region_before_view_selection')
        view = pose['name']
        started = time.perf_counter_ns()
        classification = _classify_view(region, triangles, pose, check_budget)
        stages['source_region_view_selection_' + view] = _interval(started)
        geometry_status = classification['status']
        row = {'view_name': view, **classification, 'constructed': False}
        attempts.append(row)
        if geometry_status != 'complete':
            continue
        frame, visibility = _capture_region_frame(prepared, view, geometry_status, image_scope, work, stages,
                                                  construction_callback, check_budget)
        constructed.append(frame)
        row.update(constructed=True, frame_identity=frame['frame_identity'],
                   selected_surface_pixels=visibility['selected_surface_pixels'],
                   contrasting_boundary_pixels=visibility['contrasting_boundary_pixels'])
        if visibility['complete_witness'] is not None:
            return frame, visibility, attempts, constructed
        if chosen is None or visibility['selected_surface_pixels'] > chosen[1]['selected_surface_pixels']:
            chosen = frame, visibility
    if chosen is not None:
        return chosen[0], chosen[1], attempts, constructed
    # Retain the legacy sample only when no registered view can establish
    # complete geometry. It remains a real charged frame, never a witness.
    scene = next(row for row in attempts if row['view_name'] == 'SCENE')
    frame, visibility = _capture_region_frame(prepared, 'SCENE', scene['status'], image_scope, work, stages,
                                              construction_callback, check_budget)
    scene.update(constructed=True, sample_only=True, frame_identity=frame['frame_identity'],
                 selected_surface_pixels=visibility['selected_surface_pixels'])
    return frame, visibility, attempts, [frame]


def observe_region(prepared, directory, *, include_image, construction_callback=None,
                   check_budget=_checkpoint):
    """Observe source samples using the captured view layer's displayed meshes."""
    if type(include_image) is not bool:
        raise ValueError('include_image_must_be_boolean')
    work = {'raster_attempts': 0, 'raster_completed': 0, 'frame_reuses': 0,
            'PNG_bytes': 0, 'NPZ_bytes': 0, 'array_payload_bytes': 0,
            'local_verified_images': 0, 'frame_array_decodes': 0, 'fresh_payload_reuses': 0,
            'temporary_encoded_archive_bytes': 0}
    if include_image and prepared.observation is not None:
        result = copy.deepcopy(prepared.observation)
        work['frame_reuses'] = len(result['frames'])
        if 'sparse_view_probe_views' in result['work']:
            work['sparse_view_probe_views'] = 0
        result.update(work=work, stages={})
        return result
    frames, stages = [], {}
    visibility = {'status': 'unknown', 'reason': 'image_not_requested',
                  'visible_source_triangle_indices': [],
                  'unseen_source_triangle_indices': list(prepared.source_triangle_indices),
                  'selected_surface_pixels': 0, 'complete_witness': None,
                  'visibility_scope': 'actual_frame_source_triangle_samples'}
    image_scope = prepared.binding['image_scope']
    visibility.update(selected_source_triangle_count=len(prepared.source_triangle_indices),
                      selected_object_participates=image_scope['participation_mask'][prepared.object_index])
    if include_image and image_scope['status'] != 'captured':
        visibility.update(reason=image_scope['reason'], image_scope=copy.deepcopy(image_scope),
                          unknown=['current_viewport_image', 'complete_surface_visibility'])
    attempts, constructed = [], []
    if include_image and image_scope['status'] == 'captured':
        frame, visibility, attempts, constructed = _observe_displayed_region(
            prepared, directory, image_scope, work, stages, construction_callback, check_budget)
        frames.append(frame)
    check_budget('source_region_before_observation_result')
    insufficient = include_image and visibility['status'] == 'unknown'
    result = {'schema': 'human-eye-source-region-observation-v1', 'result_kind': 'source_region',
              'status': 'partial' if insufficient else 'complete',
              'observation_status': ('evidence_insufficient' if insufficient else
                                     'locally_observed' if include_image else 'image_not_requested'),
              'binding': copy.deepcopy(prepared.binding), 'region_ref': copy.deepcopy(prepared.region_ref),
              'facts': {'region': copy.deepcopy(prepared.region_facts), 'visibility': visibility},
              'source_mapping': copy.deepcopy(prepared.source_mapping),
              'frames': frames, 'work': work, 'stages': stages,
              'image_delivery': {'local_verified': len(frames), 'mcp_content_constructed': 0,
                                 'external_consumer_verified': False},
              'read_only': True, 'execution_authority': False}
    if attempts:
        result.update(view_attempts=attempts, constructed_frames=constructed)
    result['generation_work'] = copy.deepcopy(work)
    result['generation_stages'] = copy.deepcopy(stages)
    if include_image:
        prepared.observation = copy.deepcopy(result)
    return result


def evidence_region_selection(reply, capture, binding, display):
    """Resolve only saved first-layer witnesses against a second, same-generation capture."""
    whole = reply['binding']
    state = whole.get('capture_state')
    if (whole.get('scope') != 'whole_shape_visible_meshes'
            or whole.get('document_epoch') != binding['document_epoch']
            or type(state) is not dict or set(state) != {'instance_id', 'epoch', 'revision', 'selection_key'}
            or _generation(whole) != _generation(binding)):
        raise ValueError('whole_shape_closeup_capture_changed')
    if display['status'] != 'captured' or whole.get('display_sha256') != display['snapshot_sha256']:
        raise ValueError('whole_shape_closeup_display_changed')
    source_id, source_uid = reply['source_object_id'], reply['source_uid']
    index = _object_index(binding, {'id': source_id})
    if (source_uid != binding['objects'][index]['instance_id']
            or not display['participation_mask'][index]):
        raise ValueError('whole_shape_closeup_object_changed')
    scale, height = reply['scene_units_to_m'], reply['whole_object_height_scene_units']
    if any(type(value) not in (float, int) or not math.isfinite(value) or value <= 0
           for value in (scale, height)):
        raise ValueError('whole_shape_closeup_invalid_source_scale')
    mesh = capture['meshes'][index]
    region = reply['region']
    selected = set()
    for key in ('witnesses', 'same_surface_other_views'):
        sources = region.get(key)
        if type(sources) is not list:
            raise ValueError('whole_shape_closeup_invalid_witnesses')
        for witness in sources:
            if type(witness) is not dict or witness.get('status') != 'verified_visible_native_surface':
                raise ValueError('whole_shape_closeup_unverified_witness')
            triangle = witness.get('triangle')
            if (witness.get('source_object_id') != source_id or witness.get('source_uid') != source_uid
                    or type(triangle) is not int or not 0 <= triangle < len(mesh['faces'])):
                raise ValueError('whole_shape_closeup_source_triangle_changed')
            vertices = mesh['faces'][triangle]
            if vertices != witness.get('vertices'):
                raise ValueError('whole_shape_closeup_source_vertices_changed')
            world = np.asarray([mesh['vertices'][vertex] for vertex in vertices], dtype=np.float64)
            bary = np.asarray(witness.get('barycentric'), dtype=np.float64)
            previous_point = np.asarray(witness.get('xyz_world'), dtype=np.float64) * scale
            if (bary.shape != (3,) or previous_point.shape != (3,) or not np.isfinite(world).all()
                    or not np.isfinite(bary).all()
                    or not np.isfinite(previous_point).all() or bary.min() < -.001
                    or abs(bary.sum() - 1.) > 1e-9
                    or np.linalg.norm(bary @ world - previous_point) > max(height * 2e-5, 1e-7) * scale):
                raise ValueError('whole_shape_closeup_world_witness_changed')
            selected.add(triangle)
    if not selected:
        raise ValueError('whole_shape_closeup_verified_samples_required')
    return {'object': {'id': source_id}, 'source_triangle_indices': sorted(selected)}


def evidence_closeup_anchor(prepared, reply, result, check_budget):
    """Find a current selected owner in the declared full-scene raster."""
    started = time.perf_counter_ns()
    visibility = result['facts']['visibility']
    if visibility['selected_surface_pixels'] <= 0 or len(result['frames']) != 1:
        return None
    frame, = result['frames']
    if (frame['frame_identity'] != visibility['frame_identity'] or frame['image_ref'] != visibility['image_ref']
            or frame['host_binding_sha256'] != prepared.binding['binding_sha256']):
        raise ValueError('whole_shape_closeup_frame_source_mismatch')
    check_budget('before_whole_shape_closeup_anchor')
    buffers = prepared.images.validate_frame(frame, _diagnostics=result['work'])
    triangles, owners, depth = (buffers[key] for key in ('triangle_ids', 'owners', 'depth'))
    offset = int(prepared.images._patch_mapping['arrays']['face_patch_offsets'][prepared.object_index])
    visible = visibility['visible_source_triangle_indices']
    if not set(visible).issubset(prepared.source_triangle_indices):
        raise ValueError('whole_shape_closeup_visible_triangle_outside_region')
    selected = offset + np.asarray(visible, dtype=np.int32)
    valid = ((owners == prepared.object_index) & np.isin(triangles, selected)
             & np.isfinite(depth) & (depth > 0.))
    if not np.any(valid):
        return None
    height, width = valid.shape
    # Prefer the interior of a single source triangle for independent ray checks.
    interior = valid[1:-1, 1:-1].copy()
    middle = triangles[1:-1, 1:-1]
    for adjacent in (triangles[:-2, 1:-1], triangles[2:, 1:-1],
                     triangles[1:-1, :-2], triangles[1:-1, 2:]):
        interior &= middle == adjacent
    if np.any(interior):
        row, column = np.unravel_index(np.argmax(interior), interior.shape)
        row, column = int(row + 1), int(column + 1)
    else:
        row, column = (int(i) for i in np.unravel_index(np.argmax(valid), valid.shape))
    pose = frame['pose']
    meters_per_pixel = pose['m_per_pixel']
    source_view = reply['registered_views'][str(reply['region']['yaw'])]
    whole_meters_per_pixel = source_view['world_step_per_pixel'] * reply['scene_units_to_m']
    if (pose['size_px'] != [width, height] or not math.isfinite(meters_per_pixel)
            or not 0 < meters_per_pixel < whole_meters_per_pixel):
        raise ValueError('whole_shape_closeup_not_finer_than_registered_view')
    result['stages']['evidence_closeup_anchor'] = _interval(started)
    check_budget('after_whole_shape_closeup_anchor')
    return {'evidence_ref': reply['region']['evidence_ref'], 'image_kind': 'original_geometric_raster',
            'meters_per_pixel': meters_per_pixel, 'whole_shape_meters_per_pixel': whole_meters_per_pixel,
            'anchor': {'row': row, 'column': column, 'width': width, 'height': height,
                       'source_triangle_index': int(triangles[row, column]) - offset,
                       'view_name': visibility['view_name'], 'frame_identity': frame['frame_identity'],
                       'image_ref': frame['image_ref']}}



def _subtract(left, right):
    return tuple(a - b for a, b in zip(left, right))


def _dot(left, right):
    return sum(a * b for a, b in zip(left, right))


def _cross(left, right):
    return (left[1] * right[2] - left[2] * right[1],
            left[2] * right[0] - left[0] * right[2],
            left[0] * right[1] - left[1] * right[0])


def _contains_exact(point, triangle):
    points, normal, squared, _, _ = triangle
    delta = _subtract(point, points[0])
    if not squared:
        if len(points) == 1:
            return point == points[0]
        edge = _subtract(points[1], points[0])
        return (not any(_cross(delta, edge)) and 0 <= _dot(delta, edge) <= _dot(edge, edge))
    if _dot(delta, normal):
        return False
    u = _dot(_cross(_subtract(points[2], points[0]), normal), delta)
    v = _dot(_cross(normal, _subtract(points[1], points[0])), delta)
    return u >= 0 and v >= 0 and u + v <= squared


def _witness_sources(holder, side, triangle_indices, vertex_indices, check_budget):
    points = holder.get('witness_points')
    if points is None:
        return {'status': 'unknown', 'reason': 'exact_surface_witness_unavailable'}
    point = points[side]
    triangles = holder['pair'][4][side]
    memberships = []
    for index, triangle in enumerate(triangles):
        check_budget('source_region_witness_source_membership')
        if _contains_exact(point, triangle):
            memberships.append(index)
    coordinates = holder['coordinates'][side]
    vertices = [int(vertex_indices[index]) for index, value in coordinates.items() if value == point]
    return {'status': 'measured', 'exact_membership': True,
            'source_triangle_indices': [int(triangle_indices[index]) for index in memberships],
            'source_vertex_indices': vertices, 'index_domain': SOURCE_INDEX_DOMAIN}


def _measure_region_surfaces(left, right, triangle_indices, vertex_indices, check_budget, diagnostics,
                             *, retain_witness_triangles=False):
    diagnostics['surface_pair_count'] += 1
    holder, surface_work = {}, {}
    measured = measure_surface_proximity(left, right, check_budget,
        diagnostics=surface_work, _prepared_holder=holder, retain_witness_triangles=retain_witness_triangles)
    diagnostics['surface_work'] = surface_work
    witness = {
        'a': _witness_sources(holder, 0, triangle_indices, vertex_indices, check_budget),
        'b': _witness_sources(holder, 1, range(len(right.faces)), range(len(right.vertices)), check_budget)}
    diagnostics['source_membership_triangle_tests'] = (
        len(left.faces) + len(right.faces) if 'witness_points' in holder else 0)
    return {'surface': measured, 'nearest_witness_source': witness}


def _selective_digest(value):
    return (type(value) is str and len(value) == 64
            and all(char in '0123456789abcdef' for char in value))


def _selective_string(value):
    return type(value) is str and bool(value) and len(value.encode('utf8')) <= 256


def _selective_number(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value) and float(value) == value
    except OverflowError:
        return False


def _selective_mesh_arrays(mesh, check_budget):
    vertices, faces = mesh.get('vertices'), mesh.get('faces')
    if type(vertices) is not list or not vertices or type(faces) is not list or not faces:
        raise ValueError('selective_source_region_mesh_arrays_required')
    for index, row in enumerate(vertices):
        if index % 256 == 0:
            check_budget('selective_source_region_mesh_vertices')
        if type(row) is not list or len(row) != 3 or not all(map(_selective_number, row)):
            raise ValueError('selective_source_region_mesh_vertex_invalid')
    for index, row in enumerate(faces):
        if index % 256 == 0:
            check_budget('selective_source_region_mesh_faces')
        if (type(row) is not list or len(row) != 3
                or any(type(vertex) is not int or not 0 <= vertex < len(vertices) for vertex in row)):
            raise ValueError('selective_source_region_mesh_face_invalid')
    return vertices, faces


def _validate_selective_capture(capture, target, reference, box, host_sha, check_budget):
    if (type(capture) is not dict or set(capture) !=
            {'schema', 'binding', 'region', 'reference', 'payload_sha256', 'work', 'stages'}
            or capture['schema'] != 'human-eye-selective-source-region-capture-v1'):
        raise ValueError('selective_source_region_capture_schema')
    binding = capture['binding']
    if (type(binding) is not dict or set(binding) != {
            'capture_scope', 'document_epoch', 'host_source_sha256', 'target_selector', 'reference_selector',
            'world_box_m', 'target', 'reference', 'unit', 'coordinate_frame', 'source_frame', 'world_matrices'}
            or binding['capture_scope'] != 'selected_source_region_and_reference'
            or not _selective_digest(binding['document_epoch'])
            or not _selective_digest(host_sha) or binding['host_source_sha256'] != host_sha
            or binding['unit'] != 'm' or binding['coordinate_frame'] != 'world'
            or binding['target_selector'] != target or binding['reference_selector'] != reference):
        raise ValueError('selective_source_region_capture_binding')
    captured_box = _source_region_world_box(binding['world_box_m'])
    expected_box = _source_region_world_box(box)
    if any(a.hex() != b.hex() for key in ('min','max')
           for a,b in zip(captured_box[key],expected_box[key],strict=True)):
        raise ValueError('selective_source_region_box_binding')
    for key, selector in (('target', target), ('reference', reference)):
        identity = binding[key]
        field = 'object_id' if 'id' in selector else 'name'
        if (type(identity) is not dict or set(identity) != {'object_id', 'name', 'instance_id'}
                or not all(map(_selective_string, identity.values()))
                or identity[field] != next(iter(selector.values()))):
            raise ValueError('selective_source_region_object_binding')
    if any(binding['target'][key] == binding['reference'][key] for key in ('object_id', 'instance_id')):
        raise ValueError('selective_source_region_distinct_objects_required')
    frame = binding['source_frame']
    if (type(frame) is not dict or set(frame) != {'frame', 'subframe', 'scale_length', 'view_layer'}
            or type(frame['frame']) is not int or not _selective_number(frame['subframe'])
            or not _selective_number(frame['scale_length']) or frame['scale_length'] <= 0
            or not _selective_string(frame['view_layer'])):
        raise ValueError('selective_source_region_frame_binding')
    matrices = binding['world_matrices']
    if (type(matrices) is not dict or set(matrices) != {'target', 'reference'}
            or any(type(matrix) is not list or len(matrix) != 4 or any(
                type(row) is not list or len(row) != 4 or not all(map(_selective_number, row))
                for row in matrix) for matrix in matrices.values())):
        raise ValueError('selective_source_region_transform_binding')

    region, whole = capture['region'], capture['reference']
    if (type(region) is not dict or set(region) != {'vertices', 'faces', 'source_triangle_indices',
            'source_vertex_indices', 'source_triangle_vertices', 'source_triangle_count', 'source_vertex_count'}
            or type(whole) is not dict or set(whole) != {'vertices', 'faces'}):
        raise ValueError('selective_source_region_mesh_schema')
    vertices, faces = _selective_mesh_arrays(region, check_budget)
    ref_vertices, ref_faces = _selective_mesh_arrays(whole, check_budget)
    rows, vertex_rows = region['source_triangle_indices'], region['source_vertex_indices']
    for mapping, total, length in ((rows, region['source_triangle_count'], len(faces)),
                                   (vertex_rows, region['source_vertex_count'], len(vertices))):
        if (type(total) is not int or type(mapping) is not list or len(mapping) != length
                or any(type(row) is not int or not 0 <= row < total for row in mapping)
                or any(left >= right for left, right in zip(mapping, mapping[1:]))):
            raise ValueError('selective_source_region_source_order_or_range')
    if (len(faces) > MAX_SOURCE_REGION_TRIANGLES
            or len({index for face in faces for index in face}) != len(vertices)
            or any(not low <= coordinate <= high for point in vertices
                   for low, coordinate, high in zip(box['min'], point, box['max']))):
        raise ValueError('selective_source_region_incomplete_compact_box')
    original_faces = region['source_triangle_vertices']
    if (type(original_faces) is not list or len(original_faces) != len(faces)
            or any(type(row) is not list or len(row) != 3 or any(type(index) is not int for index in row)
                   or row != [vertex_rows[index] for index in face]
                   for row, face in zip(original_faces, faces))):
        raise ValueError('selective_source_region_source_vertices_mismatch')
    if (not _selective_digest(capture['payload_sha256']) or capture['payload_sha256'] != _host_digest(
            {key: capture[key] for key in ('schema', 'binding', 'region', 'reference')})):
        raise ValueError('selective_source_region_payload_digest_mismatch')
    _validate_selective_capture_work(capture, region, vertices, faces, ref_vertices, ref_faces)
    check_budget('selective_source_region_capture_validated')


def _validate_selective_capture_work(capture, region, vertices, faces, ref_vertices, ref_faces):
    work = capture['work']
    reason = 'selective_source_region_capture_accounting'
    if (type(work) is not dict or type(work.get('candidate_objects')) is not int
            or work['candidate_objects'] < 2 or type(capture['stages']) is not dict):
        raise ValueError(reason)
    reused = work.get('connector_reused_payload', False)
    mode = work.get('mode', 'uncached_capture')
    if (type(reused) is not bool or mode not in ('resident_capture','uncached_capture','lease_hit')
            or reused != (mode == 'lease_hit')):
        raise ValueError(reason)

    source_counts = (region['source_vertex_count'],region['source_triangle_count'])
    ref_counts = (len(ref_vertices),len(ref_faces))
    expanded = [work.get(name) for name in ('expanded_objects','expanded_vertices','expanded_triangles')]
    total = (source_counts[0] + ref_counts[0],source_counts[1] + ref_counts[1])
    valid_expansions = ((0,0,0),) if reused else (
        ((2,*total),) if mode == 'uncached_capture' else ((0,0,0),(1,*source_counts),(1,*ref_counts),(2,*total)))
    counts = {
        'transmitted_objects': 0 if reused else 2,
        'transmitted_vertices': 0 if reused else len(vertices) + len(ref_vertices),
        'transmitted_triangles': 0 if reused else len(faces) + len(ref_faces),
        'private_cache_retained_objects': 0,
    }
    if 'mode' in work:
        counts.update(box_vertices_scanned=0 if reused else source_counts[0],
                      box_triangles_scanned=0 if reused else source_counts[1])
    if reused:
        counts.update(to_mesh=0,triangulations=0,world_transforms=0,world_vertices_transformed=0)
    if (any(type(value) is not int for value in expanded) or tuple(expanded) not in valid_expansions
            or any(type(work.get(key)) is not int or work[key] != value for key,value in counts.items())):
        raise ValueError(reason)


def measure_selective_region(capture, target, reference, box, host_sha, check_budget=_checkpoint):
    """Measure two privately scoped meshes without issuing a full-scene reference."""
    started = time.perf_counter_ns()
    _validate_selective_capture(capture, target, reference, box, host_sha, check_budget)
    validation = _interval(started)
    binding, region, whole = (capture[key] for key in ('binding', 'region', 'reference'))
    started = time.perf_counter_ns()
    left, right = _meshes_from_objects(tuple(
        (mesh['vertices'], mesh['faces'], (capture['payload_sha256'], key), binding[key]['name'])
        for key, mesh in (('target', region), ('reference', whole))))
    preparation = _interval(started)
    rows, vertices = region['source_triangle_indices'], region['source_vertex_indices']
    work = {'surface_pair_count': 0, 'surface_pair_cache_hit': False}
    started = time.perf_counter_ns()
    value = _measure_region_surfaces(left, right, rows, vertices, check_budget, work,
                                     retain_witness_triangles=True)
    measurement = _interval(started)
    result = {
        'schema': 'human-eye-selective-source-region-measurement-v1', 'status': 'complete',
        'binding': copy.deepcopy(binding), 'payload_sha256': capture['payload_sha256'],
        'reference': dict(binding['reference']),
        'measurement_scope': 'complete_selected_source_triangle_union_to_reference_triangle_surface',
        'facts': {'surface_proximity': _surface_proximity_fact(value['surface'])},
        'source_mapping': {
            'region': {
                'index_domain': SOURCE_INDEX_DOMAIN,
                'submesh_to_source_triangle_indices': rows,
                'submesh_to_source_vertex_indices': vertices,
                'triangles_source_vertices': region['source_triangle_vertices'],
                'triangles_submesh_vertices': region['faces'],
            },
            'nearest_witness': value['nearest_witness_source'],
        },
        'frames': [], 'read_only': True, 'execution_authority': False,
        'work': {'host_capture': dict(capture['work']), 'task_query': work, 'raster_attempts': 0},
        'stages': {'host_capture': dict(capture['stages']), 'capture_validation': validation,
                   'region_array_preparation': preparation, 'task_measurement': measurement},
    }
    surface = value['surface']
    exact = surface.get('exact_witness_triangles')
    winner = surface.get('witness_triangle_indices') if exact is None else exact['indices']
    if winner is not None:
        a, b = winner
        result['witness_provenance'] = {'source_triangle_a': rows[a], 'source_triangle_b': b}
        if exact is not None:
            result['witness_provenance']['exact_points_m'] = exact['points_m']
    return result


def validate_scoped_measurement_arguments(arguments):
    """Admit only an explicit, image-free closed-box measurement request."""
    if arguments.get('include_image') is not False:
        raise ValueError('source_region_measurement requires include_image=false')
    if set(arguments) - {'query', 'include_image', 'session_id', 'response_detail'}:
        raise ValueError('source_region_measurement contains unsupported arguments')
    query = arguments.get('query')
    if (type(query) is not dict or query.get('mode') != 'source_region_measurement'
            or set(query) != {'mode', 'region', 'reference', 'requested_facts'}
            or type(query['region']) is not dict or set(query['region']) != {'object', 'world_box_m'}):
        raise ValueError('source_region_measurement requires a region object and world_box_m')
    selected = validate_source_region_query({**query, 'mode': 'source_region'})
    if selected['region']['object'] == selected['reference']:
        raise ValueError('source_region_measurement requires two distinct objects')
    return selected


def project_scoped_measurement(value, query):
    """Publish the verified measurements without exposing a private capture or a full-scene reference."""
    if (value.get('status') != 'complete' or value.get('frames') != []
            or value.get('schema') != 'human-eye-selective-source-region-measurement-v1'
            or value.get('read_only') is not True or value.get('execution_authority') is not False):
        raise ValueError('source_region_measurement_current_capture_unavailable')

    binding = value['binding']
    box = query['region']['world_box_m']
    captured_box = _source_region_world_box(binding.get('world_box_m'))
    if (binding.get('capture_scope') != 'selected_source_region_and_reference'
            or binding.get('target_selector') != query['region']['object']
            or binding.get('reference_selector') != query['reference']
            or binding.get('coordinate_frame') != 'world' or binding.get('unit') != 'm'
            or any(a.hex() != b.hex() for key in ('min', 'max') for a, b in zip(
                captured_box[key], box[key], strict=True))):
        raise ValueError('source_region_measurement_capture_scope_mismatch')

    fact = value['facts']['surface_proximity']
    if fact.get('status') != 'measured' or fact.get('witness_status') != 'measured':
        raise ValueError(fact.get('reason') or 'source_region_measurement_witness_unavailable')
    measured = fact['value']
    direction_status = fact['direction_status']
    distance = measured['distance_m']
    nearest = measured['nearest_witness']
    if (distance > 0 and direction_status != 'measured'
            or distance == 0 and direction_status != 'not_applicable'):
        raise ValueError('source_region_measurement_direction_unavailable')

    provenance = value.get('witness_provenance', {})
    mapping = value['source_mapping']
    witness_evidence = {}
    for side in ('a', 'b'):
        sources = mapping['nearest_witness'][side]
        key = f'source_triangle_{side}'
        row = provenance.get(key)
        if (type(row) is not int or sources.get('exact_membership') is not True
                or sources.get('index_domain') != SOURCE_INDEX_DOMAIN
                or row not in sources['source_triangle_indices']):
            raise ValueError('source_region_measurement_witness_source_unavailable')
        witness_evidence[key] = row
    if 'exact_points_m' in provenance:
        witness_evidence['exact_points_m'] = provenance['exact_points_m']
    return {
        'schema': 'human-eye-source-region-scoped-measurement-v1', 'status': 'complete',
        'measurement_scope': value['measurement_scope'], 'coordinate_frame': 'world', 'unit': 'm',
        'world_box_m': box, 'region_object': binding['target'], 'reference_object': binding['reference'],
        'selected_triangle_count': len(mapping['region']['submesh_to_source_triangle_indices']),
        'distance_m': distance, 'direction_a_to_b': nearest['direction_a_to_b'],
        'direction_status': direction_status, 'point_a_m': nearest['a'], 'point_b_m': nearest['b'],
        'source_triangle_index_domain': SOURCE_INDEX_DOMAIN, 'read_only': True, **witness_evidence,
    }


def measure_region(prepared, reference, cache, check_budget=_checkpoint, diagnostics=None):
    """Run the existing triangle-surface solver on the complete selected union."""
    diagnostics = {} if diagnostics is None else diagnostics
    index = _object_index(prepared.binding, reference)
    row = prepared.binding['objects'][index]
    reference_binding = {'object_id': row['host_id'], 'name': row['object_name'],
                         'instance_id': row['instance_id'], 'object_index': index}
    right = prepared.meshes[index]
    diagnostics.update(surface_pair_count=0, surface_pair_cache_hit=False)
    started = time.perf_counter_ns()

    def compute():
        return _measure_region_surfaces(prepared.region_mesh, right, prepared.source_triangle_indices,
                                        prepared.source_vertex_indices, check_budget, diagnostics)

    parameters = {'region_ref': prepared.region_ref, 'reference': reference_binding,
                  'source_binding_sha256': prepared.binding['source_binding_sha256'],
                  'unit': 'm', 'coordinate_frame': 'world'}
    if cache is None:
        value = compute()
    else:
        value, diagnostics['surface_pair_cache_hit'] = cache.pair_measurement(
            prepared.region_mesh, right, compute, parameters=parameters,
            algorithm_version='source-region-surface-proximity-v1')
    diagnostics['stages'] = {'surface_measurement_and_mapping': _interval(started)}
    return {'schema': 'human-eye-source-region-measurement-v1', 'status': 'complete',
            'region_ref': copy.deepcopy(prepared.region_ref), 'reference': reference_binding,
            'measurement_scope': 'complete_selected_source_triangle_union_to_reference_triangle_surface',
            'facts': {'surface_proximity': _surface_proximity_fact(value['surface'])},
            'source_mapping': {'region': copy.deepcopy(prepared.source_mapping),
                               'nearest_witness': value['nearest_witness_source']},
            'binding': copy.deepcopy(prepared.binding), 'read_only': True, 'execution_authority': False}


__all__ = ['REGION_REF_SCHEMA', 'SOURCE_INDEX_DOMAIN', 'PreparedSourceRegion',
           'display_state', 'ordered_geometry_identity', 'prepare_region', 'validate_region_ref',
           'observe_region', 'measure_region']
